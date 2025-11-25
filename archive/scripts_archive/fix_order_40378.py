#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Исправление заказа 40378 - обновление coin_value и total_amount"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

print("=" * 80)
print("ИСПРАВЛЕНИЕ ЗАКАЗА 40378")
print("=" * 80)

# Получаем сумму из order_items
cursor.execute('''
    SELECT 
        COALESCE(SUM(total_price), 0) as items_total
    FROM order_items
    WHERE order_id = 40378
''')
items = cursor.fetchone()
items_total = float(items['items_total']) if items['items_total'] else 0.0

# Получаем delivery_cost
cursor.execute('SELECT delivery_cost FROM orders WHERE id = 40378')
order = cursor.fetchone()
delivery_cost = float(order['delivery_cost']) if order and order['delivery_cost'] else 0.0

new_coin_value = items_total
new_total_amount = new_coin_value + delivery_cost

print(f"\nТекущие значения в БД:")
cursor.execute('SELECT coin_value, total_amount FROM orders WHERE id = 40378')
current = cursor.fetchone()
print(f"  coin_value: {current['coin_value']} R")
print(f"  total_amount: {current['total_amount']} R")

print(f"\nНовые значения:")
print(f"  coin_value: {new_coin_value} R (из order_items)")
print(f"  total_amount: {new_total_amount} R (coin_value + delivery_cost)")

# Обновляем
cursor.execute('''
    UPDATE orders
    SET coin_value = ?,
        total_amount = ?
    WHERE id = 40378
''', (new_coin_value, new_total_amount))

conn.commit()
print(f"\nЗаказ 40378 обновлен!")

conn.close()

