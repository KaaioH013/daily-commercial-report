"""
Stub público — implemente `queries_relatorio_diario.py` no ambiente com suas views/tabelas.
Usado quando o módulo privado de queries não está presente (clone do GitHub).
"""

from __future__ import annotations

from datetime import date
from typing import Any


def clause_status_ve_orcamentos(modo: str) -> str:
    if modo == "todos":
        return ""
    if modo == "ao":
        return "AND status IN ('A', 'O')"
    if modo == "aeox":
        return "AND status IN ('A', 'E', 'O', 'X')"
    raise ValueError(f"modo inválido: {modo!r}")


def fetch_serie_cotacoes_por_dia(conn: Any, inicio: date, fim: date, **kwargs) -> list:
    raise NotImplementedError(
        "Configure queries_relatorio_diario.py no ambiente ou use o HTML demo em docs/portfolio/."
    )


def fetch_serie_pedidos_por_dia(conn: Any, inicio: date, fim: date, **kwargs) -> list:
    raise NotImplementedError(
        "Configure queries_relatorio_diario.py no ambiente ou use o HTML demo em docs/portfolio/."
    )


def totais_pedidos_periodo(conn: Any, inicio: date, fim: date) -> tuple[float, int]:
    raise NotImplementedError(
        "Configure queries_relatorio_diario.py no ambiente ou use o HTML demo em docs/portfolio/."
    )
