#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для проверки исправления заказов контрагента Mindprison
"""

import sqlite3
import os

# Путь к базе данных
DB_PATH = 'dataexpress_clean.db'

def get_db_connection():
    """Создать соединение с БД"""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(script_dir, DB_PATH)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def check_mindprison_orders():
    """Проверить заказы контрагентов Mindprison и Alex_Buch"""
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
    
    print(f"[OK] Mindprison: ID {mindprison_id}")
    print(f"[OK] Alex_Buch: ID {alex_buch_id}")
    print("=" * 60)
    
    # Проверяем заказы Mindprison
    cursor.execute('''
        SELECT 
            COUNT(*) as total_count,
            COUNT(CASE WHEN CAST(item_number AS INTEGER) <= 104 THEN 1 END) as deals_104_or_less,
            COUNT(CASE WHEN CAST(item_number AS INTEGER) > 104 THEN 1 END) as deals_more_104
        FROM orders
        WHERE contractor_id = ?
        AND item_number IS NOT NULL
        AND item_number != ''
    ''', (mindprison_id,))
    
    mindprison_stats = cursor.fetchone()
    
    cursor.execute('''
        SELECT 
            o.id,
            o.item_number,
            o.ucoin_order_id,
            o.created_at,
            o.status
        FROM orders o
        WHERE o.contractor_id = ?
        AND o.item_number IS NOT NULL
        AND CAST(o.item_number AS INTEGER) <= 104
        ORDER BY CAST(o.item_number AS INTEGER)
        LIMIT 10
    ''', (mindprison_id,))
    
    mindprison_orders = cursor.fetchall()
    
    print(f"\n[MINDPRISON] Всего заказов: {mindprison_stats['total_count']}")
    print(f"[MINDPRISON] Заказов с номерами сделок <= 104: {mindprison_stats['deals_104_or_less']}")
    print(f"[MINDPRISON] Заказов с номерами сделок > 104: {mindprison_stats['deals_more_104']}")
    
    if mindprison_orders:
        print(f"\n[MINDPRISON] Примеры заказов (первые 10):")
        for order in mindprison_orders:
            print(f"  - ID {order['id']}: сделка №{order['item_number']}, uCoin: {order['ucoin_order_id']}, статус: {order['status']}")
    
    # Проверяем заказы Alex_Buch
    cursor.execute('''
        SELECT 
            COUNT(*) as total_count,
            COUNT(CASE WHEN CAST(item_number AS INTEGER) <= 104 THEN 1 END) as deals_104_or_less,
            COUNT(CASE WHEN CAST(item_number AS INTEGER) > 104 THEN 1 END) as deals_more_104
        FROM orders
        WHERE contractor_id = ?
        AND item_number IS NOT NULL
        AND item_number != ''
    ''', (alex_buch_id,))
    
    alex_buch_stats = cursor.fetchone()
    
    cursor.execute('''
        SELECT 
            o.id,
            o.item_number,
            o.ucoin_order_id,
            o.created_at,
            o.status
        FROM orders o
        WHERE o.contractor_id = ?
        AND o.item_number IS NOT NULL
        AND CAST(o.item_number AS INTEGER) <= 104
        ORDER BY CAST(o.item_number AS INTEGER)
        LIMIT 10
    ''', (alex_buch_id,))
    
    alex_buch_wrong_orders = cursor.fetchall()
    
    print(f"\n[ALEX_BUCH] Всего заказов: {alex_buch_stats['total_count']}")
    print(f"[ALEX_BUCH] Заказов с номерами сделок <= 104: {alex_buch_stats['deals_104_or_less']}")
    print(f"[ALEX_BUCH] Заказов с номерами сделок > 104: {alex_buch_stats['deals_more_104']}")
    
    if alex_buch_wrong_orders:
        print(f"\n[WARNING] У Alex_Buch найдены заказы с номерами сделок <= 104 (первые 10):")
        for order in alex_buch_wrong_orders:
            print(f"  - ID {order['id']}: сделка №{order['item_number']}, uCoin: {order['ucoin_order_id']}, статус: {order['status']}")
    else:
        print(f"\n[OK] У Alex_Buch нет заказов с номерами сделок <= 104")
    
    # Проверяем диапазон номеров сделок
    cursor.execute('''
        SELECT 
            MIN(CAST(item_number AS INTEGER)) as min_deal,
            MAX(CAST(item_number AS INTEGER)) as max_deal
        FROM orders
        WHERE contractor_id = ?
        AND item_number IS NOT NULL
        AND item_number != ''
        AND item_number GLOB '[0-9]*'
    ''', (mindprison_id,))
    
    mindprison_range = cursor.fetchone()
    
    if mindprison_range and mindprison_range['min_deal']:
        print(f"\n[MINDPRISON] Диапазон номеров сделок: {mindprison_range['min_deal']} - {mindprison_range['max_deal']}")
    
    cursor.execute('''
        SELECT 
            MIN(CAST(item_number AS INTEGER)) as min_deal,
            MAX(CAST(item_number AS INTEGER)) as max_deal
        FROM orders
        WHERE contractor_id = ?
        AND item_number IS NOT NULL
        AND item_number != ''
        AND item_number GLOB '[0-9]*'
    ''', (alex_buch_id,))
    
    alex_buch_range = cursor.fetchone()
    
    if alex_buch_range and alex_buch_range['min_deal']:
        print(f"[ALEX_BUCH] Диапазон номеров сделок: {alex_buch_range['min_deal']} - {alex_buch_range['max_deal']}")
    
    # Итоговая проверка
    print("\n" + "=" * 60)
    if mindprison_stats['deals_104_or_less'] > 0 and alex_buch_stats['deals_104_or_less'] == 0:
        print("[OK] ПРОВЕРКА ПРОЙДЕНА: Заказы с номерами сделок <= 104 теперь у Mindprison")
        print("[OK] У Alex_Buch нет заказов с номерами сделок <= 104")
    else:
        print("[WARNING] Требуется дополнительная проверка!")
        if alex_buch_stats['deals_104_or_less'] > 0:
            print(f"[WARNING] У Alex_Buch все еще есть {alex_buch_stats['deals_104_or_less']} заказов с номерами сделок <= 104")
    
    conn.close()

if __name__ == '__main__':
    print("=" * 60)
    print("Проверка исправления заказов Mindprison")
    print("=" * 60)
    check_mindprison_orders()



