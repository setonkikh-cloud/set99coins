#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для анализа системы займов и поиска проблем"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def analyze_loan_system():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("АНАЛИЗ СИСТЕМЫ ЗАЙМОВ")
    print("=" * 80)
    
    # 1. Все поставки с займами (is_loan = 1 или loan_amount > 0)
    print("\n1. ВСЕ ПОСТАВКИ С ЗАЙМАМИ:")
    print("-" * 80)
    cursor.execute('''
        SELECT s.ROWID, s.supply_number, s.is_loan, s.loan_amount,
               COALESCE(SUM(lp.payment_amount), 0) as paid_amount,
               (s.loan_amount - COALESCE(SUM(lp.payment_amount), 0)) as remaining
        FROM supplies s
        LEFT JOIN loan_payments lp ON s.ROWID = lp.supply_id
        WHERE s.is_loan = 1 OR s.loan_amount > 0
        GROUP BY s.ROWID, s.supply_number, s.is_loan, s.loan_amount
        ORDER BY s.ROWID DESC
    ''')
    all_loans = cursor.fetchall()
    
    active_loans_count = 0
    for loan in all_loans:
        is_active = loan['is_loan'] == 1
        status = "АКТИВНЫЙ" if is_active else "закрыт"
        print(f"  Поставка {loan['supply_number']} (ROWID: {loan['ROWID']}): {status}")
        print(f"    Займ: {loan['loan_amount']} Р, Погашено: {loan['paid_amount']} Р, Осталось: {loan['remaining']} Р")
        if is_active:
            active_loans_count += 1
    
    print(f"\n  Всего поставок с займами: {len(all_loans)}")
    print(f"  Из них активных (is_loan = 1): {active_loans_count}")
    
    # 2. Поставки с активными займами и продажами (как на дашборде)
    print("\n2. АКТИВНЫЕ ЗАЙМЫ С ПРОДАЖАМИ (как считается на дашборде):")
    print("-" * 80)
    cursor.execute('''
        SELECT 
            s.ROWID,
            s.supply_number,
            s.is_loan,
            s.loan_amount,
            COALESCE(SUM(CASE WHEN o.payment_status = 'Полностью' THEN oi.total_price ELSE 0 END), 0) as sold_amount,
            COALESCE(SUM(lp.payment_amount), 0) as paid_amount
        FROM supplies s
        LEFT JOIN order_items oi ON s.ROWID = oi.supply_id
        LEFT JOIN orders o ON oi.order_id = o.id
        LEFT JOIN loan_payments lp ON s.ROWID = lp.supply_id
        WHERE s.is_loan = 1 AND s.loan_amount > 0
        GROUP BY s.ROWID, s.supply_number, s.is_loan, s.loan_amount
        ORDER BY s.ROWID DESC
    ''')
    dashboard_loans = cursor.fetchall()
    
    active_count = 0
    total_amount = 0.0
    
    for loan in dashboard_loans:
        sold_amount = float(loan['sold_amount'])
        paid_amount = float(loan['paid_amount'])
        remaining = max(0.0, sold_amount - paid_amount)
        
        status = "АКТИВЕН" if remaining > 0 else "нет остатка"
        print(f"  Поставка {loan['supply_number']} (ROWID: {loan['ROWID']}): {status}")
        print(f"    Займ: {loan['loan_amount']} Р")
        print(f"    Продано (оплачено): {sold_amount} Р")
        print(f"    Погашено: {paid_amount} Р")
        print(f"    Остаток к погашению: {remaining} Р")
        
        if remaining > 0:
            active_count += 1
            total_amount += remaining
    
    print(f"\n  Активных займов (с остатком к погашению): {active_count}")
    print(f"  Сумма к погашению: {total_amount:.2f} Р")
    
    # 3. Последние погашения
    print("\n3. ПОСЛЕДНИЕ 10 ПОГАШЕНИЙ:")
    print("-" * 80)
    cursor.execute('''
        SELECT lp.id, lp.supply_id, s.supply_number, lp.payment_amount, lp.payment_date, lp.created_at
        FROM loan_payments lp
        LEFT JOIN supplies s ON lp.supply_id = s.ROWID
        ORDER BY lp.created_at DESC, lp.id DESC
        LIMIT 10
    ''')
    recent_payments = cursor.fetchall()
    
    for payment in recent_payments:
        print(f"  ID: {payment['id']}, Поставка: {payment['supply_number']} ({payment['supply_id']}), "
              f"Сумма: {payment['payment_amount']} Р, Дата: {payment['payment_date']}, Создано: {payment['created_at']}")
    
    # 4. Группировка погашений по времени (для поиска взноса на 20000)
    print("\n4. ГРУППИРОВКА ПОГАШЕНИЙ ПО ВРЕМЕНИ (последние 10 групп):")
    print("-" * 80)
    cursor.execute('''
        SELECT 
            DATE(created_at) as payment_day,
            TIME(created_at) as payment_time,
            GROUP_CONCAT(id) as payment_ids,
            GROUP_CONCAT(supply_id) as supply_ids,
            SUM(payment_amount) as total_amount,
            COUNT(*) as count
        FROM loan_payments 
        GROUP BY DATE(created_at), TIME(created_at)
        ORDER BY created_at DESC
        LIMIT 10
    ''')
    grouped_payments = cursor.fetchall()
    
    for group in grouped_payments:
        total = float(group['total_amount'])
        marker = ">>> ~20000 Р <<<" if 19000 <= total <= 21000 else ""
        print(f"  {group['payment_day']} {group['payment_time']}: {total:.2f} Р ({group['count']} погашений) {marker}")
        if 19000 <= total <= 21000:
            print(f"    ID погашений: {group['payment_ids']}")
            print(f"    Поставки: {group['supply_ids']}")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    analyze_loan_system()

