import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Проверяем листы альбома 1
cursor.execute('''
    SELECT 
        sheet_number,
        COUNT(*) as total,
        SUM(CASE WHEN status = 'occupied' THEN 1 ELSE 0 END) as occupied,
        SUM(CASE WHEN status = 'empty' THEN 1 ELSE 0 END) as empty,
        SUM(CASE WHEN status = 'damaged' THEN 1 ELSE 0 END) as damaged
    FROM coin_locations
    WHERE album_number = 1
    GROUP BY sheet_number
    ORDER BY sheet_number
''')

sheets = cursor.fetchall()

print("Листы альбома 1:")
print("=" * 60)

if sheets:
    for s in sheets:
        sheet_num = s[0]
        total = s[1]
        occupied = s[2]
        empty = s[3]
        damaged = s[4]
        print(f"Лист {sheet_num}: всего={total}, занято={occupied}, пусто={empty}, повреждено={damaged}")
else:
    print("Листов не найдено")

conn.close()

