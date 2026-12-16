@echo off
rem Запуск Gazebo, ArduPilot SITL і QGroundControl
chcp 65001 >nul
cd /d "%~dp0.."

docker info >nul 2>&1
if errorlevel 1 (
    echo Docker Desktop не запущено. Запустіть його і спробуйте ще раз.
    pause
    exit /b 1
)

call :launch
if errorlevel 1 (
    echo Gazebo закрився під час запуску. Пробую ще раз...
    docker compose down
    call :launch
)
if errorlevel 1 (
    echo Запустити не вдалося. Журнал: docker logs lab7_gazebo
    pause
    exit /b 1
)

docker compose ps
echo.
echo Готово. Не закривайте вікно Gazebo до кінця польоту.
echo Зачекайте, поки QGroundControl покаже Ready To Fly.
pause
exit /b 0

rem Запускає контейнери і через 20 секунд перевіряє, що Gazebo працює
:launch
docker compose up -d
if errorlevel 1 exit /b 1
echo Перевіряю запуск, зачекайте 20 секунд...
ping -n 21 127.0.0.1 >nul
docker inspect -f "{{.State.Running}}" lab7_gazebo | findstr true >nul
exit /b %errorlevel%
