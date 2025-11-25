#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Удаление и пересоздание формата "Тип-1" (4 ряда по 6 ячеек = 24 ячейки)
"""

import sqlite3
import os
import sys

# Добавляем родительскую директорию в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATABASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dataexpress_clean.db')

def recreate_type1_format():
    """Удалить и пересоздать формат "Тип-1" в базе данных"""
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        return False
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ПЕРЕСОЗДАНИЕ ФОРМАТА 'ТИП-1'")
    print("=" * 60)
    
    # Удаляем старый формат
    print("\n1. Удаление старого формата 'Тип-1'...")
    cursor.execute('DELETE FROM sheet_formats WHERE format_name = ? OR format_name LIKE ?', ('Тип-1', '%тип-1%'))
    deleted = cursor.rowcount
    print(f"   [OK] Удалено форматов: {deleted}")
    
    # Создаем новый формат
    format_name = 'Тип-1'
    rows_count = 4
    cells_per_row = 6
    total_cells = 24
    description = 'Лист на 24 ячейки: 4 ряда по 6 ячеек'
    
    print("\n2. Создание нового формата 'Тип-1'...")
    cursor.execute('''
        INSERT INTO sheet_formats (format_name, rows_count, cells_per_row, total_cells, description)
        VALUES (?, ?, ?, ?, ?)
    ''', (format_name, rows_count, cells_per_row, total_cells, description))
    print(f"   [OK] Добавлен формат: {format_name}")
    print(f"        {rows_count} рядов x {cells_per_row} ячеек = {total_cells} всего")
    
    conn.commit()
    
    # Показываем все форматы
    print("\n3. Текущие форматы в БД:")
    cursor.execute('SELECT id, format_name, rows_count, cells_per_row, total_cells, description FROM sheet_formats ORDER BY total_cells')
    formats_list = cursor.fetchall()
    for fmt in formats_list:
        print(f"   ID {fmt[0]}: {fmt[1]} - {fmt[2]} рядов x {fmt[3]} ячеек = {fmt[4]} всего ({fmt[5]})")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Формат пересоздан!")
    print("=" * 60)
    return True

if __name__ == '__main__':
    recreate_type1_format()










