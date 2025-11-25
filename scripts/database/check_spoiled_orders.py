#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка испорченных заказов"""

import sqlite3
from datetime import datetime

conn = sqlite3.connect('dataexpress_clean.db')
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Проверяем заказы 40408, 40407, 40406
order_ids = [40408, 40407, 40406]

for order_id in order_ids:
    print(f"\n{'='*60}")
    print(f"ЗАКАЗ №{order_id}")
    print(f"{'='*60}")
    
    # Получаем данные заказа
    cursor.execute('''
        SELECT 
            o.*,
            c.login as contractor_name,
            c.full_name as contractor_full_name,
            c.id as contractor_id
        FROM orders o
        LEFT JOIN contractors c ON o.contractor_id = c.id
        WHERE o.id = ?
    ''', (order_id,))
    
    order = cursor.fetchone()
    
    if not order:
        print(f"Заказ {order_id} НЕ НАЙДЕН в БД!")
        continue
    
    print(f"ID: {order['id']}")
    print(f"Контрагент ID: {order['contractor_id']}")
    print(f"Контрагент login: {order['contractor_name']}")
    print(f"Контрагент full_name: {order['contractor_full_name']}")
    print(f"№ сделки: {order['item_number']}")
    print(f"ID сделки: {order['ucoin_order_id']}")
    print(f"Количество: {order['quantity']}")
    print(f"Стоимость монет: {order['coin_value']}")
    print(f"Стоимость доставки: {order['delivery_cost']}")
    print(f"Скидка: {order['discount']}")
    print(f"Итого: {order['total_amount']}")
    print(f"Статус: {order['status']}")
    print(f"Оплата: {order['payment_status']}")
    print(f"Создан: {order['created_at']}")
    print(f"Обновлен: {order['updated_at']}")
    
    # Проверяем состав заказа
    cursor.execute('''
        SELECT 
            oi.id,
            oi.quantity,
            oi.total_price,
            oi.supply_id,
            s.supply_number
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        WHERE oi.order_id = ?
    ''', (order_id,))
    
    items = cursor.fetchall()
    print(f"\nСостав заказа ({len(items)} позиций):")
    if items:
        total_items = 0
        total_price = 0
        for item in items:
            supply_display = item['supply_number'] if item['supply_number'] else f"ID {item['supply_id']}"
            print(f"  - Позиция ID {item['id']}: количество={item['quantity']}, сумма={item['total_price']}, поставка={supply_display}")
            total_items += item['quantity'] or 0
            total_price += item['total_price'] or 0
        print(f"  ИТОГО по позициям: количество={total_items}, сумма={total_price}")
    else:
        print("  НЕТ ПОЗИЦИЙ!")
    
    # Проверяем, когда был изменен
    if order['updated_at']:
        try:
            updated = datetime.fromisoformat(order['updated_at'].replace('Z', '+00:00'))
            created = datetime.fromisoformat(order['created_at'].replace('Z', '+00:00'))
            print(f"\nВремя создания: {created}")
            print(f"Время обновления: {updated}")
            if updated > created:
                print(f"Разница: {(updated - created).total_seconds()} секунд")
        except:
            pass

conn.close()

print(f"\n{'='*60}")
print("ПРОВЕРКА ЗАВЕРШЕНА")
print(f"{'='*60}")

