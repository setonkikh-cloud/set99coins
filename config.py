#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Конфигурация приложения
"""
import os

# Попытка загрузить переменные окружения из .env файла
try:
    from dotenv import load_dotenv, dotenv_values
    import os as os_module
    # Получаем путь к директории скрипта
    script_dir = os_module.path.dirname(os_module.path.abspath(__file__))
    env_path = os_module.path.join(script_dir, '.env')
    # Загружаем .env файл из той же папки где находится app.py
    # Явно указываем кодировку UTF-8 для правильного чтения
    load_dotenv(env_path, encoding='utf-8', override=True)
    print(f"DEBUG: Пытаюсь загрузить .env из: {env_path}")
    print(f"DEBUG: Файл .env существует: {os_module.path.exists(env_path)}")
    # Проверяем что ключи действительно загрузились
    test_cid = os.getenv('CDEK_CLIENT_ID', '')
    if test_cid:
        print(f"DEBUG: После load_dotenv CLIENT_ID длина: {len(test_cid)}, первые 10: {test_cid[:10]}")
    else:
        print("DEBUG: После load_dotenv CLIENT_ID пустой!")
except ImportError:
    # Библиотека python-dotenv не установлена, но это не критично
    # Переменные окружения можно задать через системные настройки
    print("DEBUG: python-dotenv не установлен")
except Exception as e:
    print(f"DEBUG: Ошибка при загрузке .env: {e}")
    import traceback
    traceback.print_exc()

# Конфигурация базы данных и файлов
DATABASE = 'dataexpress_clean.db'
UPLOAD_FOLDER = 'uploaded_files'
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}

# Конфиг CDEK (можно задать через переменные окружения или .env файл)
CDEK_CLIENT_ID = os.getenv('CDEK_CLIENT_ID', '')
CDEK_CLIENT_SECRET = os.getenv('CDEK_CLIENT_SECRET', '')

# Конфиг Почты России (можно задать через переменные окружения или .env файл)
RUSSIAN_POST_LOGIN = os.getenv('RUSSIAN_POST_LOGIN', '')
RUSSIAN_POST_PASSWORD = os.getenv('RUSSIAN_POST_PASSWORD', '')
# API Почты России использует SOAP, адрес сервиса согласно спецификации
RUSSIAN_POST_API_URL = 'https://tracking.russianpost.ru/rtm34'

# Логируем, загрузились ли ключи (но не показываем сами ключи!)
has_client_id = bool(CDEK_CLIENT_ID and CDEK_CLIENT_ID.strip())
has_client_secret = bool(CDEK_CLIENT_SECRET and CDEK_CLIENT_SECRET.strip())
print(f"DEBUG CDEK_CONFIG: CLIENT_ID установлен: {'Да (' + str(len(CDEK_CLIENT_ID)) + ' символов)' if has_client_id else 'НЕТ'}, CLIENT_SECRET установлен: {'Да (' + str(len(CDEK_CLIENT_SECRET)) + ' символов)' if has_client_secret else 'НЕТ'}")

has_post_login = bool(RUSSIAN_POST_LOGIN and RUSSIAN_POST_LOGIN.strip())
has_post_password = bool(RUSSIAN_POST_PASSWORD and RUSSIAN_POST_PASSWORD.strip())
print(f"DEBUG POST_CONFIG: LOGIN установлен: {'Да (' + str(len(RUSSIAN_POST_LOGIN)) + ' символов)' if has_post_login else 'НЕТ'}, PASSWORD установлен: {'Да (' + str(len(RUSSIAN_POST_PASSWORD)) + ' символов)' if has_post_password else 'НЕТ'}")

# URL для CDEK API
CDEK_OAUTH_URL = 'https://api.cdek.ru/v2/oauth/token'
CDEK_OAUTH_URL_SANDBOX = 'https://api.edu.cdek.ru/v2/oauth/token'
CDEK_API_URL = 'https://api.cdek.ru/v2/'
CDEK_API_URL_SANDBOX = 'https://api.edu.cdek.ru/v2/'
# Правильный endpoint для отслеживания - /orders с параметром cdek_number
CDEK_TRACK_URL = CDEK_API_URL + 'orders'
CDEK_TRACK_URL_SANDBOX = CDEK_API_URL_SANDBOX + 'orders'








