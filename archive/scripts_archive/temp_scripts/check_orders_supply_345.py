import sqlite3

conn = sqlite3.connect('dataexpress_clean.db')
cursor = conn.cursor()

order_ids = [40349, 40420, 40418, 40385, 40376, 40438, 40437, 40362, 40448, 40449]

print("Проверяю заказы с поставкой 345:")
print("=" * 60)

for order_id in order_ids:
    cursor.execute('''
        SELECT oi.id, oi.order_id, oi.supply_id, s.supply_number, oi.quantity, oi.total_price
        FROM order_items oi
        LEFT JOIN supplies s ON oi.supply_id = s.ROWID
        WHERE oi.order_id = ? AND oi.supply_id = 345
    ''', (order_id,))
    items = cursor.fetchall()
    
    if items:
        print(f"\nЗаказ {order_id}:")
        for item in items:
            print(f"  order_item_id={item[0]}, supply_id={item[2]}, supply_number={item[3]}, quantity={item[4]}, total_price={item[5]}")
    else:
        print(f"\nЗаказ {order_id}: нет записей с supply_id=345")

# Проверяем поставку 435
print("\n" + "=" * 60)
print("Проверяю поставку 435:")
cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE ROWID = 435')
supply_435 = cursor.fetchone()
if supply_435:
    print(f"  ROWID: {supply_435[0]}")
    print(f"  supply_number: {supply_435[1]}")
    print(f"  supplier_id: {supply_435[2]}")
else:
    print("  Поставка 435 не найдена!")

# Проверяем поставку 345
print("\n" + "=" * 60)
print("Проверяю поставку 345:")
cursor.execute('SELECT ROWID, supply_number, supplier_id FROM supplies WHERE ROWID = 345')
supply_345 = cursor.fetchone()
if supply_345:
    print(f"  ROWID: {supply_345[0]}")
    print(f"  supply_number: {supply_345[1]}")
    print(f"  supplier_id: {supply_345[2]}")
else:
    print("  Поставка 345 не найдена!")

conn.close()


