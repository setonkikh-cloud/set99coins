#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для очистки сроков хранения у заказов со статусом "Получен"
Срок хранения становится неактуальным после того, как заказ получен покупателем
"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    """Подключение к базе данных"""
    if not os.path.exists(DATABASE):
        print(f"Ошибка: база данных {DATABASE} не найдена")
        return None
    
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def clear_storage_periods():
    """Очистить сроки хранения у заказов со статусом 'Получен'"""
    conn = get_db_connection()
    if not conn:
        return
    
    cursor = conn.cursor()
    
    # Находим все заказы со статусом "Получен", у которых есть срок хранения
    cursor.execute('''
        SELECT id, item_number, status, storage_period
        FROM orders
        WHERE status = 'Получен' AND storage_period IS NOT NULL AND storage_period != ''
    ''')
    
    orders = cursor.fetchall()
    print(f"Найдено заказов со статусом 'Получен' и сроком хранения: {len(orders)}")
    
    if len(orders) == 0:
        print("Нет заказов для очистки")
        conn.close()
        return
    
    updated_count = 0
    
    for order in orders:
        order_id = order['id']
        item_number = order['item_number'] or f"ID {order_id}"
        storage_period = order['storage_period']
        
        # Очищаем срок хранения
        cursor.execute('''
            UPDATE orders SET storage_period = NULL WHERE id = ?
        ''', (order_id,))
        
        print(f"  Заказ {item_number} (ID {order_id}): очищен срок хранения '{storage_period}'")
        updated_count += 1
    
    conn.commit()
    conn.close()
    
    print(f"\nВсего очищено сроков хранения: {updated_count}")

if __name__ == '__main__':
    print("Очистка сроков хранения у заказов со статусом 'Получен'...")
    print("=" * 60)
    clear_storage_periods()
    print("=" * 60)
    print("Готово!")



