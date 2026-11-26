@echo off
chcp 65001 >nul
rem Самоперевірки: логіка (selftest.py) і клієнт-серверна взаємодія (selftest_tcp.py).
rem Потрібен запущений сервер MySQL; тестова база weather_test.
cd /d "%~dp0"
python selftest.py
python selftest_tcp.py
pause
