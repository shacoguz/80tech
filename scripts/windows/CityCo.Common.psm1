# CityCo Windows betikleri için ortak yardımcılar (başlatma, kapatma, kurulum).
# Kullanıcıya özgü sabit yol veya ad İÇERMEZ: proje kökü bu dosyanın konumundan bulunur.
# Gizli anahtar okumaz, yazmaz ve ekrana basmaz.

Set-StrictMode -Version 2.0

$script:ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

function Get-CityCoRoot { $script:ProjectRoot }

function Initialize-CityCoConsole {
    try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
    try { $Host.UI.RawUI.WindowTitle = 'CityCo' } catch { }
}

function Write-Step([string]$Text) { Write-Host "  > $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host "  [OK] $Text" -ForegroundColor Green }
function Write-Warn2([string]$Text) { Write-Host "  [!]  $Text" -ForegroundColor Yellow }
function Write-Fail([string]$Text) { Write-Host "  [HATA] $Text" -ForegroundColor Red }

function Get-CityCoPorts {
    # Varsayılan 8000 / 5173. Test veya çakışma durumunda ortam değişkeniyle değiştirilebilir.
    $backend = 8000; $frontend = 5173
    if ($env:CITYCO_BACKEND_PORT -match '^\d{2,5}$') { $backend = [int]$env:CITYCO_BACKEND_PORT }
    if ($env:CITYCO_FRONTEND_PORT -match '^\d{2,5}$') { $frontend = [int]$env:CITYCO_FRONTEND_PORT }
    [pscustomobject]@{ Backend = $backend; Frontend = $frontend }
}

function Get-CityCoRuntimeDir {
    $dir = Join-Path (Get-CityCoRoot) '.cityco'
    foreach ($d in @($dir, (Join-Path $dir 'logs'), (Join-Path $dir 'run'))) {
        if (-not (Test-Path -LiteralPath $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
    }
    $dir
}

function Get-VenvPython {
    $py = Join-Path (Get-CityCoRoot) 'backend\.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $py) { return $py }
    $null
}

function Get-NodeExe {
    $cmd = Get-Command node.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in @("$env:ProgramFiles\nodejs\node.exe", "${env:ProgramFiles(x86)}\nodejs\node.exe", "$env:LOCALAPPDATA\Programs\nodejs\node.exe")) {
        if ($p -and (Test-Path -LiteralPath $p)) { return $p }
    }
    $null
}

function Get-NodeMajor([string]$NodeExe) {
    try {
        $v = (& $NodeExe --version) 2>$null
        if ($v -match '^v(\d+)\.') { return [int]$Matches[1] }
    } catch { }
    0
}

# Belirtilen yerel adreste HTTP GET; yanıt gövdesini döndürür (hata/zaman aşımında $null).
function Invoke-CityCoProbe([string]$Url, [int]$TimeoutSec = 3) {
    try {
        $req = [System.Net.HttpWebRequest]::Create($Url)
        $req.Timeout = $TimeoutSec * 1000
        $req.ReadWriteTimeout = $TimeoutSec * 1000
        $req.Proxy = $null
        $resp = $req.GetResponse()
        try {
            $reader = New-Object System.IO.StreamReader($resp.GetResponseStream(), [System.Text.Encoding]::UTF8)
            return $reader.ReadToEnd()
        } finally { $resp.Close() }
    } catch { return $null }
}

function Test-PortListening([int]$Port) {
    try {
        return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop)
    } catch {
        return [bool](netstat -ano | Select-String -Pattern "[:\]]$Port\s+\S+\s+LISTENING" -Quiet)
    }
}

# Backend gerçekten CityCo (EcoTwin) backend'i mi? /api/health yanıtındaki servis adıyla doğrulanır.
function Test-CityCoBackend([int]$Port) {
    foreach ($h in @('127.0.0.1', '[::1]')) {
        $body = Invoke-CityCoProbe "http://$h`:$Port/api/health"
        if ($body -and $body -match '"service"\s*:\s*"ecotwin-backend"') { return $h }
    }
    $null
}

# Frontend gerçekten CityCo arayüzü mü? Sayfa başlığıyla doğrulanır. Döndürülen değer tarayıcı adresidir.
function Test-CityCoFrontend([int]$Port) {
    foreach ($h in @('127.0.0.1', '[::1]')) {
        $body = Invoke-CityCoProbe "http://$h`:$Port/"
        if ($body -and $body -match '<title>\s*CityCo') {
            if ($h -eq '[::1]') { return "http://localhost:$Port/" }
            return "http://127.0.0.1:$Port/"
        }
    }
    $null
}

# Frontend'in /api vekili backend'e ulaşabiliyor mu (tarayıcının kullanacağı yol)?
function Test-CityCoProxy([string]$FrontendUrl) {
    $u = ($FrontendUrl.TrimEnd('/')) -replace '//localhost:', '//[::1]:'
    $body = Invoke-CityCoProbe "$u/api/health" 5
    [bool]($body -and $body -match 'ecotwin-backend')
}

function Get-PidFile([string]$Name) { Join-Path (Join-Path (Get-CityCoRuntimeDir) 'run') "$Name.json" }

function Save-CityCoProcess([string]$Name, [System.Diagnostics.Process]$Process, [int]$Port, [string]$Marker) {
    $info = [ordered]@{
        name       = $Name
        pid        = $Process.Id
        start_utc  = $Process.StartTime.ToUniversalTime().ToString('o')
        port       = $Port
        marker     = $Marker
        root       = (Get-CityCoRoot)
    }
    $json = $info | ConvertTo-Json
    [System.IO.File]::WriteAllText((Get-PidFile $Name), $json, (New-Object System.Text.UTF8Encoding($false)))
}

# Kayıtlı süreç hâlâ CityCo başlatıcısının başlattığı süreç mi? (PID yeniden kullanımına karşı başlangıç zamanı
# ve komut satırı birlikte kontrol edilir.)
function Get-CityCoOwnedProcess([string]$Name) {
    $file = Get-PidFile $Name
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    try { $info = Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json } catch { return $null }
    $proc = Get-Process -Id ([int]$info.pid) -ErrorAction SilentlyContinue
    if (-not $proc) { return $null }
    try {
        $recorded = [datetime]::Parse($info.start_utc, $null, [System.Globalization.DateTimeStyles]::RoundtripKind)
        if ([math]::Abs(($proc.StartTime.ToUniversalTime() - $recorded.ToUniversalTime()).TotalSeconds) -gt 2) { return $null }
    } catch { return $null }
    $cim = Get-CimInstance Win32_Process -Filter "ProcessId = $($proc.Id)" -ErrorAction SilentlyContinue
    if ($cim -and $cim.CommandLine -and ($cim.CommandLine -notlike "*$($info.marker)*")) { return $null }
    [pscustomobject]@{ Process = $proc; Info = $info; File = $file }
}

function Remove-PidFile([string]$Name) {
    $file = Get-PidFile $Name
    if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue }
}

function Find-AppBrowser {
    $names = @('chrome.exe', 'msedge.exe')
    foreach ($n in $names) {
        foreach ($hive in @('HKCU:', 'HKLM:', 'HKLM:\SOFTWARE\WOW6432Node')) {
            $key = if ($hive -like '*WOW6432Node') { "$hive\Microsoft\Windows\CurrentVersion\App Paths\$n" } else { "$hive\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\$n" }
            try {
                $p = (Get-ItemProperty -LiteralPath $key -ErrorAction Stop).'(default)'
                if ($p) { $p = $p.Trim('"'); if (Test-Path -LiteralPath $p) { return $p } }
            } catch { }
        }
        $candidates = if ($n -eq 'chrome.exe') {
            @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")
        } else {
            @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe")
        }
        foreach ($c in $candidates) { if ($c -and (Test-Path -LiteralPath $c)) { return $c } }
    }
    $null
}

# Uygulama penceresini bulur; simge durumundaysa geri yükler ve öne getirir. (Başlatıcı simge durumunda veya gizli
# çalıştığında Windows bu durumu tarayıcının ilk penceresine aktarabilir.)
function Show-AppWindow([string]$Url, [int]$TimeoutSec = 15) {
    if (-not ('CityCoWin' -as [type])) {
        Add-Type -Namespace '' -Name 'CityCoWin' -MemberDefinition @"
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr h, int n);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool IsIconic(System.IntPtr h);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h);
"@
    }
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $procs = Get-CimInstance Win32_Process -Filter "Name='chrome.exe' OR Name='msedge.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -like "*--app=$Url*" -and $_.CommandLine -notlike '*--type=*' }
        foreach ($p in $procs) {
            $gp = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
            if ($gp -and $gp.MainWindowHandle -ne [IntPtr]::Zero) {
                if ([CityCoWin]::IsIconic($gp.MainWindowHandle)) { [CityCoWin]::ShowWindow($gp.MainWindowHandle, 9) | Out-Null }
                [CityCoWin]::SetForegroundWindow($gp.MainWindowHandle) | Out-Null
                return $true
            }
        }
        Start-Sleep -Milliseconds 400
    }
    $false
}

Export-ModuleMember -Function *
