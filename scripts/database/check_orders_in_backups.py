#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Детальная проверка заказов в резервных копиях"""

import sqlite3
import os
from datetime import datetime

spoiled_orders = [40408, 40407, 40406]

# Проверяем самую раннюю резервную копию
backup_file = 'old_archives/backup_2025-11-03_07-57-39/dataexpress_clean.db'

if os.path.exists(backup_file):
    print(f"Проверяем резервную копию: {backup_file}")
    print(f"Дата создания: {datetime.fromtimestamp(os.path.getmtime(backup_file))}")
    
    backup_conn = sqlite3.connect(backup_file)
    backup_conn.row_factory = sqlite3.Row
    backup_cursor = backup_conn.cursor()
    
    for order_id in spoiled_orders:
        print(f"\n{'='*60}")
        print(f"ЗАКАЗ №{order_id}")
        print(f"{'='*60}")
        
        backup_cursor.execute('''
            SELECT o.id, o.contractor_id, o.quantity, o.coin_value, o.total_amount, 
                   o.item_number, o.ucoin_order_id, o.status, o.payment_status, 
                   o.created_at, c.login as contractor_name
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.id
            WHERE o.id = ?
        ''', (order_id,))
        
        order = backup_cursor.fetchone()
        
        if order:
            print(f"OK Заказ найден в резервной копии:")
            print(f"  Контрагент ID: {order['contractor_id']}")
            print(f"  Контрагент: {order['contractor_name']}")
            print(f"  Количество: {order['quantity']}")
            print(f"  Стоимость: {order['coin_value']}")
            print(f"  Итого: {order['total_amount']}")
            print(f"  № сделки: {order['item_number']}")
            print(f"  Статус: {order['status']}")
            print(f"  Оплата: {order['payment_status']}")
            print(f"  Создан: {order['created_at']}")
            
            if order['contractor_id'] and order['quantity'] > 0:
                print(f"  +++ ДАННЫЕ ХОРОШИЕ - МОЖНО ВОССТАНОВИТЬ!")
            else:
                print(f"  XXX Данные уже испорчены в этой копии")
        else:
            print(f"XXX Заказ НЕ НАЙДЕН в этой резервной копии")
            print(f"  Возможно, это новый заказ, созданный с ошибкой")
    
    backup_conn.close()
else:
    print(f"Резервная копия {backup_file} не найдена!")

