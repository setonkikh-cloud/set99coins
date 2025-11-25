#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для поиска пропавшего погашения на 20000 Р"""

import sqlite3
import os
from datetime import datetime, timedelta

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def find_missing_20000():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ПОИСК ПОГАШЕНИЯ НА 20000 Р")
    print("=" * 80)
    
    # 1. Проверяем все записи в loan_payments
    print("\n1. ВСЕ ЗАПИСИ В loan_payments (последние 30):")
    print("-" * 80)
    cursor.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at
        FROM loan_payments 
        ORDER BY created_at DESC, id DESC
        LIMIT 30
    ''')
    all_payments = cursor.fetchall()
    
    total_recent = 0
    for payment in all_payments:
        amount = float(payment['payment_amount'])
        total_recent += amount
        print(f"  ID: {payment['id']}, Поставка: {payment['supply_id']}, "
              f"Сумма: {amount} Р, Дата: {payment['payment_date']}, Создано: {payment['created_at']}")
    
    print(f"\n  ИТОГО в последних 30 записях: {total_recent:.2f} Р")
    
    # 2. Проверяем, какие займы были полностью погашены (is_loan = 0, но loan_amount > 0)
    print("\n2. ПОСТАВКИ С ЗАЙМАМИ, КОТОРЫЕ БЫЛИ ПОЛНОСТЬЮ ПОГАШЕНЫ (is_loan = 0):")
    print("-" * 80)
    cursor.execute('''
        SELECT s.ROWID, s.supply_number, s.is_loan, s.loan_amount,
               (SELECT COUNT(*) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as payment_count,
               (SELECT SUM(payment_amount) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as total_paid
        FROM supplies s
        WHERE s.loan_amount > 0 AND s.is_loan = 0
        ORDER BY s.ROWID DESC
        LIMIT 20
    ''')
    closed_loans = cursor.fetchall()
    
    for loan in closed_loans:
        payment_count = loan['payment_count'] or 0
        total_paid = float(loan['total_paid']) if loan['total_paid'] else 0.0
        status = "ЗАПИСИ УДАЛЕНЫ" if payment_count == 0 else f"есть {payment_count} записей"
        print(f"  Поставка {loan['supply_number']} (ROWID: {loan['ROWID']}): {status}")
        print(f"    Займ: {loan['loan_amount']} Р, Погашено: {total_paid} Р")
        if payment_count == 0 and total_paid == 0:
            print(f"    >>> ВНИМАНИЕ: Займ погашен, но записи удалены!")
    
    # 3. Проверяем поставки, которые могли быть погашены сегодня
    print("\n3. АКТИВНЫЕ ЗАЙМЫ, КОТОРЫЕ МОГЛИ БЫТЬ ПОГАШЕНЫ СЕГОДНЯ:")
    print("-" * 80)
    today = datetime.now().strftime('%Y-%m-%d')
    cursor.execute('''
        SELECT s.ROWID, s.supply_number, s.is_loan, s.loan_amount,
               (SELECT COUNT(*) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as payment_count,
               (SELECT SUM(payment_amount) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as total_paid,
               (SELECT MAX(created_at) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as last_payment_date
        FROM supplies s
        WHERE s.is_loan = 1 AND s.loan_amount > 0
        ORDER BY s.ROWID DESC
    ''')
    active_loans = cursor.fetchall()
    
    for loan in active_loans:
        payment_count = loan['payment_count'] or 0
        total_paid = float(loan['total_paid']) if loan['total_paid'] else 0.0
        last_payment = loan['last_payment_date'] or 'нет'
        remaining = float(loan['loan_amount']) - total_paid
        
        # Проверяем, мог ли этот займ быть погашен сегодня
        if remaining <= 0.01:  # Почти полностью погашен
            print(f"  Поставка {loan['supply_number']} (ROWID: {loan['ROWID']}):")
            print(f"    Займ: {loan['loan_amount']} Р, Погашено: {total_paid} Р, Осталось: {remaining:.2f} Р")
            print(f"    Записей о погашениях: {payment_count}, Последнее: {last_payment}")
            if payment_count == 0:
                print(f"    >>> ВНИМАНИЕ: Займ погашен, но записи удалены!")
    
    # 4. Ищем поставки, где loan_amount близок к 20000 или сумма погашений близка к 20000
    print("\n4. ПОИСК ПОСТАВОК С ЗАЙМАМИ ~20000 ИЛИ ПОГАШЕНИЯМИ ~20000:")
    print("-" * 80)
    cursor.execute('''
        SELECT s.ROWID, s.supply_number, s.is_loan, s.loan_amount,
               (SELECT COUNT(*) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as payment_count,
               (SELECT SUM(payment_amount) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as total_paid
        FROM supplies s
        WHERE (s.loan_amount BETWEEN 19000 AND 21000) 
           OR (SELECT SUM(payment_amount) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) BETWEEN 19000 AND 21000
        ORDER BY s.ROWID DESC
    ''')
    potential_20000 = cursor.fetchall()
    
    for loan in potential_20000:
        payment_count = loan['payment_count'] or 0
        total_paid = float(loan['total_paid']) if loan['total_paid'] else 0.0
        print(f"  Поставка {loan['supply_number']} (ROWID: {loan['ROWID']}):")
        print(f"    Займ: {loan['loan_amount']} Р, Погашено: {total_paid} Р")
        print(f"    Записей: {payment_count}, is_loan: {loan['is_loan']}")
    
    # 5. Проверяем, не было ли группового погашения на сумму близкую к 20000
    print("\n5. ГРУППИРОВКА ПОГАШЕНИЙ ПО ВРЕМЕНИ (ищем сумму ~20000):")
    print("-" * 80)
    cursor.execute('''
        SELECT 
            DATE(created_at) as payment_day,
            TIME(created_at) as payment_time,
            GROUP_CONCAT(id) as payment_ids,
            GROUP_CONCAT(supply_id) as supply_ids,
            GROUP_CONCAT(payment_amount) as amounts,
            SUM(payment_amount) as total_amount,
            COUNT(*) as count
        FROM loan_payments 
        GROUP BY DATE(created_at), TIME(created_at)
        HAVING total_amount BETWEEN 15000 AND 25000
        ORDER BY created_at DESC
        LIMIT 20
    ''')
    grouped_payments = cursor.fetchall()
    
    if grouped_payments:
        for group in grouped_payments:
            total = float(group['total_amount'])
            print(f"  {group['payment_day']} {group['payment_time']}: {total:.2f} Р ({group['count']} погашений)")
            print(f"    ID: {group['payment_ids']}")
            print(f"    Поставки: {group['supply_ids']}")
            print(f"    Суммы: {group['amounts']}")
    else:
        print("  Не найдено групповых погашений на сумму 15000-25000 Р")
    
    # 6. КРИТИЧНО: Проверяем поставки, которые были полностью погашены и записи удалены
    print("\n6. КРИТИЧНО: ПОСТАВКИ С is_loan=0, ГДЕ ЗАПИСИ О ПОГАШЕНИЯХ УДАЛЕНЫ:")
    print("-" * 80)
    cursor.execute('''
        SELECT s.ROWID, s.supply_number, s.is_loan, s.loan_amount,
               (SELECT COUNT(*) FROM loan_payments lp WHERE lp.supply_id = s.ROWID) as payment_count
        FROM supplies s
        WHERE s.loan_amount > 0 AND s.is_loan = 0
        ORDER BY s.ROWID DESC
    ''')
    deleted_payments = cursor.fetchall()
    
    deleted_count = 0
    for loan in deleted_payments:
        payment_count = loan['payment_count'] or 0
        if payment_count == 0:
            deleted_count += 1
            print(f"  Поставка {loan['supply_number']} (ROWID: {loan['ROWID']}):")
            print(f"    Займ был: {loan['loan_amount']} Р")
            print(f"    >>> ЗАПИСИ О ПОГАШЕНИЯХ УДАЛЕНЫ!")
    
    if deleted_count > 0:
        print(f"\n  ВСЕГО поставок с удаленными записями: {deleted_count}")
        print(f"  >>> ЭТО ПРОБЛЕМА! Записи удаляются при полном погашении займа!")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    find_missing_20000()

