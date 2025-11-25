#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для поиска последнего погашения на 20000 Р"""

import sqlite3
import os
from datetime import datetime, timedelta

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def find_last_20000_payment():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ПОИСК ПОГАШЕНИЙ НА СУММУ ~20000 Р")
    print("=" * 60)
    
    # Ищем погашения за последние 2 дня
    today = datetime.now().strftime('%Y-%m-%d')
    yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
    
    print(f"\nПогашения за сегодня ({today}):")
    cursor.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at 
        FROM loan_payments 
        WHERE DATE(created_at) = ? OR DATE(payment_date) = ?
        ORDER BY created_at DESC
    ''', (today, today))
    rows = cursor.fetchall()
    
    today_total = 0
    if rows:
        for r in rows:
            print(f"  ID: {r['id']}, Поставка: {r['supply_id']}, Сумма: {r['payment_amount']} Р, Создано: {r['created_at']}")
            today_total += float(r['payment_amount'])
        print(f"  ИТОГО за сегодня: {today_total:.2f} Р")
    else:
        print("  Нет погашений за сегодня")
    
    print(f"\nПогашения за вчера ({yesterday}):")
    cursor.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at 
        FROM loan_payments 
        WHERE DATE(created_at) = ? OR DATE(payment_date) = ?
        ORDER BY created_at DESC
    ''', (yesterday, yesterday))
    rows = cursor.fetchall()
    
    yesterday_total = 0
    if rows:
        for r in rows:
            print(f"  ID: {r['id']}, Поставка: {r['supply_id']}, Сумма: {r['payment_amount']} Р, Создано: {r['created_at']}")
            yesterday_total += float(r['payment_amount'])
        print(f"  ИТОГО за вчера: {yesterday_total:.2f} Р")
    else:
        print("  Нет погашений за вчера")
    
    # Ищем погашения, которые в сумме дают ~20000
    print("\n" + "=" * 60)
    print("ГРУППИРОВКА ПО ВРЕМЕНИ СОЗДАНИЯ (последние 20 записей)")
    print("=" * 60)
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
        LIMIT 20
    ''')
    rows = cursor.fetchall()
    
    if rows:
        for r in rows:
            total = float(r['total_amount'])
            if 19000 <= total <= 21000:
                print(f"\n>>> НАЙДЕНО! <<<")
                print(f"Дата: {r['payment_day']}, Время: {r['payment_time']}")
                print(f"Сумма: {total:.2f} Р ({r['count']} погашений)")
                print(f"ID погашений: {r['payment_ids']}")
                print(f"Поставки: {r['supply_ids']}")
                
                # Показываем детали этих погашений
                payment_ids = [int(x) for x in r['payment_ids'].split(',')]
                cursor.execute('''
                    SELECT id, supply_id, payment_amount, created_at
                    FROM loan_payments
                    WHERE id IN ({})
                    ORDER BY id
                '''.format(','.join('?' * len(payment_ids))), payment_ids)
                details = cursor.fetchall()
                print("\nДетали:")
                for d in details:
                    print(f"  ID: {d['id']}, Поставка: {d['supply_id']}, Сумма: {d['payment_amount']} Р")
            else:
                print(f"Дата: {r['payment_day']}, Время: {r['payment_time']}, Сумма: {total:.2f} Р ({r['count']} погашений)")
    
    # Проверяем, какие поставки были затронуты последними погашениями
    print("\n" + "=" * 60)
    print("СТАТУС ПОСТАВОК С АКТИВНЫМИ ЗАЙМАМИ (is_loan = 1)")
    print("=" * 60)
    cursor.execute('''
        SELECT s.ROWID, s.supply_number, s.is_loan, s.loan_amount,
               COALESCE(SUM(lp.payment_amount), 0) as paid_amount,
               (s.loan_amount - COALESCE(SUM(lp.payment_amount), 0)) as remaining
        FROM supplies s
        LEFT JOIN loan_payments lp ON s.ROWID = lp.supply_id
        WHERE s.is_loan = 1
        GROUP BY s.ROWID, s.supply_number, s.is_loan, s.loan_amount
        ORDER BY s.ROWID DESC
    ''')
    rows = cursor.fetchall()
    
    if rows:
        for r in rows:
            print(f"Поставка {r['supply_number']} (ROWID: {r['ROWID']}):")
            print(f"  Займ: {r['loan_amount']} Р")
            print(f"  Погашено: {r['paid_amount']} Р")
            print(f"  Осталось: {r['remaining']} Р")
    
    conn.close()

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    find_last_20000_payment()

