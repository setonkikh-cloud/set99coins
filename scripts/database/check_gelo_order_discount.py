#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Ищем заказ Gelo №18 с поставкой V3
cursor.execute('''
    SELECT 
        o.id, 
        o.item_number, 
        c.login, 
        o.discount, 
        o.coin_value, 
        o.total_amount,
        o.delivery_cost,
        c.discount_enabled,
        c.discount_amount,
        c.discount_percent
    FROM orders o 
    JOIN order_items oi ON o.id = oi.order_id 
    JOIN contractors c ON o.contractor_id = c.id 
    WHERE oi.supply_id = 435 
      AND c.login = "Gelo" 
      AND o.item_number = "18"
''')

order = cursor.fetchone()

if order:
    print("="*80)
    print("ЗАКАЗ Gelo №18")
    print("="*80)
    print(f'ID заказа: {order[0]}')
    print(f'Номер сделки: {order[1]}')
    print(f'Покупатель: {order[2]}')
    print(f'Скидка в заказе: {order[3]}')
    print(f'coin_value: {order[4]:.2f} руб.')
    print(f'total_amount: {order[5]:.2f} руб.')
    print(f'delivery_cost: {order[6]:.2f} руб.')
    print(f'Скидка контрагента включена: {bool(order[7])}')
    discount_amount = float(order[8]) if order[8] else 0
    discount_percent_contractor = float(order[9]) if order[9] else 0
    print(f'Порог скидки контрагента: {discount_amount:.2f} руб.')
    print(f'Процент скидки контрагента: {discount_percent_contractor}%')
    
    # Проверяем order_items для этой поставки
    print("\n" + "="*80)
    print("ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
    print("="*80)
    
    cursor.execute('''
        SELECT SUM(total_price), SUM(quantity)
        FROM order_items
        WHERE order_id = ? AND supply_id = 435
    ''', (order[0],))
    
    items = cursor.fetchone()
    items_total = items[0]
    items_qty = items[1]
    
    print(f'Сумма order_items для поставки V3: {items_total:.2f} руб.')
    print(f'Количество монет: {items_qty}')
    
    # Проверяем общую сумму всех order_items заказа
    cursor.execute('''
        SELECT COALESCE(SUM(total_price), 0)
        FROM order_items
        WHERE order_id = ?
    ''', (order[0],))
    
    all_items = cursor.fetchone()
    coin_value_from_items = all_items[0]
    
    print(f'\nОбщая сумма всех order_items заказа: {coin_value_from_items:.2f} руб.')
    print(f'coin_value в заказе: {order[4]:.2f} руб.')
    
    # Рассчитываем скидку
    print("\n" + "="*80)
    print("РАСЧЕТ СКИДКИ")
    print("="*80)
    
    discount_percent = 0
    discount_str = order[3] or ''
    
    if discount_str and str(discount_str).strip():
        try:
            discount_clean = str(discount_str).replace('%', '').strip()
            if discount_clean:
                discount_percent = float(discount_clean)
                print(f'Скидка из заказа: {discount_percent}%')
        except:
            pass
    
    # Если скидки нет в заказе, проверяем персональные настройки контрагента
    if discount_percent == 0 and order[7]:
        if order[4] >= discount_amount and discount_percent_contractor > 0:
            discount_percent = discount_percent_contractor
            print(f'Скидка из настроек контрагента: {discount_percent}%')
    
    if discount_percent > 0:
        # Применяем скидку пропорционально
        coin_value = order[4] if order[4] > 0 else coin_value_from_items
        proportion = items_total / coin_value if coin_value > 0 else 0
        discounted_coin_value = coin_value * (1 - discount_percent / 100)
        discounted_items_total = discounted_coin_value * proportion
        
        print(f'\nРасчет:')
        print(f'  coin_value: {coin_value:.2f} руб.')
        print(f'  items_total для V3: {items_total:.2f} руб.')
        print(f'  proportion (доля V3): {proportion:.4f}')
        print(f'  discounted_coin_value: {discounted_coin_value:.2f} руб.')
        print(f'  discounted_items_total (с учетом скидки): {discounted_items_total:.2f} руб.')
        print(f'\nОжидаемая сумма (из старой базы): 1243.41 руб.')
        print(f'Разница: {abs(discounted_items_total - 1243.41):.2f} руб.')
    else:
        print('\nСкидка не применена (не найдена или не настроена)')
        print(f'Сумма без скидки: {items_total:.2f} руб.')

conn.close()


import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Ищем заказ Gelo №18 с поставкой V3
cursor.execute('''
    SELECT 
        o.id, 
        o.item_number, 
        c.login, 
        o.discount, 
        o.coin_value, 
        o.total_amount,
        o.delivery_cost,
        c.discount_enabled,
        c.discount_amount,
        c.discount_percent
    FROM orders o 
    JOIN order_items oi ON o.id = oi.order_id 
    JOIN contractors c ON o.contractor_id = c.id 
    WHERE oi.supply_id = 435 
      AND c.login = "Gelo" 
      AND o.item_number = "18"
''')

order = cursor.fetchone()

if order:
    print("="*80)
    print("ЗАКАЗ Gelo №18")
    print("="*80)
    print(f'ID заказа: {order[0]}')
    print(f'Номер сделки: {order[1]}')
    print(f'Покупатель: {order[2]}')
    print(f'Скидка в заказе: {order[3]}')
    print(f'coin_value: {order[4]:.2f} руб.')
    print(f'total_amount: {order[5]:.2f} руб.')
    print(f'delivery_cost: {order[6]:.2f} руб.')
    print(f'Скидка контрагента включена: {bool(order[7])}')
    discount_amount = float(order[8]) if order[8] else 0
    discount_percent_contractor = float(order[9]) if order[9] else 0
    print(f'Порог скидки контрагента: {discount_amount:.2f} руб.')
    print(f'Процент скидки контрагента: {discount_percent_contractor}%')
    
    # Проверяем order_items для этой поставки
    print("\n" + "="*80)
    print("ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
    print("="*80)
    
    cursor.execute('''
        SELECT SUM(total_price), SUM(quantity)
        FROM order_items
        WHERE order_id = ? AND supply_id = 435
    ''', (order[0],))
    
    items = cursor.fetchone()
    items_total = items[0]
    items_qty = items[1]
    
    print(f'Сумма order_items для поставки V3: {items_total:.2f} руб.')
    print(f'Количество монет: {items_qty}')
    
    # Проверяем общую сумму всех order_items заказа
    cursor.execute('''
        SELECT COALESCE(SUM(total_price), 0)
        FROM order_items
        WHERE order_id = ?
    ''', (order[0],))
    
    all_items = cursor.fetchone()
    coin_value_from_items = all_items[0]
    
    print(f'\nОбщая сумма всех order_items заказа: {coin_value_from_items:.2f} руб.')
    print(f'coin_value в заказе: {order[4]:.2f} руб.')
    
    # Рассчитываем скидку
    print("\n" + "="*80)
    print("РАСЧЕТ СКИДКИ")
    print("="*80)
    
    discount_percent = 0
    discount_str = order[3] or ''
    
    if discount_str and str(discount_str).strip():
        try:
            discount_clean = str(discount_str).replace('%', '').strip()
            if discount_clean:
                discount_percent = float(discount_clean)
                print(f'Скидка из заказа: {discount_percent}%')
        except:
            pass
    
    # Если скидки нет в заказе, проверяем персональные настройки контрагента
    if discount_percent == 0 and order[7]:
        if order[4] >= discount_amount and discount_percent_contractor > 0:
            discount_percent = discount_percent_contractor
            print(f'Скидка из настроек контрагента: {discount_percent}%')
    
    if discount_percent > 0:
        # Применяем скидку пропорционально
        coin_value = order[4] if order[4] > 0 else coin_value_from_items
        proportion = items_total / coin_value if coin_value > 0 else 0
        discounted_coin_value = coin_value * (1 - discount_percent / 100)
        discounted_items_total = discounted_coin_value * proportion
        
        print(f'\nРасчет:')
        print(f'  coin_value: {coin_value:.2f} руб.')
        print(f'  items_total для V3: {items_total:.2f} руб.')
        print(f'  proportion (доля V3): {proportion:.4f}')
        print(f'  discounted_coin_value: {discounted_coin_value:.2f} руб.')
        print(f'  discounted_items_total (с учетом скидки): {discounted_items_total:.2f} руб.')
        print(f'\nОжидаемая сумма (из старой базы): 1243.41 руб.')
        print(f'Разница: {abs(discounted_items_total - 1243.41):.2f} руб.')
    else:
        print('\nСкидка не применена (не найдена или не настроена)')
        print(f'Сумма без скидки: {items_total:.2f} руб.')

conn.close()

