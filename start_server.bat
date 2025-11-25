@echo off
chcp 65001 >nul
REM Запуск только Flask сервера (без браузера)

REM Получаем путь к директории, где находится этот батник
set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%"

REM Проверяем, не запущен ли уже сервер
netstat -ano | findstr :5002 >nul
if %errorlevel% == 0 (
    echo Flask сервер УЖЕ ЗАПУЩЕН на порту 5002
    echo Чтобы остановить сервер, закройте окно или нажмите Ctrl+C
    pause
    exit /b 0
)

echo Запускаю Flask сервер...
echo Для остановки сервера закройте это окно или нажмите Ctrl+C
echo.
python app.py












