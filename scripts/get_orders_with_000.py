#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Список заказов со статусом Получен и поставкой 000"""

import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

cursor.execute('''
    SELECT 
        o.id,
        o.item_number,
        o.status,
        o.contractor_id,
        c.login as contractor_name,
        s.supply_number,
        oi.quantity,
        oi.total_price
    FROM orders o
    INNER JOIN order_items oi ON o.id = oi.order_id
    LEFT JOIN supplies s ON oi.supply_id = s.ROWID
    LEFT JOIN contractors c ON o.contractor_id = c.id
    WHERE (s.supply_number = "000" OR s.supply_number LIKE "000%")
    AND o.status = "Получен"
    ORDER BY o.id
''')
orders = cursor.fetchall()

print(f"Найдено заказов: {len(orders)}")
print("\nСписок номеров заказов (item_number):")
for order in orders:
    item_num = order[1] or order[0]
    contractor = order[4] or f"ID={order[3]}"
    print(f"  Заказ #{item_num} (ID={order[0]}), контрагент: {contractor}, количество={order[6]}, сумма={order[7]}")

conn.close()



