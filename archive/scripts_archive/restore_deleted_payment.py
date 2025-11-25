#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для восстановления удаленной записи о погашении"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'
BACKUP_DB = 'backups_db/dataexpress_clean_backup_20251110_054221.db'

def restore_deleted_payment():
    if not os.path.exists(BACKUP_DB):
        print(f"Бэкап {BACKUP_DB} не найден!")
        return False
    
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    conn_backup = sqlite3.connect(BACKUP_DB)
    conn_backup.row_factory = sqlite3.Row
    cursor_backup = conn_backup.cursor()
    
    print("=" * 80)
    print("ВОССТАНОВЛЕНИЕ УДАЛЕННОЙ ЗАПИСИ О ПОГАШЕНИИ")
    print("=" * 80)
    
    # Находим удаленную запись в бэкапе
    cursor_backup.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at
        FROM loan_payments
        WHERE id = 24
    ''')
    deleted_payment = cursor_backup.fetchone()
    
    if not deleted_payment:
        print("Запись ID: 24 не найдена в бэкапе")
        conn_backup.close()
        conn.close()
        return False
    
    print(f"\nУдаленная запись из бэкапа:")
    print(f"  ID: {deleted_payment['id']}")
    print(f"  Поставка: {deleted_payment['supply_id']}")
    print(f"  Сумма: {deleted_payment['payment_amount']} Р")
    print(f"  Дата: {deleted_payment['payment_date']}")
    print(f"  Создано: {deleted_payment['created_at']}")
    
    # Проверяем, есть ли уже запись с таким ID
    cursor.execute('''
        SELECT id FROM loan_payments WHERE id = 24
    ''')
    existing = cursor.fetchone()
    
    if existing:
        print("\n[WARNING] Запись с ID: 24 уже существует в текущей БД")
        response = input("Перезаписать? (yes/no): ").strip().lower()
        if response != 'yes':
            print("Восстановление отменено")
            conn_backup.close()
            conn.close()
            return False
        cursor.execute('DELETE FROM loan_payments WHERE id = 24')
    
    # Восстанавливаем запись
    try:
        cursor.execute('''
            INSERT INTO loan_payments (id, supply_id, payment_amount, payment_date, created_at)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            deleted_payment['id'],
            deleted_payment['supply_id'],
            deleted_payment['payment_amount'],
            deleted_payment['payment_date'],
            deleted_payment['created_at']
        ))
        
        # Проверяем статус поставки
        cursor.execute('''
            SELECT ROWID, supply_number, is_loan, loan_amount
            FROM supplies
            WHERE ROWID = ?
        ''', (deleted_payment['supply_id'],))
        supply = cursor.fetchone()
        
        if supply:
            supply_id = supply[0] if isinstance(supply, tuple) else supply['ROWID']
            supply_number = supply[1] if isinstance(supply, tuple) else supply['supply_number']
            is_loan = supply[2] if isinstance(supply, tuple) else supply['is_loan']
            loan_amount = supply[3] if isinstance(supply, tuple) else supply['loan_amount']
            
            print(f"\nСтатус поставки {supply_number} (ROWID: {supply_id}):")
            print(f"  is_loan: {is_loan}")
            print(f"  loan_amount: {loan_amount} Р")
            
            # Проверяем, нужно ли восстановить is_loan = 1
            cursor.execute('''
                SELECT COALESCE(SUM(payment_amount), 0) as total_paid
                FROM loan_payments
                WHERE supply_id = ?
            ''', (deleted_payment['supply_id'],))
            total_paid = cursor.fetchone()
            paid = float(total_paid[0]) if total_paid and total_paid[0] else 0.0
            remaining = float(loan_amount) - paid
            
            if remaining > 0.01 and is_loan == 0:
                print(f"\n[INFO] Остаток к погашению: {remaining} Р")
                print(f"[INFO] Восстанавливаю is_loan = 1 для поставки {supply_number}")
                cursor.execute('''
                    UPDATE supplies SET is_loan = 1
                    WHERE ROWID = ?
                ''', (deleted_payment['supply_id'],))
        
        conn.commit()
        print(f"\n[OK] Запись восстановлена успешно!")
        print(f"   ID: {deleted_payment['id']}")
        print(f"   Поставка: {deleted_payment['supply_id']}")
        print(f"   Сумма: {deleted_payment['payment_amount']} Р")
        
        conn_backup.close()
        conn.close()
        return True
        
    except Exception as e:
        print(f"\n[ERROR] Ошибка при восстановлении: {e}")
        conn.rollback()
        conn_backup.close()
        conn.close()
        return False

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    if restore_deleted_payment():
        print("\n[OK] Готово!")
    else:
        print("\n[ERROR] Восстановление не выполнено")
        exit(1)

