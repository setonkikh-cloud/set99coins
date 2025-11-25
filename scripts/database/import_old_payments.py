#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для импорта старых погашений по займам в таблицу loan_payments"""

import sqlite3
import os
from datetime import datetime

DATABASE = 'dataexpress_clean.db'

if not os.path.exists(DATABASE):
    print(f"База данных {DATABASE} не найдена!")
    exit(1)

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Убеждаемся что таблица существует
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

# Словарь для хранения погашений по поставкам
# Формат: 'номер_поставки': [(дата, сумма), ...]
OLD_PAYMENTS = {
    '421': [
        ('2025-10-03', 2231.00),
        ('2025-10-03', 5934.00),
        ('2025-10-06', 336.00),
        ('2025-10-06', 1381.00),
        ('2025-10-08', 1235.00),
        ('2025-10-20', 10099.00),
        ('2025-11-01', 14546.00),
    ],
    '422': [
        ('2025-10-03', 290.00),
        ('2025-10-03', 2186.00),
        ('2025-10-04', 285.00),
        ('2025-10-05', 230.00),
        ('2025-10-06', 444.00),
        ('2025-10-08', 460.00),
        ('2025-10-20', 1568.00),
    ],
    '425': [
        ('2025-10-20', 2887.00),
        ('2025-11-01', 1208.00),
    ],
    '405': [
        ('2025-08-31', 925.00),
        ('2025-09-11', 380.00),
        ('2025-09-14', 225.00),
        ('2025-09-18', 285.00),
        ('2025-09-25', 310.00),
        ('2025-10-02', 345.00),
        ('2025-10-14', 380.00),
    ],
}

def import_payments_for_supply(supply_number, payments_list):
    """Импортировать погашения для одной поставки"""
    # Находим поставку по номеру
    cursor.execute("""
        SELECT ROWID, supply_number, loan_amount
        FROM supplies
        WHERE supply_number = ?
    """, (supply_number,))
    
    supply = cursor.fetchone()
    if not supply:
        print(f"  ОШИБКА: Поставка {supply_number} не найдена!")
        return False
    
    supply_id = supply[0]
    supply_num = supply[1]
    loan_amount = float(supply[2]) if supply[2] else 0.0
    
    print(f"\n  Поставка {supply_num} (ROWID: {supply_id}, займ: {loan_amount:.2f} руб.)")
    
    # Проверяем, есть ли уже погашения
    cursor.execute("""
        SELECT COUNT(*) FROM loan_payments WHERE supply_id = ?
    """, (supply_id,))
    existing_count = cursor.fetchone()[0]
    
    if existing_count > 0:
        print(f"  ВНИМАНИЕ: Уже есть {existing_count} записей погашений. Пропускаем.")
        return False
    
    # Добавляем погашения
    total = 0.0
    for payment_date, payment_amount in payments_list:
        cursor.execute("""
            INSERT INTO loan_payments (supply_id, payment_amount, payment_date)
            VALUES (?, ?, ?)
        """, (supply_id, payment_amount, payment_date))
        total += payment_amount
        print(f"    + {payment_date}: {payment_amount:.2f} руб.")
    
    print(f"  Всего добавлено: {total:.2f} руб. (остаток: {loan_amount - total:.2f} руб.)")
    return True

def main():
    print("=== Импорт старых погашений по займам ===\n")
    
    if not OLD_PAYMENTS:
        print("Словарь OLD_PAYMENTS пуст. Добавьте данные о погашениях в скрипт.")
        return
    
    print(f"Найдено поставок для импорта: {len(OLD_PAYMENTS)}\n")
    
    imported = 0
    skipped = 0
    
    for supply_number, payments_list in OLD_PAYMENTS.items():
        if import_payments_for_supply(supply_number, payments_list):
            imported += 1
        else:
            skipped += 1
    
    if imported > 0:
        conn.commit()
        print(f"\n=== Импорт завершен ===")
        print(f"Импортировано: {imported} поставок")
        print(f"Пропущено: {skipped} поставок")
        print("\nИзменения сохранены в базе данных.")
    else:
        print("\n=== Импорт не выполнен ===")
        print("Все поставки уже имеют погашения или не найдены.")
    
    conn.close()

if __name__ == '__main__':
    main()

