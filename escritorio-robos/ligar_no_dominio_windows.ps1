# Escritório dos Robôs no seu domínio, rodando NESTE computador Windows, com https, pelo Túnel da Cloudflare (grátis).
#
# Uso: dê dois cliques em "ligar_no_dominio_windows.bat" (ele abre este arquivo).
# Na primeira vez: prepara o Python, baixa o programa da Cloudflare, abre o navegador para você autorizar o domínio,
# cria o túnel e pede a senha do administrador. Depois é só abrir de novo para ligar.
# Enquanto a janela estiver aberta o sistema fica no ar e o computador não dorme. Para desligar: Ctrl + C ou feche a janela.
#
# Use um computador de cada vez: quem ligar por último fica com o domínio (Mac ou Windows).

# 'Continue': o cloudflared escreve avisos normais na saída de erro; com 'Stop' o PowerShell 5 pararia o script por isso.
$ErrorActionPreference = 'Continue'
$Host.UI.RawUI.WindowTitle = 'Escritório dos Robôs'
Set-Location -LiteralPath $PSScriptRoot

$Dominio = if ($env:DOMINIO) { $env:DOMINIO } else { 'escritoriodosrobos.app.br' }
$Outros  = if ($null -ne $env:OUTROS) { $env:OUTROS } else { 'escritóriodosrobôs.com.br' }
$Tunel   = 'escritorio-robos-windows'
$Dados   = Join-Path $env:USERPROFILE 'EscritorioDosRobos-dados'
$Porta   = 8000

function Sair($msg) { Write-Host ""; Write-Host $msg -ForegroundColor Yellow; Write-Host ""; exit 1 }
function Passo($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }

# domínio com acento: a internet usa o nome "traduzido" (xn--...)
$idn = New-Object System.Globalization.IdnMapping
$NomeBonito = $Dominio
$Dominio = $idn.GetAscii($Dominio.Trim().ToLower())
$Extras = @($Outros -split '\s+' | Where-Object { $_ } | ForEach-Object { $idn.GetAscii($_.Trim().ToLower()) })

New-Item -ItemType Directory -Force -Path $Dados | Out-Null

# ---------- 1. Python ----------
Passo 'Conferindo o Python'
$Py = $null
foreach ($c in @(@{ exe = 'py'; args = @('-3') }, @{ exe = 'python'; args = @() })) {
    try {
        $v = & $c.exe @($c.args) --version 2>&1
        if ($LASTEXITCODE -eq 0 -and "$v" -match 'Python 3\.(\d+)' -and [int]$Matches[1] -ge 9) { $Py = $c; break }
    } catch { }
}
if (-not (Test-Path '.venv\Scripts\python.exe')) {
    if (-not $Py) {
        Sair ("Não encontrei o Python 3 neste computador.`n" +
              "Instale pelo site python.org (botão Download) e, na primeira tela do instalador, MARQUE a opção `"Add python.exe to PATH`".`n" +
              "Depois abra este arquivo de novo.")
    }
    Write-Host 'Preparando o Python na primeira vez (leva alguns minutos)...'
    & $Py.exe @($Py.args) -m venv .venv
    if ($LASTEXITCODE -ne 0) { Sair 'Falhou ao criar o ambiente do Python.' }
    & .venv\Scripts\python.exe -m pip install --quiet --upgrade pip
    & .venv\Scripts\python.exe -m pip install --quiet -r backend\requirements.txt
    if ($LASTEXITCODE -ne 0) { Remove-Item -Recurse -Force .venv; Sair 'Falhou ao instalar as dependências. Confira a internet e tente de novo.' }
}
if (-not (Test-Path '.venv\Scripts\python.exe')) { Sair 'O ambiente do Python não ficou pronto. Apague a pasta .venv e abra de novo.' }
$PyVenv = (Resolve-Path '.venv\Scripts\python.exe').Path

# ---------- 2. Programa da Cloudflare ----------
Passo 'Conferindo o programa da Cloudflare (cloudflared)'
$CF = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $CF -and (Test-Path '.ferramentas\cloudflared.exe')) { $CF = (Resolve-Path '.ferramentas\cloudflared.exe').Path }
if (-not $CF) {
    Write-Host 'Baixando o cloudflared...'
    New-Item -ItemType Directory -Force -Path '.ferramentas' | Out-Null
    $arq = if ([Environment]::Is64BitOperatingSystem) { 'cloudflared-windows-amd64.exe' } else { 'cloudflared-windows-386.exe' }
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -ErrorAction Stop -UseBasicParsing -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/$arq" -OutFile '.ferramentas\cloudflared.exe'
    } catch { Sair "Não consegui baixar o cloudflared ($($_.Exception.Message)). Confira a internet ou instale com:  winget install Cloudflare.cloudflared" }
    if (-not (Test-Path '.ferramentas\cloudflared.exe')) { Sair 'O download do cloudflared não terminou. Abra de novo.' }
    $CF = (Resolve-Path '.ferramentas\cloudflared.exe').Path
}

# ---------- 3. Entrar na Cloudflare (abre o navegador) ----------
$Cert = Join-Path $env:USERPROFILE '.cloudflared\cert.pem'
$Autorizado = Join-Path $Dados '.autorizado_para_windows'
if ((Test-Path $Cert) -and ((Get-Content $Autorizado -ErrorAction SilentlyContinue) -ne $Dominio)) {
    Move-Item -Force $Cert ($Cert -replace 'cert\.pem$', ("cert-antigo-" + (Get-Date -Format 'yyyyMMddHHmmss') + '.pem'))
}
if (-not (Test-Path $Cert)) {
    Passo "Vai abrir o navegador: entre na sua conta da Cloudflare e clique em $NomeBonito para autorizar."
    & $CF tunnel login
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Cert)) { Sair 'Não deu para entrar na Cloudflare. Tente de novo.' }
    Set-Content -Path $Autorizado -Value $Dominio
}

# ---------- 4. Túnel e endereço ----------
function IdDoTunel {
    try {
        $lista = (& $CF tunnel list --output json 2>$null) -join "`n" | ConvertFrom-Json
        foreach ($t in $lista) {
            if ($t.name -eq $Tunel -and ("$($t.deleted_at)" -eq '' -or "$($t.deleted_at)".StartsWith('0001'))) { return $t.id }
        }
    } catch { }
    return $null
}
Passo 'Preparando o túnel'
$Id = IdDoTunel
$Cred = if ($Id) { Join-Path $env:USERPROFILE ".cloudflared\$Id.json" } else { $null }
if ($Id -and -not (Test-Path $Cred)) {
    # o túnel existe na conta mas a chave dele não está neste computador: apaga e cria de novo
    & $CF tunnel cleanup $Tunel 2>$null | Out-Null
    & $CF tunnel delete -f $Tunel 2>$null | Out-Null
    $Id = $null
}
if (-not $Id) {
    & $CF tunnel create $Tunel
    if ($LASTEXITCODE -ne 0) { Sair 'Não consegui criar o túnel.' }
    $Id = IdDoTunel
}
if (-not $Id) { Sair "Não achei o túnel '$Tunel' na sua conta da Cloudflare." }

# o domínio passa a apontar para ESTE computador (toda vez, para trocar do Mac para o Windows e vice-versa)
foreach ($h in @($Dominio, "www.$Dominio")) {
    $saida = (& $CF tunnel route dns --overwrite-dns $Tunel $h 2>&1) -join "`n"
    $ok = $LASTEXITCODE -eq 0
    if ($saida -match [regex]::Escape($h) + '\.[a-z]') {
        Remove-Item -Force $Cert, $Autorizado -ErrorAction SilentlyContinue
        Sair "A autorização da Cloudflare foi para outro domínio. Abra de novo e, no navegador, clique em $NomeBonito."
    }
    if (-not $ok) { Sair "Não consegui ligar $h ao túnel. O domínio $NomeBonito já aparece como Active na sua conta da Cloudflare?`n$saida" }
}

$ingress = @("  - hostname: $Dominio", "    service: http://localhost:$Porta", "  - hostname: www.$Dominio", "    service: http://localhost:$Porta")
foreach ($x in $Extras) { $ingress += @("  - hostname: $x", "    service: http://localhost:$Porta", "  - hostname: www.$x", "    service: http://localhost:$Porta") }
$credYml = (Join-Path $env:USERPROFILE ".cloudflared\$Id.json") -replace '\\', '/'
$yml = @("tunnel: $Id", "credentials-file: $credYml", 'ingress:') + $ingress + @('  - service: http_status:404')
$Config = Join-Path $Dados 'tunel-windows.yml'
[IO.File]::WriteAllLines($Config, $yml)

# ---------- 5. Senha do administrador e contato (primeira vez) ----------
$ArqSenha = Join-Path $Dados '.senha_admin'
if (-not (Test-Path $ArqSenha) -or -not (Get-Content $ArqSenha -Raw)) {
    Passo 'Crie a senha do administrador'
    while ($true) {
        $s1 = Read-Host 'Senha do administrador (mín. 8 caracteres)' -AsSecureString
        $s2 = Read-Host 'Repita a senha' -AsSecureString
        $p1 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s1))
        $p2 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s2))
        if ($p1 -eq $p2 -and $p1.Length -ge 8) { break }
        Write-Host 'As senhas não conferem ou são curtas. De novo.' -ForegroundColor Yellow
    }
    [IO.File]::WriteAllText($ArqSenha, $p1)
    $contato = Read-Host "Link do seu WhatsApp para o botão 'Quero isso no meu negócio' (ex.: https://wa.me/5511999999999) ou Enter para pular"
    [IO.File]::WriteAllText((Join-Path $Dados '.contato'), $contato)
}
$Senha = (Get-Content $ArqSenha -Raw).Trim()
$Contato = (Get-Content (Join-Path $Dados '.contato') -Raw -ErrorAction SilentlyContinue)
if ($Contato) { $Contato = $Contato.Trim() } else { $Contato = '' }
# chaves que você já configurou nesta pasta vêm junto na primeira vez
foreach ($par in @(@('atendimento\ia.json', 'ia.json'), @('backend\telegram.json', 'telegram.json'), @('atendimento\meta_app.json', 'meta_app.json'))) {
    if ((Test-Path $par[0]) -and -not (Test-Path (Join-Path $Dados $par[1]))) { Copy-Item $par[0] (Join-Path $Dados $par[1]) }
}

# ---------- 6. Ligar ----------
# se ficou um Escritório aberto escondido (a janela foi fechada sem Ctrl + C), desliga antes
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like '*backend\servidor.py*' } |
    ForEach-Object { Write-Host 'Desligando um Escritório que tinha ficado aberto...'; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1
$ocupada = $false
try { Invoke-WebRequest -ErrorAction Stop -UseBasicParsing -TimeoutSec 2 "http://localhost:$Porta/" | Out-Null; $ocupada = $true } catch { if ($_.Exception.Response) { $ocupada = $true } }
if ($ocupada) { Sair "A porta $Porta está sendo usada por outro programa. Feche-o (ou reinicie o computador) e abra de novo." }
Passo 'Ligando o Escritório dos Robôs'
$env:ESCRITORIO_DADOS = $Dados
$env:ESCRITORIO_URL = "https://$Dominio"
$env:ESCRITORIO_SENHA = $Senha
$env:ESCRITORIO_DEMO_CONTATO = $Contato
$env:PYTHONIOENCODING = 'utf-8'
$Log = Join-Path $Dados 'servidor.log'
$Servidor = Start-Process -FilePath $PyVenv -ArgumentList @('backend\servidor.py', '--modo', 'papel', '--porta', "$Porta") `
    -WorkingDirectory $PSScriptRoot -RedirectStandardOutput $Log -RedirectStandardError (Join-Path $Dados 'servidor-erros.log') -PassThru -WindowStyle Hidden

# o computador não dorme enquanto esta janela estiver aberta
Add-Type -Namespace Escritorio -Name Energia -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint esFlags);'
[Escritorio.Energia]::SetThreadExecutionState([uint32]2147483649) | Out-Null   # ES_CONTINUOUS | ES_SYSTEM_REQUIRED

try {
    $no_ar = $false
    for ($i = 0; $i -lt 60; $i++) {
        try { Invoke-WebRequest -ErrorAction Stop -UseBasicParsing -TimeoutSec 2 "http://localhost:$Porta/entrar" | Out-Null; $no_ar = $true; break } catch { Start-Sleep -Seconds 1 }
        if ($Servidor.HasExited) { break }
    }
    if (-not $no_ar) {
        Write-Host 'O sistema não ligou. Últimas linhas do registro:' -ForegroundColor Yellow
        Get-Content (Join-Path $Dados 'servidor-erros.log') -Tail 20 -ErrorAction SilentlyContinue
        exit 1
    }
    Write-Host ""
    Write-Host "  Escritório dos Robôs no ar (enquanto esta janela estiver aberta):" -ForegroundColor Green
    Write-Host ""
    Write-Host "  Página inicial:   https://$Dominio/"
    Write-Host "  Administração:    https://$Dominio/admin     (entre com a senha, e-mail em branco)"
    Write-Host "  Demonstração:     https://$Dominio/demo"
    Write-Host "  Radar Cripto:     https://$Dominio/radar/app"
    foreach ($x in $Extras) { Write-Host "  Também abre por:  https://$x/   (se não abrir: CNAME @ e www para $Id.cfargotunnel.com na Cloudflare)" }
    Write-Host ""
    Write-Host "  Dados e cópias de segurança: $Dados"
    Write-Host "  O computador não vai dormir enquanto estiver ligado. Para desligar: Ctrl + C ou feche a janela."
    Write-Host ""
    Start-Job -ScriptBlock { param($u) Start-Sleep 5; Start-Process $u } -ArgumentList "https://$Dominio/" | Out-Null
    & $CF tunnel --no-autoupdate --config $Config run
}
finally {
    Write-Host 'Desligando...'
    if ($Servidor -and -not $Servidor.HasExited) { Stop-Process -Id $Servidor.Id -Force -ErrorAction SilentlyContinue }
    [Escritorio.Energia]::SetThreadExecutionState([uint32]2147483648) | Out-Null
}
