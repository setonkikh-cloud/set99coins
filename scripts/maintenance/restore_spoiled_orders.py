#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Восстановление испорченных заказов из резервной копии"""

import sqlite3
import os
from datetime import datetime

# Ищем резервные копии
backup_files = []
for f in os.listdir('.'):
    if f.endswith('.db') and 'backup' in f.lower():
        backup_files.append(f)
    if f.endswith('.db.backup'):
        backup_files.append(f)

# Проверяем папки с резервными копиями
backup_dirs = ['backups_db', 'old_archives/backups', 'old_archives/backup_2025-11-03_07-57-39', 
               'old_archives/backup_2025-11-04_00-35-59', 'backup_before_tracking_improvements_2025-11-03_00-42-52']

for backup_dir in backup_dirs:
    if os.path.exists(backup_dir):
        for f in os.listdir(backup_dir):
            if f.endswith('.db'):
                backup_files.append(os.path.join(backup_dir, f))

print(f"Найдено резервных копий: {len(backup_files)}")
if backup_files:
    print("Список резервных копий:")
    for f in sorted(backup_files)[:10]:  # Показываем первые 10
        if os.path.exists(f):
            size = os.path.getsize(f) / 1024 / 1024
            mtime = datetime.fromtimestamp(os.path.getmtime(f))
            print(f"  - {f} ({size:.2f} MB, {mtime.strftime('%Y-%m-%d %H:%M:%S')})")

# Проверяем заказы в резервных копиях
spoiled_orders = [40408, 40407, 40406]
main_db = 'dataexpress_clean.db'

print(f"\nПроверяем заказы {spoiled_orders} в резервных копиях...")
for backup_file in sorted(backup_files)[:5]:  # Проверяем первые 5 копий
    if not os.path.exists(backup_file):
        continue
    
    try:
        backup_conn = sqlite3.connect(backup_file)
        backup_conn.row_factory = sqlite3.Row
        backup_cursor = backup_conn.cursor()
        
        found_good_data = False
        for order_id in spoiled_orders:
            backup_cursor.execute('''
                SELECT o.id, o.contractor_id, o.quantity, o.coin_value, o.total_amount, o.item_number, o.ucoin_order_id, 
                       o.status, o.payment_status, o.created_at, c.login as contractor_name
                FROM orders o
                LEFT JOIN contractors c ON o.contractor_id = c.id
                WHERE o.id = ?
            ''', (order_id,))
            order = backup_cursor.fetchone()
            
            if order and order['contractor_id'] and order['quantity'] > 0:
                found_good_data = True
                print(f"\n✓ В {backup_file} найдены ХОРОШИЕ данные для заказа {order_id}:")
                print(f"  Контрагент ID: {order['contractor_id']}")
                print(f"  Контрагент: {order['contractor_name']}")
                print(f"  Количество: {order['quantity']}")
                print(f"  Стоимость: {order['coin_value']}")
                print(f"  Итого: {order['total_amount']}")
        
        backup_conn.close()
        
        if found_good_data:
            print(f"\n✓ Резервная копия {backup_file} содержит хорошие данные!")
            print(f"  Можно восстановить заказы из этой копии.")
            
    except Exception as e:
        print(f"Ошибка при проверке {backup_file}: {e}")
        continue

print("\n" + "="*60)
print("Для восстановления нужно:")
print("1. Выбрать резервную копию с хорошими данными")
print("2. Загрузить данные заказов из неё")
print("3. Обновить заказы в основной БД")

