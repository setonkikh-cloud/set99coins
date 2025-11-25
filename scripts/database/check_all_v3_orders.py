#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

print("="*80)
print("ПОЛНЫЙ АНАЛИЗ ПОСТАВКИ V3")
print("="*80)

# Проверяем поставку
cursor.execute('SELECT ROWID, supply_number, total_coins, total_amount, commission_percent FROM supplies WHERE ROWID = 435')
supply = cursor.fetchone()
print(f'\nПоставка V3:')
print(f'  ROWID={supply[0]}, номер={supply[1]}, монет={supply[2]}, сумма={supply[3]}, процент={supply[4]}%')

# Проверяем все order_items
print(f'\n' + "="*80)
print("ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
print("="*80)

cursor.execute('''
    SELECT 
        COUNT(*) as total_count,
        COALESCE(SUM(quantity), 0) as total_quantity,
        COALESCE(SUM(total_price), 0) as total_price_sum,
        COALESCE(SUM(commission_share), 0) as total_commission
    FROM order_items
    WHERE supply_id = 435
''')
stats = cursor.fetchone()
print(f'\nСтатистика:')
print(f'  Всего записей: {stats[0]}')
print(f'  Всего монет продано: {stats[1]}')
print(f'  Общая сумма продаж: {stats[2]:.2f} руб.')
print(f'  Накопленная комиссия: {stats[3]:.2f} руб.')

# Проверяем расчет комиссии
expected_commission = stats[2] * (supply[4] / 100)
print(f'\nОжидаемая комиссия (30% от {stats[2]:.2f}): {expected_commission:.2f} руб.')
print(f'Фактическая комиссия: {stats[3]:.2f} руб.')
print(f'Разница: {abs(expected_commission - stats[3]):.2f} руб.')

# Проверяем записи с нулевой или NULL комиссией
print(f'\n' + "="*80)
print("ПРОВЕРКА ЗАПИСЕЙ С НУЛЕВОЙ КОМИССИЕЙ")
print("="*80)

cursor.execute('''
    SELECT COUNT(*), COALESCE(SUM(total_price), 0)
    FROM order_items
    WHERE supply_id = 435 AND (commission_share = 0 OR commission_share IS NULL)
''')
zero_comm = cursor.fetchone()
print(f'Записей с commission_share = 0 или NULL: {zero_comm[0]}')
print(f'Сумма total_price для этих записей: {zero_comm[1]:.2f} руб.')
if zero_comm[1] > 0:
    print(f'Потерянная комиссия (30%): {zero_comm[1] * 0.3:.2f} руб.')

# Проверяем выплаты
print(f'\n' + "="*80)
print("ВЫПЛАТЫ")
print("="*80)

cursor.execute('''
    SELECT COUNT(*), COALESCE(SUM(sum_payment), 0)
    FROM supplier_payments
    WHERE supplier_id = 4583 AND related_supplies = "V3"
''')
payments = cursor.fetchone()
print(f'Всего выплат: {payments[0]}')
print(f'Общая сумма выплат: {payments[1]:.2f} руб.')

# Итог
print(f'\n' + "="*80)
print("ИТОГ")
print("="*80)
print(f'Накопленная комиссия: {stats[3]:.2f} руб.')
print(f'Выплачено: {payments[1]:.2f} руб.')
print(f'Разница: {payments[1] - stats[3]:.2f} руб.')

if payments[1] > stats[3]:
    print(f'\nВНИМАНИЕ: Выплачено больше, чем накоплено!')
    print(f'Возможные причины:')
    print(f'  1. Не все order_items имеют рассчитанную commission_share')
    print(f'  2. Есть заказы, которые не были учтены в расчете')
    print(f'  3. Комиссия была рассчитана неправильно')

conn.close()


# -*- coding: utf-8 -*-
import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

print("="*80)
print("ПОЛНЫЙ АНАЛИЗ ПОСТАВКИ V3")
print("="*80)

# Проверяем поставку
cursor.execute('SELECT ROWID, supply_number, total_coins, total_amount, commission_percent FROM supplies WHERE ROWID = 435')
supply = cursor.fetchone()
print(f'\nПоставка V3:')
print(f'  ROWID={supply[0]}, номер={supply[1]}, монет={supply[2]}, сумма={supply[3]}, процент={supply[4]}%')

# Проверяем все order_items
print(f'\n' + "="*80)
print("ORDER_ITEMS ДЛЯ ПОСТАВКИ V3")
print("="*80)

cursor.execute('''
    SELECT 
        COUNT(*) as total_count,
        COALESCE(SUM(quantity), 0) as total_quantity,
        COALESCE(SUM(total_price), 0) as total_price_sum,
        COALESCE(SUM(commission_share), 0) as total_commission
    FROM order_items
    WHERE supply_id = 435
''')
stats = cursor.fetchone()
print(f'\nСтатистика:')
print(f'  Всего записей: {stats[0]}')
print(f'  Всего монет продано: {stats[1]}')
print(f'  Общая сумма продаж: {stats[2]:.2f} руб.')
print(f'  Накопленная комиссия: {stats[3]:.2f} руб.')

# Проверяем расчет комиссии
expected_commission = stats[2] * (supply[4] / 100)
print(f'\nОжидаемая комиссия (30% от {stats[2]:.2f}): {expected_commission:.2f} руб.')
print(f'Фактическая комиссия: {stats[3]:.2f} руб.')
print(f'Разница: {abs(expected_commission - stats[3]):.2f} руб.')

# Проверяем записи с нулевой или NULL комиссией
print(f'\n' + "="*80)
print("ПРОВЕРКА ЗАПИСЕЙ С НУЛЕВОЙ КОМИССИЕЙ")
print("="*80)

cursor.execute('''
    SELECT COUNT(*), COALESCE(SUM(total_price), 0)
    FROM order_items
    WHERE supply_id = 435 AND (commission_share = 0 OR commission_share IS NULL)
''')
zero_comm = cursor.fetchone()
print(f'Записей с commission_share = 0 или NULL: {zero_comm[0]}')
print(f'Сумма total_price для этих записей: {zero_comm[1]:.2f} руб.')
if zero_comm[1] > 0:
    print(f'Потерянная комиссия (30%): {zero_comm[1] * 0.3:.2f} руб.')

# Проверяем выплаты
print(f'\n' + "="*80)
print("ВЫПЛАТЫ")
print("="*80)

cursor.execute('''
    SELECT COUNT(*), COALESCE(SUM(sum_payment), 0)
    FROM supplier_payments
    WHERE supplier_id = 4583 AND related_supplies = "V3"
''')
payments = cursor.fetchone()
print(f'Всего выплат: {payments[0]}')
print(f'Общая сумма выплат: {payments[1]:.2f} руб.')

# Итог
print(f'\n' + "="*80)
print("ИТОГ")
print("="*80)
print(f'Накопленная комиссия: {stats[3]:.2f} руб.')
print(f'Выплачено: {payments[1]:.2f} руб.')
print(f'Разница: {payments[1] - stats[3]:.2f} руб.')

if payments[1] > stats[3]:
    print(f'\nВНИМАНИЕ: Выплачено больше, чем накоплено!')
    print(f'Возможные причины:')
    print(f'  1. Не все order_items имеют рассчитанную commission_share')
    print(f'  2. Есть заказы, которые не были учтены в расчете')
    print(f'  3. Комиссия была рассчитана неправильно')

conn.close()


