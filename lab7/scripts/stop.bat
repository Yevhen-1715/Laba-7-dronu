@echo off
rem Зупинка всіх контейнерів лабораторної роботи
chcp 65001 >nul
cd /d "%~dp0.."

docker compose down
pause
