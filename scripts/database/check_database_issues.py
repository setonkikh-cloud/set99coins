#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка базы данных на возможные проблемы с привязкой заказов к контрагентам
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

def check_database_issues():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("ПРОВЕРКА БАЗЫ ДАННЫХ НА ПРОБЛЕМЫ")
    print("=" * 80)
    
    # 1. Проверка дублей uCoin ID у разных контрагентов
    print("\n[1] Проверка дублей uCoin ID у разных контрагентов:")
    cursor.execute('''
        SELECT 
            o.ucoin_order_id,
            COUNT(DISTINCT o.contractor_id) as contractor_count,
            GROUP_CONCAT(DISTINCT c.login) as contractors,
            GROUP_CONCAT(DISTINCT o.id) as order_ids
        FROM orders o
        LEFT JOIN contractors c ON o.contractor_id = c.id
        WHERE o.ucoin_order_id IS NOT NULL
        AND o.ucoin_order_id != ''
        GROUP BY o.ucoin_order_id
        HAVING contractor_count > 1
        ORDER BY contractor_count DESC
        LIMIT 20
    ''')
    
    duplicates = cursor.fetchall()
    if duplicates:
        print(f"  [WARNING] Найдено {len(duplicates)} uCoin ID, которые привязаны к разным контрагентам!")
        for dup in duplicates[:10]:
            print(f"    uCoin ID {dup['ucoin_order_id']}: {dup['contractors']} (заказы: {dup['order_ids']})")
        if len(duplicates) > 10:
            print(f"    ... и еще {len(duplicates) - 10}")
    else:
        print("  [OK] Дублей uCoin ID не найдено")
    
    # 2. Проверка контрагентов без заказов (но которые должны их иметь)
    print("\n[2] Контрагенты без заказов:")
    cursor.execute('''
        SELECT 
            c.id,
            c.login,
            c.full_name,
            (SELECT COUNT(*) FROM orders WHERE contractor_id = c.id) as order_count
        FROM contractors c
        WHERE (SELECT COUNT(*) FROM orders WHERE contractor_id = c.id) = 0
        ORDER BY c.login
        LIMIT 20
    ''')
    
    no_orders = cursor.fetchall()
    if no_orders:
        print(f"  [INFO] Найдено {len(no_orders)} контрагентов без заказов:")
        for contractor in no_orders[:10]:
            print(f"    {contractor['login']} (ID: {contractor['id']})")
        if len(no_orders) > 10:
            print(f"    ... и еще {len(no_orders) - 10}")
    else:
        print("  [OK] Все контрагенты имеют заказы")
    
    # 3. Проверка контрагентов с подозрительно большим количеством заказов
    print("\n[3] Контрагенты с большим количеством заказов:")
    cursor.execute('''
        SELECT 
            c.id,
            c.login,
            COUNT(o.id) as order_count,
            MIN(CAST(o.item_number AS INTEGER)) as min_deal,
            MAX(CAST(o.item_number AS INTEGER)) as max_deal,
            COUNT(DISTINCT o.item_number) as unique_deals
        FROM contractors c
        INNER JOIN orders o ON c.id = o.contractor_id
        WHERE o.item_number IS NOT NULL
        AND o.item_number != ''
        AND o.item_number GLOB '[0-9]*'
        GROUP BY c.id, c.login
        HAVING order_count > 50
        ORDER BY order_count DESC
        LIMIT 10
    ''')
    
    many_orders = cursor.fetchall()
    if many_orders:
        print("  [INFO] Контрагенты с большим количеством заказов:")
        for contractor in many_orders:
            gap = contractor['max_deal'] - contractor['min_deal'] + 1
            if contractor['unique_deals'] < gap * 0.8:  # Если есть большие пропуски
                print(f"    {contractor['login']}: {contractor['order_count']} заказов, сделки {contractor['min_deal']}-{contractor['max_deal']} (пропуски!)")
            else:
                print(f"    {contractor['login']}: {contractor['order_count']} заказов, сделки {contractor['min_deal']}-{contractor['max_deal']}")
    
    # 4. Проверка заказов без контрагента
    print("\n[4] Заказы без контрагента:")
    cursor.execute('''
        SELECT COUNT(*) as count
        FROM orders
        WHERE contractor_id IS NULL
    ''')
    
    no_contractor = cursor.fetchone()['count']
    if no_contractor > 0:
        print(f"  [WARNING] Найдено {no_contractor} заказов без контрагента!")
    else:
        print("  [OK] Все заказы имеют контрагента")
    
    # 5. Проверка заказов с одинаковыми номерами сделок у одного контрагента
    print("\n[5] Дубли номеров сделок у одного контрагента:")
    cursor.execute('''
        SELECT 
            c.login,
            o.item_number,
            COUNT(*) as duplicate_count,
            GROUP_CONCAT(o.id) as order_ids
        FROM orders o
        LEFT JOIN contractors c ON o.contractor_id = c.id
        WHERE o.item_number IS NOT NULL
        AND o.item_number != ''
        GROUP BY o.contractor_id, o.item_number
        HAVING duplicate_count > 1
        ORDER BY duplicate_count DESC
        LIMIT 10
    ''')
    
    duplicate_deals = cursor.fetchall()
    if duplicate_deals:
        print(f"  [WARNING] Найдено {len(duplicate_deals)} случаев дублей номеров сделок:")
        for dup in duplicate_deals:
            print(f"    {dup['login']}: сделка №{dup['item_number']} ({dup['duplicate_count']} раз, заказы: {dup['order_ids']})")
    else:
        print("  [OK] Дублей номеров сделок не найдено")
    
    # 6. Статистика по контрагентам
    print("\n[6] Статистика по контрагентам:")
    cursor.execute('''
        SELECT 
            COUNT(DISTINCT c.id) as total_contractors,
            COUNT(DISTINCT CASE WHEN EXISTS (SELECT 1 FROM orders WHERE contractor_id = c.id) THEN c.id END) as contractors_with_orders,
            COUNT(DISTINCT o.id) as total_orders
        FROM contractors c
        LEFT JOIN orders o ON c.id = o.contractor_id
    ''')
    
    stats = cursor.fetchone()
    print(f"  Всего контрагентов: {stats['total_contractors']}")
    print(f"  Контрагентов с заказами: {stats['contractors_with_orders']}")
    print(f"  Всего заказов: {stats['total_orders']}")
    
    # 7. Топ-10 контрагентов по количеству заказов
    print("\n[7] Топ-10 контрагентов по количеству заказов:")
    cursor.execute('''
        SELECT 
            c.login,
            COUNT(o.id) as order_count,
            MIN(o.created_at) as first_order,
            MAX(o.created_at) as last_order
        FROM contractors c
        INNER JOIN orders o ON c.id = o.contractor_id
        GROUP BY c.id, c.login
        ORDER BY order_count DESC
        LIMIT 10
    ''')
    
    top_contractors = cursor.fetchall()
    for i, contractor in enumerate(top_contractors, 1):
        print(f"  {i}. {contractor['login']}: {contractor['order_count']} заказов ({contractor['first_order'][:10]} - {contractor['last_order'][:10]})")
    
    conn.close()
    print("\n" + "=" * 80)
    print("Проверка завершена")
    print("=" * 80)

if __name__ == '__main__':
    check_database_issues()



