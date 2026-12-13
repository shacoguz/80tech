@echo off
setlocal
rem CityCo kapatici: yalnizca CityCo.bat in baslattigi sunuculari kapatir
rem Proje klasoru bu dosyanin bulundugu klasordur (bosluklu ve Turkce karakterli yollar desteklenir).
chcp 65001 >nul
set "CITYCO_ROOT=%~dp0"
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%CITYCO_ROOT%scripts\windows\cityco-stop.ps1" %*
set "CITYCO_EXIT=%ERRORLEVEL%"
if not "%CITYCO_EXIT%"=="0" if not exist "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" (echo PowerShell bulunamadi. & pause)
endlocal & exit /b %CITYCO_EXIT%
