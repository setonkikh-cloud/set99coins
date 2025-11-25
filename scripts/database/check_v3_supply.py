#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

cursor.execute('SELECT ROWID, supply_number, supplier_id, is_commission, commission_percent FROM supplies WHERE supply_number = "V3"')
row = cursor.fetchone()

if row:
    print(f'Поставка V3: ID={row[0]}, supplier_id={row[2]}, комиссионная={bool(row[3])}, процент={row[4]}%')
    
    if row[2]:
        cursor.execute('SELECT ROWID, login, full_name FROM contractors WHERE ROWID = ?', (row[2],))
        supplier = cursor.fetchone()
        if supplier:
            print(f'Комиссионер: ID={supplier[0]}, логин={supplier[1]}, имя={supplier[2]}')
        else:
            print('Комиссионер не найден')
    else:
        print('supplier_id = NULL (нет комиссионера)')
else:
    print('Поставка V3 не найдена')

conn.close()


# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

cursor.execute('SELECT ROWID, supply_number, supplier_id, is_commission, commission_percent FROM supplies WHERE supply_number = "V3"')
row = cursor.fetchone()

if row:
    print(f'Поставка V3: ID={row[0]}, supplier_id={row[2]}, комиссионная={bool(row[3])}, процент={row[4]}%')
    
    if row[2]:
        cursor.execute('SELECT ROWID, login, full_name FROM contractors WHERE ROWID = ?', (row[2],))
        supplier = cursor.fetchone()
        if supplier:
            print(f'Комиссионер: ID={supplier[0]}, логин={supplier[1]}, имя={supplier[2]}')
        else:
            print('Комиссионер не найден')
    else:
        print('supplier_id = NULL (нет комиссионера)')
else:
    print('Поставка V3 не найдена')

conn.close()


