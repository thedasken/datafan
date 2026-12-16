import re

from datafan.validation import CsvRow, Reject, read_rows


GOUV_REFERENTIELS = {"grade": "grades", "unite": "unites"}
GOUV_COLUMNS = ("type", "code", "abreviation", "libelle")
CSV_FIELD = r'("(?:[^"\r\n]|"")*+"|(?:[^",\r\n][^,\r\n]*)?)'
GOUV_IDENTITY_PREFIX = re.compile(rf"{CSV_FIELD},{CSV_FIELD}(?=,|[\r\n]|$)")


def read_gouv_identity(row: CsvRow) -> tuple[str, str] | None:
    if row.values:
        if len(row.values) >= 2:
            return row.values[0], row.values[1]
        return None

    # Une erreur après les deux premiers champs laisse leur identité lisible.
    match = GOUV_IDENTITY_PREFIX.match(row.raw_line)
    if match is None:
        return None
    row_type, code = (
        field[1:-1].replace('""', '"') if field.startswith('"') else field
        for field in match.groups()
    )
    return row_type, code


def read_referentiels(contents: bytes, rejects: list[Reject]):
    referentiels = {table: {} for table in GOUV_REFERENTIELS.values()}
    codes_gouv: dict[str, set[str]] = {table: set() for table in referentiels}
    malformed_rows: list[CsvRow] = []
    for row in read_rows(contents, "gouv", GOUV_COLUMNS, rejects, malformed_rows=malformed_rows):
        row_type, code, abreviation, libelle = row.values
        table = GOUV_REFERENTIELS.get(row_type)
        if table is None:
            rejects.append(row.reject(
                "unknown_type",
                f"Ligne Gouv invalide à la ligne {row.line_number} : type attendu grade ou unite",
            ))
        missing = [field for field, value in zip(GOUV_COLUMNS[1:], row.values[1:]) if not value]
        if missing:
            rejects.append(row.reject(
                "required_value",
                f"Ligne Gouv invalide à la ligne {row.line_number} : champs manquants {', '.join(missing)}",
            ))
        if table is None or not code:
            continue
        if code in codes_gouv[table]:
            rejects.append(row.reject(
                "duplicate_code", f"Code de {row_type} Gouv en double à la ligne {row.line_number}",
            ))
            continue
        codes_gouv[table].add(code)
        if not missing:
            referentiels[table][code] = (code, abreviation, libelle)

    for row in malformed_rows:
        row_type, code = read_gouv_identity(row) or ("", "")
        table = GOUV_REFERENTIELS.get(row_type)
        if table is not None and code:
            codes_gouv[table].add(code)
    return referentiels, codes_gouv
