"""Destinatários de e-mail por modo de envio — sempre via .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

ModoEnvio = Literal["automatico", "manual"]

_SEM_CC_MARKER = frozenset({"-", "0", "none", "sem", "nenhum"})

_CHAVES: dict[ModoEnvio, tuple[str, str]] = {
    "automatico": ("EMAIL_AUTOMATICO_PARA", "EMAIL_AUTOMATICO_CC"),
    "manual": ("EMAIL_MANUAL_PARA", "EMAIL_MANUAL_CC"),
}


@dataclass(frozen=True)
class DestinosEmail:
    para: str
    cc: str
    modo: ModoEnvio


def _cc_efetivo(raw: str) -> str:
    if raw.lower() in _SEM_CC_MARKER:
        return ""
    return raw


def resolver_destinos(modo: ModoEnvio) -> DestinosEmail:
    """
    Lê destinatários do .env conforme o modo:
      - automatico: agendamento / relatório diário com envio
      - manual: fechamento, rascunho Outlook, envios pelo app em fechamento/período
    """
    para_key, cc_key = _CHAVES[modo]
    para = (os.getenv(para_key) or "").strip()
    cc = _cc_efetivo((os.getenv(cc_key) or "").strip())

    if not para:
        legado_para = (os.getenv("EMAIL_PARA") or "").strip()
        if legado_para and modo == "automatico":
            para = legado_para
            legado_cc = _cc_efetivo((os.getenv("EMAIL_CC") or "").strip())
            if legado_cc and not cc:
                cc = legado_cc

    if not para:
        rotulo = "automático" if modo == "automatico" else "manual"
        raise ValueError(
            f"Configure {para_key} no .env (envio {rotulo}). "
            f"Cc opcional em {cc_key} (use '-' para sem cópia)."
        )

    return DestinosEmail(para=para, cc=cc, modo=modo)


def chaves_env_modo(modo: ModoEnvio) -> tuple[str, str]:
    return _CHAVES[modo]
