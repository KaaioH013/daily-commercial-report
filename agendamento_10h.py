"""Fluxo do agendamento diário das 10h controlado por .env."""

from __future__ import annotations

import os
import sys

import relatorio_diario
from abrir_rascunho_relatorio import main as abrir_rascunho_main
from env_settings import load_dotenv_into_environ

_TRUE_VALUES = {"1", "true", "sim", "yes", "on"}


def _envio_automatico_ativo() -> bool:
    valor = (os.getenv("ENVIO_AUTOMATICO_ATIVO") or "1").strip().lower()
    return valor in _TRUE_VALUES


def main(argv: list[str] | None = None) -> int:
    user_args = argv or []
    load_dotenv_into_environ()

    base_args = list(user_args)
    if "--modo-envio" not in base_args:
        base_args.extend(["--modo-envio", "automatico"])

    if _envio_automatico_ativo():
        print("ENVIO_AUTOMATICO_ATIVO=1 -> envia automaticamente.")
        return int(relatorio_diario.main(base_args) or 0)

    print("ENVIO_AUTOMATICO_ATIVO=0 -> gera relatório e abre rascunho para revisão.")
    run_args = list(base_args)
    if "--sem-email" not in run_args:
        run_args.append("--sem-email")

    code = int(relatorio_diario.main(run_args) or 0)
    if code != 0:
        return code

    return int(abrir_rascunho_main(["--modo-envio", "automatico"]) or 0)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
