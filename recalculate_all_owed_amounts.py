#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для пересчета всех owed_amount для заказов
Правильно рассчитывает: (стоимость монет со скидкой) + доставка
"""

import sqlite3
import os
from config import DATABASE

def recalculate_all_owed_amounts():
    """Пересчитать owed_amount для всех заказов"""
    if not os.path.exists(DATABASE):
        print(f"ОШИБКА: База данных {DATABASE} не найдена!")
        return False
    
    try:
        conn = sqlite3.connect(DATABASE)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Получаем все заказы
        cursor.execute('''
            SELECT id, coin_value, discount, delivery_cost, payment_status, owed_amount
            FROM orders
            WHERE is_statistical = 0 OR is_statistical IS NULL
        ''')
        
        orders = cursor.fetchall()
        total_count = len(orders)
        updated_count = 0
        unchanged_count = 0
        
        print(f"Всего заказов для проверки: {total_count}")
        print("\nПересчет долгов...")
        
        for order in orders:
            order_id = order['id']
            coin_value = float(order['coin_value'] or 0)
            discount_str = order['discount'] or ''
            delivery_cost = float(order['delivery_cost'] or 0)
            current_owed = float(order['owed_amount'] or 0)
            payment_status = order['payment_status'] or ''
            
            # Если статус "Полностью оплачен", owed_amount должен быть 0
            if payment_status == 'Полностью':
                correct_owed_amount = 0.0
            else:
                # Применяем скидку к стоимости монет
                discounted_coin_value = coin_value
                discount_percent = 0
                if discount_str:
                    try:
                        discount_percent = float(discount_str.replace('%', '').strip())
                        if discount_percent > 0:
                            discounted_coin_value = coin_value * (1 - discount_percent / 100)
                    except:
                        pass
                
                # Правильная сумма: стоимость монет со скидкой + доставка
                # Важно: если есть скидка, доставка всегда нулевая (не добавляем её)
                final_delivery_cost = delivery_cost
                if discount_percent > 0:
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
                if updated_count <= 10:  # Показываем первые 10 для примера
                    print(f"  Заказ {order_id}: {current_owed:.2f} -> {correct_owed_amount:.2f} (coin_value={coin_value}, discount={discount_str}, delivery={delivery_cost}, status={payment_status})")
            else:
                unchanged_count += 1
        
        conn.commit()
        conn.close()
        
        print(f"\nОбновлено заказов: {updated_count}")
        print(f"Без изменений: {unchanged_count}")
        print(f"Всего обработано: {total_count}")
        
        return True
        
    except Exception as e:
        print(f"ОШИБКА: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 80)
    print("Пересчет owed_amount для всех заказов")
    print("=" * 80)
    recalculate_all_owed_amounts()


