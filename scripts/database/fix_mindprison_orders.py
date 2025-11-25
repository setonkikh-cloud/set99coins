#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для исправления заказов контрагента Mindprison
Все заказы, которые должны принадлежать Mindprison, но сейчас привязаны к Alex_Buch,
будут переназначены обратно на Mindprison
"""

import sqlite3
import os
import sys
from datetime import datetime

# Путь к базе данных
DB_PATH = 'dataexpress_clean.db'

def get_db_connection():
    """Создать соединение с БД"""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(script_dir, DB_PATH)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def fix_mindprison_orders():
    """Исправить заказы контрагента Mindprison"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Находим ID контрагентов
    cursor.execute('SELECT id, login FROM contractors WHERE login IN ("Mindprison", "Alex_Buch")')
    contractors = {row['login']: row['id'] for row in cursor.fetchall()}
    
    mindprison_id = contractors.get('Mindprison')
    alex_buch_id = contractors.get('Alex_Buch')
    
    if not mindprison_id:
        print("[ERROR] Контрагент Mindprison не найден в базе!")
        conn.close()
        return
    
    if not alex_buch_id:
        print("[ERROR] Контрагент Alex_Buch не найден в базе!")
        conn.close()
        return
    
    print(f"[OK] Найден Mindprison: ID {mindprison_id}")
    print(f"[OK] Найден Alex_Buch: ID {alex_buch_id}")
    
    # Находим все заказы Alex_Buch, которые должны быть у Mindprison
    # Критерии: номер сделки <= 104 (последний номер сделки Mindprison)
    cursor.execute('''
        SELECT 
            o.id,
            o.item_number,
            o.ucoin_order_id,
            o.created_at,
            o.contractor_id
        FROM orders o
        WHERE o.contractor_id = ?
        AND (
            o.item_number IS NOT NULL AND 
            CAST(o.item_number AS INTEGER) <= 104
        )
        ORDER BY CAST(o.item_number AS INTEGER)
    ''', (alex_buch_id,))
    
    orders_to_fix = cursor.fetchall()
    
    print(f"\n[INFO] Найдено заказов для исправления: {len(orders_to_fix)}")
    
    if len(orders_to_fix) == 0:
        print("[OK] Нет заказов для исправления")
        conn.close()
        return
    
    # Показываем первые 10 заказов для примера
    print("\n[INFO] Примеры заказов для исправления (первые 10):")
    for i, order in enumerate(orders_to_fix[:10]):
        print(f"  - Заказ ID {order['id']}: сделка №{order['item_number']}, uCoin ID: {order['ucoin_order_id']}, создан: {order['created_at']}")
    if len(orders_to_fix) > 10:
        print(f"  ... и еще {len(orders_to_fix) - 10} заказов")
    
    # Подтверждение
    print(f"\n[WARNING] ВНИМАНИЕ: Будут изменены {len(orders_to_fix)} заказов!")
    
    # Если передан аргумент --yes, автоматически подтверждаем
    auto_confirm = '--yes' in sys.argv or '-y' in sys.argv
    
    if auto_confirm:
        print("[INFO] Автоматическое подтверждение (--yes)")
        confirm = 'yes'
    else:
        try:
            confirm = input("Продолжить? (yes/no): ")
        except (EOFError, KeyboardInterrupt):
            print("\n[CANCELLED] Отменено (нет интерактивного ввода)")
            print("[INFO] Для автоматического подтверждения используйте: python fix_mindprison_orders.py --yes")
            conn.close()
            return
    
    if confirm.lower() != 'yes':
        print("[CANCELLED] Отменено")
        conn.close()
        return
    
    # Исправляем заказы
    fixed_count = 0
    for order in orders_to_fix:
        try:
            cursor.execute('''
                UPDATE orders 
                SET contractor_id = ?, 
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (mindprison_id, order['id']))
            fixed_count += 1
            if fixed_count % 10 == 0:
                print(f"[OK] Исправлено заказов: {fixed_count}/{len(orders_to_fix)}")
        except Exception as e:
            print(f"[ERROR] Ошибка при исправлении заказа ID {order['id']}: {e}")
    
    # Сохраняем изменения
    conn.commit()
    
    # Проверяем результат
    cursor.execute('SELECT COUNT(*) as count FROM orders WHERE contractor_id = ?', (mindprison_id,))
    mindprison_orders_count = cursor.fetchone()['count']
    
    cursor.execute('SELECT COUNT(*) as count FROM orders WHERE contractor_id = ?', (alex_buch_id,))
    alex_buch_orders_count = cursor.fetchone()['count']
    
    print(f"\n[OK] Исправлено заказов: {fixed_count}")
    print(f"[INFO] Теперь у Mindprison заказов: {mindprison_orders_count}")
    print(f"[INFO] Теперь у Alex_Buch заказов: {alex_buch_orders_count}")
    
    conn.close()
    print("\n[OK] Готово!")

if __name__ == '__main__':
    print("=" * 60)
    print("Исправление заказов контрагента Mindprison")
    print("=" * 60)
    fix_mindprison_orders()

