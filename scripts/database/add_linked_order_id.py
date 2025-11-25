#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Добавление поля linked_order_id в таблицу orders для объединения заказов"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def add_linked_order_id_column():
    """Добавить поле linked_order_id в таблицу orders"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Проверяем, существует ли уже колонка
        cursor.execute("PRAGMA table_info(orders)")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'linked_order_id' in columns:
            print("[OK] Колонка linked_order_id уже существует")
            conn.close()
            return True
        
        # Добавляем колонку
        cursor.execute('''
            ALTER TABLE orders 
            ADD COLUMN linked_order_id INTEGER
        ''')
        
        conn.commit()
        print("[OK] Колонка linked_order_id успешно добавлена")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"[ERROR] Ошибка при добавлении колонки: {e}")
        conn.close()
        return False

if __name__ == '__main__':
    print("=== Добавление поля linked_order_id ===")
    if add_linked_order_id_column():
        print("[OK] Миграция завершена успешно")
    else:
        print("[ERROR] Миграция завершена с ошибками")


