import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def add_delivery_indexation_field():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    print("=" * 80)
    print("Добавление поля delivery_cost_updated_at в таблицу contractors")
    print("=" * 80)
    
    try:
        # Проверяем, существует ли уже поле
        cursor.execute("PRAGMA table_info(contractors)")
        columns = cursor.fetchall()
        column_names = [col[1] for col in columns]
        
        if 'delivery_cost_updated_at' in column_names:
            print("  [SKIP] Поле delivery_cost_updated_at уже существует")
            conn.close()
            return True
        
        # Добавляем поле
        print("  [CREATE] Добавляю поле delivery_cost_updated_at...")
        cursor.execute('''
            ALTER TABLE contractors 
            ADD COLUMN delivery_cost_updated_at TEXT
        ''')
        
        # Устанавливаем текущую дату для всех контрагентов, у которых есть delivery_cost
        print("  [UPDATE] Устанавливаю текущую дату для контрагентов с delivery_cost...")
        cursor.execute('''
            UPDATE contractors 
            SET delivery_cost_updated_at = datetime('now')
            WHERE delivery_cost IS NOT NULL 
              AND delivery_cost != '' 
              AND delivery_cost != '0,00'
              AND delivery_cost != '0.00'
        ''')
        
        updated_count = cursor.rowcount
        print(f"  [OK] Обновлено {updated_count} записей")
        
        conn.commit()
        print("\n[OK] Поле успешно добавлено!")
        conn.close()
        return True
        
    except Exception as e:
        print(f"  [ERROR] Ошибка при добавлении поля: {e}")
        import traceback
        traceback.print_exc()
        conn.rollback()
        conn.close()
        return False

if __name__ == "__main__":
    if not os.path.exists(DATABASE):
        print(f"База данных {DATABASE} не найдена!")
        exit(1)
    
    if add_delivery_indexation_field():
        print("\n[OK] Готово!")
    else:
        print("\n[ERROR] Произошла ошибка")
        exit(1)

