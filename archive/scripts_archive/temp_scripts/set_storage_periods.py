#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для установки сроков хранения для существующих заказов со статусом "Доставлен"
"""

import sqlite3
import datetime
import os

# Путь к базе данных
DB_PATH = os.path.join(os.path.dirname(__file__), 'dataexpress_clean.db')

def get_db_connection():
    """Получить подключение к БД"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def set_storage_periods():
    """Установить сроки хранения для заказов со статусом 'Доставлен'"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Получаем все заказы со статусом "Доставлен", у которых нет срока хранения
    cursor.execute('''
        SELECT id, status, storage_period, status_date, created_at
        FROM orders
        WHERE status = 'Доставлен'
          AND (storage_period IS NULL OR storage_period = '')
    ''')
    
    orders = cursor.fetchall()
    print(f"Найдено заказов со статусом 'Доставлен' без срока хранения: {len(orders)}")
    
    updated_count = 0
    for order in orders:
        order_id = order['id']
        status_date = order['status_date']
        created_at = order['created_at']
        
        # Пытаемся определить дату доставки
        delivery_date = None
        
        # Сначала пробуем status_date (дата изменения статуса на "Доставлен")
        if status_date:
            try:
                if isinstance(status_date, str):
                    delivery_date = datetime.datetime.strptime(status_date[:10], '%Y-%m-%d').date()
                else:
                    delivery_date = status_date
            except:
                pass
        
        # Если нет status_date, используем created_at
        if not delivery_date and created_at:
            try:
                if isinstance(created_at, str):
                    # Парсим ISO формат или просто дату
                    if 'T' in created_at:
                        delivery_date = datetime.datetime.fromisoformat(created_at.replace('Z', '+00:00')).date()
                    else:
                        delivery_date = datetime.datetime.strptime(created_at[:10], '%Y-%m-%d').date()
                else:
                    delivery_date = created_at
            except:
                pass
        
        # Если не удалось определить дату доставки, пропускаем этот заказ
        if not delivery_date:
            print(f"  Заказ {order_id}: не удалось определить дату доставки, пропускаем")
            continue
        
        # Устанавливаем срок хранения = дата доставки + 7 дней
        storage_deadline = (delivery_date + datetime.timedelta(days=7)).strftime('%Y-%m-%d')
        
        cursor.execute('''
            UPDATE orders
            SET storage_period = ?
            WHERE id = ?
        ''', (storage_deadline, order_id))
        
        print(f"  Заказ {order_id}: установлен срок хранения {storage_deadline} (дата доставки: {delivery_date})")
        updated_count += 1
    
    conn.commit()
    conn.close()
    
    print(f"\nВсего обновлено заказов: {updated_count}")

if __name__ == '__main__':
    print("Установка сроков хранения для заказов со статусом 'Доставлен'...")
    set_storage_periods()
    print("Готово!")

