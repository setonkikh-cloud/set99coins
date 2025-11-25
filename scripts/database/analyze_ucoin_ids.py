#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Анализ uCoin ID заказов для определения принадлежности
"""

import sqlite3
import os

DB_PATH = 'dataexpress_clean.db'

def get_db_connection():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(script_dir, DB_PATH)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def analyze_ucoin_ids():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Находим контрагентов
    cursor.execute('SELECT id, login FROM contractors WHERE login IN ("Mindprison", "Alex_Buch")')
    contractors = {row['login']: row['id'] for row in cursor.fetchall()}
    
    mindprison_id = contractors.get('Mindprison')
    alex_buch_id = contractors.get('Alex_Buch')
    
    print("=" * 80)
    print("АНАЛИЗ UCOIN ID ЗАКАЗОВ")
    print("=" * 80)
    
    # Получаем все заказы Alex_Buch с их uCoin ID
    print("\n[ALEX_BUCH] Все заказы с uCoin ID:")
    cursor.execute('''
        SELECT 
            o.id,
            o.item_number,
            o.ucoin_order_id,
            o.created_at,
            o.status,
            o.total_amount
        FROM orders o
        WHERE o.contractor_id = ?
        AND o.ucoin_order_id IS NOT NULL
        AND o.ucoin_order_id != ''
        ORDER BY CAST(o.ucoin_order_id AS INTEGER)
    ''', (alex_buch_id,))
    
    alex_orders = cursor.fetchall()
    
    print(f"Всего заказов с uCoin ID: {len(alex_orders)}")
    print("\nСписок всех заказов:")
    print("-" * 80)
    print(f"{'ID заказа':<10} {'№ сделки':<12} {'uCoin ID':<15} {'Дата':<12} {'Сумма':<12}")
    print("-" * 80)
    
    for order in alex_orders:
        print(f"{order['id']:<10} {str(order['item_number'] or '—'):<12} {str(order['ucoin_order_id']):<15} {order['created_at'][:10] if order['created_at'] else '—':<12} {order['total_amount'] or 0:<12}")
    
    # Также выводим только uCoin ID для удобства
    print("\n" + "=" * 80)
    print("ТОЛЬКО UCOIN ID (для копирования):")
    print("=" * 80)
    ucoin_ids = [str(order['ucoin_order_id']) for order in alex_orders if order['ucoin_order_id']]
    print(", ".join(ucoin_ids))
    
    # Сохраняем в файл для удобства
    output_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'alex_buch_orders_ucoin_ids.txt')
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("Заказы Alex_Buch с uCoin ID:\n")
        f.write("=" * 80 + "\n")
        for order in alex_orders:
            f.write(f"ID заказа: {order['id']}, № сделки: {order['item_number']}, uCoin ID: {order['ucoin_order_id']}, Дата: {order['created_at']}\n")
        f.write("\n" + "=" * 80 + "\n")
        f.write("Только uCoin ID:\n")
        f.write(", ".join(ucoin_ids) + "\n")
    
    print(f"\n[INFO] Данные сохранены в файл: {os.path.basename(output_file)}")
    
    # Проверяем заказы Mindprison
    print("\n[MINDPRISON] Текущие заказы:")
    cursor.execute('''
        SELECT COUNT(*) as count
        FROM orders
        WHERE contractor_id = ?
    ''', (mindprison_id,))
    
    mind_count = cursor.fetchone()['count']
    print(f"Всего заказов: {mind_count}")
    
    conn.close()
    print("\n" + "=" * 80)
    print("Следующий шаг: Определите, какие uCoin ID должны быть у Mindprison")
    print("Используйте эти данные для создания правильного скрипта исправления")
    print("=" * 80)

if __name__ == '__main__':
    analyze_ucoin_ids()



