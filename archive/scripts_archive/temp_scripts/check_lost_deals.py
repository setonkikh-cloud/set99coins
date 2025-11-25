#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Проверка потерянных сделок контрагента guamokko
Ищет сделки по uCoinID и показывает, кому они сейчас принадлежат
"""

import sqlite3
import pandas as pd
import os

DATABASE = 'dataexpress_clean.db'

def check_lost_deals(excel_file):
    """Проверить, кому принадлежат сделки из файла"""
    
    if not os.path.exists(DATABASE):
        print(f"ОШИБКА: База данных не найдена: {DATABASE}")
        return
    
    if not os.path.exists(excel_file):
        print(f"ОШИБКА: Файл не найден: {excel_file}")
        return
    
    # Читаем Excel файл
    try:
        df = pd.read_excel(excel_file)
        print(f"Прочитано ID из файла: {len(df)}")
        
        # Определяем колонку с ID
        if 'uCoinID' in df.columns:
            ucoin_ids = df['uCoinID'].tolist()
        elif 'ucoin_order_id' in df.columns:
            ucoin_ids = df['ucoin_order_id'].tolist()
        else:
            # Берем первую колонку
            ucoin_ids = df.iloc[:, 0].tolist()
        
        print(f"Найдено ID для проверки: {len(ucoin_ids)}")
        print(f"Первые 5 ID: {ucoin_ids[:5]}")
        print("=" * 80)
        
    except Exception as e:
        print(f"ОШИБКА при чтении файла: {e}")
        return
    
    # Подключаемся к БД
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Статистика
    found_count = 0
    not_found_ids = []
    deals_by_contractor = {}  # {contractor_id: {'name': ..., 'deals': [...]}}
    
    print("\nПроверяем сделки в базе данных...\n")
    
    for ucoin_id in ucoin_ids:
        # Преобразуем в строку для поиска
        ucoin_id_str = str(ucoin_id).strip()
        
        # Ищем заказ по ucoin_order_id
        cursor.execute('''
            SELECT o.id, o.ucoin_order_id, o.item_number, o.status,
                   c.ROWID as contractor_id, c.login as contractor_name, c.full_name
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.ROWID
            WHERE o.ucoin_order_id = ?
        ''', (ucoin_id_str,))
        
        order = cursor.fetchone()
        
        if order:
            found_count += 1
            contractor_id = order['contractor_id'] if order['contractor_id'] else 'NULL'
            # Получаем имя контрагента, приоритет: login, потом full_name
            contractor_name = (order['contractor_name'] or order['full_name'] or 'Не указан').strip()
            if not contractor_name or contractor_name == '':
                contractor_name = 'Не указан'
            
            if contractor_id not in deals_by_contractor:
                deals_by_contractor[contractor_id] = {
                    'name': contractor_name,
                    'deals': []
                }
            
            deals_by_contractor[contractor_id]['deals'].append({
                'ucoin_id': ucoin_id_str,
                'order_id': order['id'],
                'item_number': order['item_number'],
                'status': order['status']
            })
        else:
            not_found_ids.append(ucoin_id_str)
    
    conn.close()
    
    # Выводим результаты
    print("=" * 80)
    print("РЕЗУЛЬТАТЫ ПРОВЕРКИ")
    print("=" * 80)
    print(f"\nВсего проверено ID: {len(ucoin_ids)}")
    print(f"Найдено в базе: {found_count}")
    print(f"Не найдено: {len(not_found_ids)}")
    
    if not_found_ids:
        print(f"\nНЕ НАЙДЕННЫЕ ID (всего {len(not_found_ids)}):")
        for ucoin_id in not_found_ids:
            print(f"  - {ucoin_id}")
    
    print("\n" + "=" * 80)
    print("РАСПРЕДЕЛЕНИЕ ПО КОНТРАГЕНТАМ:")
    print("=" * 80)
    
    if deals_by_contractor:
        # Сортируем по количеству сделок
        sorted_contractors = sorted(
            deals_by_contractor.items(),
            key=lambda x: len(x[1]['deals']),
            reverse=True
        )
        
        for contractor_id, data in sorted_contractors:
            deals_count = len(data['deals'])
            name = data['name']
            print(f"\nКонтрагент ID={contractor_id}: {name}")
            print(f"  Количество сделок: {deals_count}")
            print(f"  Первые 10 ID сделок:")
            for i, deal in enumerate(data['deals'][:10], 1):
                print(f"    {i}. uCoinID={deal['ucoin_id']}, OrderID={deal['order_id']}, Deal#{deal['item_number']}, Status={deal['status']}")
            if deals_count > 10:
                print(f"  ... и еще {deals_count - 10} сделок")
                print(f"  Все ID сделок: {', '.join([d['ucoin_id'] for d in data['deals']])}")
    else:
        print("\nНе найдено ни одной сделки в базе данных!")
    
    print("\n" + "=" * 80)

if __name__ == '__main__':
    import sys
    # Устанавливаем UTF-8 для вывода
    if sys.platform == 'win32':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    
    excel_file = r"D:\Dropbox\NUMIZ\DATAEXPRESS\FILES\XLS\lost_guamokko.xlsx"
    check_lost_deals(excel_file)

