import csv
from dataclasses import dataclass
import io
from typing import Iterator, Literal


SOURCE_LABELS = {"gouv": "Gouv", "si_rh": "SI RH", "ldap": "LDAP"}


@dataclass(frozen=True)
class Reject:
    source: str
    rule: str
    detail: str
    scope: Literal["file", "cross_source", "missing_source"] = "file"
    line_number: int | None = None
    raw_line: str | None = None


@dataclass(frozen=True)
class CsvRow:
    source: str
    line_number: int
    raw_line: str
    values: list[str]
    multiline_csv_error: bool = False
    unexpected_after_quote: bool = False

    def reject(self, rule: str, detail: str, *, cross_source: bool = False) -> Reject:
        return Reject(
            self.source, rule, detail, "cross_source" if cross_source else "file",
            self.line_number, self.raw_line,
        )


def read_rows(
    contents: bytes, source: str, columns: tuple[str, ...], rejects: list[Reject],
    *, malformed_rows: list[CsvRow] | None = None,
) -> Iterator[CsvRow]:
    # Une erreur d’encodage sur une ligne ne doit pas masquer les suivantes.
    text = contents.decode("utf-8-sig", errors="surrogateescape")
    stream = io.StringIO(text, newline="")
    reader = csv.reader(stream, strict=True)
    label = SOURCE_LABELS[source]
    while True:
        line_number = reader.line_num + 1
        start = stream.tell()
        multiline_csv_error = False
        unexpected_after_quote = False
        try:
            values = next(reader)
        except StopIteration:
            if line_number == 1:
                rejects.append(Reject(source, "invalid_header", f"En-tête {label} absent"))
            return
        except csv.Error as error:
            values = []
            multiline_csv_error = reader.line_num > line_number
            unexpected_after_quote = str(error) == "',' expected after '\"'"
            detail = f"Syntaxe CSV {label} invalide à la ligne {line_number} : {error}"
        else:
            detail = None

        raw = text[start:stream.tell()].removesuffix("\n").removesuffix("\r")
        # Le bronze conserve les octets. PostgreSQL exige du texte UTF-8 sans NUL.
        raw_line = raw.encode("utf-8", errors="surrogateescape").decode(
            "utf-8", errors="backslashreplace",
        ).replace("\0", r"\x00")
        row = CsvRow(source, line_number, raw_line, values, multiline_csv_error, unexpected_after_quote)
        if line_number == 1:
            if detail or tuple(values) != columns:
                rejects.append(row.reject(
                    "invalid_header", detail or f"En-tête {label} attendu : {','.join(columns)}",
                ))
                return
            continue
        if detail:
            rejects.append(row.reject("invalid_csv", detail))
            if malformed_rows is not None:
                malformed_rows.append(row)
            continue
        if raw != raw_line:
            reject = row.reject(
                "invalid_text", f"Caractère invalide dans {label} à la ligne {line_number}",
            )
        elif not values:
            continue
        elif len(values) != len(columns):
            reject = row.reject("invalid_column_count", f"Ligne {label} invalide : {line_number}")
        else:
            yield row
            continue
        rejects.append(reject)
        if malformed_rows is not None:
            malformed_rows.append(row)
