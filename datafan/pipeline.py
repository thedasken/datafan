import argparse
import csv
from datetime import date
import hashlib
import io
import json
import os
from pathlib import Path
from typing import NamedTuple

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from psycopg import sql

from datafan.db import SELECT_GOLD_PERSONNELS, SELECT_GOLD_REFERENTIEL, connect
from datafan.personnels import read_ldap, read_si_rh


SOURCES = ("gouv", "si_rh", "ldap")
GOUV_REFERENTIELS = {"grade": "grades", "unite": "unites"}
# Serialize publication across the separate silver and gold transactions.
PIPELINE_LOCK = 0x4441544146414E


class IngestionInput(NamedTuple):
    run_id: int
    s3_path: str


def ingest(conn, s3, bucket, pull_date, sources_dir) -> dict[str, IngestionInput]:
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        s3.create_bucket(Bucket=bucket)

    inputs = {}
    for source in SOURCES:
        contents = (sources_dir / f"{source}.csv").read_bytes()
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


def read_referentiels(contents: bytes) -> dict[str, dict[str, tuple[str, str, str]]]:
    reader = csv.DictReader(io.StringIO(contents.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames != ["type", "code", "abreviation", "libelle"]:
        raise ValueError("En-tête Gouv attendu : type,code,abreviation,libelle")

    referentiels = {table: {} for table in GOUV_REFERENTIELS.values()}
    for row in reader:
        row_type = row["type"]
        code, abreviation, libelle = row["code"], row["abreviation"], row["libelle"]
        if (
            None in row or not code or not abreviation or not libelle
            or row_type not in GOUV_REFERENTIELS
        ):
            raise ValueError(f"Ligne Gouv invalide : {reader.line_num}")
        referentiel = referentiels[GOUV_REFERENTIELS[row_type]]
        if code in referentiel:
            raise ValueError(f"Code de {row_type} Gouv en double à la ligne {reader.line_num}")
        referentiel[code] = (code, abreviation, libelle)
    return referentiels


def rebuild_silver(conn, s3, bucket, pull_date, inputs: dict[str, IngestionInput]):
    def read_source(source):
        with s3.get_object(Bucket=bucket, Key=inputs[source].s3_path)["Body"] as contents:
            return contents.read()

    mappings = json.loads(Path(__file__).with_name("mappings.json").read_text(encoding="utf-8"))
    referentiels = read_referentiels(read_source("gouv"))
    comptes = read_ldap(read_source("ldap"))
    personnels, affectations = read_si_rh(read_source("si_rh"), comptes, mappings, referentiels)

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
        cursor.execute(
            """INSERT INTO transform_runs (stage, pull_date, mapping_version, status)
               VALUES ('silver', %s, %s, 'success') RETURNING run_id""",
            (pull_date, mappings["version"]),
        )
        run_id = cursor.fetchone()[0]
        cursor.executemany(
            "INSERT INTO transform_run_inputs (transform_run_id, ingestion_run_id) VALUES (%s, %s)",
            [(run_id, entry.run_id) for entry in inputs.values()],
        )
    return run_id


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
    run_pull(args.date, args.sources)


if __name__ == "__main__":
    main()
