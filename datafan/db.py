import os

import psycopg
from psycopg import sql


SELECT_GOLD_REFERENTIEL = sql.SQL(
    'SELECT code, abreviation, libelle FROM {} ORDER BY code COLLATE "C"'
)


def connect(*, autocommit=False):
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "db"),
        dbname=os.environ.get("POSTGRES_DB", "datafan"),
        user=os.environ.get("POSTGRES_USER", "datafan"),
        password=os.environ["POSTGRES_PASSWORD"],
        autocommit=autocommit,
    )
