#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import pandas as pd
import sqlite3

excel_file = r'D:\Dropbox\CURSOR2\temp1.xlsx'
db_file = 'dataexpress_clean.db'

print("="*80)
print("СРАВНЕНИЕ EXCEL И БАЗЫ ДАННЫХ")
print("="*80)

# Читаем Excel
df = pd.read_excel(excel_file)
print(f'\nExcel файл:')
print(f'  Всего строк: {len(df)}')
print(f'  Колонки: {list(df.columns)}')

# Находим колонку со стоимостью
cost_col = None
for col in df.columns:
    if 'стоимость' in str(col).lower() or 'cost' in str(col).lower():
        cost_col = col
        break

if cost_col:
    excel_total = df[cost_col].sum()
    print(f'  Сумма продаж (колонка "{cost_col}"): {excel_total:.2f} руб.')
    # Ожидаемая комиссия 30%
    excel_commission = excel_total * 0.3
    print(f'  Ожидаемая комиссия (30%): {excel_commission:.2f} руб.')

# Проверяем базу данных
conn = sqlite3.connect(db_file)
cursor = conn.cursor()

cursor.execute('''
    SELECT 
        COUNT(*) as count,
        COALESCE(SUM(quantity), 0) as total_qty,
        COALESCE(SUM(total_price), 0) as total_price,
        COALESCE(SUM(commission_share), 0) as total_commission
    FROM order_items
    WHERE supply_id = 435
''')
db_stats = cursor.fetchone()

print(f'\nБаза данных (order_items для supply_id=435):')
print(f'  Всего записей: {db_stats[0]}')
print(f'  Всего монет: {db_stats[1]}')
print(f'  Сумма продаж: {db_stats[2]:.2f} руб.')
print(f'  Накопленная комиссия: {db_stats[3]:.2f} руб.')

# Проверяем выплаты
cursor.execute('''
    SELECT COUNT(*), COALESCE(SUM(sum_payment), 0)
    FROM supplier_payments
    WHERE supplier_id = 4583 AND related_supplies = "V3"
''')
payments = cursor.fetchone()

print(f'\nВыплаты:')
print(f'  Всего выплат: {payments[0]}')
print(f'  Общая сумма: {payments[1]:.2f} руб.')

# Анализ
print(f'\n' + "="*80)
print("АНАЛИЗ")
print("="*80)

if cost_col:
    print(f'\nExcel показывает продаж на: {excel_total:.2f} руб.')
    print(f'База данных показывает продаж на: {db_stats[2]:.2f} руб.')
    print(f'Разница: {abs(excel_total - db_stats[2]):.2f} руб.')
    
    if excel_total > db_stats[2]:
        print(f'\nВНИМАНИЕ: В Excel больше продаж, чем в базе данных!')
        print(f'Это означает, что не все заказы из Excel были импортированы в базу.')
        print(f'Недостающая сумма продаж: {excel_total - db_stats[2]:.2f} руб.')
        print(f'Недостающая комиссия (30%): {(excel_total - db_stats[2]) * 0.3:.2f} руб.')

print(f'\nНакоплено комиссии: {db_stats[3]:.2f} руб.')
print(f'Выплачено: {payments[1]:.2f} руб.')
print(f'Разница: {payments[1] - db_stats[3]:.2f} руб.')

if payments[1] > db_stats[3]:
    missing_commission = payments[1] - db_stats[3]
    print(f'\nВЫВОД: Выплачено больше, чем накоплено на {missing_commission:.2f} руб.')
    print(f'Это означает, что либо:')
    print(f'  1. Не все заказы учтены в базе (недостает ~{missing_commission / 0.3:.2f} руб. продаж)')
    print(f'  2. Или выплаты были сделаны "вперед" по еще не проданным монетам')

conn.close()


# -*- coding: utf-8 -*-
import pandas as pd
import sqlite3

excel_file = r'D:\Dropbox\CURSOR2\temp1.xlsx'
db_file = 'dataexpress_clean.db'

print("="*80)
print("СРАВНЕНИЕ EXCEL И БАЗЫ ДАННЫХ")
print("="*80)

# Читаем Excel
df = pd.read_excel(excel_file)
print(f'\nExcel файл:')
print(f'  Всего строк: {len(df)}')
print(f'  Колонки: {list(df.columns)}')

# Находим колонку со стоимостью
cost_col = None
for col in df.columns:
    if 'стоимость' in str(col).lower() or 'cost' in str(col).lower():
        cost_col = col
        break

if cost_col:
    excel_total = df[cost_col].sum()
    print(f'  Сумма продаж (колонка "{cost_col}"): {excel_total:.2f} руб.')
    # Ожидаемая комиссия 30%
    excel_commission = excel_total * 0.3
    print(f'  Ожидаемая комиссия (30%): {excel_commission:.2f} руб.')

# Проверяем базу данных
conn = sqlite3.connect(db_file)
cursor = conn.cursor()

cursor.execute('''
    SELECT 
        COUNT(*) as count,
        COALESCE(SUM(quantity), 0) as total_qty,
        COALESCE(SUM(total_price), 0) as total_price,
        COALESCE(SUM(commission_share), 0) as total_commission
    FROM order_items
    WHERE supply_id = 435
''')
db_stats = cursor.fetchone()

print(f'\nБаза данных (order_items для supply_id=435):')
print(f'  Всего записей: {db_stats[0]}')
print(f'  Всего монет: {db_stats[1]}')
print(f'  Сумма продаж: {db_stats[2]:.2f} руб.')
print(f'  Накопленная комиссия: {db_stats[3]:.2f} руб.')

# Проверяем выплаты
cursor.execute('''
    SELECT COUNT(*), COALESCE(SUM(sum_payment), 0)
    FROM supplier_payments
    WHERE supplier_id = 4583 AND related_supplies = "V3"
''')
payments = cursor.fetchone()

print(f'\nВыплаты:')
print(f'  Всего выплат: {payments[0]}')
print(f'  Общая сумма: {payments[1]:.2f} руб.')

# Анализ
print(f'\n' + "="*80)
print("АНАЛИЗ")
print("="*80)

if cost_col:
    print(f'\nExcel показывает продаж на: {excel_total:.2f} руб.')
    print(f'База данных показывает продаж на: {db_stats[2]:.2f} руб.')
    print(f'Разница: {abs(excel_total - db_stats[2]):.2f} руб.')
    
    if excel_total > db_stats[2]:
        print(f'\nВНИМАНИЕ: В Excel больше продаж, чем в базе данных!')
        print(f'Это означает, что не все заказы из Excel были импортированы в базу.')
        print(f'Недостающая сумма продаж: {excel_total - db_stats[2]:.2f} руб.')
        print(f'Недостающая комиссия (30%): {(excel_total - db_stats[2]) * 0.3:.2f} руб.')

print(f'\nНакоплено комиссии: {db_stats[3]:.2f} руб.')
print(f'Выплачено: {payments[1]:.2f} руб.')
print(f'Разница: {payments[1] - db_stats[3]:.2f} руб.')

if payments[1] > db_stats[3]:
    missing_commission = payments[1] - db_stats[3]
    print(f'\nВЫВОД: Выплачено больше, чем накоплено на {missing_commission:.2f} руб.')
    print(f'Это означает, что либо:')
    print(f'  1. Не все заказы учтены в базе (недостает ~{missing_commission / 0.3:.2f} руб. продаж)')
    print(f'  2. Или выплаты были сделаны "вперед" по еще не проданным монетам')

conn.close()


