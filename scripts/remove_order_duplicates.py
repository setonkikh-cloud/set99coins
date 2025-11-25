#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Удаление дубликатов заказов
Оставляет самый новый заказ из группы дубликатов
"""

import sqlite3
import sys

def remove_duplicates(dry_run=True):
    db_file = 'dataexpress_clean.db'
    
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    print("Ищем дубликаты...")
    
    # Находим все группы дубликатов
    cursor.execute('''
        SELECT contractor_id, item_number, COUNT(*) as cnt, GROUP_CONCAT(id ORDER BY id DESC) as order_ids
        FROM orders
        WHERE item_number IS NOT NULL AND item_number != ''
        GROUP BY contractor_id, item_number
        HAVING COUNT(*) > 1
        ORDER BY cnt DESC
    ''')
    
    duplicates = cursor.fetchall()
    if not duplicates:
        print("Дубликатов не найдено!")
        conn.close()
        return
    
    print(f"\nНайдено групп с дубликатами: {len(duplicates)}")
    total_duplicates = sum(dup['cnt'] - 1 for dup in duplicates)
    print(f"Всего записей для удаления: {total_duplicates}")
    
    to_delete = []
    
    for dup in duplicates:
        order_ids_str = dup['order_ids']
        order_ids = [int(x) for x in order_ids_str.split(',')]
        
        # Анализируем каждый заказ и выбираем самый полезный (с наибольшим количеством данных)
        orders_data = []
        for oid in order_ids:
            cursor.execute('''
                SELECT id, quantity, coin_value, total_amount,
                       (SELECT COUNT(*) FROM order_items WHERE order_id = ?) as items_count,
                       contractor_id, created_at
                FROM orders 
                WHERE id = ?
            ''', (oid, oid))
            
            order = cursor.fetchone()
            if order:
                # Вычисляем "полезность" заказа
                score = 0
                if order['quantity'] and order['quantity'] > 0:
                    score += 10
                if order['coin_value'] and order['coin_value'] > 0:
                    score += 10
                if order['total_amount'] and order['total_amount'] > 0:
                    score += 10
                if order['items_count'] and order['items_count'] > 0:
                    score += 20 * order['items_count']  # Позиции очень важны
                if order['contractor_id']:
                    score += 5
                if order['created_at']:
                    score += 2
                
                orders_data.append({
                    'id': order['id'],
                    'score': score
                })
        
        # Сортируем по полезности (от большего к меньшему)
        orders_data.sort(key=lambda x: x['score'], reverse=True)
        
        # Оставляем самый полезный
        keep_id = orders_data[0]['id'] if orders_data else order_ids[0]
        delete_ids = [od['id'] for od in orders_data[1:]] if orders_data else order_ids[1:]
        
        for del_id in delete_ids:
            to_delete.append((del_id, dup['contractor_id'], dup['item_number'], keep_id))
    
    print(f"\nБудет удалено {len(to_delete)} заказов")
    print("\nПримеры удаляемых записей:")
    for i, (del_id, contractor_id, item_number, keep_id) in enumerate(to_delete[:10], 1):
        print(f"{i}. Заказ {del_id} (contractor_id={contractor_id}, item_number={item_number}) - оставляем {keep_id}")
    
    if dry_run:
        print("\n" + "="*60)
        print("РЕЖИМ ПРОВЕРКИ (dry_run=True)")
        print("Для реального удаления запустите с dry_run=False")
        print("="*60)
        conn.close()
        return
    
    print("\n" + "="*60)
    print("ВНИМАНИЕ: Начинаем удаление!")
    print("="*60)
    
    # Удаляем позиции заказов сначала
    print("\nУдаляем позиции заказов (order_items)...")
    deleted_items = 0
    for del_id, _, _, _ in to_delete:
        cursor.execute('DELETE FROM order_items WHERE order_id = ?', (del_id,))
        deleted_items += cursor.rowcount
    
    print(f"Удалено позиций: {deleted_items}")
    
    # Удаляем заказы
    print("\nУдаляем дубликаты заказов...")
    deleted_orders = 0
    for del_id, _, _, _ in to_delete:
        cursor.execute('DELETE FROM orders WHERE id = ?', (del_id,))
        if cursor.rowcount > 0:
            deleted_orders += 1
    
    conn.commit()
    print(f"Удалено заказов: {deleted_orders}")
    
    conn.close()
    print("\nГотово!")

if __name__ == '__main__':
    dry_run = len(sys.argv) > 1 and sys.argv[1] == '--execute'
    remove_duplicates(dry_run=not dry_run)

