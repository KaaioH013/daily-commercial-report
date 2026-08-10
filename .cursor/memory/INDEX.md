# Relatório Comercial Diário — Memory Index
> Atualizado: 2026-08-10 12:35

## Resumo executivo

- Aplicação Python (desktop + CLI) que gera relatório diário de cotações e pedidos de venda para a Helibombas Helicoidal.
- Consulta SQL Server via ODBC, monta HTML executivo com KPIs (diário, acumulado mês, YoY) e envia por Outlook (COM) ou SMTP.
- Interface gráfica em CustomTkinter (`app_relatorio.py`) para configuração de envio e modo de execução.
- Agendamento diário às 09h via Windows Task Scheduler (`RelatorioComercial_Diario_09h`), controlado pelo `.env` (`ENVIO_AUTOMATICO_ATIVO`).
- Queries SQL do ERP estão em módulo privado (`queries_relatorio_diario.py`), fora do Git. Fallback: `queries_public.py`.

## Mapa do repositório

| Caminho | Papel | Notas |
|---------|-------|-------|
| `relatorio_diario.py` | Core: CLI, geração HTML/TXT, envio e-mail | Argparse, modo automático/manual, fechamento |
| `app_relatorio.py` | Interface desktop CustomTkinter | Configura .env, dispara relatorio_diario.py |
| `agendamento_10h.py` | Orquestrador do agendamento diário | Lê ENVIO_AUTOMATICO_ATIVO, decide enviar ou abrir rascunho |
| `abrir_rascunho_relatorio.py` | Abre rascunho Outlook do HTML já gerado | Suporta --data-referencia e --modo-envio |
| `abrir_rascunho_fechamento.py` | Compat: delega para abrir_rascunho_relatorio.py com --painel-mes |
| `email_outlook.py` | Envio via Outlook COM | win32com, modo automático/manual |
| `email_send.py` | Envio via SMTP | Fallback/configurável |
| `destino_email.py` | Resolução de destinatários do .env | Dataclass, ModoEnvio |
| `env_settings.py` | Leitura/escrita do .env | Dataclasses, load_dotenv |
| `db_config.py` | Conexão ODBC SQL Server | pyodbc |
| `snapshot_store.py` | Persistência de snapshot mensal (JSON) | Usado no fechamento para detectar revisões |
| `enviar_relatorio_agendado.bat` | Script batch chamado pelo Task Scheduler | Barra sábado/domingo, loga em logs/ |
| `run_agendamento.vbs` | Wrapper VBScript para execução oculta | Chamado pelo Task Scheduler |
| `logs/` | Logs diários do agendamento | Formato: agendamento_YYYYMMDD.log |
| `tests/` | Testes unitários (pytest) | test_relatorio_diario.py |
| `docs/portfolio/` | Documentação do portfólio | Screenshots, README |

## Domínio / produto

Relatório comercial para coordenação de vendas da **Helibombas Helicoidal**:
- **Cotações**: valores orçados (status A, E, O, X; soma por itens ou cabeçalho)
- **Pedidos de venda**: valores e quantidade, série diária + acumulado
- **Comparação YoY**: mesmo período vs ano anterior
- **Fechamento mensal**: snapshot + detecção de revisões de dias anteriores

## Stack e ferramentas

- **Python 3.12+** (venv), sem frameworks web
- **CustomTkinter** — interface gráfica
- **pyodbc** — conexão SQL Server
- **win32com** — automação Outlook (envio e rascunho)
- **pytest** — testes
- **Windows Task Scheduler** — agendamento diário 09h

## Decisões e convenções

- **Dia útil**: `ultimo_dia_util_antes_de(hoje)` — sempre olha o último dia útil estritamente antes de hoje (ignora sáb/dom).
- **Fechamento automático**: dispara quando `ontem.month != hoje.month` (virada de mês no calendário útil). Antes era `data_execucao.day == 1`, que falhava quando dia 1 caía no fim de semana.
- **Destinatários**: `EMAIL_AUTOMATICO_*` para envio diário, `EMAIL_MANUAL_*` para fechamento/período/rascunho.
- **Snapshot**: salvo em `relatorio_snapshot.json` para detecção de revisões nos dias já fechados.
- **Task Scheduler**: tarefa `RelatorioComercial_Diario_09h` com `StartWhenAvailable=true` para recuperar horários perdidos (reboot/sleep).
- **Módulo SQL privado**: `queries_relatorio_diario.py` fora do Git (schema ERP sensível).

## Estado atual do trabalho

- **Correção de dias úteis** aplicada em 03/08/2026: `relatorio_diario.py` e `abrir_rascunho_relatorio.py`.
- **Correção de fechamento** aplicada: trigger por mês em vez de `day == 1`.
- **10/08/2026 — follow-up de cotações (sem alteração de código):** consultas no banco (semana 03–07/08) e geração de planilhas/templates para follow-up. Detalhes em `SESSION.md`.
- **Consultas de cotações no ERP:** tabela `VE_ORCAMENTOS` (data `DTCADASTRO`, usuário `INSERTNAME`, valor `VLRORCADO`, status `STATUS`). Abertas = `STATUS IN ('A','O')`; excluir `FN_FORNECEDORES.UF = 'EX'`. `FN_FORNECEDORES` não tem telefone/e-mail comercial (só `ENTFONE`/`ENTEMAIL` de entrega).

## Arquivos-chave

1. `relatorio_diario.py` — motor principal (CLI, geração, envio, fechamento)
2. `agendamento_10h.py` — orquestrador do envio automático diário
3. `abrir_rascunho_relatorio.py` — abre rascunho Outlook para revisão manual
4. `app_relatorio.py` — interface gráfica de configuração
5. `email_outlook.py` — envio via Outlook COM
6. `destino_email.py` — resolução de destinatários
7. `env_settings.py` — gestão do .env
8. `snapshot_store.py` — persistência de fechamento
9. `enviar_relatorio_agendado.bat` — entry point do Task Scheduler
10. `db_config.py` — conexão ODBC

## Glossário local

- **ontem**: no código, sempre o último dia útil antes de hoje (não o dia calendário)
- **fechamento**: snapshot consolidado do mês com detecção de revisões
- **YoY**: Year-over-Year, comparação com mesmo período do ano anterior
- **Modo envio**: "automatico" usa EMAIL_AUTOMATICO_*, "manual" usa EMAIL_MANUAL_*

## Para o próximo agente

1. Leia `SESSION.md` para entender o que foi feito e o que está pendente.
2. O core está em `relatorio_diario.py` — entenda `ultimo_dia_util_antes_de()` e `periodo_mes_vigente()`.
3. Testes: `pytest tests/` (precisa de `queries_relatorio_diario.py` ou mocks).
4. Logs de agendamento: `logs/agendamento_YYYYMMDD.log`.
5. O módulo SQL real (`queries_relatorio_diario.py`) não está no Git — o fallback é `queries_public.py`.
