#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для создания таблицы истории напоминаний
"""

import sqlite3
import os

def create_reminders_table():
    """Создает таблицу reminder_history для хранения истории напоминаний"""
    
    db_path = 'dataexpress_clean.db'
    if not os.path.exists(db_path):
        print(f'[ERROR] База данных {db_path} не найдена')
        return False
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # Создаем таблицу истории напоминаний
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS reminder_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contractor_id INTEGER NOT NULL,
                reminder_date TEXT NOT NULL,
                order_id_after_reminder INTEGER,
                came_after_reminder INTEGER DEFAULT 0,
                reminder_count INTEGER DEFAULT 1,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (contractor_id) REFERENCES contractors(ROWID),
                FOREIGN KEY (order_id_after_reminder) REFERENCES orders(id)
            )
        ''')
        
        # Создаем индексы для быстрого поиска
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_reminder_contractor 
            ON reminder_history(contractor_id)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_reminder_date 
            ON reminder_history(reminder_date)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_reminder_active 
            ON reminder_history(is_active, contractor_id)
        ''')
        
        conn.commit()
        print('[OK] Таблица reminder_history создана успешно')
        print('[OK] Индексы созданы успешно')
        return True
        
    except Exception as e:
        print(f'[ERROR] Ошибка при создании таблицы: {e}')
        conn.rollback()
        return False
    finally:
        conn.close()

if __name__ == '__main__':
    print('=== Создание таблицы истории напоминаний ===')
    create_reminders_table()


