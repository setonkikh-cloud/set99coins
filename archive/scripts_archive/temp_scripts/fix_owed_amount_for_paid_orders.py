#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для исправления owed_amount для заказов со статусом "Полностью"
Если payment_status = "Полностью", то owed_amount должен быть 0
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'dataexpress_clean.db')

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Находим заказы со статусом "Полностью", у которых owed_amount > 0
cursor.execute('''
    SELECT id, payment_status, total_amount, owed_amount
    FROM orders
    WHERE payment_status = 'Полностью'
      AND (owed_amount IS NULL OR owed_amount > 0)
''')

orders = cursor.fetchall()
print(f"Найдено заказов со статусом 'Полностью' с ненулевой задолженностью: {len(orders)}")

updated_count = 0
for order in orders:
    order_id = order['id']
    total_amount = float(order['total_amount'] or 0)
    owed_amount = float(order['owed_amount'] or 0)
    
    cursor.execute('''
        UPDATE orders
        SET owed_amount = 0
        WHERE id = ?
    ''', (order_id,))
    
    print(f"  Заказ {order_id}: owed_amount {owed_amount} -> 0 (total_amount: {total_amount})")
    updated_count += 1

conn.commit()
conn.close()

print(f"\nВсего исправлено заказов: {updated_count}")

