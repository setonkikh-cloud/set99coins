#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
import shutil
from datetime import datetime
import os

DATABASE = 'dataexpress_clean.db'
BACKUP_DIR = 'backups'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def create_backup():
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(BACKUP_DIR, f"dataexpress_clean_backup_{timestamp}.db")
    shutil.copy2(DATABASE, backup_path)
    print(f"Создана резервная копия: {backup_path}")
    return backup_path

def check_and_fix_orders():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Находим внутренний номер поставки "345"
    cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', ('345',))
    old_supply_row = cursor.fetchone()
    if not old_supply_row:
        print("ОШИБКА: Поставка с номером '345' не найдена!")
        conn.close()
        return
    
    old_supply_id = old_supply_row[0]
    print(f"Найдена поставка '345' с внутренним номером: {old_supply_id}")
    
    # Находим внутренний номер поставки "435"
    cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', ('435',))
    new_supply_row = cursor.fetchone()
    if not new_supply_row:
        print("ОШИБКА: Поставка с номером '435' не найдена!")
        conn.close()
        return
    
    new_supply_id = new_supply_row[0]
    print(f"Найдена поставка '435' с внутренним номером: {new_supply_id}")
    
    # Список заказов для проверки
    order_ids = [40349, 40420, 40418, 40385, 40376, 40438, 40437, 40362, 40448, 40449]
    
    updated_count = 0
    
    print("\nПроверяю заказы:")
    print("=" * 60)
    
    for order_id in order_ids:
        # Проверяем, есть ли в заказе записи с поставкой "345"
        cursor.execute('''
            SELECT oi.ROWID, oi.quantity, oi.total_price, s.supply_number
            FROM order_items oi
            LEFT JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE oi.order_id = ? AND s.supply_number = ?
        ''', (order_id, '345'))
        items = cursor.fetchall()
        
        if items:
            print(f"\nЗаказ {order_id}: найдено {len(items)} записей с поставкой '345'")
            for item in items:
                # Доступ по индексу: [0]=ROWID, [1]=quantity, [2]=total_price
                item_id = item[0]
                quantity = item[1]
                total_price = item[2]
                
                print(f"  Запись ID={item_id}: {quantity} монет, {total_price} руб.")
                
                try:
                    cursor.execute('''
                        UPDATE order_items
                        SET supply_id = ?
                        WHERE ROWID = ?
                    ''', (new_supply_id, item_id))
                    conn.commit()
                    print(f"    [OK] Заменено на поставку '435'")
                    updated_count += 1
                except Exception as e:
                    print(f"    [X] Ошибка: {e}")
        else:
            print(f"Заказ {order_id}: поставка '345' не найдена")
    
    print("\n" + "=" * 60)
    print(f"Всего заменено записей: {updated_count}")
    conn.close()

if __name__ == '__main__':
    # Создаем резервную копию
    backup_path = create_backup()
    
    # Выполняем замену
    check_and_fix_orders()
    
    print("\nГотово!")

