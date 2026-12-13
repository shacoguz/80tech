# CityCo kurulum: Python sanal ortamı + backend bağımlılıkları + frontend bağımlılıkları (package-lock.json).
# Mevcut yapılandırma dosyalarını (backend\.env vb.) SİLMEZ ve DEĞİŞTİRMEZ; yalnızca hiç yoksa örnekten oluşturur.
# API anahtarı okumaz, yazmaz ve ekrana basmaz (yalnızca tanımlı olup olmadığına bakar).
param([switch]$NoPause, [switch]$ForceNpm)

$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'CityCo.Common.psm1') -Force -DisableNameChecking
Initialize-CityCoConsole

$root = Get-CityCoRoot
$MinPy = [version]'3.10'
$MinNode = 18

function Finish([int]$Code, [string]$Message) {
    Write-Host ''
    if ($Code -eq 0) { Write-Ok $Message } else { Write-Fail $Message }
    Write-Host ''
    if (-not $NoPause) { Read-Host '  Kapatmak için Enter tuşuna basın' | Out-Null }
    exit $Code
}

function Get-PythonVersion([string]$Exe, [string[]]$Pre = @()) {
    try {
        $out = (& $Exe @Pre -c "import sys; print('%d.%d.%d' % sys.version_info[:3])") 2>$null
        if ($LASTEXITCODE -eq 0 -and $out -match '^\d+\.\d+\.\d+$') { return [version]$out }
    } catch { }
    $null
}

# Sistemdeki uygun Python'u bulur. Microsoft Store kısayolu (WindowsApps\python.exe) gerçek kurulum sayılmaz.
function Find-SystemPython {
    $candidates = @()
    $py = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($py) { $candidates += , @($py.Source, @('-3')) }
    foreach ($n in @('python.exe', 'python3.exe')) {
        Get-Command $n -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -notlike '*\WindowsApps\*' } |
            ForEach-Object { $candidates += , @($_.Source, @()) }
    }
    # PATH'e eklenmemiş python.org kurulumları ve uv ile kurulmuş Python'lar (en yeni sürüm önce).
    $dirs = @("$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles", "${env:ProgramFiles(x86)}", "$env:APPDATA\uv\python")
    foreach ($d in $dirs) {
        if (-not $d -or -not (Test-Path -LiteralPath $d)) { continue }
        Get-ChildItem -LiteralPath $d -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '^(Python3\d+|cpython-3\.\d+)' } | Sort-Object Name -Descending |
            ForEach-Object {
                $exe = Join-Path $_.FullName 'python.exe'
                if (Test-Path -LiteralPath $exe) { $candidates += , @($exe, @()) }
            }
    }
    foreach ($c in $candidates) {
        $v = Get-PythonVersion $c[0] $c[1]
        if ($v -and $v -ge $MinPy) { return [pscustomobject]@{ Exe = $c[0]; Pre = $c[1]; Version = $v } }
    }
    $null
}

Write-Host ''
Write-Host '  CityCo kurulumu' -ForegroundColor White
Write-Host "  Proje klasörü: $root" -ForegroundColor DarkGray
Write-Host ''

# ---------------------------------------------------------------- Python
$venvPy = Get-VenvPython
$venvVersion = if ($venvPy) { Get-PythonVersion $venvPy } else { $null }
if ($venvVersion) {
    Write-Ok "Mevcut Python sanal ortamı kullanılacak (Python $venvVersion)."
} else {
    $sys = Find-SystemPython
    if (-not $sys) {
        Finish 1 "Python $MinPy veya daha yeni bir sürüm bulunamadı. https://www.python.org/downloads/ adresinden kurun (kurulumda 'Add python.exe to PATH' seçeneğini işaretleyin), sonra Install.bat dosyasını yeniden çalıştırın."
    }
    Write-Ok "Python bulundu: $($sys.Version)"
    Write-Step 'Python sanal ortamı oluşturuluyor (backend\.venv)...'
    & $sys.Exe @($sys.Pre) -m venv (Join-Path $root 'backend\.venv')
    if ($LASTEXITCODE -ne 0) { Finish 1 'Python sanal ortamı oluşturulamadı.' }
    $venvPy = Get-VenvPython
    if (-not $venvPy) { Finish 1 'Sanal ortam oluşturuldu ancak python.exe bulunamadı.' }
    Write-Ok 'Sanal ortam oluşturuldu.'
}

Write-Step 'Backend bağımlılıkları kuruluyor (backend\requirements.txt)...'
& $venvPy -m pip install --disable-pip-version-check --quiet -r (Join-Path $root 'backend\requirements.txt')
if ($LASTEXITCODE -ne 0) { Finish 1 'Python bağımlılıkları kurulamadı. İnternet bağlantınızı kontrol edip Install.bat dosyasını yeniden çalıştırın.' }
& $venvPy -c "import fastapi, uvicorn, httpx, shapely, pyproj, pandas, numpy, dotenv" 2>$null
if ($LASTEXITCODE -ne 0) { Finish 1 'Python bağımlılıkları kuruldu ancak içe aktarma testi başarısız oldu.' }
Write-Ok 'Backend bağımlılıkları hazır.'

# ---------------------------------------------------------------- Node.js
$node = Get-NodeExe
if (-not $node) { Finish 1 "Node.js bulunamadı. https://nodejs.org adresinden Node.js 20 LTS veya daha yeni bir sürüm kurun, sonra Install.bat dosyasını yeniden çalıştırın." }
$nodeMajor = Get-NodeMajor $node
if ($nodeMajor -lt $MinNode) { Finish 1 "Node.js sürümü çok eski ($(& $node --version)). Node.js 20 LTS veya daha yeni bir sürüm kurun." }
$npm = Join-Path (Split-Path $node) 'npm.cmd'
if (-not (Test-Path -LiteralPath $npm)) {
    $cmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
    if ($cmd) { $npm = $cmd.Source } else { Finish 1 'npm bulunamadı. Node.js kurulumunu onarın veya yeniden kurun.' }
}
Write-Ok "Node.js bulundu ($(& $node --version))."

$frontend = Join-Path $root 'frontend'
$lock = Join-Path $frontend 'package-lock.json'
$installedLock = Join-Path $frontend 'node_modules\.package-lock.json'
$vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
$upToDate = (Test-Path -LiteralPath $vite) -and (Test-Path -LiteralPath $installedLock) -and
    ((Get-Item -LiteralPath $installedLock).LastWriteTimeUtc -ge (Get-Item -LiteralPath $lock).LastWriteTimeUtc)
if ($upToDate -and -not $ForceNpm) {
    Write-Ok 'Frontend bağımlılıkları zaten güncel (package-lock.json).'
} else {
    # Yalnızca BU klasörün node_modules'unu kullanan bir sunucu varsa durulur (npm ci o dosyaları siler).
    # Başka klasördeki CityCo kopyaları veya başka Node.js uygulamaları engel değildir.
    $nm = Join-Path $frontend 'node_modules'
    $inUse = Get-Process -ErrorAction SilentlyContinue | Where-Object {
        try { $_.Path -and $_.Path.StartsWith($nm, [System.StringComparison]::OrdinalIgnoreCase) } catch { $false } }
    if ((Get-CityCoOwnedProcess 'frontend') -or $inUse) {
        Finish 1 'Bu klasördeki CityCo arayüzü şu anda çalışıyor. Bağımlılıkları yenilemeden önce Stop.bat ile kapatın (veya kendi başlattığınız Vite sunucusunu durdurun).'
    }
    Write-Step 'Frontend bağımlılıkları kuruluyor (npm ci, package-lock.json)...'
    Push-Location -LiteralPath $frontend
    try { & $npm ci --no-audit --no-fund --loglevel=error } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { Finish 1 'Frontend bağımlılıkları kurulamadı (npm ci). İnternet bağlantınızı kontrol edip yeniden deneyin.' }
    Write-Ok 'Frontend bağımlılıkları hazır.'
}

# ---------------------------------------------------------------- yapılandırma (.env)
$envFile = Join-Path $root 'backend\.env'
$example = Join-Path $root 'backend\.env.example'
if (-not (Test-Path -LiteralPath $envFile)) {
    if (Test-Path -LiteralPath $example) {
        Copy-Item -LiteralPath $example -Destination $envFile
        Write-Ok 'backend\.env oluşturuldu (backend\.env.example kopyası).'
    }
} else {
    Write-Ok 'Mevcut backend\.env korunuyor (değiştirilmedi).'
}

function Test-KeyDefined([string]$File) {
    if (-not (Test-Path -LiteralPath $File)) { return $false }
    foreach ($line in Get-Content -LiteralPath $File -Encoding UTF8) {
        if ($line -match '^\s*(GEMINI_API_KEY|GOOGLE_API_KEY)\s*=\s*["'']?([^"''\s#]+)') { return $true }
    }
    $false
}
$hasKey = (Test-KeyDefined $envFile) -or (Test-KeyDefined (Join-Path $root 'ai\.env')) -or
    [bool]$env:GEMINI_API_KEY -or [bool]$env:GOOGLE_API_KEY
Write-Host ''
if ($hasKey) {
    Write-Ok 'Gemini API anahtarı tanımlı (değeri gösterilmez). AI sohbeti Gemini ile çalışacak.'
} else {
    Write-Warn2 'Gemini API anahtarı tanımlı değil. CityCo yine çalışır: AI, gerçek verilere dayalı kural tabanlı modda yanıt verir.'
    Write-Host '         Gemini ile çalıştırmak için:' -ForegroundColor Gray
    Write-Host '           1) https://aistudio.google.com/apikey adresinden ücretsiz bir anahtar alın.' -ForegroundColor Gray
    Write-Host "           2) $envFile dosyasını Not Defteri ile açın." -ForegroundColor Gray
    Write-Host '           3) GEMINI_API_KEY=anahtarınız satırını ekleyin (tırnak işareti gerekmez) ve kaydedin.' -ForegroundColor Gray
    Write-Host '           4) CityCo açıksa Stop.bat ile kapatıp CityCo.bat ile yeniden başlatın.' -ForegroundColor Gray
    Write-Host '         Anahtarı başka hiçbir dosyaya yazmayın ve paylaşmayın.' -ForegroundColor Gray
}

Finish 0 'Kurulum tamamlandı. CityCo.bat dosyasına çift tıklayarak uygulamayı başlatabilirsiniz.'
