import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Проверяем лист 1 в альбоме 1
cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE album_number = 1 AND sheet_number = 1')
count = cursor.fetchone()[0]

print(f"Листов в альбоме 1, лист 1: {count} ячеек")

if count > 0:
    cursor.execute('SELECT id, coin_identifier, status, row_number, cell_number FROM coin_locations WHERE album_number = 1 AND sheet_number = 1 LIMIT 10')
    cells = cursor.fetchall()
    print(f"\nПервые 10 ячеек листа 1 альбома 1:")
    for c in cells:
        coin_id = c[1] if c[1] else "пусто"
        print(f"  ID {c[0]}: {coin_id}, статус: {c[2]}, ряд {c[3]}, ячейка {c[4]}")
    
    # Показываем статистику
    cursor.execute('''
        SELECT status, COUNT(*) 
        FROM coin_locations 
        WHERE album_number = 1 AND sheet_number = 1 
        GROUP BY status
    ''')
    stats = cursor.fetchall()
    print(f"\nСтатистика по статусам:")
    for stat in stats:
        print(f"  {stat[0]}: {stat[1]} ячеек")

conn.close()

