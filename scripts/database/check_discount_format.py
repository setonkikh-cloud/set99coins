#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка формата discount в базе данных"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

print("Проверяю формат discount в заказах:")
print("=" * 60)

# Получаем заказы со скидкой
cursor.execute('''
    SELECT id, discount, total_amount 
    FROM orders 
    WHERE discount IS NOT NULL AND discount != '' 
    LIMIT 10
''')

rows = cursor.fetchall()
print(f"Найдено заказов со скидкой: {len(rows)}\n")

for row in rows:
    discount_raw = row['discount']
    discount_type = type(discount_raw).__name__
    discount_repr = repr(discount_raw)
    print(f"Заказ ID {row['id']}:")
    print(f"  discount (raw): {discount_repr}")
    print(f"  discount (type): {discount_type}")
    print(f"  total_amount: {row['total_amount']}")
    
    # Проверяем парсинг
    try:
        discount_clean = str(discount_raw).replace('%', '').strip()
        if discount_clean:
            discount_percent = float(discount_clean)
            print(f"  Парсинг: '{discount_raw}' -> '{discount_clean}' -> {discount_percent}%")
        else:
            print(f"  Парсинг: пустая строка после очистки")
    except Exception as e:
        print(f"  Ошибка парсинга: {e}")
    print()

conn.close()


