#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для анализа погашения на 20000 Р"""

import sqlite3
import os
from datetime import datetime

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def analyze_repayment():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("АНАЛИЗ ПОГАШЕНИЯ НА 20000 Р")
    print("=" * 80)
    
    # Находим погашения на сумму ~20000
    cursor.execute('''
        SELECT 
            lp.id,
            lp.supply_id,
            s.supply_number,
            lp.payment_amount,
            lp.created_at,
            lp.payment_date
        FROM loan_payments lp
        LEFT JOIN supplies s ON lp.supply_id = s.ROWID
        WHERE lp.created_at >= '2025-11-10 10:00:00'
          AND lp.created_at <= '2025-11-10 11:00:00'
        ORDER BY lp.created_at ASC, lp.id ASC
    ''')
    
    payments = cursor.fetchall()
    
    total = 0
    print(f"\nПогашения 10.11.2025 10:00-11:00:")
    print("-" * 80)
    for payment in payments:
        amount = float(payment['payment_amount'])
        total += amount
        print(f"  ID: {payment['id']}, Поставка: {payment['supply_number']} ({payment['supply_id']}), "
              f"Сумма: {amount} Р, Время: {payment['created_at']}")
    
    print(f"\n  ИТОГО: {total} Р")
    
    # Проверяем логи операций
    print("\n" + "=" * 80)
    print("ЛОГИ ОПЕРАЦИЙ (10.11.2025 10:00-11:00):")
    print("-" * 80)
    cursor.execute('''
        SELECT 
            id,
            operation_type,
            total_payment_amount,
            supply_id,
            payment_amount,
            operation_details,
            created_at
        FROM loan_operations_log
        WHERE created_at >= '2025-11-10 10:00:00'
          AND created_at <= '2025-11-10 11:00:00'
        ORDER BY created_at ASC, id ASC
    ''')
    
    logs = cursor.fetchall()
    
    if logs:
        for log in logs:
            op_type = log['operation_type']
            if op_type == 'repay_start':
                print(f"\n>>> НАЧАЛО ПОГАШЕНИЯ: {log['total_payment_amount']} Р")
                print(f"    Время: {log['created_at']}")
                print(f"    Детали: {log['operation_details']}")
            elif op_type == 'repay_end':
                print(f"\n>>> ЗАВЕРШЕНИЕ ПОГАШЕНИЯ")
                print(f"    Время: {log['created_at']}")
                print(f"    Детали: {log['operation_details']}")
            elif op_type == 'payment':
                supply_id = log['supply_id'] or 'N/A'
                payment = log['payment_amount'] or 0
                print(f"\n  Погашение по поставке {supply_id}: {payment} Р")
                print(f"    Детали: {log['operation_details']}")
            elif op_type == 'loan_closed':
                supply_id = log['supply_id'] or 'N/A'
                print(f"\n  Закрыт займ по поставке {supply_id}")
                print(f"    Детали: {log['operation_details']}")
    else:
        print("Логов не найдено")
    
    # Проверяем, какая была сортировка в момент погашения
    # Для этого смотрим, какие были to_pay у поставок
    print("\n" + "=" * 80)
    print("ЧТО ДОЛЖНО БЫЛО БЫТЬ (по purchase_date):")
    print("-" * 80)
    cursor.execute('''
        SELECT 
            s.ROWID,
            s.supply_number,
            s.purchase_date,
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
    
    loans_before = cursor.fetchall()
    
    print("\nПорядок займов ДО погашения (по purchase_date):")
    for i, loan in enumerate(loans_before, 1):
        supply_id = loan[0]
        supply_number = loan[1] or f'ROWID {supply_id}'
        purchase_date = loan[2] or 'нет даты'
        sold_amount = float(loan[4]) if loan[4] else 0.0
        paid_before = float(loan[5]) if loan[5] else 0.0
        to_pay_before = max(0.0, sold_amount - paid_before) if sold_amount > 0 else max(0.0, float(loan[3]) - paid_before)
        
        if to_pay_before > 0:
            print(f"  {i}. Поставка {supply_number} ({purchase_date}): задолженность {to_pay_before:.2f} Р")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    analyze_repayment()

