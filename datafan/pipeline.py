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

from datafan.db import connect


SOURCES = ("gouv", "si_rh", "ldap")
GOUV_IDENTITY_VERSION = "gouv-identity-v1"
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


def read_grades(contents):
    reader = csv.DictReader(io.StringIO(contents.decode("utf-8-sig"), newline=""), strict=True)
    if reader.fieldnames != ["type", "code", "abreviation", "libelle"]:
        raise ValueError("En-tête Gouv attendu : type,code,abreviation,libelle")

    grades = {}
    for row in reader:
        fields = (row["code"], row["abreviation"], row["libelle"])
        if None in row or not all(fields) or row["type"] not in ("grade", "unite"):
            raise ValueError(f"Ligne Gouv invalide : {reader.line_num}")
        if row["type"] == "grade":
            code, _, _ = fields
            if code in grades:
                raise ValueError(f"Code de grade Gouv en double à la ligne {reader.line_num}")
            grades[code] = fields
    return grades.values()


def rebuild_silver(conn, s3, bucket, pull_date, inputs: dict[str, IngestionInput]):
    gouv_key = inputs["gouv"].s3_path
    with s3.get_object(Bucket=bucket, Key=gouv_key)["Body"] as contents:
        grades = read_grades(contents.read())

    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute("DELETE FROM silver.grades")
        cursor.executemany(
            "INSERT INTO silver.grades (code, abreviation, libelle) VALUES (%s, %s, %s)",
            grades,
        )
        cursor.execute(
            """INSERT INTO transform_runs (stage, pull_date, mapping_version, status)
               VALUES ('silver', %s, %s, 'success') RETURNING run_id""",
            (pull_date, GOUV_IDENTITY_VERSION),
        )
        run_id = cursor.fetchone()[0]
        cursor.executemany(
            "INSERT INTO transform_run_inputs (transform_run_id, ingestion_run_id) VALUES (%s, %s)",
            [(run_id, entry.run_id) for entry in inputs.values()],
        )
    return run_id


def rebuild_gold(conn, pull_date, silver_run_id):
    with conn.transaction():
        conn.execute("DELETE FROM gold.grades")
        conn.execute(
            """INSERT INTO gold.grades (code, abreviation, libelle)
               SELECT code, abreviation, libelle FROM silver.grades"""
        )
        grades = conn.execute(
            'SELECT code, abreviation, libelle FROM gold.grades ORDER BY code COLLATE "C"'
        ).fetchall()
        content_hash = hashlib.sha256(
            json.dumps(grades, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        run_id = conn.execute(
            """INSERT INTO transform_runs (stage, pull_date, parent_run_id, status)
               VALUES ('gold', %s, %s, 'success') RETURNING run_id""",
            (pull_date, silver_run_id),
        ).fetchone()[0]
        conn.execute(
            """INSERT INTO exploit (table_name, last_updated_at, content_hash, run_id)
               VALUES ('grades', clock_timestamp(), %s, %s)
               ON CONFLICT (table_name) DO UPDATE SET
                   last_updated_at = EXCLUDED.last_updated_at,
                   content_hash = EXCLUDED.content_hash,
                   run_id = EXCLUDED.run_id""",
            (content_hash, run_id),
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
    parser = argparse.ArgumentParser(description="Exécuter le pull et publier les grades.")
    parser.add_argument("--date", type=date.fromisoformat, required=True, help="Date du pull (AAAA-MM-JJ)")
    parser.add_argument("--sources", type=Path, required=True, help="Répertoire des trois extraits CSV")
    args = parser.parse_args()
    run_pull(args.date, args.sources)


if __name__ == "__main__":
    main()
