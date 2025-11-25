#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для пересчета сроков хранения для всех заказов со статусом "Доставлен"
Использует дату поступления на склад (status_date) + 7 дней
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

def recalculate_storage_periods():
    """Пересчитать сроки хранения для всех заказов со статусом 'Доставлен'"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Получаем все заказы со статусом "Доставлен"
    cursor.execute('''
        SELECT id, status, storage_period, status_date, created_at
        FROM orders
        WHERE status = 'Доставлен'
    ''')
    
    orders = cursor.fetchall()
    print(f"Найдено заказов со статусом 'Доставлен': {len(orders)}")
    
    updated_count = 0
    skipped_count = 0
    
    for order in orders:
        order_id = order['id']
        status_date = order['status_date']
        created_at = order['created_at']
        current_storage = order['storage_period']
        
        # Пытаемся определить дату поступления на склад
        delivery_date = None
        
        # Используем status_date (дата изменения статуса на "Доставлен")
        if status_date:
            try:
                if isinstance(status_date, str):
                    delivery_date = datetime.datetime.strptime(status_date[:10], '%Y-%m-%d').date()
                else:
                    delivery_date = status_date
            except Exception as e:
                print(f"  Заказ {order_id}: ошибка парсинга status_date '{status_date}': {e}")
        
        # Если нет status_date, используем created_at как fallback
        if not delivery_date and created_at:
            try:
                if isinstance(created_at, str):
                    if 'T' in created_at:
                        delivery_date = datetime.datetime.fromisoformat(created_at.replace('Z', '+00:00')).date()
                    else:
                        delivery_date = datetime.datetime.strptime(created_at[:10], '%Y-%m-%d').date()
                else:
                    delivery_date = created_at
            except Exception as e:
                print(f"  Заказ {order_id}: ошибка парсинга created_at '{created_at}': {e}")
        
        # Если не удалось определить дату доставки, пропускаем
        if not delivery_date:
            print(f"  Заказ {order_id}: не удалось определить дату поступления на склад, пропускаем")
            skipped_count += 1
            continue
        
        # Срок хранения = дата поступления на склад + 7 дней
        storage_deadline = (delivery_date + datetime.timedelta(days=7)).strftime('%Y-%m-%d')
        
        # Обновляем только если срок хранения изменился
        if current_storage != storage_deadline:
            cursor.execute('''
                UPDATE orders
                SET storage_period = ?
                WHERE id = ?
            ''', (storage_deadline, order_id))
            
            print(f"  Заказ {order_id}: обновлен срок хранения {current_storage} -> {storage_deadline} (дата поступления на склад: {delivery_date})")
            updated_count += 1
        else:
            print(f"  Заказ {order_id}: срок хранения уже правильный ({storage_deadline})")
    
    conn.commit()
    conn.close()
    
    print(f"\nВсего обновлено заказов: {updated_count}")
    print(f"Пропущено заказов (нет даты): {skipped_count}")

if __name__ == '__main__':
    print("Пересчет сроков хранения для заказов со статусом 'Доставлен'...")
    print("Используется дата поступления на склад (status_date) + 7 дней\n")
    recalculate_storage_periods()
    print("\nГотово!")

