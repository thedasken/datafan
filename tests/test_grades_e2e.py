import hashlib
import json
import os
from pathlib import Path
from shutil import copytree
import subprocess
from tempfile import TemporaryDirectory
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

EXPECTED_UNITS = [
    {"code": "U1", "abreviation": "A1", "libelle": "Unité un"},
    {"code": "U2", "abreviation": "A2", "libelle": "Unité deux"},
]


class GradesComposeCase(unittest.TestCase):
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
                "unites": {"key": "cle-factice-unites", "endpoints": ["/unites"]},
                "sans-grades": {"key": "cle-factice-sans-grades", "endpoints": []},
            }),
        }
        cls.addClassCleanup(cls.compose, "down", "-v")
        cls.compose("up", "-d", "--build", "--wait")
        cls.api = f'http://{cls.compose("port", "api", "8000")}'

    @classmethod
    def run_pull(cls, sources, pull_date):
        cls.compose(
            "run", "--rm", "--no-deps", "-T", "-v", f"{sources}:/sources:ro",
            "api", "python", "-m", "datafan.pipeline", "--date", pull_date,
            "--sources", "/sources",
        )

    def request_grades(self, key=None):
        return self.request_referentiel("/grades", key)

    def request_referentiel(self, endpoint, key):
        headers = {"X-API-Key": key} if key is not None else {}
        try:
            response = urlopen(Request(f"{self.api}{endpoint}", headers=headers), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def query(self, sql):
        return json.loads(self.compose(
            "exec", "-T", "db", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
            "-U", "datafan", "-d", "datafan", "-c", sql,
        ))

    def bronze_objects(self):
        return json.loads(self.compose(
            "exec", "-T", "api", "python", "-c",
            "import boto3, json, os; "
            "s3 = boto3.client('s3', region_name='us-east-1', endpoint_url=os.environ['DATAFAN_S3_URL']); "
            "bucket = os.environ['DATAFAN_BRONZE_BUCKET']; "
            "keys = [obj['Key'] for obj in s3.list_objects_v2(Bucket=bucket)['Contents']]; "
            "print(json.dumps({key: s3.get_object(Bucket=bucket, Key=key)['Body'].read().hex() "
            "for key in keys}))",
        ))


class GradesEndToEnd(GradesComposeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.run_pull(SOURCES, PULL_DATE)

    def test_ingestion_conserve_les_trois_extraits_identiques_au_bronze(self):
        entries = self.query(
            "SELECT json_agg(i) FROM (SELECT source, pull_date, content_hash, s3_path "
            "FROM ingestion_runs ORDER BY source) AS i"
        )
        self.assertEqual([row["source"] for row in entries], ["gouv", "ldap", "si_rh"])
        objects = self.bronze_objects()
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

    def test_unites_identiques_du_silver_jusqua_http(self):
        for table in ("silver.unites", "gold.unites"):
            with self.subTest(table=table):
                self.assertEqual(
                    self.query(f"SELECT json_agg(u ORDER BY code) FROM {table} AS u"),
                    EXPECTED_UNITS,
                )
        self.assertEqual(
            self.request_referentiel("/unites", "cle-factice-unites"),
            (200, EXPECTED_UNITS),
        )

    def test_acces_aux_unites_refuse_au_role_grades(self):
        key = "cle-factice-grades"
        self.assertEqual(self.request_grades(key), (200, EXPECTED))
        status, body = self.request_referentiel("/unites", key)
        self.assertEqual(status, 403)
        self.assertEqual(set(body), {"detail"})
        for unite in EXPECTED_UNITS:
            self.assertNotIn(unite["code"], body["detail"])
            self.assertNotIn(unite["libelle"], body["detail"])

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
        freshness = self.query("SELECT json_agg(e ORDER BY table_name) FROM exploit AS e")
        self.assertEqual([entry["table_name"] for entry in freshness], ["grades", "unites"])
        for entry in freshness:
            with self.subTest(table=entry["table_name"]):
                self.assertEqual(entry["run_id"], gold["run_id"])
                self.assertTrue(entry["last_updated_at"])
                self.assertRegex(entry["content_hash"], r"^[0-9a-f]{64}$")
        self.assertNotEqual(freshness[0]["content_hash"], freshness[1]["content_hash"])
        self.assertEqual(self.query(
            "SELECT json_agg(i.source ORDER BY i.source) FROM transform_run_inputs t "
            "JOIN ingestion_runs i ON i.run_id = t.ingestion_run_id "
            f"WHERE t.transform_run_id = {silver['run_id']}"
        ), ["gouv", "ldap", "si_rh"])


class SameDayGradesEndToEnd(GradesComposeCase):
    def assert_grade_label(self, label):
        status, grades = self.request_grades("cle-factice-grades")
        self.assertEqual(status, 200)
        self.assertEqual(grades, [{**EXPECTED[0], "libelle": label}, EXPECTED[1]])

    def ingestion_entries(self, pull_date):
        return self.query(
            "SELECT json_agg(i ORDER BY run_id) FROM ingestion_runs AS i "
            f"WHERE pull_date = DATE '{pull_date}'"
        )

    def restore_original_and_assert(self, sources, pull_date, original, original_entries):
        entries_before = self.ingestion_entries(pull_date)
        bronze_before = self.bronze_objects()
        gold_before = self.query("SELECT run_id FROM exploit WHERE table_name = 'grades'")
        (sources / "gouv.csv").write_bytes(original)
        self.run_pull(sources, pull_date)

        self.assert_grade_label("Grade un")
        self.assertEqual(len(entries_before), 4)
        self.assertEqual(self.ingestion_entries(pull_date), entries_before)
        self.assertEqual(self.bronze_objects(), bronze_before)
        self.assertEqual(
            self.query(
                "SELECT json_agg(i.ingestion_run_id ORDER BY i.ingestion_run_id) "
                "FROM exploit AS e JOIN transform_runs AS g ON g.run_id = e.run_id "
                "JOIN transform_run_inputs AS i ON i.transform_run_id = g.parent_run_id "
                f"WHERE e.table_name = 'grades' AND e.run_id > {gold_before}"
            ),
            [entry["run_id"] for entry in original_entries],
        )

    def test_republie_la_version_originale_apres_une_revision_valide(self):
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            gouv = sources / "gouv.csv"
            original = gouv.read_bytes()
            self.run_pull(sources, PULL_DATE)
            self.assert_grade_label("Grade un")
            original_entries = self.ingestion_entries(PULL_DATE)

            gouv.write_bytes(original.replace(b"Grade un", b"Grade revise"))
            self.run_pull(sources, PULL_DATE)
            self.assert_grade_label("Grade revise")
            self.restore_original_and_assert(sources, PULL_DATE, original, original_entries)

    def test_reprend_apres_une_revision_invalide_en_restaurant_l_originale(self):
        pull_date = "2027-01-16"
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            gouv = sources / "gouv.csv"
            original = gouv.read_bytes()
            self.run_pull(sources, pull_date)
            self.assert_grade_label("Grade un")
            original_entries = self.ingestion_entries(pull_date)
            publication_query = (
                "SELECT json_build_object("
                "'silver', (SELECT json_agg(g ORDER BY code) FROM silver.grades AS g), "
                "'gold', (SELECT json_agg(g ORDER BY code) FROM gold.grades AS g), "
                "'exploit', (SELECT row_to_json(e) FROM exploit AS e WHERE table_name = 'grades'))"
            )
            publication_before = self.query(publication_query)

            gouv.write_bytes(original.replace(b"Grade un", b""))
            with self.assertRaisesRegex(RuntimeError, "Ligne Gouv invalide"):
                self.run_pull(sources, pull_date)
            self.assertEqual(self.query(publication_query), publication_before)
            self.assert_grade_label("Grade un")
            self.restore_original_and_assert(sources, pull_date, original, original_entries)


if __name__ == "__main__":
    unittest.main()
