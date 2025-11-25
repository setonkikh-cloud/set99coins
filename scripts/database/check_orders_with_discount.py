#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка заказов и их скидок"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Проверяем структуру таблицы orders
cursor.execute("PRAGMA table_info(orders)")
columns = cursor.fetchall()
print("Колонки в таблице orders:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")
print()

# Получаем несколько заказов с их discount
cursor.execute('''
    SELECT id, discount, total_amount, coin_value, delivery_cost
    FROM orders 
    WHERE discount IS NOT NULL
    LIMIT 10
''')

rows = cursor.fetchall()
print(f"Заказов с discount IS NOT NULL: {len(rows)}\n")

if rows:
    for row in rows:
        print(f"Заказ ID {row['id']}:")
        print(f"  discount: {repr(row['discount'])} (type: {type(row['discount']).__name__})")
        print(f"  total_amount: {row['total_amount']}")
        print(f"  coin_value: {row['coin_value']}")
        print(f"  delivery_cost: {row['delivery_cost']}")
        print()
else:
    print("Не найдено заказов с discount IS NOT NULL")
    print("Проверяю все заказы...")
    cursor.execute('SELECT id, discount FROM orders LIMIT 5')
    all_rows = cursor.fetchall()
    for r in all_rows:
        print(f"  ID {r['id']}: discount = {repr(r['discount'])}")

conn.close()


