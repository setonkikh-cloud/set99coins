#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Добавление уникального индекса на (contractor_id, item_number)
и проверка/очистка дубликатов
"""

import sqlite3
import sys

def add_unique_constraint():
    db_file = 'dataexpress_clean.db'
    
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    print("Проверяем текущие дубликаты...")
    
    # Проверяем дубликаты
    cursor.execute('''
        SELECT contractor_id, item_number, COUNT(*) as cnt, GROUP_CONCAT(id) as order_ids
        FROM orders
        WHERE item_number IS NOT NULL AND item_number != ''
        GROUP BY contractor_id, item_number
        HAVING COUNT(*) > 1
        ORDER BY cnt DESC
    ''')
    
    duplicates = cursor.fetchall()
    if duplicates:
        print(f"\nНайдено групп с дубликатами: {len(duplicates)}")
        total_duplicates = sum(dup['cnt'] - 1 for dup in duplicates)  # Минус один, так как один должен остаться
        print(f"Всего лишних записей (дубликатов): {total_duplicates}")
        
        print("\nТоп-10 самых проблемных:")
        for i, dup in enumerate(duplicates[:10], 1):
            print(f"{i}. contractor_id={dup['contractor_id']}, item_number={dup['item_number']}: {dup['cnt']} заказов (IDs: {dup['order_ids']})")
    
    print("\n" + "="*60)
    print("ВНИМАНИЕ: Следующие действия изменят базу данных!")
    print("="*60)
    
    # Проверяем есть ли уже индекс
    cursor.execute('''
        SELECT name FROM sqlite_master 
        WHERE type='index' AND name='idx_orders_contractor_item_unique'
    ''')
    existing_index = cursor.fetchone()
    
    if existing_index:
        print("\nУникальный индекс уже существует!")
        conn.close()
        return
    
    print("\nСоздаем уникальный индекс на (contractor_id, item_number)...")
    print("Это предотвратит создание дубликатов в будущем.")
    
    try:
        # Создаем уникальный индекс
        cursor.execute('''
            CREATE UNIQUE INDEX IF NOT EXISTS idx_orders_contractor_item_unique 
            ON orders(contractor_id, item_number)
            WHERE item_number IS NOT NULL AND item_number != ''
        ''')
        conn.commit()
        print("OK: Уникальный индекс создан!")
    except sqlite3.IntegrityError as e:
        print(f"ОШИБКА: Не удалось создать индекс из-за существующих дубликатов!")
        print(f"Детали: {e}")
        print("\nСначала нужно удалить дубликаты, затем создать индекс.")
        conn.close()
        return
    
    # Теперь добавляем проверку в код создания заказа
    print("\nOK: Уникальность теперь гарантируется на уровне базы данных!")
    print("\nВНИМАНИЕ: При попытке создать заказ с существующим (contractor_id, item_number)")
    print("будет выдана ошибка уникальности.")
    
    conn.close()
    print("\nГотово!")

if __name__ == '__main__':
    add_unique_constraint()

