@echo off
rem Після посадки: зупиняє автопілот, щоб QGroundControl зберіг .tlog
chcp 65001 >nul
cd /d "%~dp0.."

docker compose stop sitl
echo.
echo Тепер натисніть Disconnect у QGroundControl.
echo Файли .tlog і .csv з'являться в папці logs\Telemetry.
pause
