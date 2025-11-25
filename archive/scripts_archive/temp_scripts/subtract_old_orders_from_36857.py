#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для вычитания данных из заказа 36857
для уже импортированных старых заказов
"""

import sqlite3

DATABASE = 'dataexpress_clean.db'

def subtract_from_order_36857(imported_order_id):
    """
    Вычитает монеты из заказа №36857 после импорта старого заказа.
    Для каждой позиции импортированного заказа находит соответствующую позицию
    в заказе 36857 (с тем же supply_id) и вычитает quantity и total_price.
    """
    try:
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Находим заказ 36857
        cursor.execute('SELECT id FROM orders WHERE id = 36857 OR ucoin_order_id = ?', ('55555555',))
        order_36857 = cursor.fetchone()
        
        if not order_36857:
            print("ОШИБКА: Заказ 36857 не найден")
            conn.close()
            return False
        
        order_36857_id = order_36857['id']
        print(f"Найден заказ 36857 (id={order_36857_id})")
        
        # Получаем все позиции импортированного заказа
        cursor.execute('''
            SELECT supply_id, quantity, total_price
            FROM order_items
            WHERE order_id = ? AND supply_id IS NOT NULL
        ''', (imported_order_id,))
        
        imported_items = cursor.fetchall()
        
        if not imported_items:
            print(f"  Заказ {imported_order_id} не содержит позиций для вычитания")
            conn.close()
            return False
        
        print(f"  Найдено {len(imported_items)} позиций в заказе {imported_order_id}")
        
        subtracted_count = 0
        for item in imported_items:
            supply_id = item['supply_id']
            quantity_to_subtract = float(item['quantity'])
            price_to_subtract = float(item['total_price'])
            
            if not supply_id or quantity_to_subtract <= 0:
                continue
            
            # Находим позиции в заказе 36857 с таким же supply_id, где хватает монет
            cursor.execute('''
                SELECT id, quantity, total_price
                FROM order_items
                WHERE order_id = ? AND supply_id = ? AND quantity >= ?
                ORDER BY id
                LIMIT 1
            ''', (order_36857_id, supply_id, quantity_to_subtract))
            
            target_item = cursor.fetchone()
            
            if target_item:
                # Вычитаем из найденной позиции
                target_id = target_item['id']
                current_quantity = float(target_item['quantity'])
                current_price = float(target_item['total_price'])
                
                new_quantity = current_quantity - quantity_to_subtract
                new_price = current_price - price_to_subtract
                
                if new_quantity <= 0 or new_price <= 0:
                    # Удаляем позицию, если после вычитания ничего не осталось
                    cursor.execute('DELETE FROM order_items WHERE id = ?', (target_id,))
                    print(f"    Удалена позиция {target_id} из заказа 36857 (supply_id={supply_id}, было: qty={current_quantity}, price={current_price})")
                else:
                    # Обновляем позицию
                    cursor.execute('''
                        UPDATE order_items SET
                            quantity = ?,
                            total_price = ?
                        WHERE id = ?
                    ''', (new_quantity, new_price, target_id))
                    print(f"    Вычтено из позиции {target_id}: qty={quantity_to_subtract}, price={price_to_subtract} (supply_id={supply_id}, осталось: qty={new_quantity}, price={new_price:.2f})")
                
                subtracted_count += 1
            else:
                # Если не нашли позицию с достаточным количеством, ищем любую позицию с таким supply_id
                cursor.execute('''
                    SELECT id, quantity, total_price
                    FROM order_items
                    WHERE order_id = ? AND supply_id = ?
                    ORDER BY quantity DESC
                    LIMIT 1
                ''', (order_36857_id, supply_id))
                
                any_item = cursor.fetchone()
                if any_item:
                    target_id = any_item['id']
                    current_quantity = float(any_item['quantity'])
                    current_price = float(any_item['total_price'])
                    
                    new_quantity = max(0, current_quantity - quantity_to_subtract)
                    new_price = max(0, current_price - price_to_subtract)
                    
                    if new_quantity <= 0 or new_price <= 0:
                        cursor.execute('DELETE FROM order_items WHERE id = ?', (target_id,))
                        print(f"    Удалена позиция {target_id} из заказа 36857 (supply_id={supply_id}, было недостаточно: qty={current_quantity}, price={current_price})")
                    else:
                        cursor.execute('''
                            UPDATE order_items SET
                                quantity = ?,
                                total_price = ?
                            WHERE id = ?
                        ''', (new_quantity, new_price, target_id))
                        print(f"    Вычтено из позиции {target_id}: qty={quantity_to_subtract}, price={price_to_subtract} (supply_id={supply_id}, было недостаточно, осталось: qty={new_quantity}, price={new_price:.2f})")
                    
                    subtracted_count += 1
                else:
                    print(f"    ВНИМАНИЕ: В заказе 36857 не найдена позиция с supply_id={supply_id}, пропускаем")
        
        # Пересчитываем total_amount заказа 36857
        cursor.execute('''
            SELECT COALESCE(SUM(total_price), 0) as total_amount,
                   COALESCE(SUM(quantity), 0) as total_quantity
            FROM order_items
            WHERE order_id = ?
        ''', (order_36857_id,))
        
        totals = cursor.fetchone()
        if totals:
            new_total_amount = float(totals['total_amount'])
            new_total_quantity = float(totals['total_quantity'])
            
            cursor.execute('''
                UPDATE orders SET
                    total_amount = ?,
                    quantity = ?
                WHERE id = ?
            ''', (new_total_amount, new_total_quantity, order_36857_id))
            
            print(f"  Обновлена общая сумма заказа 36857: {new_total_amount:.2f} руб., количество: {new_total_quantity}")
        
        conn.commit()
        conn.close()
        
        if subtracted_count > 0:
            print(f"[OK] Вычтено {subtracted_count} позиций из заказа 36857 для заказа {imported_order_id}")
            return True
        else:
            print(f"  Нечего вычитать для заказа {imported_order_id}")
            return False
        
    except Exception as e:
        print(f"ОШИБКА при вычитании из заказа 36857 для заказа {imported_order_id}: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Основная функция"""
    print("=" * 60)
    print("Вычитание данных из заказа 36857")
    print("=" * 60)
    
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Находим заказы по ucoin_order_id
    ucoin_ids = ['2295023', '2177086']
    
    for ucoin_id in ucoin_ids:
        print(f"\nПоиск заказа с ucoin_order_id = {ucoin_id}...")
        cursor.execute('SELECT id, ucoin_order_id, status, total_amount FROM orders WHERE ucoin_order_id = ?', (ucoin_id,))
        order = cursor.fetchone()
        
        if not order:
            print(f"  [X] Заказ с ucoin_order_id = {ucoin_id} не найден")
            continue
        
        order_id = order['id']
        print(f"  [OK] Найден заказ: id={order_id}, статус={order['status']}, сумма={order['total_amount']}")
        
        # Получаем количество позиций
        cursor.execute('SELECT COUNT(*) FROM order_items WHERE order_id = ?', (order_id,))
        items_count = cursor.fetchone()[0]
        print(f"  Позиций в заказе: {items_count}")
        
        # Вычитаем из заказа 36857
        subtract_from_order_36857(order_id)
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("Готово!")
    print("=" * 60)

if __name__ == '__main__':
    main()

