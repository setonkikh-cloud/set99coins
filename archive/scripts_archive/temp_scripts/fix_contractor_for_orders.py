#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление контрагента для заказов
Изменяет покупателя с "Толик" (ID: 5184) на "Falcon349" (ID: 4436)
"""

import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def fix_contractor_for_orders():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # ID контрагентов
    old_contractor_id = 5184  # Толик
    new_contractor_id = 4436  # Falcon349
    
    # Список заказов для исправления
    order_ids = [33669, 33884, 34160, 34323, 34504, 34614, 34791, 34987, 35080]
    
    print("=" * 60)
    print("ИСПРАВЛЕНИЕ КОНТРАГЕНТА ДЛЯ ЗАКАЗОВ")
    print("=" * 60)
    print(f"\nСтарый контрагент: ID {old_contractor_id} (Толик)")
    print(f"Новый контрагент: ID {new_contractor_id} (Falcon349)")
    print(f"\nЗаказов для исправления: {len(order_ids)}")
    print(f"ID заказов: {', '.join(map(str, order_ids))}")
    
    # Проверяем текущее состояние
    print("\n" + "-" * 60)
    print("ПРОВЕРКА ТЕКУЩЕГО СОСТОЯНИЯ")
    print("-" * 60)
    
    cursor.execute('''
        SELECT o.id, o.contractor_id, c.login, c.full_name 
        FROM orders o 
        LEFT JOIN contractors c ON o.contractor_id = c.id 
        WHERE o.id IN ({})
        ORDER BY o.id
    '''.format(','.join('?' * len(order_ids))), order_ids)
    
    orders = cursor.fetchall()
    
    print("\nТекущее состояние:")
    for o in orders:
        contractor_name = o['login'] or o['full_name'] or 'НЕ НАЙДЕН'
        status = '[OK]' if o['contractor_id'] == old_contractor_id else '[DIFF]'
        print(f"  {status} Заказ {o['id']}: contractor_id={o['contractor_id']}, контрагент: {contractor_name}")
    
    # Подтверждение
    print("\n" + "-" * 60)
    print("ПОДТВЕРЖДЕНИЕ")
    print("-" * 60)
    print(f"\nБудет изменен contractor_id с {old_contractor_id} на {new_contractor_id}")
    print(f"для {len(order_ids)} заказов.")
    
    response = input("\nПродолжить? (yes/no): ").strip().lower()
    if response != 'yes':
        print("\nОперация отменена.")
        conn.close()
        return False
    
    # Выполняем обновление
    print("\n" + "-" * 60)
    print("ВЫПОЛНЕНИЕ ОБНОВЛЕНИЯ")
    print("-" * 60)
    
    updated_count = 0
    for order_id in order_ids:
        cursor.execute('''
            UPDATE orders 
            SET contractor_id = ? 
            WHERE id = ? AND contractor_id = ?
        ''', (new_contractor_id, order_id, old_contractor_id))
        
        if cursor.rowcount > 0:
            updated_count += 1
            print(f"  [OK] Заказ {order_id}: обновлен")
        else:
            print(f"  [WARNING] Заказ {order_id}: не обновлен (возможно, уже изменен)")
    
    conn.commit()
    
    # Проверяем результат
    print("\n" + "-" * 60)
    print("ПРОВЕРКА РЕЗУЛЬТАТА")
    print("-" * 60)
    
    cursor.execute('''
        SELECT o.id, o.contractor_id, c.login, c.full_name 
        FROM orders o 
        LEFT JOIN contractors c ON o.contractor_id = c.id 
        WHERE o.id IN ({})
        ORDER BY o.id
    '''.format(','.join('?' * len(order_ids))), order_ids)
    
    orders = cursor.fetchall()
    
    print("\nИтоговое состояние:")
    all_correct = True
    for o in orders:
        contractor_name = o['login'] or o['full_name'] or 'НЕ НАЙДЕН'
        is_correct = o['contractor_id'] == new_contractor_id
        status = '[OK]' if is_correct else '[ERROR]'
        if not is_correct:
            all_correct = False
        print(f"  {status} Заказ {o['id']}: contractor_id={o['contractor_id']}, контрагент: {contractor_name}")
    
    conn.close()
    
    if all_correct:
        print(f"\n[OK] Все {updated_count} заказов успешно обновлены!")
        return True
    else:
        print(f"\n[WARNING] Обновлено {updated_count} заказов, но не все соответствуют ожидаемому результату.")
        return False

if __name__ == '__main__':
    print("=" * 60)
    print("ИСПРАВЛЕНИЕ КОНТРАГЕНТА ДЛЯ ЗАКАЗОВ")
    print("=" * 60)
    print()
    
    if fix_contractor_for_orders():
        print("\n[OK] Операция завершена успешно!")
    else:
        print("\n[ERROR] Операция завершена с предупреждениями.")
        sys.exit(1)

