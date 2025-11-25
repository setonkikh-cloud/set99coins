#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка заказа ID 1 из старой базы
"""

import sqlite3
import os

try:
    import fdb
except ImportError:
    print("ОШИБКА: Библиотека fdb не установлена")
    exit(1)

FIREBIRD_DB = r'D:\Dropbox\CURSOR2\SET5.DXDB'
SQLITE_DB = 'dataexpress_clean.db'

# Подключаемся к базам
fb_conn = fdb.connect(dsn=FIREBIRD_DB, user='SYSDBA', password='masterkey', charset='WIN1251')
sqlite_conn = sqlite3.connect(SQLITE_DB)

# Получаем заказ ID 1 из старой базы
fb_cursor = fb_conn.cursor()
fb_cursor.execute("""
    SELECT ID, F4, F5, F6, F7, F8, F11, F12, F14, F15, F24, F62, F26
    FROM T1 
    WHERE ID = 1
""")

order = fb_cursor.fetchone()

if order:
    old_id = order[0]
    contractor_id_old = order[1]  # F4 - ID покупателя
    deal_number = order[2]        # F5 - номер сделки
    quantity = order[3]          # F6 - количество
    total_amount = order[4]       # F7 - сумма
    delivery_cost = order[5]     # F8 - доставка
    date = order[6]             # F11 - дата
    payment_status = order[7]    # F12 - статус оплаты
    status = order[8]           # F14 - статус заказа
    ucoin_order_id = order[9]   # F15 - uCoin ID
    tracking_1 = order[10]       # F24 - трекинг
    tracking_2 = order[11]       # F62 - трекинг 2
    notes = order[12]            # F26 - заметки
    
    print("=" * 80)
    print("ЗАКАЗ ID 1 ИЗ СТАРОЙ БАЗЫ (Firebird)")
    print("=" * 80)
    print(f"ID (старый): {old_id}")
    print(f"ID покупателя (старый): {contractor_id_old}")
    print(f"Номер сделки: {deal_number}")
    print(f"Количество: {quantity}")
    print(f"Сумма: {total_amount}")
    print(f"Доставка: {delivery_cost}")
    print(f"Дата: {date}")
    print(f"Статус оплаты: {payment_status}")
    print(f"Статус заказа: {status}")
    print(f"uCoin ID: {ucoin_order_id}")
    print(f"Трекинг (F24): {tracking_1}")
    print(f"Трекинг (F62): {tracking_2}")
    print(f"Заметки: {notes}")
    print()
    
    # Теперь ищем в новой базе
    print("=" * 80)
    print("ПОИСК В НОВОЙ БАЗЕ (SQLite)")
    print("=" * 80)
    
    sqlite_cursor = sqlite_conn.cursor()
    
    # Сначала нужно найти новый ID покупателя по старому ID
    # В новой базе может быть поле old_id или нужно искать по другим признакам
    # Пока просто ищем все заказы покупателя с ID 1 (если он есть)
    
    # Ищем контрагента со старым ID = 1
    sqlite_cursor.execute("SELECT id, login, full_name FROM contractors WHERE id = ?", (contractor_id_old,))
    contractor = sqlite_cursor.fetchone()
    
    if contractor:
        new_contractor_id = contractor[0]
        print(f"✅ Найден покупатель: ID {new_contractor_id}, логин: {contractor[1]}, имя: {contractor[2]}")
        
        # Ищем заказы этого покупателя с номером сделки = deal_number
        sqlite_cursor.execute("""
            SELECT id, item_number, total_amount, created_at, payment_status, status, ucoin_order_id
            FROM orders 
            WHERE contractor_id = ? AND item_number = ?
        """, (new_contractor_id, deal_number))
        
        found_orders = sqlite_cursor.fetchall()
        
        if found_orders:
            print(f"Найдено заказов: {len(found_orders)}")
            for ord in found_orders:
                print(f"   - ID: {ord[0]}, номер сделки: {ord[1]}, сумма: {ord[2]}, дата: {ord[3]}, оплата: {ord[4]}, статус: {ord[5]}, uCoin: {ord[6]}")
        else:
            print(f"Заказ НЕ найден в новой базе!")
            print(f"   Искали: покупатель ID {new_contractor_id}, номер сделки {deal_number}")
            
            # Попробуем найти по uCoin ID
            if ucoin_order_id:
                sqlite_cursor.execute("SELECT id, contractor_id, item_number FROM orders WHERE ucoin_order_id = ?", (str(ucoin_order_id),))
                ucoin_order = sqlite_cursor.fetchone()
                if ucoin_order:
                    print(f"   НО найден заказ по uCoin ID {ucoin_order_id}: ID {ucoin_order[0]}, покупатель {ucoin_order[1]}, сделка {ucoin_order[2]}")
    else:
        print(f"Покупатель со старым ID {contractor_id_old} НЕ найден в новой базе!")
        print("   Это означает, что покупатель не был мигрирован или имеет другой ID")
    
else:
    print("Заказ ID 1 не найден в старой базе!")

fb_conn.close()
sqlite_conn.close()

