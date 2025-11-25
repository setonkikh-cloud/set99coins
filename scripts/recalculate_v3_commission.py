#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Пересчет commission_share для всех order_items поставки V3
"""

import sqlite3
import shutil
from datetime import datetime
import os

DATABASE = 'dataexpress_clean.db'
BACKUP_DIR = 'backups'

# ID поставки V3
SUPPLY_V3_ID = 435
COMMISSION_PERCENT = 30  # 30%

def create_backup():
    """Создать резервную копию"""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_v3_commission_recalc_{timestamp}.db')
    shutil.copy2(DATABASE, backup_file)
    print(f'Создана резервная копия: {backup_file}')
    return backup_file

def recalculate_commission():
    """Пересчитать commission_share для поставки V3"""
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Проверяем, что поставка V3 существует и комиссионная
    cursor.execute('SELECT ROWID, supply_number, is_commission, commission_percent FROM supplies WHERE ROWID = ?', (SUPPLY_V3_ID,))
    supply = cursor.fetchone()
    
    if not supply:
        print(f'ОШИБКА: Поставка V3 (ROWID={SUPPLY_V3_ID}) не найдена!')
        conn.close()
        return False
    
    if not supply[2]:  # is_commission
        print(f'ВНИМАНИЕ: Поставка {supply[1]} не является комиссионной!')
        conn.close()
        return False
    
    actual_percent = supply[3] if supply[3] else COMMISSION_PERCENT
    print(f'Поставка V3 найдена: ROWID={supply[0]}, процент комиссии={actual_percent}%')
    
    # Получаем все order_items для этой поставки
    cursor.execute('''
        SELECT ROWID, total_price, commission_share
        FROM order_items
        WHERE supply_id = ?
    ''', (SUPPLY_V3_ID,))
    
    items = cursor.fetchall()
    
    if len(items) == 0:
        print('ВНИМАНИЕ: Нет записей в order_items для поставки V3')
        conn.close()
        return False
    
    print(f'\nНайдено записей для пересчета: {len(items)}')
    
    # Создаем резервную копию
    print('\nСоздаю резервную копию...')
    backup_file = create_backup()
    
    # Пересчитываем commission_share
    print('\nПересчитываю commission_share...')
    
    updated_count = 0
    total_commission = 0.0
    
    for item in items:
        item_id = item[0]
        total_price = float(item[1]) if item[1] else 0.0
        old_commission = float(item[2]) if item[2] else 0.0
        
        # Рассчитываем новую комиссию
        new_commission = total_price * (actual_percent / 100)
        total_commission += new_commission
        
        # Обновляем только если изменилось
        if abs(new_commission - old_commission) > 0.01:
            cursor.execute('''
                UPDATE order_items
                SET commission_share = ?
                WHERE ROWID = ?
            ''', (new_commission, item_id))
            updated_count += 1
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('SELECT COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = ?', (SUPPLY_V3_ID,))
    result = cursor.fetchone()
    final_commission = float(result[0]) if result and result[0] else 0.0
    
    conn.close()
    
    print(f'\nПересчет завершен!')
    print(f'   Обновлено записей: {updated_count}')
    print(f'   Накопленная комиссия: {final_commission:.2f} руб.')
    print(f'   Резервная копия: {backup_file}')
    
    return True

if __name__ == '__main__':
    recalculate_commission()


"""
Пересчет commission_share для всех order_items поставки V3
"""

import sqlite3
import shutil
from datetime import datetime
import os

DATABASE = 'dataexpress_clean.db'
BACKUP_DIR = 'backups'

# ID поставки V3
SUPPLY_V3_ID = 435
COMMISSION_PERCENT = 30  # 30%

def create_backup():
    """Создать резервную копию"""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_v3_commission_recalc_{timestamp}.db')
    shutil.copy2(DATABASE, backup_file)
    print(f'Создана резервная копия: {backup_file}')
    return backup_file

def recalculate_commission():
    """Пересчитать commission_share для поставки V3"""
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Проверяем, что поставка V3 существует и комиссионная
    cursor.execute('SELECT ROWID, supply_number, is_commission, commission_percent FROM supplies WHERE ROWID = ?', (SUPPLY_V3_ID,))
    supply = cursor.fetchone()
    
    if not supply:
        print(f'ОШИБКА: Поставка V3 (ROWID={SUPPLY_V3_ID}) не найдена!')
        conn.close()
        return False
    
    if not supply[2]:  # is_commission
        print(f'ВНИМАНИЕ: Поставка {supply[1]} не является комиссионной!')
        conn.close()
        return False
    
    actual_percent = supply[3] if supply[3] else COMMISSION_PERCENT
    print(f'Поставка V3 найдена: ROWID={supply[0]}, процент комиссии={actual_percent}%')
    
    # Получаем все order_items для этой поставки
    cursor.execute('''
        SELECT ROWID, total_price, commission_share
        FROM order_items
        WHERE supply_id = ?
    ''', (SUPPLY_V3_ID,))
    
    items = cursor.fetchall()
    
    if len(items) == 0:
        print('ВНИМАНИЕ: Нет записей в order_items для поставки V3')
        conn.close()
        return False
    
    print(f'\nНайдено записей для пересчета: {len(items)}')
    
    # Создаем резервную копию
    print('\nСоздаю резервную копию...')
    backup_file = create_backup()
    
    # Пересчитываем commission_share
    print('\nПересчитываю commission_share...')
    
    updated_count = 0
    total_commission = 0.0
    
    for item in items:
        item_id = item[0]
        total_price = float(item[1]) if item[1] else 0.0
        old_commission = float(item[2]) if item[2] else 0.0
        
        # Рассчитываем новую комиссию
        new_commission = total_price * (actual_percent / 100)
        total_commission += new_commission
        
        # Обновляем только если изменилось
        if abs(new_commission - old_commission) > 0.01:
            cursor.execute('''
                UPDATE order_items
                SET commission_share = ?
                WHERE ROWID = ?
            ''', (new_commission, item_id))
            updated_count += 1
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('SELECT COALESCE(SUM(commission_share), 0) FROM order_items WHERE supply_id = ?', (SUPPLY_V3_ID,))
    result = cursor.fetchone()
    final_commission = float(result[0]) if result and result[0] else 0.0
    
    conn.close()
    
    print(f'\nПересчет завершен!')
    print(f'   Обновлено записей: {updated_count}')
    print(f'   Накопленная комиссия: {final_commission:.2f} руб.')
    print(f'   Резервная копия: {backup_file}')
    
    return True

if __name__ == '__main__':
    recalculate_commission()

