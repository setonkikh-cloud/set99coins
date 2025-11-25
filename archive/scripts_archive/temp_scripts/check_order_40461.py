#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка и исправление заказа 40461
"""

import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_order_40461():
    """Проверить заказ 40461 и его элементы"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Проверяем заказ
    cursor.execute('''
        SELECT id, contractor_id, status, payment_status, total_amount, coin_value, quantity
        FROM orders
        WHERE id = 40461
    ''')
    order = cursor.fetchone()
    
    if not order:
        print("Заказ 40461 не найден!")
        conn.close()
        return
    
    print("=" * 60)
    print(f"ЗАКАЗ №{order['id']}")
    print("=" * 60)
    print(f"Статус: {order['status']}")
    print(f"Статус оплаты: {order['payment_status']}")
    print(f"Общая сумма: {order['total_amount']}")
    print(f"Стоимость монет: {order['coin_value']}")
    print(f"Количество: {order['quantity']}")
    print()
    
    # Проверяем элементы заказа
    cursor.execute('''
        SELECT 
            oi.id as item_id,
            oi.supply_id,
            oi.quantity,
            oi.total_price,
            oi.coin_description,
            s.supply_number,
            s.supplier_id
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        WHERE oi.order_id = 40461
        ORDER BY oi.id
    ''')
    items = cursor.fetchall()
    
    print("ЭЛЕМЕНТЫ ЗАКАЗА:")
    print("-" * 60)
    for idx, item in enumerate(items):
        if hasattr(item, 'keys'):
            print(f"Элемент #{idx + 1}:")
            print(f"  item_id: {item['item_id']}")
            print(f"  supply_id: {item['supply_id']} (Поставка №{item['supply_number'] or 'НЕТ'})")
            print(f"  quantity: {item['quantity']}")
            print(f"  total_price: {item['total_price']}")
            print(f"  coin_description: {item['coin_description']}")
        else:
            print(f"Элемент #{idx + 1}:")
            print(f"  item_id: {item[0]}")
            print(f"  supply_id: {item[1]} (Поставка №{item[5] or 'НЕТ'})")
            print(f"  quantity: {item[2]}")
            print(f"  total_price: {item[3]}")
            print(f"  coin_description: {item[4]}")
        print()
    
    conn.close()
    
    # Показываем доступные поставки
    print("=" * 60)
    print("ДОСТУПНЫЕ ПОСТАВКИ (последние 20):")
    print("-" * 60)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT ROWID, supply_number, supplier_id, total_coins, total_amount, purchase_date
        FROM supplies
        ORDER BY purchase_date DESC, ROWID DESC
        LIMIT 20
    ''')
    supplies = cursor.fetchall()
    for s in supplies:
        print(f"ROWID: {s['ROWID']}, №{s['supply_number']}, Монет: {s['total_coins']}, Сумма: {s['total_amount']}, Дата: {s['purchase_date']}")
    conn.close()

if __name__ == '__main__':
    check_order_40461()

