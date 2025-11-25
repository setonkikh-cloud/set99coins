#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка поставок 000 и заказов Копит"""

import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Проверяем структуру таблицы supplies
cursor.execute("PRAGMA table_info(supplies)")
cols = cursor.fetchall()
print("Структура таблицы supplies:")
for col in cols:
    print(f"  {col[1]} - {col[2]}")

# Ищем поставки с "000"
cursor.execute('SELECT ROWID, supply_number FROM supplies WHERE supply_number = "000" OR supply_number LIKE "000%" LIMIT 10')
supplies = cursor.fetchall()
print(f"\nПоставки с '000': {len(supplies)}")
for s in supplies:
    print(f"  ROWID={s[0]}, supply_number={s[1]}")

# Проверяем заказы Копит
cursor.execute('SELECT COUNT(*) as cnt FROM orders WHERE status = "Копит"')
result = cursor.fetchone()
print(f"\nЗаказов со статусом 'Копит': {result[0] if result else 0}")

# Проверяем позиции с поставкой 000
cursor.execute('''
    SELECT COUNT(*) as cnt 
    FROM order_items oi 
    INNER JOIN supplies s ON oi.supply_id = s.ROWID 
    WHERE s.supply_number = "000" OR s.supply_number LIKE "000%"
''')
result2 = cursor.fetchone()
print(f"Позиций заказов с поставкой '000': {result2[0] if result2 else 0}")

# Примеры заказов Копит с поставкой 000
cursor.execute('''
    SELECT o.id, o.status, oi.supply_id, s.supply_number, oi.quantity, oi.total_price
    FROM orders o
    INNER JOIN order_items oi ON o.id = oi.order_id
    LEFT JOIN supplies s ON oi.supply_id = s.ROWID
    WHERE o.status = "Копит" AND (s.supply_number = "000" OR s.supply_number LIKE "000%")
    LIMIT 5
''')
examples = cursor.fetchall()
print(f"\nПримеры заказов 'Копит' с поставкой '000': {len(examples)}")
for ex in examples:
    print(f"  Заказ ID={ex[0]}, поставка={ex[3]}, количество={ex[4]}, сумма={ex[5]}")

conn.close()



