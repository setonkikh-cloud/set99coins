#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Восстановление статуса is_completed для заказов
Заказ считается завершенным, если:
- status = 'Получен'
- payment_status = 'Полностью'
"""

import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def main():
    print("=" * 60)
    print("ВОССТАНОВЛЕНИЕ СТАТУСА ЗАВЕРШЕННЫХ ЗАКАЗОВ")
    print("=" * 60)
    
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Проверяем наличие поля is_completed
        cursor.execute("PRAGMA table_info(orders)")
        columns = [col[1] for col in cursor.fetchall()]
        
        if 'is_completed' not in columns:
            print("\n[ОШИБКА] Поле is_completed отсутствует в таблице orders!")
            print("Сначала выполните скрипт add_is_completed_field.py")
            return False
        
        # Считаем количество заказов, которые должны быть завершенными
        cursor.execute("""
            SELECT COUNT(*) 
            FROM orders 
            WHERE status = ? AND payment_status = ?
        """, ('Получен', 'Полностью'))
        
        should_be_completed = cursor.fetchone()[0]
        print(f"\n[INFO] Найдено заказов для пометки как завершенные: {should_be_completed}")
        
        # Проверяем, сколько уже помечено как завершенные
        cursor.execute("""
            SELECT COUNT(*) 
            FROM orders 
            WHERE status = ? AND payment_status = ? AND is_completed = 1
        """, ('Получен', 'Полностью'))
        
        already_completed = cursor.fetchone()[0]
        print(f"[INFO] Уже помечено как завершенные: {already_completed}")
        
        # Сбрасываем все is_completed в 0 (чистим перед восстановлением)
        print("\n[INFO] Сбрасываем все флаги is_completed...")
        cursor.execute("UPDATE orders SET is_completed = 0")
        reset_count = cursor.rowcount
        print(f"[OK] Сброшено флагов: {reset_count}")
        
        # Устанавливаем is_completed = 1 для всех заказов со статусом "Получен" и оплатой "Полностью"
        print("\n[INFO] Восстанавливаем статус завершенных заказов...")
        cursor.execute("""
            UPDATE orders 
            SET is_completed = 1 
            WHERE status = ? AND payment_status = ?
        """, ('Получен', 'Полностью'))
        
        updated_count = cursor.rowcount
        
        if updated_count > 0:
            conn.commit()
            print(f"[OK] Обновлено заказов: {updated_count}")
        else:
            print("[INFO] Нет заказов для обновления")
        
        # Проверяем результат
        cursor.execute("""
            SELECT COUNT(*) 
            FROM orders 
            WHERE is_completed = 1
        """)
        total_completed = cursor.fetchone()[0]
        print(f"\n[OK] Всего завершенных заказов в базе: {total_completed}")
        
        # Показываем примеры восстановленных заказов
        if updated_count > 0:
            print("\n[INFO] Примеры восстановленных заказов (первые 10):")
            cursor.execute("""
                SELECT id, status, payment_status, is_completed 
                FROM orders 
                WHERE is_completed = 1 
                ORDER BY id DESC 
                LIMIT 10
            """)
            for row in cursor.fetchall():
                print(f"  Заказ #{row[0]}: статус={row[1]}, оплата={row[2]}, завершен={bool(row[3])}")
        
        conn.close()
        print("\n" + "=" * 60)
        print("[УСПЕХ] Восстановление завершено!")
        print("=" * 60)
        return True
        
    except Exception as e:
        print(f"\n[ОШИБКА] {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)


