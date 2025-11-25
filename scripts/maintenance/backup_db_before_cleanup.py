#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Создание резервной копии базы данных перед очисткой дубликатов
"""

import sqlite3
import shutil
import os
from datetime import datetime

def backup_database():
    db_file = 'dataexpress_clean.db'
    
    if not os.path.exists(db_file):
        print(f"ОШИБКА: Файл {db_file} не найден!")
        return False
    
    # Создаем директорию для бэкапов если её нет
    backup_dir = 'backups_db'
    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir)
    
    # Генерируем имя файла с датой и временем
    timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    backup_file = os.path.join(backup_dir, f'dataexpress_clean_backup_{timestamp}.db')
    
    print(f"Создаю резервную копию базы данных...")
    print(f"Источник: {db_file}")
    print(f"Назначение: {backup_file}")
    
    try:
        # Копируем файл базы данных
        shutil.copy2(db_file, backup_file)
        
        # Проверяем размер
        original_size = os.path.getsize(db_file)
        backup_size = os.path.getsize(backup_file)
        
        print(f"OK: Резервная копия создана!")
        print(f"  Размер оригинала: {original_size / 1024 / 1024:.2f} МБ")
        print(f"  Размер копии: {backup_size / 1024 / 1024:.2f} МБ")
        
        if original_size == backup_size:
            print(f"OK: Размеры совпадают - копия корректна")
        else:
            print(f"ВНИМАНИЕ: Размеры не совпадают!")
            return False
        
        # Проверяем целостность скопированной базы
        print("\nПроверяю целостность резервной копии...")
        conn = sqlite3.connect(backup_file)
        cursor = conn.cursor()
        cursor.execute('PRAGMA integrity_check')
        result = cursor.fetchone()
        conn.close()
        
        if result and result[0] == 'ok':
            print(f"OK: Целостность базы данных подтверждена")
            print(f"\nРезервная копия сохранена: {backup_file}")
            return True
        else:
            print(f"ВНИМАНИЕ: Проблема с целостностью базы!")
            print(f"Результат проверки: {result}")
            return False
            
    except Exception as e:
        print(f"ОШИБКА при создании резервной копии: {e}")
        return False

if __name__ == '__main__':
    success = backup_database()
    if success:
        print("\nГотово! Можно продолжать удаление дубликатов.")
    else:
        print("\nОШИБКА: Ошибка при создании резервной копии!")
        exit(1)

