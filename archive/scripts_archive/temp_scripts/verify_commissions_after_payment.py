#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def verify_commissions():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ПРОВЕРКА КОМИССИОННЫХ ПОСЛЕ ОПЛАТЫ ЗАКАЗА 40348")
    print("=" * 80)
    print()
    
    # Проверяем статус заказа 40348
    cursor.execute('SELECT id, payment_status FROM orders WHERE id = 40348')
    order = cursor.fetchone()
    if order:
        print(f"Заказ 40348: статус оплаты = {order['payment_status']}")
        print()
    
    # Ожидаемые значения
    expected_voucher1000_before = 692296.00
    expected_voucher1000_after = 692567.50
    expected_voucher_before = 83814.04
    expected_voucher_after = 83880.54
    
    # Проверяем текущее состояние выплат
    print("ТЕКУЩЕЕ СОСТОЯНИЕ ВЫПЛАТ:")
    print("-" * 80)
    
    # Ваучер 1000 (ID: 5201)
    cursor.execute('''
        SELECT 
            COALESCE(SUM(sum_payment), 0) as total_paid
        FROM supplier_payments
        WHERE supplier_id = 5201
    ''')
    paid_row = cursor.fetchone()
    voucher1000_paid = float(paid_row[0]) if paid_row and paid_row[0] else 0.0
    
    # Ваучер (ID: 4583)
    cursor.execute('''
        SELECT 
            COALESCE(SUM(sum_payment), 0) as total_paid
        FROM supplier_payments
        WHERE supplier_id = 4583
    ''')
    paid_row = cursor.fetchone()
    voucher_paid = float(paid_row[0]) if paid_row and paid_row[0] else 0.0
    
    print(f"Ваучер 1000 (ID: 5201):")
    print(f"  Ожидалось до оплаты: {expected_voucher1000_before:.2f} руб.")
    print(f"  Ожидалось после оплаты: {expected_voucher1000_after:.2f} руб.")
    print(f"  Реально выплачено: {voucher1000_paid:.2f} руб.")
    if abs(voucher1000_paid - expected_voucher1000_after) < 0.01:
        print(f"  [OK] Совпадает!")
    else:
        diff = voucher1000_paid - expected_voucher1000_before
        print(f"  [X] Не совпадает! Разница: {diff:.2f} руб.")
    print()
    
    print(f"Ваучер (ID: 4583):")
    print(f"  Ожидалось до оплаты: {expected_voucher_before:.2f} руб.")
    print(f"  Ожидалось после оплаты: {expected_voucher_after:.2f} руб.")
    print(f"  Реально выплачено: {voucher_paid:.2f} руб.")
    if abs(voucher_paid - expected_voucher_after) < 0.01:
        print(f"  [OK] Совпадает!")
    else:
        diff = voucher_paid - expected_voucher_before
        print(f"  [X] Не совпадает! Разница: {diff:.2f} руб.")
    print()
    
    # Проверяем, что система правильно считает суммы к выплате
    print("=" * 80)
    print("ПРОВЕРКА РАСЧЕТА СИСТЕМЫ:")
    print("=" * 80)
    print()
    
    # Ваучер 1000
    cursor.execute('''
        SELECT COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0) as to_pay_commissioner
        FROM order_items oi
        INNER JOIN supplies s ON oi.supply_id = s.ROWID
        INNER JOIN orders o ON oi.order_id = o.id
        WHERE s.supplier_id = 5201 AND s.is_commission = 1 AND s.commission_percent > 0 AND o.payment_status = 'Полностью'
    ''', ())
    result = cursor.fetchone()
    voucher1000_to_pay = float(result[0]) if result and result[0] else 0.0
    
    voucher1000_remaining = voucher1000_to_pay - voucher1000_paid
    
    print(f"Ваучер 1000 (ID: 5201):")
    print(f"  Система считает к выплате: {voucher1000_to_pay:.2f} руб.")
    print(f"  Выплачено: {voucher1000_paid:.2f} руб.")
    print(f"  Остаток к выплате: {voucher1000_remaining:.2f} руб.")
    print()
    
    # Ваучер
    cursor.execute('''
        SELECT COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0) as to_pay_commissioner
        FROM order_items oi
        INNER JOIN supplies s ON oi.supply_id = s.ROWID
        INNER JOIN orders o ON oi.order_id = o.id
        WHERE s.supplier_id = 4583 AND s.is_commission = 1 AND s.commission_percent > 0 AND o.payment_status = 'Полностью'
    ''', ())
    result = cursor.fetchone()
    voucher_to_pay = float(result[0]) if result and result[0] else 0.0
    
    voucher_remaining = voucher_to_pay - voucher_paid
    
    print(f"Ваучер (ID: 4583):")
    print(f"  Система считает к выплате: {voucher_to_pay:.2f} руб.")
    print(f"  Выплачено: {voucher_paid:.2f} руб.")
    print(f"  Остаток к выплате: {voucher_remaining:.2f} руб.")
    print()
    
    print("=" * 80)
    print("ИТОГО:")
    print("=" * 80)
    total_to_pay = voucher1000_to_pay + voucher_to_pay
    total_paid = voucher1000_paid + voucher_paid
    total_remaining = total_to_pay - total_paid
    print(f"Общая сумма к выплате: {total_to_pay:.2f} руб.")
    print(f"Общая сумма выплачено: {total_paid:.2f} руб.")
    print(f"Общий остаток к выплате: {total_remaining:.2f} руб.")
    print()
    
    conn.close()

if __name__ == '__main__':
    verify_commissions()


