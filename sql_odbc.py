"""
Mesma base de c:\\DEV\\Relatorio_Vendas\\sql_odbc.py: driver ODBC + string de conexão.

Senhas com ; ou @ precisam de PWD={valor}; senão o ODBC “corta” a string no primeiro ;
(efeito parecido com IM002 / driver não encontrado).
"""

from __future__ import annotations

import os

import pyodbc

# Preferência: igual ao Relatorio_Vendas; depois drivers mais antigos (se existirem).
DRIVERS_PREFERIDOS = (
    "ODBC Driver 18 for SQL Server",
    "ODBC Driver 17 for SQL Server",
    "ODBC Driver 13 for SQL Server",
    "ODBC Driver 11 for SQL Server",
    "SQL Server Native Client 11.0",
    "SQL Server Native Client 10.0",
    "SQL Server",
)

DOC_ODBC = (
    "https://learn.microsoft.com/sql/connect/odbc/"
    "download-odbc-driver-for-sql-server"
)


def _valor_odbc_com_chaves(valor: str) -> str:
    """Envolve em { }; duplica } dentro do valor (regra ODBC)."""
    return "{" + valor.replace("}", "}}") + "}"


def obter_driver_sql_server(forcar_nome: str | None = None) -> str | None:
    instalados = set(pyodbc.drivers())
    if forcar_nome:
        if forcar_nome in instalados:
            return forcar_nome
        return None
    for nome in DRIVERS_PREFERIDOS:
        if nome in instalados:
            return nome
    for nome in sorted(instalados):
        if "sql server" in nome.lower():
            return nome
    return None


def connection_string_sql_server(
    server: str,
    database: str,
    uid: str,
    password: str,
    *,
    driver: str | None = None,
) -> str:
    """
    Monta a string como no main.py do Relatorio_Vendas.
    `driver`: nome exato ou None para auto (variável de ambiente DB_ODBC_DRIVER se setada).
    """
    forcar = (driver or os.getenv("DB_ODBC_DRIVER") or "").strip() or None
    drv = obter_driver_sql_server(forcar)
    if not drv:
        lista = ", ".join(pyodbc.drivers()) or "(nenhum)"
        raise RuntimeError(
            "Nenhum driver ODBC para SQL Server encontrado neste PC.\n\n"
            "Instale o Microsoft ODBC Driver 17 ou 18, ou defina DB_ODBC_DRIVER no .env "
            "com o nome exato do driver (Administrador de fonte de dados ODBC → Drivers).\n"
            f"Drivers registrados: {lista}\n\n"
            f"Mais informações: {DOC_ODBC}"
        )

    pwd = _valor_odbc_com_chaves(password)
    # Mesmo padrão do Relatorio_Vendas (funciona com driver 17/18)
    tls = ""
    if "ODBC Driver 17" in drv or "ODBC Driver 18" in drv:
        tls = "Encrypt=yes;TrustServerCertificate=yes;"

    return (
        f"DRIVER={{{drv}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"UID={uid};"
        f"PWD={pwd};"
        f"{tls}"
    )
