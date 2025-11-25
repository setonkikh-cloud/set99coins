#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Создание структуры базы данных для механизма инвентаризации
"""

import sqlite3
from datetime import datetime

DATABASE = 'dataexpress_clean.db'

def create_inventory_structure():
    """Создание таблиц для инвентаризации"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("СОЗДАНИЕ СТРУКТУРЫ БД ДЛЯ ИНВЕНТАРИЗАЦИИ")
    print("=" * 60)
    
    # 1. Таблица форматов листов
    print("\n1. Создание таблицы sheet_formats...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS sheet_formats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            format_name TEXT NOT NULL UNIQUE,
            rows_count INTEGER NOT NULL,
            cells_per_row INTEGER NOT NULL,
            total_cells INTEGER NOT NULL,
            description TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    print("   [OK] Таблица sheet_formats создана")
    
    # 2. Таблица расположения монет
    print("\n2. Создание таблицы coin_locations...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS coin_locations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            coin_identifier TEXT NOT NULL UNIQUE,
            supply_id INTEGER,
            coin_description TEXT,
            album_number INTEGER NOT NULL CHECK(album_number >= 1 AND album_number <= 9),
            sheet_number INTEGER NOT NULL CHECK(sheet_number >= 1 AND sheet_number <= 99),
            row_number INTEGER NOT NULL,
            cell_number INTEGER NOT NULL,
            status TEXT DEFAULT 'occupied' CHECK(status IN ('occupied', 'empty', 'damaged')),
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
        )
    ''')
    # Индекс для быстрого поиска по альбому и листу
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_coin_locations_album_sheet 
        ON coin_locations(album_number, sheet_number)
    ''')
    # Индекс для поиска по идентификатору монеты
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_coin_locations_identifier 
        ON coin_locations(coin_identifier)
    ''')
    print("   [OK] Таблица coin_locations создана с индексами")
    
    # 3. Таблица сессий инвентаризации
    print("\n3. Создание таблицы inventory_sessions...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS inventory_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            inventory_date TEXT NOT NULL,
            status TEXT DEFAULT 'in_progress' CHECK(status IN ('planned', 'in_progress', 'completed', 'cancelled')),
            checked_sheets INTEGER DEFAULT 0,
            total_cells INTEGER DEFAULT 0,
            checked_cells INTEGER DEFAULT 0,
            matches INTEGER DEFAULT 0,
            mismatches INTEGER DEFAULT 0,
            empty_cells INTEGER DEFAULT 0,
            damaged_cells INTEGER DEFAULT 0,
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            created_by TEXT,
            completed_at TEXT
        )
    ''')
    print("   [OK] Таблица inventory_sessions создана")
    
    # 4. Таблица результатов проверки ячеек
    print("\n4. Создание таблицы inventory_results...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS inventory_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            inventory_session_id INTEGER NOT NULL,
            coin_location_id INTEGER NOT NULL,
            expected_coin_identifier TEXT,
            expected_coin_description TEXT,
            actual_coin_identifier TEXT,
            actual_coin_description TEXT,
            status TEXT NOT NULL CHECK(status IN ('match', 'mismatch', 'empty', 'damaged')),
            checked_at TEXT DEFAULT CURRENT_TIMESTAMP,
            checked_by TEXT,
            notes TEXT,
            FOREIGN KEY (inventory_session_id) REFERENCES inventory_sessions(id),
            FOREIGN KEY (coin_location_id) REFERENCES coin_locations(id)
        )
    ''')
    # Индекс для быстрого поиска по сессии
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_inventory_results_session 
        ON inventory_results(inventory_session_id)
    ''')
    print("   [OK] Таблица inventory_results создана с индексом")
    
    # 5. Добавляем базовые форматы листов (примеры, можно будет дополнить)
    print("\n5. Добавление базовых форматов листов...")
    formats = [
        ('Large', 4, 5, 20, 'Большие монеты, 4 ряда по 5 ячеек'),
        ('Medium', 6, 8, 48, 'Средние монеты, 6 рядов по 8 ячеек'),
        ('Small', 8, 10, 80, 'Маленькие монеты, 8 рядов по 10 ячеек'),
        ('Extra Small', 10, 12, 120, 'Очень маленькие монеты, 10 рядов по 12 ячеек'),
    ]
    
    for format_name, rows, cells_per_row, total, description in formats:
        try:
            cursor.execute('''
                INSERT INTO sheet_formats (format_name, rows_count, cells_per_row, total_cells, description)
                VALUES (?, ?, ?, ?, ?)
            ''', (format_name, rows, cells_per_row, total, description))
            print(f"   [OK] Добавлен формат: {format_name}")
        except sqlite3.IntegrityError:
            print(f"   [SKIP] Формат {format_name} уже существует")
    
    conn.commit()
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Структура БД для инвентаризации создана успешно!")
    print("=" * 60)

if __name__ == '__main__':
    create_inventory_structure()

