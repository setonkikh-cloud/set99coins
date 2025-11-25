#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка платежей по заказам"""

import sqlite3
from config import DATABASE

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

# Проверяем структуру базы данных
print("=" * 80)
print("Проверка платежей по заказам 40325 и 40333")
print("=" * 80)

# Проверяем, какие таблицы есть
cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
all_tables = [row[0] for row in cursor.fetchall()]
print(f"\nВсе таблицы в базе: {all_tables}")

# Ищем таблицы с платежами
payment_tables = [t for t in all_tables if 'payment' in t.lower()]
print(f"\nТаблицы с payment: {payment_tables}")

# Проверяем заказы
order_ids = [40325, 40333]

for order_id in order_ids:
    print(f"\n{'='*80}")
    print(f"Заказ {order_id}:")
    print(f"{'='*80}")
    
    # Получаем данные заказа
    cursor.execute('''
        SELECT id, total_amount, owed_amount, payment_status, payment_date
        FROM orders
        WHERE id = ?
    ''', (order_id,))
    
    order = cursor.fetchone()
    if not order:
        print(f"Заказ {order_id} не найден!")
        continue
    
    print(f"total_amount: {order['total_amount']}")
    print(f"owed_amount: {order['owed_amount']}")
    print(f"payment_status: {order['payment_status']}")
    print(f"payment_date: {order['payment_date']}")
    
    # Рассчитываем оплаченную сумму
    total_amount = float(order['total_amount'] or 0)
    owed_amount = float(order['owed_amount'] or 0)
    paid_amount = total_amount - owed_amount
    print(f"\nРАСЧЕТ:")
    print(f"  Оплачено (total_amount - owed_amount): {paid_amount:.2f}")
    print(f"  Должен: {owed_amount:.2f}")
    print(f"  Всего: {total_amount:.2f}")
    
    # Проверяем, есть ли таблица для платежей клиентов
    if 'order_payments' in all_tables:
        cursor.execute('SELECT * FROM order_payments WHERE order_id = ?', (order_id,))
        payments = cursor.fetchall()
        if payments:
            print(f"\n  Найдены платежи в order_payments: {len(payments)} шт.")
            for payment in payments:
                print(f"    {dict(payment)}")
        else:
            print(f"\n  В таблице order_payments платежей не найдено")
    
    # Проверяем все таблицы на наличие платежей по этому заказу
    for table in all_tables:
        try:
            cursor.execute(f"PRAGMA table_info({table})")
            columns = [row[1] for row in cursor.fetchall()]
            
            # Ищем таблицы, которые могут содержать платежи по заказу
            if 'order_id' in columns or 'order' in str(columns).lower():
                # Проверяем, есть ли платежи в этой таблице
                if 'order_id' in columns:
                    cursor.execute(f'SELECT * FROM {table} WHERE order_id = ?', (order_id,))
                    rows = cursor.fetchall()
                    if rows:
                        print(f"\n  Найдены записи в таблице {table}: {len(rows)} шт.")
                        for row in rows[:3]:  # Показываем первые 3
                            print(f"    {dict(row)}")
        except:
            pass

conn.close()

