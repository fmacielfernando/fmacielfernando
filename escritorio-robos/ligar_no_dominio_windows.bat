@echo off
chcp 65001 >nul
title Escritorio dos Robos
rem Liga o Escritorio dos Robos no seu dominio, neste computador (veja ligar_no_dominio_windows.ps1).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ligar_no_dominio_windows.ps1"
echo.
pause
