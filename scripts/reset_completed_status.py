#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сброс всех статусов is_completed в 0
Позволяет пользователю вручную отметить только нужные заказы как завершенные
"""

import sqlite3
import sys

DATABASE = 'dataexpress_clean.db'

def main():
    print("=" * 60)
    print("СБРОС СТАТУСОВ ЗАВЕРШЕННЫХ ЗАКАЗОВ")
    print("=" * 60)
    
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Проверяем наличие поля is_completed
        cursor.execute("PRAGMA table_info(orders)")
        columns = [col[1] for col in cursor.fetchall()]
        
        if 'is_completed' not in columns:
            print("\n[ОШИБКА] Поле is_completed отсутствует в таблице orders!")
            return False
        
        # Считаем, сколько заказов сейчас помечено как завершенные
        cursor.execute("SELECT COUNT(*) FROM orders WHERE is_completed = 1")
        currently_completed = cursor.fetchone()[0]
        print(f"\n[INFO] Сейчас завершенных заказов: {currently_completed}")
        
        if currently_completed == 0:
            print("[INFO] Нет завершенных заказов для сброса")
            return True
        
        # Сбрасываем все is_completed в 0
        print("\n[INFO] Сбрасываем все флаги is_completed...")
        cursor.execute("UPDATE orders SET is_completed = 0")
        reset_count = cursor.rowcount
        
        if reset_count > 0:
            conn.commit()
            print(f"[OK] Сброшено флагов: {reset_count}")
        else:
            print("[INFO] Нечего сбрасывать")
        
        # Проверяем результат
        cursor.execute("SELECT COUNT(*) FROM orders WHERE is_completed = 1")
        remaining_completed = cursor.fetchone()[0]
        print(f"\n[OK] Осталось завершенных заказов: {remaining_completed}")
        
        if remaining_completed == 0:
            print("[OK] Все статусы сброшены. Теперь вы можете вручную отметить нужные заказы как завершенные.")
        
        conn.close()
        print("\n" + "=" * 60)
        print("[УСПЕХ] Сброс завершен!")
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


