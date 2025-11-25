#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Добавление индексов на таблицу order_items для ускорения запросов
"""

import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def add_indexes():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ДОБАВЛЕНИЕ ИНДЕКСОВ НА ТАБЛИЦУ order_items")
    print("=" * 60)
    
    indexes_to_create = [
        ("idx_order_items_order_id", "CREATE INDEX IF NOT EXISTS idx_order_items_order_id ON order_items(order_id)"),
        ("idx_order_items_supply_id", "CREATE INDEX IF NOT EXISTS idx_order_items_supply_id ON order_items(supply_id)"),
        ("idx_order_items_order_supply", "CREATE INDEX IF NOT EXISTS idx_order_items_order_supply ON order_items(order_id, supply_id)"),
    ]
    
    created = []
    skipped = []
    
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
            conn.rollback()
            conn.close()
            return False
    
    conn.commit()
    
    print("\n" + "-" * 60)
    print("РЕЗУЛЬТАТ")
    print("-" * 60)
    print(f"Создано индексов: {len(created)}")
    if created:
        for idx in created:
            print(f"  - {idx}")
    print(f"Пропущено (уже существуют): {len(skipped)}")
    
    # Проверяем результат
    print("\n" + "-" * 60)
    print("ПРОВЕРКА ИНДЕКСОВ")
    print("-" * 60)
    cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='order_items'")
    indexes = cursor.fetchall()
    print(f"Всего индексов на order_items: {len(indexes)}")
    for idx in indexes:
        print(f"  - {idx[0]}")
    
    conn.close()
    return True

if __name__ == '__main__':
    print("=" * 60)
    print("ДОБАВЛЕНИЕ ИНДЕКСОВ НА ТАБЛИЦУ order_items")
    print("=" * 60)
    print()
    
    if add_indexes():
        print("\n[OK] Индексы успешно добавлены!")
        print("\nЭто должно значительно ускорить сохранение заказов.")
    else:
        print("\n[ERROR] Ошибка при добавлении индексов.")
        sys.exit(1)


