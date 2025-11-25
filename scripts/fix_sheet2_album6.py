#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление листа 2 альбома 6: добавление недостающих рядов 6 и 7
"""

import sqlite3
import os

def fix_sheet2_album6():
    db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'dataexpress_clean.db')
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Проверяем текущее состояние
    cursor.execute('''
        SELECT row_number, COUNT(*) as cnt 
        FROM coin_locations 
        WHERE album_number = 6 AND sheet_number = 2 
        GROUP BY row_number 
        ORDER BY row_number
    ''')
    current_rows = cursor.fetchall()
    print(f"Текущее состояние листа 2 альбома 6:")
    for row in current_rows:
        print(f"  Ряд {row[0]}: {row[1]} ячеек")
    
    # Проверяем, есть ли ряды 6 и 7
    cursor.execute('''
        SELECT DISTINCT row_number 
        FROM coin_locations 
        WHERE album_number = 6 AND sheet_number = 2
    ''')
    existing_rows = {r[0] for r in cursor.fetchall()}
    
    # Добавляем недостающие ряды 6 и 7
    for row_num in [6, 7]:
        if row_num not in existing_rows:
            print(f"Добавляем ряд {row_num}...")
            for cell in range(1, 6):  # 5 ячеек в ряду
                temp_identifier = f"EMPTY_6_02_{row_num}_{cell}"
                cursor.execute('''
                    INSERT INTO coin_locations 
                    (coin_identifier, album_number, sheet_number, row_number, cell_number, status, coins_count)
                    VALUES (?, ?, ?, ?, ?, 'empty', 0)
                ''', (temp_identifier, 6, 2, row_num, cell))
            print(f"  [OK] Ряд {row_num} добавлен (5 ячеек)")
        else:
            print(f"  Ряд {row_num} уже существует")
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('''
        SELECT COUNT(*) 
        FROM coin_locations 
        WHERE album_number = 6 AND sheet_number = 2
    ''')
    total = cursor.fetchone()[0]
    print(f"\nИтого ячеек в листе 2 альбома 6: {total} (должно быть 35)")
    
    if total == 35:
        print("[OK] Лист исправлен успешно!")
    else:
        print(f"[WARNING] Ожидалось 35 ячеек, найдено {total}")
    
    conn.close()

if __name__ == '__main__':
    fix_sheet2_album6()






