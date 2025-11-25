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

order_ids = [40349, 40420, 40418, 40385, 40376, 40438, 40437, 40362, 40448, 40449]

print("Исправляю заказы:")
print("=" * 60)

total_updated = 0

for order_id in order_ids:
    # Проверяем, есть ли записи с supply_id=345
    cursor.execute('''
        SELECT oi.id, oi.supply_id, s.supply_number
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        WHERE oi.order_id = ? AND oi.supply_id = 345
    ''', (order_id,))
    items = cursor.fetchall()
    
    if items:
        print(f"\nЗаказ {order_id}: найдено {len(items)} записей с supply_id=345")
        for item in items:
            item_id = item[0]
            old_supply_id = item[1]
            old_supply_number = item[2]
            print(f"  order_item_id={item_id}, supply_id={old_supply_id} ({old_supply_number}) -> 435 (V3)")
            
            # Обновляем supply_id
            cursor.execute('''
                UPDATE order_items
                SET supply_id = 435
                WHERE id = ?
            ''', (item_id,))
            total_updated += cursor.rowcount
            print(f"    [OK] Обновлено")
    else:
        print(f"\nЗаказ {order_id}: нет записей с supply_id=345")

conn.commit()
conn.close()

print("\n" + "=" * 60)
print(f"Всего обновлено записей: {total_updated}")
print("Готово!")


