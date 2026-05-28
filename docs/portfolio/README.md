# Screenshots (portfólio)

Captura o HTML de demonstração (sem banco, sem e-mail):

```powershell
cd C:\DEV\Relatorio_Vendas_Cotacoes
npm init -y
npm install playwright
npx playwright install chromium
node scripts/capture-portfolio-screenshots.mjs
```

Para print da **UI desktop** (`app_relatorio.py`): Win+Shift+S com dados de homologação.

Saída: `screenshots/01-relatorio-diario-demo.png`
