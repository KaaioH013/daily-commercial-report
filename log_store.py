"""Persistência do log de execuções no arquivo app_log.jsonl."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from app_paths import project_root

LOG_FILE_NAME = "app_log.jsonl"
MAX_ENTRIES = 500


def _log_path() -> Path:
    return project_root() / LOG_FILE_NAME


def append_log(label: str, code: int, stdout: str, stderr: str) -> None:
    """Adiciona uma entrada de execução ao arquivo de log."""
    entry = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "label": label,
        "code": code,
        "stdout": stdout.strip()[-2000:] if stdout.strip() else "",
        "stderr": stderr.strip()[-2000:] if stderr.strip() else "",
    }
    path = _log_path()
    lines: list[str] = []
    if path.exists():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
    lines.append(json.dumps(entry, ensure_ascii=False))
    if len(lines) > MAX_ENTRIES:
        lines = lines[-MAX_ENTRIES:]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_log(last_n: int = 200) -> list[dict]:
    """Retorna as últimas `last_n` entradas do log."""
    path = _log_path()
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    entries: list[dict] = []
    for line in lines[-last_n:]:
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return entries


def clear_log() -> None:
    path = _log_path()
    if path.exists():
        path.unlink()
