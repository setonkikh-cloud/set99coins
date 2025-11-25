#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Исправление роли контрагента Ваучер"""

import sqlite3
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dataexpress_clean.db')

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Находим контрагента Ваучер
cursor.execute('SELECT ROWID, login, contractor_type FROM contractors WHERE ROWID = 4583')
contractor = cursor.fetchone()

if contractor:
    contractor_id = contractor[0]
    login = contractor[1]
    old_type = contractor[2]
    
    print(f"Контрагент: ID={contractor_id}, login={login}")
    print(f"Старая роль: {old_type} (bin: {bin(old_type)})")
    
    # Проверяем биты
    is_buyer = (old_type & 1) == 1
    is_supplier = (old_type & 2) == 2
    is_commissioner = (old_type & 4) == 4
    
    print(f"Роли: Покупатель={is_buyer}, Поставщик={is_supplier}, Комиссионер={is_commissioner}")
    
    # Проверяем поставки
    cursor.execute('SELECT COUNT(*) FROM supplies WHERE supplier_id = ?', (contractor_id,))
    supplies_count = cursor.fetchone()[0]
    print(f"Количество поставок: {supplies_count}")
    
    # Исправляем роль: если есть комиссионер, но нет поставщика, добавляем поставщика
    # Если есть комиссионер и поставщик - оставляем как есть
    # Если есть комиссионер без поставщика - добавляем поставщика
    new_type = old_type
    
    if is_commissioner and not is_supplier:
        # Комиссионер без поставщика - добавляем поставщика
        new_type = old_type | 2  # Добавляем бит 2 (Поставщик)
        print(f"\nИСПРАВЛЕНИЕ: Комиссионер без поставщика - добавляем поставщика")
        print(f"Новая роль: {new_type} (bin: {bin(new_type)})")
        
        cursor.execute('UPDATE contractors SET contractor_type = ? WHERE ROWID = ?', (new_type, contractor_id))
        conn.commit()
        print(f"[OK] Роль обновлена")
    else:
        print(f"\nРоль корректна, исправление не требуется")

conn.close()

