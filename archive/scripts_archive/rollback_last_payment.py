#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для отката последнего погашения займа"""

import sqlite3
import os
import sys

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def rollback_last_payment():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ОТКАТ ПОСЛЕДНЕГО ПОГАШЕНИЯ")
    print("=" * 60)
    
    # Находим последнее погашение
    cursor.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at 
        FROM loan_payments 
        ORDER BY created_at DESC, id DESC
        LIMIT 1
    ''')
    last_payment = cursor.fetchone()
    
    if not last_payment:
        print("Нет записей о погашениях для отката")
        conn.close()
        return False
    
    print(f"\nПоследнее погашение:")
    print(f"  ID: {last_payment['id']}")
    print(f"  Поставка: {last_payment['supply_id']}")
    print(f"  Сумма: {last_payment['payment_amount']} Р")
    print(f"  Дата: {last_payment['payment_date']}")
    print(f"  Создано: {last_payment['created_at']}")
    
    supply_id = last_payment['supply_id']
    payment_amount = float(last_payment['payment_amount'])
    
    # Проверяем статус поставки
    cursor.execute('''
        SELECT ROWID, supply_number, is_loan, loan_amount
        FROM supplies
        WHERE ROWID = ?
    ''', (supply_id,))
    supply = cursor.fetchone()
    
    if not supply:
        print(f"\nОШИБКА: Поставка {supply_id} не найдена!")
        conn.close()
        return False
    
    print(f"\nТекущий статус поставки {supply['supply_number']} (ROWID: {supply_id}):")
    print(f"  is_loan: {supply['is_loan']}")
    print(f"  loan_amount: {supply['loan_amount']} Р")
    
    # Проверяем, сколько всего погашено по этой поставке
    cursor.execute('''
        SELECT COUNT(*) as count, SUM(payment_amount) as total
        FROM loan_payments
        WHERE supply_id = ?
    ''', (supply_id,))
    payment_info = cursor.fetchone()
    
    total_paid = float(payment_info['total']) if payment_info['total'] else 0.0
    payment_count = payment_info['count'] or 0
    
    print(f"\nВсего погашено по этой поставке: {total_paid:.2f} Р ({payment_count} записей)")
    
    # Если это единственное погашение и займ был закрыт (is_loan = 0), нужно вернуть is_loan = 1
    if payment_count == 1 and supply['is_loan'] == 0:
        print(f"\n>>> ВНИМАНИЕ: Это единственное погашение, и займ был закрыт.")
        print(f">>> После отката нужно вернуть is_loan = 1")
        restore_is_loan = True
    else:
        restore_is_loan = False
    
    # Подтверждение
    print("\n" + "=" * 60)
    print("ПОДТВЕРЖДЕНИЕ ОТКАТА")
    print("=" * 60)
    print(f"Будет удалена запись о погашении:")
    print(f"  - ID: {last_payment['id']}")
    print(f"  - Поставка: {supply['supply_number']} (ROWID: {supply_id})")
    print(f"  - Сумма: {payment_amount} Р")
    if restore_is_loan:
        print(f"  - Будет восстановлен флаг is_loan = 1 для поставки {supply_id}")
    
    response = input("\nПродолжить откат? (yes/no): ").strip().lower()
    if response != 'yes':
        print("Откат отменен")
        conn.close()
        return False
    
    # Выполняем откат
    try:
        # Удаляем запись о погашении
        cursor.execute('''
            DELETE FROM loan_payments
            WHERE id = ?
        ''', (last_payment['id'],))
        
        # Если нужно, восстанавливаем is_loan
        if restore_is_loan:
            cursor.execute('''
                UPDATE supplies
                SET is_loan = 1
                WHERE ROWID = ?
            ''', (supply_id,))
            print(f"\n>>> Восстановлен флаг is_loan = 1 для поставки {supply_id}")
        
        conn.commit()
        print(f"\n[OK] Откат выполнен успешно!")
        print(f"   Удалена запись о погашении ID: {last_payment['id']}")
        print(f"   Сумма: {payment_amount} Р")
        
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
        sys.exit(1)
    
    if rollback_last_payment():
        print("\n[OK] Готово!")
    else:
        print("\n[ERROR] Откат не выполнен")
        sys.exit(1)

