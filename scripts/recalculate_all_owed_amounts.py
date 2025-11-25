#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для пересчета всех owed_amount для заказов с неполной оплатой
Правильно рассчитывает: (стоимость монет со скидкой) + доставка
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = 'dataexpress_clean.db'

def recalculate_all_owed_amounts():
    """Пересчитывает owed_amount для всех заказов с неполной оплатой"""
    
    if not os.path.exists(DB_PATH):
        print(f"ОШИБКА: База данных {DB_PATH} не найдена!")
        return False
    
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Получаем все заказы с неполной оплатой
        cursor.execute('''
            SELECT id, coin_value, discount, delivery_cost, payment_status, owed_amount
            FROM orders
            WHERE (payment_status IS NULL OR payment_status != 'Полностью')
        ''')
        
        orders = cursor.fetchall()
        total_count = len(orders)
        updated_count = 0
        unchanged_count = 0
        
        print(f"Найдено заказов с неполной оплатой: {total_count}")
        print("\nПересчет долгов...")
        
        for order in orders:
            order_id = order['id']
            coin_value = float(order['coin_value'] or 0)
            discount_str = order['discount'] or ''
            delivery_cost = float(order['delivery_cost'] or 0)
            current_owed = float(order['owed_amount'] or 0)
            
            # Применяем скидку к стоимости монет
            discounted_coin_value = coin_value
            has_discount = False
            if discount_str:
                try:
                    discount_percent = float(discount_str.replace('%', '').strip())
                    if discount_percent > 0:
                        discounted_coin_value = coin_value * (1 - discount_percent / 100)
                        has_discount = True
                except:
                    pass
            
            # Правильная сумма: стоимость монет со скидкой + доставка
            # Важно: если есть скидка, доставка всегда нулевая (не добавляем её)
            final_delivery_cost = delivery_cost
            if has_discount:
                final_delivery_cost = 0
            
            correct_owed_amount = discounted_coin_value + final_delivery_cost
            
            # Обновляем только если сумма отличается от текущей
            if abs(correct_owed_amount - current_owed) > 0.01:  # Учитываем погрешность округления
                cursor.execute('''
                    UPDATE orders
                    SET owed_amount = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (correct_owed_amount, order_id))
                updated_count += 1
            else:
                unchanged_count += 1
        
        conn.commit()
        
        print(f"\nОбновлено заказов: {updated_count}")
        print(f"Без изменений: {unchanged_count}")
        print(f"Всего обработано: {total_count}")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"ОШИБКА: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 80)
    print("Пересчет всех долгов для заказов с неполной оплатой")
    print("=" * 80)
    print(f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    success = recalculate_all_owed_amounts()
    
    if success:
        print("\nOK: Скрипт выполнен успешно")
    else:
        print("\nОШИБКА: Произошла ошибка")

