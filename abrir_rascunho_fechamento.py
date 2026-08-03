"""Compat: abre rascunho de fechamento (delegando para script genérico)."""

from __future__ import annotations

import argparse
from abrir_rascunho_relatorio import main as abrir_rascunho_main


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Abre rascunho Outlook do fechamento gerado.")
    p.add_argument("mes", metavar="YYYY-MM", help="Mês do fechamento, ex.: 2026-05")
    args = p.parse_args(argv)
    return abrir_rascunho_main(["--modo-envio", "manual", "--painel-mes", args.mes])


if __name__ == "__main__":
    raise SystemExit(main())
