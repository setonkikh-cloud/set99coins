import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def delete_sheet(album_number, sheet_number):
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    # Проверяем существование листа
    cursor.execute('''
        SELECT COUNT(*) FROM coin_locations
        WHERE album_number = ? AND sheet_number = ?
    ''', (album_number, sheet_number))
    count = cursor.fetchone()[0]
    
    if count == 0:
        print(f"Лист {sheet_number} в альбоме {album_number} не найден")
        conn.close()
        return False
    
    print(f"Найдено ячеек в листе {sheet_number} альбома {album_number}: {count}")
    
    # Получаем ID всех ячеек листа для удаления результатов инвентаризации
    cursor.execute('''
        SELECT id FROM coin_locations
        WHERE album_number = ? AND sheet_number = ?
    ''', (album_number, sheet_number))
    cell_ids = [row[0] for row in cursor.fetchall()]
    
    # Удаляем связанные результаты инвентаризации
    if cell_ids:
        placeholders = ','.join(['?'] * len(cell_ids))
        cursor.execute(f'''
            DELETE FROM inventory_results
            WHERE coin_location_id IN ({placeholders})
        ''', cell_ids)
        print(f"Удалено результатов инвентаризации: {cursor.rowcount}")
    
    # Удаляем все ячейки листа
    cursor.execute('''
        DELETE FROM coin_locations
        WHERE album_number = ? AND sheet_number = ?
    ''', (album_number, sheet_number))
    
    deleted = cursor.rowcount
    conn.commit()
    conn.close()
    
    print(f"[OK] Удалено ячеек: {deleted}")
    print(f"[OK] Лист {sheet_number} в альбоме {album_number} удален")
    return True

if __name__ == '__main__':
    if len(sys.argv) >= 3:
        album = int(sys.argv[1])
        sheet = int(sys.argv[2])
        delete_sheet(album, sheet)
    else:
        # Удаляем лист 1 альбома 1 по умолчанию
        delete_sheet(1, 1)










