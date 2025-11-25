#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Поиск платежей по заказам"""

import sqlite3
from config import DATABASE

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

print("=" * 80)
print("Поиск платежей по заказам 40325 и 40333")
print("=" * 80)

# Проверяем структуру таблицы orders
cursor.execute("PRAGMA table_info(orders)")
columns = cursor.fetchall()
print("\nПоля в таблице orders:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")

# Проверяем заказы
for order_id in [40325, 40333]:
    print(f"\n{'='*80}")
    print(f"Заказ {order_id}:")
    print(f"{'='*80}")
    
    cursor.execute('SELECT * FROM orders WHERE id = ?', (order_id,))
    order = cursor.fetchone()
    
    if order:
        # Выводим все поля
        for key in order.keys():
            value = order[key]
            if value:
                print(f"{key}: {value}")
        
        # Проверяем, есть ли поле sum_paid или paid_amount
        if 'sum_paid' in order.keys() or 'paid_amount' in order.keys():
            print("\n!!! НАЙДЕНО ПОЛЕ С ОПЛАЧЕННОЙ СУММОЙ !!!")

conn.close()


