# Запуск CoinsTrade в режиме приложения (отдельное окно без вкладок)

# Для Яндекс.Браузера (приоритет)
$yandexPath1 = "$env:LOCALAPPDATA\Yandex\YandexBrowser\Application\browser.exe"
if (Test-Path $yandexPath1) {
    Start-Process $yandexPath1 -ArgumentList "--app=http://localhost:5002", "--new-window"
    Write-Host "Запущено приложение CoinsTrade в отдельном окне Яндекс.Браузера"
    exit
}

$yandexPath2 = "C:\Program Files (x86)\Yandex\YandexBrowser\Application\browser.exe"
if (Test-Path $yandexPath2) {
    Start-Process $yandexPath2 -ArgumentList "--app=http://localhost:5002", "--new-window"
    Write-Host "Запущено приложение CoinsTrade в отдельном окне Яндекс.Браузера"
    exit
}

# Для Chrome (если Яндекс.Браузер не найден)
$chromePath = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (Test-Path $chromePath) {
    Start-Process $chromePath -ArgumentList "--app=http://localhost:5002", "--new-window"
    Write-Host "Запущено приложение CoinsTrade в отдельном окне Chrome"
    exit
}

# Для Edge (если другие браузеры не найдены)
$edgePath = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if (Test-Path $edgePath) {
    Start-Process $edgePath -ArgumentList "--app=http://localhost:5002", "--new-window"
    Write-Host "Запущено приложение CoinsTrade в отдельном окне Edge"
    exit
}

Write-Host "Браузер не найден. Убедитесь, что Яндекс.Браузер установлен."
pause

