#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление формата "Тип-6" в базе данных
Должно быть: 7 рядов × 5 ячеек = 35 ячеек
"""

import sqlite3
import os

def fix_type6_format():
    db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'dataexpress_clean.db')
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Обновляем формат "Тип-6"
    cursor.execute('''
        UPDATE sheet_formats 
        SET rows_count = 7, cells_per_row = 5, total_cells = 35
        WHERE format_name = 'Тип-6'
    ''')
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('''
        SELECT id, format_name, rows_count, cells_per_row, total_cells 
        FROM sheet_formats 
        WHERE format_name = 'Тип-6'
    ''')
    row = cursor.fetchone()
    
    if row:
        print(f"[OK] Обновлен формат 'Тип-6':")
        print(f"  ID: {row[0]}")
        print(f"  Название: {row[1]}")
        print(f"  Рядов: {row[2]}")
        print(f"  Ячеек в ряду: {row[3]}")
        print(f"  Всего ячеек: {row[4]}")
    else:
        print("[ERROR] Формат 'Тип-6' не найден")
    
    conn.close()

if __name__ == '__main__':
    fix_type6_format()

