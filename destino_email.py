"""Destinatários padrão do relatório diário (configure via .env em produção)."""

from __future__ import annotations

import os

# Padrões vazios no repositório público — preencha EMAIL_PARA / EMAIL_CC no .env
EMAIL_PADRAO_PARA = os.getenv("EMAIL_PARA_DEFAULT", "")

EMAIL_PADRAO_CC = os.getenv("EMAIL_CC_DEFAULT", "")

# Nome legado usado em vários módulos (= mesmo que PARA)
EMAIL_PADRAO_COMERCIAL = EMAIL_PADRAO_PARA

_SEM_CC_MARKER = frozenset({"-", "0", "none", "sem", "nenhum"})
_MODO_TESTE_ON = frozenset({"1", "true", "sim", "yes"})


def email_cc_efetivo() -> str:
    """
    Cc para envio: .env EMAIL_CC; se vazio, usa padrão do código, exceto em modo teste.
    MODO_TESTE_EMAIL=1 (ou true/sim/yes): não aplica cópia padrão; só envia Cc se EMAIL_CC
    tiver endereços. EMAIL_CC=- (ou none/sem/nenhum/0) força sem cópia mesmo fora do modo teste.
    """
    raw = (os.getenv("EMAIL_CC") or "").strip()
    if raw.lower() in _SEM_CC_MARKER:
        return ""
    if (os.getenv("MODO_TESTE_EMAIL") or "").strip().lower() in _MODO_TESTE_ON:
        return raw
    return raw or EMAIL_PADRAO_CC
