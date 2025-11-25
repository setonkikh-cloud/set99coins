#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка расчета owed_amount для заказов"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Проверяем конкретные заказы
order_ids = [40446, 40504, 40506]

print("=" * 120)
print("Проверка расчета owed_amount для заказов")
print("=" * 120)

for order_id in order_ids:
    cursor.execute('''
        SELECT o.id, o.coin_value, o.discount, o.delivery_cost, o.total_amount, o.owed_amount, o.payment_status,
               COALESCE(SUM(oi.total_price), 0) as items_total
        FROM orders o
        LEFT JOIN order_items oi ON o.id = oi.order_id
        WHERE o.id = ?
        GROUP BY o.id
    ''', (order_id,))
    
    order = cursor.fetchone()
    if not order:
        print(f"\nЗаказ {order_id}: НЕ НАЙДЕН")
        continue
    
    coin_value = float(order['coin_value'] or 0)
    discount_str = order['discount'] or ''
    delivery_cost = float(order['delivery_cost'] or 0)
    total_amount = float(order['total_amount'] or 0)
    owed_amount = float(order['owed_amount'] or 0)
    payment_status = order['payment_status'] or ''
    items_total = float(order['items_total'] or 0)
    
    # Применяем скидку
    discounted_coin_value = coin_value
    discount_percent = 0
    if discount_str:
        try:
            discount_percent = float(discount_str.replace('%', '').strip())
            if discount_percent > 0:
                discounted_coin_value = coin_value * (1 - discount_percent / 100)
        except:
            pass
    
    # Правильный расчет: стоимость монет со скидкой + доставка (если нет скидки)
    # Если статус "Полностью оплачен", owed_amount должен быть 0
    if payment_status == 'Полностью':
        correct_owed_amount = 0.0
    else:
        final_delivery_cost = 0
        if discount_percent == 0:
            final_delivery_cost = delivery_cost
        
        correct_owed_amount = discounted_coin_value + final_delivery_cost
    
    print(f"\nЗаказ {order_id}:")
    print(f"  coin_value: {coin_value}")
    print(f"  items_total (сумма позиций): {items_total}")
    print(f"  discount: {discount_str} ({discount_percent}%)")
    print(f"  delivery_cost: {delivery_cost}")
    print(f"  total_amount (в БД): {total_amount}")
    print(f"  owed_amount (в БД): {owed_amount}")
    print(f"  payment_status: {payment_status}")
    print(f"  ---")
    print(f"  discounted_coin_value: {discounted_coin_value:.2f}")
    print(f"  final_delivery_cost: {final_delivery_cost}")
    print(f"  ПРАВИЛЬНЫЙ owed_amount: {correct_owed_amount:.2f}")
    print(f"  РАЗНИЦА: {abs(owed_amount - correct_owed_amount):.2f}")
    
    if abs(owed_amount - correct_owed_amount) > 0.01:
        print(f"  !!! ОШИБКА: owed_amount не соответствует правильному расчету!")

conn.close()

