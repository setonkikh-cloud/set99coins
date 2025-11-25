#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_order_commissions():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    order_id = 40348
    
    # Получаем информацию о заказе
    cursor.execute('''
        SELECT id, order_number, payment_status, coin_value, delivery_cost
        FROM orders
        WHERE id = ?
    ''', (order_id,))
    order = cursor.fetchone()
    
    if not order:
        print(f"Заказ {order_id} не найден!")
        return
    
    print("=" * 70)
    print(f"ЗАКАЗ №{order['order_number']} (ID: {order_id})")
    print("=" * 70)
    print(f"Текущий статус оплаты: {order['payment_status']}")
    print(f"Стоимость монет: {order['coin_value']} руб.")
    print(f"Доставка: {order['delivery_cost']} руб.")
    print()
    
    # Получаем все позиции заказа с информацией о поставках
    cursor.execute('''
        SELECT 
            oi.ROWID as item_id,
            oi.quantity,
            oi.total_price,
            s.ROWID as supply_id,
            s.supply_number,
            s.is_commission,
            s.commission_percent,
            s.supplier_id,
            c.login as supplier_name
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        LEFT JOIN contractors c ON s.supplier_id = c.ROWID
        WHERE oi.order_id = ?
        ORDER BY s.supply_number
    ''', (order_id,))
    
    items = cursor.fetchall()
    
    if not items:
        print("В заказе нет позиций!")
        return
    
    print("ПОЗИЦИИ В ЗАКАЗЕ:")
    print("-" * 70)
    
    total_commission = 0.0
    commission_by_supplier = {}
    
    for item in items:
        supply_num = item['supply_number'] or 'Без номера'
        quantity = item['quantity'] or 0
        total_price = float(item['total_price']) if item['total_price'] else 0.0
        is_commission = bool(item['is_commission'])
        commission_percent = float(item['commission_percent']) if item['commission_percent'] else 0.0
        supplier_name = item['supplier_name'] or 'Неизвестно'
        supplier_id = item['supplier_id']
        
        print(f"Поставка: {supply_num}")
        print(f"  Количество: {quantity} монет")
        print(f"  Сумма: {total_price} руб.")
        print(f"  Поставщик: {supplier_name} (ID: {supplier_id})")
        
        if is_commission and commission_percent > 0:
            # Рассчитываем комиссионные
            commission_amount = (total_price * commission_percent) / 100.0
            total_commission += commission_amount
            
            if supplier_id not in commission_by_supplier:
                commission_by_supplier[supplier_id] = {
                    'name': supplier_name,
                    'total': 0.0,
                    'supplies': []
                }
            
            commission_by_supplier[supplier_id]['total'] += commission_amount
            commission_by_supplier[supplier_id]['supplies'].append({
                'supply_number': supply_num,
                'amount': commission_amount
            })
            
            print(f"  КОМИССИЯ: {commission_percent}% = {commission_amount:.2f} руб.")
        else:
            print(f"  Комиссия: нет (обычная поставка)")
        
        print()
    
    print("=" * 70)
    print("ИТОГО ПО КОМИССИОННЫМ:")
    print("=" * 70)
    
    if commission_by_supplier:
        for supplier_id, data in commission_by_supplier.items():
            print(f"\n{data['name']} (ID: {supplier_id}):")
            for supply_info in data['supplies']:
                print(f"  Поставка {supply_info['supply_number']}: {supply_info['amount']:.2f} руб.")
            print(f"  ВСЕГО: {data['total']:.2f} руб.")
        
        print(f"\n{'=' * 70}")
        print(f"ОБЩАЯ СУММА КОМИССИОННЫХ: {total_commission:.2f} руб.")
        print("=" * 70)
    else:
        print("В заказе нет комиссионных поставок!")
    
    # Проверяем текущее состояние выплат
    print("\n" + "=" * 70)
    print("ТЕКУЩЕЕ СОСТОЯНИЕ ВЫПЛАТ:")
    print("=" * 70)
    
    for supplier_id in commission_by_supplier.keys():
        cursor.execute('''
            SELECT 
                COALESCE(SUM(sum_payment), 0) as total_paid
            FROM supplier_payments
            WHERE supplier_id = ?
        ''', (supplier_id,))
        paid_row = cursor.fetchone()
        total_paid = float(paid_row[0]) if paid_row and paid_row[0] else 0.0
        
        supplier_name = commission_by_supplier[supplier_id]['name']
        expected_commission = commission_by_supplier[supplier_id]['total']
        
        print(f"{supplier_name}: выплачено {total_paid:.2f} руб.")
        print(f"  После оплаты заказа должно стать: {total_paid + expected_commission:.2f} руб.")
        print()
    
    conn.close()
    
    print("\n" + "=" * 70)
    print("ЗАПОМНИТЕ ЭТИ СУММЫ ДЛЯ ПРОВЕРКИ ПОСЛЕ ИЗМЕНЕНИЯ СТАТУСА!")
    print("=" * 70)

if __name__ == '__main__':
    check_order_commissions()

