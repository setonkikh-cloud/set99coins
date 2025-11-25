#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Проверяем структуру order_items
cursor.execute("PRAGMA table_info(order_items)")
columns = cursor.fetchall()
print("Структура таблицы order_items:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")

# Проверяем данные для поставки V3
print("\n" + "="*80)
print("ДАННЫЕ ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
print("="*80)

cursor.execute('''
    SELECT 
        oi.ROWID, 
        oi.supply_id, 
        oi.quantity, 
        oi.total_price,
        oi.commission_share,
        s.supply_number, 
        s.is_commission, 
        s.commission_percent,
        s.total_amount,
        s.total_coins
    FROM order_items oi 
    LEFT JOIN supplies s ON oi.supply_id = s.ROWID 
    WHERE oi.supply_id = 435 
    LIMIT 5
''')

rows = cursor.fetchall()
print(f"Всего записей в order_items для supply_id=435: {len(rows)}")
print("\nПримеры:")
for r in rows:
    print(f"  ROWID={r[0]}, supply_id={r[1]}, quantity={r[2]}, total_price={r[3]}, commission_share={r[4]}")
    print(f"    Поставка: номер={r[5]}, комиссионная={bool(r[6])}, процент={r[7]}%, сумма={r[8]}, монет={r[9]}")

# Проверяем общую сумму commission_share
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(commission_share), 0), COUNT(*) FROM order_items WHERE supply_id = 435')
result = cursor.fetchone()
print(f"Сумма commission_share: {result[0]} руб. (из {result[1]} записей)")

conn.close()


# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Проверяем структуру order_items
cursor.execute("PRAGMA table_info(order_items)")
columns = cursor.fetchall()
print("Структура таблицы order_items:")
for col in columns:
    print(f"  {col[1]} ({col[2]})")

# Проверяем данные для поставки V3
print("\n" + "="*80)
print("ДАННЫЕ ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
print("="*80)

cursor.execute('''
    SELECT 
        oi.ROWID, 
        oi.supply_id, 
        oi.quantity, 
        oi.total_price,
        oi.commission_share,
        s.supply_number, 
        s.is_commission, 
        s.commission_percent,
        s.total_amount,
        s.total_coins
    FROM order_items oi 
    LEFT JOIN supplies s ON oi.supply_id = s.ROWID 
    WHERE oi.supply_id = 435 
    LIMIT 5
''')

rows = cursor.fetchall()
print(f"Всего записей в order_items для supply_id=435: {len(rows)}")
print("\nПримеры:")
for r in rows:
    print(f"  ROWID={r[0]}, supply_id={r[1]}, quantity={r[2]}, total_price={r[3]}, commission_share={r[4]}")
    print(f"    Поставка: номер={r[5]}, комиссионная={bool(r[6])}, процент={r[7]}%, сумма={r[8]}, монет={r[9]}")

# Проверяем общую сумму commission_share
print("\n" + "="*80)
cursor.execute('SELECT COALESCE(SUM(commission_share), 0), COUNT(*) FROM order_items WHERE supply_id = 435')
result = cursor.fetchone()
print(f"Сумма commission_share: {result[0]} руб. (из {result[1]} записей)")

conn.close()


