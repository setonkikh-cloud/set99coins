#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Очистка одиночных записей в coin_locations, созданных автоматически при импорте Excel
Удаляем записи для листов, которые не соответствуют форматам листов (меньше минимального формата)
"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

def cleanup_orphaned_sheets():
    """Удаление одиночных записей, созданных автоматически"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ОЧИСТКА ОДИНОЧНЫХ ЗАПИСЕЙ (АВТОМАТИЧЕСКИ СОЗДАННЫХ)")
    print("=" * 60)
    
    # Получаем минимальный формат листа (наименьшее количество ячеек)
    cursor.execute('SELECT MIN(total_cells) FROM sheet_formats')
    min_format = cursor.fetchone()[0]
    
    print(f"\nМинимальный формат листа: {min_format} ячеек")
    print("Будут удалены все листы с количеством ячеек меньше этого значения")
    
    # Находим листы с количеством ячеек меньше минимального формата
    cursor.execute('''
        SELECT 
            album_number,
            sheet_number,
            COUNT(*) as cell_count
        FROM coin_locations
        GROUP BY album_number, sheet_number
        HAVING COUNT(*) < ?
        ORDER BY album_number, sheet_number
    ''', (min_format,))
    
    orphaned_sheets = cursor.fetchall()
    
    if not orphaned_sheets:
        print("\n[OK] Одиночных записей не найдено")
        conn.close()
        return
    
    print(f"\nНайдено листов для удаления: {len(orphaned_sheets)}")
    print("\nСписок листов для удаления:")
    for sheet in orphaned_sheets:
        print(f"  Альбом {sheet[0]}, Лист {sheet[1]}: {sheet[2]} ячеек")
    
    # Подсчитываем общее количество записей для удаления
    total_deleted = 0
    for sheet in orphaned_sheets:
        album = sheet[0]
        sheet_num = sheet[1]
        cursor.execute('''
            DELETE FROM coin_locations
            WHERE album_number = ? AND sheet_number = ?
        ''', (album, sheet_num))
        deleted = cursor.rowcount
        total_deleted += deleted
        print(f"  [OK] Удалено {deleted} записей из альбома {album}, лист {sheet_num}")
    
    conn.commit()
    conn.close()
    
    print(f"\n" + "=" * 60)
    print(f"[OK] Очистка завершена! Удалено записей: {total_deleted}")
    print("=" * 60)

if __name__ == '__main__':
    cleanup_orphaned_sheets()






