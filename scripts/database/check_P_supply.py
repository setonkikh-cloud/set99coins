#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

cursor.execute('SELECT ROWID, supply_number, supplier_id, purchase_date FROM supplies WHERE supply_number = "P"')
row = cursor.fetchone()

if row:
    print(f'Поставка P: ID={row[0]}, supplier_id={row[2]}, дата={row[3]}')
    
    if row[2]:
        cursor.execute('SELECT id, login, full_name FROM contractors WHERE id = ?', (row[2],))
        supplier = cursor.fetchone()
        if supplier:
            print(f'Поставщик: ID={supplier[0]}, логин={supplier[1]}, имя={supplier[2]}')
        else:
            print('Поставщик не найден')
    else:
        print('supplier_id = NULL (нет поставщика)')

conn.close()


# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

cursor.execute('SELECT ROWID, supply_number, supplier_id, purchase_date FROM supplies WHERE supply_number = "P"')
row = cursor.fetchone()

if row:
    print(f'Поставка P: ID={row[0]}, supplier_id={row[2]}, дата={row[3]}')
    
    if row[2]:
        cursor.execute('SELECT id, login, full_name FROM contractors WHERE id = ?', (row[2],))
        supplier = cursor.fetchone()
        if supplier:
            print(f'Поставщик: ID={supplier[0]}, логин={supplier[1]}, имя={supplier[2]}')
        else:
            print('Поставщик не найден')
    else:
        print('supplier_id = NULL (нет поставщика)')

conn.close()


