#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление заказа 40461 - привязка к поставке №438
"""

import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def fix_order_40461():
    """Исправить заказ 40461 - привязать к поставке №438"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Находим поставку №438
    cursor.execute('''
        SELECT ROWID, supply_number, total_coins, total_amount
        FROM supplies
        WHERE supply_number = '438'
    ''')
    supply = cursor.fetchone()
    
    if not supply:
        print("Поставка №438 не найдена!")
        conn.close()
        return False
    
    supply_id = supply['ROWID'] if hasattr(supply, 'keys') else supply[0]
    supply_number = supply['supply_number'] if hasattr(supply, 'keys') else supply[1]
    
    print(f"Найдена поставка №{supply_number} (ROWID: {supply_id})")
    print()
    
    # Находим элемент заказа с зарезервированным (supply_id IS NULL)
    cursor.execute('''
        SELECT id, quantity, total_price, coin_description
        FROM order_items
        WHERE order_id = 40461 AND supply_id IS NULL
        ORDER BY quantity DESC
    ''')
    items = cursor.fetchall()
    
    if not items:
        print("Элементы заказа с зарезервированным не найдены!")
        conn.close()
        return False
    
    # Берем элемент с quantity > 0 и total_price > 0
    item = None
    for it in items:
        qty = it['quantity'] if hasattr(it, 'keys') else it[1]
        price = it['total_price'] if hasattr(it, 'keys') else it[2]
        if qty > 0 and price > 0:
            item = it
            break
    
    if not item:
        print("Не найден элемент с quantity > 0 и total_price > 0!")
        conn.close()
        return False
    
    print(f"Найдено элементов с зарезервированным: {len(items)}")
    print("Используем элемент с quantity > 0 и total_price > 0:")
    
    item_id = item['id'] if hasattr(item, 'keys') else item[0]
    quantity = item['quantity'] if hasattr(item, 'keys') else item[1]
    total_price = item['total_price'] if hasattr(item, 'keys') else item[2]
    coin_description = item['coin_description'] if hasattr(item, 'keys') else item[3]
    
    print(f"Найден элемент заказа:")
    print(f"  item_id: {item_id}")
    print(f"  quantity: {quantity}")
    print(f"  total_price: {total_price}")
    print(f"  coin_description: {coin_description}")
    print()
    
    # Обновляем элемент, привязывая к поставке
    print("Обновляю элемент заказа...")
    cursor.execute('''
        UPDATE order_items
        SET supply_id = ?,
            coin_description = ?
        WHERE id = ? AND order_id = 40461
    ''', (supply_id, f"Поставка №{supply_number}", item_id))
    
    if cursor.rowcount > 0:
        conn.commit()
        print(f"[OK] Элемент успешно обновлен! Привязан к поставке №{supply_number} (ROWID: {supply_id})")
        
        # Пересчитываем статистику заказа
        print("\nПересчитываю статистику заказа...")
        cursor.execute('''
            UPDATE orders
            SET quantity = (
                SELECT COALESCE(SUM(quantity), 0)
                FROM order_items
                WHERE order_id = 40461 AND supply_id IS NOT NULL
            ),
            coin_value = (
                SELECT COALESCE(SUM(total_price), 0)
                FROM order_items
                WHERE order_id = 40461 AND supply_id IS NOT NULL
            )
            WHERE id = 40461
        ''')
        conn.commit()
        print("[OK] Статистика заказа обновлена")
        
        # Проверяем результат
        cursor.execute('''
            SELECT oi.id, oi.supply_id, oi.quantity, oi.total_price, oi.coin_description,
                   s.supply_number
            FROM order_items oi
            LEFT JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE oi.order_id = 40461 AND oi.quantity > 0
        ''')
        updated_item = cursor.fetchone()
        
        print("\n" + "=" * 60)
        print("РЕЗУЛЬТАТ:")
        print("=" * 60)
        if hasattr(updated_item, 'keys'):
            print(f"item_id: {updated_item['id']}")
            print(f"supply_id: {updated_item['supply_id']}")
            print(f"Поставка №{updated_item['supply_number']}")
            print(f"quantity: {updated_item['quantity']}")
            print(f"total_price: {updated_item['total_price']}")
            print(f"coin_description: {updated_item['coin_description']}")
        else:
            print(f"item_id: {updated_item[0]}")
            print(f"supply_id: {updated_item[1]}")
            print(f"Поставка №{updated_item[5]}")
            print(f"quantity: {updated_item[2]}")
            print(f"total_price: {updated_item[3]}")
            print(f"coin_description: {updated_item[4]}")
        
        conn.close()
        return True
    else:
        print("Ошибка: элемент не был обновлен")
        conn.close()
        return False

if __name__ == '__main__':
    print("=" * 60)
    print("ИСПРАВЛЕНИЕ ЗАКАЗА 40461")
    print("=" * 60)
    print()
    
    if fix_order_40461():
        print("\n[OK] Заказ успешно исправлен!")
        print("\nТеперь заказ привязан к поставке №438.")
        print("Информация по займам, комиссионным и поставкам должна обновиться.")
    else:
        print("\n[ERROR] Ошибка при исправлении заказа")
        sys.exit(1)

