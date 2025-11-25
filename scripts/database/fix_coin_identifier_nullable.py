#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление структуры таблицы coin_locations:
coin_identifier должен быть NULLABLE для пустых ячеек
"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def fix_coin_identifier():
    """Исправление структуры таблицы coin_locations"""
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        return False
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ИСПРАВЛЕНИЕ СТРУКТУРЫ ТАБЛИЦЫ coin_locations")
    print("=" * 60)
    
    # SQLite не поддерживает ALTER COLUMN напрямую
    # Нужно пересоздать таблицу
    
    print("\n1. Создание резервной копии данных...")
    cursor.execute('SELECT * FROM coin_locations')
    backup_data = cursor.fetchall()
    print(f"   [OK] Сохранено {len(backup_data)} записей")
    
    print("\n2. Создание новой таблицы с правильной структурой...")
    
    # Создаем новую таблицу с правильной структурой
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS coin_locations_new (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            coin_identifier TEXT UNIQUE,
            supply_id INTEGER,
            coin_description TEXT,
            album_number INTEGER NOT NULL CHECK(album_number >= 1 AND album_number <= 9),
            sheet_number INTEGER NOT NULL CHECK(sheet_number >= 1 AND sheet_number <= 99),
            row_number INTEGER NOT NULL,
            cell_number INTEGER NOT NULL,
            status TEXT DEFAULT 'empty' CHECK(status IN ('occupied', 'empty', 'damaged')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
        )
    ''')
    
    # Копируем данные
    print("\n3. Копирование данных...")
    cursor.execute('''
        INSERT INTO coin_locations_new 
        (id, coin_identifier, supply_id, coin_description, album_number, sheet_number, 
         row_number, cell_number, status, created_at, updated_at)
        SELECT 
            id, coin_identifier, supply_id, coin_description, album_number, sheet_number,
            row_number, cell_number, status, created_at, updated_at
        FROM coin_locations
    ''')
    copied = cursor.rowcount
    print(f"   [OK] Скопировано {copied} записей")
    
    # Удаляем старую таблицу
    print("\n4. Удаление старой таблицы...")
    cursor.execute('DROP TABLE coin_locations')
    print("   [OK] Старая таблица удалена")
    
    # Переименовываем новую таблицу
    print("\n5. Переименование таблицы...")
    cursor.execute('ALTER TABLE coin_locations_new RENAME TO coin_locations')
    print("   [OK] Таблица переименована")
    
    # Восстанавливаем индексы
    print("\n6. Восстановление индексов...")
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_coin_locations_album_sheet 
        ON coin_locations(album_number, sheet_number)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_coin_locations_identifier 
        ON coin_locations(coin_identifier)
    ''')
    print("   [OK] Индексы восстановлены")
    
    conn.commit()
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Структура таблицы исправлена!")
    print("=" * 60)
    print("\nТеперь coin_identifier может быть NULL для пустых ячеек")
    return True

if __name__ == '__main__':
    fix_coin_identifier()

