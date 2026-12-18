import gzip
import hmac
import json
import os
import re
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Response, Security
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from psycopg import sql
from psycopg.errors import UndefinedTable
from psycopg.rows import dict_row

from datafan.db import COLONNES_PERSONNELS, SELECT_GOLD_PERSONNELS, SELECT_GOLD_REFERENTIEL, connect


app = FastAPI(title="DATA FAN")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
IfNoneMatch = Annotated[list[str] | None, Header()]
AcceptEncoding = Annotated[list[str] | None, Header()]
ENTITY_TAG = re.compile(r'(?:^|,)[ \t]*(?:W/)?"([\x21\x23-\x7e\x80-\xff]*)"[ \t]*(?=,|$)')
GZIP_PREFERENCE = re.compile(
    r"(gzip|\*)(?:[ \t]*;[ \t]*q=(0(?:\.\d{0,3})?|1(?:\.0{0,3})?))?",
    re.IGNORECASE | re.ASCII,
)


def require_role(endpoint: str, forbidden_detail: str):
    def authorize(key: Annotated[str | None, Security(api_key_header)]) -> dict:
        if key:
            roles = json.loads(os.environ.get("DATAFAN_API_ROLES") or "{}")
            for role in roles.values():
                if hmac.compare_digest(key.encode("utf-8"), role["key"].encode("utf-8")):
                    if endpoint in role["endpoints"]:
                        return role
                    raise HTTPException(status_code=403, detail=forbidden_detail)
        raise HTTPException(status_code=401, detail="Clé d’API absente ou inconnue")

    return authorize


@app.get("/healthz", include_in_schema=False)
def health():
    return {"status": "ok"}


def accepts_gzip(accept_encoding: list[str] | None) -> bool:
    preferences = {}
    for entry in ",".join(accept_encoding or ()).split(","):
        match = GZIP_PREFERENCE.fullmatch(entry.strip())
        if match:
            coding, quality = match.groups()
            preferences[coding.lower()] = float(quality) if quality is not None else 1.0
    return preferences.get("gzip", preferences.get("*", 0.0)) > 0


def list_gold(
    table_name: str, query: sql.Composable, unavailable_detail: str,
    if_none_match: list[str] | None, accept_encoding: list[str] | None, *, require_publication: bool = True,
    projection: list[str] | None = None,
) -> Response:
    headers = {"Cache-Control": "private", "Vary": "Accept-Encoding, X-API-Key"}
    validators = ",".join(if_none_match or ())
    wildcard = validators.strip() == "*"
    try:
        with connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            publication = cursor.execute(
                "SELECT content_hash FROM exploit WHERE table_name = %s", (table_name,)
            ).fetchone()
            if publication is None and require_publication:
                raise HTTPException(status_code=503, detail=unavailable_detail)

            if publication is not None:
                content_hash = publication["content_hash"]
                headers["ETag"] = f'W/"{content_hash}"'
                if wildcard or content_hash in ENTITY_TAG.findall(validators):
                    return Response(status_code=304, headers=headers)
            cursor.execute(query)
            # Before publication, the wildcard can match only if the gold query succeeds.
            if wildcard:
                return Response(status_code=304, headers=headers)
            rows = cursor.fetchall()
    except UndefinedTable as error:
        raise HTTPException(status_code=503, detail=unavailable_detail) from error

    if projection is not None:
        rows = [{column: row[column] for column in projection} for row in rows]
    response = JSONResponse(rows, headers=headers)
    if accepts_gzip(accept_encoding):
        headers["Content-Encoding"] = "gzip"
        return Response(gzip.compress(response.body), headers=headers, media_type=response.media_type)
    return response


@app.get("/grades", dependencies=[Depends(require_role("/grades", "Accès aux grades interdit"))])
def list_grades(if_none_match: IfNoneMatch = None, accept_encoding: AcceptEncoding = None):
    return list_gold(
        "grades", SELECT_GOLD_REFERENTIEL.format(sql.Identifier("gold", "grades")),
        "Référentiel des grades indisponible", if_none_match, accept_encoding, require_publication=False,
    )


@app.get("/unites", dependencies=[Depends(require_role("/unites", "Accès aux unités interdit"))])
def list_unites(if_none_match: IfNoneMatch = None, accept_encoding: AcceptEncoding = None):
    return list_gold(
        "unites", SELECT_GOLD_REFERENTIEL.format(sql.Identifier("gold", "unites")),
        "Référentiel des unités indisponible", if_none_match, accept_encoding,
    )


PERSONNELS_FORBIDDEN = "Accès aux personnels interdit"


@app.get("/personnels")
def list_personnels(
    role: Annotated[dict, Depends(require_role("/personnels", PERSONNELS_FORBIDDEN))],
    if_none_match: IfNoneMatch = None,
    accept_encoding: AcceptEncoding = None,
):
    projection = role.get("projection")
    if (
        not isinstance(projection, list) or not projection
        or any(column not in COLONNES_PERSONNELS for column in projection)
    ):
        raise HTTPException(status_code=403, detail=PERSONNELS_FORBIDDEN)
    return list_gold(
        "personnels", SELECT_GOLD_PERSONNELS, "Personnels indisponibles",
        if_none_match, accept_encoding, projection=projection,
    )
