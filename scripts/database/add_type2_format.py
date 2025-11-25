#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Добавление формата листа "Тип-2" (7 рядов по 5 ячеек = 35 ячеек)
"""

import sqlite3
import os
import sys

# Добавляем родительскую директорию в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATABASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dataexpress_clean.db')

def add_type2_format():
    """Добавить формат "Тип-2" в базу данных"""
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        return False
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ДОБАВЛЕНИЕ ФОРМАТА 'ТИП-2'")
    print("=" * 60)
    
    format_name = 'Тип-2'
    rows_count = 7
    cells_per_row = 5
    total_cells = 35
    description = 'Лист на 35 ячеек: 7 рядов по 5 ячеек'
    
    try:
        cursor.execute('''
            INSERT INTO sheet_formats (format_name, rows_count, cells_per_row, total_cells, description)
            VALUES (?, ?, ?, ?, ?)
        ''', (format_name, rows_count, cells_per_row, total_cells, description))
        print(f"\n[OK] Добавлен формат: {format_name}")
        print(f"     {rows_count} рядов x {cells_per_row} ячеек = {total_cells} всего")
    except sqlite3.IntegrityError:
        # Если формат уже существует, обновляем его
        cursor.execute('''
            UPDATE sheet_formats 
            SET rows_count = ?, cells_per_row = ?, total_cells = ?, description = ?
            WHERE format_name = ?
        ''', (rows_count, cells_per_row, total_cells, description, format_name))
        print(f"\n[OK] Обновлен формат: {format_name}")
        print(f"     {rows_count} рядов x {cells_per_row} ячеек = {total_cells} всего")
    
    conn.commit()
    
    # Показываем все форматы
    print("\nТекущие форматы в БД:")
    cursor.execute('SELECT id, format_name, rows_count, cells_per_row, total_cells, description FROM sheet_formats ORDER BY total_cells')
    formats_list = cursor.fetchall()
    for fmt in formats_list:
        print(f"   ID {fmt[0]}: {fmt[1]} - {fmt[2]} рядов x {fmt[3]} ячеек = {fmt[4]} всего ({fmt[5]})")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Формат добавлен!")
    print("=" * 60)
    return True

if __name__ == '__main__':
    add_type2_format()

