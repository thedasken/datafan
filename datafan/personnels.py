from datetime import date

from datafan.validation import CsvRow, Reject, read_rows


SI_RH_COLUMNS = ("nid", "code_grade", "code_unite", "date_debut", "date_fin")
LDAP_COLUMNS = ("nid", "uid")


def read_ldap(contents: bytes, rejects: list[Reject]) -> dict[str, str]:
    comptes = {}
    nids = set()
    uids = set()
    for row in read_rows(contents, "ldap", LDAP_COLUMNS, rejects):
        nid, uid = row.values
        if not nid:
            continue
        duplicate = nid in nids or uid in uids
        nids.add(nid)
        if uid:
            uids.add(uid)
        else:
            rejects.append(row.reject("required_uid", f"uid LDAP manquant à la ligne {row.line_number}"))
        if duplicate:
            rejects.append(row.reject(
                "duplicate_ldap_identity", f"Relation NID–uid LDAP non unique à la ligne {row.line_number}",
            ))
        elif uid:
            comptes[nid] = uid
    return comptes


def harmonize(code, table, mappings, referentiels, row: CsvRow, rejects: list[Reject]) -> str | None:
    harmonized = mappings[table].get(code)
    if harmonized is None:
        detail = f"Code SI RH {code!r} sans correspondance Gouv dans {table}"
    elif referentiels is not None and harmonized not in referentiels[table]:
        detail = f"Code SI RH {code!r} harmonisé en {harmonized!r}, absent de Gouv dans {table}"
    else:
        return harmonized
    rejects.append(row.reject("unmapped_reference", f"{detail}, ligne {row.line_number}", cross_source=True))
    return None


def parse_affectation_date(value: str, field: str, row: CsvRow, rejects: list[Reject]) -> date | None:
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        detail = "Date d’affectation SI RH invalide"
    else:
        if parsed.isoformat() == value:
            return parsed
        detail = "Date d’affectation SI RH au format AAAA-MM-JJ attendue"
    rejects.append(row.reject("invalid_date", f"{detail} à la ligne {row.line_number} ({field})"))
    return None


def read_si_rh(contents: bytes, comptes, mappings, referentiels, rejects: list[Reject]):
    personnels = {}
    affectations = []
    debuts_affectations = set()
    for row in read_rows(contents, "si_rh", SI_RH_COLUMNS, rejects):
        nid, grade, unite, debut, fin = row.values
        line = row.line_number
        if not nid or not grade:
            rejects.append(row.reject("required_personnel_fields", f"NID ou grade SI RH manquant à la ligne {line}"))
        code_grade = harmonize(grade, "grades", mappings, referentiels, row, rejects) if grade else None
        if nid and code_grade is not None:
            personnel = (nid, comptes.get(nid), code_grade)
            if personnels.setdefault(nid, personnel) != personnel:
                rejects.append(row.reject("conflicting_grades", f"Grades SI RH incompatibles à la ligne {line}"))

        if not (unite or debut or fin):
            continue
        if unite:
            code_unite = harmonize(unite, "unites", mappings, referentiels, row, rejects)
        else:
            rejects.append(row.reject("required_unite", f"Code unité SI RH manquant à la ligne {line}"))
            code_unite = None
        date_debut = parse_affectation_date(debut, "date_debut", row, rejects)
        if date_debut is None:
            continue
        duplicate_start = False
        if nid:
            debut_affectation = (nid, date_debut)
            duplicate_start = debut_affectation in debuts_affectations
            if duplicate_start:
                rejects.append(row.reject(
                    "duplicate_affectation_start", f"Date de début d’affectation SI RH en double à la ligne {line}",
                ))
            debuts_affectations.add(debut_affectation)

        date_fin = parse_affectation_date(fin, "date_fin", row, rejects) if fin else None
        if fin and date_fin is None:
            continue
        if date_fin is not None and date_fin < date_debut:
            rejects.append(row.reject(
                "invalid_date_range", f"Fin d’affectation SI RH antérieure au début à la ligne {line}",
            ))
            continue
        if nid and not duplicate_start and code_unite is not None:
            affectations.append((nid, code_unite, date_debut, date_fin))

    return personnels.values(), affectations
