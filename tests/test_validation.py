import unittest

from datafan.personnels import read_ldap, read_si_rh
from datafan.validation import Reject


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
