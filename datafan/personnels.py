import csv
from datetime import date
import io


SI_RH_COLUMNS = ("nid", "code_grade", "code_unite", "date_debut", "date_fin")
LDAP_COLUMNS = ("nid", "uid")


def read_rows(contents: bytes, source: str, columns: tuple[str, ...]):
    reader = csv.reader(io.StringIO(contents.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != list(columns):
        raise ValueError(f"En-tête {source} attendu : {','.join(columns)}")
    for row in reader:
        if not row:
            continue
        if len(row) != len(columns):
            raise ValueError(f"Ligne {source} invalide : {reader.line_num}")
        yield reader.line_num, row


def read_ldap(contents: bytes) -> dict[str, str]:
    comptes = {}
    uids = set()
    for line, (nid, uid) in read_rows(contents, "LDAP", LDAP_COLUMNS):
        if not nid:
            continue
        if not uid:
            raise ValueError(f"uid LDAP manquant à la ligne {line}")
        if nid in comptes or uid in uids:
            raise ValueError(f"Relation NID–uid LDAP non unique à la ligne {line}")
        comptes[nid] = uid
        uids.add(uid)
    return comptes


def harmonize(code, table, mappings, referentiels, line):
    harmonized = mappings[table].get(code)
    if harmonized not in referentiels[table]:
        raise ValueError(f"Code SI RH {code!r} sans correspondance Gouv dans {table}, ligne {line}")
    return harmonized


def read_si_rh(contents: bytes, comptes, mappings, referentiels):
    personnels = {}
    affectations = []
    debuts_affectations = set()
    for line, (nid, grade, unite, debut, fin) in read_rows(contents, "SI RH", SI_RH_COLUMNS):
        if not nid or not grade:
            raise ValueError(f"NID ou grade SI RH manquant à la ligne {line}")
        code_grade = harmonize(grade, "grades", mappings, referentiels, line)
        personnel = (nid, comptes.get(nid), code_grade)
        if personnels.setdefault(nid, personnel) != personnel:
            raise ValueError(f"Grades SI RH incompatibles à la ligne {line}")

        if not (unite or debut or fin):
            continue
        code_unite = harmonize(unite, "unites", mappings, referentiels, line)
        try:
            date_debut = date.fromisoformat(debut)
            date_fin = date.fromisoformat(fin) if fin else None
        except ValueError as error:
            raise ValueError(f"Date d’affectation SI RH invalide à la ligne {line}") from error
        if date_debut.isoformat() != debut or (date_fin is not None and date_fin.isoformat() != fin):
            raise ValueError(f"Date d’affectation SI RH au format AAAA-MM-JJ attendue à la ligne {line}")
        if date_fin is not None and date_fin < date_debut:
            raise ValueError(f"Fin d’affectation SI RH antérieure au début à la ligne {line}")
        debut_affectation = (nid, date_debut)
        if debut_affectation in debuts_affectations:
            raise ValueError(f"Date de début d’affectation SI RH en double à la ligne {line}")
        debuts_affectations.add(debut_affectation)
        affectations.append((nid, code_unite, date_debut, date_fin))

    return personnels.values(), affectations
