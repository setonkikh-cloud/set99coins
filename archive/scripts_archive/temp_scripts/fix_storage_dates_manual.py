#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для ручной установки сроков хранения на основе известных дат поступления на склад
"""

import sqlite3
import datetime
import os

# Путь к базе данных
DB_PATH = os.path.join(os.path.dirname(__file__), 'dataexpress_clean.db')

# Известные даты поступления на склад: {order_id: (дата_поступления, комментарий)}
KNOWN_DELIVERY_DATES = {
    40380: (datetime.date(2025, 11, 2), "Поступил на склад 2.11"),
    40387: (datetime.date(2025, 11, 5), "Поступил на выдачу 5.11"),
    # Добавьте сюда другие заказы по мере необходимости
}

def fix_storage_dates():
    """Установить сроки хранения на основе известных дат поступления на склад"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    updated_count = 0
    
    for order_id, (delivery_date, comment) in KNOWN_DELIVERY_DATES.items():
        # Срок хранения = дата поступления на склад + 7 дней
        storage_deadline = (delivery_date + datetime.timedelta(days=7)).strftime('%Y-%m-%d')
        
        # Проверяем, существует ли заказ
        cursor.execute('SELECT id, status, storage_period FROM orders WHERE id = ?', (order_id,))
        order = cursor.fetchone()
        
        if order:
            current_storage = order[2] if len(order) > 2 else None
            cursor.execute('''
                UPDATE orders
                SET storage_period = ?
                WHERE id = ?
            ''', (storage_deadline, order_id))
            
            print(f"Заказ {order_id}: {comment}")
            print(f"  Дата поступления: {delivery_date.strftime('%d.%m.%Y')}")
            print(f"  Срок хранения: {current_storage} -> {storage_deadline}")
            print()
            updated_count += 1
        else:
            print(f"Заказ {order_id}: не найден в базе данных")
            print()
    
    conn.commit()
    conn.close()
    
    print(f"Всего обновлено заказов: {updated_count}")

if __name__ == '__main__':
    print("Установка сроков хранения на основе известных дат поступления на склад...\n")
    fix_storage_dates()
    print("Готово!")

