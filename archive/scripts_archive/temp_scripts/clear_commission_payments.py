import sqlite3
import shutil
from datetime import datetime
import os

# Создаем резервную копию
db_path = 'dataexpress_clean.db'
backup_dir = 'backups'
if not os.path.exists(backup_dir):
    os.makedirs(backup_dir)

timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
backup_path = os.path.join(backup_dir, f'dataexpress_clean_backup_{timestamp}.db')

print(f"Создаю резервную копию: {backup_path}")
shutil.copy2(db_path, backup_path)
print(f"Резервная копия создана успешно!\n")

# Подключаемся к базе
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Получаем все supplier_id комиссионеров
print("Нахожу комиссионеров...")
cursor.execute('''
    SELECT DISTINCT supplier_id
    FROM supplies
    WHERE is_commission = 1 AND supplier_id IS NOT NULL
''')
supplier_ids = [row[0] for row in cursor.fetchall()]

print(f"Найдено комиссионеров: {len(supplier_ids)}")
if supplier_ids:
    print(f"ID комиссионеров: {supplier_ids}\n")
    
    # Проверяем количество выплат перед удалением
    placeholders = ','.join(['?'] * len(supplier_ids))
    cursor.execute(f'''
        SELECT COUNT(*), COALESCE(SUM(sum_payment), 0)
        FROM supplier_payments
        WHERE supplier_id IN ({placeholders})
    ''', supplier_ids)
    result = cursor.fetchone()
    count = result[0] if result else 0
    total_amount = float(result[1]) if result and result[1] else 0.0
    
    print(f"Найдено выплат для удаления: {count}")
    print(f"Общая сумма выплат: {total_amount:,.2f} руб.\n")
    
    if count > 0:
        # Удаляем выплаты
        print("Удаляю выплаты...")
        cursor.execute(f'''
            DELETE FROM supplier_payments
            WHERE supplier_id IN ({placeholders})
        ''', supplier_ids)
        
        deleted_count = cursor.rowcount
        conn.commit()
        
        print(f"Удалено выплат: {deleted_count}")
        print("Все выплаты по комиссионным поставкам удалены!\n")
    else:
        print("Нет выплат для удаления.\n")
else:
    print("Комиссионеры не найдены.\n")

conn.close()
print("Готово!")


