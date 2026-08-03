"""Envio opcional por SMTP; use --dry-run para apenas exibir."""

from __future__ import annotations

import os
import re
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv

from app_paths import project_root
from destino_email import ModoEnvio, resolver_destinos

load_dotenv(project_root() / ".env")


def _split_destinatarios(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;,]", s) if x.strip()]


def _get_smtp_config(modo_envio: ModoEnvio = "automatico") -> dict[str, str | int]:
    dest = resolver_destinos(modo_envio)
    return {
        "host": (os.getenv("SMTP_HOST") or "").strip(),
        "port": int(os.getenv("SMTP_PORT") or "587"),
        "user": (os.getenv("SMTP_USER") or "").strip(),
        "password": (os.getenv("SMTP_PASSWORD") or "").strip(),
        "mail_from": (os.getenv("EMAIL_DE") or os.getenv("SMTP_USER") or "").strip(),
        "mail_to": dest.para,
        "mail_cc": dest.cc,
    }


def send_report_email(
    subject: str,
    body_plain: str,
    *,
    html_body: str | None = None,
    dry_run: bool = False,
    modo_envio: ModoEnvio = "automatico",
) -> None:
    cfg = _get_smtp_config(modo_envio)
    if dry_run:
        print("--- DRY-RUN (e-mail não enviado) ---")
        print(f"Modo: {modo_envio}")
        print(f"Assunto: {subject}")
        print("--- Corpo (texto) ---")
        print(body_plain)
        if html_body:
            print("--- Corpo (HTML; trecho) ---")
            print(html_body[:1200] + ("…" if len(html_body) > 1200 else ""))
        return

    if not cfg["host"] or not cfg["mail_to"]:
        from destino_email import chaves_env_modo

        para_key, _ = chaves_env_modo(modo_envio)
        raise ValueError(
            f"Para enviar, configure SMTP_HOST e {para_key} no .env."
        )

    msg = MIMEMultipart("alternative") if html_body else MIMEMultipart()
    msg["Subject"] = subject
    msg["From"] = cfg["mail_from"] or cfg["user"]
    msg["To"] = cfg["mail_to"]
    if cfg["mail_cc"]:
        msg["Cc"] = cfg["mail_cc"]
    msg.attach(MIMEText(body_plain, "plain", "utf-8"))
    if html_body:
        msg.attach(MIMEText(html_body, "html", "utf-8"))

    recipients = _split_destinatarios(str(cfg["mail_to"]))
    if cfg["mail_cc"]:
        recipients.extend(_split_destinatarios(str(cfg["mail_cc"])))

    port = int(cfg["port"])
    ctx = ssl.create_default_context()
    if port == 465:
        server = smtplib.SMTP_SSL(cfg["host"], port, context=ctx, timeout=60)
    else:
        server = smtplib.SMTP(cfg["host"], port, timeout=60)
    try:
        if port != 465:
            server.starttls(context=ctx)
        if cfg["user"]:
            server.login(cfg["user"], cfg["password"])
        server.sendmail(
            str(msg["From"]),
            recipients,
            msg.as_string(),
        )
    finally:
        server.quit()
