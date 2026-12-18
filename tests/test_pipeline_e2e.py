from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime
import errno
import gzip
import hashlib
import json
import os
from pathlib import Path
from shutil import copytree
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from tests.gouv_rejection_cases import (
    G1_AFTER_INVALID_GRADE, INVALID_GOUV_TYPE, MISSING_UNIT_ASSIGNMENT, MISSING_UNIT_DETAIL,
    U1_QUOTED_AFTER_INVALID_GRADE, U2_AFTER_INVALID_GRADE, U2_AND_U1_AFTER_INVALID_GRADE,
    gouv_reference_extracts,
)


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "examples" / "extraits"
PULL_DATE = "2027-01-15"
EXPECTED_GRADES = [
    {"code": "G1", "abreviation": "A1", "libelle": "Grade un"},
    {"code": "G2", "abreviation": "A2", "libelle": "Grade deux"},
]

EXPECTED_UNITES = [
    {"code": "U1", "abreviation": "A1", "libelle": "Unité un"},
    {"code": "U2", "abreviation": "A2", "libelle": "Unité deux"},
]

# SHA-256 des triplets des fixtures, ordonnés par code ou uid et encodés en JSON UTF-8 compact.
EXPECTED_GOLD_HASHES = {
    "grades": "33448a2d8b955eb7f0936f7813e75486c27db409255959c975bcb4d607d0c56a",
    "unites": "de0ce743ffed536435a0ca94405b69da81ba1614b9fe3981c912ff538603a8f9",
    "personnels": "b68101bf4e1245b9e96f62bf62a3a6d5cc09c0bb1a278df47e565304efe699e6",
}
API_KEYS_BY_GOLD_TABLE = {
    "grades": "cle-factice-grades",
    "unites": "cle-factice-unites",
    "personnels": "cle-factice-annuaire",
}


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
                "grades": {"key": API_KEYS_BY_GOLD_TABLE["grades"], "endpoints": ["/grades"]},
                "unites": {"key": API_KEYS_BY_GOLD_TABLE["unites"], "endpoints": ["/unites"]},
                "sans-grades": {"key": "cle-factice-sans-grades", "endpoints": []},
                "Annuaire Démo": {
                    "key": API_KEYS_BY_GOLD_TABLE["personnels"], "endpoints": ["/personnels"],
                    "projection": ["uid", "code_grade", "code_unite"],
                },
                "uid-seul": {
                    "key": "cle-factice-uid", "endpoints": ["/personnels"],
                    "projection": ["uid"],
                },
                "hors-projection": {
                    "key": "cle-factice-hors-projection", "endpoints": ["/personnels"],
                    "projection": ["uid", "nid"],
                },
            }),
        }
        cls.addClassCleanup(cls.compose, "down", "-v", "--remove-orphans")
        cls.compose("up", "-d", "--build", "--wait")
        cls.api = f'http://{cls.compose("port", "api", "8000")}'

    @classmethod
    def run_pull(cls, sources, pull_date, *, container_name=None, lock_timeout_ms=None):
        lifecycle_args = ("--name", container_name) if container_name else ("--rm",)
        postgres_args = ("-e", f"PGOPTIONS=-c lock_timeout={lock_timeout_ms}ms") if lock_timeout_ms else ()
        cls.compose(
            "run", *lifecycle_args, *postgres_args, "--no-deps", "-T", "-v", f"{sources}:/sources:ro",
            "api", "python", "-m", "datafan.pipeline", "--date", pull_date,
            "--sources", "/sources",
        )

    def request_grades(self, key=None):
        return self.request_snapshot("/grades", key)

    def request_snapshot(self, endpoint, key):
        status, _, body = self.request_snapshot_bytes(endpoint, key)
        return status, json.loads(body)

    def request_snapshot_bytes(self, endpoint, key, *, if_none_match=None, accept_encoding=None):
        headers = {"X-API-Key": key} if key is not None else {}
        if if_none_match is not None:
            headers["If-None-Match"] = if_none_match
        if accept_encoding is not None:
            headers["Accept-Encoding"] = accept_encoding
        try:
            response = urlopen(Request(f"{self.api}{endpoint}", headers=headers), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.headers, response.read()

    def assert_not_modified(self, table, etag, *, validator=None):
        status, headers, body = self.request_snapshot_bytes(
            f"/{table}", API_KEYS_BY_GOLD_TABLE[table],
            if_none_match=etag if validator is None else validator,
        )
        self.assertEqual((status, headers["ETag"], body), (304, etag, b""))

    def query(self, sql):
        return json.loads(self.compose(
            "exec", "-T", "db", "psql", "-XAt", "-v", "ON_ERROR_STOP=1",
            "-U", "datafan", "-d", "datafan", "-c", sql,
        ))

    def assert_run_inputs(self, run_id, expected_sources):
        entries = self.query(
            "SELECT coalesce(json_agg(i), '[]'::json) "
            "FROM transform_run_inputs AS t JOIN ingestion_runs AS i "
            "ON i.run_id = t.ingestion_run_id "
            f"WHERE t.transform_run_id = {run_id}"
        )
        self.assertCountEqual([entry["source"] for entry in entries], expected_sources)
        return {entry["source"]: entry for entry in entries}

    def bronze_objects(self):
        return json.loads(self.compose(
            "exec", "-T", "api", "python", "-c",
            "import boto3, json, os; "
            "s3 = boto3.client('s3', region_name='us-east-1', endpoint_url=os.environ['DATAFAN_S3_URL']); "
            "bucket = os.environ['DATAFAN_BRONZE_BUCKET']; "
            "keys = [obj['Key'] for obj in s3.list_objects_v2(Bucket=bucket).get('Contents', [])]; "
            "print(json.dumps({key: s3.get_object(Bucket=bucket, Key=key)['Body'].read().hex() "
            "for key in keys}))",
        ))

    def assert_bronze_ingestion(self, *pull_dates):
        entries = self.query(
            "SELECT coalesce(json_agg(i ORDER BY pull_date, source), '[]'::json) "
            "FROM ingestion_runs AS i"
        )
        self.assertEqual(
            [(entry["pull_date"], entry["source"]) for entry in entries],
            [(pull_date, source) for pull_date in pull_dates for source in ("gouv", "ldap", "si_rh")],
        )
        objects = self.bronze_objects()
        self.assertEqual(len(objects), 3 * len(pull_dates))
        self.assertEqual(set(objects), {entry["s3_path"] for entry in entries})
        for entry in entries:
            with self.subTest(pull_date=entry["pull_date"], source=entry["source"]):
                self.assertEqual(entry["status"], "success")
                contents = bytes.fromhex(objects[entry["s3_path"]])
                self.assertEqual(contents, (SOURCES / f'{entry["source"]}.csv').read_bytes())
                self.assertEqual(hashlib.sha256(contents).hexdigest(), entry["content_hash"])
        return entries


class GradesEndToEnd(GradesComposeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.run_pull(SOURCES, PULL_DATE)

    def test_ingestion_conserve_les_trois_extraits_identiques_au_bronze(self):
        self.assert_bronze_ingestion(PULL_DATE)

    def test_referentiels_identiques_du_silver_jusqua_http(self):
        for name, expected in (("grades", EXPECTED_GRADES), ("unites", EXPECTED_UNITES)):
            for schema in ("silver", "gold"):
                with self.subTest(referentiel=name, schema=schema):
                    self.assertEqual(
                        self.query(f"SELECT json_agg(r ORDER BY code) FROM {schema}.{name} AS r"),
                        expected,
                    )
            with self.subTest(endpoint=f"/{name}"):
                self.assertEqual(
                    self.request_snapshot(f"/{name}", f"cle-factice-{name}"),
                    (200, expected),
                )

    def test_acces_aux_unites_refuse_au_role_grades(self):
        key = "cle-factice-grades"
        self.assertEqual(self.request_grades(key), (200, EXPECTED_GRADES))
        status, body = self.request_snapshot("/unites", key)
        self.assertEqual(status, 403)
        self.assertEqual(set(body), {"detail"})
        self.assertIsInstance(body["detail"], str)
        for unite in EXPECTED_UNITES:
            for value in unite.values():
                self.assertNotIn(value, body["detail"])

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
            "(SELECT run_id, stage, status, parent_run_id, mapping_version FROM transform_runs) AS r"
        )
        self.assertEqual([(run["stage"], run["status"]) for run in runs], [
            ("silver", "success"), ("gold", "success"),
        ])
        silver, gold = runs
        self.assertIsNone(silver["parent_run_id"])
        self.assertEqual(silver["mapping_version"], "gouv-si-rh-v1")
        self.assertEqual(gold["parent_run_id"], silver["run_id"])
        freshness = self.query("SELECT json_agg(e ORDER BY table_name) FROM exploit AS e")
        self.assertEqual([entry["table_name"] for entry in freshness], ["grades", "personnels", "unites"])
        for entry in freshness:
            with self.subTest(table=entry["table_name"]):
                self.assertEqual(entry["run_id"], gold["run_id"])
                self.assertTrue(entry["last_updated_at"])
                self.assertEqual(entry["content_hash"], EXPECTED_GOLD_HASHES[entry["table_name"]])
        self.assertEqual(self.query(
            "SELECT json_agg(i.source ORDER BY i.source) FROM transform_run_inputs t "
            "JOIN ingestion_runs i ON i.run_id = t.ingestion_run_id "
            f"WHERE t.transform_run_id = {silver['run_id']}"
        ), ["gouv", "ldap", "si_rh"])

    def test_validateurs_faibles_et_forts_sur_les_trois_snapshots(self):
        hashes = self.query("SELECT json_object_agg(table_name, content_hash) FROM exploit")
        for table, key in API_KEYS_BY_GOLD_TABLE.items():
            with self.subTest(table=table):
                strong_etag = f'"{hashes[table]}"'
                etag = f'W/{strong_etag}'
                status, headers, _ = self.request_snapshot_bytes(f"/{table}", key)
                self.assertEqual((status, headers["ETag"]), (200, etag))
                for validator in (
                    etag, strong_etag, f'"ancien,opaque", {strong_etag}', "*",
                ):
                    self.assert_not_modified(table, etag, validator=validator)

    def test_un_validateur_valide_ne_change_pas_les_refus_d_acces(self):
        _, headers, _ = self.request_snapshot_bytes("/personnels", API_KEYS_BY_GOLD_TABLE["personnels"])
        etag = headers["ETag"]
        self.assertIsNotNone(etag)
        denied_keys = ((None, 401), ("inconnue", 401), (API_KEYS_BY_GOLD_TABLE["grades"], 403))
        for key, expected_status in denied_keys:
            with self.subTest(key=key):
                status, headers, body = self.request_snapshot_bytes(
                    "/personnels", key, if_none_match=etag,
                )
                self.assertEqual(status, expected_status)
                self.assertIsNone(headers["ETag"])
                self.assertEqual(set(json.loads(body)), {"detail"})
                self.assertNotIn(b"d.demo", body)


class CompressedSnapshotsEndToEnd(GradesComposeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            with (sources / "si_rh.csv").open("a", encoding="utf-8") as extract:
                extract.write("NID-DEMO-002,G2,RH-U2,2027-01-01,\n")
            with (sources / "ldap.csv").open("a", encoding="utf-8") as extract:
                extract.write("NID-DEMO-002,e.demo\n")
            cls.run_pull(sources, PULL_DATE)

    def test_snapshots_gzip_prives_et_conditionnels_selon_le_role(self):
        hashes = self.query("SELECT json_object_agg(table_name, content_hash) FROM exploit")
        cases = (
            ("grades", API_KEYS_BY_GOLD_TABLE["grades"], EXPECTED_GRADES),
            ("unites", API_KEYS_BY_GOLD_TABLE["unites"], EXPECTED_UNITES),
            ("personnels", API_KEYS_BY_GOLD_TABLE["personnels"], [
                {"uid": "d.demo", "code_grade": "G1", "code_unite": "U1"},
                {"uid": "e.demo", "code_grade": "G2", "code_unite": "U2"},
            ]),
            ("personnels", "cle-factice-uid", [{"uid": "d.demo"}, {"uid": "e.demo"}]),
        )
        for table, key, expected in cases:
            with self.subTest(table=table, key=key):
                etag = f'W/"{hashes[table]}"'
                status, headers, body = self.request_snapshot_bytes(
                    f"/{table}", key, accept_encoding="gzip",
                )
                self.assertEqual((status, headers["Content-Encoding"], headers["ETag"]), (200, "gzip", etag))
                self.assertIn("private", {part.strip() for part in headers["Cache-Control"].split(",")})
                self.assertEqual(json.loads(gzip.decompress(body)), expected)

                status, headers, body = self.request_snapshot_bytes(
                    f"/{table}", key, accept_encoding="gzip", if_none_match=etag,
                )
                self.assertEqual((status, headers["ETag"], body), (304, etag, b""))
                self.assertIn("private", {part.strip() for part in headers["Cache-Control"].split(",")})

    def test_le_client_peut_refuser_gzip_meme_avec_un_joker(self):
        status, headers, body = self.request_snapshot_bytes(
            "/grades", API_KEYS_BY_GOLD_TABLE["grades"], accept_encoding="gzip;q=0, *;q=1",
        )
        self.assertEqual(status, 200)
        self.assertIsNone(headers["Content-Encoding"])
        self.assertEqual(json.loads(body), EXPECTED_GRADES)
        self.assertCountEqual(
            [header.strip().lower() for header in headers["Vary"].split(",")],
            ["accept-encoding", "x-api-key"],
        )


class FirstPublicationEndToEnd(GradesComposeCase):
    def assert_snapshots_unavailable(self):
        for table, key in API_KEYS_BY_GOLD_TABLE.items():
            for validator in (None, "*"):
                with self.subTest(table=table, validator=validator):
                    status, headers, _ = self.request_snapshot_bytes(
                        f"/{table}", key, if_none_match=validator,
                    )
                    self.assertEqual((status, headers["ETag"]), (503, None))

    def test_les_snapshots_attendent_la_premiere_publication(self):
        self.assert_snapshots_unavailable()

        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            gouv = sources / "gouv.csv"
            original = gouv.read_text(encoding="utf-8")
            gouv.write_text(original.replace("Unité un", ""), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Ligne Gouv invalide"):
                self.run_pull(sources, PULL_DATE)
            self.assert_snapshots_unavailable()

            gouv.write_text("type,code,abreviation,libelle\n", encoding="utf-8")
            (sources / "si_rh.csv").write_text(
                "nid,code_grade,code_unite,date_debut,date_fin\n", encoding="utf-8"
            )
            self.run_pull(sources, PULL_DATE)
            for table, key in API_KEYS_BY_GOLD_TABLE.items():
                with self.subTest(table=table):
                    status, headers, body = self.request_snapshot_bytes(f"/{table}", key)
                    self.assertEqual((status, json.loads(body)), (200, []))
                    etag = headers["ETag"]
                    self.assertRegex(etag or "", r'^W/"[a-f0-9]{64}"$')
                    self.assert_not_modified(table, etag, validator="*")


class PersonnelsEndToEnd(GradesComposeCase):
    def test_publie_les_personnels_rapproches_et_leur_affectation_courante(self):
        key = "cle-factice-annuaire"
        self.assertEqual(self.request_snapshot("/personnels", key)[0], 503)

        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            si_rh = sources / "si_rh.csv"
            si_rh.write_text(
                "nid,code_grade,code_unite,date_debut,date_fin\n"
                "NID-FICTIF-1,RH-G1,RH-U1,20270115,\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "Date d’affectation SI RH au format AAAA-MM-JJ"):
                self.run_pull(sources, PULL_DATE)
            self.assertEqual(self.request_snapshot("/personnels", key)[0], 503)

            si_rh.write_text(
                "nid,code_grade,code_unite,date_debut,date_fin\n"
                "NID-FICTIF-1,RH-G1,RH-U1,2027-01-15,\n"
                "NID-FICTIF-1,RH-G1,RH-U2,2027-01-15,\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "SI RH en double à la ligne 3") as error:
                self.run_pull(sources, PULL_DATE)
            self.assertNotIn("NID-FICTIF-1", str(error.exception))

            si_rh.write_text("nid,code_grade,code_unite,date_debut,date_fin\n", encoding="utf-8")
            self.run_pull(sources, PULL_DATE)
            self.assertEqual(self.request_snapshot("/personnels", key), (200, []))

            si_rh.write_text(
                "nid,code_grade,code_unite,date_debut,date_fin\n"
                "NID-FICTIF-1,RH-G1,RH-U2,2027-01-01,2027-01-14\n"
                "NID-FICTIF-1,RH-G1,RH-U1,2027-01-15,2027-01-15\n"
                "NID-FICTIF-1,RH-G1,RH-U2,2027-01-16,2027-01-16\n"
                "NID-FICTIF-2,RH-G1,RH-U2,2027-01-01,\n",
                encoding="utf-8",
            )
            (sources / "ldap.csv").write_text(
                "nid,uid\nNID-FICTIF-1,f.demo\nNID-FICTIF-3,h.demo\n,contact.demo\n",
                encoding="utf-8",
            )
            self.run_pull(sources, PULL_DATE)

            self.assertEqual(self.query(
                "SELECT json_agg(json_build_array(nid, uid, code_grade) ORDER BY nid) "
                "FROM silver.personnels"
            ), [["NID-FICTIF-1", "f.demo", "G1"], ["NID-FICTIF-2", None, "G1"]])
            self.assertEqual(self.query(
                "SELECT json_agg(json_build_array(code_unite, date_debut, date_fin) ORDER BY date_debut) "
                "FROM silver.affectations WHERE nid = 'NID-FICTIF-1'"
            ), [
                ["U2", "2027-01-01", "2027-01-14"],
                ["U1", "2027-01-15", "2027-01-15"],
                ["U2", "2027-01-16", "2027-01-16"],
            ])
            expected = [{"uid": "f.demo", "code_grade": "G1", "code_unite": "U1"}]
            self.assertEqual(self.query("SELECT json_agg(p) FROM gold.personnels AS p"), expected)
            # L'affectation reste courante le jour de sa date de fin.
            self.assertEqual(self.request_snapshot("/personnels", key), (200, expected))
            self.assertEqual(
                self.request_snapshot("/personnels", "cle-factice-uid"),
                (200, [{"uid": "f.demo"}]),
            )
            for denied_key in ("cle-factice-grades", "cle-factice-hors-projection"):
                self.assertEqual(
                    self.request_snapshot("/personnels", denied_key),
                    (403, {"detail": "Accès aux personnels interdit"}),
                )
            for name, referentiel in (("grades", EXPECTED_GRADES), ("unites", EXPECTED_UNITES)):
                self.assertEqual(self.request_snapshot(f"/{name}", f"cle-factice-{name}"), (200, referentiel))
            self.assertEqual(self.query(
                "SELECT json_build_array(g.stage, s.status, s.error_count, g.pull_date, "
                "g.run_id = (SELECT max(run_id) FROM transform_runs WHERE stage = 'gold')) "
                "FROM exploit AS e JOIN transform_runs AS g ON g.run_id = e.run_id "
                "JOIN transform_runs AS s ON s.run_id = g.parent_run_id "
                "WHERE e.table_name = 'personnels'"
            ), ["gold", "success", 0, PULL_DATE, True])

            si_rh.write_text(
                "nid,code_grade,code_unite,date_debut,date_fin\n"
                "NID-FICTIF-1,RH-G1,RH-U1,2027-01-01,2027-01-16\n"
                "NID-FICTIF-1,RH-G1,RH-U2,2027-01-16,2027-01-16\n",
                encoding="utf-8",
            )
            # Les deux affectations sont en cours le 16. Celle débutée le 16 prime.
            self.run_pull(sources, "2027-01-16")
            self.assertEqual(self.request_snapshot("/personnels", key), (
                200, [{"uid": "f.demo", "code_grade": "G1", "code_unite": "U2"}],
            ))

            self.run_pull(sources, "2027-01-17")
            self.assertEqual(self.request_snapshot("/personnels", key), (
                200, [{"uid": "f.demo", "code_grade": "G1", "code_unite": None}],
            ))


class SameDayGradesEndToEnd(GradesComposeCase):
    def assert_grade_label(self, label):
        status, grades = self.request_grades("cle-factice-grades")
        self.assertEqual(status, 200)
        self.assertEqual(grades, [{**EXPECTED_GRADES[0], "libelle": label}, EXPECTED_GRADES[1]])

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
            latest = self.ingestion_entries(pull_date)[-1]
            self.assertEqual(latest["content_hash"], hashlib.sha256(gouv.read_bytes()).hexdigest())
            self.assertEqual(self.query(
                "SELECT json_agg(i.ingestion_run_id) FROM transform_runs AS t "
                "JOIN transform_run_inputs AS i ON i.transform_run_id = t.run_id "
                "JOIN ingestion_runs AS b ON b.run_id = i.ingestion_run_id "
                f"WHERE t.status = 'rejected' AND t.pull_date = DATE '{pull_date}' "
                "AND b.source = 'gouv'"
            ), [latest["run_id"]])
            self.restore_original_and_assert(sources, pull_date, original, original_entries)


class RejectedPullCase(GradesComposeCase):
    next_date = "2027-01-16"

    def published_state(self):
        tables = {
            "silver.grades": "code",
            "silver.unites": "code",
            "silver.personnels": "nid",
            "silver.affectations": "nid, date_debut",
            "gold.grades": "code",
            "gold.unites": "code",
            "gold.personnels": "uid",
            "exploit": "table_name",
        }
        return (
            {table: self.query(f"SELECT json_agg(t ORDER BY {order}) FROM {table} AS t")
             for table, order in tables.items()},
            self.request_grades("cle-factice-grades"),
            self.request_snapshot("/unites", "cle-factice-unites"),
            self.request_snapshot("/personnels", "cle-factice-annuaire"),
        )

    def silver_run(self, status):
        runs = self.query(
            "SELECT coalesce(json_agg(t), '[]'::json) FROM transform_runs AS t WHERE stage = 'silver' "
            f"AND status = '{status}' AND pull_date = DATE '{self.next_date}'"
        )
        self.assertEqual(len(runs), 1)
        return runs[0]

    def assert_rejection(self, before, sources, error_count):
        run = self.silver_run("rejected")
        self.assertEqual(run["error_count"], error_count)
        self.assertEqual(self.published_state(), before)
        self.assertEqual(self.query(
            "SELECT count(*) FROM transform_runs WHERE stage = 'gold' "
            f"AND (parent_run_id = {run['run_id']} OR pull_date = DATE '{self.next_date}')"
        ), 0)
        inputs = self.assert_run_inputs(run["run_id"], sources.keys())
        bronze = self.bronze_objects()
        for source, contents in sources.items():
            entry = inputs[source]
            self.assertEqual(entry["pull_date"], self.next_date)
            self.assertEqual(entry["content_hash"], hashlib.sha256(contents).hexdigest())
            self.assertEqual(bytes.fromhex(bronze[entry["s3_path"]]), contents)
        rejects = self.query(
            "SELECT json_agg(r ORDER BY line_number) FROM rejects AS r "
            f"WHERE transform_run_id = {run['run_id']}"
        )
        self.assertEqual(len(rejects), error_count)
        for reject in rejects:
            self.assertTrue(reject["rule"])
            self.assertTrue(reject["detail"])
        return inputs, rejects


class InvalidExtractEndToEnd(RejectedPullCase):
    def test_conserve_la_publication_et_reprend_apres_correction(self):
        self.run_pull(SOURCES, PULL_DATE)
        before = self.published_state()
        invalid_lines = ["grade,G9,A9,", "inconnu,X1,A1,Type inconnu"]
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            gouv = sources / "gouv.csv"
            original = gouv.read_bytes()
            gouv.write_bytes(original + ("\n".join(invalid_lines) + "\n").encode())
            ldap = sources / "ldap.csv"
            ldap.write_bytes(ldap.read_bytes().replace(b"d.demo", b"d.revise"))
            invalid = {path.stem: path.read_bytes() for path in sources.glob("*.csv")}
            with self.assertRaisesRegex(RuntimeError, "Ligne Gouv invalide") as error:
                self.run_pull(sources, self.next_date)

            inputs, rejects = self.assert_rejection(before, invalid, error_count=2)
            self.assertIn(f"Run silver {rejects[0]['transform_run_id']} rejeté", str(error.exception))
            self.assertEqual(
                [(r["scope"], r["source"], r["ingestion_run_id"], r["line_number"], r["raw_line"])
                 for r in rejects],
                [("file", "gouv", inputs["gouv"]["run_id"], number, raw)
                 for number, raw in zip((6, 7), invalid_lines)],
            )
            self.assertEqual([r["rule"] for r in rejects], ["required_value", "unknown_type"])

            corrected = original.replace(b"Grade un", b"Grade corrige")
            gouv.write_bytes(corrected)
            self.run_pull(sources, self.next_date)
            selected = self.assert_run_inputs(self.silver_run("success")["run_id"], inputs.keys())
            self.assertEqual(selected["si_rh"], inputs["si_rh"])
            self.assertEqual(selected["ldap"], inputs["ldap"])
            self.assertEqual(selected["gouv"]["pull_date"], self.next_date)
            self.assertEqual(selected["gouv"]["content_hash"], hashlib.sha256(corrected).hexdigest())
            self.assertNotEqual(selected["gouv"]["run_id"], inputs["gouv"]["run_id"])
            bronze = self.bronze_objects()
            gouv_revisions = {key: bytes.fromhex(value) for key, value in bronze.items()
                              if key.startswith(f"gouv/{self.next_date}/")}
            self.assertEqual(gouv_revisions, {
                inputs["gouv"]["s3_path"]: invalid["gouv"],
                selected["gouv"]["s3_path"]: corrected,
            })
            self.assertEqual(self.request_grades("cle-factice-grades"), (
                200, [{**EXPECTED_GRADES[0], "libelle": "Grade corrige"}, EXPECTED_GRADES[1]],
            ))


class MissingExtractEndToEnd(RejectedPullCase):
    def test_conserve_la_publication_sans_reutiliser_gouv_de_la_veille(self):
        self.run_pull(SOURCES, PULL_DATE)
        before = self.published_state()
        original_bronze = self.bronze_objects()
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            (sources / "gouv.csv").unlink()
            si_rh = sources / "si_rh.csv"
            si_rh.write_bytes(si_rh.read_bytes().replace(b"RH-U1", b"RH-U2"))
            available = {path.stem: path.read_bytes() for path in sources.glob("*.csv")}
            with self.assertRaisesRegex(RuntimeError, "Extrait Gouv manquant"):
                self.run_pull(sources, self.next_date)

        _, rejects = self.assert_rejection(before, available, error_count=1)
        reject = rejects[0]
        self.assertEqual(reject["scope"], "missing_source")
        self.assertEqual(reject["rule"], "missing_source")
        self.assertEqual(reject["source"], "gouv")
        self.assertIsNone(reject["ingestion_run_id"])
        self.assertIsNone(reject["line_number"])
        self.assertIsNone(reject["raw_line"])
        bronze = self.bronze_objects()
        self.assertEqual(
            {key: value for key, value in bronze.items() if key.startswith("gouv/")},
            {key: value for key, value in original_bronze.items() if key.startswith("gouv/")},
        )


class LdapIdentityRejectCase(RejectedPullCase):
    def assert_ldap_duplicate(self, duplicate):
        self.run_pull(SOURCES, PULL_DATE)
        before = self.published_state()
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            ldap = sources / "ldap.csv"
            ldap.write_bytes(ldap.read_bytes() + duplicate + b"\n")
            extracts = {path.stem: path.read_bytes() for path in sources.glob("*.csv")}
            with self.assertRaisesRegex(RuntimeError, r"Run silver \d+ rejeté"):
                self.run_pull(sources, self.next_date)

        inputs, (reject,) = self.assert_rejection(before, extracts, error_count=1)
        self.assertEqual(
            (reject["scope"], reject["source"], reject["ingestion_run_id"],
             reject["rule"], reject["line_number"], reject["raw_line"]),
            ("file", "ldap", inputs["ldap"]["run_id"], "duplicate_ldap_identity", 3, duplicate.decode()),
        )
        self.assertIn("Relation NID–uid LDAP non unique", reject["detail"])


class DuplicateLdapNidEndToEnd(LdapIdentityRejectCase):
    def test_rejette_un_nid_lie_a_deux_uid(self):
        self.assert_ldap_duplicate(b"NID-DEMO-001,d.autre")


class DuplicateLdapUidEndToEnd(LdapIdentityRejectCase):
    def test_rejette_un_uid_lie_a_deux_nid(self):
        self.assert_ldap_duplicate(b"NID-DEMO-002,d.demo")


class MissingMappedUnitRejectCase(RejectedPullCase):
    def assert_gouv_reference_rejection(
        self, *, gouv_fragment: tuple[bytes, str] | None = None, replaces_grade=True, replaces_unit_u1=False,
        unit_u2_absent=True,
    ):
        self.run_pull(SOURCES, PULL_DATE)
        before = self.published_state()
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            gouv = sources / "gouv.csv"
            si_rh = sources / "si_rh.csv"
            gouv_contents, si_rh_contents, gouv_line = gouv_reference_extracts(
                gouv.read_bytes(), si_rh.read_bytes(), gouv_fragment=gouv_fragment,
                replaces_grade=replaces_grade, replaces_unit_u1=replaces_unit_u1,
            )
            gouv.write_bytes(gouv_contents)
            si_rh.write_bytes(si_rh_contents)
            extracts = {path.stem: path.read_bytes() for path in sources.glob("*.csv")}
            with self.assertRaisesRegex(RuntimeError, r"Run silver \d+ rejeté"):
                self.run_pull(sources, self.next_date)

        expected_count = int(unit_u2_absent) + int(gouv_fragment is not None)
        inputs, rejects = self.assert_rejection(before, extracts, error_count=expected_count)
        cross_source = [reject for reject in rejects if reject["scope"] == "cross_source"]
        expected_cross_source = [
            ("si_rh", inputs["si_rh"]["run_id"], 2, MISSING_UNIT_ASSIGNMENT.decode(),
             "unmapped_reference", MISSING_UNIT_DETAIL),
        ] if unit_u2_absent else []
        self.assertEqual(
            [(reject["source"], reject["ingestion_run_id"], reject["line_number"],
              reject["raw_line"], reject["rule"], reject["detail"]) for reject in cross_source],
            expected_cross_source,
        )
        if gouv_fragment is not None:
            raw, rule = gouv_fragment
            (reject,) = [reject for reject in rejects if reject["scope"] == "file"]
            self.assertEqual(
                (reject["source"], reject["ingestion_run_id"], reject["line_number"],
                 reject["raw_line"], reject["rule"]),
                ("gouv", inputs["gouv"]["run_id"], gouv_line, raw.split(b"\n", 1)[0].decode(), rule),
            )


class MissingMappedUnitEndToEnd(MissingMappedUnitRejectCase):
    def test_rejette_une_affectation_vers_une_unite_harmonisee_absente_de_gouv(self):
        self.assert_gouv_reference_rejection()


class MissingMappedUnitWithInvalidGradeEndToEnd(MissingMappedUnitRejectCase):
    def test_signale_aussi_l_unite_absente_si_un_grade_gouv_est_invalide(self):
        self.assert_gouv_reference_rejection(gouv_fragment=(b"grade,G1,A1,", "required_value"))

    def test_signale_aussi_l_unite_absente_si_la_ligne_du_grade_est_tronquee(self):
        self.next_date = "2027-01-17"
        self.assert_gouv_reference_rejection(gouv_fragment=(b"grade,G1,A1", "invalid_column_count"))

    def test_signale_aussi_l_unite_absente_si_le_libelle_du_grade_est_mal_quote(self):
        self.next_date = "2027-01-18"
        self.assert_gouv_reference_rejection(gouv_fragment=(b'grade,G1,A1,"Grade"x', "invalid_csv"))

    def test_signale_aussi_l_unite_absente_si_le_libelle_du_grade_est_trop_long(self):
        self.next_date = "2027-01-19"
        self.assert_gouv_reference_rejection(gouv_fragment=(b'"grade","G1",A1,' + b"X" * 131_073, "invalid_csv"))

    def test_signale_l_unite_absente_si_son_code_figure_sur_une_ligne_de_type_invalide(self):
        self.next_date = "2027-01-21"
        self.assert_gouv_reference_rejection(gouv_fragment=INVALID_GOUV_TYPE, replaces_grade=False)

    def test_signale_u2_absente_et_lit_u1_sur_la_ligne_suivante(self):
        self.next_date = "2027-01-23"
        self.assert_gouv_reference_rejection(gouv_fragment=U1_QUOTED_AFTER_INVALID_GRADE, replaces_unit_u1=True)

    def test_lit_les_deux_unites_apres_la_ligne_invalide(self):
        self.next_date = "2027-01-24"
        self.assert_gouv_reference_rejection(
            gouv_fragment=U2_AND_U1_AFTER_INVALID_GRADE, replaces_unit_u1=True, unit_u2_absent=False,
        )

    def test_lit_u2_sur_la_ligne_suivante(self):
        self.next_date = "2027-01-20"
        self.assert_gouv_reference_rejection(gouv_fragment=U2_AFTER_INVALID_GRADE, unit_u2_absent=False)

    def test_signale_u2_absente_et_lit_g1_sur_la_ligne_suivante(self):
        self.next_date = "2027-01-22"
        self.assert_gouv_reference_rejection(gouv_fragment=G1_AFTER_INVALID_GRADE)


class IndependentRejectsEndToEnd(RejectedPullCase):
    def test_signale_les_erreurs_independantes_sur_les_extraits_disponibles(self):
        self.run_pull(SOURCES, PULL_DATE)
        before = self.published_state()
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            gouv = sources / "gouv.csv"
            gouv.write_bytes(gouv.read_bytes() + b"grade,G9,A9,\ngrade,G9,,Grade neuf\n")
            ldap = sources / "ldap.csv"
            ldap.write_bytes(ldap.read_bytes() + (
                b"NID-DEMO-001,d.autre\nNID-DEMO-002,d.autre\nNID-DEMO-003,bad\xff\n"
            ))
            si_rh = sources / "si_rh.csv"
            si_rh.write_bytes(si_rh.read_bytes() + (
                b"NID-DEMO-002,,,invalide,\n"
                b"NID-DEMO-003,RH-ABSENT,,,\n"
                b"NID-DEMO-004,RH-G1,RH-U1,2027-01-01,\n"
                b"NID-DEMO-004,RH-G1,RH-U2,2027-01-01,invalide\n"
                b"NID-DEMO-005,RH-G1,RH-U1,2027-01-02,2027-01-01\n"
                b"NID-DEMO-005,RH-G1,RH-U2,2027-01-02,\n"
            ))
            extracts = {path.stem: path.read_bytes() for path in sources.glob("*.csv")}
            with self.assertRaisesRegex(RuntimeError, "Ligne Gouv invalide"):
                self.run_pull(sources, self.next_date)

        _, rejects = self.assert_rejection(before, extracts, error_count=14)
        self.assertCountEqual(
            [(r["source"], r["line_number"], r["scope"], r["rule"]) for r in rejects],
            [
                ("gouv", 6, "file", "required_value"),
                ("gouv", 7, "file", "required_value"),
                ("gouv", 7, "file", "duplicate_code"),
                ("ldap", 3, "file", "duplicate_ldap_identity"),
                ("ldap", 4, "file", "duplicate_ldap_identity"),
                ("ldap", 5, "file", "invalid_text"),
                ("si_rh", 3, "file", "required_personnel_fields"),
                ("si_rh", 3, "file", "required_unite"),
                ("si_rh", 3, "file", "invalid_date"),
                ("si_rh", 4, "cross_source", "unmapped_reference"),
                ("si_rh", 6, "file", "invalid_date"),
                ("si_rh", 6, "file", "duplicate_affectation_start"),
                ("si_rh", 7, "file", "invalid_date_range"),
                ("si_rh", 8, "file", "duplicate_affectation_start"),
            ],
        )


class BronzeIngestionCase(GradesComposeCase):
    @contextmanager
    def pause_pull_before_ldap(self, executor, pull_date):
        # Le fichier source bloque le pull jusqu'à ce que le test fournisse ses octets.
        with TemporaryDirectory() as temp_dir:
            sources = copytree(SOURCES, Path(temp_dir) / "sources")
            ldap = sources / "ldap.csv"
            contents = ldap.read_bytes()
            ldap.unlink()
            os.mkfifo(ldap)
            pull = executor.submit(self.run_pull, sources, pull_date)
            deadline = monotonic() + 30
            while True:
                try:
                    writer = os.open(ldap, os.O_WRONLY | os.O_NONBLOCK)
                    break
                except OSError as error:
                    if error.errno != errno.ENXIO:
                        raise
                    if pull.done():
                        pull.result()
                        self.fail("Le pull s'est terminé sans lire l'extrait LDAP")
                    if monotonic() >= deadline:
                        self.fail("Le pull n'a pas ouvert l'extrait LDAP")
                    sleep(0.1)
            with os.fdopen(writer, "wb") as stream:
                try:
                    yield pull
                finally:
                    stream.write(contents)


class DatedBronzeIngestionEndToEnd(GradesComposeCase):
    def test_relance_du_meme_jour_puis_pull_du_lendemain(self):
        self.run_pull(SOURCES, PULL_DATE)
        published = self.request_grades("cle-factice-grades")
        self.assertEqual(published, (200, EXPECTED_GRADES))
        first_entries = self.assert_bronze_ingestion(PULL_DATE)

        self.run_pull(SOURCES, PULL_DATE)
        self.assertEqual(self.request_grades("cle-factice-grades"), published)
        self.assertEqual(self.assert_bronze_ingestion(PULL_DATE), first_entries)

        next_date = "2027-01-16"
        before = self.exploit_by_table()
        etags = {
            table: self.request_snapshot_bytes(f"/{table}", key)[1]["ETag"]
            for table, key in API_KEYS_BY_GOLD_TABLE.items()
        }
        self.run_pull(SOURCES, next_date)
        after = self.exploit_by_table()
        entries = self.assert_bronze_ingestion(PULL_DATE, next_date)
        self.assertEqual(entries[:3], first_entries)
        self.assertEqual(
            {entry["source"]: entry["content_hash"] for entry in entries[3:]},
            {entry["source"]: entry["content_hash"] for entry in first_entries},
        )
        self.assertEqual(self.request_grades("cle-factice-grades"), published)

        for table in API_KEYS_BY_GOLD_TABLE:
            with self.subTest(table=table):
                self.assertGreater(
                    datetime.fromisoformat(after[table]["last_updated_at"]),
                    datetime.fromisoformat(before[table]["last_updated_at"]),
                )
                self.assertEqual(after[table]["content_hash"], before[table]["content_hash"])
                etag = etags[table]
                self.assertEqual(etag, f'W/"{before[table]["content_hash"]}"')
                self.assert_not_modified(table, etag)

    def exploit_by_table(self):
        return self.query("SELECT json_object_agg(e.table_name, row_to_json(e)) FROM exploit e")


class ConcurrentGoldPublicationEndToEnd(GradesComposeCase):
    def wait_for_lock(self, table, mode, *, granted=False, operation=None):
        deadline = monotonic() + 30
        while monotonic() < deadline:
            if self.query(
                f"SELECT to_json(EXISTS (SELECT FROM pg_locks WHERE relation = '{table}'::regclass "
                f"AND mode = '{mode}' AND granted = {str(granted).lower()}))"
            ):
                return
            if operation is not None and operation.done():
                operation.result()
                self.fail(f"L’opération s’est terminée avant le verrou {mode} sur {table}")
            sleep(0.1)
        self.fail(f"Verrou {mode} sur {table} non observé")

    def test_le_corps_et_l_etag_restent_coherents_pendant_la_publication(self):
        self.run_pull(SOURCES, PULL_DATE)
        key = API_KEYS_BY_GOLD_TABLE["personnels"]
        status, headers, before_body = self.request_snapshot_bytes("/personnels", key)
        before_etag = headers["ETag"]
        self.assertEqual((status, json.loads(before_body)), (
            200, [{"uid": "d.demo", "code_grade": "G1", "code_unite": "U1"}],
        ))
        self.assertIsNotNone(before_etag)
        before_refs = {
            table: self.request_snapshot_bytes(f"/{table}", API_KEYS_BY_GOLD_TABLE[table])[1]["ETag"]
            for table in ("grades", "unites")
        }

        # Le verrou de table force la lecture gold à attendre la fin de la publication.
        self.compose(
            "exec", "-T", "db", "psql", "-X", "-v", "ON_ERROR_STOP=1",
            "-U", "datafan", "-d", "datafan", "-c",
            """CREATE FUNCTION lock_gold_personnels() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN
                    LOCK TABLE gold.personnels IN ACCESS EXCLUSIVE MODE;
                    RETURN NULL;
                END;
                $$;
                CREATE TRIGGER lock_gold_personnels BEFORE DELETE ON gold.personnels
                FOR EACH STATEMENT EXECUTE FUNCTION lock_gold_personnels();""",
        )
        with TemporaryDirectory() as directory, ThreadPoolExecutor(max_workers=2) as executor:
            sources = copytree(SOURCES, Path(directory) / "sources")
            si_rh = sources / "si_rh.csv"
            si_rh.write_text(si_rh.read_text(encoding="utf-8").replace("RH-U1", "RH-U2"), encoding="utf-8")
            with subprocess.Popen(
                ["docker", "compose", "-p", self.project, "exec", "-T", "db", "psql",
                 "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", "datafan", "-d", "datafan"],
                cwd=ROOT, env=self.env, stdin=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            ) as blocker:
                # SHARE autorise la lecture du hash mais bloque l'écriture d'exploit.
                assert blocker.stdin is not None
                blocker.stdin.write("BEGIN; LOCK TABLE exploit IN SHARE MODE;\n")
                blocker.stdin.flush()
                try:
                    self.wait_for_lock("exploit", "ShareLock", granted=True)
                    pull = executor.submit(self.run_pull, sources, "2027-01-17")
                    self.wait_for_lock("exploit", "RowExclusiveLock", operation=pull)
                    reading = executor.submit(self.request_snapshot_bytes, "/personnels", key)
                    self.wait_for_lock("gold.personnels", "AccessShareLock", operation=reading)
                finally:
                    _, errors = blocker.communicate("ROLLBACK;\n", timeout=10)
                    self.assertEqual(blocker.returncode, 0, errors)
            pull.result(timeout=60)
            concurrent_status, concurrent_headers, concurrent_body = reading.result(timeout=15)

        status, headers, after_body = self.request_snapshot_bytes(
            "/personnels", key, if_none_match=before_etag,
        )
        new_hash = self.query("SELECT to_json(content_hash) FROM exploit WHERE table_name = 'personnels'")
        after_etag = headers["ETag"]
        self.assertEqual((status, after_etag), (200, f'W/"{new_hash}"'))
        self.assertNotEqual(after_etag, before_etag)
        self.assertEqual(json.loads(after_body), [{"uid": "d.demo", "code_grade": "G1", "code_unite": "U2"}])
        self.assertEqual(self.query(
            "SELECT json_build_array((SELECT code_unite FROM silver.affectations), "
            "(SELECT code_unite FROM gold.personnels))"
        ), ["U2", "U2"])
        self.assertEqual(
            (concurrent_status, concurrent_headers["ETag"], concurrent_body),
            (200, before_etag, before_body),
        )
        for table, etag in before_refs.items():
            with self.subTest(table=table):
                self.assertIsNotNone(etag)
                self.assert_not_modified(table, etag)


class ConcurrentBronzeIngestionCase(BronzeIngestionCase):
    def run_concurrent_pulls(self, pull_date, *, second_lock_timeout_ms=None):
        container_name = f"{self.project}-pull-concurrent"
        state_command = [
            "docker", "ps", "--all", "--filter", f"name=^/{container_name}$", "--format", "{{.State}}",
        ]
        # Pour provoquer l'échec, laisser le premier pull bloqué jusqu'à la sortie du second.
        observed_states = ("exited",) if second_lock_timeout_ms else ("running", "exited")
        with ThreadPoolExecutor(max_workers=2) as executor:
            with self.pause_pull_before_ldap(executor, pull_date) as first:
                second = executor.submit(
                    self.run_pull, SOURCES, pull_date, container_name=container_name,
                    lock_timeout_ms=second_lock_timeout_ms,
                )
                deadline = monotonic() + 30
                # Le conteneur reste observable même si le second pull se termine entre deux contrôles.
                while True:
                    second_finished = second.done()
                    state = subprocess.check_output(state_command, env=self.env, text=True, timeout=10).strip()
                    if state in observed_states:
                        break
                    if second_finished:
                        second.result()
                        self.fail("Le second conteneur n'a pas démarré")
                    if monotonic() >= deadline:
                        self.fail("Le second pull n'a pas démarré pendant le premier")
                    sleep(0.1)
                self.assertFalse(first.done())
            failures = []
            for attempt in (first, second):
                try:
                    attempt.result(timeout=60)
                except RuntimeError as error:
                    failures.append(error)

        if failures:
            self.run_pull(SOURCES, pull_date)
        return failures


class ConcurrentBronzeIngestionEndToEnd(ConcurrentBronzeIngestionCase):
    def test_deux_pulls_concurrents_partagent_les_memes_ingestions(self):
        pull_date = "2027-01-17"
        self.run_concurrent_pulls(pull_date)
        self.assert_bronze_ingestion(pull_date)
        self.assertEqual(self.request_grades("cle-factice-grades"), (200, EXPECTED_GRADES))


class FailedConcurrentBronzeIngestionEndToEnd(ConcurrentBronzeIngestionCase):
    def test_relance_apres_un_echec_concurrent_deja_termine(self):
        pull_date = "2027-01-19"
        failures = self.run_concurrent_pulls(pull_date, second_lock_timeout_ms=250)

        self.assertEqual(len(failures), 1)
        self.assertRegex(str(failures[0]), r"psycopg\.errors\.LockNotAvailable: .*lock timeout")
        self.assertEqual(self.query(
            "SELECT count(*) FROM transform_runs "
            f"WHERE pull_date = DATE '{pull_date}' AND stage = 'gold' AND status = 'success'"
        ), 2)  # Une publication pour le premier pull et une pour la relance.
        self.assert_bronze_ingestion(pull_date)
        self.assertEqual(self.request_grades("cle-factice-grades"), (200, EXPECTED_GRADES))


class InterruptedBronzeIngestionEndToEnd(BronzeIngestionCase):
    def test_relance_apres_une_coupure_postgresql_pendant_le_pull(self):
        pull_date = "2027-01-18"
        with ThreadPoolExecutor(max_workers=1) as executor:
            with self.pause_pull_before_ldap(executor, pull_date) as pull:
                self.compose("stop", "db")
            with self.assertRaises(RuntimeError):
                pull.result(timeout=60)

        self.compose("up", "-d", "--wait", "db")
        entries = self.query("SELECT coalesce(json_agg(i), '[]'::json) FROM ingestion_runs AS i")
        objects = self.bronze_objects()
        for entry in entries:
            self.assertIn(entry["s3_path"], objects)
            self.assertNotEqual(entry["status"], "failed")
        self.assertEqual(self.query("SELECT count(*) FROM transform_runs WHERE status = 'failed'"), 0)

        self.run_pull(SOURCES, pull_date)
        recovered = self.assert_bronze_ingestion(pull_date)
        for entry in entries:
            self.assertIn(entry, recovered)
        recovered_objects = self.bronze_objects()
        self.assertEqual({key: recovered_objects[key] for key in objects}, objects)
        self.assertEqual(self.request_grades("cle-factice-grades"), (200, EXPECTED_GRADES))




class ReplayLineageEndToEnd(GradesComposeCase):
    def test_rejoue_le_bronze_et_reconstruit_le_gold(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            sources = root / 'sources'
            copytree(SOURCES, sources)
            si_rh = sources / 'si_rh.csv'
            si_rh.write_text(si_rh.read_text().replace('RH-G1', 'RH-NOUVEAU'))
            with self.assertRaises(RuntimeError):
                self.run_pull(sources, PULL_DATE)
            rejected = self.query("SELECT row_to_json(t) FROM transform_runs t WHERE stage = 'silver'")
            self.assertEqual((rejected['status'], rejected['mapping_version']), ('rejected', 'gouv-si-rh-v1'))
            inputs = self.assert_run_inputs(rejected['run_id'], ['gouv', 'si_rh', 'ldap'])
            self.assertEqual(self.query(f"SELECT count(*) FROM transform_run_inputs WHERE transform_run_id = {rejected['run_id']}"), 3)
            diagnostics = self.query("SELECT json_agg(detail) FROM rejects")
            self.assertTrue(any('RH-NOUVEAU' in detail for detail in diagnostics))
            bronze = self.bronze_objects()
            mapping = json.loads((ROOT / 'datafan' / 'mappings.json').read_text())
            mapping['version'] = 'gouv-si-rh-v2'
            mapping['grades']['RH-NOUVEAU'] = 'G1'
            mapping_file = root / 'mappings.json'
            mapping_file.write_text(json.dumps(mapping))
            self.compose('run', '--rm', '--no-deps', '-T', '-v',
                         f'{mapping_file}:/app/datafan/mappings.json:ro', 'api',
                         'python', '-m', 'datafan.pipeline', '--date', PULL_DATE, '--replay')
            silver = self.query("SELECT row_to_json(t) FROM transform_runs t WHERE stage = 'silver' AND status = 'success'")
            self.assertEqual(silver['mapping_version'], 'gouv-si-rh-v2')
            replay_inputs = self.assert_run_inputs(silver['run_id'], ['gouv', 'si_rh', 'ldap'])
            self.assertEqual(inputs, replay_inputs)
            self.assertEqual(self.query(f"SELECT count(*) FROM transform_run_inputs WHERE transform_run_id = {silver['run_id']}"), 3)
            self.assertEqual(bronze, self.bronze_objects())
            self.assertEqual(self.query('SELECT count(*) FROM ingestion_runs'), 3)
            for entry in inputs.values():
                self.assertEqual(hashlib.sha256(bytes.fromhex(bronze[entry['s3_path']])).hexdigest(), entry['content_hash'])
            self.assertEqual(self.request_snapshot('/personnels', 'cle-factice-annuaire'),
                             (200, [{'uid': 'd.demo', 'code_grade': 'G1', 'code_unite': 'U1'}]))
            before = self.query("SELECT json_agg(row_to_json(e) ORDER BY table_name) FROM exploit e")
            self.assertEqual(len(before), 3)
            gold_id = before[0]['run_id']
            self.assertTrue(all(row['run_id'] == gold_id for row in before))
            gold = self.query(f"SELECT row_to_json(t) FROM transform_runs t WHERE run_id = {gold_id}")
            self.assertEqual((gold['stage'], gold['status'], gold['parent_run_id'], gold['mapping_version']),
                             ('gold', 'success', silver['run_id'], None))
            gold_data = self.query("SELECT json_build_array((SELECT json_agg(g ORDER BY code) FROM gold.grades g), (SELECT json_agg(u ORDER BY code) FROM gold.unites u), (SELECT json_agg(p ORDER BY uid) FROM gold.personnels p))")
            counts = self.query("SELECT json_build_array((SELECT count(*) FROM ingestion_runs), (SELECT count(*) FROM transform_runs WHERE stage = 'silver'), (SELECT count(*) FROM transform_runs WHERE stage = 'gold'))")
            self.assertEqual(self.query("WITH g AS (DELETE FROM gold.grades RETURNING 1), u AS (DELETE FROM gold.unites RETURNING 1), p AS (DELETE FROM gold.personnels RETURNING 1) SELECT json_build_array((SELECT count(*) FROM g), (SELECT count(*) FROM u), (SELECT count(*) FROM p))"), [2, 2, 1])
            self.compose('run', '--rm', '--no-deps', '-T', 'api', 'python', '-m', 'datafan.pipeline', '--gold-only')
            after = self.query("SELECT json_agg(row_to_json(e) ORDER BY table_name) FROM exploit e")
            self.assertEqual([x['content_hash'] for x in before], [x['content_hash'] for x in after])
            self.assertEqual(gold_data, self.query("SELECT json_build_array((SELECT json_agg(g ORDER BY code) FROM gold.grades g), (SELECT json_agg(u ORDER BY code) FROM gold.unites u), (SELECT json_agg(p ORDER BY uid) FROM gold.personnels p))"))
            new_gold_id = after[0]['run_id']
            self.assertNotEqual(gold_id, new_gold_id)
            self.assertTrue(all(row['run_id'] == new_gold_id for row in after))
            new_gold = self.query(f"SELECT row_to_json(t) FROM transform_runs t WHERE run_id = {new_gold_id}")
            self.assertEqual((new_gold['stage'], new_gold['status'], new_gold['parent_run_id']), ('gold', 'success', silver['run_id']))
            self.assertEqual(self.query("SELECT json_build_array((SELECT count(*) FROM ingestion_runs), (SELECT count(*) FROM transform_runs WHERE stage = 'silver'), (SELECT count(*) FROM transform_runs WHERE stage = 'gold'))"), [counts[0], counts[1], counts[2] + 1])


class ReplayMissingSourceEndToEnd(RejectedPullCase):
    def test_rejoue_uniquement_les_entrees_du_run_rejete(self):
        self.run_pull(SOURCES, PULL_DATE)
        before = self.published_state()
        bronze = self.bronze_objects()
        with TemporaryDirectory() as directory:
            sources = Path(directory) / "sources"
            copytree(SOURCES, sources)
            (sources / "gouv.csv").unlink()
            with self.assertRaises(RuntimeError):
                self.run_pull(sources, PULL_DATE)
            rejected = self.query(
                "SELECT row_to_json(t) FROM transform_runs t "
                "WHERE stage = 'silver' AND status = 'rejected'"
            )
            original_inputs = self.assert_run_inputs(rejected["run_id"], ["si_rh", "ldap"])
            self.assertEqual(self.query(
                f"SELECT count(*) FROM transform_run_inputs WHERE transform_run_id = {rejected['run_id']}"
            ), 2)
            with self.assertRaises(RuntimeError):
                self.compose("run", "--rm", "--no-deps", "-T", "api", "python", "-m",
                             "datafan.pipeline", "--date", PULL_DATE, "--replay")
            runs = self.query(
                "SELECT json_agg(t ORDER BY run_id) FROM transform_runs t "
                "WHERE stage = 'silver' AND status = 'rejected'"
            )
            self.assertEqual(len(runs), 2)
            replay = runs[-1]
            self.assertEqual(self.assert_run_inputs(replay["run_id"], ["si_rh", "ldap"]), original_inputs)
            self.assertEqual(self.query(
                f"SELECT count(*) FROM transform_run_inputs WHERE transform_run_id = {replay['run_id']}"
            ), 2)
            self.assertEqual(self.query(
                "SELECT json_agg(json_build_array(scope, source, rule)) FROM rejects "
                f"WHERE transform_run_id = {replay['run_id']}"
            ), [["missing_source", "gouv", "missing_source"]])
            self.assertEqual(self.bronze_objects(), bronze)
            self.assertEqual(self.query("SELECT count(*) FROM ingestion_runs"), 3)
            self.assertEqual(self.published_state(), before)
            self.assertEqual(self.query("SELECT count(*) FROM transform_runs WHERE stage = 'gold'"), 1)


if __name__ == "__main__":
    unittest.main()
