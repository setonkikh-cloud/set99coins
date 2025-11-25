#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка состояния займов ДО погашения 20000"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

print("=" * 80)
print("СОСТОЯНИЕ ЗАЙМОВ ДО ПОГАШЕНИЯ 20000 (до 10:18:08)")
print("=" * 80)

# Проверяем погашения по 421 и 422 до 10:18:08
cursor.execute('''
    SELECT id, supply_id, payment_amount, created_at 
    FROM loan_payments 
    WHERE supply_id IN (432, 433) 
      AND created_at < '2025-11-10 10:18:08'
    ORDER BY created_at
''')
payments_before = cursor.fetchall()

print("\nПогашения по 421 (432) и 422 (433) ДО 10:18:08:")
for p in payments_before:
    print(f"  ID: {p['id']}, Поставка: {p['supply_id']}, Сумма: {p['payment_amount']} Р, Дата: {p['created_at']}")

# Проверяем состояние всех займов ДО погашения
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
        CASE WHEN s.created_at IS NULL OR s.created_at = '' THEN 1 ELSE 0 END,
        s.created_at ASC,
        s.ROWID ASC
''')

loans = cursor.fetchall()

print("\n" + "=" * 80)
print("СОСТОЯНИЕ ВСЕХ ЗАЙМОВ ДО ПОГАШЕНИЯ (по created_at):")
print("-" * 80)
for loan in loans:
    supply_id = loan[0]
    supply_number = loan[1] or f'ROWID {supply_id}'
    sold_amount = float(loan[4]) if loan[4] else 0.0
    paid_before = float(loan[5]) if loan[5] else 0.0
    to_pay = max(0.0, sold_amount - paid_before) if sold_amount > 0 else max(0.0, float(loan[3]) - paid_before)
    
    status = ">>> ПРОПУЩЕНА" if to_pay <= 0 else f">>> to_pay = {to_pay:.2f} Р"
    print(f"Поставка {supply_number} ({supply_id}): sold={sold_amount:.2f}, paid={paid_before:.2f}, {status}")

conn.close()

