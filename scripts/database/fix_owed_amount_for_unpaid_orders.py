#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для исправления owed_amount для заказов с неполной оплатой
Устанавливает owed_amount = total_amount для заказов, где:
- payment_status != 'Полностью' (или NULL)
- owed_amount = 0 или NULL
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = 'dataexpress_clean.db'

def fix_owed_amount():
    """Исправляет owed_amount для заказов с неполной оплатой"""
    
    if not os.path.exists(DB_PATH):
        print(f"ОШИБКА: База данных {DB_PATH} не найдена!")
        return False
    
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Сначала проверяем, сколько заказов нужно исправить
        cursor.execute('''
            SELECT COUNT(*) as count
            FROM orders
            WHERE (payment_status IS NULL OR payment_status != 'Полностью')
              AND (owed_amount IS NULL OR owed_amount = 0)
        ''')
        
        result = cursor.fetchone()
        affected_count = result['count'] if result else 0
        
        print(f"Найдено заказов для исправления: {affected_count}")
        
        if affected_count == 0:
            print("Нет заказов, требующих исправления.")
            conn.close()
            return True
        
        # Показываем примеры заказов, которые будут исправлены
        cursor.execute('''
            SELECT id, payment_status, owed_amount, coin_value, discount, delivery_cost, status
            FROM orders
            WHERE (payment_status IS NULL OR payment_status != 'Полностью')
              AND (owed_amount IS NULL OR owed_amount = 0)
            LIMIT 10
        ''')
        
        examples = cursor.fetchall()
        print("\nПримеры заказов, которые будут исправлены:")
        print("=" * 80)
        for order in examples:
            coin_value = float(order['coin_value'] or 0)
            discount_str = order['discount'] or ''
            delivery_cost = float(order['delivery_cost'] or 0)
            
            # Рассчитываем правильную сумму для примера
            discounted_coin = coin_value
            if discount_str:
                try:
                    discount_percent = float(discount_str.replace('%', '').strip())
                    if discount_percent > 0:
                        discounted_coin = coin_value * (1 - discount_percent / 100)
                except:
                    pass
            correct_sum = discounted_coin + delivery_cost
            
            print(f"ID: {order['id']}, Статус оплаты: {order['payment_status'] or 'NULL'}, "
                  f"Должен сейчас: {order['owed_amount'] or 0}, "
                  f"Стоимость: {coin_value}, Скидка: {discount_str or 'нет'}, Доставка: {delivery_cost}, "
                  f"Будет установлено: {correct_sum:.2f}")
        print("=" * 80)
        
        # Автоматическое подтверждение (для неинтерактивного запуска)
        print(f"\nИсправление {affected_count} заказов...")
        
        # Обновляем заказы: правильно рассчитываем owed_amount = (стоимость монет со скидкой) + доставка
        # Сначала получаем все заказы для пересчета
        cursor.execute('''
            SELECT id, coin_value, discount, delivery_cost
            FROM orders
            WHERE (payment_status IS NULL OR payment_status != 'Полностью')
              AND (owed_amount IS NULL OR owed_amount = 0)
        ''')
        
        orders_to_fix = cursor.fetchall()
        updated_count = 0
        
        for order in orders_to_fix:
            order_id = order['id']
            coin_value = float(order['coin_value'] or 0)
            discount_str = order['discount'] or ''
            delivery_cost = float(order['delivery_cost'] or 0)
            
            # Применяем скидку к стоимости монет
            discounted_coin_value = coin_value
            has_discount = False
            if discount_str:
                try:
                    # Убираем % и пробелы, получаем число
                    discount_percent = float(discount_str.replace('%', '').strip())
                    if discount_percent > 0:
                        discounted_coin_value = coin_value * (1 - discount_percent / 100)
                        has_discount = True
                except:
                    pass
            
            # Правильная сумма: стоимость монет со скидкой + доставка
            # Важно: если есть скидка, доставка всегда нулевая (не добавляем её)
            if has_discount:
                delivery_cost = 0
            
            correct_owed_amount = discounted_coin_value + delivery_cost
            
            # Обновляем только если сумма больше 0
            if correct_owed_amount > 0:
                cursor.execute('''
                    UPDATE orders
                    SET owed_amount = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (correct_owed_amount, order_id))
                updated_count += 1
        
        conn.commit()
        
        print(f"\nИсправлено заказов: {updated_count}")
        
        # Проверяем результат
        cursor.execute('''
            SELECT COUNT(*) as count
            FROM orders
            WHERE (payment_status IS NULL OR payment_status != 'Полностью')
              AND (owed_amount IS NULL OR owed_amount = 0)
        ''')
        
        result = cursor.fetchone()
        remaining = result['count'] if result else 0
        
        if remaining == 0:
            print("OK: Все заказы исправлены!")
        else:
            print(f"ВНИМАНИЕ: Осталось {remaining} заказов для исправления")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"ОШИБКА: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    print("=" * 80)
    print("Исправление owed_amount для заказов с неполной оплатой")
    print("=" * 80)
    print(f"Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    success = fix_owed_amount()
    
    if success:
        print("\nOK: Скрипт выполнен успешно")
    else:
        print("\nОШИБКА: Произошла ошибка")

