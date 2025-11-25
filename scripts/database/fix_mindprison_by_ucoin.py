#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Исправление заказов Mindprison по списку uCoin ID
Использование: python fix_mindprison_by_ucoin.py --ucoin-ids 304430,1404158,1434314,...
Или создайте файл mindprison_ucoin_ids.txt со списком uCoin ID (по одному на строку или через запятую)
"""

import sqlite3
import os
import sys

DB_PATH = 'dataexpress_clean.db'

def get_db_connection():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    db_path = os.path.join(script_dir, DB_PATH)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def fix_by_ucoin_ids(ucoin_ids):
    """Исправить заказы по списку uCoin ID"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Находим контрагентов
    cursor.execute('SELECT id, login FROM contractors WHERE login IN ("Mindprison", "Alex_Buch")')
    contractors = {row['login']: row['id'] for row in cursor.fetchall()}
    
    mindprison_id = contractors.get('Mindprison')
    alex_buch_id = contractors.get('Alex_Buch')
    
    if not mindprison_id:
        print("[ERROR] Контрагент Mindprison не найден!")
        conn.close()
        return
    
    print(f"[OK] Mindprison ID: {mindprison_id}")
    print(f"[OK] Alex_Buch ID: {alex_buch_id}")
    print(f"[INFO] Ищем заказы по {len(ucoin_ids)} uCoin ID...")
    
    # Находим заказы Alex_Buch с указанными uCoin ID
    placeholders = ','.join(['?'] * len(ucoin_ids))
    cursor.execute(f'''
        SELECT 
            o.id,
            o.item_number,
            o.ucoin_order_id,
            o.created_at
        FROM orders o
        WHERE o.contractor_id = ?
        AND o.ucoin_order_id IN ({placeholders})
        ORDER BY CAST(o.ucoin_order_id AS INTEGER)
    ''', [alex_buch_id] + ucoin_ids)
    
    orders_to_fix = cursor.fetchall()
    
    print(f"\n[INFO] Найдено заказов для исправления: {len(orders_to_fix)}")
    
    if len(orders_to_fix) == 0:
        print("[INFO] Нет заказов для исправления")
        conn.close()
        return
    
    # Показываем список
    print("\n[INFO] Заказы для исправления:")
    for order in orders_to_fix[:20]:
        print(f"  - ID {order['id']}: сделка №{order['item_number']}, uCoin: {order['ucoin_order_id']}")
    if len(orders_to_fix) > 20:
        print(f"  ... и еще {len(orders_to_fix) - 20} заказов")
    
    # Проверяем, есть ли заказы с этими uCoin ID, которые уже у Mindprison
    cursor.execute(f'''
        SELECT COUNT(*) as count
        FROM orders
        WHERE contractor_id = ?
        AND ucoin_order_id IN ({placeholders})
    ''', [mindprison_id] + ucoin_ids)
    
    already_mindprison = cursor.fetchone()['count']
    if already_mindprison > 0:
        print(f"\n[WARNING] {already_mindprison} заказов с этими uCoin ID уже у Mindprison!")
    
    # Подтверждение
    print(f"\n[WARNING] Будут переназначены {len(orders_to_fix)} заказов на Mindprison")
    
    auto_confirm = '--yes' in sys.argv or '-y' in sys.argv
    if not auto_confirm:
        try:
            confirm = input("Продолжить? (yes/no): ")
        except (EOFError, KeyboardInterrupt):
            print("\n[CANCELLED] Отменено")
            print("[INFO] Для автоматического подтверждения используйте: --yes")
            conn.close()
            return
    else:
        confirm = 'yes'
        print("[INFO] Автоматическое подтверждение (--yes)")
    
    if confirm.lower() != 'yes':
        print("[CANCELLED] Отменено")
        conn.close()
        return
    
    # Исправляем
    fixed_count = 0
    for order in orders_to_fix:
        try:
            cursor.execute('''
                UPDATE orders 
                SET contractor_id = ?, 
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (mindprison_id, order['id']))
            fixed_count += 1
            if fixed_count % 10 == 0:
                print(f"[OK] Исправлено: {fixed_count}/{len(orders_to_fix)}")
        except Exception as e:
            print(f"[ERROR] Ошибка при исправлении заказа ID {order['id']}: {e}")
    
    conn.commit()
    
    # Проверяем результат
    cursor.execute('SELECT COUNT(*) as count FROM orders WHERE contractor_id = ?', (mindprison_id,))
    mindprison_total = cursor.fetchone()['count']
    
    print(f"\n[OK] Исправлено заказов: {fixed_count}")
    print(f"[INFO] Теперь у Mindprison всего заказов: {mindprison_total}")
    
    conn.close()
    print("\n[OK] Готово!")

def main():
    ucoin_ids = []
    
    # Пробуем получить из аргументов --ucoin-ids
    if '--ucoin-ids' in sys.argv:
        idx = sys.argv.index('--ucoin-ids')
        if idx + 1 < len(sys.argv):
            ids_str = sys.argv[idx + 1]
            ucoin_ids = [id.strip() for id in ids_str.split(',') if id.strip()]
    
    # Или пробуем загрузить из файла
    if not ucoin_ids:
        file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mindprison_ucoin_ids.txt')
        if os.path.exists(file_path):
            print(f"[INFO] Загружаем uCoin ID из файла: {os.path.basename(file_path)}")
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                # Поддерживаем и запятые, и переносы строк
                ucoin_ids = [id.strip() for id in content.replace(',', '\n').split('\n') if id.strip() and id.strip().isdigit()]
    
    if not ucoin_ids:
        print("=" * 80)
        print("Исправление заказов Mindprison по uCoin ID")
        print("=" * 80)
        print("\n[ERROR] Список uCoin ID не указан!")
        print("\nСпособы использования:")
        print("1. Через аргумент: python fix_mindprison_by_ucoin.py --ucoin-ids 304430,1404158,1434314")
        print("2. Через файл: создайте mindprison_ucoin_ids.txt со списком uCoin ID")
        print("   (по одному на строку или через запятую)")
        return
    
    print(f"[INFO] Получено {len(ucoin_ids)} uCoin ID")
    fix_by_ucoin_ids(ucoin_ids)

if __name__ == '__main__':
    main()



