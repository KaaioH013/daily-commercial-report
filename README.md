# daily-commercial-report

![Python](https://img.shields.io/badge/Python-3.11+-blue)

Relatório comercial diário: consulta SQL Server, monta HTML com KPIs (cotações, pedidos, YoY) e envia por e-mail (Outlook ou SMTP). Interface desktop em CustomTkinter.

## Problema que resolve

Coordenação comercial precisa do painel do dia anterior toda manhã, sem montar planilha manual. O script consolida períodos, formata em HTML responsivo e dispara para a lista configurada.

## Screenshot

![Relatório diário](screenshots/01-relatorio-diario-demo.png)

## Stack

Python · CustomTkinter · pyodbc · Jinja2 (HTML inline) · win32com (Outlook)

## Como rodar

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
# configure DB_* e EMAIL_* no .env
python app_relatorio.py
```

Linha de comando (geração do HTML):

```powershell
python relatorio_diario.py --sem-email
```

## Configuração (`.env`)

| Variável | Descrição |
|----------|-----------|
| `DB_SERVER`, `DB_DATABASE`, `DB_USER`, `DB_PASSWORD` | ODBC SQL Server |
| `EMAIL_AUTOMATICO_PARA`, `EMAIL_AUTOMATICO_CC` | Envio agendado / diário |
| `EMAIL_MANUAL_PARA`, `EMAIL_MANUAL_CC` | Fechamento, período e rascunho |

## Repositório público vs produção

A camada `queries_relatorio_diario.py` (SQL com schema do ERP) **não está no Git** por segurança. No clone público, use `queries_public.py` como referência ou copie seu módulo privado localmente.

## Screenshots (regenerar)

```powershell
npm init -y
npm install playwright
node scripts/capture-portfolio-screenshots.mjs
```

## Autor

**Caio Santana** — Comercial / Sales Ops · Python & SQL
