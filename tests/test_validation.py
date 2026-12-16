import json
from pathlib import Path
import unittest

from datafan.gouv import read_referentiels
from datafan.personnels import read_ldap, read_si_rh
from datafan.validation import Reject
from tests.gouv_rejection_cases import (
    G1_AFTER_INVALID_GRADE, INVALID_GOUV_TYPE, MISSING_UNIT_ASSIGNMENT, MISSING_UNIT_DETAIL,
    U1_AFTER_INVALID_GRADE, U1_QUOTED_AFTER_INVALID_GRADE, U2_AFTER_INVALID_GRADE, U2_AND_U1_AFTER_INVALID_GRADE,
    gouv_reference_extracts,
)


class GouvReferenceValidation(unittest.TestCase):
    def test_un_code_mal_quote_ne_masque_pas_la_ligne_suivante(self):
        rejects: list[Reject] = []
        referentiels, codes = read_referentiels(
            b'type,code,abreviation,libelle\n'
            b'grade,"G9,A9,Grade neuf\n'
            b'grade,G1,A1,Grade un\n',
            rejects,
        )
        self.assertEqual(referentiels["grades"], {"G1": ("G1", "A1", "Grade un")})
        read_si_rh(
            b"nid,code_grade,code_unite,date_debut,date_fin\n"
            b"NID-DEMO-001,RH-G1,RH-U2,2027-01-01,\n",
            {}, {"grades": {"RH-G1": "G1"}, "unites": {"RH-U2": "U2"}}, codes, rejects,
        )
        self.assertEqual(
            [(r.source, r.rule, r.line_number, r.raw_line) for r in rejects],
            [
                ("gouv", "invalid_csv", 2, 'grade,"G9,A9,Grade neuf'),
                ("si_rh", "unmapped_reference", 2, MISSING_UNIT_ASSIGNMENT.decode()),
            ],
        )
        self.assertEqual(rejects[1].detail, MISSING_UNIT_DETAIL)

    def test_un_libelle_multiligne_ferme_est_invalide_meme_sous_la_limite_de_taille(self):
        for size in (1, 131_073):
            with self.subTest(taille=size):
                tail = b"x" * size + b'"'
                rejects: list[Reject] = []
                referentiels, codes = read_referentiels(
                    b'type,code,abreviation,libelle\r\n'
                    b'grade,G9,A9,"Grade neuf\r\n'
                    b'grade,G1,A1,Grade un\r\n'
                    + tail,
                    rejects,
                )
                self.assertEqual(referentiels["grades"], {"G1": ("G1", "A1", "Grade un")})
                self.assertEqual(len(rejects), 2)
                self.assertEqual(
                    (rejects[0].rule, rejects[0].line_number, rejects[0].raw_line),
                    ("invalid_csv", 2, 'grade,G9,A9,"Grade neuf'),
                )
                self.assertEqual(
                    (rejects[1].rule, rejects[1].line_number, rejects[1].raw_line == tail.decode()),
                    ("invalid_column_count" if size == 1 else "invalid_csv", 4, True),
                )
                read_si_rh(
                    b"nid,code_grade,code_unite,date_debut,date_fin\n" + MISSING_UNIT_ASSIGNMENT + b"\n",
                    {}, {"grades": {"RH-G1": "G1"}, "unites": {"RH-U2": "U2"}}, codes, rejects,
                )
                self.assertEqual(rejects[2:], [
                    Reject("si_rh", "unmapped_reference", MISSING_UNIT_DETAIL,
                           "cross_source", 2, MISSING_UNIT_ASSIGNMENT.decode()),
                ])

    def test_signale_exactement_les_rejets_gouv_et_si_rh(self):
        root = Path(__file__).resolve().parents[1]
        sources = root / "examples" / "extraits"
        gouv = (sources / "gouv.csv").read_bytes()
        si_rh = (sources / "si_rh.csv").read_bytes()
        mappings = json.loads((root / "datafan" / "mappings.json").read_text())
        missing_u2 = Reject(
            "si_rh", "unmapped_reference", MISSING_UNIT_DETAIL,
            "cross_source", 2, MISSING_UNIT_ASSIGNMENT.decode(),
        )
        cases = (
            ("U2 sur la ligne suivante", U2_AFTER_INVALID_GRADE, True, False, 4, []),
            ("type invalide", INVALID_GOUV_TYPE, False, False, 5, [missing_u2]),
            ("G1 sur la ligne suivante", G1_AFTER_INVALID_GRADE, True, False, 4, [missing_u2]),
            ("U1 sans guillemets", U1_AFTER_INVALID_GRADE, True, True, 3, [missing_u2]),
            ("U1 avec guillemets", U1_QUOTED_AFTER_INVALID_GRADE, True, True, 3, [missing_u2]),
            ("U2 puis U1", U2_AND_U1_AFTER_INVALID_GRADE, True, True, 3, []),
        )
        for name, gouv_fragment, replaces_grade, replaces_unit_u1, line, cross_source in cases:
            with self.subTest(cas=name):
                gouv_contents, si_rh_contents, _ = gouv_reference_extracts(
                    gouv, si_rh, gouv_fragment=gouv_fragment,
                    replaces_grade=replaces_grade, replaces_unit_u1=replaces_unit_u1,
                )
                rejects: list[Reject] = []
                _, codes_gouv = read_referentiels(gouv_contents, rejects)
                read_si_rh(si_rh_contents, {}, mappings, codes_gouv, rejects)
                raw, rule = gouv_fragment
                detail = (
                    f"Syntaxe CSV Gouv invalide à la ligne {line} : unexpected end of data" if rule == "invalid_csv"
                    else f"Ligne Gouv invalide à la ligne {line} : type attendu grade ou unite"
                )
                self.assertEqual(rejects, [
                    Reject("gouv", rule, detail, "file", line, raw.split(b"\n", 1)[0].decode()),
                    *cross_source,
                ])


class AffectationsValidation(unittest.TestCase):
    def test_signale_la_fin_invalide_et_le_doublon_dans_les_deux_ordres(self):
        header = "nid,code_grade,code_unite,date_debut,date_fin\n"
        affectation = "NID-FICTIF,G1,U1,2027-01-01,"
        mappings = {"grades": {"G1": "G1"}, "unites": {"U1": "U1"}}
        referentiels = {
            "grades": {"G1": ("G1", "G1", "Grade un")},
            "unites": {"U1": ("U1", "U1", "Unité un")},
        }
        cases = (
            ("invalide", "invalid_date"),
            ("20270102", "invalid_date"),
            ("2026-12-31", "invalid_date_range"),
        )
        for fin, rule in cases:
            for invalid_line in (2, 3):
                with self.subTest(fin=fin, ligne_invalide=invalid_line):
                    rows = [affectation, affectation]
                    rows[invalid_line - 2] += fin
                    contents = (header + "\n".join(rows) + "\n").encode()
                    rejects: list[Reject] = []
                    read_si_rh(contents, {}, mappings, referentiels, rejects)
                    self.assertCountEqual(
                        [(r.source, r.scope, r.rule, r.line_number, r.raw_line) for r in rejects],
                        [
                            ("si_rh", "file", rule, invalid_line, affectation + fin),
                            ("si_rh", "file", "duplicate_affectation_start", 3, rows[1]),
                        ],
                    )


class LdapValidation(unittest.TestCase):
    def test_signale_le_uid_manquant_et_le_doublon_dans_les_deux_ordres(self):
        cases = (
            (b"NID-FICTIF,\nNID-FICTIF,f.demo\n", 2),
            (b"NID-FICTIF,f.demo\nNID-FICTIF,\n", 3),
        )
        for rows, invalid_line in cases:
            with self.subTest(ligne_invalide=invalid_line):
                rejects: list[Reject] = []
                read_ldap(b"nid,uid\n" + rows, rejects)
                self.assertCountEqual(
                    [(r.source, r.scope, r.rule, r.line_number) for r in rejects],
                    [
                        ("ldap", "file", "required_uid", invalid_line),
                        ("ldap", "file", "duplicate_ldap_identity", 3),
                    ],
                )
