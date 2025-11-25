#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Очистка заказа 40461 - удаление пустого элемента
"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def cleanup_order_40461():
    """Удалить пустой элемент из заказа 40461"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Удаляем пустой элемент (quantity = 0, total_price = 0)
    cursor.execute('''
        DELETE FROM order_items
        WHERE order_id = 40461 AND quantity = 0 AND total_price = 0
    ''')
    
    deleted = cursor.rowcount
    conn.commit()
    
    print(f"Удалено пустых элементов: {deleted}")
    
    # Проверяем результат
    cursor.execute('''
        SELECT oi.id, oi.supply_id, oi.quantity, oi.total_price, oi.coin_description,
               s.supply_number
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        WHERE oi.order_id = 40461
        ORDER BY oi.quantity DESC
    ''')
    items = cursor.fetchall()
    
    print("\nОставшиеся элементы заказа:")
    print("-" * 60)
    for item in items:
        if hasattr(item, 'keys'):
            print(f"item_id: {item['id']}, supply_id: {item['supply_id']}, Поставка №{item['supply_number']}, quantity: {item['quantity']}, total_price: {item['total_price']}")
        else:
            print(f"item_id: {item[0]}, supply_id: {item[1]}, Поставка №{item[5]}, quantity: {item[2]}, total_price: {item[3]}")
    
    conn.close()

if __name__ == '__main__':
    print("Очистка заказа 40461...")
    cleanup_order_40461()
    print("\n[OK] Готово!")


