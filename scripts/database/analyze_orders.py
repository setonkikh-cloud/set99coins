#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Анализ заказов для определения правильной логики разделения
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

def analyze_orders():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Находим контрагентов
    cursor.execute('SELECT id, login FROM contractors WHERE login IN ("Mindprison", "Alex_Buch")')
    contractors = {row['login']: row['id'] for row in cursor.fetchall()}
    
    mindprison_id = contractors.get('Mindprison')
    alex_buch_id = contractors.get('Alex_Buch')
    
    print("=" * 80)
    print("АНАЛИЗ ЗАКАЗОВ")
    print("=" * 80)
    
    # Анализируем заказы Alex_Buch
    print("\n[ALEX_BUCH] Анализ заказов:")
    cursor.execute('''
        SELECT 
            COUNT(*) as total,
            COUNT(DISTINCT item_number) as unique_deals,
            MIN(item_number) as min_deal,
            MAX(item_number) as max_deal,
            MIN(created_at) as earliest,
            MAX(created_at) as latest
        FROM orders
        WHERE contractor_id = ?
        AND item_number IS NOT NULL
        AND item_number != ''
    ''', (alex_buch_id,))
    
    alex_stats = cursor.fetchone()
    print(f"  Всего заказов: {alex_stats['total']}")
    print(f"  Уникальных номеров сделок: {alex_stats['unique_deals']}")
    print(f"  Диапазон номеров сделок: {alex_stats['min_deal']} - {alex_stats['max_deal']}")
    print(f"  Период: {alex_stats['earliest']} - {alex_stats['latest']}")
    
    # Показываем примеры заказов Alex_Buch
    cursor.execute('''
        SELECT 
            id, item_number, ucoin_order_id, created_at, status
        FROM orders
        WHERE contractor_id = ?
        AND item_number IS NOT NULL
        ORDER BY CAST(item_number AS INTEGER)
        LIMIT 20
    ''', (alex_buch_id,))
    
    alex_orders = cursor.fetchall()
    print(f"\n  Примеры заказов (первые 20):")
    for order in alex_orders:
        print(f"    ID {order['id']}: сделка №{order['item_number']}, uCoin: {order['ucoin_order_id']}, создан: {order['created_at']}")
    
    # Анализируем заказы Mindprison
    print("\n[MINDPRISON] Анализ заказов:")
    cursor.execute('''
        SELECT 
            COUNT(*) as total,
            COUNT(DISTINCT item_number) as unique_deals,
            MIN(item_number) as min_deal,
            MAX(item_number) as max_deal,
            MIN(created_at) as earliest,
            MAX(created_at) as latest
        FROM orders
        WHERE contractor_id = ?
        AND item_number IS NOT NULL
        AND item_number != ''
    ''', (mindprison_id,))
    
    mind_stats = cursor.fetchone()
    print(f"  Всего заказов: {mind_stats['total']}")
    print(f"  Уникальных номеров сделок: {mind_stats['unique_deals']}")
    print(f"  Диапазон номеров сделок: {mind_stats['min_deal']} - {mind_stats['max_deal']}")
    print(f"  Период: {mind_stats['earliest']} - {mind_stats['latest']}")
    
    # Проверяем пересечения номеров сделок
    print("\n[ПЕРЕСЕЧЕНИЯ] Проверка пересечений номеров сделок:")
    cursor.execute('''
        SELECT 
            a.item_number,
            COUNT(DISTINCT a.contractor_id) as contractor_count,
            GROUP_CONCAT(DISTINCT c.login) as contractors
        FROM orders a
        LEFT JOIN contractors c ON a.contractor_id = c.id
        WHERE a.item_number IS NOT NULL
        AND a.item_number != ''
        AND a.contractor_id IN (?, ?)
        GROUP BY a.item_number
        HAVING contractor_count > 1
        ORDER BY CAST(a.item_number AS INTEGER)
        LIMIT 20
    ''', (mindprison_id, alex_buch_id))
    
    overlaps = cursor.fetchall()
    if overlaps:
        print(f"  Найдено {len(overlaps)} номеров сделок, которые есть у обоих контрагентов:")
        for overlap in overlaps:
            print(f"    Сделка №{overlap['item_number']}: {overlap['contractors']}")
    else:
        print("  Пересечений не найдено")
    
    # Проверяем, есть ли другие признаки
    print("\n[ДОПОЛНИТЕЛЬНАЯ ИНФОРМАЦИЯ] Проверяем другие поля:")
    cursor.execute('''
        SELECT 
            COUNT(DISTINCT ucoin_order_id) as unique_ucoin_ids,
            COUNT(DISTINCT status) as unique_statuses,
            COUNT(DISTINCT DATE(created_at)) as unique_dates
        FROM orders
        WHERE contractor_id = ?
    ''', (alex_buch_id,))
    
    alex_details = cursor.fetchone()
    print(f"  Alex_Buch: уникальных uCoin ID: {alex_details['unique_ucoin_ids']}, статусов: {alex_details['unique_statuses']}, дат: {alex_details['unique_dates']}")
    
    conn.close()
    print("\n" + "=" * 80)

if __name__ == '__main__':
    analyze_orders()



