#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Миграция таблицы expenses - удаление поля name
"""

import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def migrate_expenses_table():
    """Мигрировать таблицу expenses - удалить поле name"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Проверяем, существует ли таблица
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='expenses'")
        if not cursor.fetchone():
            print("Таблица expenses не существует. Создастся автоматически при первом использовании.")
            conn.close()
            return
        
        # Проверяем структуру таблицы
        cursor.execute("PRAGMA table_info(expenses)")
        columns = cursor.fetchall()
        column_names = [col[1] for col in columns]
        
        if 'name' not in column_names:
            print("Поле 'name' уже отсутствует в таблице. Миграция не требуется.")
            conn.close()
            return
        
        print("Найдено поле 'name'. Начинаю миграцию...")
        
        # SQLite не поддерживает DROP COLUMN напрямую, нужно пересоздать таблицу
        # Сохраняем данные
        cursor.execute('''
            SELECT category, amount, expense_date, note, created_at, updated_at
            FROM expenses
        ''')
        expenses_data = cursor.fetchall()
        
        print(f"Сохранено {len(expenses_data)} записей")
        
        # Удаляем старую таблицу
        cursor.execute('DROP TABLE expenses')
        
        # Создаем новую таблицу без поля name
        cursor.execute('''
            CREATE TABLE expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                expense_date TEXT NOT NULL,
                note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Восстанавливаем данные
        cursor.executemany('''
            INSERT INTO expenses (category, amount, expense_date, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', expenses_data)
        
        conn.commit()
        conn.close()
        
        print(f"Миграция завершена успешно. Восстановлено {len(expenses_data)} записей.")
        
    except Exception as e:
        print(f"Ошибка миграции: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == '__main__':
    migrate_expenses_table()


