#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_payments_to_suppliers():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    order_id = 40348
    
    print("=" * 80)
    print("РАСЧЕТ СУММ К ВЫПЛАТЕ ПОСТАВЩИКАМ ДЛЯ ЗАКАЗА 40348")
    print("=" * 80)
    print()
    
    # Получаем только комиссионные позиции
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
          AND s.is_commission = 1
          AND s.commission_percent > 0
        ORDER BY s.supply_number
    ''', (order_id,))
    
    items = cursor.fetchall()
    
    if not items:
        print("В заказе нет комиссионных поставок!")
        return
    
    payments_by_supplier = {}
    
    print("КОМИССИОННЫЕ ПОСТАВКИ В ЗАКАЗЕ:")
    print("-" * 80)
    print()
    
    for i, item in enumerate(items, 1):
        supply_num = item['supply_number'] or 'Без номера'
        quantity = item['quantity'] or 0
        total_price = float(item['total_price']) if item['total_price'] else 0.0
        commission_percent = float(item['commission_percent']) if item['commission_percent'] else 0.0
        supplier_name = item['supplier_name'] or 'Неизвестно'
        supplier_id = item['supplier_id']
        
        # Расчет комиссии (что получает пользователь)
        commission_amount = (total_price * commission_percent) / 100.0
        
        # Расчет суммы к выплате поставщику
        payment_to_supplier = total_price - commission_amount
        
        if supplier_id not in payments_by_supplier:
            payments_by_supplier[supplier_id] = {
                'name': supplier_name,
                'total_payment': 0.0,
                'supplies': []
            }
        
        payments_by_supplier[supplier_id]['total_payment'] += payment_to_supplier
        payments_by_supplier[supplier_id]['supplies'].append({
            'supply_number': supply_num,
            'total_price': total_price,
            'commission': commission_amount,
            'payment': payment_to_supplier
        })
        
        print(f"{i}. Поставка: {supply_num}")
        print(f"   Поставщик: {supplier_name} (ID: {supplier_id})")
        print(f"   Количество монет: {quantity} шт.")
        print(f"   Сумма продажи: {total_price} руб.")
        print(f"   Процент комиссии: {commission_percent}%")
        print()
        print(f"   РАСЧЕТ:")
        print(f"   Комиссия (ваша) = {total_price} * {commission_percent} / 100 = {commission_amount:.2f} руб.")
        print(f"   К выплате поставщику = {total_price} - {commission_amount:.2f} = {payment_to_supplier:.2f} руб.")
        print()
        print("-" * 80)
        print()
    
    print("=" * 80)
    print("ИТОГО К ВЫПЛАТЕ ПОСТАВЩИКАМ:")
    print("=" * 80)
    print()
    
    total_payment_all = 0.0
    
    for supplier_id, data in payments_by_supplier.items():
        print(f"{data['name']} (ID: {supplier_id}):")
        for supply_info in data['supplies']:
            print(f"  Поставка {supply_info['supply_number']}:")
            print(f"    Продажа: {supply_info['total_price']:.2f} руб.")
            print(f"    Комиссия: {supply_info['commission']:.2f} руб.")
            print(f"    К выплате: {supply_info['payment']:.2f} руб.")
        print(f"  ВСЕГО К ВЫПЛАТЕ: {data['total_payment']:.2f} руб.")
        print()
        total_payment_all += data['total_payment']
    
    print("=" * 80)
    print(f"ОБЩАЯ СУММА К ВЫПЛАТЕ ВСЕМ ПОСТАВЩИКАМ: {total_payment_all:.2f} руб.")
    print("=" * 80)
    print()
    
    # Проверяем текущее состояние выплат
    print("=" * 80)
    print("ТЕКУЩЕЕ СОСТОЯНИЕ ВЫПЛАТ:")
    print("=" * 80)
    print()
    
    for supplier_id in payments_by_supplier.keys():
        cursor.execute('''
            SELECT 
                COALESCE(SUM(sum_payment), 0) as total_paid
            FROM supplier_payments
            WHERE supplier_id = ?
        ''', (supplier_id,))
        paid_row = cursor.fetchone()
        total_paid = float(paid_row[0]) if paid_row and paid_row[0] else 0.0
        
        supplier_name = payments_by_supplier[supplier_id]['name']
        expected_payment = payments_by_supplier[supplier_id]['total_payment']
        
        print(f"{supplier_name} (ID: {supplier_id}):")
        print(f"  Сейчас выплачено: {total_paid:.2f} руб.")
        print(f"  После оплаты заказа должно стать: {total_paid + expected_payment:.2f} руб.")
        print()
    
    conn.close()
    
    print("=" * 80)
    print("ЗАПОМНИТЕ ЭТИ СУММЫ ДЛЯ ПРОВЕРКИ ПОСЛЕ ИЗМЕНЕНИЯ СТАТУСА!")
    print("=" * 80)

if __name__ == '__main__':
    check_payments_to_suppliers()


