import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

# Ищем поставки с R
cursor.execute("SELECT ROWID, supply_number, total_coins, total_amount FROM supplies WHERE supply_number LIKE 'R%' OR supply_number LIKE '%R%' ORDER BY supply_number")
rows = cursor.fetchall()

print(f'Найдено поставок с R: {len(rows)}')
for r in rows:
    print(f'  ROWID: {r[0]}, Номер: {r[1]}, Монет: {r[2]}, Сумма: {r[3]}')

# Проверяем общее количество поставок
cursor.execute("SELECT COUNT(*) FROM supplies WHERE supply_number IS NOT NULL AND supply_number != ''")
total = cursor.fetchone()[0]
print(f'\nВсего поставок: {total}')

# Проверяем первые 100 по старой сортировке
cursor.execute("""
    SELECT ROWID, supply_number 
    FROM supplies
    WHERE supply_number IS NOT NULL AND supply_number != ''
    ORDER BY purchase_date DESC, supply_number DESC
    LIMIT 100
""")
first_100 = cursor.fetchall()
print(f'\nПервые 100 поставок (старая сортировка):')
for r in first_100[:20]:
    print(f'  {r[1]}')
    
# Проверяем, есть ли R в первых 100
has_r = any('R' in str(r[1]).upper() for r in first_100)
print(f'\nЕсть ли R в первых 100: {has_r}')

# Проверяем новую сортировку
cursor.execute("""
    SELECT ROWID, supply_number 
    FROM supplies
    WHERE supply_number IS NOT NULL AND supply_number != ''
    ORDER BY 
        CASE 
            WHEN supply_number GLOB '[0-9]*' THEN 0
            ELSE 1
        END,
        CASE 
            WHEN supply_number GLOB '[0-9]*' THEN CAST(supply_number AS INTEGER)
            ELSE 0
        END DESC,
        supply_number ASC
""")
new_sort = cursor.fetchall()
r_supplies = [r for r in new_sort if 'R' in str(r[1]).upper()]
print(f'\nПоставки с R в новой сортировке (всего {len(new_sort)} поставок):')
for r in r_supplies:
    pos = new_sort.index(r) + 1
    print(f'  {r[1]} (позиция {pos} из {len(new_sort)})')

conn.close()

