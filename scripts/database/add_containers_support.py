"""
Скрипт для добавления поддержки контейнеров на складе
"""
import sqlite3
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATABASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'dataexpress_clean.db')

def add_containers_support():
    """Добавляет поддержку контейнеров в базу данных"""
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    try:
        # Создаем таблицу containers
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS containers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Проверяем, есть ли уже поле container_id в coin_locations
        cursor.execute('PRAGMA table_info(coin_locations)')
        columns = [row[1] for row in cursor.fetchall()]
        
        if 'container_id' not in columns:
            # Добавляем поле container_id в coin_locations
            cursor.execute('ALTER TABLE coin_locations ADD COLUMN container_id INTEGER')
            
            # Делаем поля альбома nullable (если они еще не nullable)
            # SQLite не поддерживает изменение NOT NULL, поэтому создаем новую таблицу
            print("Создаю новую структуру таблицы coin_locations...")
            
            # Создаем новую таблицу с нужной структурой
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS coin_locations_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    coin_identifier TEXT NOT NULL,
                    supply_id INTEGER,
                    coin_description TEXT,
                    album_number INTEGER,
                    sheet_number INTEGER,
                    row_number INTEGER,
                    cell_number INTEGER,
                    container_id INTEGER,
                    status TEXT DEFAULT 'occupied',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (container_id) REFERENCES containers(id)
                )
            ''')
            
            # Копируем данные из старой таблицы
            cursor.execute('''
                INSERT INTO coin_locations_new 
                (id, coin_identifier, supply_id, coin_description, album_number, 
                 sheet_number, row_number, cell_number, status, created_at, updated_at)
                SELECT 
                    id, coin_identifier, supply_id, coin_description, album_number,
                    sheet_number, row_number, cell_number, status, created_at, updated_at
                FROM coin_locations
            ''')
            
            # Удаляем старую таблицу
            cursor.execute('DROP TABLE coin_locations')
            
            # Переименовываем новую таблицу
            cursor.execute('ALTER TABLE coin_locations_new RENAME TO coin_locations')
            
            print("Таблица coin_locations обновлена")
        else:
            print("Поле container_id уже существует")
        
        conn.commit()
        print("[OK] Поддержка контейнеров добавлена")
        
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] Ошибка: {e}")
        import traceback
        traceback.print_exc()
    finally:
        conn.close()

if __name__ == '__main__':
    add_containers_support()

