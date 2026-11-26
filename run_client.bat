@echo off
chcp 65001 >nul
rem Запуск клієнтського застосунку. Спершу запустіть run_server.bat.
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo Не знайдено python. Встановіть Python 3 або запустіть app.py вручну.
    pause
    exit /b 1
)
python app.py %*
if errorlevel 1 pause
