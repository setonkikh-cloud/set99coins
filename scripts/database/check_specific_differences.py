#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Детальная проверка конкретных различий между старой и новой базой
"""

import sqlite3
import os
from datetime import datetime

def check_specific_differences(old_db, new_db):
    """Проверить конкретные различия в данных"""
    
    old_conn = sqlite3.connect(old_db)
    new_conn = sqlite3.connect(new_db)
    
    report = []
    report.append("=" * 80)
    report.append("ДЕТАЛЬНАЯ ПРОВЕРКА РАЗЛИЧИЙ В ДАННЫХ")
    report.append("=" * 80)
    report.append("")
    
    # 1. Проверка поставок - какие номера есть в старой, но нет в новой
    report.append("1. ПОСТАВКИ - СРАВНЕНИЕ ПО НОМЕРАМ")
    report.append("-" * 80)
    old_cursor = old_conn.cursor()
    new_cursor = new_conn.cursor()
    
    old_cursor.execute("SELECT ROWID, supply_number FROM supplies ORDER BY supply_number")
    old_supplies = {row[1]: row[0] for row in old_cursor.fetchall() if row[1]}
    
    new_cursor.execute("SELECT ROWID, supply_number FROM supplies ORDER BY supply_number")
    new_supplies = {row[1]: row[0] for row in new_cursor.fetchall() if row[1]}
    
    only_in_old_supplies = set(old_supplies.keys()) - set(new_supplies.keys())
    only_in_new_supplies = set(new_supplies.keys()) - set(old_supplies.keys())
    
    if only_in_old_supplies:
        report.append("Поставки, которые ЕСТЬ в старой, НЕТ в новой:")
        for supply_num in sorted(only_in_old_supplies):
            report.append(f"  - {supply_num} (ROWID: {old_supplies[supply_num]})")
    
    if only_in_new_supplies:
        report.append("Поставки, которые НЕТ в старой, ЕСТЬ в новой:")
        for supply_num in sorted(only_in_new_supplies):
            report.append(f"  - {supply_num} (ROWID: {new_supplies[supply_num]})")
    
    if not only_in_old_supplies and not only_in_new_supplies:
        report.append("Все поставки совпадают по номерам")
    
    report.append("")
    
    # 2. Проверка заказов - сравнение по ucoin_order_id
    report.append("2. ЗАКАЗЫ - СРАВНЕНИЕ ПО UCOIN_ORDER_ID")
    report.append("-" * 80)
    
    old_cursor.execute("SELECT id, ucoin_order_id FROM orders WHERE ucoin_order_id IS NOT NULL AND ucoin_order_id != ''")
    old_orders = {row[1]: row[0] for row in old_cursor.fetchall()}
    
    new_cursor.execute("SELECT id, ucoin_order_id FROM orders WHERE ucoin_order_id IS NOT NULL AND ucoin_order_id != ''")
    new_orders = {row[1]: row[0] for row in new_cursor.fetchall()}
    
    only_in_old_orders = set(old_orders.keys()) - set(new_orders.keys())
    only_in_new_orders = set(new_orders.keys()) - set(old_orders.keys())
    
    if only_in_old_orders:
        report.append(f"Заказы с ucoin_order_id, которые ЕСТЬ в старой, НЕТ в новой ({len(only_in_old_orders)}):")
        for ucoin_id in sorted(list(only_in_old_orders)[:10]):  # Показываем первые 10
            report.append(f"  - ucoin_order_id: {ucoin_id}, order_id: {old_orders[ucoin_id]}")
        if len(only_in_old_orders) > 10:
            report.append(f"  ... и еще {len(only_in_old_orders) - 10} заказов")
    
    if only_in_new_orders:
        report.append(f"Заказы с ucoin_order_id, которые НЕТ в старой, ЕСТЬ в новой ({len(only_in_new_orders)}):")
        for ucoin_id in sorted(list(only_in_new_orders)[:10]):  # Показываем первые 10
            report.append(f"  - ucoin_order_id: {ucoin_id}, order_id: {new_orders[ucoin_id]}")
        if len(only_in_new_orders) > 10:
            report.append(f"  ... и еще {len(only_in_new_orders) - 10} заказов")
    
    if not only_in_old_orders and not only_in_new_orders:
        report.append("Все заказы с ucoin_order_id совпадают")
    
    report.append("")
    
    # 3. Проверка контрагентов
    report.append("3. КОНТРАГЕНТЫ - ПРОВЕРКА КОЛИЧЕСТВА")
    report.append("-" * 80)
    
    old_cursor.execute("SELECT COUNT(*) FROM contractors")
    old_count = old_cursor.fetchone()[0]
    
    new_cursor.execute("SELECT COUNT(*) FROM contractors")
    new_count = new_cursor.fetchone()[0]
    
    report.append(f"Старая база: {old_count} контрагентов")
    report.append(f"Новая база: {new_count} контрагентов")
    
    if old_count == new_count:
        report.append("✓ Количество контрагентов совпадает")
    else:
        report.append(f"⚠ Разница: {abs(old_count - new_count)} контрагентов")
    
    report.append("")
    
    # 4. Проверка order_items - сравнение количества
    report.append("4. ПОЗИЦИИ ЗАКАЗОВ (ORDER_ITEMS)")
    report.append("-" * 80)
    
    old_cursor.execute("SELECT COUNT(*) FROM order_items")
    old_items = old_cursor.fetchone()[0]
    
    new_cursor.execute("SELECT COUNT(*) FROM order_items")
    new_items = new_cursor.fetchone()[0]
    
    report.append(f"Старая база: {old_items} позиций")
    report.append(f"Новая база: {new_items} позиций")
    
    if old_items == new_items:
        report.append("✓ Количество позиций совпадает")
    else:
        report.append(f"⚠ Разница: {abs(old_items - new_items)} позиций")
    
    report.append("")
    
    # 5. Проверка заказов без привязки к поставкам (с supply_id = NULL)
    report.append("5. ЗАРЕЗЕРВИРОВАННЫЕ ПОЗИЦИИ (supply_id = NULL)")
    report.append("-" * 80)
    
    old_cursor.execute("SELECT COUNT(*) FROM order_items WHERE supply_id IS NULL")
    old_reserved = old_cursor.fetchone()[0]
    
    new_cursor.execute("SELECT COUNT(*) FROM order_items WHERE supply_id IS NULL")
    new_reserved = new_cursor.fetchone()[0]
    
    report.append(f"Старая база: {old_reserved} резервных позиций")
    report.append(f"Новая база: {new_reserved} резервных позиций")
    
    report.append("")
    
    old_conn.close()
    new_conn.close()
    
    # Сохраняем отчет
    report_text = "\n".join(report)
    report_file = f"detailed_differences_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report_text)
    
    print(report_text)
    print(f"\n{'=' * 80}")
    print(f"Отчет сохранен в файл: {report_file}")
    print(f"{'=' * 80}")

if __name__ == '__main__':
    old_db = 'dataexpress_clean (Конфликтующая копия с компьютера SETHOME 2025-11-05).db'
    new_db = 'dataexpress_clean.db'
    
    if not os.path.exists(old_db):
        print(f"ОШИБКА: Старая база не найдена: {old_db}")
        exit(1)
    
    if not os.path.exists(new_db):
        print(f"ОШИБКА: Новая база не найдена: {new_db}")
        exit(1)
    
    check_specific_differences(old_db, new_db)

