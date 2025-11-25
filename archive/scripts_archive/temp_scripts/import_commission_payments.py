#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Универсальный импорт старых выплат для комиссионных поставок
Использование: python import_commission_payments.py "путь_к_файлу.xlsx"
"""

import sqlite3
import pandas as pd
import os
import sys
import re
from datetime import datetime

DATABASE = 'dataexpress_clean.db'

def get_supply_number_from_filename(filepath):
    """Извлекает номер поставки из имени файла"""
    # Пример: комиссия_N.xlsx -> N
    # Пример: комиссия_A1.xlsx -> A1
    filename = os.path.basename(filepath)
    # Убираем расширение
    name_without_ext = os.path.splitext(filename)[0]
    # Ищем паттерн "комиссия_<номер>"
    match = re.search(r'комиссия[_\s]+(.+)', name_without_ext, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None

def import_commission_payments(excel_file, replace_existing=False):
    """Импортировать выплаты из Excel для указанной поставки
    
    Args:
        excel_file: путь к Excel файлу
        replace_existing: если True, удалить существующие записи перед импортом
    """
    if not os.path.exists(DATABASE):
        print(f"ОШИБКА: База данных не найдена: {DATABASE}")
        return False
    
    if not os.path.exists(excel_file):
        print(f"ОШИБКА: Файл не найден: {excel_file}")
        return False
    
    # Определяем номер поставки из имени файла
    supply_number = get_supply_number_from_filename(excel_file)
    if not supply_number:
        print(f"ОШИБКА: Не удалось определить номер поставки из имени файла: {excel_file}")
        print("Ожидается формат: комиссия_<номер>.xlsx (например, комиссия_A.xlsx, комиссия_N.xlsx)")
        return False
    
    print(f"Определен номер поставки из файла: {supply_number}")
    
    try:
        # Читаем Excel файл
        df = pd.read_excel(excel_file)
        print(f"Прочитано строк из файла: {len(df)}")
        print(f"Колонки: {list(df.columns)}")
        
        # Подключаемся к БД
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Находим поставку
        cursor.execute('''
            SELECT ROWID, supply_number, supplier_id
            FROM supplies
            WHERE supply_number = ?
        ''', (supply_number,))
        supply = cursor.fetchone()
        
        if not supply:
            print(f"ОШИБКА: Поставка '{supply_number}' не найдена в базе данных")
            conn.close()
            return False
        
        supply_id = supply['ROWID'] if hasattr(supply, 'keys') else supply[0]
        supplier_id = supply['supplier_id'] if hasattr(supply, 'keys') else supply[2]
        
        if not supplier_id:
            print(f"ОШИБКА: У поставки '{supply_number}' не указан supplier_id")
            conn.close()
            return False
        
        print(f"Поставка {supply_number} найдена: ROWID={supply_id}, supplier_id={supplier_id}")
        
        # Проверяем существование таблицы supplier_payments
        cursor.execute('''
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='supplier_payments'
        ''')
        table_exists = cursor.fetchone()
        
        if not table_exists:
            print("Создаем таблицу supplier_payments...")
            cursor.execute('''
                CREATE TABLE supplier_payments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    supplier_id INTEGER NOT NULL,
                    date_payment TEXT NOT NULL,
                    sum_payment REAL NOT NULL,
                    comment TEXT,
                    related_supplies TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
        
        # Если режим замены, удаляем старые записи для этой поставки
        if replace_existing:
            cursor.execute('''
                DELETE FROM supplier_payments
                WHERE supplier_id = ? AND related_supplies = ?
            ''', (supplier_id, supply_number))
            deleted_count = cursor.rowcount
            print(f"Удалено старых записей для {supply_number}: {deleted_count}")
        
        # Определяем структуру файла по названиям колонок
        columns = [col.lower() for col in df.columns]
        date_col_idx = None
        amount_col_idx = None
        
        # Ищем колонку с датой (приоритет: точное совпадение, потом частичное)
        for i, col in enumerate(columns):
            if col == 'дата' or col == 'дата выплаты' or 'дата' in col:
                date_col_idx = i
                break
        
        # Ищем колонку с суммой (приоритет: точное совпадение, потом частичное)
        for i, col in enumerate(columns):
            if col == 'сумма' or col == 'сумма выплаты' or ('сумма' in col and 'дата' not in col):
                amount_col_idx = i
                break
        
        # Если не нашли по названиям, используем стандартную структуру
        if date_col_idx is None:
            date_col_idx = 0  # Первая колонка - дата
        if amount_col_idx is None:
            amount_col_idx = 1  # Вторая колонка - сумма
        
        print(f"Определена структура: дата в колонке {date_col_idx}, сумма в колонке {amount_col_idx}")
        
        # Импортируем выплаты
        imported_count = 0
        skipped_count = 0
        
        for index, row in df.iterrows():
            # Получаем дату и сумму по определенным индексам
            payment_date = row.iloc[date_col_idx]
            
            # Получаем сумму, обрабатываем разные типы
            amount_value = row.iloc[amount_col_idx]
            if pd.isna(amount_value):
                continue
            try:
                payment_amount = float(amount_value)
            except (ValueError, TypeError):
                print(f"  Пропущена строка {index + 1}: не удалось преобразовать сумму '{amount_value}' в число")
                continue
            
            # Преобразуем дату в формат YYYY-MM-DD
            if isinstance(payment_date, pd.Timestamp):
                date_str = payment_date.strftime('%Y-%m-%d')
            elif isinstance(payment_date, datetime):
                date_str = payment_date.strftime('%Y-%m-%d')
            else:
                date_str = str(payment_date)
            
            # Проверяем, не существует ли уже такая запись для ЭТОЙ поставки
            # Учитываем related_supplies, чтобы не путать с выплатами для других поставок
            cursor.execute('''
                SELECT id FROM supplier_payments
                WHERE supplier_id = ? AND date_payment = ? AND sum_payment = ? AND related_supplies = ?
                LIMIT 1
            ''', (supplier_id, date_str, payment_amount, supply_number))
            
            existing = cursor.fetchone()
            if existing:
                print(f"  Пропущена строка {index + 1}: запись уже существует для {supply_number} (дата={date_str}, сумма={payment_amount})")
                skipped_count += 1
                continue
            
            # Вставляем запись
            cursor.execute('''
                INSERT INTO supplier_payments (supplier_id, date_payment, sum_payment, comment, related_supplies)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                supplier_id,
                date_str,
                payment_amount,
                'Импорт старых данных',
                supply_number
            ))
            
            imported_count += 1
            if imported_count <= 5:
                print(f"  Импортирована строка {index + 1}: дата={date_str}, сумма={payment_amount}")
        
        conn.commit()
        conn.close()
        
        print(f"\nИмпорт завершен:")
        print(f"  Импортировано записей: {imported_count}")
        print(f"  Пропущено (уже существуют для {supply_number}): {skipped_count}")
        print(f"  Всего строк в файле: {len(df)}")
        
        return True
        
    except Exception as e:
        print(f"ОШИБКА: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Использование: python import_commission_payments.py <путь_к_файлу.xlsx> [--replace]")
        print("Пример: python import_commission_payments.py \"D:\\Dropbox\\NUMIZ\\DATAEXPRESS\\FILES\\XLS\\комиссия_N.xlsx\"")
        print("  --replace  - удалить существующие записи перед импортом")
        sys.exit(1)
    
    excel_file = sys.argv[1]
    replace_existing = '--replace' in sys.argv
    
    print(f"Импорт выплат из файла: {excel_file}")
    if replace_existing:
        print("Режим: удаление старых записей перед импортом")
    print("=" * 50)
    import_commission_payments(excel_file, replace_existing=replace_existing)

