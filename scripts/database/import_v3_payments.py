#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Импорт исторических выплат по поставке V3 из Excel файла
"""

import pandas as pd
import sqlite3
from datetime import datetime
import sys
import os

# Настройка вывода для корректного отображения кириллицы
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# Пути
EXCEL_FILE = r'D:\Dropbox\CURSOR2\temp1.xlsx'
DATABASE = r'dataexpress_clean.db'
BACKUP_DIR = r'backups'

# ID поставки V3 и комиссионера (из предыдущего анализа)
SUPPLY_V3_ID = 435
SUPPLIER_ID = 4583  # Хлебников

def create_backup():
    """Создать резервную копию базы данных"""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_v3_payments_import_{timestamp}.db')
    
    import shutil
    shutil.copy2(DATABASE, backup_file)
    print(f'✅ Создана резервная копия: {backup_file}')
    return backup_file

def import_payments(dry_run=True):
    """Импорт выплат из Excel файла"""
    
    print("=" * 80)
    print("ИМПОРТ ВЫПЛАТ ПО ПОСТАВКЕ V3")
    print("=" * 80)
    
    # Проверяем существование файла
    if not os.path.exists(EXCEL_FILE):
        print(f'❌ Ошибка: Файл {EXCEL_FILE} не найден!')
        return False
    
    # Читаем Excel
    print(f'\n📖 Читаю файл: {EXCEL_FILE}')
    df = pd.read_excel(EXCEL_FILE)
    
    # Находим колонки
    payment_col = None
    date_col = None
    
    for col in df.columns:
        if 'выплат' in str(col).lower() or 'payment' in str(col).lower():
            payment_col = col
        if col == 'Дата' or (col != 'Дата заказа' and 'дата' in str(col).lower() and 'заказа' not in str(col).lower()):
            date_col = col
    
    if not payment_col or not date_col:
        print(f'❌ Ошибка: Не найдены нужные колонки!')
        print(f'   Найденные колонки: {list(df.columns)}')
        return False
    
    print(f'   Колонка с выплатами: "{payment_col}"')
    print(f'   Колонка с датами: "{date_col}"')
    
    # Фильтруем только строки с выплатами
    df_payments = df[df[payment_col].notna()].copy()
    
    if len(df_payments) == 0:
        print('❌ Нет данных о выплатах для импорта!')
        return False
    
    print(f'\n📊 Найдено выплат для импорта: {len(df_payments)}')
    
    # Подключаемся к базе
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Проверяем существование таблицы supplier_payments
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS supplier_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_id INTEGER NOT NULL,
            date_payment TEXT DEFAULT CURRENT_TIMESTAMP,
            sum_payment REAL NOT NULL,
            comment TEXT,
            related_supplies TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (supplier_id) REFERENCES contractors(ROWID)
        )
    ''')
    
    # Проверяем поставку V3
    cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE ROWID = ?', (SUPPLY_V3_ID,))
    supply = cursor.fetchone()
    
    if not supply:
        print(f'❌ Ошибка: Поставка V3 (ID={SUPPLY_V3_ID}) не найдена!')
        conn.close()
        return False
    
    if supply[2] != SUPPLIER_ID:
        print(f'⚠️  Внимание: supplier_id поставки V3 ({supply[2]}) не совпадает с ожидаемым ({SUPPLIER_ID})!')
        print(f'   Используем supplier_id из базы: {supply[2]}')
        actual_supplier_id = supply[2]
    else:
        actual_supplier_id = SUPPLIER_ID
    
    # Проверяем комиссионера
    cursor.execute('SELECT ROWID, login, full_name FROM contractors WHERE ROWID = ?', (actual_supplier_id,))
    supplier = cursor.fetchone()
    
    if not supplier:
        print(f'❌ Ошибка: Комиссионер (ID={actual_supplier_id}) не найден!')
        conn.close()
        return False
    
    print(f'✅ Поставка V3: ID={supply[0]}, номер={supply[1]}')
    print(f'✅ Комиссионер: ID={supplier[0]}, логин={supplier[1]}, имя={supplier[2] if supplier[2] else "нет"}')
    
    # Показываем что будет импортировано
    print('\n📋 Список выплат для импорта:')
    print('-' * 80)
    
    payments_to_import = []
    total_sum = 0.0
    
    for idx, row in df_payments.iterrows():
        payment_date = row[date_col]
        payment_sum = float(row[payment_col])
        
        # Форматируем дату
        if pd.isna(payment_date):
            print(f'⚠️  Строка {idx+1}: пропущена (нет даты)')
            continue
        
        if isinstance(payment_date, pd.Timestamp):
            date_str = payment_date.strftime('%Y-%m-%d')
        else:
            date_str = str(payment_date)
        
        payments_to_import.append({
            'date': date_str,
            'sum': payment_sum,
            'order_number': row.iloc[0] if len(row) > 0 else None  # Номер заказа из первой колонки
        })
        
        total_sum += payment_sum
        print(f'   {date_str}: {payment_sum:.2f} руб. (заказ {row.iloc[0] if len(row) > 0 else "?"})')
    
    print('-' * 80)
    print(f'📊 Всего выплат: {len(payments_to_import)}')
    print(f'💰 Общая сумма: {total_sum:.2f} руб.')
    
    if dry_run:
        print('\n🔍 РЕЖИМ ПРЕДПРОСМОТРА (dry-run) - изменения не будут внесены')
        print('   Для реального импорта запустите скрипт с параметром --execute')
        conn.close()
        return True
    
    # Создаем резервную копию
    print('\n💾 Создаю резервную копию базы данных...')
    backup_file = create_backup()
    
    # Импортируем выплаты
    print('\n💾 Импортирую выплаты в базу данных...')
    
    imported_count = 0
    errors = []
    
    for payment in payments_to_import:
        try:
            cursor.execute('''
                INSERT INTO supplier_payments 
                (supplier_id, date_payment, sum_payment, comment, related_supplies)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                actual_supplier_id,
                payment['date'],
                payment['sum'],
                f'Исторические выплаты по поставке V3 (импорт из старой системы, заказ {payment["order_number"]})',
                'V3'
            ))
            imported_count += 1
        except Exception as e:
            errors.append(f'Ошибка при импорте выплаты {payment["date"]} на сумму {payment["sum"]}: {e}')
    
    if errors:
        print('\n⚠️  Ошибки при импорте:')
        for error in errors:
            print(f'   {error}')
        conn.rollback()
        conn.close()
        return False
    
    conn.commit()
    conn.close()
    
    print(f'\n✅ Импорт завершен успешно!')
    print(f'   Импортировано выплат: {imported_count}')
    print(f'   Общая сумма: {total_sum:.2f} руб.')
    print(f'   Резервная копия: {backup_file}')
    
    return True

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Импорт выплат по поставке V3 из Excel')
    parser.add_argument('--execute', action='store_true', help='Выполнить импорт (по умолчанию только предпросмотр)')
    
    args = parser.parse_args()
    
    dry_run = not args.execute
    
    success = import_payments(dry_run=dry_run)
    
    if not success:
        sys.exit(1)


# -*- coding: utf-8 -*-
"""
Импорт исторических выплат по поставке V3 из Excel файла
"""

import pandas as pd
import sqlite3
from datetime import datetime
import sys
import os

# Настройка вывода для корректного отображения кириллицы
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# Пути
EXCEL_FILE = r'D:\Dropbox\CURSOR2\temp1.xlsx'
DATABASE = r'dataexpress_clean.db'
BACKUP_DIR = r'backups'

# ID поставки V3 и комиссионера (из предыдущего анализа)
SUPPLY_V3_ID = 435
SUPPLIER_ID = 4583  # Хлебников

def create_backup():
    """Создать резервную копию базы данных"""
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = os.path.join(BACKUP_DIR, f'dataexpress_clean_before_v3_payments_import_{timestamp}.db')
    
    import shutil
    shutil.copy2(DATABASE, backup_file)
    print(f'✅ Создана резервная копия: {backup_file}')
    return backup_file

def import_payments(dry_run=True):
    """Импорт выплат из Excel файла"""
    
    print("=" * 80)
    print("ИМПОРТ ВЫПЛАТ ПО ПОСТАВКЕ V3")
    print("=" * 80)
    
    # Проверяем существование файла
    if not os.path.exists(EXCEL_FILE):
        print(f'❌ Ошибка: Файл {EXCEL_FILE} не найден!')
        return False
    
    # Читаем Excel
    print(f'\n📖 Читаю файл: {EXCEL_FILE}')
    df = pd.read_excel(EXCEL_FILE)
    
    # Находим колонки
    payment_col = None
    date_col = None
    
    for col in df.columns:
        if 'выплат' in str(col).lower() or 'payment' in str(col).lower():
            payment_col = col
        if col == 'Дата' or (col != 'Дата заказа' and 'дата' in str(col).lower() and 'заказа' not in str(col).lower()):
            date_col = col
    
    if not payment_col or not date_col:
        print(f'❌ Ошибка: Не найдены нужные колонки!')
        print(f'   Найденные колонки: {list(df.columns)}')
        return False
    
    print(f'   Колонка с выплатами: "{payment_col}"')
    print(f'   Колонка с датами: "{date_col}"')
    
    # Фильтруем только строки с выплатами
    df_payments = df[df[payment_col].notna()].copy()
    
    if len(df_payments) == 0:
        print('❌ Нет данных о выплатах для импорта!')
        return False
    
    print(f'\n📊 Найдено выплат для импорта: {len(df_payments)}')
    
    # Подключаемся к базе
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Проверяем существование таблицы supplier_payments
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS supplier_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supplier_id INTEGER NOT NULL,
            date_payment TEXT DEFAULT CURRENT_TIMESTAMP,
            sum_payment REAL NOT NULL,
            comment TEXT,
            related_supplies TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (supplier_id) REFERENCES contractors(ROWID)
        )
    ''')
    
    # Проверяем поставку V3
    cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE ROWID = ?', (SUPPLY_V3_ID,))
    supply = cursor.fetchone()
    
    if not supply:
        print(f'❌ Ошибка: Поставка V3 (ID={SUPPLY_V3_ID}) не найдена!')
        conn.close()
        return False
    
    if supply[2] != SUPPLIER_ID:
        print(f'⚠️  Внимание: supplier_id поставки V3 ({supply[2]}) не совпадает с ожидаемым ({SUPPLIER_ID})!')
        print(f'   Используем supplier_id из базы: {supply[2]}')
        actual_supplier_id = supply[2]
    else:
        actual_supplier_id = SUPPLIER_ID
    
    # Проверяем комиссионера
    cursor.execute('SELECT ROWID, login, full_name FROM contractors WHERE ROWID = ?', (actual_supplier_id,))
    supplier = cursor.fetchone()
    
    if not supplier:
        print(f'❌ Ошибка: Комиссионер (ID={actual_supplier_id}) не найден!')
        conn.close()
        return False
    
    print(f'✅ Поставка V3: ID={supply[0]}, номер={supply[1]}')
    print(f'✅ Комиссионер: ID={supplier[0]}, логин={supplier[1]}, имя={supplier[2] if supplier[2] else "нет"}')
    
    # Показываем что будет импортировано
    print('\n📋 Список выплат для импорта:')
    print('-' * 80)
    
    payments_to_import = []
    total_sum = 0.0
    
    for idx, row in df_payments.iterrows():
        payment_date = row[date_col]
        payment_sum = float(row[payment_col])
        
        # Форматируем дату
        if pd.isna(payment_date):
            print(f'⚠️  Строка {idx+1}: пропущена (нет даты)')
            continue
        
        if isinstance(payment_date, pd.Timestamp):
            date_str = payment_date.strftime('%Y-%m-%d')
        else:
            date_str = str(payment_date)
        
        payments_to_import.append({
            'date': date_str,
            'sum': payment_sum,
            'order_number': row.iloc[0] if len(row) > 0 else None  # Номер заказа из первой колонки
        })
        
        total_sum += payment_sum
        print(f'   {date_str}: {payment_sum:.2f} руб. (заказ {row.iloc[0] if len(row) > 0 else "?"})')
    
    print('-' * 80)
    print(f'📊 Всего выплат: {len(payments_to_import)}')
    print(f'💰 Общая сумма: {total_sum:.2f} руб.')
    
    if dry_run:
        print('\n🔍 РЕЖИМ ПРЕДПРОСМОТРА (dry-run) - изменения не будут внесены')
        print('   Для реального импорта запустите скрипт с параметром --execute')
        conn.close()
        return True
    
    # Создаем резервную копию
    print('\n💾 Создаю резервную копию базы данных...')
    backup_file = create_backup()
    
    # Импортируем выплаты
    print('\n💾 Импортирую выплаты в базу данных...')
    
    imported_count = 0
    errors = []
    
    for payment in payments_to_import:
        try:
            cursor.execute('''
                INSERT INTO supplier_payments 
                (supplier_id, date_payment, sum_payment, comment, related_supplies)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                actual_supplier_id,
                payment['date'],
                payment['sum'],
                f'Исторические выплаты по поставке V3 (импорт из старой системы, заказ {payment["order_number"]})',
                'V3'
            ))
            imported_count += 1
        except Exception as e:
            errors.append(f'Ошибка при импорте выплаты {payment["date"]} на сумму {payment["sum"]}: {e}')
    
    if errors:
        print('\n⚠️  Ошибки при импорте:')
        for error in errors:
            print(f'   {error}')
        conn.rollback()
        conn.close()
        return False
    
    conn.commit()
    conn.close()
    
    print(f'\n✅ Импорт завершен успешно!')
    print(f'   Импортировано выплат: {imported_count}')
    print(f'   Общая сумма: {total_sum:.2f} руб.')
    print(f'   Резервная копия: {backup_file}')
    
    return True

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Импорт выплат по поставке V3 из Excel')
    parser.add_argument('--execute', action='store_true', help='Выполнить импорт (по умолчанию только предпросмотр)')
    
    args = parser.parse_args()
    
    dry_run = not args.execute
    
    success = import_payments(dry_run=dry_run)
    
    if not success:
        sys.exit(1)


