#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для очистки payment_date у заказов со статусом "Полностью"
Если payment_status = "Полностью", то payment_date не нужен
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'dataexpress_clean.db')

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Находим заказы со статусом "Полностью", у которых есть payment_date
cursor.execute('''
    SELECT id, payment_status, payment_date
    FROM orders
    WHERE payment_status = 'Полностью'
      AND (payment_date IS NOT NULL AND payment_date != '')
''')

orders = cursor.fetchall()
print(f"Найдено заказов со статусом 'Полностью' с заполненной датой погашения: {len(orders)}")

updated_count = 0
for order in orders:
    order_id = order['id']
    payment_date = order['payment_date']
    
    cursor.execute('''
        UPDATE orders
        SET payment_date = ''
        WHERE id = ?
    ''', (order_id,))
    
    print(f"  Заказ {order_id}: payment_date '{payment_date}' -> очищено")
    updated_count += 1

conn.commit()
conn.close()

print(f"\nВсего исправлено заказов: {updated_count}")

