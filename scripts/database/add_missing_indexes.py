#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добавление недостающих индексов для оптимизации производительности"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def add_missing_indexes():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ДОБАВЛЕНИЕ НЕДОСТАЮЩИХ ИНДЕКСОВ")
    print("=" * 80)
    
    indexes_to_create = [
        # Индексы для supplies
        ("idx_supplies_supply_number", 
         "CREATE INDEX IF NOT EXISTS idx_supplies_supply_number ON supplies(supply_number) WHERE supply_number IS NOT NULL AND supply_number != ''"),
        ("idx_supplies_is_loan", 
         "CREATE INDEX IF NOT EXISTS idx_supplies_is_loan ON supplies(is_loan) WHERE is_loan = 1"),
        
        # Индекс для contractors
        ("idx_contractors_trading_platform_id", 
         "CREATE INDEX IF NOT EXISTS idx_contractors_trading_platform_id ON contractors(trading_platform_id)"),
        
        # Составной индекс для orders
        ("idx_orders_contractor_status", 
         "CREATE INDEX IF NOT EXISTS idx_orders_contractor_status ON orders(contractor_id, status)"),
    ]
    
    created = []
    skipped = []
    errors = []
    
    for index_name, sql in indexes_to_create:
        try:
            # Проверяем, существует ли индекс
            cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND name=?", (index_name,))
            if cursor.fetchone():
                print(f"  [SKIP] Индекс {index_name} уже существует")
                skipped.append(index_name)
            else:
                print(f"  [CREATE] Создаю индекс {index_name}...")
                cursor.execute(sql)
                created.append(index_name)
        except Exception as e:
            print(f"  [ERROR] Ошибка при создании индекса {index_name}: {e}")
            errors.append((index_name, str(e)))
    
    if created:
        conn.commit()
        print(f"\n  [OK] Создано индексов: {len(created)}")
    else:
        print(f"\n  [INFO] Новых индексов не создано")
    
    print("\n" + "=" * 80)
    print("РЕЗУЛЬТАТ:")
    print(f"  Создано: {len(created)}")
    print(f"  Пропущено (уже существуют): {len(skipped)}")
    if errors:
        print(f"  Ошибок: {len(errors)}")
        for idx_name, error in errors:
            print(f"    - {idx_name}: {error}")
    print("=" * 80)
    
    conn.close()
    return len(created) > 0

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    if add_missing_indexes():
        print("\n[OK] Индексы успешно добавлены!")
    else:
        print("\n[INFO] Все индексы уже существуют или произошли ошибки")

