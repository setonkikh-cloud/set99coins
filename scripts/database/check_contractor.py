#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка контрагента Ваучер"""

import sqlite3
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATABASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dataexpress_clean.db')

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Ищем контрагента
cursor.execute('''
    SELECT ROWID, login, full_name, contractor_type 
    FROM contractors 
    WHERE ROWID IN (45, 83) OR login LIKE "%Ваучер%" OR full_name LIKE "%Ваучер%"
''')

rows = cursor.fetchall()
print("Найденные контрагенты:")
for r in rows:
    contractor_id = r[0]
    login = r[1]
    name = r[2]
    ctype = r[3]
    
    # Разбираем битовые флаги
    is_buyer = (ctype & 1) == 1
    is_supplier = (ctype & 2) == 2
    is_commissioner = (ctype & 4) == 4
    
    print(f"\nID: {contractor_id}")
    print(f"Login: {login}")
    print(f"Name: {name}")
    print(f"contractor_type: {ctype} (bin: {bin(ctype)})")
    print(f"Роли: Покупатель={is_buyer}, Поставщик={is_supplier}, Комиссионер={is_commissioner}")
    
    # Проверяем поставки
    cursor.execute('SELECT COUNT(*) FROM supplies WHERE supplier_id = ?', (contractor_id,))
    supplies_count = cursor.fetchone()[0]
    print(f"Количество поставок: {supplies_count}")
    
    if supplies_count > 0:
        cursor.execute('SELECT ROWID, supply_number, purchase_date FROM supplies WHERE supplier_id = ? LIMIT 5', (contractor_id,))
        supplies = cursor.fetchall()
        print("Первые поставки:")
        for s in supplies:
            print(f"  ID={s[0]}, номер={s[1]}, дата={s[2]}")

conn.close()

