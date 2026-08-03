"""Abre rascunho no Outlook usando relatorio_email.html já gerado."""

from __future__ import annotations

import argparse
import calendar
import sys
from datetime import date

from app_paths import project_root
from email_outlook import destinos_outlook
from relatorio_diario import montar_assunto_email, parse_yyyy_mm, periodo_mes_vigente, ultimo_dia_util_antes_de


def _periodo_por_argumentos(args: argparse.Namespace) -> tuple[date, date]:
    if args.painel_mes:
        ano, mes = parse_yyyy_mm(args.painel_mes, "--painel-mes")
        ultimo_dia = calendar.monthrange(ano, mes)[1]
        return date(ano, mes, 1), date(ano, mes, ultimo_dia)

    if args.data_referencia:
        hoje = date.fromisoformat(args.data_referencia)
    else:
        hoje = date.today()
    ontem = ultimo_dia_util_antes_de(hoje)
    return periodo_mes_vigente(ontem)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Abre rascunho Outlook do último relatório gerado.")
    p.add_argument(
        "--modo-envio",
        choices=("automatico", "manual"),
        default="manual",
        help="Escolhe lista de destinatários do .env.",
    )
    p.add_argument(
        "--painel-mes",
        type=str,
        default=None,
        metavar="YYYY-MM",
        help="Usa assunto de fechamento para o mês informado.",
    )
    p.add_argument(
        "--data-referencia",
        type=str,
        default=None,
        metavar="AAAA-MM-DD",
        help="Data de 'hoje' para o assunto (igual a relatorio_diario.py).",
    )
    args = p.parse_args(argv)

    try:
        ini, fim = _periodo_por_argumentos(args)
    except ValueError as e:
        print(f"{e}", file=sys.stderr)
        return 1

    html_path = project_root() / "relatorio_email.html"
    if not html_path.is_file():
        print(f"Arquivo não encontrado: {html_path}", file=sys.stderr)
        return 1

    html = html_path.read_text(encoding="utf-8")
    assunto = montar_assunto_email(ini, fim)

    try:
        import win32com.client as win32
    except ImportError as e:
        print("Instale pywin32 no venv: pip install pywin32", file=sys.stderr)
        raise SystemExit(1) from e

    para, cc = destinos_outlook(args.modo_envio)
    outlook = win32.Dispatch("outlook.application")
    mail = outlook.CreateItem(0)
    mail.To = para
    if cc:
        mail.CC = cc
    mail.Subject = assunto
    mail.HTMLBody = html
    mail.Display()
    print("Rascunho aberto no Outlook para revisão.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
