#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Детальная проверка заказа 40380"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'dataexpress_clean.db')

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Проверяем структуру таблицы orders
cursor.execute("PRAGMA table_info(orders)")
columns = cursor.fetchall()
print("Колонки таблицы orders:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")

print("\n" + "="*50)

# Проверяем заказ 40380
cursor.execute('''
    SELECT *
    FROM orders
    WHERE id = 40380
''')

order = cursor.fetchone()
if order:
    print(f"\nЗаказ {order['id']}:")
    for key in order.keys():
        print(f"  {key}: {order[key]}")
else:
    print("Заказ не найден")

conn.close()

