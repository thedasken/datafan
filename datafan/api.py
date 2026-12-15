import hmac
import json
import os
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Security
from fastapi.security import APIKeyHeader
from psycopg.errors import UndefinedTable
from psycopg.rows import dict_row

from datafan.db import connect


app = FastAPI(title="DATA FAN")
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_grades_role(key: Annotated[str | None, Security(api_key_header)]) -> None:
    if key:
        roles = json.loads(os.environ.get("DATAFAN_API_ROLES") or "{}")
        for role in roles.values():
            if hmac.compare_digest(key.encode("utf-8"), role["key"].encode("utf-8")):
                if "/grades" in role["endpoints"]:
                    return
                raise HTTPException(status_code=403, detail="Accès aux grades interdit")
    raise HTTPException(status_code=401, detail="Clé d’API absente ou inconnue")


@app.get("/healthz", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/grades", dependencies=[Depends(require_grades_role)])
def list_grades():
    try:
        with connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            return cursor.execute(
                'SELECT code, abreviation, libelle FROM gold.grades ORDER BY code COLLATE "C"'
            ).fetchall()
    except UndefinedTable as error:
        raise HTTPException(status_code=503, detail="Référentiel des grades indisponible") from error
