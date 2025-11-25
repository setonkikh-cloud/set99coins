#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Найти заказы, где состав заказа состоит из единственной позиции
с поставкой "P"
"""

import sqlite3

DB_PATH = 'dataexpress_clean.db'

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Находим заказы, где:
# 1. Есть позиция с поставкой "P"
# 2. В этом заказе только одна позиция

# Сначала находим ID поставки "P"
cursor.execute("SELECT ROWID FROM supplies WHERE supply_number = 'P'")
supply_p = cursor.fetchone()

if not supply_p:
    print("Поставка 'P' не найдена в базе!")
    exit(1)

supply_p_id = supply_p[0]
print(f"Найдена поставка 'P' с ID: {supply_p_id}\n")

# Находим все заказы, где есть позиция с поставкой P
cursor.execute("""
    SELECT DISTINCT order_id 
    FROM order_items 
    WHERE supply_id = ?
""", (supply_p_id,))

order_ids = [row[0] for row in cursor.fetchall()]
print(f"Найдено заказов с поставкой 'P': {len(order_ids)}\n")

# Теперь проверяем каждый заказ - есть ли в нем только одна позиция
single_item_orders = []

for order_id in order_ids:
    # Считаем количество позиций в заказе
    cursor.execute("""
        SELECT COUNT(*) 
        FROM order_items 
        WHERE order_id = ?
    """, (order_id,))
    
    item_count = cursor.fetchone()[0]
    
    if item_count == 1:
        # Получаем детали заказа
        cursor.execute("""
            SELECT o.id, o.contractor_id, o.item_number, o.total_amount, o.created_at, o.status, o.payment_status,
                   c.login, c.full_name
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.id
            WHERE o.id = ?
        """, (order_id,))
        
        order = cursor.fetchone()
        
        # Получаем детали позиции
        cursor.execute("""
            SELECT coin_description, quantity, unit_price, total_price, supply_id
            FROM order_items
            WHERE order_id = ?
        """, (order_id,))
        
        item = cursor.fetchone()
        
        single_item_orders.append({
            'order_id': order[0],
            'contractor_id': order[1],
            'contractor_login': order[7],
            'contractor_name': order[8],
            'item_number': order[2],
            'total_amount': order[3],
            'created_at': order[4],
            'status': order[5],
            'payment_status': order[6],
            'coin_description': item[0],
            'quantity': item[1],
            'unit_price': item[2],
            'total_price': item[3]
        })

print("=" * 100)
print("ЗАКАЗЫ С ЕДИНСТВЕННОЙ ПОЗИЦИЕЙ ОТ ПОСТАВКИ 'P'")
print("=" * 100)
print(f"Найдено таких заказов: {len(single_item_orders)}\n")

if single_item_orders:
    print(f"{'ID заказа':<10} {'Покупатель':<30} {'Сделка':<10} {'Сумма':<12} {'Дата':<12} {'Статус':<15} {'Оплата':<15}")
    print("-" * 100)
    
    for order in single_item_orders:
        contractor_name = (order['contractor_login'] or order['contractor_name'] or '—')[:30]
        item_num = str(order['item_number'] or '—')[:10]
        total = str(order['total_amount'] or 0)[:12]
        date = str(order['created_at'] or '—')[:12]
        status = str(order['status'] or '—')[:15]
        payment = str(order['payment_status'] or '—')[:15]
        print(f"{order['order_id']:<10} {contractor_name:<30} {item_num:<10} {total:<12} {date:<12} {status:<15} {payment:<15}")
    
    # Сохраняем в файл
    with open('orders_with_single_P_supply.txt', 'w', encoding='utf-8') as f:
        f.write("ЗАКАЗЫ С ЕДИНСТВЕННОЙ ПОЗИЦИЕЙ ОТ ПОСТАВКИ 'P'\n")
        f.write("=" * 100 + "\n")
        f.write(f"Найдено таких заказов: {len(single_item_orders)}\n\n")
        f.write(f"{'ID заказа':<10} {'Покупатель':<30} {'Сделка':<10} {'Сумма':<12} {'Дата':<12} {'Статус':<15} {'Оплата':<15}\n")
        f.write("-" * 100 + "\n")
        for order in single_item_orders:
            f.write(f"{order['order_id']:<10} {order['contractor_login'] or order['contractor_name'] or '—':<30} {order['item_number'] or '—':<10} {order['total_amount'] or 0:<12} {order['created_at'] or '—':<12} {order['status'] or '—':<15} {order['payment_status'] or '—':<15}\n")
    
    print(f"\nСписок сохранен в файл: orders_with_single_P_supply.txt")
else:
    print("Таких заказов не найдено")

conn.close()

