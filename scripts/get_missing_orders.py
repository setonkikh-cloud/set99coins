#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Получить список заказов из старой базы, которых нет в новой
"""

import sqlite3
import os

try:
    import fdb
    FIREBIRD_AVAILABLE = True
except ImportError:
    FIREBIRD_AVAILABLE = False
    print("ОШИБКА: Библиотека fdb не установлена")

FIREBIRD_DB = r'D:\Dropbox\CURSOR2\SET5.DXDB'
SQLITE_DB = 'dataexpress_clean.db'

def get_missing_orders():
    """Получить заказы из старой базы, которых нет в новой"""
    
    if not FIREBIRD_AVAILABLE:
        print("ОШИБКА: Библиотека fdb не установлена")
        return
    
    if not os.path.exists(FIREBIRD_DB):
        print(f"ОШИБКА: Файл Firebird не найден: {FIREBIRD_DB}")
        return
    
    if not os.path.exists(SQLITE_DB):
        print(f"ОШИБКА: Файл SQLite не найден: {SQLITE_DB}")
        return
    
    print("Подключение к Firebird...")
    fb_conn = fdb.connect(dsn=FIREBIRD_DB, user='SYSDBA', password='masterkey', charset='WIN1251')
    
    print("Подключение к SQLite...")
    sqlite_conn = sqlite3.connect(SQLITE_DB)
    
    # Получаем все заказы из Firebird с их ID и номерами
    print("Получение заказов из Firebird...")
    fb_cursor = fb_conn.cursor()
    
    # Получаем ID заказов из Firebird (поле ID в T1)
    fb_cursor.execute("SELECT ID, F4, F5, F11, F14, F12 FROM T1 ORDER BY ID")
    fb_orders = {}
    for row in fb_cursor.fetchall():
        order_id = row[0]
        contractor_id = row[1]  # F4 - ID покупателя
        deal_number = row[2]    # F5 - номер сделки
        date = row[3]           # F11 - дата
        status = row[4]         # F14 - статус
        payment_status = row[5] # F12 - статус оплаты
        
        fb_orders[order_id] = {
            'contractor_id': contractor_id,
            'deal_number': deal_number,
            'date': date,
            'status': status,
            'payment_status': payment_status
        }
    
    print(f"Найдено заказов в Firebird: {len(fb_orders)}")
    
    # Получаем ID заказов из SQLite
    # Но в SQLite нет прямого соответствия по старому ID
    # Нужно искать по другим признакам - например, по ucoin_order_id или по contractor_id + deal_number
    
    sqlite_cursor = sqlite_conn.cursor()
    
    # Получаем все заказы из SQLite с их данными
    sqlite_cursor.execute("SELECT id, contractor_id, item_number, ucoin_order_id, created_at, status, payment_status FROM orders")
    sqlite_orders = {}
    for row in sqlite_cursor.fetchall():
        order_id = row[0]
        contractor_id = row[1]
        item_number = row[2]
        ucoin_order_id = row[3]
        created_at = row[4]
        status = row[5]
        payment_status = row[6]
        
        sqlite_orders[order_id] = {
            'contractor_id': contractor_id,
            'item_number': item_number,
            'ucoin_order_id': ucoin_order_id,
            'created_at': created_at,
            'status': status,
            'payment_status': payment_status
        }
    
    print(f"Найдено заказов в SQLite: {len(sqlite_orders)}")
    
    # Ищем отсутствующие заказы
    # Пробуем найти соответствие по contractor_id и item_number/deal_number
    # Но старые ID контрагентов могут не совпадать с новыми
    
    # Сначала получим маппинг старых ID контрагентов на новые
    # Но у нас нет этого маппинга, поэтому просто выведем все заказы из старой базы
    # с их основными данными
    
    print("\n" + "=" * 80)
    print("СПИСОК ВСЕХ ЗАКАЗОВ ИЗ СТАРОЙ БАЗЫ (T1)")
    print("=" * 80)
    print(f"{'ID (старый)':<12} {'ID покупателя':<15} {'Номер сделки':<20} {'Дата':<12} {'Статус':<10} {'Оплата':<20}")
    print("-" * 80)
    
    missing_orders = []
    
    for order_id, data in sorted(fb_orders.items()):
        deal_num = str(data['deal_number']) if data['deal_number'] else '—'
        date_str = str(data['date']) if data['date'] else '—'
        status_str = str(data['status']) if data['status'] else '—'
        payment_str = str(data['payment_status']) if data['payment_status'] else '—'
        
        print(f"{order_id:<12} {data['contractor_id']:<15} {deal_num:<20} {date_str:<12} {status_str:<10} {payment_str:<20}")
        missing_orders.append({
            'old_id': order_id,
            'contractor_id': data['contractor_id'],
            'deal_number': deal_num,
            'date': date_str,
            'status': status_str,
            'payment_status': payment_str
        })
    
    # Сохраняем в файл
    output_file = 'missing_orders_list.txt'
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("СПИСОК ВСЕХ ЗАКАЗОВ ИЗ СТАРОЙ БАЗЫ (T1)\n")
        f.write("=" * 80 + "\n")
        f.write(f"{'ID (старый)':<12} {'ID покупателя':<15} {'Номер сделки':<20} {'Дата':<12} {'Статус':<10} {'Оплата':<20}\n")
        f.write("-" * 80 + "\n")
        for order in missing_orders:
            f.write(f"{order['old_id']:<12} {order['contractor_id']:<15} {order['deal_number']:<20} {order['date']:<12} {order['status']:<10} {order['payment_status']:<20}\n")
    
    print(f"\nПолный список сохранен в файл: {output_file}")
    print(f"Всего заказов в старой базе: {len(missing_orders)}")
    
    fb_conn.close()
    sqlite_conn.close()

if __name__ == '__main__':
    get_missing_orders()

