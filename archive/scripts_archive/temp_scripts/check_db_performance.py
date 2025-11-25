#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка производительности базы данных
"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

def check_indexes():
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ПРОВЕРКА ИНДЕКСОВ")
    print("=" * 60)
    
    # Проверяем индексы на orders
    cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='orders'")
    indexes = cursor.fetchall()
    print("\nИндексы на таблице orders:")
    if indexes:
        for idx in indexes:
            print(f"  - {idx[0]}")
    else:
        print("  [WARNING] НЕТ ИНДЕКСОВ!")
    
    # Проверяем индексы на order_items
    cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='order_items'")
    indexes2 = cursor.fetchall()
    print("\nИндексы на таблице order_items:")
    if indexes2:
        for idx in indexes2:
            print(f"  - {idx[0]}")
    else:
        print("  [WARNING] НЕТ ИНДЕКСОВ!")
    
    # Проверяем индексы на reminder_history
    cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='reminder_history'")
    indexes3 = cursor.fetchall()
    print("\nИндексы на таблице reminder_history:")
    if indexes3:
        for idx in indexes3:
            print(f"  - {idx[0]}")
    else:
        print("  [WARNING] НЕТ ИНДЕКСОВ!")
    
    # Проверяем размер базы данных
    import os
    db_size = os.path.getsize(DATABASE)
    print(f"\nРазмер базы данных: {db_size / 1024 / 1024:.2f} MB")
    
    # Проверяем статистику таблиц
    print("\n" + "=" * 60)
    print("СТАТИСТИКА ТАБЛИЦ")
    print("=" * 60)
    
    cursor.execute("SELECT COUNT(*) FROM orders")
    print(f"Заказов: {cursor.fetchone()[0]}")
    
    cursor.execute("SELECT COUNT(*) FROM order_items")
    print(f"Позиций заказов: {cursor.fetchone()[0]}")
    
    cursor.execute("SELECT COUNT(*) FROM reminder_history")
    print(f"Записей в reminder_history: {cursor.fetchone()[0]}")
    
    conn.close()

if __name__ == '__main__':
    check_indexes()


