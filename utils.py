#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Вспомогательные функции для приложения
"""
import sqlite3
import datetime
from config import DATABASE

def get_db_connection():
    """Получает соединение с базой данных"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def fix_encoding(text):
    """Исправляет кодировку текста"""
    if not text:
        return text
    
    if isinstance(text, str):
        # Проверяем, есть ли в тексте символы замены (показывает, что кодировка уже исправлена)
        if '\ufffd' in text or '?' in text:
            # Текст уже был обработан, возвращаем как есть
            return text
        
        try:
            # Пытаемся декодировать как cp1251 и перекодировать в utf-8
            return text.encode('cp1251').decode('utf-8')
        except (UnicodeEncodeError, UnicodeDecodeError):
            # Если не получается, возвращаем как есть
            return text
    
    return text

def get_contractor_type_name(type_code):
    """Получает название роли контрагента по коду"""
    if type_code is None:
        return "Поставщик"
    
    # Новая логика для ролей
    if type_code == 1:
        return "Покупатель"
    elif type_code == 2:
        return "Поставщик"
    elif type_code == 3:
        return "Покупатель и Поставщик"
    elif type_code == 4:
        return "Покупатель, Поставщик и Комиссионер"
    elif type_code == 5:
        return "Поставщик и Комиссионер"
    else:
        # Для остальных типов - по умолчанию покупатель
        return "Покупатель"

