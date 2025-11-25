#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка контрагентов для заказов перед исправлением
"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_contractors():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Ищем контрагентов
    print("=" * 60)
    print("ПОИСК КОНТРАГЕНТОВ")
    print("=" * 60)
    
    cursor.execute('''
        SELECT id, login, full_name 
        FROM contractors 
        WHERE login LIKE '%Толик%' 
           OR login LIKE '%Falcon349%' 
           OR full_name LIKE '%Толик%' 
           OR full_name LIKE '%Falcon349%'
    ''')
    contractors = cursor.fetchall()
    
    print("\nНайденные контрагенты:")
    for c in contractors:
        print(f"  ID: {c['id']}, login: {c['login']}, full_name: {c['full_name']}")
    
    # Проверяем текущее состояние заказов
    print("\n" + "=" * 60)
    print("ТЕКУЩЕЕ СОСТОЯНИЕ ЗАКАЗОВ")
    print("=" * 60)
    
    order_ids = [33669, 33884, 34160, 34323, 34504, 34614, 34791, 34987, 35080]
    
    cursor.execute('''
        SELECT o.id, o.contractor_id, c.login, c.full_name 
        FROM orders o 
        LEFT JOIN contractors c ON o.contractor_id = c.id 
        WHERE o.id IN ({})
        ORDER BY o.id
    '''.format(','.join('?' * len(order_ids))), order_ids)
    
    orders = cursor.fetchall()
    
    print("\nТекущее состояние заказов:")
    for o in orders:
        contractor_name = o['login'] or o['full_name'] or 'НЕ НАЙДЕН'
        print(f"  Заказ {o['id']}: contractor_id={o['contractor_id']}, контрагент: {contractor_name}")
    
    conn.close()

if __name__ == '__main__':
    check_contractors()


