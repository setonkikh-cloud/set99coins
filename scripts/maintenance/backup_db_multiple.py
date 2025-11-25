#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Создание нескольких резервных копий БД перед миграцией"""

import sqlite3
import shutil
import os
from datetime import datetime

DB_PATH = 'dataexpress_clean.db'
BACKUP_DIR = 'migration_backups'

def create_backups():
    """Создает несколько резервных копий БД"""
    
    if not os.path.exists(DB_PATH):
        print(f"ОШИБКА: База данных {DB_PATH} не найдена!")
        return False
    
    # Создаем директорию для резервных копий
    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    # Создаем 3 резервные копии с разными именами
    backups = [
        f'{BACKUP_DIR}/dataexpress_clean_BACKUP_1_{timestamp}.db',
        f'{BACKUP_DIR}/dataexpress_clean_BACKUP_2_{timestamp}.db',
        f'{BACKUP_DIR}/dataexpress_clean_BACKUP_3_{timestamp}.db',
    ]
    
    print("Создание резервных копий:")
    print("="*80)
    
    for i, backup_path in enumerate(backups, 1):
        try:
            shutil.copy2(DB_PATH, backup_path)
            
            # Проверяем, что копия создалась и не пустая
            if os.path.exists(backup_path) and os.path.getsize(backup_path) == os.path.getsize(DB_PATH):
                print(f"OK #{i}: {backup_path}")
                print(f"  Размер: {os.path.getsize(backup_path) / 1024 / 1024:.2f} MB")
            else:
                print(f"ОШИБКА #{i}: Копия неполная!")
                return False
                
        except Exception as e:
            print(f"ОШИБКА #{i}: {e}")
            return False
    
    print("\n" + "="*80)
    print(f"Все резервные копии успешно созданы в папке: {BACKUP_DIR}")
    print("="*80)
    
    return True

if __name__ == '__main__':
    success = create_backups()
    if not success:
        exit(1)


