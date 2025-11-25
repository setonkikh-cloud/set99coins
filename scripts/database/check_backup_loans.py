#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для проверки погашений в бэкапе"""

import sqlite3
import os
from datetime import datetime

BACKUP_DB = 'backups_db/dataexpress_clean_backup_20251110_054221.db'
CURRENT_DB = 'dataexpress_clean.db'

def check_backup_loans():
    if not os.path.exists(BACKUP_DB):
        print(f"Бэкап {BACKUP_DB} не найден!")
        return
    
    print("=" * 80)
    print("ПРОВЕРКА БЭКАПА ОТ 10.11.2025 05:42:21")
    print("=" * 80)
    
    # Проверяем бэкап
    conn_backup = sqlite3.connect(BACKUP_DB)
    conn_backup.row_factory = sqlite3.Row
    cursor_backup = conn_backup.cursor()
    
    print("\n1. ПОГАШЕНИЯ В БЭКАПЕ (последние 20):")
    print("-" * 80)
    cursor_backup.execute('''
        SELECT id, supply_id, payment_amount, payment_date, created_at
        FROM loan_payments 
        ORDER BY created_at DESC, id DESC
        LIMIT 20
    ''')
    backup_payments = cursor_backup.fetchall()
    
    total_backup = 0
    for payment in backup_payments:
        amount = float(payment['payment_amount'])
        total_backup += amount
        print(f"  ID: {payment['id']}, Поставка: {payment['supply_id']}, "
              f"Сумма: {amount} Р, Дата: {payment['payment_date']}, Создано: {payment['created_at']}")
    
    print(f"\n  ИТОГО в бэкапе: {total_backup:.2f} Р")
    
    # Проверяем текущую БД
    if os.path.exists(CURRENT_DB):
        print("\n2. ПОГАШЕНИЯ В ТЕКУЩЕЙ БД (последние 20):")
        print("-" * 80)
        conn_current = sqlite3.connect(CURRENT_DB)
        conn_current.row_factory = sqlite3.Row
        cursor_current = conn_current.cursor()
        
        cursor_current.execute('''
            SELECT id, supply_id, payment_amount, payment_date, created_at
            FROM loan_payments 
            ORDER BY created_at DESC, id DESC
            LIMIT 20
        ''')
        current_payments = cursor_current.fetchall()
        
        total_current = 0
        for payment in current_payments:
            amount = float(payment['payment_amount'])
            total_current += amount
            print(f"  ID: {payment['id']}, Поставка: {payment['supply_id']}, "
                  f"Сумма: {amount} Р, Дата: {payment['payment_date']}, Создано: {payment['created_at']}")
        
        print(f"\n  ИТОГО в текущей БД: {total_current:.2f} Р")
        print(f"\n  РАЗНИЦА: {total_backup - total_current:.2f} Р")
        
        # Ищем записи, которые есть в бэкапе, но нет в текущей БД
        print("\n3. ЗАПИСИ, КОТОРЫЕ БЫЛИ УДАЛЕНЫ:")
        print("-" * 80)
        backup_ids = {p['id'] for p in backup_payments}
        current_ids = {p['id'] for p in current_payments}
        deleted_ids = backup_ids - current_ids
        
        if deleted_ids:
            print(f"  Найдено {len(deleted_ids)} удаленных записей: {sorted(deleted_ids)}")
            for payment_id in sorted(deleted_ids):
                payment = next(p for p in backup_payments if p['id'] == payment_id)
                print(f"    ID: {payment['id']}, Поставка: {payment['supply_id']}, "
                      f"Сумма: {payment['payment_amount']} Р, Дата: {payment['created_at']}")
        else:
            print("  Удаленных записей не найдено")
        
        # Ищем записи на сумму ~20000
        print("\n4. ПОИСК ПОГАШЕНИЙ НА СУММУ ~20000 В БЭКАПЕ:")
        print("-" * 80)
        cursor_backup.execute('''
            SELECT id, supply_id, payment_amount, payment_date, created_at
            FROM loan_payments 
            WHERE payment_amount BETWEEN 19000 AND 21000
            ORDER BY created_at DESC
        ''')
        payments_20000 = cursor_backup.fetchall()
        
        if payments_20000:
            for payment in payments_20000:
                print(f"  ID: {payment['id']}, Поставка: {payment['supply_id']}, "
                      f"Сумма: {payment['payment_amount']} Р, Дата: {payment['created_at']}")
        else:
            print("  Не найдено погашений на сумму 19000-21000 Р")
        
        # Группировка по времени
        print("\n5. ГРУППИРОВКА ПО ВРЕМЕНИ В БЭКАПЕ (суммы 15000-25000):")
        print("-" * 80)
        cursor_backup.execute('''
            SELECT 
                DATE(created_at) as payment_day,
                TIME(created_at) as payment_time,
                GROUP_CONCAT(id) as payment_ids,
                GROUP_CONCAT(supply_id) as supply_ids,
                SUM(payment_amount) as total_amount,
                COUNT(*) as count
            FROM loan_payments 
            GROUP BY DATE(created_at), TIME(created_at)
            HAVING total_amount BETWEEN 15000 AND 25000
            ORDER BY created_at DESC
        ''')
        grouped = cursor_backup.fetchall()
        
        if grouped:
            for group in grouped:
                total = float(group['total_amount'])
                print(f"  {group['payment_day']} {group['payment_time']}: {total:.2f} Р ({group['count']} погашений)")
                print(f"    ID: {group['payment_ids']}, Поставки: {group['supply_ids']}")
        else:
            print("  Не найдено групповых погашений на сумму 15000-25000 Р")
        
        conn_current.close()
    
    conn_backup.close()

if __name__ == "__main__":
    check_backup_loans()

