#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для проверки данных, которые возвращает api_loans_detail"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_loans_detail():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ПРОВЕРКА ДАННЫХ ДЛЯ api_loans_detail")
    print("=" * 80)
    
    # Выполняем тот же запрос, что в API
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
        WHERE s.is_loan = 1 AND s.loan_amount > 0
        GROUP BY s.ROWID, s.supply_number, s.loan_amount, s.purchase_date
        ORDER BY s.purchase_date ASC, s.ROWID ASC
    ''')
    
    loans = cursor.fetchall()
    
    print(f"\nНайдено активных займов (is_loan = 1): {len(loans)}")
    print("\nДетали по каждой поставке:")
    print("-" * 80)
    
    result_count = 0
    for loan in loans:
        supply_id = loan[0]
        supply_number = loan[1] or f'ROWID {supply_id}'
        loan_amount = float(loan[2]) if loan[2] else 0.0
        purchase_date = loan[3] or ''
        sold_amount = float(loan[4]) if loan[4] else 0.0
        paid_amount = float(loan[5]) if loan[5] else 0.0
        
        remaining_loan = max(0.0, loan_amount - paid_amount)
        to_pay = max(0.0, sold_amount - paid_amount) if sold_amount > 0 else remaining_loan
        
        print(f"\nПоставка {supply_number} (ROWID: {supply_id}):")
        print(f"  Займ: {loan_amount} Р")
        print(f"  Погашено: {paid_amount} Р")
        print(f"  Остаток по займу (remaining_loan): {remaining_loan} Р")
        print(f"  Продано (оплачено): {sold_amount} Р")
        print(f"  Сумма к погашению (to_pay): {to_pay} Р")
        print(f"  Условие remaining_loan > 0: {remaining_loan > 0}")
        
        if remaining_loan > 0:
            result_count += 1
            print(f"  >>> БУДЕТ В РЕЗУЛЬТАТЕ")
        else:
            print(f"  >>> НЕ БУДЕТ В РЕЗУЛЬТАТЕ (remaining_loan = 0)")
    
    print(f"\n" + "=" * 80)
    print(f"ИТОГО будет возвращено: {result_count} займов")
    print("=" * 80)
    
    # Проверяем все поставки с is_loan = 1
    print("\n\nВСЕ ПОСТАВКИ С is_loan = 1:")
    print("-" * 80)
    cursor.execute('''
        SELECT ROWID, supply_number, is_loan, loan_amount
        FROM supplies
        WHERE is_loan = 1
        ORDER BY ROWID DESC
    ''')
    all_active = cursor.fetchall()
    
    for supply in all_active:
        print(f"  Поставка {supply['supply_number']} (ROWID: {supply['ROWID']}): займ {supply['loan_amount']} Р")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    check_loans_detail()

