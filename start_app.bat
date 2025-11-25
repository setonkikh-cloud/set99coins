@echo off
REM Запуск CoinsTrade в режиме приложения (отдельное окно без вкладок)

REM Для Яндекс.Браузера
set YANDEX_PATH=C:\Users\%USERNAME%\AppData\Local\Yandex\YandexBrowser\Application\browser.exe
if exist "%YANDEX_PATH%" (
    start "" "%YANDEX_PATH%" --app=http://localhost:5002 --new-window
    echo Запущено приложение CoinsTrade в отдельном окне Яндекс.Браузера
    timeout /t 2 /nobreak >nul
    exit
)

REM Альтернативные пути для Яндекс.Браузера
set YANDEX_PATH2=C:\Program Files (x86)\Yandex\YandexBrowser\Application\browser.exe
if exist "%YANDEX_PATH2%" (
    start "" "%YANDEX_PATH2%" --app=http://localhost:5002 --new-window
    echo Запущено приложение CoinsTrade в отдельном окне Яндекс.Браузера
    timeout /t 2 /nobreak >nul
    exit
)

REM Для Chrome (если Яндекс.Браузер не найден)
set CHROME_PATH=C:\Program Files\Google\Chrome\Application\chrome.exe
if exist "%CHROME_PATH%" (
    start "" "%CHROME_PATH%" --app=http://localhost:5002 --new-window
    echo Запущено приложение CoinsTrade в отдельном окне Chrome
    timeout /t 2 /nobreak >nul
    exit
)

REM Для Edge (если другие браузеры не найдены)
set EDGE_PATH=C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
if exist "%EDGE_PATH%" (
    start "" "%EDGE_PATH%" --app=http://localhost:5002 --new-window
    echo Запущено приложение CoinsTrade в отдельном окне Edge
    timeout /t 2 /nobreak >nul
    exit
)

echo Браузер не найден. Убедитесь, что Яндекс.Браузер установлен.
pause

