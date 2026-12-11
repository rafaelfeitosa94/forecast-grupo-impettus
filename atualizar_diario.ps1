# Atualização diária (D-1) do Forecast Grupo Impettus
#
# Roda publicar.py: coleta no SQL Server até ontem, de-para, projeções Prophet, commit e push.
# O Vercel publica sozinho depois do push.
# Chamado pelo Agendador de Tarefas do Windows (tarefa "Forecast Grupo Impettus - atualizacao D-1").
# Precisa rodar numa máquina da rede da empresa (o SQL Server só responde lá).
#
# Argumentos vão para o publicar.py (ex.: .\atualizar_diario.ps1 --sem-extrair).
# Log de cada execução: data\logs\publicar_AAAA-MM-DD_HHmm.log (guarda os últimos 30).

$ErrorActionPreference = 'Continue'
$raiz = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $raiz
$logs = Join-Path $raiz 'data\logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$log = Join-Path $logs ("publicar_{0:yyyy-MM-dd_HHmm}.log" -f (Get-Date))

# Python com as bibliotecas do projeto (requirements-local.txt)
$python = 'C:\Python314\python.exe'
if (-not (Test-Path $python)) { $python = (Get-Command python -ErrorAction SilentlyContinue).Source }

"[{0:dd/MM/yyyy HH:mm:ss}] início · python: {1}" -f (Get-Date), $python | Out-File $log -Encoding utf8
$env:PYTHONIOENCODING = 'utf-8'
# sem janelas nem perguntas: se a credencial do GitHub falhar, o erro vai para o log em vez de travar a rotina
# (a conta fica fixa no endereço do repositório: https://rafaelfeitosa94@github.com/...)
$env:GCM_INTERACTIVE = 'never'
$env:GIT_TERMINAL_PROMPT = '0'
# cmd grava a saída do Python como veio (UTF-8); o redirecionamento do PowerShell 5 gravaria em UTF-16
cmd.exe /c "`"$python`" -u publicar.py $($args -join ' ') >> `"$log`" 2>&1"
$codigo = $LASTEXITCODE
"[{0:dd/MM/yyyy HH:mm:ss}] fim · código {1}" -f (Get-Date), $codigo | Out-File $log -Append -Encoding utf8

# mantém só os 30 logs mais recentes
Get-ChildItem $logs -Filter 'publicar_*.log' | Sort-Object LastWriteTime -Descending | Select-Object -Skip 30 | Remove-Item -Force

exit $codigo
