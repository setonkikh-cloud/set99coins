#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка заказа 40378 - почему сумма отличается"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

print("=" * 80)
print("ПРОВЕРКА ЗАКАЗА 40378")
print("=" * 80)

# Получаем данные заказа
cursor.execute('''
    SELECT 
        id,
        coin_value,
        delivery_cost,
        discount,
        total_amount,
        quantity
    FROM orders
    WHERE id = 40378
''')
order = cursor.fetchone()

if order:
    print("\nДанные заказа из таблицы orders:")
    print(f"  ID: {order['id']}")
    print(f"  coin_value: {order['coin_value']} R")
    print(f"  delivery_cost: {order['delivery_cost']} R")
    print(f"  discount: {order['discount']}")
    print(f"  total_amount (в БД): {order['total_amount']} R")
    print(f"  quantity: {order['quantity']}")
    
    # Рассчитываем сумму из order_items
    cursor.execute('''
        SELECT 
            COALESCE(SUM(total_price), 0) as items_total,
            COALESCE(SUM(quantity), 0) as items_quantity
        FROM order_items
        WHERE order_id = 40378
    ''')
    items = cursor.fetchone()
    
    print("\nСумма из order_items:")
    print(f"  items_total: {items['items_total']} R")
    print(f"  items_quantity: {items['items_quantity']}")
    
    # Рассчитываем с учетом скидки
    coin_value = float(order['coin_value']) if order['coin_value'] else 0.0
    delivery_cost = float(order['delivery_cost']) if order['delivery_cost'] else 0.0
    discount_str = order['discount'] or ''
    
    discount_percent = 0
    if discount_str and discount_str.strip():
        try:
            discount_percent = float(discount_str.replace('%', '').strip())
        except:
            pass
    
    discounted_coin_value = coin_value * (1 - discount_percent / 100) if discount_percent > 0 else coin_value
    calculated_total = discounted_coin_value + delivery_cost
    
    print("\nРасчет суммы:")
    print(f"  coin_value: {coin_value} R")
    print(f"  discount: {discount_percent}%")
    print(f"  discounted_coin_value: {discounted_coin_value} R")
    print(f"  delivery_cost: {delivery_cost} R")
    print(f"  calculated_total: {calculated_total} R")
    
    print("\n" + "=" * 80)
    print("СРАВНЕНИЕ:")
    print(f"  total_amount в БД: {order['total_amount']} R")
    print(f"  Рассчитанная сумма: {calculated_total} R")
    print(f"  Сумма из order_items: {items['items_total']} R")
    print("=" * 80)
    
    # Проверяем все позиции заказа
    cursor.execute('''
        SELECT 
            oi.id,
            oi.supply_id,
            s.supply_number,
            oi.quantity,
            oi.total_price
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        WHERE oi.order_id = 40378
        ORDER BY oi.id
    ''')
    items_list = cursor.fetchall()
    
    print("\nПозиции заказа:")
    for item in items_list:
        print(f"  ID: {item['id']}, Поставка: {item['supply_number'] or 'N/A'}, "
              f"Количество: {item['quantity']}, Сумма: {item['total_price']} R")
    
    print("\n" + "=" * 80)
    print("ВЫВОД:")
    print("  В БД хранится coin_value = 476 R, но сумма из order_items = 238 R")
    print("  Нужно обновить coin_value и total_amount в БД на 238 R")
    print("=" * 80)
    
    # Предлагаем исправить
    response = input("\nИсправить заказ? (yes/no): ").strip().lower()
    if response == 'yes':
        new_coin_value = items['items_total']
        new_total_amount = new_coin_value + delivery_cost
        
        cursor.execute('''
            UPDATE orders
            SET coin_value = ?,
                total_amount = ?
            WHERE id = 40378
        ''', (new_coin_value, new_total_amount))
        
        conn.commit()
        print(f"\nЗаказ обновлен:")
        print(f"  coin_value: {new_coin_value} R")
        print(f"  total_amount: {new_total_amount} R")
    else:
        print("\nОбновление отменено")
else:
    print("Заказ 40378 не найден!")

conn.close()

