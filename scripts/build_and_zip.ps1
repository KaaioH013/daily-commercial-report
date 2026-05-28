# Gera o app com abas, o exe antigo de terminal e o ZIP para levar a outro PC.
# Execute na raiz do projeto:  powershell -ExecutionPolicy Bypass -File scripts\build_and_zip.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$VenvPy = Join-Path $Root "venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Error "venv nao encontrado. Crie o ambiente: python -m venv venv && venv\Scripts\pip install -r requirements.txt"
}

& $VenvPy -m pip install "pyinstaller>=6.0" "customtkinter" --quiet

$PyInstaller = Join-Path $Root "venv\Scripts\pyinstaller.exe"
& $PyInstaller --onefile --noconfirm --name RelatorioDiarioComercial `
    --hidden-import=pyodbc `
    --hidden-import=win32timezone `
    --hidden-import=win32com.client `
    --hidden-import=pythoncom `
    (Join-Path $Root "relatorio_diario.py")

& $PyInstaller --onefile --windowed --noconfirm --name RelatorioComercialApp `
    --hidden-import=relatorio_diario `
    --hidden-import=db_config `
    --hidden-import=email_outlook `
    --hidden-import=email_send `
    --hidden-import=queries_relatorio_diario `
    --hidden-import=snapshot_store `
    --hidden-import=destino_email `
    --hidden-import=env_settings `
    --hidden-import=app_paths `
    --hidden-import=log_store `
    --hidden-import=customtkinter `
    --collect-all=customtkinter `
    --hidden-import=pyodbc `
    --hidden-import=win32timezone `
    --hidden-import=win32com.client `
    --hidden-import=pythoncom `
    (Join-Path $Root "app_relatorio.py")

$CliExe = Join-Path $Root "dist\RelatorioDiarioComercial.exe"
$AppExe = Join-Path $Root "dist\RelatorioComercialApp.exe"
if (-not (Test-Path $CliExe)) {
    Write-Error "Build falhou: exe antigo nao encontrado em dist\"
}
if (-not (Test-Path $AppExe)) {
    Write-Error "Build falhou: app novo nao encontrado em dist\"
}

$Stage = Join-Path $Root "deploy_staging"
if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage }
New-Item -ItemType Directory -Path $Stage | Out-Null

Copy-Item $AppExe $Stage
Copy-Item $CliExe $Stage
Copy-Item (Join-Path $Root ".env.example") (Join-Path $Stage "env_EXEMPLO.txt")
Copy-Item (Join-Path $Root "LEIA-ME_DEPLOY.txt") $Stage

$Zip = Join-Path $Root "RelatorioDiarioComercial_Helibombas.zip"
if (Test-Path $Zip) { Remove-Item -Force $Zip }
Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $Zip -Force
Remove-Item -Recurse -Force $Stage

Write-Host "OK: $Zip"
