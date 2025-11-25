#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка распределения позиций с поставкой 000 по заказам Копит"""

import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Проверяем распределение позиций 000 по заказам Копит
cursor.execute('''
    SELECT 
        o.id as order_id,
        o.status,
        COUNT(oi.id) as items_count,
        SUM(oi.quantity) as total_quantity,
        SUM(oi.total_price) as total_amount
    FROM orders o
    INNER JOIN order_items oi ON o.id = oi.order_id
    LEFT JOIN supplies s ON oi.supply_id = s.ROWID
    WHERE o.status = "Копит" AND (s.supply_number = "000" OR s.supply_number LIKE "000%")
    GROUP BY o.id
    ORDER BY items_count DESC
''')
kopit_orders = cursor.fetchall()

print(f"Заказы 'Копит' с поставкой '000': {len(kopit_orders)}")
print("\nРаспределение позиций по заказам:")
total_items = 0
for order in kopit_orders:
    print(f"  Заказ ID={order[0]}: {order[2]} позиций, количество={order[3]}, сумма={order[4]}")
    total_items += order[2]

print(f"\nВсего позиций с '000' в заказах 'Копит': {total_items}")

# Теперь проверим ВСЕ заказы (не только Копит) с поставкой 000
cursor.execute('''
    SELECT 
        o.id as order_id,
        o.status,
        COUNT(oi.id) as items_count
    FROM orders o
    INNER JOIN order_items oi ON o.id = oi.order_id
    LEFT JOIN supplies s ON oi.supply_id = s.ROWID
    WHERE s.supply_number = "000" OR s.supply_number LIKE "000%"
    GROUP BY o.id
    ORDER BY items_count DESC
''')
all_000_orders = cursor.fetchall()

print(f"\nВСЕ заказы (любой статус) с поставкой '000': {len(all_000_orders)}")
print("\nПо статусам:")
status_dist = {}
for order in all_000_orders:
    status = order[1] or 'NULL'
    if status not in status_dist:
        status_dist[status] = {'orders': 0, 'items': 0}
    status_dist[status]['orders'] += 1
    status_dist[status]['items'] += order[2]

for status, data in sorted(status_dist.items()):
    print(f"  {status}: {data['orders']} заказов, {data['items']} позиций")

conn.close()



