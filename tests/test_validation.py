import json
from pathlib import Path
import unittest

from datafan.gouv import read_referentiels
from datafan.personnels import read_ldap, read_si_rh
from datafan.validation import Reject
from tests.gouv_rejection_cases import (
    INVALID_GOUV_TYPE, MISSING_UNIT_ASSIGNMENT, MISSING_UNIT_DETAIL, SWALLOWED_GRADE,
    SWALLOWED_QUOTED_UNIT, SWALLOWED_UNIT_AFTER_LABEL_TEXT, UNIT_IN_GRADE_LABEL, UNQUOTED_UNIT_CONTINUATION,
    missing_unit_extracts,
)


class GouvReferenceValidation(unittest.TestCase):
    def test_signale_exactement_les_rejets_gouv_et_si_rh(self):
        root = Path(__file__).resolve().parents[1]
        sources = root / "examples" / "extraits"
        gouv = (sources / "gouv.csv").read_bytes()
        si_rh = (sources / "si_rh.csv").read_bytes()
        mappings = json.loads((root / "datafan" / "mappings.json").read_text())
        unterminated = "unexpected end of data"
        quote_error = "',' expected after '\"'"
        missing_u1 = Reject(
            "si_rh", "unmapped_reference",
            "Code SI RH 'RH-U1' harmonisé en 'U1', absent de Gouv dans unites, ligne 3",
            "cross_source", 3, "NID-DEMO-001,RH-G1,RH-U1,2027-01-02,",
        )
        cases = (
            ("texte dans le libellé", UNIT_IN_GRADE_LABEL, True, False, 4, unterminated, []),
            ("type invalide", INVALID_GOUV_TYPE, False, False, 5, None, []),
            ("grade absorbé", SWALLOWED_GRADE, True, False, 4, unterminated, []),
            ("unité sans guillemets dans le libellé", UNQUOTED_UNIT_CONTINUATION,
             True, True, 3, unterminated, [missing_u1]),
            ("unité entre guillemets absorbée", SWALLOWED_QUOTED_UNIT, True, True, 3, quote_error, []),
            ("texte avant l’unité absorbée", SWALLOWED_UNIT_AFTER_LABEL_TEXT, True, True, 3, quote_error, []),
        )
        for name, invalid_row, replaces_grade, swallowed_unit, line, csv_error, extra_rejects in cases:
            with self.subTest(cas=name):
                gouv_contents, si_rh_contents, _ = missing_unit_extracts(
                    gouv, si_rh, invalid_row=invalid_row,
                    replaces_grade=replaces_grade, swallowed_unit=swallowed_unit,
                )
                rejects: list[Reject] = []
                _, codes_gouv = read_referentiels(gouv_contents, rejects)
                read_si_rh(si_rh_contents, {}, mappings, codes_gouv, rejects)
                raw, rule = invalid_row
                detail = (
                    f"Syntaxe CSV Gouv invalide à la ligne {line} : {csv_error}" if csv_error
                    else f"Ligne Gouv invalide à la ligne {line} : type attendu grade ou unite"
                )
                self.assertEqual(rejects, [
                    Reject("gouv", rule, detail, "file", line, raw.decode()),
                    Reject("si_rh", "unmapped_reference", MISSING_UNIT_DETAIL,
                           "cross_source", 2, MISSING_UNIT_ASSIGNMENT.decode()),
                    *extra_rejects,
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
