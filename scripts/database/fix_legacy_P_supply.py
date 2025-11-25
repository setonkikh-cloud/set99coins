#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление legacy поставки P:
1. Убираем supplier_id (делаем NULL)
2. Переименовываем "P" в "Legacy"
"""

import sqlite3
from datetime import datetime

DB_PATH = 'dataexpress_clean.db'

print("=" * 80)
print("ИСПРАВЛЕНИЕ LEGACY ПОСТАВКИ P")
print("=" * 80)

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Проверяем текущее состояние
cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE supply_number = "P"')
row = cursor.fetchone()

if not row:
    print("Поставка P не найдена!")
    conn.close()
    exit(1)

supply_id = row[0]
old_supplier_id = row[2]

print(f"\nТекущее состояние:")
print(f"  ID поставки: {supply_id}")
print(f"  Номер: P")
print(f"  Поставщик ID: {old_supplier_id}")

# Выполняем изменения
print("\nВыполняем изменения...")

# 1. Убираем supplier_id
cursor.execute('UPDATE supplies SET supplier_id = NULL WHERE supply_number = "P"')
print("  1. supplier_id установлен в NULL")

# 2. Переименовываем "P" в "Legacy"
cursor.execute('UPDATE supplies SET supply_number = "Legacy" WHERE supply_number = "P"')
print("  2. Поставка переименована: P -> Legacy")

# Сохраняем изменения
conn.commit()

# Проверяем результат
cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE ROWID = ?', (supply_id,))
new_row = cursor.fetchone()

print(f"\nРезультат:")
print(f"  ID поставки: {new_row[0]}")
print(f"  Номер: {new_row[1]}")
print(f"  Поставщик ID: {new_row[2]}")

# Проверяем, сколько заказов затронуто
cursor.execute('SELECT COUNT(*) FROM order_items WHERE supply_id = ?', (supply_id,))
items_count = cursor.fetchone()[0]

print(f"\nЗатронуто позиций в заказах: {items_count}")
print("\nИзменения применены успешно!")

conn.close()


# -*- coding: utf-8 -*-
"""
Исправление legacy поставки P:
1. Убираем supplier_id (делаем NULL)
2. Переименовываем "P" в "Legacy"
"""

import sqlite3
from datetime import datetime

DB_PATH = 'dataexpress_clean.db'

print("=" * 80)
print("ИСПРАВЛЕНИЕ LEGACY ПОСТАВКИ P")
print("=" * 80)

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Проверяем текущее состояние
cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE supply_number = "P"')
row = cursor.fetchone()

if not row:
    print("Поставка P не найдена!")
    conn.close()
    exit(1)

supply_id = row[0]
old_supplier_id = row[2]

print(f"\nТекущее состояние:")
print(f"  ID поставки: {supply_id}")
print(f"  Номер: P")
print(f"  Поставщик ID: {old_supplier_id}")

# Выполняем изменения
print("\nВыполняем изменения...")

# 1. Убираем supplier_id
cursor.execute('UPDATE supplies SET supplier_id = NULL WHERE supply_number = "P"')
print("  1. supplier_id установлен в NULL")

# 2. Переименовываем "P" в "Legacy"
cursor.execute('UPDATE supplies SET supply_number = "Legacy" WHERE supply_number = "P"')
print("  2. Поставка переименована: P -> Legacy")

# Сохраняем изменения
conn.commit()

# Проверяем результат
cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE ROWID = ?', (supply_id,))
new_row = cursor.fetchone()

print(f"\nРезультат:")
print(f"  ID поставки: {new_row[0]}")
print(f"  Номер: {new_row[1]}")
print(f"  Поставщик ID: {new_row[2]}")

# Проверяем, сколько заказов затронуто
cursor.execute('SELECT COUNT(*) FROM order_items WHERE supply_id = ?', (supply_id,))
items_count = cursor.fetchone()[0]

print(f"\nЗатронуто позиций в заказах: {items_count}")
print("\nИзменения применены успешно!")

conn.close()


