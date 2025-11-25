#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Проверяем структуру таблицы supplies
cursor.execute("PRAGMA table_info(supplies)")
columns = cursor.fetchall()
print("Структура таблицы supplies:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")

# Проверяем поставку V3
print("\n" + "="*80)
cursor.execute('SELECT ROWID, supply_number, supplier_id, is_commission, commission_percent FROM supplies WHERE ROWID = 435')
supply = cursor.fetchone()
print(f'Поставка V3: ID={supply[0]}, номер={supply[1]}, supplier_id={supply[2]}, комиссионная={bool(supply[3])}, процент={supply[4]}%')

# Проверяем накопленную комиссию
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = 435')
comm = cursor.fetchone()
print(f'Накопленная комиссия из order_items: {comm[0]} руб.')

# Проверяем выплаты
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(sum_payment), 0) FROM supplier_payments WHERE supplier_id = 4583 AND related_supplies = "V3"')
paid = cursor.fetchone()
print(f'Выплачено по V3: {paid[0]} руб.')

# Проверяем все выплаты комиссионеру
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(sum_payment), 0) FROM supplier_payments WHERE supplier_id = 4583')
all_paid = cursor.fetchone()
print(f'Всего выплачено комиссионеру 4583: {all_paid[0]} руб.')

conn.close()


# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Проверяем структуру таблицы supplies
cursor.execute("PRAGMA table_info(supplies)")
columns = cursor.fetchall()
print("Структура таблицы supplies:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")

# Проверяем поставку V3
print("\n" + "="*80)
cursor.execute('SELECT ROWID, supply_number, supplier_id, is_commission, commission_percent FROM supplies WHERE ROWID = 435')
supply = cursor.fetchone()
print(f'Поставка V3: ID={supply[0]}, номер={supply[1]}, supplier_id={supply[2]}, комиссионная={bool(supply[3])}, процент={supply[4]}%')

# Проверяем накопленную комиссию
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = 435')
comm = cursor.fetchone()
print(f'Накопленная комиссия из order_items: {comm[0]} руб.')

# Проверяем выплаты
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(sum_payment), 0) FROM supplier_payments WHERE supplier_id = 4583 AND related_supplies = "V3"')
paid = cursor.fetchone()
print(f'Выплачено по V3: {paid[0]} руб.')

# Проверяем все выплаты комиссионеру
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(sum_payment), 0) FROM supplier_payments WHERE supplier_id = 4583')
all_paid = cursor.fetchone()
print(f'Всего выплачено комиссионеру 4583: {all_paid[0]} руб.')

conn.close()


