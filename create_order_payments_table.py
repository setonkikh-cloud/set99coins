#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Создание таблицы для платежей по заказам"""

import sqlite3
from config import DATABASE

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Создаем таблицу для платежей по заказам
cursor.execute('''
    CREATE TABLE IF NOT EXISTS order_payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        payment_amount REAL NOT NULL,
        payment_date TEXT NOT NULL,
        payment_method TEXT,
        notes TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE
    )
''')

# Создаем индекс для быстрого поиска платежей по заказу
cursor.execute('''
    CREATE INDEX IF NOT EXISTS idx_order_payments_order_id 
    ON order_payments(order_id)
''')

conn.commit()
conn.close()

print("Таблица order_payments создана успешно!")


