#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def show_detailed_calculation():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    order_id = 40348
    
    print("=" * 80)
    print("ДЕТАЛЬНЫЙ РАСЧЕТ КОМИССИОННЫХ ДЛЯ ЗАКАЗА 40348")
    print("=" * 80)
    print()
    
    # Получаем только комиссионные позиции
    cursor.execute('''
        SELECT 
            oi.ROWID as item_id,
            oi.quantity,
            oi.total_price,
            s.ROWID as supply_id,
            s.supply_number,
            s.is_commission,
            s.commission_percent,
            s.supplier_id,
            c.login as supplier_name
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        LEFT JOIN contractors c ON s.supplier_id = c.ROWID
        WHERE oi.order_id = ?
          AND s.is_commission = 1
          AND s.commission_percent > 0
        ORDER BY s.supply_number
    ''', (order_id,))
    
    items = cursor.fetchall()
    
    if not items:
        print("В заказе нет комиссионных поставок!")
        return
    
    total_commission = 0.0
    
    print("КОМИССИОННЫЕ ПОСТАВКИ В ЗАКАЗЕ:")
    print("-" * 80)
    print()
    
    for i, item in enumerate(items, 1):
        supply_num = item['supply_number'] or 'Без номера'
        quantity = item['quantity'] or 0
        total_price = float(item['total_price']) if item['total_price'] else 0.0
        commission_percent = float(item['commission_percent']) if item['commission_percent'] else 0.0
        supplier_name = item['supplier_name'] or 'Неизвестно'
        
        # Расчет комиссионных
        commission_amount = (total_price * commission_percent) / 100.0
        total_commission += commission_amount
        
        print(f"{i}. Поставка: {supply_num}")
        print(f"   Поставщик: {supplier_name}")
        print(f"   Количество монет: {quantity} шт.")
        print(f"   Сумма продажи: {total_price} руб.")
        print(f"   Процент комиссии: {commission_percent}%")
        print()
        print(f"   РАСЧЕТ:")
        print(f"   Комиссия = Сумма продажи * Процент комиссии / 100")
        print(f"   Комиссия = {total_price} * {commission_percent} / 100")
        print(f"   Комиссия = {total_price * commission_percent} / 100")
        print(f"   Комиссия = {commission_amount:.2f} руб.")
        print()
        print("-" * 80)
        print()
    
    print("=" * 80)
    print("ИТОГО:")
    print("=" * 80)
    print()
    
    # Показываем сумму каждой комиссии
    for i, item in enumerate(items, 1):
        supply_num = item['supply_number'] or 'Без номера'
        total_price = float(item['total_price']) if item['total_price'] else 0.0
        commission_percent = float(item['commission_percent']) if item['commission_percent'] else 0.0
        commission_amount = (total_price * commission_percent) / 100.0
        print(f"   Поставка {supply_num}: {commission_amount:.2f} руб.")
    
    print()
    print(f"   ОБЩАЯ СУММА КОМИССИОННЫХ = {total_commission:.2f} руб.")
    print()
    print("=" * 80)
    
    conn.close()

if __name__ == '__main__':
    show_detailed_calculation()

