# CityCo başlatıcı: backend (8000) + frontend (5173) + uygulama penceresi (Chrome/Edge --app).
# CityCo.bat tarafından çağrılır. Sunucular zaten çalışıyor ve CityCo'ya aitse yeniden başlatılmaz.
param([switch]$NoBrowser, [switch]$NoPause)

$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'CityCo.Common.psm1') -Force -DisableNameChecking
Initialize-CityCoConsole

$root = Get-CityCoRoot
$ports = Get-CityCoPorts
$runtime = Get-CityCoRuntimeDir
$logs = Join-Path $runtime 'logs'

function Stop-WithError([string]$Message, [string[]]$Hints = @(), [string]$LogFile = $null) {
    Write-Host ''
    Write-Fail $Message
    foreach ($h in $Hints) { Write-Host "         $h" -ForegroundColor Gray }
    if ($LogFile -and (Test-Path -LiteralPath $LogFile)) {
        Write-Host ''
        Write-Host "  Son günlük satırları ($LogFile):" -ForegroundColor Gray
        Get-Content -LiteralPath $LogFile -Tail 12 -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "    $_" -ForegroundColor DarkGray }
    }
    Write-Host ''
    if (-not $NoPause) { Read-Host '  Kapatmak için Enter tuşuna basın' | Out-Null }
    exit 1
}

# Sunucuyu kendi gizli konsolunda başlatır (cmd /c ... > günlük). Böylece bu pencere kapansa da sunucu çalışmaya
# devam eder; Stop.bat kaydedilen cmd sürecini alt süreçleriyle birlikte kapatır.
function Start-HiddenServer([string]$Exe, [string]$Arguments, [string]$WorkDir, [string]$Log) {
    $inner = "`"$Exe`" $Arguments > `"$Log`" 2>&1"
    Start-Process -FilePath $env:ComSpec -ArgumentList "/d /s /c `"$inner`"" -WorkingDirectory $WorkDir -WindowStyle Hidden -PassThru
}

function Wait-Until([scriptblock]$Check, [int]$TimeoutSec, [System.Diagnostics.Process]$Process) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $r = & $Check
        if ($r) { return $r }
        if ($Process -and $Process.HasExited) { return $null }
        Start-Sleep -Milliseconds 700
    }
    $null
}

Write-Host ''
Write-Host '  CityCo başlatılıyor' -ForegroundColor White
Write-Host "  Proje klasörü: $root" -ForegroundColor DarkGray
Write-Host ''

# ---------------------------------------------------------------- gereksinimler
$python = Get-VenvPython
if (-not $python) {
    Stop-WithError 'Python sanal ortamı bulunamadı (backend\.venv).' @('Önce proje klasöründeki Install.bat dosyasını çalıştırın.')
}
& $python -c "import fastapi, uvicorn, httpx" 2>$null
if ($LASTEXITCODE -ne 0) {
    Stop-WithError 'Python bağımlılıkları eksik veya bozuk.' @('Install.bat dosyasını yeniden çalıştırın.')
}
Write-Ok 'Python sanal ortamı hazır.'

$node = Get-NodeExe
if (-not $node) {
    Stop-WithError 'Node.js bulunamadı.' @('https://nodejs.org adresinden Node.js 20 veya daha yeni bir sürüm kurun, sonra Install.bat çalıştırın.')
}
if ((Get-NodeMajor $node) -lt 18) {
    Stop-WithError "Node.js sürümü çok eski ($(& $node --version))." @('Node.js 20 veya daha yeni bir sürüm kurun.')
}
$vite = Join-Path $root 'frontend\node_modules\vite\bin\vite.js'
if (-not (Test-Path -LiteralPath $vite)) {
    Stop-WithError 'Frontend bağımlılıkları kurulmamış (frontend\node_modules).' @('Install.bat dosyasını çalıştırın.')
}
Write-Ok "Node.js hazır ($(& $node --version))."

# ---------------------------------------------------------------- backend
$backendPort = $ports.Backend
$backendHost = Test-CityCoBackend $backendPort
if ($backendHost) {
    Write-Ok "Backend zaten çalışıyor (port $backendPort, CityCo doğrulandı) - yeniden başlatılmadı."
} elseif (Test-PortListening $backendPort) {
    Stop-WithError "Port $backendPort başka bir uygulama tarafından kullanılıyor (CityCo backend'i değil)." @(
        'O uygulamayı kapatın veya farklı port seçin: set CITYCO_BACKEND_PORT=8010 komutundan sonra CityCo.bat çalıştırın.')
} else {
    Write-Step "Backend başlatılıyor (port $backendPort)..."
    $err = Join-Path $logs 'backend.log'
    $marker = "main:app --host 127.0.0.1 --port $backendPort"
    $proc = Start-HiddenServer $python "-m uvicorn $marker" (Join-Path $root 'backend') $err
    Save-CityCoProcess 'backend' $proc $backendPort $marker
    $backendHost = Wait-Until { Test-CityCoBackend $backendPort } 90 $proc
    if (-not $backendHost) {
        Stop-WithError "Backend $backendPort portunda başlatılamadı." @('Ayrıntılar için günlük dosyasına bakın; Install.bat ile bağımlılıkları yenilemeyi deneyin.') $err
    }
    Write-Ok "Backend hazır: http://127.0.0.1:$backendPort"
}

# ---------------------------------------------------------------- frontend
$frontendPort = $ports.Frontend
$appUrl = Test-CityCoFrontend $frontendPort
if ($appUrl) {
    Write-Ok "Arayüz zaten çalışıyor (port $frontendPort, CityCo doğrulandı) - yeniden başlatılmadı."
} elseif (Test-PortListening $frontendPort) {
    Stop-WithError "Port $frontendPort başka bir uygulama tarafından kullanılıyor (CityCo arayüzü değil)." @(
        'O uygulamayı kapatın veya farklı port seçin: set CITYCO_FRONTEND_PORT=5180 komutundan sonra CityCo.bat çalıştırın.')
} else {
    Write-Step "Arayüz başlatılıyor (port $frontendPort)..."
    $out = Join-Path $logs 'frontend.log'
    $marker = "--port $frontendPort --strictPort"
    $env:CITYCO_BACKEND_URL = "http://127.0.0.1:$backendPort"
    if ($backendHost -eq '[::1]') { $env:CITYCO_BACKEND_URL = "http://[::1]:$backendPort" }
    $proc = Start-HiddenServer $node "node_modules/vite/bin/vite.js $marker --host 127.0.0.1" (Join-Path $root 'frontend') $out
    Save-CityCoProcess 'frontend' $proc $frontendPort $marker
    $appUrl = Wait-Until { Test-CityCoFrontend $frontendPort } 90 $proc
    if (-not $appUrl) {
        Stop-WithError "Arayüz $frontendPort portunda başlatılamadı." @('Ayrıntılar için günlük dosyasına bakın; Install.bat ile bağımlılıkları yenilemeyi deneyin.') $out
    }
    Write-Ok "Arayüz hazır: $appUrl"
}

if (-not (Test-CityCoProxy $appUrl)) {
    Write-Warn2 "Arayüz çalışıyor ancak backend'e bağlanamıyor (/api). Arayüz farklı bir backend portuna yönlendirilmiş olabilir."
}

# ---------------------------------------------------------------- uygulama penceresi
if ($NoBrowser) { Write-Ok "Tarayıcı açılmadı (-NoBrowser). Adres: $appUrl"; exit 0 }

$browser = Find-AppBrowser
if ($browser) {
    # Ayrı bir tarayıcı profili: uygulama penceresi kişisel sekmelerden bağımsız açılır (adres çubuğu/sekme yok).
    $profileDir = Join-Path $env:LOCALAPPDATA 'CityCo\BrowserProfile'
    if (-not (Test-Path -LiteralPath $profileDir)) { New-Item -ItemType Directory -Path $profileDir -Force | Out-Null }
    $browserArgs = "--app=$appUrl --user-data-dir=`"$profileDir`" --window-size=1440,900 --no-first-run --no-default-browser-check"
    Start-Process -FilePath $browser -ArgumentList $browserArgs -WindowStyle Normal | Out-Null
    Show-AppWindow $appUrl | Out-Null
    $bname = if ($browser -like '*msedge.exe') { 'Microsoft Edge' } else { 'Google Chrome' }
    Write-Ok "CityCo uygulama penceresinde açıldı ($bname)."
} else {
    Start-Process $appUrl | Out-Null
    Write-Warn2 'Chrome veya Edge bulunamadı; CityCo varsayılan tarayıcıda açıldı.'
}

Write-Host ''
Write-Host '  Kapatmak için proje klasöründeki Stop.bat dosyasını çalıştırın.' -ForegroundColor Gray
Write-Host "  Günlükler: $logs" -ForegroundColor DarkGray
Start-Sleep -Seconds 4
exit 0
