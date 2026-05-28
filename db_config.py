"""Conexão SQL Server (pyodbc). Credenciais em `.env` na pasta do programa."""

from __future__ import annotations

import os

from dotenv import load_dotenv

from app_paths import project_root
from sql_odbc import connection_string_sql_server

load_dotenv(project_root() / ".env")

DB_SERVER = os.getenv("DB_SERVER", "")
DB_DATABASE = os.getenv("DB_DATABASE", "INDUSTRIAL")
DB_USER = os.getenv("DB_USER", "")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_ODBC_DRIVER = (os.getenv("DB_ODBC_DRIVER") or "").strip()


def connect():
    import pyodbc

    if not DB_SERVER or not DB_USER:
        raise ValueError(
            "Configure DB_SERVER, DB_USER e DB_PASSWORD no arquivo .env na pasta do programa."
        )
    cs = connection_string_sql_server(
        DB_SERVER,
        DB_DATABASE,
        DB_USER,
        DB_PASSWORD,
        driver=DB_ODBC_DRIVER or None,
    )
    return pyodbc.connect(cs, timeout=30)
