#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Анализ займов - разбор суммы к погашению"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

if not os.path.exists(DATABASE):
    print(f"База данных {DATABASE} не найдена!")
    exit(1)

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

print("=" * 80)
print("АНАЛИЗ ЗАЙМОВ - разбор суммы к погашению")
print("=" * 80)

# Убеждаемся что таблица loan_payments существует
cursor.execute('''
    CREATE TABLE IF NOT EXISTS loan_payments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        supply_id INTEGER NOT NULL,
        payment_amount REAL NOT NULL,
        payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
    )
''')

# Получаем все поставки с займами
cursor.execute('''
    SELECT 
        s.ROWID,
        s.supply_number,
        s.loan_amount,
        s.is_sold_out,
        COALESCE(SUM(oi.total_price), 0) as sold_amount,
        COALESCE(SUM(lp.payment_amount), 0) as paid_amount
    FROM supplies s
    LEFT JOIN order_items oi ON s.ROWID = oi.supply_id
    LEFT JOIN loan_payments lp ON s.ROWID = lp.supply_id
    WHERE s.is_loan = 1 AND s.loan_amount > 0
    GROUP BY s.ROWID, s.supply_number, s.loan_amount, s.is_sold_out
    ORDER BY s.purchase_date ASC, s.ROWID ASC
''')

loans = cursor.fetchall()

print(f"\nВсего найдено поставок с займами: {len(loans)}\n")

total_sold = 0.0
total_paid = 0.0
total_remaining = 0.0
total_transferred = 0.0
total_pending = 0.0

print(f"{'Поставка':<15} {'Сумма займа':<15} {'Продано':<15} {'Погашено':<15} {'Остаток':<15} {'Статус':<20}")
print("-" * 100)

for loan in loans:
    supply_id = loan[0]
    supply_number = loan[1] or f'ROWID {supply_id}'
    loan_amount = float(loan[2]) if loan[2] else 0.0
    is_sold_out = bool(loan[3]) if loan[3] else False
    sold_amount = float(loan[4]) if loan[4] else 0.0
    paid_amount = float(loan[5]) if loan[5] else 0.0
    
    remaining_amount = max(0.0, sold_amount - paid_amount)
    
    status = "Распродано" if is_sold_out else "Не распродано"
    
    print(f"{supply_number:<15} {loan_amount:<15.2f} {sold_amount:<15.2f} {paid_amount:<15.2f} {remaining_amount:<15.2f} {status:<20}")
    
    total_sold += sold_amount
    total_paid += paid_amount
    total_remaining += remaining_amount
    
    if is_sold_out:
        total_transferred += remaining_amount
    else:
        total_pending += remaining_amount

print("-" * 100)
print(f"{'ИТОГО':<15} {'':<15} {total_sold:<15.2f} {total_paid:<15.2f} {total_remaining:<15.2f}")
print("\n" + "=" * 80)
print("СВОДКА:")
print(f"  Сумма к погашению (по продажам): {total_remaining:.2f} руб.")
print(f"  Переведено на счет: {total_transferred:.2f} руб.")
print(f"  Остаток к переводу: {total_pending:.2f} руб.")
print("=" * 80)

# Теперь проверим старую логику (по loan_amount)
print("\n" + "=" * 80)
print("СТАРАЯ ЛОГИКА (по loan_amount):")
print("=" * 80)

total_old = 0.0
for loan in loans:
    supply_id = loan[0]
    supply_number = loan[1] or f'ROWID {supply_id}'
    loan_amount = float(loan[2]) if loan[2] else 0.0
    paid_amount = float(loan[5]) if loan[5] else 0.0
    
    remaining_old = max(0.0, loan_amount - paid_amount)
    total_old += remaining_old
    
    if remaining_old > 0:
        print(f"  {supply_number}: loan_amount={loan_amount:.2f}, paid={paid_amount:.2f}, остаток={remaining_old:.2f}")

print(f"\n  ИТОГО по старой логике: {total_old:.2f} руб.")
print("=" * 80)

conn.close()


