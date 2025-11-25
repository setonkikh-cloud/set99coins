#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка статусов заказов"""

import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Все уникальные статусы
cursor.execute('SELECT DISTINCT status, COUNT(*) as cnt FROM orders GROUP BY status ORDER BY cnt DESC')
statuses = cursor.fetchall()

print("Статусы заказов в базе:")
for s in statuses:
    status_name = s[0] or 'NULL'
    print(f"  '{status_name}': {s[1]} заказов")

# Проверяем заказы с поставкой 000 по статусам
cursor.execute('''
    SELECT 
        o.status,
        COUNT(DISTINCT o.id) as orders_count,
        COUNT(oi.id) as items_count
    FROM orders o
    INNER JOIN order_items oi ON o.id = oi.order_id
    LEFT JOIN supplies s ON oi.supply_id = s.ROWID
    WHERE s.supply_number = "000" OR s.supply_number LIKE "000%"
    GROUP BY o.status
    ORDER BY orders_count DESC
''')
result = cursor.fetchall()

print("\nЗаказы с поставкой '000' по статусам:")
for r in result:
    status_name = r[0] or 'NULL'
    print(f"  '{status_name}': {r[1]} заказов, {r[2]} позиций")

conn.close()



