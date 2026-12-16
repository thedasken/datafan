import hmac
import json
import os
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader
from psycopg import sql
from psycopg.errors import UndefinedTable
from psycopg.rows import dict_row

from datafan.db import COLONNES_PERSONNELS, SELECT_GOLD_PERSONNELS, SELECT_GOLD_REFERENTIEL, connect


app = FastAPI(title="DATA FAN")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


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


def list_gold(
    table_name: str, query: sql.Composable, unavailable_detail: str, *, require_publication: bool = False
):
    try:
        with connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if require_publication:
                publication = cursor.execute(
                    "SELECT 1 FROM exploit WHERE table_name = %s", (table_name,)
                ).fetchone()
                if publication is None:
                    raise HTTPException(status_code=503, detail=unavailable_detail)
            return cursor.execute(query).fetchall()
    except UndefinedTable as error:
        raise HTTPException(status_code=503, detail=unavailable_detail) from error


@app.get("/grades", dependencies=[Depends(require_role("/grades", "Accès aux grades interdit"))])
def list_grades():
    return list_gold(
        "grades", SELECT_GOLD_REFERENTIEL.format(sql.Identifier("gold", "grades")),
        "Référentiel des grades indisponible",
    )


@app.get("/unites", dependencies=[Depends(require_role("/unites", "Accès aux unités interdit"))])
def list_unites():
    return list_gold(
        "unites", SELECT_GOLD_REFERENTIEL.format(sql.Identifier("gold", "unites")),
        "Référentiel des unités indisponible", require_publication=True,
    )


PERSONNELS_FORBIDDEN = "Accès aux personnels interdit"


@app.get("/personnels")
def list_personnels(role: Annotated[dict, Depends(require_role("/personnels", PERSONNELS_FORBIDDEN))]):
    projection = role.get("projection")
    if (
        not isinstance(projection, list) or not projection
        or any(column not in COLONNES_PERSONNELS for column in projection)
    ):
        raise HTTPException(status_code=403, detail=PERSONNELS_FORBIDDEN)
    rows = list_gold(
        "personnels", SELECT_GOLD_PERSONNELS, "Personnels indisponibles", require_publication=True,
    )
    return [{column: row[column] for column in projection} for row in rows]
