"""
Relatório diário: cotações e pedidos em R$ (dia anterior, grade do mês, acumulado do mês).
Gera corpo HTML + texto plano; padrão `relatorio_email.html`. Envia e-mail (HTML + alternativa texto).
"""

from __future__ import annotations

import argparse
import calendar
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import db_config
import snapshot_store
from app_paths import project_root
from destino_email import ModoEnvio, resolver_destinos
from email_outlook import send_report_email_outlook
from email_send import send_report_email
try:
    from queries_relatorio_diario import (
        fetch_serie_cotacoes_por_dia,
        fetch_serie_pedidos_por_dia,
        totais_pedidos_periodo,
    )
except ImportError:
    from queries_public import (
        fetch_serie_cotacoes_por_dia,
        fetch_serie_pedidos_por_dia,
        totais_pedidos_periodo,
    )


def _alerta_windows_se_frozen(titulo: str, texto: str) -> None:
    """No .exe (--onefile), stderr não aparece; mostra caixa de diálogo para o usuário ver o erro."""
    if not getattr(sys, "frozen", False):
        return
    try:
        import ctypes

        MB_ICONERROR = 0x10
        ctypes.windll.user32.MessageBoxW(0, texto, titulo, MB_ICONERROR)
    except Exception:
        pass

MES_PT = (
    "",
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)

CREDITO_RELATORIO_TEXTO = (
    "Desenvolvido por CS Analytics para Helibombas Helicoidal."
)


def format_brl(value: float) -> str:
    neg = value < 0
    value = abs(value)
    s = f"{value:.2f}"
    inteiro, dec = s.split(".")
    buf = []
    while inteiro:
        buf.append(inteiro[-3:])
        inteiro = inteiro[:-3]
    inteiro_fmt = ".".join(reversed(buf))
    out = f"R$ {inteiro_fmt},{dec}"
    return f"- {out}" if neg else out


def periodo_mes_vigente(ontem: date) -> tuple[date, date]:
    inicio = date(ontem.year, ontem.month, 1)
    return inicio, ontem


def periodo_yoy(ontem: date) -> tuple[date, date]:
    """Mesmo recorte no ano anterior (trata 29/02)."""
    inicio = date(ontem.year - 1, ontem.month, 1)
    ultimo = calendar.monthrange(ontem.year - 1, ontem.month)[1]
    dia = min(ontem.day, ultimo)
    fim = date(ontem.year - 1, ontem.month, dia)
    return inicio, fim


def pct_variacao(atual: float, anterior: float) -> str:
    if abs(anterior) < 1e-9:
        if abs(atual) < 1e-9:
            return "0%"
        return "n/d (base zero)"
    p = (atual - anterior) / anterior * 100.0
    return f"{p:.0f}%" if abs(p - round(p)) < 0.05 else f"{p:.1f}%"


def periodo_mes_completo(ano: int, mes: int) -> tuple[date, date]:
    ultimo = calendar.monthrange(ano, mes)[1]
    return date(ano, mes, 1), date(ano, mes, ultimo)


def iter_dias_uteis(inicio: date, fim: date):
    d = inicio
    while d <= fim:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


def grade_semanas(serie: dict[date, float], inicio: date, fim: date) -> list[str]:
    dias = list(iter_dias_uteis(inicio, fim))
    linhas: list[str] = []
    for i in range(0, len(dias), 5):
        chunk = dias[i : i + 5]
        partes = []
        for d in chunk:
            v = serie.get(d, 0.0)
            partes.append(f"{d.strftime('%d/%m/%Y')}: {format_brl(v)}")
        linhas.append("  |  ".join(partes))
    return linhas


def grade_semanas_pedidos(
    valores: dict[date, float],
    qtds: dict[date, int],
    inicio: date,
    fim: date,
) -> list[str]:
    dias = list(iter_dias_uteis(inicio, fim))
    linhas: list[str] = []
    for i in range(0, len(dias), 5):
        chunk = dias[i : i + 5]
        partes = []
        for d in chunk:
            v = valores.get(d, 0.0)
            n = qtds.get(d, 0)
            partes.append(
                f"{d.strftime('%d/%m/%Y')}: {format_brl(v)} ({n} vendas)"
            )
        linhas.append("  |  ".join(partes))
    return linhas


def soma_periodo(serie: dict[date, float], inicio: date, fim: date) -> float:
    d = inicio
    t = 0.0
    while d <= fim:
        t += serie.get(d, 0.0)
        d += timedelta(days=1)
    return t


def _html_esc(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _variacao_cor_html(s: str) -> str:
    t = _html_esc(s)
    if "n/d" in s.lower():
        return f'<span style="color:#64748b;">{t}</span>'
    s_st = s.strip()
    if s_st.startswith("-"):
        return f'<span style="color:#b91c1c;font-weight:600;">{t}</span>'
    return f'<span style="color:#047857;font-weight:600;">{t}</span>'


def _semanas_uteis_chunks(inicio: date, fim: date) -> list[list[date]]:
    dias = list(iter_dias_uteis(inicio, fim))
    return [dias[i : i + 5] for i in range(0, len(dias), 5)]


def ultimo_dia_util_antes_de(d: date) -> date:
    """Retorna o último dia útil estritamente antes de *d* (não inclui *d*)."""
    anterior = d - timedelta(days=1)
    while anterior.weekday() >= 5:
        anterior -= timedelta(days=1)
    return anterior


def _ultimo_dia_util_do_periodo(inicio: date, fim: date) -> date:
    """Retorna o último dia útil entre início e fim (inclusive)."""
    d = fim
    while d >= inicio:
        if d.weekday() < 5:
            return d
        d -= timedelta(days=1)
    return fim


def _rotulo_dados_ate(inicio: date, fim: date) -> tuple[date, str]:
    """Data do cabeçalho 'Dados até' e sufixo quando o fim civil cai em fim de semana."""
    ultimo = _ultimo_dia_util_do_periodo(inicio, fim)
    if ultimo < fim:
        return ultimo, " (último dia útil)"
    return ultimo, ""


def montar_assunto_email(ini: date, fim: date) -> str:
    """Assunto padrão do e-mail (diário, fechamento ou rascunho manual)."""
    dados_ate = _ultimo_dia_util_do_periodo(ini, fim)
    return (
        f"Comercial | Cotações e pedidos de venda — {MES_PT[fim.month]}/{fim.year} "
        f"(até {dados_ate.strftime('%d/%m/%Y')})"
    )


def montar_corpo(
    hoje: date,
    ontem: date,
    cot_mes: dict[date, float],
    ped_mes_val: dict[date, float],
    ped_mes_qtd: dict[date, int],
    *,
    ped_mtd_valor: float,
    ped_mtd_qtd: int,
    ped_yoy_valor: float,
    ped_yoy_qtd: int,
    ini_y: date,
    fim_y: date,
    modo_status_cotacoes: str,
    origem_valor_cotacoes: str,
    excluir_itens_cancelados_cotacoes: bool,
    linhas_fechamento: list[str],
    atualizado_em: date | None = None,
    ini_periodo: date | None = None,
    fim_periodo: date | None = None,
) -> tuple[str, str]:
    ini, fim = (ini_periodo, fim_periodo) if ini_periodo and fim_periodo else periodo_mes_vigente(ontem)
    em = atualizado_em if atualizado_em is not None else hoje
    dados_ate, sufixo_dados_ate = _rotulo_dados_ate(ini, fim)
    ultimo_dia_util = dados_ate

    c_ont = cot_mes.get(ultimo_dia_util, 0.0)
    p_ont_v = ped_mes_val.get(ultimo_dia_util, 0.0)
    p_ont_q = ped_mes_qtd.get(ultimo_dia_util, 0)

    mtd_c = soma_periodo(cot_mes, ini, fim)
    mtd_p_v = ped_mtd_valor
    mtd_p_q = ped_mtd_qtd

    mes_nome = MES_PT[fim.month]
    ano_painel = fim.year
    var_v = pct_variacao(ped_mtd_valor, ped_yoy_valor)
    var_q = pct_variacao(float(ped_mtd_qtd), float(ped_yoy_qtd))
    ano_ant = ano_painel - 1
    dados_ate_fmt = dados_ate.strftime("%d/%m/%Y")

    # --- HTML executivo ---
    h = _html_esc
    chunks_cot = _semanas_uteis_chunks(ini, fim)
    chunks_ped = chunks_cot

    rows_cot_html: list[str] = []
    for chunk in chunks_cot:
        cells = []
        for d in chunk:
            cells.append(
                "<td style=\"vertical-align:top;padding:10px 8px;border:1px solid #e2e8f0;"
                "background:#fff;width:20%;\">"
                f"<div style=\"font-size:11px;color:#64748b;font-weight:600;\">{h(d.strftime('%d/%m'))}</div>"
                f"<div style=\"font-size:14px;font-weight:700;color:#0f172a;margin-top:4px;\">"
                f"{h(format_brl(cot_mes.get(d, 0.0)))}</div></td>"
            )
        while len(cells) < 5:
            cells.append(
                "<td style=\"padding:10px;border:1px solid #e2e8f0;background:#fafafa;\"></td>"
            )
        rows_cot_html.append("<tr>" + "".join(cells) + "</tr>")

    rows_ped_html: list[str] = []
    for chunk in chunks_ped:
        cells = []
        for d in chunk:
            v = ped_mes_val.get(d, 0.0)
            n = ped_mes_qtd.get(d, 0)
            cells.append(
                "<td style=\"vertical-align:top;padding:10px 8px;border:1px solid #e2e8f0;"
                "background:#fff;width:20%;\">"
                f"<div style=\"font-size:11px;color:#64748b;font-weight:600;\">{h(d.strftime('%d/%m'))}</div>"
                f"<div style=\"font-size:14px;font-weight:700;color:#0f172a;margin-top:4px;\">"
                f"{h(format_brl(v))}</div>"
                f"<div style=\"font-size:12px;color:#475569;margin-top:2px;\">{n} vendas</div></td>"
            )
        while len(cells) < 5:
            cells.append(
                "<td style=\"padding:10px;border:1px solid #e2e8f0;background:#fafafa;\"></td>"
            )
        rows_ped_html.append("<tr>" + "".join(cells) + "</tr>")

    fech_html = ""
    if linhas_fechamento:
        fech_li = "".join(
            f"<tr><td style=\"padding:8px 12px;border-bottom:1px solid #fde68a;\">"
            f"{h(line)}</td></tr>"
            for line in linhas_fechamento
        )
        fech_html = (
            "<p style=\"margin:28px 0 10px 0;font-size:11px;font-weight:700;"
            "letter-spacing:0.08em;text-transform:uppercase;color:#92400e;\">"
            "Fechamento e revisões</p>"
            "<table width=\"100%\" style=\"border-collapse:collapse;background:#fffbeb;"
            "border:1px solid #fcd34d;border-radius:6px;overflow:hidden;\">"
            f"{fech_li}</table>"
        )

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#e2e8f0;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#e2e8f0;padding:20px 12px;">
<tr><td align="center">
<table width="100%" style="max-width:720px;border-collapse:collapse;background:#ffffff;
border-radius:10px;overflow:hidden;box-shadow:0 4px 24px rgba(15,23,42,0.08);">

<tr><td style="background:#1e3a8a;color:#f8fafc;padding:22px 24px;">
<div style="font-size:11px;letter-spacing:0.14em;text-transform:uppercase;opacity:0.88;">
Painel comercial</div>
<div style="font-size:24px;font-weight:700;margin-top:6px;line-height:1.2;">
Cotações e pedidos de venda</div>
<div style="font-size:14px;margin-top:10px;opacity:0.92;">
{h(mes_nome)} {ano_painel} · Dados até <strong>{h(dados_ate_fmt)}</strong>{h(sufixo_dados_ate)}
· Atualizado em {h(em.strftime('%d/%m/%Y'))}</div>
</td></tr>

<tr><td style="padding:20px 24px 8px 24px;">
<p style="margin:0;font-size:13px;color:#475569;line-height:1.55;">
Visão executiva de <strong>cotações</strong> e <strong>pedidos de venda</strong> lançados no sistema
no mês corrente (dias úteis), com comparativo de <strong>valor</strong> e <strong>número de vendas</strong>
face ao mesmo intervalo do ano anterior.</p>
</td></tr>

<tr><td style="padding:8px 24px;">
<table width="100%" style="border-collapse:collapse;"><tr>
<td width="50%" style="vertical-align:top;padding:6px;">
<table width="100%" style="border-collapse:collapse;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;">
<tr><td style="padding:18px 16px;">
<div style="font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.06em;font-weight:600;">
Cotações · último dia útil</div>
<div style="font-size:26px;font-weight:700;color:#0f172a;margin-top:6px;">{h(format_brl(c_ont))}</div>
</td></tr></table>
</td>
<td width="50%" style="vertical-align:top;padding:6px;">
<table width="100%" style="border-collapse:collapse;background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;">
<tr><td style="padding:18px 16px;">
<div style="font-size:11px;color:#64748b;text-transform:uppercase;letter-spacing:0.06em;font-weight:600;">
Pedidos de venda · último dia útil</div>
<div style="font-size:26px;font-weight:700;color:#0f172a;margin-top:6px;">{h(format_brl(p_ont_v))}</div>
<div style="font-size:14px;color:#334155;margin-top:4px;font-weight:600;">{p_ont_q} vendas</div>
</td></tr></table>
</td>
</tr></table>
</td></tr>

<tr><td style="padding:16px 24px 8px 24px;">
<p style="margin:0 0 10px 0;font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">
Acumulado no mês</p>
<table width="100%" style="border-collapse:collapse;font-size:14px;">
<tr style="background:#f8fafc;">
<th style="text-align:left;padding:12px 14px;border:1px solid #e2e8f0;font-weight:600;">Indicador</th>
<th style="text-align:right;padding:12px 14px;border:1px solid #e2e8f0;font-weight:600;">Valor</th>
</tr>
<tr>
<td style="padding:12px 14px;border:1px solid #e2e8f0;">Cotações no período</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;font-weight:700;">{h(format_brl(mtd_c))}</td>
</tr>
<tr>
<td style="padding:12px 14px;border:1px solid #e2e8f0;">Pedidos de venda (R$)</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;font-weight:700;">{h(format_brl(mtd_p_v))}</td>
</tr>
<tr>
<td style="padding:12px 14px;border:1px solid #e2e8f0;">Número de vendas</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;font-weight:700;">{mtd_p_q}</td>
</tr>
</table>
<p style="margin:8px 0 0 0;font-size:12px;color:#64748b;">
Intervalo: {h(ini.strftime('%d/%m/%Y'))} a {h(fim.strftime('%d/%m/%Y'))} ({h(mes_nome)} {ano_painel}).</p>
</td></tr>

<tr><td style="padding:16px 24px 8px 24px;">
<p style="margin:0 0 10px 0;font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">
Pedidos de venda · mesmo período vs. {ano_ant}</p>
<table width="100%" style="border-collapse:collapse;font-size:14px;">
<tr style="background:#f8fafc;">
<th style="text-align:left;padding:12px 14px;border:1px solid #e2e8f0;font-weight:600;">Métrica</th>
<th style="text-align:right;padding:12px 14px;border:1px solid #e2e8f0;font-weight:600;">{ano_ant}</th>
<th style="text-align:right;padding:12px 14px;border:1px solid #e2e8f0;font-weight:600;">{ano_painel}</th>
<th style="text-align:right;padding:12px 14px;border:1px solid #e2e8f0;font-weight:600;">Variação</th>
</tr>
<tr>
<td style="padding:12px 14px;border:1px solid #e2e8f0;">Valor em pedidos de venda (R$)</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;">{h(format_brl(ped_yoy_valor))}</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;font-weight:700;">{h(format_brl(ped_mtd_valor))}</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;">{_variacao_cor_html(var_v)}</td>
</tr>
<tr>
<td style="padding:12px 14px;border:1px solid #e2e8f0;">Número de vendas</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;">{ped_yoy_qtd}</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;font-weight:700;">{ped_mtd_qtd}</td>
<td style="padding:12px 14px;border:1px solid #e2e8f0;text-align:right;">{_variacao_cor_html(var_q)}</td>
</tr>
</table>
<p style="margin:8px 0 0 0;font-size:12px;color:#64748b;">
Janela {ano_ant}: {h(ini_y.strftime('%d/%m/%Y'))} — {h(fim_y.strftime('%d/%m/%Y'))}.</p>
</td></tr>

<tr><td style="padding:16px 24px 8px 24px;">
<p style="margin:0 0 10px 0;font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">
Série diária · cotações (R$, dias úteis)</p>
<table width="100%" style="border-collapse:collapse;background:#f8fafc;">{"".join(rows_cot_html)}</table>
</td></tr>

<tr><td style="padding:16px 24px 8px 24px;">
<p style="margin:0 0 10px 0;font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#64748b;">
Série diária · pedidos de venda (R$ e nº vendas)</p>
<table width="100%" style="border-collapse:collapse;background:#f8fafc;">{"".join(rows_ped_html)}</table>
</td></tr>

<tr><td style="padding:8px 24px 8px 24px;">{fech_html}</td></tr>
<tr><td style="padding:14px 24px 22px 24px;border-top:1px solid #e2e8f0;text-align:center;">
<p style="margin:0;font-size:10px;color:#94a3b8;line-height:1.45;letter-spacing:0.02em;">
Desenvolvido por <strong style="color:#64748b;font-weight:600;">CS Analytics</strong>
para Helibombas Helicoidal.
</p>
</td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""

    # --- Texto plano (alternativa / arquivo .txt) ---
    linhas_txt = [
        "PAINEL COMERCIAL — COTAÇÕES E PEDIDOS DE VENDA",
        f"{mes_nome} {ano_painel} · Dados até {dados_ate_fmt}{sufixo_dados_ate} · Atualizado em {em.strftime('%d/%m/%Y')}",
        "",
        "RESUMO (ÚLTIMO DIA ÚTIL)",
        "─" * 44,
        f"  Cotações (R$)              {format_brl(c_ont)}",
        f"  Pedidos de venda (R$)      {format_brl(p_ont_v)}  |  {p_ont_q} vendas",
        "",
        "ACUMULADO NO MÊS",
        "─" * 44,
        f"  Cotações                   {format_brl(mtd_c)}",
        f"  Pedidos de venda (R$)      {format_brl(mtd_p_v)}",
        f"  Número de vendas           {mtd_p_q}",
        f"  Período                    {ini.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}",
        "",
        f"PEDIDOS DE VENDA — MESMO PERÍODO vs. {ano_ant}",
        "─" * 44,
        f"  Valor (R$)                 {format_brl(ped_yoy_valor)}  →  {format_brl(ped_mtd_valor)}  ({var_v})",
        f"  Número de vendas           {ped_yoy_qtd}  →  {ped_mtd_qtd}  ({var_q})",
        f"  Base {ano_ant}              {ini_y.strftime('%d/%m/%Y')} a {fim_y.strftime('%d/%m/%Y')}",
        "",
        f"SÉRIE DIÁRIA — COTAÇÕES ({mes_nome}, dias úteis)",
        "─" * 44,
        *grade_semanas(cot_mes, ini, fim),
        "",
        f"SÉRIE DIÁRIA — PEDIDOS DE VENDA ({mes_nome}, dias úteis)",
        "─" * 44,
        *grade_semanas_pedidos(ped_mes_val, ped_mes_qtd, ini, fim),
    ]
    if linhas_fechamento:
        linhas_txt.extend(
            ["", "FECHAMENTO / REVISÕES", "─" * 44, *linhas_fechamento]
        )

    linhas_txt.extend(["", CREDITO_RELATORIO_TEXTO])

    plain = "\n".join(linhas_txt)
    return html, plain


def executar_fechamento_mes(
    conn,
    ano: int,
    mes: int,
    store: dict,
    *,
    modo_status_cotacoes: str,
    origem_valor_cotacoes: str,
    excluir_itens_cancelados: bool,
) -> tuple[list[str], dict[date, float], dict[date, float]]:
    ini, fim = periodo_mes_completo(ano, mes)
    cot_now = fetch_serie_cotacoes_por_dia(
        conn,
        ini,
        fim,
        modo_status_cotacoes=modo_status_cotacoes,
        origem_valor=origem_valor_cotacoes,
        excluir_itens_cancelados=excluir_itens_cancelados,
    )
    ped_now_val, ped_now_qtd = fetch_serie_pedidos_por_dia(conn, ini, fim)

    prev = snapshot_store.get_snapshot_mes(store, ano, mes)
    linhas: list[str] = []
    if prev is None:
        linhas.append(
            f"Primeiro registro de snapshot para {ano}-{mes:02d}: nenhuma comparação anterior."
        )
    else:
        cot_prev, ped_prev, ped_qtd_prev, tinha_qtd = prev
        all_c_dates = sorted(set(cot_prev) | set(cot_now))
        mud_c: list[tuple[date, float, float]] = []
        for d in all_c_dates:
            a = cot_prev.get(d, 0.0)
            b = cot_now.get(d, 0.0)
            if abs(a - b) > 0.005:
                mud_c.append((d, a, b))

        all_p_dates = sorted(set(ped_prev) | set(ped_now_val))
        mud_p: list[tuple[date, float, float]] = []
        for d in all_p_dates:
            a = ped_prev.get(d, 0.0)
            b = ped_now_val.get(d, 0.0)
            if abs(a - b) > 0.005:
                mud_p.append((d, a, b))

        mud_q = (
            snapshot_store.diff_contagens(ped_qtd_prev, ped_now_qtd)
            if tinha_qtd
            else []
        )

        if not mud_c and not mud_p and not mud_q:
            linhas.append(
                f"Nenhuma alteração detectada nos totais diários de {MES_PT[mes]} {ano} em relação ao último snapshot."
            )
        else:
            dias_afetados = sorted(
                {d for d, _, _ in mud_c}
                | {d for d, _, _ in mud_p}
                | {d for d, _, _ in mud_q}
            )
            linhas.append(
                "Dias com revisão em relação ao snapshot anterior "
                "(conferir valor em R$ e número de vendas nessas datas):"
            )
            for d in dias_afetados:
                linhas.append(f"  • {d.strftime('%d/%m/%Y')}")
            linhas.append("")
            linhas.append("Detalhamento:")
            for d, a, b in mud_c:
                linhas.append(
                    f"Cotações — {d.strftime('%d/%m/%Y')}: valor revisado de {format_brl(a)} para {format_brl(b)}."
                )
            for d, a, b in mud_p:
                linhas.append(
                    f"Pedidos de venda — {d.strftime('%d/%m/%Y')}: valor revisado de {format_brl(a)} para {format_brl(b)}."
                )
            for d, a, b in mud_q:
                linhas.append(
                    f"Número de vendas — {d.strftime('%d/%m/%Y')}: de {a} para {b}."
                )

        if not tinha_qtd:
            linhas.append(
                "Snapshots anteriores não continham número de vendas por dia; "
                "a comparação de quantidade passa a valer a partir do próximo fechamento."
            )

    n_vendas_mes = sum(ped_now_qtd.values())
    linhas.append(
        f"Totais finais do mês ({MES_PT[mes]} {ano}): cotações {format_brl(sum(cot_now.values()))} | "
        f"pedidos de venda {format_brl(sum(ped_now_val.values()))} | "
        f"Nº vendas no mês: {n_vendas_mes}."
    )

    snapshot_store.save_snapshot_mes(
        store, ano, mes, cot_now, ped_now_val, ped_now_qtd
    )
    return linhas, cot_now, ped_now_val


def parse_yyyy_mm(s: str, flag: str) -> tuple[int, int]:
    parts = s.strip().split("-")
    if len(parts) != 2:
        raise ValueError(f"Use YYYY-MM em {flag}")
    y, m = int(parts[0]), int(parts[1])
    if m < 1 or m > 12:
        raise ValueError(f"Mês inválido em {flag} (use 01–12)")
    return y, m


def parse_fechar_mes(s: str) -> tuple[int, int]:
    return parse_yyyy_mm(s, "--fechar-mes")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Relatório diário: cotações e pedidos em R$ (mês vigente). Envia e-mail pelo Outlook por padrão."
    )
    ref = p.add_mutually_exclusive_group()
    ref.add_argument(
        "--data-referencia",
        type=str,
        default=None,
        help="Data de 'hoje' para o cálculo (AAAA-MM-DD). Padrão: data do sistema.",
    )
    ref.add_argument(
        "--painel-mes",
        type=str,
        default=None,
        metavar="YYYY-MM",
        help=(
            "Gera o painel do mês civil completo (dados até o último dia do mês). "
            "Útil após feriado no dia 1. 'Atualizado em' usa a data real de execução."
        ),
    )
    ref.add_argument(
        "--periodo-livre",
        type=str,
        default=None,
        nargs=2,
        metavar=("DATA_INI", "DATA_FIM"),
        help=(
            "Período personalizado: DATA_INI e DATA_FIM no formato AAAA-MM-DD. "
            "Ex: --periodo-livre 2026-04-01 2026-04-30"
        ),
    )
    g_cot = p.add_mutually_exclusive_group()
    g_cot.add_argument(
        "--cotacoes-so-abertas",
        action="store_true",
        help="Cotações: apenas STATUS A ou O (mais restrito que o padrão 554).",
    )
    g_cot.add_argument(
        "--cotacoes-todos-status",
        action="store_true",
        help="Cotações: sem filtro de STATUS no cabeçalho (diagnóstico).",
    )
    p.add_argument(
        "--cotacoes-vlr-cabecalho",
        action="store_true",
        help=(
            "Cotações: usar VLRORCADO do cabeçalho (padrão: soma VLRTOTAL de todas as linhas do item)."
        ),
    )
    p.add_argument(
        "--cotacoes-excluir-itens-cancelados",
        action="store_true",
        help=(
            "Cotações: ao somar por itens, ignorar linhas com STATUS = 'C' (o ERP costuma incluir essas no total)."
        ),
    )
    p.add_argument(
        "--saida",
        type=str,
        default="relatorio_email.html",
        help="Arquivo de saída: use .html para o layout executivo ou .txt para texto puro.",
    )
    p.add_argument(
        "--nao-salvar-snapshot",
        action="store_true",
        help="Não atualizar relatorio_snapshot.json ao final.",
    )
    p.add_argument(
        "--fechar-mes",
        type=str,
        default=None,
        metavar="YYYY-MM",
        help="Recalcula o mês indicado, compara com snapshot e atualiza o arquivo de snapshot.",
    )
    p.add_argument(
        "--sem-fechamento-automatico",
        action="store_true",
        help="No dia 1 do mês, não inclui fechamento do mês anterior no texto.",
    )
    p.add_argument(
        "--sem-email",
        action="store_true",
        help="Não envia e-mail (só grava o .txt). Sem esta opção, envia pelo Outlook.",
    )
    p.add_argument(
        "--enviar-email",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    p.add_argument(
        "--smtp",
        action="store_true",
        help="Usa SMTP (.env SMTP_*) em vez do Outlook ao enviar.",
    )
    p.add_argument(
        "--dry-run-email",
        action="store_true",
        help="Mostra assunto e corpo sem enviar.",
    )
    p.add_argument(
        "--modo-envio",
        choices=("automatico", "manual"),
        default="automatico",
        help=(
            "Destinatários do .env: automatico (EMAIL_AUTOMATICO_*) ou "
            "manual (EMAIL_MANUAL_*)."
        ),
    )
    args = p.parse_args(argv)
    modo_envio: ModoEnvio = args.modo_envio

    if args.cotacoes_so_abertas:
        modo_cot = "ao"
    elif args.cotacoes_todos_status:
        modo_cot = "todos"
    else:
        modo_cot = "aeox"

    origem_cot = "cabecalho" if args.cotacoes_vlr_cabecalho else "itens"
    excluir_oi_c = args.cotacoes_excluir_itens_cancelados

    data_execucao = date.today()
    atualizado_em: date | None = None
    ini_periodo_livre: date | None = None
    fim_periodo_livre: date | None = None

    if args.painel_mes:
        try:
            py, pm = parse_yyyy_mm(args.painel_mes, "--painel-mes")
        except ValueError as e:
            print(f"{e}", file=sys.stderr)
            return 1
        u = calendar.monthrange(py, pm)[1]
        ontem = date(py, pm, u)
        hoje = ontem + timedelta(days=1)
        atualizado_em = data_execucao
    elif args.periodo_livre:
        try:
            ini_periodo_livre = date.fromisoformat(args.periodo_livre[0])
            fim_periodo_livre = date.fromisoformat(args.periodo_livre[1])
        except ValueError:
            print(
                "--periodo-livre: datas devem estar no formato AAAA-MM-DD.",
                file=sys.stderr,
            )
            return 1
        if ini_periodo_livre > fim_periodo_livre:
            print("--periodo-livre: DATA_INI não pode ser posterior a DATA_FIM.", file=sys.stderr)
            return 1
        ontem = fim_periodo_livre
        hoje = ontem + timedelta(days=1)
        atualizado_em = data_execucao
    elif args.data_referencia:
        hoje = date.fromisoformat(args.data_referencia)
        ontem = ultimo_dia_util_antes_de(hoje)
    else:
        hoje = data_execucao
        ontem = ultimo_dia_util_antes_de(hoje)

    if ini_periodo_livre and fim_periodo_livre:
        ini, fim = ini_periodo_livre, fim_periodo_livre
    else:
        ini, fim = periodo_mes_vigente(ontem)
    ini_y = date(ini.year - 1, ini.month, ini.day)
    fim_y_ultimo = calendar.monthrange(fim.year - 1, fim.month)[1]
    fim_y = date(fim.year - 1, fim.month, min(fim.day, fim_y_ultimo))

    store = snapshot_store.load_store()
    linhas_fechamento: list[str] = []

    try:
        conn = db_config.connect()
    except Exception as e:
        print(f"Erro de conexão: {e}", file=sys.stderr)
        return 1

    try:
        if args.fechar_mes:
            y, m = parse_fechar_mes(args.fechar_mes)
            try:
                fech_lines, _, _ = executar_fechamento_mes(
                    conn,
                    y,
                    m,
                    store,
                    modo_status_cotacoes=modo_cot,
                    origem_valor_cotacoes=origem_cot,
                    excluir_itens_cancelados=excluir_oi_c,
                )
            except Exception as e:
                print(f"Erro SQL em --fechar-mes: {e}", file=sys.stderr)
                return 1
            linhas_fechamento.extend(fech_lines)

        try:
            cot_mes = fetch_serie_cotacoes_por_dia(
                conn,
                ini,
                fim,
                modo_status_cotacoes=modo_cot,
                origem_valor=origem_cot,
                excluir_itens_cancelados=excluir_oi_c,
            )
        except Exception as e:
            print(f"Erro SQL na query de cotações (mês vigente): {e}", file=sys.stderr)
            return 1
        try:
            ped_mes_val, ped_mes_qtd = fetch_serie_pedidos_por_dia(conn, ini, fim)
        except Exception as e:
            print(f"Erro SQL na query de pedidos (mês vigente): {e}", file=sys.stderr)
            return 1
        try:
            ped_mtd_valor, ped_mtd_qtd = totais_pedidos_periodo(conn, ini, fim)
            ped_yoy_valor, ped_yoy_qtd = totais_pedidos_periodo(conn, ini_y, fim_y)
        except Exception as e:
            print(f"Erro SQL nos totais YoY de pedidos: {e}", file=sys.stderr)
            return 1
        if ontem.month != hoje.month and not args.sem_fechamento_automatico and not args.fechar_mes:
            ym = ontem.year
            mm = ontem.month
            try:
                fech_lines, _, _ = executar_fechamento_mes(
                    conn,
                    ym,
                    mm,
                    store,
                    modo_status_cotacoes=modo_cot,
                    origem_valor_cotacoes=origem_cot,
                    excluir_itens_cancelados=excluir_oi_c,
                )
            except Exception as e:
                print(f"Erro SQL no fechamento automático do mês: {e}", file=sys.stderr)
                return 1
            linhas_fechamento.extend(fech_lines)

        corpo_html, corpo_txt = montar_corpo(
            hoje,
            ontem,
            cot_mes,
            ped_mes_val,
            ped_mes_qtd,
            ped_mtd_valor=ped_mtd_valor,
            ped_mtd_qtd=ped_mtd_qtd,
            ped_yoy_valor=ped_yoy_valor,
            ped_yoy_qtd=ped_yoy_qtd,
            ini_y=ini_y,
            fim_y=fim_y,
            modo_status_cotacoes=modo_cot,
            origem_valor_cotacoes=origem_cot,
            excluir_itens_cancelados_cotacoes=excluir_oi_c,
            linhas_fechamento=linhas_fechamento,
            atualizado_em=atualizado_em,
            ini_periodo=ini_periodo_livre,
            fim_periodo=fim_periodo_livre,
        )

        if not args.nao_salvar_snapshot:
            snapshot_store.save_snapshot_mes(
                store,
                ontem.year,
                ontem.month,
                cot_mes,
                ped_mes_val,
                ped_mes_qtd,
            )
        snapshot_store.save_store(store)

    finally:
        conn.close()

    out_path = Path(args.saida)
    if not out_path.is_absolute():
        out_path = project_root() / out_path
    if out_path.suffix.lower() == ".html":
        out_path.write_text(corpo_html, encoding="utf-8")
    else:
        out_path.write_text(corpo_txt, encoding="utf-8")
    print(corpo_txt)
    print(
        f"\n[Arquivo salvo em: {out_path.resolve()} — e-mail usa HTML + texto]",
        file=sys.stderr,
    )

    assunto = montar_assunto_email(ini, fim)
    enviar = not args.sem_email and not args.dry_run_email

    if args.dry_run_email:
        if args.smtp:
            send_report_email(
                assunto,
                corpo_txt,
                html_body=corpo_html,
                dry_run=True,
                modo_envio=modo_envio,
            )
        else:
            send_report_email_outlook(
                assunto,
                corpo_txt,
                html_body=corpo_html,
                dry_run=True,
                modo_envio=modo_envio,
            )
    elif enviar:
        try:
            dest = resolver_destinos(modo_envio)
            if args.smtp:
                send_report_email(
                    assunto,
                    corpo_txt,
                    html_body=corpo_html,
                    dry_run=False,
                    modo_envio=modo_envio,
                )
                print("E-mail enviado (SMTP).", file=sys.stderr)
            else:
                send_report_email_outlook(
                    assunto,
                    corpo_txt,
                    html_body=corpo_html,
                    dry_run=False,
                    modo_envio=modo_envio,
                )
                print(
                    f"E-mail enviado (Outlook, modo {modo_envio}) → "
                    f"Para: {dest.para}  |  Cc: {dest.cc or '(sem)'}",
                    file=sys.stderr,
                )
        except Exception as e:
            err = f"Falha ao enviar e-mail: {e}"
            print(err, file=sys.stderr)
            _alerta_windows_se_frozen(
                "Relatório — e-mail não enviado",
                f"{e}\n\n"
                "O HTML foi salvo na pasta do programa.\n"
                "Para ver a mensagem completa, abra o Prompt de comando nesta pasta "
                "e execute: RelatorioDiarioComercial.exe",
            )
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
