UNIT_IN_GRADE_LABEL = (b'grade,G1,A1,"Grade\nunite,U2,A2,Unite deux', "invalid_csv")
INVALID_GOUV_TYPE = (b"grdae,U2,A2,Grade U2", "unknown_type")
SWALLOWED_GRADE = (b'grade,G9,A9,"Grade neuf\ngrade,G1,A1,Grade un', "invalid_csv")
UNQUOTED_UNIT_CONTINUATION = (b'grade,G1,A1,"Grade\nunite,U1,A1,Unite un', "invalid_csv")
SWALLOWED_QUOTED_UNIT = (b'grade,G1,A1,"Grade\nunite,U1,A1,"Unite un, section A"', "invalid_csv")
SWALLOWED_UNIT_AFTER_LABEL_TEXT = (
    b'grade,G1,A1,"Grade\nunite,U2,A2,Unite deux\nunite,U1,A1,"Unite un, section A"',
    "invalid_csv",
)

MISSING_UNIT_ASSIGNMENT = b"NID-DEMO-001,RH-G1,RH-U2,2027-01-01,"
MISSING_UNIT_DETAIL = "Code SI RH 'RH-U2' harmonisé en 'U2', absent de Gouv dans unites, ligne 2"


def missing_unit_extracts(
    gouv: bytes, si_rh: bytes, *,
    invalid_row: tuple[bytes, str] | None = None, replaces_grade=True, swallowed_unit=False,
) -> tuple[bytes, bytes, int]:
    removed = [b"unite,U2,"]
    if swallowed_unit:
        removed.append(b"unite,U1,")
    if invalid_row is not None and replaces_grade:
        removed.append(b"grade,G1,")
    gouv_rows = [row for row in gouv.splitlines(keepends=True) if not row.startswith(tuple(removed))]
    if invalid_row is not None:
        gouv_rows.append(invalid_row[0] + b"\n")

    si_rh_rows = [si_rh.splitlines()[0], MISSING_UNIT_ASSIGNMENT]
    if swallowed_unit:
        si_rh_rows.append(b"NID-DEMO-001,RH-G1,RH-U1,2027-01-02,")
    return b"".join(gouv_rows), b"\n".join(si_rh_rows) + b"\n", len(gouv_rows)
