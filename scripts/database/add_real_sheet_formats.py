#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Добавление реальных форматов листов в базу данных
На основе реальных альбомов для монет
"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def add_real_sheet_formats():
    """Добавление реальных форматов листов"""
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        return False
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ДОБАВЛЕНИЕ РЕАЛЬНЫХ ФОРМАТОВ ЛИСТОВ")
    print("=" * 60)
    
    # ВАЖНО: Добавьте сюда реальные форматы на основе картинки/описания
    # Формат: (название, количество_рядов, ячеек_в_ряду, всего_ячеек, описание)
    real_formats = [
        # Тип-1 (24) - стандартный формат для альбомов монет
        # Структура: 4 ряда по 6 ячеек = 24 ячейки
        ('Тип-1 (24)', 4, 6, 24, 'Стандартный лист на 24 ячейки - 4 ряда по 6 ячеек'),
    ]
    
    if not real_formats:
        print("\n⚠️  ВНИМАНИЕ: Список форматов пуст!")
        print("   Добавьте реальные форматы в переменную real_formats в этом скрипте")
        print("   Формат: (название, ряды, ячеек_в_ряду, всего, описание)")
        conn.close()
        return False
    
    print(f"\nДобавление {len(real_formats)} форматов...")
    
    added_count = 0
    updated_count = 0
    
    for format_name, rows, cells_per_row, total, description in real_formats:
        try:
            # Проверяем, существует ли уже такой формат
            cursor.execute('SELECT id FROM sheet_formats WHERE format_name = ?', (format_name,))
            existing = cursor.fetchone()
            
            if existing:
                # Обновляем существующий
                cursor.execute('''
                    UPDATE sheet_formats 
                    SET rows_count = ?, cells_per_row = ?, total_cells = ?, description = ?
                    WHERE format_name = ?
                ''', (rows, cells_per_row, total, description, format_name))
                updated_count += 1
                print(f"  [UPDATE] {format_name}: {rows} рядов x {cells_per_row} ячеек = {total} всего")
            else:
                # Добавляем новый
                cursor.execute('''
                    INSERT INTO sheet_formats (format_name, rows_count, cells_per_row, total_cells, description)
                    VALUES (?, ?, ?, ?, ?)
                ''', (format_name, rows, cells_per_row, total, description))
                added_count += 1
                print(f"  [ADD] {format_name}: {rows} рядов x {cells_per_row} ячеек = {total} всего")
        except Exception as e:
            print(f"  [ERROR] Ошибка при добавлении формата {format_name}: {e}")
    
    conn.commit()
    
    # Показываем все форматы
    print("\n" + "=" * 60)
    print("ТЕКУЩИЕ ФОРМАТЫ В БД:")
    print("=" * 60)
    cursor.execute('SELECT id, format_name, rows_count, cells_per_row, total_cells, description FROM sheet_formats ORDER BY total_cells')
    all_formats = cursor.fetchall()
    
    if all_formats:
        for fmt in all_formats:
            print(f"  ID {fmt[0]}: {fmt[1]} - {fmt[2]} рядов x {fmt[3]} ячеек = {fmt[4]} всего")
            if fmt[5]:
                print(f"    Описание: {fmt[5]}")
    else:
        print("  [INFO] В БД нет форматов листов")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print(f"[OK] Добавлено: {added_count}, Обновлено: {updated_count}")
    print("=" * 60)
    return True

if __name__ == '__main__':
    add_real_sheet_formats()

