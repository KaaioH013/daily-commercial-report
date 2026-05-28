"""Snapshot mensal em JSON para diff na virada de mês (cancelamentos / retificações)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app_paths import project_root

_EPS = 0.005


def _default_snapshot_path() -> Path:
    return project_root() / "relatorio_snapshot.json"


def _date_key(d: date) -> str:
    return d.isoformat()


def _parse_date_key(s: str) -> date:
    return date.fromisoformat(s)


def load_store(path: Path | None = None) -> dict[str, Any]:
    p = path or _default_snapshot_path()
    if not p.exists():
        return {"snapshots": {}}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_store(data: dict[str, Any], path: Path | None = None) -> None:
    p = path or _default_snapshot_path()
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def mes_id(y: int, m: int) -> str:
    return f"{y:04d}-{m:02d}"


def get_snapshot_mes(
    store: dict[str, Any], y: int, m: int
) -> tuple[dict[date, float], dict[date, float], dict[date, int], bool] | None:
    """
    Retorna (cotações R$, pedidos R$, pedidos qtd por dia, tinha_pedidos_qtd).
    tinha_pedidos_qtd=False quando o JSON não tinha chave pedidos_qtd (snapshot legado).
    """
    mid = mes_id(y, m)
    snap = store.get("snapshots", {}).get(mid)
    if not snap:
        return None
    cot = {_parse_date_key(k): float(v) for k, v in snap.get("cotacoes", {}).items()}
    ped = {_parse_date_key(k): float(v) for k, v in snap.get("pedidos", {}).items()}
    raw_qtd = snap.get("pedidos_qtd")
    if raw_qtd is None:
        ped_qtd: dict[date, int] = {}
        tinha_qtd = False
    else:
        ped_qtd = {_parse_date_key(k): int(v) for k, v in raw_qtd.items()}
        tinha_qtd = True
    return cot, ped, ped_qtd, tinha_qtd


def save_snapshot_mes(
    store: dict[str, Any],
    y: int,
    m: int,
    cotacoes: dict[date, float],
    pedidos: dict[date, float],
    pedidos_qtd: dict[date, int],
) -> None:
    if "snapshots" not in store:
        store["snapshots"] = {}
    mid = mes_id(y, m)
    store["snapshots"][mid] = {
        "saved_at": datetime.now().isoformat(timespec="seconds"),
        "cotacoes": {_date_key(d): v for d, v in sorted(cotacoes.items())},
        "pedidos": {_date_key(d): v for d, v in sorted(pedidos.items())},
        "pedidos_qtd": {_date_key(d): v for d, v in sorted(pedidos_qtd.items())},
    }


def diff_series(
    antes: dict[date, float], depois: dict[date, float]
) -> list[tuple[date, float, float]]:
    """Datas em que o total mudou além do epsilon."""
    todas = sorted(set(antes) | set(depois))
    mudancas: list[tuple[date, float, float]] = []
    for d in todas:
        a = antes.get(d, 0.0)
        b = depois.get(d, 0.0)
        if abs(a - b) > _EPS:
            mudancas.append((d, a, b))
    return mudancas


def diff_contagens(
    antes: dict[date, int], depois: dict[date, int]
) -> list[tuple[date, int, int]]:
    """Datas em que o número de vendas (pedidos distintos) do dia mudou."""
    todas = sorted(set(antes) | set(depois))
    out: list[tuple[date, int, int]] = []
    for d in todas:
        a = int(antes.get(d, 0))
        b = int(depois.get(d, 0))
        if a != b:
            out.append((d, a, b))
    return out
