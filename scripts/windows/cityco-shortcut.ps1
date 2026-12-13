# Masaüstünde "CityCo" kısayolu oluşturur (veya günceller). Kısayol CityCo.bat dosyasını çalıştırır.
# Masaüstü klasörü Windows'tan sorulur (OneDrive'a taşınmış masaüstü ve Türkçe klasör adları desteklenir).
param([switch]$NoPause)

$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'CityCo.Common.psm1') -Force -DisableNameChecking
Initialize-CityCoConsole

$root = Get-CityCoRoot
$target = Join-Path $root 'CityCo.bat'
$icon = Join-Path $root 'assets\cityco.ico'
$desktop = [Environment]::GetFolderPath('Desktop')

Write-Host ''
try {
    if (-not (Test-Path -LiteralPath $target)) { throw "CityCo.bat bulunamadı: $target" }
    if (-not $desktop -or -not (Test-Path -LiteralPath $desktop)) { throw 'Masaüstü klasörü bulunamadı.' }
    $lnkPath = Join-Path $desktop 'CityCo.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($lnkPath)
    $lnk.TargetPath = $target
    $lnk.WorkingDirectory = $root
    $lnk.WindowStyle = 7   # simge durumunda: başlatıcı penceresi öne çıkmaz, uygulama penceresi açılır
    $lnk.Description = 'CityCo - kentsel dijital ikiz'
    if (Test-Path -LiteralPath $icon) { $lnk.IconLocation = "$icon,0" }
    $lnk.Save()
    Write-Ok "Masaüstü kısayolu oluşturuldu: $lnkPath"
    Write-Host '  CityCo simgesine çift tıklayarak uygulamayı başlatabilirsiniz.' -ForegroundColor Gray
    $code = 0
} catch {
    Write-Fail "Kısayol oluşturulamadı: $($_.Exception.Message)"
    $code = 1
}
Write-Host ''
if (-not $NoPause) { Start-Sleep -Seconds 3 }
exit $code
