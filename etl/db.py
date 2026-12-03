"""Conexão com o PostgreSQL a partir das variáveis de ambiente."""

from __future__ import annotations

import os

import psycopg
from psycopg.conninfo import make_conninfo


def get_dsn() -> str:
    """Monta o DSN do Postgres a partir do ambiente (.env / Docker)."""
    host = os.environ.get("PGHOST", "db")
    port = os.environ.get("PGPORT", "5432")
    user = os.environ["POSTGRES_USER"]
    password = os.environ["POSTGRES_PASSWORD"]
    dbname = os.environ["POSTGRES_DB"]
    return make_conninfo(host=host, port=port, dbname=dbname, user=user, password=password)


def connect() -> psycopg.Connection:
    """Abre uma conexão nova com o banco."""
    return psycopg.connect(get_dsn())
