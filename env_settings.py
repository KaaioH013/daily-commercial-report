"""Leitura e escrita controlada das opções de e-mail e banco no arquivo .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app_paths import project_root
from destino_email import EMAIL_PADRAO_CC, EMAIL_PADRAO_PARA, email_cc_efetivo

MODO_TESTE_TRUE_VALUES = {"1", "true", "sim", "yes"}


@dataclass
class EmailSettings:
    email_para: str = ""
    email_cc: str = ""
    modo_teste: bool = False


@dataclass
class EmailPreview:
    para: str
    cc: str
    modo_teste: bool
    para_origem: str
    cc_origem: str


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
    modo = values.get("MODO_TESTE_EMAIL", "").strip().lower() in MODO_TESTE_TRUE_VALUES
    return EmailSettings(
        email_para=values.get("EMAIL_PARA", "").strip(),
        email_cc=values.get("EMAIL_CC", "").strip(),
        modo_teste=modo,
    )


def _format_env_line(key: str, value: str) -> str:
    return f"{key}={value}"


def save_email_settings(settings: EmailSettings, path: Path | None = None) -> None:
    p = path or env_path()
    lines = _read_lines(p)
    keys = {
        "MODO_TESTE_EMAIL": "1" if settings.modo_teste else "",
        "EMAIL_PARA": settings.email_para.strip(),
        "EMAIL_CC": settings.email_cc.strip(),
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
            if key == "MODO_TESTE_EMAIL" and not settings.modo_teste:
                out.append("# MODO_TESTE_EMAIL=1")
            else:
                out.append(_format_env_line(key, value))
            continue

        out.append(raw if active else raw)

    if not lines or (lines and lines[-1].strip()):
        out.append("")
    for key, value in keys.items():
        if key in seen:
            continue
        if key == "MODO_TESTE_EMAIL" and not settings.modo_teste:
            out.append("# MODO_TESTE_EMAIL=1")
        else:
            out.append(_format_env_line(key, value))

    p.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    apply_email_settings_to_environ(settings)


def restore_production_defaults(path: Path | None = None) -> EmailSettings:
    settings = EmailSettings(email_para="", email_cc="", modo_teste=False)
    save_email_settings(settings, path)
    return settings


def apply_email_settings_to_environ(settings: EmailSettings) -> None:
    os.environ["EMAIL_PARA"] = settings.email_para.strip()
    os.environ["EMAIL_CC"] = settings.email_cc.strip()
    if settings.modo_teste:
        os.environ["MODO_TESTE_EMAIL"] = "1"
    else:
        os.environ.pop("MODO_TESTE_EMAIL", None)


def preview_email(settings: EmailSettings | None = None) -> EmailPreview:
    if settings is None:
        settings = load_email_settings()
    old = {
        "EMAIL_PARA": os.environ.get("EMAIL_PARA"),
        "EMAIL_CC": os.environ.get("EMAIL_CC"),
        "MODO_TESTE_EMAIL": os.environ.get("MODO_TESTE_EMAIL"),
    }
    try:
        apply_email_settings_to_environ(settings)
        para = settings.email_para.strip() or EMAIL_PADRAO_PARA
        cc = email_cc_efetivo()
        para_origem = ".env" if settings.email_para.strip() else "padrao do codigo"
        if settings.email_cc.strip():
            cc_origem = ".env"
        elif settings.modo_teste:
            cc_origem = "sem copia (modo teste)"
        else:
            cc_origem = "padrao do codigo"
        return EmailPreview(
            para=para,
            cc=cc,
            modo_teste=settings.modo_teste,
            para_origem=para_origem,
            cc_origem=cc_origem,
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


_DB_KEYS = ("DB_SERVER", "DB_DATABASE", "DB_USER", "DB_PASSWORD", "DB_ODBC_DRIVER")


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
