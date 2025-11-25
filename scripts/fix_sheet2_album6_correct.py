#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление листа 2 альбома 6: удаление лишних ячеек (должно быть 7 рядов × 5 ячеек = 35)
"""

import sqlite3
import os

def fix_sheet2_album6_correct():
    db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'dataexpress_clean.db')
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Удаляем все ячейки листа 2 альбома 6
    cursor.execute('''
        DELETE FROM coin_locations 
        WHERE album_number = 6 AND sheet_number = 2
    ''')
    print("Удалены все ячейки листа 2 альбома 6")
    
    # Создаем правильную структуру: 7 рядов × 5 ячеек = 35 ячеек
    cells_created = 0
    for row in range(1, 8):  # 7 рядов
        for cell in range(1, 6):  # 5 ячеек в каждом ряду
            temp_identifier = f"EMPTY_6_02_{row}_{cell}"
            cursor.execute('''
                INSERT INTO coin_locations 
                (coin_identifier, album_number, sheet_number, row_number, cell_number, status, coins_count)
                VALUES (?, ?, ?, ?, ?, 'empty', 0)
            ''', (temp_identifier, 6, 2, row, cell))
            cells_created += 1
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('''
        SELECT row_number, COUNT(*) as cnt 
        FROM coin_locations 
        WHERE album_number = 6 AND sheet_number = 2 
        GROUP BY row_number 
        ORDER BY row_number
    ''')
    rows = cursor.fetchall()
    print(f"\nСтруктура листа 2 альбома 6:")
    for row in rows:
        print(f"  Ряд {row[0]}: {row[1]} ячеек")
    
    cursor.execute('''
        SELECT COUNT(*) 
        FROM coin_locations 
        WHERE album_number = 6 AND sheet_number = 2
    ''')
    total = cursor.fetchone()[0]
    print(f"\nИтого ячеек: {total} (должно быть 35)")
    
    if total == 35:
        print("[OK] Лист исправлен успешно!")
    else:
        print(f"[ERROR] Ожидалось 35 ячеек, найдено {total}")
    
    conn.close()

if __name__ == '__main__':
    fix_sheet2_album6_correct()






