U2_AFTER_INVALID_GRADE = (b'grade,G1,A1,"Grade\nunite,U2,A2,Unite deux', "invalid_csv")
INVALID_GOUV_TYPE = (b"grdae,U2,A2,Grade U2", "unknown_type")
G1_AFTER_INVALID_GRADE = (b'grade,G9,A9,"Grade neuf\ngrade,G1,A1,Grade un', "invalid_csv")
U1_AFTER_INVALID_GRADE = (b'grade,G1,A1,"Grade\nunite,U1,A1,Unite un', "invalid_csv")
U1_QUOTED_AFTER_INVALID_GRADE = (b'grade,G1,A1,"Grade\nunite,U1,A1,"Unite un, section A"', "invalid_csv")
U2_AND_U1_AFTER_INVALID_GRADE = (
    b'grade,G1,A1,"Grade\nunite,U2,A2,Unite deux\nunite,U1,A1,"Unite un, section A"',
    "invalid_csv",
)

MISSING_UNIT_ASSIGNMENT = b"NID-DEMO-001,RH-G1,RH-U2,2027-01-01,"
MISSING_UNIT_DETAIL = "Code SI RH 'RH-U2' harmonisé en 'U2', absent de Gouv dans unites, ligne 2"


def gouv_reference_extracts(
    gouv: bytes, si_rh: bytes, *,
    gouv_fragment: tuple[bytes, str] | None = None, replaces_grade=True, replaces_unit_u1=False,
) -> tuple[bytes, bytes, int]:
    removed = [b"unite,U2,"]
    if replaces_unit_u1:
        removed.append(b"unite,U1,")
    if gouv_fragment is not None and replaces_grade:
        removed.append(b"grade,G1,")
    gouv_rows = [row for row in gouv.splitlines(keepends=True) if not row.startswith(tuple(removed))]
    if gouv_fragment is not None:
        gouv_rows.append(gouv_fragment[0] + b"\n")

    si_rh_rows = [si_rh.splitlines()[0], MISSING_UNIT_ASSIGNMENT]
    if replaces_unit_u1:
        si_rh_rows.append(b"NID-DEMO-001,RH-G1,RH-U1,2027-01-02,")
    return b"".join(gouv_rows), b"\n".join(si_rh_rows) + b"\n", len(gouv_rows)
