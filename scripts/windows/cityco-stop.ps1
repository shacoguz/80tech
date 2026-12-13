# CityCo kapatıcı: YALNIZCA CityCo.bat'ın kendisinin başlattığı ve .cityco\run altında kaydettiği sunucuları kapatır.
# Kayıt; PID, başlangıç zamanı ve komut satırıyla doğrulanır. Başka Python/Node.js uygulamalarına dokunulmaz;
# CityCo.bat'tan önce zaten çalışan (yeniden kullanılan) sunucular da kapatılmaz.
param([switch]$NoPause)

$ErrorActionPreference = 'Stop'
Import-Module (Join-Path $PSScriptRoot 'CityCo.Common.psm1') -Force -DisableNameChecking
Initialize-CityCoConsole

Write-Host ''
Write-Host '  CityCo kapatılıyor' -ForegroundColor White
Write-Host ''

$stopped = 0
foreach ($name in @('frontend', 'backend')) {
    $label = if ($name -eq 'backend') { 'Backend' } else { 'Arayüz' }
    $file = Get-PidFile $name
    if (-not (Test-Path -LiteralPath $file)) {
        Write-Host "  - $label`: CityCo başlatıcısı tarafından başlatılmış çalışan bir süreç kaydı yok." -ForegroundColor Gray
        continue
    }
    $owned = Get-CityCoOwnedProcess $name
    if (-not $owned) {
        Write-Host "  - $label`: kayıtlı süreç artık çalışmıyor (veya PID başka bir uygulamaya geçmiş); dokunulmadı." -ForegroundColor Gray
        Remove-PidFile $name
        continue
    }
    $procId = $owned.Process.Id
    & "$env:SystemRoot\System32\taskkill.exe" /PID $procId /T /F 2>&1 | Out-Null
    Start-Sleep -Milliseconds 600
    if (Get-Process -Id $procId -ErrorAction SilentlyContinue) {
        Write-Fail "$label kapatılamadı (PID $procId). Görev Yöneticisi'nden kapatmayı deneyin."
    } else {
        Write-Ok "$label kapatıldı (port $($owned.Info.port))."
        Remove-PidFile $name
        $stopped++
    }
}

Write-Host ''
if ($stopped -eq 0) {
    Write-Host '  Kapatılacak CityCo sunucusu bulunamadı. Başka uygulamalara dokunulmadı.' -ForegroundColor Gray
} else {
    Write-Host '  CityCo sunucuları kapatıldı. Uygulama penceresini de kapatabilirsiniz.' -ForegroundColor Gray
}
Write-Host ''
if (-not $NoPause) { Start-Sleep -Seconds 3 }
exit 0
