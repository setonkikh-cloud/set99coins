#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление заказов, которые неправильно получили статус "Получен"
"""

import sqlite3
import shutil
from datetime import datetime
import os

DATABASE = 'dataexpress_clean.db'
BACKUP_DIR = 'backups'

def create_backup():
    """Создать резервную копию"""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_fix_wrong_received_{timestamp}.db')
    shutil.copy2(DATABASE, backup_file)
    print(f'Создана резервная копия: {backup_file}')
    return backup_file

def fix_wrong_received_orders():
    """Исправить заказы со статусом "Получен", которые были отправлены сегодня"""
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("="*80)
    print("ИСПРАВЛЕНИЕ НЕПРАВИЛЬНОГО СТАТУСА 'Получен'")
    print("="*80)
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    # Ищем заказы со статусом "Получен", которые получили этот статус сегодня
    # и имеют трекинг-номер (т.е. были отправлены)
    cursor.execute('''
        SELECT id, item_number, contractor_id, status, status_date, tracking_number, created_at
        FROM orders
        WHERE status = "Получен"
          AND status_date = ?
          AND tracking_number IS NOT NULL
          AND tracking_number != ''
        ORDER BY id DESC
    ''', (today,))
    
    orders = cursor.fetchall()
    
    if len(orders) == 0:
        print('\nНе найдено заказов с проблемным статусом')
        conn.close()
        return
    
    print(f'\nНайдено заказов со статусом "Получен" и датой изменения сегодня: {len(orders)}')
    print('\nСписок заказов для проверки:')
    print('-'*80)
    
    for o in orders[:20]:
        print(f'  ID={o[0]}, сделка={o[1]}, статус={o[3]}, дата статуса={o[4]}, трекинг={o[5]}, создан={o[6]}')
    
    # Создаем резервную копию
    print('\n' + "="*80)
    print('Создаю резервную копию...')
    backup_file = create_backup()
    
    print('\n' + "="*80)
    print('ВНИМАНИЕ: Эти заказы, вероятно, должны быть "В пути", а не "Получен"')
    print('Исправляю статус на "В пути"...')
    
    updated_count = 0
    
    for order in orders:
        order_id = order[0]
        
        # Возвращаем статус на "В пути"
        cursor.execute('''
            UPDATE orders
            SET status = "В пути",
                status_date = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (today, order_id))
        
        updated_count += 1
        print(f'  Исправлен заказ ID={order_id}: "Получен" -> "В пути"')
    
    conn.commit()
    
    conn.close()
    
    print('\n' + "="*80)
    print('Исправление завершено!')
    print(f'  Обновлено заказов: {updated_count}')
    print(f'  Резервная копия: {backup_file}')
    print('\nВАЖНО: Теперь проверка "Принят на склад до востребования" работает только')
    print('для точной фразы, чтобы не перехватывать другие статусы.')
    
    return updated_count

if __name__ == '__main__':
    fix_wrong_received_orders()


# -*- coding: utf-8 -*-
"""
Исправление заказов, которые неправильно получили статус "Получен"
"""

import sqlite3
import shutil
from datetime import datetime
import os

DATABASE = 'dataexpress_clean.db'
BACKUP_DIR = 'backups'

def create_backup():
    """Создать резервную копию"""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_fix_wrong_received_{timestamp}.db')
    shutil.copy2(DATABASE, backup_file)
    print(f'Создана резервная копия: {backup_file}')
    return backup_file

def fix_wrong_received_orders():
    """Исправить заказы со статусом "Получен", которые были отправлены сегодня"""
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("="*80)
    print("ИСПРАВЛЕНИЕ НЕПРАВИЛЬНОГО СТАТУСА 'Получен'")
    print("="*80)
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    # Ищем заказы со статусом "Получен", которые получили этот статус сегодня
    # и имеют трекинг-номер (т.е. были отправлены)
    cursor.execute('''
        SELECT id, item_number, contractor_id, status, status_date, tracking_number, created_at
        FROM orders
        WHERE status = "Получен"
          AND status_date = ?
          AND tracking_number IS NOT NULL
          AND tracking_number != ''
        ORDER BY id DESC
    ''', (today,))
    
    orders = cursor.fetchall()
    
    if len(orders) == 0:
        print('\nНе найдено заказов с проблемным статусом')
        conn.close()
        return
    
    print(f'\nНайдено заказов со статусом "Получен" и датой изменения сегодня: {len(orders)}')
    print('\nСписок заказов для проверки:')
    print('-'*80)
    
    for o in orders[:20]:
        print(f'  ID={o[0]}, сделка={o[1]}, статус={o[3]}, дата статуса={o[4]}, трекинг={o[5]}, создан={o[6]}')
    
    # Создаем резервную копию
    print('\n' + "="*80)
    print('Создаю резервную копию...')
    backup_file = create_backup()
    
    print('\n' + "="*80)
    print('ВНИМАНИЕ: Эти заказы, вероятно, должны быть "В пути", а не "Получен"')
    print('Исправляю статус на "В пути"...')
    
    updated_count = 0
    
    for order in orders:
        order_id = order[0]
        
        # Возвращаем статус на "В пути"
        cursor.execute('''
            UPDATE orders
            SET status = "В пути",
                status_date = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (today, order_id))
        
        updated_count += 1
        print(f'  Исправлен заказ ID={order_id}: "Получен" -> "В пути"')
    
    conn.commit()
    
    conn.close()
    
    print('\n' + "="*80)
    print('Исправление завершено!')
    print(f'  Обновлено заказов: {updated_count}')
    print(f'  Резервная копия: {backup_file}')
    print('\nВАЖНО: Теперь проверка "Принят на склад до востребования" работает только')
    print('для точной фразы, чтобы не перехватывать другие статусы.')
    
    return updated_count

if __name__ == '__main__':
    fix_wrong_received_orders()


