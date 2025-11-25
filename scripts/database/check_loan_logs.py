#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для проверки логов операций с займами"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_loan_logs():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ЛОГИ ОПЕРАЦИЙ С ЗАЙМАМИ (последние 50 записей)")
    print("=" * 80)
    
    # Проверяем, существует ли таблица логов
    cursor.execute('''
        SELECT name FROM sqlite_master WHERE type='table' AND name='loan_operations_log'
    ''')
    table_exists = cursor.fetchone()
    
    if not table_exists:
        print("Таблица loan_operations_log не существует!")
        conn.close()
        return
    
    # Получаем последние логи
    cursor.execute('''
        SELECT 
            id,
            operation_type,
            total_payment_amount,
            supply_id,
            payment_amount,
            operation_details,
            created_at
        FROM loan_operations_log
        ORDER BY created_at DESC, id DESC
        LIMIT 50
    ''')
    
    logs = cursor.fetchall()
    
    if not logs:
        print("Логов не найдено")
        conn.close()
        return
    
    # Группируем по операциям (repay_start/repay_end)
    current_operation = None
    operation_logs = []
    
    for log in logs:
        op_type = log['operation_type']
        if op_type == 'repay_start':
            if current_operation:
                print_operation(current_operation, operation_logs)
            current_operation = log
            operation_logs = [log]
        elif op_type == 'repay_end':
            if current_operation:
                operation_logs.append(log)
                print_operation(current_operation, operation_logs)
                current_operation = None
                operation_logs = []
        else:
            if current_operation:
                operation_logs.append(log)
            else:
                # Логи без операции (старые)
                print_log(log)
    
    if current_operation:
        print_operation(current_operation, operation_logs)
    
    conn.close()

def print_operation(start_log, logs):
    print("\n" + "=" * 80)
    print(f"ОПЕРАЦИЯ ПОГАШЕНИЯ: {start_log['total_payment_amount']} Р")
    print(f"Начало: {start_log['created_at']}")
    print("-" * 80)
    
    # Находим end_log
    end_log = None
    payment_logs = []
    closed_logs = []
    
    for log in logs:
        if log['operation_type'] == 'repay_end':
            end_log = log
        elif log['operation_type'] == 'payment':
            payment_logs.append(log)
        elif log['operation_type'] == 'loan_closed':
            closed_logs.append(log)
    
    if end_log:
        print(f"Завершение: {end_log['created_at']}")
        print(f"Детали: {end_log['operation_details']}")
    
    print(f"\nПогашения по поставкам ({len(payment_logs)} записей):")
    for log in payment_logs:
        supply_id = log['supply_id'] or 'N/A'
        payment = log['payment_amount'] or 0
        details = log['operation_details'] or ''
        print(f"  Поставка {supply_id}: {payment} Р - {details}")
    
    if closed_logs:
        print(f"\nЗакрытые займы ({len(closed_logs)} записей):")
        for log in closed_logs:
            supply_id = log['supply_id'] or 'N/A'
            details = log['operation_details'] or ''
            print(f"  Поставка {supply_id}: {details}")

def print_log(log):
    print(f"\n[{log['created_at']}] {log['operation_type']}: {log['operation_details']}")

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    check_loan_logs()

