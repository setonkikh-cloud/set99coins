#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Добавление новых форматов листов для склада
"""

import sqlite3
import os
import sys

# Добавляем родительскую директорию в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATABASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dataexpress_clean.db')

def add_new_formats():
    """Добавить новые форматы листов в базу данных"""
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        return False
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ДОБАВЛЕНИЕ НОВЫХ ФОРМАТОВ ЛИСТОВ")
    print("=" * 60)
    
    formats = [
        ('Тип 3', 8, 6, 48, 'Лист на 48 ячеек: 8 рядов по 6 ячеек'),
        ('Тип 4', 10, 7, 70, 'Лист на 70 ячеек: 10 рядов по 7 ячеек'),
        ('Тип 5', 4, 3, 12, 'Лист на 12 ячеек: 4 ряда по 3 ячейки'),
    ]
    
    for format_name, rows_count, cells_per_row, total_cells, description in formats:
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
    print("\n" + "=" * 60)
    print("Текущие форматы в БД:")
    print("=" * 60)
    cursor.execute('SELECT id, format_name, rows_count, cells_per_row, total_cells, description FROM sheet_formats ORDER BY total_cells, format_name')
    formats_list = cursor.fetchall()
    for fmt in formats_list:
        print(f"   ID {fmt[0]}: {fmt[1]} - {fmt[2]} рядов x {fmt[3]} ячеек = {fmt[4]} всего ({fmt[5]})")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Форматы добавлены!")
    print("=" * 60)
    return True

if __name__ == '__main__':
    add_new_formats()

