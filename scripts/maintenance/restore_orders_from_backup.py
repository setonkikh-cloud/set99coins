#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Попытка восстановить испорченные заказы из резервной копии"""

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

if not backup_files:
    print("Резервные копии БД не найдены!")
    print("Проверьте папки backups/ или old_archives/")
    exit(1)

print(f"Найдены резервные копии: {backup_files}")
print("\nВыберите файл для восстановления:")

# Проверяем заказы в основной БД
main_db = 'dataexpress_clean.db'
order_ids = [40408, 40407, 40406]

print(f"\nПроверяем заказы {order_ids} в основной БД...")
conn = sqlite3.connect(main_db)
conn.row_factory = sqlite3.Row
cursor = conn.cursor()

for order_id in order_ids:
    cursor.execute('SELECT id, contractor_id, quantity, coin_value, total_amount, created_at FROM orders WHERE id = ?', (order_id,))
    order = cursor.fetchone()
    if order:
        print(f"Заказ {order_id}: contractor_id={order['contractor_id']}, quantity={order['quantity']}, coin_value={order['coin_value']}, total_amount={order['total_amount']}, created={order['created_at']}")

conn.close()

print("\nДля восстановления данных нужно:")
print("1. Найти резервную копию БД, сделанную ДО порчи этих заказов")
print("2. Извлечь данные из резервной копии")
print("3. Обновить заказы в основной БД")



