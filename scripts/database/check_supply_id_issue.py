#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Проверяем поставку V3 по ROWID и id
print("="*80)
print("ПРОВЕРКА ПОСТАВКИ V3")
print("="*80)

cursor.execute('SELECT ROWID, id, supply_number, supplier_id FROM supplies WHERE ROWID = 435')
supply = cursor.fetchone()
print(f'По ROWID=435: ROWID={supply[0]}, id={supply[1]}, номер={supply[2]}, supplier={supply[3]}')

if supply[1]:  # Если id не NULL
    cursor.execute('SELECT ROWID, id, supply_number FROM supplies WHERE id = ?', (supply[1],))
    supply_by_id = cursor.fetchone()
    print(f'По id={supply[1]}: ROWID={supply_by_id[0]}, id={supply_by_id[1]}, номер={supply_by_id[2]}')

# Проверяем order_items для поставки V3
print("\n" + "="*80)
print("ПРОВЕРКА ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
print("="*80)

# По ROWID
cursor.execute('SELECT COUNT(*), COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = 435')
result = cursor.fetchone()
print(f'По supply_id=435 (ROWID): записей={result[0]}, комиссия={result[1]} руб.')

# По id (если id не NULL)
if supply[1]:
    cursor.execute('SELECT COUNT(*), COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = ?', (supply[1],))
    result2 = cursor.fetchone()
    print(f'По supply_id={supply[1]} (id): записей={result2[0]}, комиссия={result2[1]} руб.')

# Проверяем, какие supply_id используются в order_items
print("\n" + "="*80)
print("АНАЛИЗ SUPPLY_ID В ORDER_ITEMS")
print("="*80)
cursor.execute('SELECT DISTINCT supply_id, COUNT(*) as cnt FROM order_items WHERE supply_id IS NOT NULL GROUP BY supply_id LIMIT 10')
supplies_in_items = cursor.fetchall()
print("Примеры supply_id в order_items:")
for s in supplies_in_items:
    # Проверяем, что это за поставка
    cursor.execute('SELECT ROWID, id, supply_number FROM supplies WHERE ROWID = ? OR id = ?', (s[0], s[0]))
    sup = cursor.fetchone()
    if sup:
        print(f'  supply_id={s[0]}: {s[1]} записей -> поставка ROWID={sup[0]}, id={sup[1]}, номер={sup[2]}')
    else:
        print(f'  supply_id={s[0]}: {s[1]} записей -> поставка НЕ НАЙДЕНА!')

conn.close()


# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Проверяем поставку V3 по ROWID и id
print("="*80)
print("ПРОВЕРКА ПОСТАВКИ V3")
print("="*80)

cursor.execute('SELECT ROWID, id, supply_number, supplier_id FROM supplies WHERE ROWID = 435')
supply = cursor.fetchone()
print(f'По ROWID=435: ROWID={supply[0]}, id={supply[1]}, номер={supply[2]}, supplier={supply[3]}')

if supply[1]:  # Если id не NULL
    cursor.execute('SELECT ROWID, id, supply_number FROM supplies WHERE id = ?', (supply[1],))
    supply_by_id = cursor.fetchone()
    print(f'По id={supply[1]}: ROWID={supply_by_id[0]}, id={supply_by_id[1]}, номер={supply_by_id[2]}')

# Проверяем order_items для поставки V3
print("\n" + "="*80)
print("ПРОВЕРКА ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
print("="*80)

# По ROWID
cursor.execute('SELECT COUNT(*), COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = 435')
result = cursor.fetchone()
print(f'По supply_id=435 (ROWID): записей={result[0]}, комиссия={result[1]} руб.')

# По id (если id не NULL)
if supply[1]:
    cursor.execute('SELECT COUNT(*), COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = ?', (supply[1],))
    result2 = cursor.fetchone()
    print(f'По supply_id={supply[1]} (id): записей={result2[0]}, комиссия={result2[1]} руб.')

# Проверяем, какие supply_id используются в order_items
print("\n" + "="*80)
print("АНАЛИЗ SUPPLY_ID В ORDER_ITEMS")
print("="*80)
cursor.execute('SELECT DISTINCT supply_id, COUNT(*) as cnt FROM order_items WHERE supply_id IS NOT NULL GROUP BY supply_id LIMIT 10')
supplies_in_items = cursor.fetchall()
print("Примеры supply_id в order_items:")
for s in supplies_in_items:
    # Проверяем, что это за поставка
    cursor.execute('SELECT ROWID, id, supply_number FROM supplies WHERE ROWID = ? OR id = ?', (s[0], s[0]))
    sup = cursor.fetchone()
    if sup:
        print(f'  supply_id={s[0]}: {s[1]} записей -> поставка ROWID={sup[0]}, id={sup[1]}, номер={sup[2]}')
    else:
        print(f'  supply_id={s[0]}: {s[1]} записей -> поставка НЕ НАЙДЕНА!')

conn.close()


