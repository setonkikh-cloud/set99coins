#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Добавление индекса на linked_order_id для ускорения поиска связанных заказов
"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def add_index():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ДОБАВЛЕНИЕ ИНДЕКСА НА linked_order_id")
    print("=" * 60)
    
    index_name = "idx_orders_linked_order_id"
    sql = "CREATE INDEX IF NOT EXISTS idx_orders_linked_order_id ON orders(linked_order_id)"
    
    try:
        # Проверяем, существует ли индекс
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND name=?", (index_name,))
        if cursor.fetchone():
            print(f"  [SKIP] Индекс {index_name} уже существует")
        else:
            print(f"  [CREATE] Создаю индекс {index_name}...")
            cursor.execute(sql)
            conn.commit()
            print(f"  [OK] Индекс {index_name} создан успешно")
    except Exception as e:
        print(f"  [ERROR] Ошибка при создании индекса: {e}")
        conn.rollback()
        conn.close()
        return False
    
    conn.close()
    return True

if __name__ == '__main__':
    # Переходим в корневую директорию проекта
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(script_dir)
    os.chdir(project_root)
    
    if add_index():
        print("\n✅ Индекс успешно добавлен!")
    else:
        print("\n❌ Ошибка при добавлении индекса!")

