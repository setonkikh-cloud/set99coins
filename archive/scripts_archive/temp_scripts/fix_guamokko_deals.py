#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Перепривязка сделок от контрагента "конь1" к контрагенту "guamokko"
"""

import sqlite3
import pandas as pd
import os
import sys

# Устанавливаем UTF-8 для вывода
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

DATABASE = 'dataexpress_clean.db'
EXCEL_FILE = r"D:\Dropbox\NUMIZ\DATAEXPRESS\FILES\XLS\lost_guamokko.xlsx"

def find_guamokko_contractor():
    """Найти ID контрагента guamokko"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Ищем guamokko по login (регистронезависимо)
    cursor.execute('''
        SELECT ROWID, login, full_name
        FROM contractors
        WHERE LOWER(login) = LOWER(?)
    ''', ('guamokko',))
    
    contractor = cursor.fetchone()
    conn.close()
    
    if contractor:
        if hasattr(contractor, 'keys'):
            # Row объект - используем индексы
            return contractor[0], contractor[1], contractor[2] if len(contractor) > 2 else None
        else:
            return contractor[0], contractor[1], contractor[2] if len(contractor) > 2 else None
    return None, None, None

def get_deals_to_reassign():
    """Получить список сделок для перепривязки"""
    # Читаем Excel файл
    df = pd.read_excel(EXCEL_FILE)
    
    # Определяем колонку с ID
    if 'uCoinID' in df.columns:
        ucoin_ids = df['uCoinID'].tolist()
    elif 'ucoin_order_id' in df.columns:
        ucoin_ids = df['ucoin_order_id'].tolist()
    else:
        ucoin_ids = df.iloc[:, 0].tolist()
    
    return [str(uid).strip() for uid in ucoin_ids]

def reassign_deals():
    """Перепривязать сделки к guamokko"""
    
    # Находим контрагента guamokko
    guamokko_id, guamokko_login, guamokko_full_name = find_guamokko_contractor()
    
    if not guamokko_id:
        print("ОШИБКА: Контрагент 'guamokko' не найден в базе данных!")
        return False
    
    print(f"Найден контрагент guamokko:")
    print(f"  ID: {guamokko_id}")
    print(f"  Login: {guamokko_login}")
    print(f"  Full name: {guamokko_full_name or '(пусто)'}")
    print("=" * 80)
    
    # Получаем список ID сделок из файла
    ucoin_ids = get_deals_to_reassign()
    print(f"Всего ID для проверки: {len(ucoin_ids)}")
    
    # Подключаемся к БД
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Статистика
    reassigned_count = 0
    not_found_ids = []
    already_correct = []
    
    print("\nПерепривязываем сделки...\n")
    
    for ucoin_id in ucoin_ids:
        ucoin_id_str = str(ucoin_id).strip()
        
        # Ищем заказ
        cursor.execute('''
            SELECT o.id, o.ucoin_order_id, o.contractor_id,
                   c.ROWID as current_contractor_id, c.login as current_contractor_name
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.ROWID
            WHERE o.ucoin_order_id = ?
        ''', (ucoin_id_str,))
        
        order = cursor.fetchone()
        
        if not order:
            not_found_ids.append(ucoin_id_str)
            continue
        
        current_contractor_id = order['current_contractor_id']
        current_contractor_name = order['current_contractor_name'] or 'NULL'
        
        # Если уже привязан к guamokko - пропускаем
        if current_contractor_id == guamokko_id:
            already_correct.append({
                'ucoin_id': ucoin_id_str,
                'order_id': order['id']
            })
            continue
        
        # Перепривязываем к guamokko
        cursor.execute('''
            UPDATE orders
            SET contractor_id = ?
            WHERE id = ?
        ''', (guamokko_id, order['id']))
        
        reassigned_count += 1
        print(f"  ✓ uCoinID={ucoin_id_str}, OrderID={order['id']}: {current_contractor_name} → guamokko")
    
    # Сохраняем изменения
    conn.commit()
    conn.close()
    
    # Выводим результаты
    print("\n" + "=" * 80)
    print("РЕЗУЛЬТАТЫ ПЕРЕПРИВЯЗКИ")
    print("=" * 80)
    print(f"\nВсего проверено ID: {len(ucoin_ids)}")
    print(f"Перепривязано: {reassigned_count}")
    print(f"Уже были привязаны к guamokko: {len(already_correct)}")
    print(f"Не найдено в базе: {len(not_found_ids)}")
    
    if not_found_ids:
        print(f"\nНЕ НАЙДЕННЫЕ ID (всего {len(not_found_ids)}):")
        for ucoin_id in not_found_ids:
            print(f"  - {ucoin_id}")
    
    if already_correct:
        print(f"\nУже были правильно привязаны ({len(already_correct)}):")
        for item in already_correct[:10]:
            print(f"  - uCoinID={item['ucoin_id']}, OrderID={item['order_id']}")
        if len(already_correct) > 10:
            print(f"  ... и еще {len(already_correct) - 10}")
    
    print("\n" + "=" * 80)
    print("ГОТОВО!")
    print("=" * 80)
    
    return True

if __name__ == '__main__':
    reassign_deals()

