import sqlite3

DATABASE = 'dataexpress_clean.db'

conn = sqlite3.connect(DATABASE)
cursor = conn.cursor()

# Получаем форматы
cursor.execute('SELECT id, format_name, total_cells FROM sheet_formats')
formats = cursor.fetchall()
formats_map = {f[2]: f[0] for f in formats}

print("Форматы в БД:")
for f in formats:
    print(f"  ID {f[0]}: {f[1]} - {f[2]} ячеек")

# Получаем листы альбома 1
cursor.execute('''
    SELECT sheet_number, COUNT(*) as total
    FROM coin_locations
    WHERE album_number = 1
    GROUP BY sheet_number
''')
sheets = cursor.fetchall()

print("\nЛисты альбома 1:")
for s in sheets:
    sheet_num = s[0]
    total = s[1]
    format_id = formats_map.get(total, None)
    format_name = next((f[1] for f in formats if f[0] == format_id), 'не найден') if format_id else 'не найден'
    print(f"  Лист {sheet_num}: {total} ячеек -> формат ID {format_id} ({format_name})")

conn.close()

