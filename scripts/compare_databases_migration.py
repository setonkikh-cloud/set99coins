#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сравнение старой и новой базы данных для миграции
Составляет список различий и план миграции
"""

import sqlite3
import os
from datetime import datetime

def get_table_structure(conn, table_name):
    """Получить структуру таблицы"""
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = cursor.fetchall()
    return columns

def get_table_names(conn):
    """Получить список всех таблиц"""
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    return [row[0] for row in cursor.fetchall()]

def get_table_row_count(conn, table_name):
    """Получить количество строк в таблице"""
    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        return cursor.fetchone()[0]
    except:
        return 0

def compare_databases(old_db_path, new_db_path):
    """Сравнить две базы данных"""
    
    if not os.path.exists(old_db_path):
        print(f"ОШИБКА: Старая база не найдена: {old_db_path}")
        return
    
    if not os.path.exists(new_db_path):
        print(f"ОШИБКА: Новая база не найдена: {new_db_path}")
        return
    
    old_conn = sqlite3.connect(old_db_path)
    new_conn = sqlite3.connect(new_db_path)
    
    old_tables = set(get_table_names(old_conn))
    new_tables = set(get_table_names(new_conn))
    
    report = []
    report.append("=" * 80)
    report.append("ОТЧЕТ О СРАВНЕНИИ БАЗ ДАННЫХ")
    report.append("=" * 80)
    report.append(f"Старая база: {old_db_path}")
    report.append(f"Новая база: {new_db_path}")
    report.append(f"Дата анализа: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("")
    
    # 1. Таблицы, которые есть только в старой базе
    only_in_old = old_tables - new_tables
    if only_in_old:
        report.append("=" * 80)
        report.append("1. ТАБЛИЦЫ, КОТОРЫЕ ЕСТЬ ТОЛЬКО В СТАРОЙ БАЗЕ (нужно решить - мигрировать или удалить)")
        report.append("=" * 80)
        for table in sorted(only_in_old):
            count = get_table_row_count(old_conn, table)
            report.append(f"  - {table} ({count} записей)")
            # Показываем структуру
            structure = get_table_structure(old_conn, table)
            report.append("    Структура:")
            for col in structure:
                report.append(f"      {col[1]} ({col[2]})")
            report.append("")
        report.append("")
    
    # 2. Таблицы, которые есть только в новой базе
    only_in_new = new_tables - old_tables
    if only_in_new:
        report.append("=" * 80)
        report.append("2. ТАБЛИЦЫ, КОТОРЫЕ ЕСТЬ ТОЛЬКО В НОВОЙ БАЗЕ (новые таблицы)")
        report.append("=" * 80)
        for table in sorted(only_in_new):
            count = get_table_row_count(new_conn, table)
            report.append(f"  - {table} ({count} записей)")
            structure = get_table_structure(new_conn, table)
            report.append("    Структура:")
            for col in structure:
                report.append(f"      {col[1]} ({col[2]})")
            report.append("")
        report.append("")
    
    # 3. Общие таблицы - сравнение структуры
    common_tables = old_tables & new_tables
    if common_tables:
        report.append("=" * 80)
        report.append("3. ОБЩИЕ ТАБЛИЦЫ - СРАВНЕНИЕ СТРУКТУРЫ И ДАННЫХ")
        report.append("=" * 80)
        
        for table in sorted(common_tables):
            old_structure = {col[1]: col for col in get_table_structure(old_conn, table)}
            new_structure = {col[1]: col for col in get_table_structure(new_conn, table)}
            
            old_count = get_table_row_count(old_conn, table)
            new_count = get_table_row_count(new_conn, table)
            
            report.append(f"\nТаблица: {table}")
            report.append(f"  Записей в старой: {old_count}")
            report.append(f"  Записей в новой: {new_count}")
            
            # Поля, которые есть только в старой базе
            only_in_old_cols = set(old_structure.keys()) - set(new_structure.keys())
            if only_in_old_cols:
                report.append(f"  ⚠ Поля, которые ЕСТЬ в старой, НЕТ в новой (нужно решить - мигрировать или удалить):")
                for col_name in sorted(only_in_old_cols):
                    col = old_structure[col_name]
                    nullable = "NULL" if col[3] == 0 else "NOT NULL"
                    default = f" DEFAULT {col[4]}" if col[4] else ""
                    report.append(f"    - {col_name} ({col[2]}, {nullable}{default})")
            
            # Поля, которые есть только в новой базе
            only_in_new_cols = set(new_structure.keys()) - set(old_structure.keys())
            if only_in_new_cols:
                report.append(f"  ✓ Поля, которые НЕТ в старой, ЕСТЬ в новой (новые поля):")
                for col_name in sorted(only_in_new_cols):
                    col = new_structure[col_name]
                    nullable = "NULL" if col[3] == 0 else "NOT NULL"
                    default = f" DEFAULT {col[4]}" if col[4] else ""
                    report.append(f"    - {col_name} ({col[2]}, {nullable}{default})")
            
            # Поля с разными типами
            common_cols = set(old_structure.keys()) & set(new_structure.keys())
            type_differences = []
            for col_name in common_cols:
                old_col = old_structure[col_name]
                new_col = new_structure[col_name]
                if old_col[2] != new_col[2] or old_col[3] != new_col[3] or old_col[4] != new_col[4]:
                    type_differences.append((col_name, old_col, new_col))
            
            if type_differences:
                report.append(f"  ⚠ Поля с различиями (тип, NULL/NOT NULL, или значение по умолчанию):")
                for col_name, old_col, new_col in type_differences:
                    old_desc = f"{old_col[2]} ({'NULL' if old_col[3] == 0 else 'NOT NULL'})"
                    new_desc = f"{new_col[2]} ({'NULL' if new_col[3] == 0 else 'NOT NULL'})"
                    if old_col[2] != new_col[2]:
                        report.append(f"    - {col_name}: тип изменился {old_col[2]} -> {new_col[2]}")
                    if old_col[3] != new_col[3]:
                        report.append(f"    - {col_name}: NULL изменился {old_col[3]} -> {new_col[3]}")
                    if old_col[4] != new_col[4]:
                        report.append(f"    - {col_name}: DEFAULT изменился {old_col[4]} -> {new_col[4]}")
            
            # Проверка данных
            if old_count > new_count:
                diff = old_count - new_count
                report.append(f"  ⚠ ВНИМАНИЕ: В старой базе на {diff} записей больше!")
                # Показываем, какие записи есть в старой, но нет в новой
                if table == 'supplies':
                    old_cursor = old_conn.cursor()
                    new_cursor = new_conn.cursor()
                    old_cursor.execute(f"SELECT ROWID, supply_number FROM {table}")
                    old_supplies = {row[0]: row[1] for row in old_cursor.fetchall()}
                    new_cursor.execute(f"SELECT ROWID, supply_number FROM {table}")
                    new_supplies = {row[0]: row[1] for row in new_cursor.fetchall()}
                    missing_in_new = set(old_supplies.keys()) - set(new_supplies.keys())
                    if missing_in_new:
                        report.append(f"    Отсутствующие в новой базе (по ROWID):")
                        for rowid in missing_in_new:
                            report.append(f"      - ROWID {rowid}, номер поставки: {old_supplies.get(rowid, '?')}")
            elif new_count > old_count:
                diff = new_count - old_count
                report.append(f"  ℹ В новой базе на {diff} записей больше (возможно, уже добавлены новые данные)")
    
    old_conn.close()
    new_conn.close()
    
    # Сохраняем отчет
    report_text = "\n".join(report)
    report_file = f"migration_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report_text)
    
    # Выводим только основные результаты
    print("\n" + "=" * 80)
    print("ОСНОВНЫЕ РЕЗУЛЬТАТЫ:")
    print("=" * 80)
    if only_in_old:
        print(f"Таблиц только в старой: {len(only_in_old)}")
    if only_in_new:
        print(f"Таблиц только в новой: {len(only_in_new)}")
    if common_tables:
        print(f"Общих таблиц: {len(common_tables)}")
    print(f"\nПолный отчет сохранен в файл: {report_file}")
    print("=" * 80)

if __name__ == '__main__':
    # Пути к базам данных
    # Предполагаем, что старая база может быть в одном из этих мест:
    old_db_candidates = [
        'dataexpress_clean (Конфликтующая копия с компьютера SETHOME 2025-11-05).db',
        'dataexpress_clean (Конфликтующая копия с компьютера SETHOME 2025-11-05 1).db',
        'old_archives/backup_before_migration_20251101_122649/dataexpress_clean.db',
        'backups_db/ВАЖНО_быстрая_копия_2025-11-05_08-58-33.db',
    ]
    
    new_db = 'dataexpress_clean.db'
    
    print("Поиск старой базы данных...")
    old_db = None
    for candidate in old_db_candidates:
        if os.path.exists(candidate):
            print(f"Найдена старая база: {candidate}")
            old_db = candidate
            break
    
    if not old_db:
        print("\nНе найдена старая база. Укажите путь к старой базе вручную:")
        print("Доступные файлы баз данных:")
        for candidate in old_db_candidates:
            print(f"  - {candidate}")
        old_db = input("\nВведите путь к старой базе (или нажмите Enter для пропуска): ").strip()
        if not old_db:
            print("Сравнение отменено")
            exit(0)
    
    if not os.path.exists(old_db):
        print(f"ОШИБКА: Файл не найден: {old_db}")
        exit(1)
    
    if not os.path.exists(new_db):
        print(f"ОШИБКА: Новая база не найдена: {new_db}")
        exit(1)
    
    print(f"\nСравнение:")
    print(f"  Старая: {old_db}")
    print(f"  Новая: {new_db}")
    print()
    
    compare_databases(old_db, new_db)

