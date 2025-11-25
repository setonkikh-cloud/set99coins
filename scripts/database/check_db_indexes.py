#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка индексов в базе данных"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

print("=" * 80)
print("ПРОВЕРКА ИНДЕКСОВ В БАЗЕ ДАННЫХ")
print("=" * 80)

# Получаем все индексы
cursor.execute("""
    SELECT 
        m.name as table_name,
        i.name as index_name,
        i.sql
    FROM sqlite_master i
    LEFT JOIN sqlite_master m ON i.tbl_name = m.name
    WHERE i.type = 'index' 
      AND i.name NOT LIKE 'sqlite_%'
      AND m.type = 'table'
    ORDER BY m.name, i.name
""")

indexes = cursor.fetchall()

# Группируем по таблицам
tables_indexes = {}
for table, index_name, sql in indexes:
    if table not in tables_indexes:
        tables_indexes[table] = []
    tables_indexes[table].append((index_name, sql))

# Выводим результаты
for table in sorted(tables_indexes.keys()):
    print(f"\nТаблица: {table}")
    print("-" * 80)
    if tables_indexes[table]:
        for index_name, sql in tables_indexes[table]:
            print(f"  {index_name}")
            if sql:
                print(f"    {sql}")
    else:
        print("  [WARNING] Нет индексов!")

# Проверяем важные таблицы
print("\n" + "=" * 80)
print("РЕКОМЕНДУЕМЫЕ ИНДЕКСЫ ДЛЯ ОПТИМИЗАЦИИ")
print("=" * 80)

recommended_indexes = {
    'orders': [
        ('contractor_id', 'idx_orders_contractor_id'),
        ('status', 'idx_orders_status'),
        ('payment_status', 'idx_orders_payment_status'),
        ('contractor_id, status', 'idx_orders_contractor_status'),
    ],
    'order_items': [
        ('order_id', 'idx_order_items_order_id'),
        ('supply_id', 'idx_order_items_supply_id'),
        ('order_id, supply_id', 'idx_order_items_order_supply'),
    ],
    'supplies': [
        ('supply_number', 'idx_supplies_supply_number'),
        ('supplier_id', 'idx_supplies_supplier_id'),
        ('is_loan', 'idx_supplies_is_loan'),
        ('purchase_date', 'idx_supplies_purchase_date'),
    ],
    'contractors': [
        ('trading_platform_id', 'idx_contractors_trading_platform_id'),
    ],
}

for table, indexes_list in recommended_indexes.items():
    print(f"\nТаблица: {table}")
    for fields, index_name in indexes_list:
        # Проверяем, существует ли индекс
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND name=?", (index_name,))
        exists = cursor.fetchone()
        if exists:
            print(f"  [OK] {index_name} ({fields})")
        else:
            print(f"  [MISSING] {index_name} ({fields}) - РЕКОМЕНДУЕТСЯ ДОБАВИТЬ")

conn.close()

print("\n" + "=" * 80)
print("ПРОВЕРКА ЗАВЕРШЕНА")
print("=" * 80)

