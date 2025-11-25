#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление discount_percent = 0 на 5 для контрагентов с включенной скидкой и порогом 5000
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
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_discount_percent_fix_{timestamp}.db')
    shutil.copy2(DATABASE, backup_file)
    print(f'Создана резервная копия: {backup_file}')
    return backup_file

def fix_discount_percent():
    """Исправить discount_percent = 0 на 5"""
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("="*80)
    print("ИСПРАВЛЕНИЕ discount_percent = 0 НА 5")
    print("="*80)
    
    # Ищем контрагентов с включенной скидкой, порогом 5000 и процентом 0 или NULL
    cursor.execute('''
        SELECT ROWID, login, full_name, discount_enabled, discount_amount, discount_percent
        FROM contractors
        WHERE discount_enabled = 1
          AND discount_amount = 5000.0
          AND (discount_percent = 0 OR discount_percent IS NULL)
    ''')
    
    contractors = cursor.fetchall()
    
    if len(contractors) == 0:
        print('\nНе найдено контрагентов с проблемным discount_percent')
        conn.close()
        return
    
    print(f'\nНайдено контрагентов: {len(contractors)}')
    print('\nСписок контрагентов для исправления:')
    print('-'*80)
    
    for c in contractors:
        print(f'  ID={c[0]}, login={c[1]}, имя={c[2]}, процент={c[5]}')
    
    # Создаем резервную копию
    print('\n' + "="*80)
    print('Создаю резервную копию...')
    backup_file = create_backup()
    
    # Исправляем
    print('\n' + "="*80)
    print('Исправляю discount_percent...')
    
    updated_count = 0
    
    for contractor in contractors:
        contractor_id = contractor[0]
        old_percent = contractor[5]
        
        # Устанавливаем процент = 5
        cursor.execute('''
            UPDATE contractors
            SET discount_percent = 5,
                updated_at = CURRENT_TIMESTAMP
            WHERE ROWID = ?
        ''', (contractor_id,))
        
        updated_count += 1
        print(f'  Исправлен контрагент ID={contractor_id} ({contractor[1]}): процент {old_percent} -> 5')
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('''
        SELECT COUNT(*)
        FROM contractors
        WHERE discount_enabled = 1
          AND discount_amount = 5000.0
          AND (discount_percent = 0 OR discount_percent IS NULL)
    ''')
    
    remaining = cursor.fetchone()[0]
    
    conn.close()
    
    print('\n' + "="*80)
    print('Исправление завершено!')
    print(f'  Обновлено контрагентов: {updated_count}')
    print(f'  Осталось проблемных записей: {remaining}')
    print(f'  Резервная копия: {backup_file}')
    
    return updated_count

if __name__ == '__main__':
    fix_discount_percent()


# -*- coding: utf-8 -*-
"""
Исправление discount_percent = 0 на 5 для контрагентов с включенной скидкой и порогом 5000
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
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_discount_percent_fix_{timestamp}.db')
    shutil.copy2(DATABASE, backup_file)
    print(f'Создана резервная копия: {backup_file}')
    return backup_file

def fix_discount_percent():
    """Исправить discount_percent = 0 на 5"""
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("="*80)
    print("ИСПРАВЛЕНИЕ discount_percent = 0 НА 5")
    print("="*80)
    
    # Ищем контрагентов с включенной скидкой, порогом 5000 и процентом 0 или NULL
    cursor.execute('''
        SELECT ROWID, login, full_name, discount_enabled, discount_amount, discount_percent
        FROM contractors
        WHERE discount_enabled = 1
          AND discount_amount = 5000.0
          AND (discount_percent = 0 OR discount_percent IS NULL)
    ''')
    
    contractors = cursor.fetchall()
    
    if len(contractors) == 0:
        print('\nНе найдено контрагентов с проблемным discount_percent')
        conn.close()
        return
    
    print(f'\nНайдено контрагентов: {len(contractors)}')
    print('\nСписок контрагентов для исправления:')
    print('-'*80)
    
    for c in contractors:
        print(f'  ID={c[0]}, login={c[1]}, имя={c[2]}, процент={c[5]}')
    
    # Создаем резервную копию
    print('\n' + "="*80)
    print('Создаю резервную копию...')
    backup_file = create_backup()
    
    # Исправляем
    print('\n' + "="*80)
    print('Исправляю discount_percent...')
    
    updated_count = 0
    
    for contractor in contractors:
        contractor_id = contractor[0]
        old_percent = contractor[5]
        
        # Устанавливаем процент = 5
        cursor.execute('''
            UPDATE contractors
            SET discount_percent = 5,
                updated_at = CURRENT_TIMESTAMP
            WHERE ROWID = ?
        ''', (contractor_id,))
        
        updated_count += 1
        print(f'  Исправлен контрагент ID={contractor_id} ({contractor[1]}): процент {old_percent} -> 5')
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('''
        SELECT COUNT(*)
        FROM contractors
        WHERE discount_enabled = 1
          AND discount_amount = 5000.0
          AND (discount_percent = 0 OR discount_percent IS NULL)
    ''')
    
    remaining = cursor.fetchone()[0]
    
    conn.close()
    
    print('\n' + "="*80)
    print('Исправление завершено!')
    print(f'  Обновлено контрагентов: {updated_count}')
    print(f'  Осталось проблемных записей: {remaining}')
    print(f'  Резервная копия: {backup_file}')
    
    return updated_count

if __name__ == '__main__':
    fix_discount_percent()


