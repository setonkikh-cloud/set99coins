#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка данных заказа 40380"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), 'dataexpress_clean.db')

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

cursor.execute('''
    SELECT id, status, storage_period, status_date, created_at, updated_at
    FROM orders
    WHERE id = 40380
''')

order = cursor.fetchone()
if order:
    print(f"Заказ {order['id']}:")
    print(f"  Статус: {order['status']}")
    print(f"  Срок хранения: {order['storage_period']}")
    print(f"  status_date (дата изменения статуса): {order['status_date']}")
    print(f"  created_at: {order['created_at']}")
    print(f"  updated_at: {order['updated_at']}")
else:
    print("Заказ не найден")

conn.close()

