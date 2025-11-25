#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добавление поля is_completed в таблицу orders"""

import sqlite3

DB_PATH = 'dataexpress_clean.db'

def add_field():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    try:
        # Проверяем, есть ли поле
        cursor.execute("PRAGMA table_info(orders)")
        columns = [c[1] for c in cursor.fetchall()]
        
        if 'is_completed' not in columns:
            print("Добавление поля is_completed...")
            cursor.execute("ALTER TABLE orders ADD COLUMN is_completed INTEGER DEFAULT 0")
            conn.commit()
            print("  [OK] Поле добавлено")
        else:
            print("  [INFO] Поле is_completed уже существует")
        
        # Проверяем has_problem
        if 'has_problem' not in columns:
            print("Добавление поля has_problem...")
            cursor.execute("ALTER TABLE orders ADD COLUMN has_problem INTEGER DEFAULT 0")
            conn.commit()
            print("  [OK] Поле добавлено")
        else:
            print("  [INFO] Поле has_problem уже существует")
            
    except Exception as e:
        print(f"  [ERROR] Ошибка: {e}")
    finally:
        conn.close()

if __name__ == '__main__':
    add_field()


