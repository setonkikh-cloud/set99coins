#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка заказа ID 2 из старой базы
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

# Получаем заказ ID 2 из старой базы
fb_cursor = fb_conn.cursor()
fb_cursor.execute("""
    SELECT ID, F4, F5, F6, F7, F8, F11, F12, F14, F15, F24, F62, F26
    FROM T1 
    WHERE ID = 2
""")

order = fb_cursor.fetchone()

if order:
    old_id = order[0]
    contractor_id_old = order[1]
    deal_number = order[2]
    quantity = order[3]
    total_amount = order[4]
    delivery_cost = order[5]
    date = order[6]
    payment_status = order[7]
    status = order[8]
    ucoin_order_id = order[9]
    tracking_1 = order[10]
    tracking_2 = order[11]
    notes = order[12]
    
    print("=" * 80)
    print("ЗАКАЗ ID 2 ИЗ СТАРОЙ БАЗЫ")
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
    print(f"Трекинг: {tracking_1 or tracking_2}")
    print()
    
    # Проверяем в новой базе по uCoin ID
    sqlite_cursor = sqlite_conn.cursor()
    
    if ucoin_order_id:
        sqlite_cursor.execute("SELECT id, contractor_id, item_number FROM orders WHERE ucoin_order_id = ?", (str(ucoin_order_id),))
        found = sqlite_cursor.fetchone()
        if found:
            print(f"Найден в новой базе по uCoin ID {ucoin_order_id}")
            print(f"   ID в новой базе: {found[0]}, покупатель: {found[1]}, сделка: {found[2]}")
        else:
            print(f"НЕ найден в новой базе по uCoin ID {ucoin_order_id}")
            print(f"   Нужно проверить вручную: покупатель {contractor_id_old}, сделка {deal_number}")
    else:
        print("Нет uCoin ID для поиска")
        print(f"   Нужно проверить вручную: покупатель {contractor_id_old}, сделка {deal_number}")
    
else:
    print("Заказ ID 2 не найден в старой базе!")

fb_conn.close()
sqlite_conn.close()

