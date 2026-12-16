import os

import psycopg
from psycopg import sql


SELECT_GOLD_REFERENTIEL = sql.SQL(
    'SELECT code, abreviation, libelle FROM {} ORDER BY code COLLATE "C"'
)
COLONNES_PERSONNELS = ("uid", "code_grade", "code_unite")
SELECT_GOLD_PERSONNELS = sql.SQL(
    'SELECT {columns} FROM {table} ORDER BY uid COLLATE "C"'
).format(
    columns=sql.SQL(", ").join(map(sql.Identifier, COLONNES_PERSONNELS)),
    table=sql.Identifier("gold", "personnels"),
)


def connect(*, autocommit=False):
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "db"),
        dbname=os.environ.get("POSTGRES_DB", "datafan"),
        user=os.environ.get("POSTGRES_USER", "datafan"),
        password=os.environ["POSTGRES_PASSWORD"],
        autocommit=autocommit,
    )
