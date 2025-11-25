#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Тест функций из utils.py
"""
import sys
from pathlib import Path

# Добавляем корень проекта в путь
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from utils import get_db_connection, fix_encoding, get_contractor_type_name

print("Тестирование utils.py...")

# Тест get_db_connection
try:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT 1')
    result = cursor.fetchone()
    conn.close()
    print("[OK] get_db_connection: работает")
except Exception as e:
    print(f"[ERROR] get_db_connection: ОШИБКА - {e}")

# Тест fix_encoding
try:
    test1 = fix_encoding("test")
    test2 = fix_encoding(None)
    test3 = fix_encoding("")
    print("[OK] fix_encoding: работает")
except Exception as e:
    print(f"[ERROR] fix_encoding: ОШИБКА - {e}")

# Тест get_contractor_type_name
try:
    test1 = get_contractor_type_name(1)
    test2 = get_contractor_type_name(2)
    test3 = get_contractor_type_name(3)
    test4 = get_contractor_type_name(None)
    print("[OK] get_contractor_type_name: работает")
except Exception as e:
    print(f"[ERROR] get_contractor_type_name: ОШИБКА - {e}")

print("\nВсе тесты завершены!")

