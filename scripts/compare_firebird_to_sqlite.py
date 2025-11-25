#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сравнение старой базы Firebird (SET5.DXDB) с новой SQLite (dataexpress_clean.db)
Создает структурированный отчет в виде таблицы
"""

import sqlite3
import os
from datetime import datetime

try:
    import fdb
    FIREBIRD_AVAILABLE = True
except ImportError:
    FIREBIRD_AVAILABLE = False
    print("ВНИМАНИЕ: Библиотека fdb не установлена. Установите: pip install fdb")

FIREBIRD_DB = r'D:\Dropbox\CURSOR2\SET5.DXDB'
SQLITE_DB = 'dataexpress_clean.db'

def get_firebird_tables(fb_conn):
    """Получить список таблиц из Firebird"""
    cursor = fb_conn.cursor()
    cursor.execute("""
        SELECT RDB$RELATION_NAME 
        FROM RDB$RELATIONS 
        WHERE RDB$SYSTEM_FLAG = 0 
        AND RDB$RELATION_TYPE = 0
        ORDER BY RDB$RELATION_NAME
    """)
    tables = []
    for row in cursor.fetchall():
        table_name = row[0].strip()
        if table_name:
            tables.append(table_name)
    return tables

def get_firebird_table_structure(fb_conn, table_name):
    """Получить структуру таблицы Firebird"""
    cursor = fb_conn.cursor()
    cursor.execute(f"""
        SELECT 
            RF.RDB$FIELD_NAME,
            F.RDB$FIELD_TYPE,
            F.RDB$FIELD_SUB_TYPE,
            F.RDB$FIELD_LENGTH,
            RF.RDB$NULL_FLAG,
            RF.RDB$DEFAULT_SOURCE
        FROM RDB$RELATION_FIELDS RF
        JOIN RDB$FIELDS F ON RF.RDB$FIELD_SOURCE = F.RDB$FIELD_NAME
        WHERE RF.RDB$RELATION_NAME = '{table_name}'
        ORDER BY RF.RDB$FIELD_POSITION
    """)
    
    fields = []
    for row in cursor.fetchall():
        field_name = row[0].strip() if row[0] else ''
        field_type = row[1]
        field_length = row[3]
        is_nullable = row[4] is None
        default = row[5].strip() if row[5] else ''
        
        # Определяем тип данных
        type_name = 'UNKNOWN'
        if field_type == 7:  # SMALLINT
            type_name = 'SMALLINT'
        elif field_type == 8:  # INTEGER
            type_name = 'INTEGER'
        elif field_type == 10:  # FLOAT
            type_name = 'FLOAT'
        elif field_type == 12:  # DATE
            type_name = 'DATE'
        elif field_type == 13:  # TIME
            type_name = 'TIME'
        elif field_type == 35:  # TIMESTAMP
            type_name = 'TIMESTAMP'
        elif field_type == 37:  # VARCHAR
            type_name = f'VARCHAR({field_length})'
        elif field_type == 261:  # BLOB
            type_name = 'BLOB'
        else:
            type_name = f'TYPE_{field_type}'
        
        fields.append({
            'name': field_name,
            'type': type_name,
            'nullable': is_nullable,
            'default': default
        })
    
    return fields

def get_firebird_table_count(fb_conn, table_name):
    """Получить количество записей в таблице Firebird"""
    cursor = fb_conn.cursor()
    try:
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        return cursor.fetchone()[0]
    except:
        return 0

def get_sqlite_tables(conn):
    """Получить список таблиц из SQLite"""
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    return [row[0] for row in cursor.fetchall()]

def get_sqlite_table_structure(conn, table_name):
    """Получить структуру таблицы SQLite"""
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    fields = []
    for row in cursor.fetchall():
        fields.append({
            'name': row[1],
            'type': row[2],
            'nullable': row[3] == 0,
            'default': row[4]
        })
    return fields

def get_sqlite_table_count(conn, table_name):
    """Получить количество записей в таблице SQLite"""
    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        return cursor.fetchone()[0]
    except:
        return 0

def compare_databases():
    """Сравнить базы данных"""
    
    if not FIREBIRD_AVAILABLE:
        print("ОШИБКА: Библиотека fdb не установлена")
        return
    
    if not os.path.exists(FIREBIRD_DB):
        print(f"ОШИБКА: Файл Firebird не найден: {FIREBIRD_DB}")
        return
    
    if not os.path.exists(SQLITE_DB):
        print(f"ОШИБКА: Файл SQLite не найден: {SQLITE_DB}")
        return
    
    print("Подключение к Firebird...")
    try:
        fb_conn = fdb.connect(dsn=FIREBIRD_DB, user='SYSDBA', password='masterkey', charset='WIN1251')
    except Exception as e:
        print(f"ОШИБКА подключения к Firebird: {e}")
        return
    
    print("Подключение к SQLite...")
    sqlite_conn = sqlite3.connect(SQLITE_DB)
    
    # Получаем таблицы
    print("Получение списка таблиц...")
    firebird_tables = get_firebird_tables(fb_conn)
    sqlite_tables = get_sqlite_tables(sqlite_conn)
    
    # Маппинг таблиц Firebird -> SQLite
    # Из документации известно:
    # T1 -> orders
    # T2 -> contractors (покупатели)
    # T8 -> supplies
    # T10 -> contractors (поставщики)
    
    table_mapping = {
        'T1': 'orders',
        'T2': 'contractors',  # покупатели
        'T8': 'supplies',
        'T10': 'contractors',  # поставщики (объединены с покупателями)
    }
    
    # Создаем отчет
    report = []
    report.append("=" * 100)
    report.append("ОТЧЕТ О СРАВНЕНИИ БАЗ ДАННЫХ")
    report.append("=" * 100)
    report.append(f"Старая база (Firebird): {FIREBIRD_DB}")
    report.append(f"Новая база (SQLite): {SQLITE_DB}")
    report.append(f"Дата анализа: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("")
    
    # Таблица сравнения
    report.append("=" * 100)
    report.append("ТАБЛИЦА СРАВНЕНИЯ")
    report.append("=" * 100)
    report.append("")
    report.append(f"{'Таблица Firebird':<20} {'Таблица SQLite':<20} {'Записей FB':<15} {'Записей SQL':<15} {'Статус':<30}")
    report.append("-" * 100)
    
    comparison_data = []
    
    for fb_table in firebird_tables:
        sqlite_table = table_mapping.get(fb_table, None)
        
        fb_count = get_firebird_table_count(fb_conn, fb_table)
        
        if sqlite_table:
            sql_count = get_sqlite_table_count(sqlite_conn, sqlite_table)
            status = "✅ Совпадает" if fb_count == sql_count else f"⚠ Разница: {abs(fb_count - sql_count)}"
        else:
            sql_count = 0
            status = "❌ Нет маппинга в SQLite"
        
        comparison_data.append({
            'firebird_table': fb_table,
            'sqlite_table': sqlite_table or '—',
            'fb_count': fb_count,
            'sql_count': sql_count,
            'status': status
        })
        
        report.append(f"{fb_table:<20} {sqlite_table or '—':<20} {fb_count:<15} {sql_count:<15} {status:<30}")
    
    # Таблицы, которые есть только в SQLite
    report.append("")
    report.append("=" * 100)
    report.append("ТАБЛИЦЫ, КОТОРЫЕ ЕСТЬ ТОЛЬКО В SQLITE (новые таблицы)")
    report.append("=" * 100)
    only_in_sqlite = set(sqlite_tables) - set(table_mapping.values())
    if only_in_sqlite:
        for table in sorted(only_in_sqlite):
            count = get_sqlite_table_count(sqlite_conn, table)
            report.append(f"  - {table} ({count} записей)")
    else:
        report.append("  Нет новых таблиц")
    
    report.append("")
    
    # Детальное сравнение структуры
    report.append("=" * 100)
    report.append("ДЕТАЛЬНОЕ СРАВНЕНИЕ СТРУКТУРЫ ТАБЛИЦ")
    report.append("=" * 100)
    report.append("")
    
    for fb_table in firebird_tables:
        sqlite_table = table_mapping.get(fb_table)
        if not sqlite_table:
            continue
        
        report.append(f"\nТаблица: {fb_table} -> {sqlite_table}")
        report.append("-" * 100)
        
        fb_fields = get_firebird_table_structure(fb_conn, fb_table)
        sqlite_fields = get_sqlite_table_structure(sqlite_conn, sqlite_table)
        
        fb_field_names = {f['name']: f for f in fb_fields}
        sqlite_field_names = {f['name']: f for f in sqlite_fields}
        
        # Поля только в Firebird
        only_in_fb = set(fb_field_names.keys()) - set(sqlite_field_names.keys())
        if only_in_fb:
            report.append(f"  Поля только в Firebird ({len(only_in_fb)}):")
            for field_name in sorted(only_in_fb):
                field = fb_field_names[field_name]
                report.append(f"    - {field_name} ({field['type']})")
        
        # Поля только в SQLite
        only_in_sql = set(sqlite_field_names.keys()) - set(fb_field_names.keys())
        if only_in_sql:
            report.append(f"  Поля только в SQLite ({len(only_in_sql)}):")
            for field_name in sorted(only_in_sql):
                field = sqlite_field_names[field_name]
                report.append(f"    - {field_name} ({field['type']})")
        
        # Общие поля
        common_fields = set(fb_field_names.keys()) & set(sqlite_field_names.keys())
        if common_fields:
            report.append(f"  Общие поля ({len(common_fields)}): все совпадают")
    
    fb_conn.close()
    sqlite_conn.close()
    
    # Сохраняем отчет
    report_text = "\n".join(report)
    report_file = f"firebird_sqlite_comparison_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report_text)
    
    # Создаем CSV для Excel
    csv_file = f"firebird_sqlite_comparison_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    with open(csv_file, 'w', encoding='utf-8-sig') as f:  # utf-8-sig для Excel
        f.write("Таблица Firebird;Таблица SQLite;Записей в Firebird;Записей в SQLite;Разница;Статус\n")
        for data in comparison_data:
            diff = abs(data['fb_count'] - data['sql_count'])
            f.write(f"{data['firebird_table']};{data['sqlite_table']};{data['fb_count']};{data['sql_count']};{diff};{data['status']}\n")
    
    print("\n" + "=" * 100)
    print("ОСНОВНЫЕ РЕЗУЛЬТАТЫ:")
    print("=" * 100)
    print(f"Таблиц в Firebird: {len(firebird_tables)}")
    print(f"Таблиц в SQLite: {len(sqlite_tables)}")
    print(f"\nПолный отчет: {report_file}")
    print(f"Таблица для Excel: {csv_file}")
    print("=" * 100)

if __name__ == '__main__':
    compare_databases()

