#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка заказов в резервной копии для понимания исходного состояния
"""

import sqlite3
import os
import glob

def check_backup():
    # Находим последнюю резервную копию
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backups_db')
    backups = glob.glob(os.path.join(backup_dir, 'ВАЖНО_быстрая_копия_*.db'))
    if not backups:
        print("[ERROR] Резервные копии не найдены")
        return
    
    latest_backup = max(backups, key=os.path.getmtime)
    print(f"[INFO] Используем резервную копию: {os.path.basename(latest_backup)}")
    
    conn = sqlite3.connect(latest_backup)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Находим контрагентов
    cursor.execute('SELECT id, login FROM contractors WHERE login IN ("Mindprison", "Alex_Buch")')
    contractors = {row['login']: row['id'] for row in cursor.fetchall()}
    
    mindprison_id = contractors.get('Mindprison')
    alex_buch_id = contractors.get('Alex_Buch')
    
    print(f"\n[INFO] Mindprison ID: {mindprison_id}")
    print(f"[INFO] Alex_Buch ID: {alex_buch_id}")
    
    # Проверяем заказы в резервной копии
    print("\n[RESERVE BACKUP] Заказы Alex_Buch:")
    cursor.execute('''
        SELECT COUNT(*) as count
        FROM orders
        WHERE contractor_id = ?
    ''', (alex_buch_id,))
    
    alex_count = cursor.fetchone()['count']
    print(f"  Всего заказов: {alex_count}")
    
    if alex_count > 0:
        cursor.execute('''
            SELECT 
                id, item_number, ucoin_order_id, created_at
            FROM orders
            WHERE contractor_id = ?
            ORDER BY id
            LIMIT 20
        ''', (alex_buch_id,))
        
        orders = cursor.fetchall()
        print(f"  Примеры заказов (первые 20):")
        for order in orders:
            print(f"    ID {order['id']}: сделка №{order['item_number']}, uCoin: {order['ucoin_order_id']}")
    
    print("\n[RESERVE BACKUP] Заказы Mindprison:")
    cursor.execute('''
        SELECT COUNT(*) as count
        FROM orders
        WHERE contractor_id = ?
    ''', (mindprison_id,))
    
    mind_count = cursor.fetchone()['count']
    print(f"  Всего заказов: {mind_count}")
    
    conn.close()
    print("\n[INFO] Это исходное состояние ДО исправления")

if __name__ == '__main__':
    check_backup()



