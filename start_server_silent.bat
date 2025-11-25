@echo off
REM Тихий запуск Flask сервера (без окна) - для автозапуска через Планировщик задач

REM Получаем путь к директории, где находится этот батник
set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%"

REM Проверяем, не запущен ли уже сервер
netstat -ano | findstr :5002 >nul
if %errorlevel% == 0 (
    exit /b 0
)

REM Запускаем Flask сервер в фоне (без окна)
start /B pythonw app.py

REM Ждем немного для проверки запуска
timeout /t 3 /nobreak >nul

REM Проверяем, запустился ли сервер
netstat -ano | findstr :5002 >nul
if %errorlevel% == 0 (
    exit /b 0
) else (
    REM Если не запустился, пробуем запустить в обычном режиме (для отладки)
    start /MIN python app.py
    exit /b 0
)












