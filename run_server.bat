@echo off
chcp 65001 >nul
rem Запуск консольного TCP-сервера (лабораторна робота № 3).
rem Аргументи передаються серверу, наприклад: run_server.bat --reset
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo Не знайдено python. Встановіть Python 3 або запустіть server.py вручну.
    pause
    exit /b 1
)
python server.py %*
if errorlevel 1 pause
