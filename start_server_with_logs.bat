@echo off
chcp 65001 >nul
REM Запуск Flask сервера с видимыми логами в отдельном окне

REM Получаем путь к директории, где находится этот батник
set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%"

REM Проверяем, не запущен ли уже сервер
netstat -ano | findstr :5002 >nul
if %errorlevel% == 0 (
    echo Flask сервер УЖЕ ЗАПУЩЕН на порту 5002
    echo Останавливаю старый процесс...
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5002 ^| findstr LISTENING') do (
        taskkill /F /PID %%a >nul 2>&1
    )
    timeout /t 2 /nobreak >nul
)

echo Запускаю Flask сервер в отдельном окне...
echo Окно с логами откроется автоматически
echo.
start "CoinsTrade Flask Server - ЛОГИ" cmd /k "cd /d %SCRIPT_DIR% && python app.py"
timeout /t 3 /nobreak >nul

REM Проверяем, запустился ли сервер
netstat -ano | findstr :5002 >nul
if %errorlevel% == 0 (
    echo.
    echo ========================================
    echo Сервер успешно запущен!
    echo Окно с логами должно быть открыто.
    echo Если не видите окно, проверьте панель задач.
    echo ========================================
) else (
    echo.
    echo ОШИБКА: Сервер не запустился!
    echo Проверьте, что Python установлен и app.py доступен.
)
echo.
pause










