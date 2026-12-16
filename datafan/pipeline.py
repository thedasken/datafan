import argparse
import csv
from datetime import date
import hashlib
import io
import json
import os
from pathlib import Path
import re
from typing import Iterator, NamedTuple

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from psycopg import sql

from datafan.db import SELECT_GOLD_PERSONNELS, SELECT_GOLD_REFERENTIEL, connect
from datafan.personnels import read_ldap, read_si_rh
from datafan.validation import CsvRow, Reject, SOURCE_LABELS, read_rows


SOURCES = ("gouv", "si_rh", "ldap")
GOUV_REFERENTIELS = {"grade": "grades", "unite": "unites"}
GOUV_COLUMNS = ("type", "code", "abreviation", "libelle")
CSV_FIELD = r'("(?:[^"\r\n]|"")*+"|(?:[^",\r\n][^,\r\n]*)?)'
GOUV_IDENTITY_PREFIX = re.compile(rf"{CSV_FIELD},{CSV_FIELD}(?=,|[\r\n]|$)")
# Serialize publication across the separate silver and gold transactions.
PIPELINE_LOCK = 0x4441544146414E


class IngestionInput(NamedTuple):
    run_id: int
    s3_path: str


class PullRejected(Exception):
    pass


def ingest(conn, s3, bucket, pull_date, sources_dir) -> dict[str, IngestionInput]:
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        s3.create_bucket(Bucket=bucket)

    inputs = {}
    for source in SOURCES:
        try:
            contents = (sources_dir / f"{source}.csv").read_bytes()
        except FileNotFoundError:
            continue
        content_hash = hashlib.sha256(contents).hexdigest()
        key = f"{source}/{pull_date}/{content_hash}.csv"
        try:
            s3.put_object(
                Bucket=bucket, Key=key, Body=contents,
                ContentType="text/csv", IfNoneMatch="*",
            )
        except ClientError as error:
            if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
                raise
        entry = conn.execute(
            """INSERT INTO ingestion_runs (source, pull_date, s3_path, content_hash, status)
               VALUES (%s, %s, %s, %s, 'success')
               ON CONFLICT (source, pull_date, content_hash) DO NOTHING
               RETURNING run_id, s3_path""",
            (source, pull_date, key, content_hash),
        ).fetchone()
        if entry is None:
            entry = conn.execute(
                """SELECT run_id, s3_path FROM ingestion_runs
                   WHERE source = %s AND pull_date = %s AND content_hash = %s
                     AND status = 'success'""",
                (source, pull_date, content_hash),
            ).fetchone()
            if entry is None:
                raise RuntimeError(f"Ingestion réussie introuvable pour {source} à la date {pull_date}")
        inputs[source] = IngestionInput(*entry)
    return inputs


def read_gouv_identity(row: CsvRow) -> tuple[str, str] | None:
    if row.values:
        if len(row.values) >= 2:
            return row.values[0], row.values[1]
        return None

    # Seul le début de l’enregistrement peut identifier un code.
    # Les lignes suivantes peuvent appartenir à un libellé entre guillemets.
    match = GOUV_IDENTITY_PREFIX.match(row.raw_line)
    if match is None:
        return None
    row_type, code = (
        field[1:-1].replace('""', '"') if field.startswith('"') else field
        for field in match.groups()
    )
    return row_type, code


def read_uncertain_gouv_codes(row: CsvRow, row_type: str) -> Iterator[tuple[str, str]]:
    lines = io.StringIO(row.raw_line, newline="").readlines()
    for index, line in enumerate(lines[1:], start=1):
        try:
            values = next(csv.reader([line], strict=True), [])
        except csv.Error:
            continue
        if len(values) != len(GOUV_COLUMNS) or not all(values):
            continue
        # Pour un autre type, seul le guillemet qui interrompt le lecteur
        # indique qu’une ligne complète a pu être absorbée.
        if values[0] == row_type or (row.unexpected_after_quote and index == len(lines) - 1):
            table = GOUV_REFERENTIELS.get(values[0])
            if table is not None:
                yield table, values[1]


def read_referentiels(contents: bytes, rejects: list[Reject]):
    referentiels = {table: {} for table in GOUV_REFERENTIELS.values()}
    codes_gouv: dict[str, set[str]] = {table: set() for table in referentiels}
    malformed_rows: list[CsvRow] = []
    for row in read_rows(contents, "gouv", GOUV_COLUMNS, rejects, malformed_rows=malformed_rows):
        row_type, code, abreviation, libelle = row.values
        table = GOUV_REFERENTIELS.get(row_type)
        if table is None:
            rejects.append(row.reject(
                "unknown_type",
                f"Ligne Gouv invalide à la ligne {row.line_number} : type attendu grade ou unite",
            ))
        missing = [field for field, value in zip(GOUV_COLUMNS[1:], row.values[1:]) if not value]
        if missing:
            rejects.append(row.reject(
                "required_value",
                f"Ligne Gouv invalide à la ligne {row.line_number} : champs manquants {', '.join(missing)}",
            ))
        if table is None or not code:
            continue
        if code in codes_gouv[table]:
            rejects.append(row.reject(
                "duplicate_code", f"Code de {row_type} Gouv en double à la ligne {row.line_number}",
            ))
            continue
        codes_gouv[table].add(code)
        if not missing:
            referentiels[table][code] = (code, abreviation, libelle)

    for row in malformed_rows:
        row_type, code = read_gouv_identity(row) or ("", "")
        table = GOUV_REFERENTIELS.get(row_type)
        if table is not None and code:
            codes_gouv[table].add(code)
        if row.multiline_csv_error:
            # Ces codes servent seulement à écarter un constat d’absence.
            for table, code in read_uncertain_gouv_codes(row, row_type):
                codes_gouv[table].add(code)
    return referentiels, codes_gouv


def record_silver_run(
    cursor, pull_date, mapping_version, inputs: dict[str, IngestionInput], rejects: list[Reject],
):
    cursor.execute(
        """INSERT INTO transform_runs (stage, pull_date, mapping_version, status, error_count)
           VALUES ('silver', %s, %s, %s, %s) RETURNING run_id""",
        (pull_date, mapping_version, "rejected" if rejects else "success", len(rejects)),
    )
    run_id = cursor.fetchone()[0]
    cursor.executemany(
        "INSERT INTO transform_run_inputs (transform_run_id, ingestion_run_id) VALUES (%s, %s)",
        [(run_id, entry.run_id) for entry in inputs.values()],
    )
    if rejects:
        cursor.executemany(
            """INSERT INTO rejects
               (transform_run_id, ingestion_run_id, scope, source, line_number, raw_line, rule, detail)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            [
                (run_id, None if r.scope == "missing_source" else inputs[r.source].run_id,
                 r.scope, r.source, r.line_number, r.raw_line, r.rule, r.detail)
                for r in rejects
            ],
        )
    return run_id


def rebuild_silver(conn, s3, bucket, pull_date, inputs: dict[str, IngestionInput]):
    def read_source(source):
        with s3.get_object(Bucket=bucket, Key=inputs[source].s3_path)["Body"] as contents:
            return contents.read()

    mappings = json.loads(Path(__file__).with_name("mappings.json").read_text(encoding="utf-8"))
    rejects = [
        Reject(source, "missing_source", f"Extrait {SOURCE_LABELS[source]} manquant", "missing_source")
        for source in SOURCES if source not in inputs
    ]
    referentiels, codes_gouv = None, None
    if "gouv" in inputs:
        referentiels, codes_gouv = read_referentiels(read_source("gouv"), rejects)
        if any(reject.source == "gouv" and reject.rule == "invalid_header" for reject in rejects):
            codes_gouv = None
    comptes = read_ldap(read_source("ldap"), rejects) if "ldap" in inputs else {}
    personnels, affectations = (), ()
    if "si_rh" in inputs:
        personnels, affectations = read_si_rh(
            read_source("si_rh"), comptes, mappings, codes_gouv, rejects,
        )
    if rejects:
        with conn.transaction(), conn.cursor() as cursor:
            run_id = record_silver_run(cursor, pull_date, mappings["version"], inputs, rejects)
        raise PullRejected(f"Run silver {run_id} rejeté ({len(rejects)} rejet(s)) — {rejects[0].detail}")

    assert referentiels is not None
    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute("DELETE FROM silver.affectations")
        cursor.execute("DELETE FROM silver.personnels")
        for table_name, rows in referentiels.items():
            table = sql.Identifier("silver", table_name)
            cursor.execute(sql.SQL("DELETE FROM {}").format(table))
            cursor.executemany(
                sql.SQL("INSERT INTO {} (code, abreviation, libelle) VALUES (%s, %s, %s)").format(table),
                rows.values(),
            )
        cursor.executemany(
            "INSERT INTO silver.personnels (nid, uid, code_grade) VALUES (%s, %s, %s)",
            personnels,
        )
        cursor.executemany(
            """INSERT INTO silver.affectations (nid, code_unite, date_debut, date_fin)
               VALUES (%s, %s, %s, %s)""",
            affectations,
        )
        return record_silver_run(cursor, pull_date, mappings["version"], inputs, rejects)


def rebuild_gold(conn, pull_date, silver_run_id):
    with conn.transaction():
        run_id = conn.execute(
            """INSERT INTO transform_runs (stage, pull_date, parent_run_id, status)
               VALUES ('gold', %s, %s, 'success') RETURNING run_id""",
            (pull_date, silver_run_id),
        ).fetchone()[0]
        snapshot_queries = {}
        for table_name in GOUV_REFERENTIELS.values():
            gold = sql.Identifier("gold", table_name)
            silver = sql.Identifier("silver", table_name)
            conn.execute(sql.SQL("DELETE FROM {}").format(gold))
            conn.execute(
                sql.SQL(
                    """INSERT INTO {} (code, abreviation, libelle)
                       SELECT code, abreviation, libelle FROM {}"""
                ).format(gold, silver)
            )
            snapshot_queries[table_name] = SELECT_GOLD_REFERENTIEL.format(gold)

        conn.execute("DELETE FROM gold.personnels")
        conn.execute(
            """INSERT INTO gold.personnels (uid, code_grade, code_unite)
               SELECT p.uid, p.code_grade, a.code_unite
               FROM silver.personnels AS p
               LEFT JOIN LATERAL (
                   SELECT code_unite FROM silver.affectations
                   WHERE nid = p.nid AND date_debut <= %s
                     AND (date_fin IS NULL OR date_fin >= %s)
                   ORDER BY date_debut DESC
                   LIMIT 1
               ) AS a ON TRUE
               WHERE p.uid IS NOT NULL""",
            (pull_date, pull_date),
        )
        snapshot_queries["personnels"] = SELECT_GOLD_PERSONNELS
        for table_name, select_rows in snapshot_queries.items():
            rows = conn.execute(select_rows).fetchall()
            content_hash = hashlib.sha256(
                json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            conn.execute(
                """INSERT INTO exploit (table_name, last_updated_at, content_hash, run_id)
                   VALUES (%s, clock_timestamp(), %s, %s)
                   ON CONFLICT (table_name) DO UPDATE SET
                       last_updated_at = EXCLUDED.last_updated_at,
                       content_hash = EXCLUDED.content_hash,
                       run_id = EXCLUDED.run_id""",
                (table_name, content_hash, run_id),
            )


def run_pull(pull_date, sources_dir):
    s3 = boto3.client(
        "s3", endpoint_url=os.environ["DATAFAN_S3_URL"], region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    bucket = os.environ["DATAFAN_BRONZE_BUCKET"]
    with connect(autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (PIPELINE_LOCK,))
        with conn.transaction():
            conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        inputs = ingest(conn, s3, bucket, pull_date, sources_dir)
        silver_run_id = rebuild_silver(conn, s3, bucket, pull_date, inputs)
        rebuild_gold(conn, pull_date, silver_run_id)


def main():
    parser = argparse.ArgumentParser(description="Exécuter le pull et publier les référentiels et personnels.")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="Date du pull (AAAA-MM-JJ)")
    parser.add_argument("--sources", type=Path, required=True, help="Répertoire des trois extraits CSV")
    args = parser.parse_args()
    try:
        run_pull(args.date, args.sources)
    except PullRejected as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
