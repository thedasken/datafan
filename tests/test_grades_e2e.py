import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "examples" / "grades"
PULL_DATE = "2027-01-15"
EXPECTED = [
    {"code": "G1", "abreviation": "A1", "libelle": "Grade un"},
    {"code": "G2", "abreviation": "A2", "libelle": "Grade deux"},
]


class GradesEndToEnd(unittest.TestCase):
    @classmethod
    def compose(cls, *args):
        result = subprocess.run(
            ["docker", "compose", "-p", cls.project, *args],
            cwd=ROOT, env=cls.env, capture_output=True, text=True, timeout=300,
        )
        if result.returncode:
            raise RuntimeError(f"Compose {' '.join(args)}\n{result.stdout}{result.stderr}")
        return result.stdout.strip()

    @classmethod
    def setUpClass(cls):
        cls.project = f"datafan-test-{uuid4().hex[:12]}"
        cls.env = {
            **os.environ,
            "AWS_ACCESS_KEY_ID": "datafan-test",
            "AWS_SECRET_ACCESS_KEY": uuid4().hex,
            "POSTGRES_DB": "datafan",
            "POSTGRES_USER": "datafan",
            "POSTGRES_PASSWORD": uuid4().hex,
            "DATAFAN_API_PORT": "0",
            "DATAFAN_API_ROLES": json.dumps({
                "grades": {"key": "cle-factice-grades", "endpoints": ["/grades"]},
                "sans-grades": {"key": "cle-factice-sans-grades", "endpoints": []},
            }),
        }
        cls.addClassCleanup(cls.compose, "down", "-v")
        cls.compose("up", "-d", "--build", "--wait")
        cls.compose(
            "run", "--rm", "--no-deps", "-T", "-v", f"{SOURCES}:/sources:ro",
            "api", "python", "-m", "datafan.pipeline", "--date", PULL_DATE,
            "--sources", "/sources",
        )
        cls.api = f'http://{cls.compose("port", "api", "8000")}'

    def request_grades(self, key=None):
        headers = {"X-API-Key": key} if key is not None else {}
        try:
            response = urlopen(Request(f"{self.api}/grades", headers=headers), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def query(self, sql):
        return json.loads(self.compose(
            "exec", "-T", "db", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
            "-U", "datafan", "-d", "datafan", "-c", sql,
        ))

    def test_ingestion_conserve_les_trois_extraits_identiques_au_bronze(self):
        entries = self.query(
            "SELECT json_agg(i) FROM (SELECT source, pull_date, content_hash, s3_path "
            "FROM ingestion_runs ORDER BY source) AS i"
        )
        self.assertEqual([row["source"] for row in entries], ["gouv", "ldap", "si_rh"])
        objects = json.loads(self.compose(
            "exec", "-T", "api", "python", "-c",
            "import boto3, json, os; "
            "s3 = boto3.client('s3', region_name='us-east-1', endpoint_url=os.environ['DATAFAN_S3_URL']); "
            "bucket = os.environ['DATAFAN_BRONZE_BUCKET']; "
            "keys = [obj['Key'] for obj in s3.list_objects_v2(Bucket=bucket)['Contents']]; "
            "print(json.dumps({key: s3.get_object(Bucket=bucket, Key=key)['Body'].read().hex() "
            "for key in keys}))",
        ))
        self.assertEqual(set(objects), {row["s3_path"] for row in entries})
        for row in entries:
            with self.subTest(source=row["source"]):
                expected_bytes = (SOURCES / f'{row["source"]}.csv').read_bytes()
                self.assertEqual(row["pull_date"], PULL_DATE)
                self.assertEqual(row["content_hash"], hashlib.sha256(expected_bytes).hexdigest())
                self.assertEqual(bytes.fromhex(objects[row["s3_path"]]), expected_bytes)

    def test_grades_identiques_du_silver_jusqua_http(self):
        for table in ("silver.grades", "gold.grades"):
            with self.subTest(table=table):
                self.assertEqual(
                    self.query(f"SELECT json_agg(g ORDER BY code) FROM {table} AS g"),
                    EXPECTED,
                )
        self.assertEqual(self.request_grades("cle-factice-grades"), (200, EXPECTED))

    def test_acces_aux_grades_selon_le_role_applicatif(self):
        cases = [
            (None, 401),
            ("", 401),
            ("inconnue", 401),
            ("cle-factice-sans-grades", 403),
        ]
        for key, expected_status in cases:
            with self.subTest(key=key):
                status, body = self.request_grades(key)
                self.assertEqual(status, expected_status)
                self.assertEqual(set(body), {"detail"})
                self.assertIsInstance(body["detail"], str)
                self.assertNotIn("Grade un", body["detail"])
                self.assertNotIn("Grade deux", body["detail"])

    def test_fraicheur_et_lineage_du_gold(self):
        runs = self.query(
            "SELECT json_agg(r ORDER BY run_id) FROM "
            "(SELECT run_id, stage, status, parent_run_id FROM transform_runs) AS r"
        )
        self.assertEqual([(run["stage"], run["status"]) for run in runs], [
            ("silver", "success"), ("gold", "success"),
        ])
        silver, gold = runs
        self.assertIsNone(silver["parent_run_id"])
        self.assertEqual(gold["parent_run_id"], silver["run_id"])
        freshness = self.query("SELECT json_agg(e) FROM exploit AS e")
        self.assertEqual(len(freshness), 1)
        self.assertEqual(freshness[0]["table_name"], "grades")
        self.assertEqual(freshness[0]["run_id"], gold["run_id"])
        self.assertTrue(freshness[0]["last_updated_at"])
        self.assertRegex(freshness[0]["content_hash"], r"^[0-9a-f]{64}$")
        self.assertEqual(self.query(
            "SELECT json_agg(i.source ORDER BY i.source) FROM transform_run_inputs t "
            "JOIN ingestion_runs i ON i.run_id = t.ingestion_run_id "
            f"WHERE t.transform_run_id = {silver['run_id']}"
        ), ["gouv", "ldap", "si_rh"])


if __name__ == "__main__":
    unittest.main()
