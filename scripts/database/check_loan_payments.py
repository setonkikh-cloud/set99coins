#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для проверки погашений займов"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_loan_payments():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ПОСЛЕДНИЕ ПОГАШЕНИЯ (последние 15 записей)")
    print("=" * 60)
    cursor.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at 
        FROM loan_payments 
        ORDER BY created_at DESC 
        LIMIT 15
    ''')
    rows = cursor.fetchall()
    if rows:
        total = 0
        for r in rows:
            print(f"ID: {r['id']}, Поставка: {r['supply_id']}, Сумма: {r['payment_amount']} Р, Дата: {r['payment_date']}, Создано: {r['created_at']}")
            total += float(r['payment_amount'])
        print(f"\nОбщая сумма последних 15 погашений: {total:.2f} Р")
    else:
        print("Нет записей о погашениях")
    
    print("\n" + "=" * 60)
    print("ПОСТАВКИ С ЗАЙМАМИ")
    print("=" * 60)
    cursor.execute('''
        SELECT ROWID, supply_number, is_loan, loan_amount 
        FROM supplies 
        WHERE is_loan = 1 OR loan_amount > 0 
        ORDER BY ROWID DESC
    ''')
    rows = cursor.fetchall()
    if rows:
        for r in rows:
            print(f"ROWID: {r['ROWID']}, Номер: {r['supply_number']}, is_loan: {r['is_loan']}, loan_amount: {r['loan_amount']} Р")
    else:
        print("Нет поставок с займами")
    
    print("\n" + "=" * 60)
    print("ПОГАШЕНИЯ НА СУММУ ~20000 Р (последние)")
    print("=" * 60)
    cursor.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at 
        FROM loan_payments 
        WHERE payment_amount >= 19000 AND payment_amount <= 21000
        ORDER BY created_at DESC 
        LIMIT 5
    ''')
    rows = cursor.fetchall()
    if rows:
        for r in rows:
            print(f"ID: {r['id']}, Поставка: {r['supply_id']}, Сумма: {r['payment_amount']} Р, Дата: {r['payment_date']}, Создано: {r['created_at']}")
    else:
        print("Не найдено погашений на сумму ~20000 Р")
    
    # Проверяем суммы по поставкам за последние погашения
    print("\n" + "=" * 60)
    print("ГРУППИРОВКА ПОГАШЕНИЙ ПО ПОСТАВКАМ (последние)")
    print("=" * 60)
    cursor.execute('''
        SELECT supply_id, SUM(payment_amount) as total, COUNT(*) as count, MAX(created_at) as last_payment
        FROM loan_payments 
        GROUP BY supply_id
        ORDER BY last_payment DESC
        LIMIT 10
    ''')
    rows = cursor.fetchall()
    if rows:
        for r in rows:
            print(f"Поставка {r['supply_id']}: {r['count']} погашений, всего {r['total']:.2f} Р, последнее: {r['last_payment']}")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    check_loan_payments()

