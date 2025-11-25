#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Удаление придуманных форматов листов из базы данных
"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def remove_fake_formats():
    """Удаление придуманных форматов листов"""
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        return False
    
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("УДАЛЕНИЕ ПРИДУМАННЫХ ФОРМАТОВ ЛИСТОВ")
    print("=" * 60)
    
    # Список придуманных форматов для удаления
    fake_formats = ['Large', 'Medium', 'Small', 'Extra Small']
    
    print(f"\nУдаление форматов: {', '.join(fake_formats)}")
    
    # Проверяем, какие форматы есть в БД
    cursor.execute('SELECT format_name FROM sheet_formats WHERE format_name IN (?, ?, ?, ?)', fake_formats)
    existing = [row[0] for row in cursor.fetchall()]
    
    if existing:
        print(f"Найдено форматов для удаления: {len(existing)}")
        for fmt in existing:
            print(f"  - {fmt}")
        
        # Удаляем
        cursor.execute('DELETE FROM sheet_formats WHERE format_name IN (?, ?, ?, ?)', fake_formats)
        deleted = cursor.rowcount
        conn.commit()
        print(f"\n[OK] Удалено форматов: {deleted}")
    else:
        print("\n[INFO] Придуманные форматы не найдены в БД (возможно, уже удалены)")
    
    # Показываем оставшиеся форматы
    print("\nТекущие форматы в БД:")
    cursor.execute('SELECT id, format_name, rows_count, cells_per_row, total_cells, description FROM sheet_formats ORDER BY total_cells')
    remaining = cursor.fetchall()
    
    if remaining:
        for fmt in remaining:
            print(f"  ID {fmt[0]}: {fmt[1]} - {fmt[2]} рядов x {fmt[3]} ячеек = {fmt[4]} всего")
            if fmt[5]:
                print(f"    Описание: {fmt[5]}")
    else:
        print("  [INFO] В БД нет форматов листов")
        print("  [INFO] Добавьте реальные форматы через скрипт add_real_sheet_formats.py")
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Готово!")
    print("=" * 60)
    return True

if __name__ == '__main__':
    remove_fake_formats()










