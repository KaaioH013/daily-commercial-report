"""Envio pelo Outlook instalado (COM), igual ao Relatorio_Vendas/main.py — sem SMTP."""

from __future__ import annotations

import re

from dotenv import load_dotenv

from app_paths import project_root
from destino_email import ModoEnvio, resolver_destinos

load_dotenv(project_root() / ".env")


def _outlook_separar_enderecos(s: str) -> str:
    """Outlook (COM, locale PT-BR) espera ';' entre destinos. Vírgula gera 'não reconhece nomes'."""
    partes = [p.strip() for p in re.split(r"[;,]", s) if p.strip()]
    return "; ".join(partes)


def destinos_outlook(modo_envio: ModoEnvio = "automatico") -> tuple[str, str]:
    dest = resolver_destinos(modo_envio)
    para = _outlook_separar_enderecos(dest.para)
    cc = _outlook_separar_enderecos(dest.cc) if dest.cc else ""
    return para, cc


def send_report_email_outlook(
    subject: str,
    body_plain: str,
    *,
    html_body: str | None = None,
    dry_run: bool = False,
    modo_envio: ModoEnvio = "automatico",
) -> None:
    mail_to, mail_cc = destinos_outlook(modo_envio)
    if dry_run:
        print("--- DRY-RUN (Outlook não acionado) ---")
        print(f"Modo: {modo_envio}")
        print(f"Para: {mail_to or '(vazio)'}")
        if mail_cc:
            print(f"Cc: {mail_cc}")
        print(f"Assunto: {subject}")
        print("--- Corpo (texto) ---")
        print(body_plain)
        if html_body:
            print("--- Corpo (HTML gerado; trecho) ---")
            print(html_body[:1200] + ("…" if len(html_body) > 1200 else ""))
        return

    try:
        import win32com.client as win32
    except ImportError as e:
        raise ImportError(
            "Instale pywin32 no venv: pip install pywin32"
        ) from e

    outlook = win32.Dispatch("outlook.application")
    mail = outlook.CreateItem(0)
    mail.To = mail_to
    if mail_cc:
        mail.CC = mail_cc
    mail.Subject = subject
    mail.Body = body_plain
    if html_body:
        mail.HTMLBody = html_body
    mail.Send()
