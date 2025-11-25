#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для отката погашения на 4000 Р (ID: 26)"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def rollback_payment_4000():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ОТКАТ ПОГАШЕНИЯ НА 4000 Р (ID: 26)")
    print("=" * 60)
    
    # Находим погашение ID: 26
    cursor.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at 
        FROM loan_payments 
        WHERE id = 26
    ''')
    payment = cursor.fetchone()
    
    if not payment:
        print("Погашение ID: 26 не найдено (возможно, уже откачено)")
        conn.close()
        return False
    
    print(f"\nПогашение:")
    print(f"  ID: {payment['id']}")
    print(f"  Поставка: {payment['supply_id']}")
    print(f"  Сумма: {payment['payment_amount']} Р")
    print(f"  Дата: {payment['payment_date']}")
    print(f"  Создано: {payment['created_at']}")
    
    supply_id = payment['supply_id']
    
    # Проверяем статус поставки
    cursor.execute('''
        SELECT ROWID, supply_number, is_loan, loan_amount
        FROM supplies
        WHERE ROWID = ?
    ''', (supply_id,))
    supply = cursor.fetchone()
    
    print(f"\nТекущий статус поставки {supply['supply_number']} (ROWID: {supply_id}):")
    print(f"  is_loan: {supply['is_loan']}")
    print(f"  loan_amount: {supply['loan_amount']} Р")
    
    # Выполняем откат
    try:
        # Удаляем запись о погашении
        cursor.execute('''
            DELETE FROM loan_payments
            WHERE id = 26
        ''')
        
        conn.commit()
        print(f"\n[OK] Откат выполнен успешно!")
        print(f"   Удалена запись о погашении ID: 26")
        print(f"   Сумма: 4000 Р")
        
        # Проверяем новый статус
        cursor.execute('''
            SELECT is_loan, loan_amount,
                   COALESCE(SUM(payment_amount), 0) as paid_amount
            FROM supplies s
            LEFT JOIN loan_payments lp ON s.ROWID = lp.supply_id
            WHERE s.ROWID = ?
            GROUP BY s.is_loan, s.loan_amount
        ''', (supply_id,))
        new_status = cursor.fetchone()
        
        if new_status:
            remaining = float(new_status['loan_amount']) - float(new_status['paid_amount'])
            print(f"\nНовый статус поставки {supply['supply_number']}:")
            print(f"  is_loan: {new_status['is_loan']}")
            print(f"  Займ: {new_status['loan_amount']} Р")
            print(f"  Погашено: {new_status['paid_amount']} Р")
            print(f"  Осталось: {remaining} Р")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"\n[ERROR] ОШИБКА при откате: {e}")
        conn.rollback()
        conn.close()
        return False

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    if rollback_payment_4000():
        print("\n[OK] Готово!")
    else:
        print("\n[ERROR] Откат не выполнен")
        exit(1)

