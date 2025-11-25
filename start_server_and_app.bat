@echo off
chcp 65001 >nul
REM Автозапуск Flask сервера и приложения CoinsTrade

REM Получаем путь к директории, где находится этот батник
set SCRIPT_DIR=%~dp0
cd /d "%SCRIPT_DIR%"

REM Проверяем, не запущен ли уже сервер
netstat -ano | findstr :5002 >nul
if %errorlevel% == 0 (
    echo Flask сервер уже запущен на порту 5002
) else (
    echo Запускаю Flask сервер...
    REM Запускаем Flask сервер в отдельном окне
    start "CoinsTrade Flask Server" cmd /k "python app.py"
    REM Ждем, пока сервер запустится
    echo Ожидание запуска сервера...
    timeout /t 5 /nobreak >nul
)

REM Проверяем, запустился ли сервер
netstat -ano | findstr :5002 >nul
if %errorlevel% == 0 (
    echo Сервер запущен успешно!
) else (
    echo ВНИМАНИЕ: Сервер не запустился. Проверьте, что Python установлен и app.py доступен.
    pause
    exit /b 1
)

REM Запускаем приложение в браузере
echo Запускаю приложение в браузере...

REM Для Яндекс.Браузера
set YANDEX_PATH=C:\Users\%USERNAME%\AppData\Local\Yandex\YandexBrowser\Application\browser.exe
if exist "%YANDEX_PATH%" (
    start "" "%YANDEX_PATH%" --app=http://localhost:5002 --new-window
    echo Приложение CoinsTrade открыто в Яндекс.Браузере
    exit /b 0
)

REM Альтернативные пути для Яндекс.Браузера
set YANDEX_PATH2=C:\Program Files (x86)\Yandex\YandexBrowser\Application\browser.exe
if exist "%YANDEX_PATH2%" (
    start "" "%YANDEX_PATH2%" --app=http://localhost:5002 --new-window
    echo Приложение CoinsTrade открыто в Яндекс.Браузере
    exit /b 0
)

REM Для Chrome (если Яндекс.Браузер не найден)
set CHROME_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe
if exist "%CHROME_PATH%" (
    start "" "%CHROME_PATH%" --app=http://localhost:5002 --new-window
    echo Приложение CoinsTrade открыто в Chrome
    exit /b 0
)

REM Для Edge (если другие браузеры не найдены)
set EDGE_PATH=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
if exist "%EDGE_PATH%" (
    start "" "%EDGE_PATH%" --app=http://localhost:5002 --new-window
    echo Приложение CoinsTrade открыто в Edge
    exit /b 0
)

echo Браузер не найден. Убедитесь, что Яндекс.Браузер установлен.
pause
exit /b 1












