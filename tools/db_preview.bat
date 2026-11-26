@echo off
title WEATHER-DB-17
mode con: cols=124 lines=60
chcp 65001 >nul
set MYSQL_PWD=weather_pass
"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u weather ^
  --default-character-set=utf8mb4 --table weather_lab < "%~dp0db_preview.sql"
pause >nul
