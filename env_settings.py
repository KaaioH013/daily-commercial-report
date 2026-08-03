"""Leitura e escrita controlada das opções de e-mail e banco no arquivo .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app_paths import project_root
from destino_email import ModoEnvio, resolver_destinos

_EMAIL_ENV_KEYS = (
    "EMAIL_AUTOMATICO_PARA",
    "EMAIL_AUTOMATICO_CC",
    "EMAIL_MANUAL_PARA",
    "EMAIL_MANUAL_CC",
)


@dataclass
class EmailSettings:
    automatico_para: str = ""
    automatico_cc: str = ""
    manual_para: str = ""
    manual_cc: str = ""


@dataclass
class EmailDestinoPreview:
    para: str
    cc: str
    ok: bool
    erro: str = ""


@dataclass
class EmailPreview:
    automatico: EmailDestinoPreview
    manual: EmailDestinoPreview


def env_path() -> Path:
    return project_root() / ".env"


def _read_lines(path: Path | None = None) -> list[str]:
    p = path or env_path()
    if not p.exists():
        return []
    return p.read_text(encoding="utf-8").splitlines()


def _parse_env(lines: list[str]) -> dict[str, str]:
    data: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key.strip()] = value.strip().strip('"').strip("'")
    return data


def load_email_settings(path: Path | None = None) -> EmailSettings:
    values = _parse_env(_read_lines(path))
    legado_para = values.get("EMAIL_PARA", "").strip()
    legado_cc = values.get("EMAIL_CC", "").strip()

    auto_para = values.get("EMAIL_AUTOMATICO_PARA", "").strip() or legado_para
    auto_cc = values.get("EMAIL_AUTOMATICO_CC", "").strip() or legado_cc
    man_para = values.get("EMAIL_MANUAL_PARA", "").strip()
    man_cc = values.get("EMAIL_MANUAL_CC", "").strip()

    return EmailSettings(
        automatico_para=auto_para,
        automatico_cc=auto_cc,
        manual_para=man_para,
        manual_cc=man_cc,
    )


def _format_env_line(key: str, value: str) -> str:
    return f"{key}={value}"


def save_email_settings(settings: EmailSettings, path: Path | None = None) -> None:
    p = path or env_path()
    lines = _read_lines(p)
    keys = {
        "EMAIL_AUTOMATICO_PARA": settings.automatico_para.strip(),
        "EMAIL_AUTOMATICO_CC": settings.automatico_cc.strip(),
        "EMAIL_MANUAL_PARA": settings.manual_para.strip(),
        "EMAIL_MANUAL_CC": settings.manual_cc.strip(),
    }
    seen: set[str] = set()
    out: list[str] = []

    for raw in lines:
        stripped = raw.lstrip()
        active = not stripped.startswith("#")
        candidate = stripped[1:].lstrip() if stripped.startswith("#") else stripped
        if "=" not in candidate:
            out.append(raw)
            continue

        key = candidate.split("=", 1)[0].strip()
        if key in keys:
            seen.add(key)
            out.append(_format_env_line(key, keys[key]))
            continue

        out.append(raw if active else raw)

    if not lines or (lines and lines[-1].strip()):
        out.append("")
    for key, value in keys.items():
        if key in seen:
            continue
        out.append(_format_env_line(key, value))

    p.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    apply_email_settings_to_environ(settings)


def restore_production_defaults(path: Path | None = None) -> EmailSettings:
    settings = EmailSettings()
    save_email_settings(settings, path)
    return settings


def apply_email_settings_to_environ(settings: EmailSettings) -> None:
    os.environ["EMAIL_AUTOMATICO_PARA"] = settings.automatico_para.strip()
    os.environ["EMAIL_AUTOMATICO_CC"] = settings.automatico_cc.strip()
    os.environ["EMAIL_MANUAL_PARA"] = settings.manual_para.strip()
    os.environ["EMAIL_MANUAL_CC"] = settings.manual_cc.strip()
    for legado in ("EMAIL_PARA", "EMAIL_CC", "MODO_TESTE_EMAIL"):
        os.environ.pop(legado, None)


def _preview_modo(modo: ModoEnvio) -> EmailDestinoPreview:
    try:
        d = resolver_destinos(modo)
        return EmailDestinoPreview(para=d.para, cc=d.cc or "(sem copia)", ok=True)
    except ValueError as e:
        return EmailDestinoPreview(para="(nao configurado)", cc="", ok=False, erro=str(e))


def preview_email(settings: EmailSettings | None = None) -> EmailPreview:
    if settings is None:
        settings = load_email_settings()
    old = {k: os.environ.get(k) for k in _EMAIL_ENV_KEYS}
    old.update(
        {
            "EMAIL_PARA": os.environ.get("EMAIL_PARA"),
            "EMAIL_CC": os.environ.get("EMAIL_CC"),
        }
    )
    try:
        apply_email_settings_to_environ(settings)
        return EmailPreview(
            automatico=_preview_modo("automatico"),
            manual=_preview_modo("manual"),
        )
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def load_dotenv_into_environ() -> None:
    values = _parse_env(_read_lines())
    for key, value in values.items():
        os.environ[key] = value


# ---------------------------------------------------------------------------
# Configurações do banco (SQL Server)
# ---------------------------------------------------------------------------

@dataclass
class DbSettings:
    server: str = ""
    database: str = "INDUSTRIAL"
    user: str = ""
    password: str = ""
    odbc_driver: str = ""


def load_db_settings(path: Path | None = None) -> DbSettings:
    values = _parse_env(_read_lines(path))
    return DbSettings(
        server=values.get("DB_SERVER", "").strip(),
        database=values.get("DB_DATABASE", "INDUSTRIAL").strip() or "INDUSTRIAL",
        user=values.get("DB_USER", "").strip(),
        password=values.get("DB_PASSWORD", "").strip(),
        odbc_driver=values.get("DB_ODBC_DRIVER", "").strip(),
    )


def save_db_settings(settings: DbSettings, path: Path | None = None) -> None:
    p = path or env_path()
    lines = _read_lines(p)
    keys: dict[str, str] = {
        "DB_SERVER": settings.server.strip(),
        "DB_DATABASE": settings.database.strip() or "INDUSTRIAL",
        "DB_USER": settings.user.strip(),
        "DB_PASSWORD": settings.password.strip(),
        "DB_ODBC_DRIVER": settings.odbc_driver.strip(),
    }
    seen: set[str] = set()
    out: list[str] = []

    for raw in lines:
        stripped = raw.lstrip()
        active = not stripped.startswith("#")
        candidate = stripped[1:].lstrip() if stripped.startswith("#") else stripped
        if "=" not in candidate:
            out.append(raw)
            continue
        key = candidate.split("=", 1)[0].strip()
        if key in keys:
            seen.add(key)
            value = keys[key]
            if active or value:
                out.append(f"{key}={value}")
            else:
                out.append(raw)
            continue
        out.append(raw)

    if not lines or lines[-1].strip():
        out.append("")
    for key, value in keys.items():
        if key not in seen:
            out.append(f"{key}={value}")

    p.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    _apply_db_to_environ(settings)


def _apply_db_to_environ(settings: DbSettings) -> None:
    os.environ["DB_SERVER"] = settings.server
    os.environ["DB_DATABASE"] = settings.database or "INDUSTRIAL"
    os.environ["DB_USER"] = settings.user
    os.environ["DB_PASSWORD"] = settings.password
    if settings.odbc_driver:
        os.environ["DB_ODBC_DRIVER"] = settings.odbc_driver
    else:
        os.environ.pop("DB_ODBC_DRIVER", None)


def test_db_connection(settings: DbSettings) -> tuple[bool, str]:
    """Testa a conexão com o banco. Retorna (ok, mensagem)."""
    old: dict[str, Any] = {
        k: os.environ.get(k)
        for k in ("DB_SERVER", "DB_DATABASE", "DB_USER", "DB_PASSWORD", "DB_ODBC_DRIVER")
    }
    try:
        _apply_db_to_environ(settings)
        import importlib
        import sys

        if "db_config" in sys.modules:
            db_config = importlib.reload(sys.modules["db_config"])
        else:
            db_config = importlib.import_module("db_config")
        conn = db_config.connect()
        conn.close()
        return True, "Conexão OK — banco acessível."
    except Exception as exc:
        return False, f"Erro: {exc}"
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
