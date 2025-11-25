#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт импорта расходов из Excel файла
"""

import sqlite3
import pandas as pd
import sys
from datetime import datetime

DATABASE = 'dataexpress_clean.db'
EXCEL_FILE = 'xls/расходы.xlsx'

def import_expenses():
    """Импортировать расходы из Excel в базу данных"""
    try:
        # Читаем Excel файл
        print(f"Чтение файла {EXCEL_FILE}...")
        df = pd.read_excel(EXCEL_FILE)
        
        print(f"Найдено строк: {len(df)}")
        print(f"Колонки: {list(df.columns)}")
        
        # Подключаемся к базе данных
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Создаем таблицу если её нет
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                expense_date TEXT NOT NULL,
                note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Проверяем, есть ли уже данные
        cursor.execute('SELECT COUNT(*) FROM expenses')
        existing_count = cursor.fetchone()[0]
        if existing_count > 0:
            response = input(f"В таблице уже есть {existing_count} расходов. Продолжить импорт? (y/n): ")
            if response.lower() != 'y':
                print("Импорт отменен")
                conn.close()
                return
        
        imported_count = 0
        skipped_count = 0
        
        # Импортируем данные
        for index, row in df.iterrows():
            try:
                # Маппинг колонок
                category = str(row['Наименование расхода']).strip() if pd.notna(row['Наименование расхода']) else ''
                expense_date = row['Дата']
                amount = float(row['Сумма']) if pd.notna(row['Сумма']) else 0
                note = str(row['Заметка']).strip() if pd.notna(row['Заметка']) and pd.notna(row['Заметка']) else None
                
                # Пропускаем пустые строки
                if not category or amount <= 0:
                    skipped_count += 1
                    continue
                
                # Форматируем дату
                if isinstance(expense_date, pd.Timestamp):
                    expense_date_str = expense_date.strftime('%Y-%m-%d')
                elif isinstance(expense_date, datetime):
                    expense_date_str = expense_date.strftime('%Y-%m-%d')
                elif isinstance(expense_date, str):
                    # Пытаемся распарсить строку
                    try:
                        date_obj = pd.to_datetime(expense_date)
                        expense_date_str = date_obj.strftime('%Y-%m-%d')
                    except:
                        print(f"Ошибка парсинга даты в строке {index + 1}: {expense_date}")
                        skipped_count += 1
                        continue
                else:
                    print(f"Неизвестный формат даты в строке {index + 1}: {expense_date}")
                    skipped_count += 1
                    continue
                
                # Проверяем, нет ли уже такого расхода (по категории, сумме и дате)
                cursor.execute('''
                    SELECT COUNT(*) FROM expenses
                    WHERE category = ? AND amount = ? AND expense_date = ?
                ''', (category, amount, expense_date_str))
                
                if cursor.fetchone()[0] > 0:
                    print(f"Строка {index + 1}: Расход уже существует (пропущено)")
                    skipped_count += 1
                    continue
                
                # Вставляем запись
                cursor.execute('''
                    INSERT INTO expenses (category, amount, expense_date, note)
                    VALUES (?, ?, ?, ?)
                ''', (category, amount, expense_date_str, note))
                
                imported_count += 1
                
            except Exception as e:
                print(f"Ошибка в строке {index + 1}: {e}")
                skipped_count += 1
                continue
        
        conn.commit()
        conn.close()
        
        print(f"\nИмпорт завершен:")
        print(f"  Импортировано: {imported_count}")
        print(f"  Пропущено: {skipped_count}")
        print(f"  Всего обработано: {imported_count + skipped_count}")
        
    except FileNotFoundError:
        print(f"Ошибка: Файл {EXCEL_FILE} не найден")
        sys.exit(1)
    except Exception as e:
        print(f"Ошибка импорта: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    import_expenses()


