#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для проверки, что было в момент погашения"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_what_happened():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ЧТО БЫЛО В МОМЕНТ ПОГАШЕНИЯ (до 10:18:08)")
    print("=" * 80)
    
    # Проверяем, какие были задолженности ДО погашения
    # Исключаем погашения после 10:18:08
    cursor.execute('''
        SELECT 
            s.ROWID,
            s.supply_number,
            s.purchase_date,
            s.created_at,
            s.loan_amount,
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
                  AND lp.created_at < '2025-11-10 10:18:08'
            ), 0) as paid_before
        FROM supplies s
        WHERE s.is_loan = 1 AND s.loan_amount > 0
        ORDER BY 
            CASE WHEN s.created_at IS NULL OR s.created_at = '' THEN 1 ELSE 0 END,
            s.created_at ASC,
            s.ROWID ASC
    ''')
    
    loans_by_created = cursor.fetchall()
    
    print("\nПОРЯДОК ПО created_at (как было в момент погашения):")
    print("-" * 80)
    for i, loan in enumerate(loans_by_created, 1):
        supply_id = loan[0]
        supply_number = loan[1] or f'ROWID {supply_id}'
        created_at = loan[3] or 'NULL'
        purchase_date = loan[2] or 'нет'
        sold_amount = float(loan[5]) if loan[5] else 0.0
        paid_before = float(loan[6]) if loan[6] else 0.0
        to_pay_before = max(0.0, sold_amount - paid_before) if sold_amount > 0 else max(0.0, float(loan[4]) - paid_before)
        
        marker = ">>> ПЕРВАЯ" if i == 1 else ""
        print(f"{i}. Поставка {supply_number}: created_at={created_at}, purchase_date={purchase_date}, "
              f"to_pay={to_pay_before:.2f} Р {marker}")
    
    print("\n" + "=" * 80)
    print("ПОРЯДОК ПО purchase_date (как должно быть):")
    print("-" * 80)
    cursor.execute('''
        SELECT 
            s.ROWID,
            s.supply_number,
            s.purchase_date,
            s.created_at,
            s.loan_amount,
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
                  AND lp.created_at < '2025-11-10 10:18:08'
            ), 0) as paid_before
        FROM supplies s
        WHERE s.is_loan = 1 AND s.loan_amount > 0
        ORDER BY 
            CASE WHEN s.purchase_date IS NULL OR s.purchase_date = '' THEN 1 ELSE 0 END,
            s.purchase_date ASC,
            s.ROWID ASC
    ''')
    
    loans_by_purchase = cursor.fetchall()
    
    for i, loan in enumerate(loans_by_purchase, 1):
        supply_id = loan[0]
        supply_number = loan[1] or f'ROWID {supply_id}'
        purchase_date = loan[2] or 'нет'
        created_at = loan[3] or 'NULL'
        sold_amount = float(loan[5]) if loan[5] else 0.0
        paid_before = float(loan[6]) if loan[6] else 0.0
        to_pay_before = max(0.0, sold_amount - paid_before) if sold_amount > 0 else max(0.0, float(loan[4]) - paid_before)
        
        marker = ">>> ДОЛЖНА БЫТЬ ПЕРВОЙ" if i == 1 else ""
        print(f"{i}. Поставка {supply_number}: purchase_date={purchase_date}, created_at={created_at}, "
              f"to_pay={to_pay_before:.2f} Р {marker}")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    check_what_happened()

