#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для проверки порядка погашения займов"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_repay_order():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ПРОВЕРКА ПОРЯДКА ПОГАШЕНИЯ ЗАЙМОВ")
    print("=" * 80)
    
    # Выполняем тот же запрос, что в api_repay_loans
    cursor.execute('''
        SELECT 
            s.ROWID,
            s.supply_number,
            s.loan_amount,
            s.created_at,
            s.purchase_date,
            COALESCE((
                SELECT SUM(oi.total_price)
                FROM order_items oi
                LEFT JOIN orders o ON oi.order_id = o.id
                WHERE oi.supply_id = s.ROWID 
                  AND o.payment_status = 'Полностью'
            ), 0) as sold_amount,
            COALESCE((
                SELECT SUM(lp.payment_amount)
                FROM loan_payments lp
                WHERE lp.supply_id = s.ROWID
            ), 0) as paid_amount
        FROM supplies s
        WHERE s.is_loan = 1 AND s.loan_amount > 0
        ORDER BY s.created_at ASC, s.ROWID ASC
    ''')
    
    loans = cursor.fetchall()
    
    print(f"\nПорядок займов (по created_at ASC, ROWID ASC):")
    print("-" * 80)
    
    for i, loan in enumerate(loans, 1):
        supply_id = loan[0]
        supply_number = loan[1] or f'ROWID {supply_id}'
        loan_amount = float(loan[2]) if loan[2] else 0.0
        created_at = loan[3] or ''
        purchase_date = loan[4] or ''
        sold_amount = float(loan[5]) if loan[5] else 0.0
        paid_amount = float(loan[6]) if loan[6] else 0.0
        
        # Задолженность = сумма продаж минус уже погашенное
        to_pay = max(0.0, sold_amount - paid_amount) if sold_amount > 0 else max(0.0, loan_amount - paid_amount)
        
        print(f"\n{i}. Поставка {supply_number} (ROWID: {supply_id}):")
        print(f"   created_at: {created_at}")
        print(f"   purchase_date: {purchase_date}")
        print(f"   Займ: {loan_amount} Р")
        print(f"   Продано: {sold_amount} Р")
        print(f"   Погашено: {paid_amount} Р")
        print(f"   Задолженность (to_pay): {to_pay} Р")
        if to_pay > 0:
            print(f"   >>> БУДЕТ ПОГАШАТЬСЯ")
        else:
            print(f"   >>> НЕТ ЗАДОЛЖЕННОСТИ")
    
    # Проверяем, может быть нужно сортировать по purchase_date?
    print("\n" + "=" * 80)
    print("ПОРЯДОК ПО purchase_date ASC:")
    print("-" * 80)
    cursor.execute('''
        SELECT 
            s.ROWID,
            s.supply_number,
            s.loan_amount,
            s.created_at,
            s.purchase_date,
            COALESCE((
                SELECT SUM(oi.total_price)
                FROM order_items oi
                LEFT JOIN orders o ON oi.order_id = o.id
                WHERE oi.supply_id = s.ROWID 
                  AND o.payment_status = 'Полностью'
            ), 0) as sold_amount,
            COALESCE((
                SELECT SUM(lp.payment_amount)
                FROM loan_payments lp
                WHERE lp.supply_id = s.ROWID
            ), 0) as paid_amount
        FROM supplies s
        WHERE s.is_loan = 1 AND s.loan_amount > 0
        ORDER BY s.purchase_date ASC, s.ROWID ASC
    ''')
    
    loans_by_purchase = cursor.fetchall()
    
    for i, loan in enumerate(loans_by_purchase, 1):
        supply_id = loan[0]
        supply_number = loan[1] or f'ROWID {supply_id}'
        purchase_date = loan[4] or ''
        sold_amount = float(loan[5]) if loan[5] else 0.0
        paid_amount = float(loan[6]) if loan[6] else 0.0
        to_pay = max(0.0, sold_amount - paid_amount) if sold_amount > 0 else max(0.0, float(loan[2]) - paid_amount)
        
        if to_pay > 0:
            print(f"{i}. Поставка {supply_number}: purchase_date={purchase_date}, to_pay={to_pay} Р")
    
    # Проверяем последние погашения
    print("\n" + "=" * 80)
    print("ПОСЛЕДНИЕ ПОГАШЕНИЯ (последние 5):")
    print("-" * 80)
    cursor.execute('''
        SELECT lp.id, lp.supply_id, s.supply_number, lp.payment_amount, lp.created_at
        FROM loan_payments lp
        LEFT JOIN supplies s ON lp.supply_id = s.ROWID
        ORDER BY lp.created_at DESC, lp.id DESC
        LIMIT 5
    ''')
    recent = cursor.fetchall()
    for payment in recent:
        print(f"  ID: {payment['id']}, Поставка: {payment['supply_number']} ({payment['supply_id']}), "
              f"Сумма: {payment['payment_amount']} Р, Дата: {payment['created_at']}")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    check_repay_order()

