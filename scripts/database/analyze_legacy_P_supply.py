#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Анализ legacy поставки "P" и предложение решения
"""

import sqlite3

DB_PATH = 'dataexpress_clean.db'

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

print("=" * 80)
print("АНАЛИЗ LEGACY ПОСТАВКИ 'P'")
print("=" * 80)

# Находим поставку P
cursor.execute("SELECT ROWID, supply_number, supplier_id, purchase_date, total_coins, total_amount FROM supplies WHERE supply_number = 'P'")
supply_p = cursor.fetchone()

if supply_p:
    print(f"\nПоставка 'P' найдена:")
    print(f"  ID: {supply_p[0]}")
    print(f"  Номер: {supply_p[1]}")
    print(f"  Поставщик: {supply_p[2]}")
    print(f"  Дата закупки: {supply_p[3]}")
    print(f"  Количество монет: {supply_p[4]}")
    print(f"  Сумма: {supply_p[5]}")
    
    # Считаем заказы с этой поставкой
    cursor.execute("""
        SELECT COUNT(DISTINCT order_id) 
        FROM order_items 
        WHERE supply_id = ?
    """, (supply_p[0],))
    
    orders_count = cursor.fetchone()[0]
    
    # Считаем позиции
    cursor.execute("""
        SELECT COUNT(*), SUM(quantity), SUM(total_price)
        FROM order_items 
        WHERE supply_id = ?
    """, (supply_p[0],))
    
    items_data = cursor.fetchone()
    
    print(f"\nСтатистика:")
    print(f"  Заказов с этой поставкой: {orders_count}")
    print(f"  Позиций в составе: {items_data[0]}")
    print(f"  Всего монет: {items_data[1]}")
    print(f"  Всего сумма: {items_data[2]}")
    
    # Заказы с единственной позицией от P
    cursor.execute("""
        SELECT order_id 
        FROM order_items 
        WHERE supply_id = ?
        GROUP BY order_id
        HAVING COUNT(*) = 1
    """, (supply_p[0],))
    
    single_item_orders = [row[0] for row in cursor.fetchall()]
    print(f"  Заказов с единственной позицией от P: {len(single_item_orders)}")
    
    print("\n" + "=" * 80)
    print("РЕКОМЕНДАЦИИ ПО РЕШЕНИЮ")
    print("=" * 80)
    
    print("""
ВАРИАНТ 1: Создать специальную поставку "LEGACY" или "UNKNOWN"
  - Создать новую поставку с названием "LEGACY" или "UNKNOWN"
  - Перевести все заказы с "P" на эту поставку
  - Добавить поле is_legacy в таблицу supplies
  - Плюсы: Четкое разделение, можно фильтровать
  - Минусы: Нужно обновить данные

ВАРИАНТ 2: Оставить supply_id = NULL (зарезервированные позиции)
  - Удалить supply_id из order_items для этих заказов
  - Использовать механизм "зарезервированных" позиций
  - Плюсы: Уже есть в системе, не нужна отдельная поставка
  - Минусы: Потеря связи с поставкой, сложнее учет

ВАРИАНТ 3: Оставить как есть, но пометить поставку P как legacy
  - Добавить поле is_legacy = 1 в supplies для поставки P
  - В интерфейсе показывать как "Legacy поставка"
  - Плюсы: Минимум изменений
  - Минусы: Поставка P остается, но с пометкой

ВАРИАНТ 4: Создать виртуальную поставку "Старые заказы"
  - Создать специальную поставку с supplier_id = NULL
  - Все заказы до определенной даты автоматически идут туда
  - Плюсы: Логично, можно фильтровать по дате
  - Минусы: Нужно определить дату разделения

РЕКОМЕНДАЦИЯ: Вариант 1 + Вариант 3
  - Создать поставку "LEGACY" 
  - Перевести все заказы с "P" на "LEGACY"
  - Пометить обе поставки (P и LEGACY) как is_legacy = 1
  - В интерфейсе показывать как "Legacy заказы (без разбивки по поставкам)"
    """)

else:
    print("Поставка 'P' не найдена!")

conn.close()


# -*- coding: utf-8 -*-
"""
Анализ legacy поставки "P" и предложение решения
"""

import sqlite3

DB_PATH = 'dataexpress_clean.db'

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

print("=" * 80)
print("АНАЛИЗ LEGACY ПОСТАВКИ 'P'")
print("=" * 80)

# Находим поставку P
cursor.execute("SELECT ROWID, supply_number, supplier_id, purchase_date, total_coins, total_amount FROM supplies WHERE supply_number = 'P'")
supply_p = cursor.fetchone()

if supply_p:
    print(f"\nПоставка 'P' найдена:")
    print(f"  ID: {supply_p[0]}")
    print(f"  Номер: {supply_p[1]}")
    print(f"  Поставщик: {supply_p[2]}")
    print(f"  Дата закупки: {supply_p[3]}")
    print(f"  Количество монет: {supply_p[4]}")
    print(f"  Сумма: {supply_p[5]}")
    
    # Считаем заказы с этой поставкой
    cursor.execute("""
        SELECT COUNT(DISTINCT order_id) 
        FROM order_items 
        WHERE supply_id = ?
    """, (supply_p[0],))
    
    orders_count = cursor.fetchone()[0]
    
    # Считаем позиции
    cursor.execute("""
        SELECT COUNT(*), SUM(quantity), SUM(total_price)
        FROM order_items 
        WHERE supply_id = ?
    """, (supply_p[0],))
    
    items_data = cursor.fetchone()
    
    print(f"\nСтатистика:")
    print(f"  Заказов с этой поставкой: {orders_count}")
    print(f"  Позиций в составе: {items_data[0]}")
    print(f"  Всего монет: {items_data[1]}")
    print(f"  Всего сумма: {items_data[2]}")
    
    # Заказы с единственной позицией от P
    cursor.execute("""
        SELECT order_id 
        FROM order_items 
        WHERE supply_id = ?
        GROUP BY order_id
        HAVING COUNT(*) = 1
    """, (supply_p[0],))
    
    single_item_orders = [row[0] for row in cursor.fetchall()]
    print(f"  Заказов с единственной позицией от P: {len(single_item_orders)}")
    
    print("\n" + "=" * 80)
    print("РЕКОМЕНДАЦИИ ПО РЕШЕНИЮ")
    print("=" * 80)
    
    print("""
ВАРИАНТ 1: Создать специальную поставку "LEGACY" или "UNKNOWN"
  - Создать новую поставку с названием "LEGACY" или "UNKNOWN"
  - Перевести все заказы с "P" на эту поставку
  - Добавить поле is_legacy в таблицу supplies
  - Плюсы: Четкое разделение, можно фильтровать
  - Минусы: Нужно обновить данные

ВАРИАНТ 2: Оставить supply_id = NULL (зарезервированные позиции)
  - Удалить supply_id из order_items для этих заказов
  - Использовать механизм "зарезервированных" позиций
  - Плюсы: Уже есть в системе, не нужна отдельная поставка
  - Минусы: Потеря связи с поставкой, сложнее учет

ВАРИАНТ 3: Оставить как есть, но пометить поставку P как legacy
  - Добавить поле is_legacy = 1 в supplies для поставки P
  - В интерфейсе показывать как "Legacy поставка"
  - Плюсы: Минимум изменений
  - Минусы: Поставка P остается, но с пометкой

ВАРИАНТ 4: Создать виртуальную поставку "Старые заказы"
  - Создать специальную поставку с supplier_id = NULL
  - Все заказы до определенной даты автоматически идут туда
  - Плюсы: Логично, можно фильтровать по дате
  - Минусы: Нужно определить дату разделения

РЕКОМЕНДАЦИЯ: Вариант 1 + Вариант 3
  - Создать поставку "LEGACY" 
  - Перевести все заказы с "P" на "LEGACY"
  - Пометить обе поставки (P и LEGACY) как is_legacy = 1
  - В интерфейсе показывать как "Legacy заказы (без разбивки по поставкам)"
    """)

else:
    print("Поставка 'P' не найдена!")

conn.close()


