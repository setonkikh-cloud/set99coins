#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для детальной проверки поставки 421"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_supply_421():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ДЕТАЛЬНАЯ ПРОВЕРКА ПОСТАВКИ 421")
    print("=" * 80)
    
    # Находим поставку 421
    cursor.execute('''
        SELECT ROWID, supply_number, is_loan, loan_amount, total_amount, total_coins, purchase_date
        FROM supplies
        WHERE supply_number = '421'
    ''')
    supply = cursor.fetchone()
    
    if not supply:
        print("Поставка 421 не найдена!")
        conn.close()
        return
    
    print(f"\nОсновная информация:")
    print(f"  ROWID: {supply['ROWID']}")
    print(f"  Номер: {supply['supply_number']}")
    print(f"  is_loan: {supply['is_loan']}")
    print(f"  loan_amount: {supply['loan_amount']} Р")
    print(f"  total_amount: {supply['total_amount']} Р")
    print(f"  total_coins: {supply['total_coins']}")
    print(f"  purchase_date: {supply['purchase_date']}")
    
    # Проверяем погашения
    print(f"\nПогашения по займу:")
    cursor.execute('''
        SELECT id, payment_amount, payment_date, created_at
        FROM loan_payments
        WHERE supply_id = ?
        ORDER BY created_at ASC
    ''', (supply['ROWID'],))
    payments = cursor.fetchall()
    
    total_paid = 0.0
    for payment in payments:
        amount = float(payment['payment_amount'])
        total_paid += amount
        print(f"  ID: {payment['id']}, Сумма: {amount} Р, Дата: {payment['payment_date']}")
    
    print(f"\n  ИТОГО погашено: {total_paid} Р")
    
    # Проверяем продажи (оплаченные заказы)
    print(f"\nПродажи из оплаченных заказов:")
    cursor.execute('''
        SELECT oi.id, oi.order_id, oi.quantity, oi.total_price, o.payment_status, o.status
        FROM order_items oi
        LEFT JOIN orders o ON oi.order_id = o.id
        WHERE oi.supply_id = ? AND o.payment_status = 'Полностью'
        ORDER BY o.created_at ASC
    ''', (supply['ROWID'],))
    sales = cursor.fetchall()
    
    total_sold = 0.0
    for sale in sales:
        amount = float(sale['total_price']) if sale['total_price'] else 0.0
        total_sold += amount
        print(f"  Заказ #{sale['order_id']}: {amount} Р (количество: {sale['quantity']}, статус: {sale['status']})")
    
    print(f"\n  ИТОГО продано (оплачено): {total_sold} Р")
    
    # Расчеты
    loan_amount = float(supply['loan_amount']) if supply['loan_amount'] else 0.0
    remaining_loan = max(0.0, loan_amount - total_paid)
    to_pay = max(0.0, total_sold - total_paid)
    
    print(f"\n" + "=" * 80)
    print(f"РАСЧЕТЫ:")
    print(f"  Сумма займа: {loan_amount} Р")
    print(f"  Погашено: {total_paid} Р")
    print(f"  Остаток по займу (loan_amount - paid): {remaining_loan} Р")
    print(f"  Продано (оплачено): {total_sold} Р")
    print(f"  Остаток к погашению (sold - paid): {to_pay} Р")
    print("=" * 80)
    
    # Проверяем, что показывает API loans/detail
    print(f"\nЧто возвращает API loans/detail:")
    cursor.execute('''
        SELECT 
            s.ROWID as supply_id,
            s.supply_number,
            s.loan_amount,
            s.purchase_date,
            COALESCE(SUM(CASE WHEN o.payment_status = 'Полностью' THEN oi.total_price ELSE 0 END), 0) as sold_amount,
            COALESCE(SUM(lp.payment_amount), 0) as paid_amount
        FROM supplies s
        LEFT JOIN order_items oi ON s.ROWID = oi.supply_id
        LEFT JOIN orders o ON oi.order_id = o.id
        LEFT JOIN loan_payments lp ON s.ROWID = lp.supply_id
        WHERE s.supply_number = '421'
        GROUP BY s.ROWID, s.supply_number, s.loan_amount, s.purchase_date
    ''')
    api_result = cursor.fetchone()
    
    if api_result:
        api_loan_amount = float(api_result['loan_amount']) if api_result['loan_amount'] else 0.0
        api_sold = float(api_result['sold_amount']) if api_result['sold_amount'] else 0.0
        api_paid = float(api_result['paid_amount']) if api_result['paid_amount'] else 0.0
        api_remaining = max(0.0, api_loan_amount - api_paid)
        api_to_pay = max(0.0, api_sold - api_paid) if api_sold > 0 else api_remaining
        
        print(f"  loan_amount: {api_loan_amount} Р")
        print(f"  sold_amount: {api_sold} Р")
        print(f"  paid_amount: {api_paid} Р")
        print(f"  remaining_loan: {api_remaining} Р")
        print(f"  to_pay: {api_to_pay} Р")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    check_supply_421()

