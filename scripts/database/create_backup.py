#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Создание резервной копии базы данных и кода"""

import os
import shutil
import sqlite3
from datetime import datetime

# Пути
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATABASE = os.path.join(PROJECT_ROOT, 'dataexpress_clean.db')
BACKUPS_DB_DIR = os.path.join(PROJECT_ROOT, 'backups_db')
BACKUPS_DIR = os.path.join(PROJECT_ROOT, 'backups')

# Создаем папки для бэкапов, если их нет
os.makedirs(BACKUPS_DB_DIR, exist_ok=True)
os.makedirs(BACKUPS_DIR, exist_ok=True)

# Формируем имя файла с датой и временем
timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
date_str = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')

print("=" * 80)
print("СОЗДАНИЕ РЕЗЕРВНОЙ КОПИИ")
print("=" * 80)
print(f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
print()

# 1. Бэкап базы данных
if os.path.exists(DATABASE):
    db_backup_name = f'dataexpress_clean_backup_{timestamp}.db'
    db_backup_path = os.path.join(BACKUPS_DB_DIR, db_backup_name)
    
    print(f"1. Копирование базы данных...")
    print(f"   Из: {DATABASE}")
    print(f"   В: {db_backup_path}")
    
    # Используем SQLite backup для надежности
    try:
        source_conn = sqlite3.connect(DATABASE)
        backup_conn = sqlite3.connect(db_backup_path)
        source_conn.backup(backup_conn)
        backup_conn.close()
        source_conn.close()
        
        # Проверяем размер файла
        size_mb = os.path.getsize(db_backup_path) / (1024 * 1024)
        print(f"   [OK] База данных скопирована ({size_mb:.2f} MB)")
    except Exception as e:
        print(f"   [ERROR] Ошибка при копировании БД: {e}")
        # Пробуем простое копирование
        try:
            shutil.copy2(DATABASE, db_backup_path)
            size_mb = os.path.getsize(db_backup_path) / (1024 * 1024)
            print(f"   [OK] База данных скопирована (простое копирование, {size_mb:.2f} MB)")
        except Exception as e2:
            print(f"   [ERROR] Критическая ошибка: {e2}")
else:
    print(f"   [WARNING] База данных не найдена: {DATABASE}")

print()

# 2. Бэкап кода
backup_folder_name = f'backup_{date_str}'
backup_folder_path = os.path.join(BACKUPS_DIR, backup_folder_name)
os.makedirs(backup_folder_path, exist_ok=True)

print(f"2. Копирование кода...")
print(f"   В папку: {backup_folder_path}")

files_to_backup = [
    'app.py',
    'templates/dashboard.html',
    'templates/supplies.html',
    'templates/contractors.html',
    'templates/analytics.html',
    'README.md',
    '.env',
    '.cursorrules'
]

backed_up_count = 0
for file_path in files_to_backup:
    source_path = os.path.join(PROJECT_ROOT, file_path)
    if os.path.exists(source_path):
        # Создаем структуру папок
        dest_path = os.path.join(backup_folder_path, file_path)
        dest_dir = os.path.dirname(dest_path)
        os.makedirs(dest_dir, exist_ok=True)
        
        try:
            shutil.copy2(source_path, dest_path)
            backed_up_count += 1
            print(f"   [OK] {file_path}")
        except Exception as e:
            print(f"   [ERROR] Ошибка при копировании {file_path}: {e}")
    else:
        print(f"   [-] {file_path} (не найден, пропущен)")

print()
print("=" * 80)
print("РЕЗУЛЬТАТ:")
if os.path.exists(DATABASE):
    print(f"  База данных: {db_backup_name}")
else:
    print(f"  База данных: не создана")
print(f"  Код: {backed_up_count} файлов в {backup_folder_name}")
print("=" * 80)
print()
print("[OK] Резервная копия создана успешно!")
