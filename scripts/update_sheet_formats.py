#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Обновление форматов листов в БД
Добавление реальных форматов вместо примеров
"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

def update_sheet_formats():
    """Обновление форматов листов"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ОБНОВЛЕНИЕ ФОРМАТОВ ЛИСТОВ")
    print("=" * 60)
    
    # Удаляем старые примеры
    print("\n1. Удаление старых форматов-примеров...")
    cursor.execute('DELETE FROM sheet_formats WHERE format_name IN ("Large", "Medium", "Small", "Extra Small")')
    deleted = cursor.rowcount
    print(f"   [OK] Удалено форматов: {deleted}")
    
    # Добавляем реальные форматы
    # Формат "35" (тип 2) - нужно уточнить структуру (ряды x ячейки)
    # Пока ставлю примерную структуру: 5 рядов по 7 ячеек = 35
    # НУЖНО УТОЧНИТЬ РЕАЛЬНУЮ СТРУКТУРУ!
    print("\n2. Добавление реальных форматов...")
    formats = [
        ('35', 5, 7, 35, 'Лист на 35 ячеек (тип 2) - 5 рядов по 7 ячеек (ТРЕБУЕТСЯ УТОЧНЕНИЕ)'),
        ('Тип-6', 5, 7, 35, 'Лист на 35 ячеек (тип 6) - для альбома 6 (мелкооптовые партии). Физически такой же как тип 2, но идентификатор 4 цифры вместо 5'),
    ]
    
    for format_name, rows, cells_per_row, total, description in formats:
        try:
            cursor.execute('''
                INSERT INTO sheet_formats (format_name, rows_count, cells_per_row, total_cells, description)
                VALUES (?, ?, ?, ?, ?)
            ''', (format_name, rows, cells_per_row, total, description))
            print(f"   [OK] Добавлен формат: {format_name} ({rows} рядов x {cells_per_row} ячеек = {total} всего)")
        except sqlite3.IntegrityError:
            # Если формат уже существует, обновляем его
            cursor.execute('''
                UPDATE sheet_formats 
                SET rows_count = ?, cells_per_row = ?, total_cells = ?, description = ?
                WHERE format_name = ?
            ''', (rows, cells_per_row, total, description, format_name))
            print(f"   [OK] Обновлен формат: {format_name}")
    
    conn.commit()
    
    # Показываем все форматы
    print("\n3. Текущие форматы в БД:")
    cursor.execute('SELECT id, format_name, rows_count, cells_per_row, total_cells, description FROM sheet_formats ORDER BY total_cells')
    formats_list = cursor.fetchall()
    for fmt in formats_list:
        print(f"   ID {fmt[0]}: {fmt[1]} - {fmt[2]} рядов x {fmt[3]} ячеек = {fmt[4]} всего ({fmt[5]})")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Форматы листов обновлены!")
    print("=" * 60)
    print("\n⚠️  ВАЖНО: Структура формата '35' указана приблизительно!")
    print("   Нужно уточнить реальную структуру (количество рядов и ячеек в ряду)")

if __name__ == '__main__':
    update_sheet_formats()

