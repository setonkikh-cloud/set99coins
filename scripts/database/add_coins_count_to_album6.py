#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Добавление поля coins_count в таблицу coin_locations для альбома 6
Это поле хранит количество монет в ряду (от 1 до 5)
"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

def add_coins_count_field():
    """Добавление поля coins_count"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("=" * 60)
    print("ДОБАВЛЕНИЕ ПОЛЯ coins_count ДЛЯ АЛЬБОМА 6")
    print("=" * 60)
    
    # Проверяем, есть ли уже поле coins_count
    cursor.execute("PRAGMA table_info(coin_locations)")
    columns = [row[1] for row in cursor.fetchall()]
    
    if 'coins_count' in columns:
        print("\n[OK] Поле coins_count уже существует")
    else:
        print("\n1. Добавление поля coins_count...")
        cursor.execute('ALTER TABLE coin_locations ADD COLUMN coins_count INTEGER DEFAULT 0')
        print("   [OK] Поле coins_count добавлено")
        
        # Для существующих записей альбома 6 устанавливаем coins_count = 1 (если ячейка занята)
        print("\n2. Обновление существующих записей альбома 6...")
        cursor.execute('''
            UPDATE coin_locations
            SET coins_count = 1
            WHERE album_number = 6 AND status = 'occupied' AND coins_count = 0
        ''')
        updated = cursor.rowcount
        print(f"   [OK] Обновлено записей: {updated}")
    
    conn.commit()
    conn.close()
    
    print("\n" + "=" * 60)
    print("[OK] Готово!")
    print("=" * 60)

if __name__ == '__main__':
    add_coins_count_field()






