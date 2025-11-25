#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для импорта монет из Excel файла напрямую
"""

import sys
import os
import pandas as pd
import sqlite3
import json

# Добавляем путь к проекту
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import DATABASE

def get_db_connection():
    """Получить соединение с базой данных"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def import_coins_from_excel(file_path):
    """Импорт монет из Excel файла"""
    print(f"Читаю файл: {file_path}")
    
    # Проверяем существование файла
    if not os.path.exists(file_path):
        print(f"ОШИБКА: Файл не найден: {file_path}")
        return False
    
    # Читаем Excel файл
    try:
        df = pd.read_excel(file_path)
    except Exception as e:
        print(f"ОШИБКА чтения Excel файла: {e}")
        return False
    
    # Проверяем, что файл содержит данные
    if len(df.columns) == 0 or len(df) == 0:
        print("ОШИБКА: Файл пуст или не содержит данных")
        return False
    
    print(f"Найдено строк в файле: {len(df)}")
    
    # Определяем колонки по названиям
    col_names = [str(col).strip() for col in df.columns]
    
    # Пытаемся найти колонки по названиям
    col_country = None  # A - Страна
    col_nominal = None  # B - Номинал
    col_year = None  # C - Год
    col_var = None  # D - Var.
    col_info = None  # E - Наименование/Инфо
    col_condition = None  # F - Состояние
    col_catalog = None  # I - Номер/Каталожный номер
    col_coordinates = None  # K - Координаты
    
    for idx, name in enumerate(col_names):
        if 'страна' in name.lower() or idx == 0:
            col_country = idx
        elif 'номинал' in name.lower() or idx == 1:
            col_nominal = idx
        elif 'год' in name.lower() or idx == 2:
            col_year = idx
        elif 'var' in name.lower() or idx == 3:
            col_var = idx
        elif 'наименование' in name.lower() or 'инфо' in name.lower() or idx == 4:
            col_info = idx
        elif 'состояние' in name.lower() or idx == 5:
            col_condition = idx
        elif 'номер' in name.lower() or idx == 8:
            col_catalog = idx
        elif idx == 10:  # Колонка K - координаты
            col_coordinates = idx
    
    # Если не нашли по названиям, используем индексы по умолчанию
    if col_country is None:
        col_country = 0
    if col_nominal is None:
        col_nominal = 1
    if col_year is None:
        col_year = 2
    if col_var is None:
        col_var = 3
    if col_info is None:
        col_info = 4
    if col_condition is None:
        col_condition = 5
    if col_catalog is None:
        col_catalog = 8
    if col_coordinates is None:
        col_coordinates = 10
    
    print(f"Колонки: Страна={col_country}, Номинал={col_nominal}, Год={col_year}, Var={col_var}, Инфо={col_info}, Состояние={col_condition}, Каталог={col_catalog}, Координаты={col_coordinates}")
    
    # Подключаемся к базе
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Проверяем, есть ли занятые ячейки - если нет, значит это первый импорт
    cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE status = "occupied"')
    occupied_count = cursor.fetchone()[0]
    
    # Если есть занятые ячейки, значит уже был импорт - не очищаем
    # Если занятых ячеек нет, значит это первый импорт - очищаем все
    if occupied_count == 0:
        print("Первый импорт - очищаю все ячейки...")
        cursor.execute('SELECT id, album_number, sheet_number, row_number, cell_number, status FROM coin_locations')
        all_cells = cursor.fetchall()
        
        for cell in all_cells:
            if hasattr(cell, 'keys'):
                cell_id = cell['id']
                album = cell['album_number'] or 0
                sheet = cell['sheet_number'] or 0
                row = cell['row_number'] or 0
                cell_num = cell['cell_number'] or 0
                current_status = cell['status']
            else:
                cell_id = cell[0]
                album = cell[1] or 0
                sheet = cell[2] or 0
                row = cell[3] or 0
                cell_num = cell[4] or 0
                current_status = cell[5] if len(cell) > 5 else 'empty'
            
            # Формируем временный идентификатор
            if album == 6:
                temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}"
            else:
                temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell_num}"
            
            # Определяем новый статус
            new_status = 'damaged' if current_status == 'damaged' else 'empty'
            
            # Обновляем ячейку
            cursor.execute('''
                UPDATE coin_locations
                SET coin_identifier = ?,
                    supply_id = NULL,
                    coin_description = NULL,
                    coins_count = NULL,
                    status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (temp_identifier, new_status, cell_id))
        
        conn.commit()
        print(f"Очищено ячеек: {len(all_cells)}")
    else:
        print(f"Найдено {occupied_count} занятых ячеек - это не первый импорт, пропускаю очистку")
    
    # Получаем список всех поставок для проверки
    cursor.execute('SELECT supply_number FROM supplies')
    supplies_list = [row[0] if hasattr(row, 'keys') else row[0] for row in cursor.fetchall()]
    print(f"Найдено поставок в базе: {len(supplies_list)}")
    
    # Статистика
    imported_count = 0
    skipped_no_country = 0
    skipped_no_coordinates = 0
    skipped_invalid_format = 0
    skipped_missing_supply = 0
    skipped_no_description = 0
    
    # Обрабатываем каждую строку файла
    for row_idx, (_, row) in enumerate(df.iterrows(), start=1):
        # Извлекаем описания монеты
        country = str(row.iloc[col_country]).strip() if col_country < len(row) and not pd.isna(row.iloc[col_country]) else ''
        nominal = str(row.iloc[col_nominal]).strip() if col_nominal < len(row) and not pd.isna(row.iloc[col_nominal]) else ''
        year = str(row.iloc[col_year]).strip() if col_year < len(row) and not pd.isna(row.iloc[col_year]) else ''
        var = str(row.iloc[col_var]).strip() if col_var < len(row) and not pd.isna(row.iloc[col_var]) else ''
        info = str(row.iloc[col_info]).strip() if col_info < len(row) and not pd.isna(row.iloc[col_info]) else ''
        condition = str(row.iloc[col_condition]).strip() if col_condition < len(row) and not pd.isna(row.iloc[col_condition]) else ''
        catalog = str(row.iloc[col_catalog]).strip() if col_catalog < len(row) and not pd.isna(row.iloc[col_catalog]) else ''
        
        # ПРОВЕРКА: Пропускаем записи с пустым полем "Страна"
        if not country or country == '' or country == 'nan':
            skipped_no_country += 1
            continue
        
        # Извлекаем координаты из колонки K
        coordinates_str = ''
        if col_coordinates < len(row) and not pd.isna(row.iloc[col_coordinates]):
            coordinates_str = str(row.iloc[col_coordinates]).strip()
        
        # Проверяем, есть ли описание (хотя бы страна, номинал, год)
        if not country and not nominal and not year:
            if coordinates_str:
                # Есть координаты, но нет описания - это пустая ячейка
                # Обрабатываем её отдельно
                coordinates_list = coordinates_str.split()
                for coin_str in coordinates_list:
                    coin_str = coin_str.strip()
                    if not coin_str:
                        continue
                    
                    # Определяем формат координат
                    if '*' not in coin_str:
                        continue
                    
                    parts = coin_str.split('*')
                    if len(parts) != 2:
                        continue
                    
                    supply_str = parts[0].strip()
                    location_str = parts[1].strip()
                    
                    # Проверяем, существует ли поставка
                    if supply_str not in supplies_list:
                        skipped_missing_supply += 1
                        continue
                    
                    # Определяем тип: только поставка, контейнер, альбом 6, другие альбомы
                    if location_str.endswith('*') or location_str == '*':
                        continue
                    
                    if 'box' in location_str.lower():
                        continue
                    
                    # Убираем плюс в конце, если есть
                    location_clean = location_str.rstrip('+').strip()
                    
                    # Все альбомы, включая альбом 6, используют формат 5 цифр
                    if len(location_clean) == 5 and location_clean.isdigit():
                        album = int(location_clean[0])
                        sheet = int(location_clean[1:3])
                        row_digit = int(location_clean[3])
                        cell = int(location_clean[4])
                        
                        if row_digit == 0:
                            row = 10
                        else:
                            row = row_digit
                        
                        # Обрабатываем пустую ячейку
                        process_empty_cell(cursor, supply_str, album, sheet, row, cell)
            else:
                skipped_no_description += 1
            continue
        
        # Формируем JSON с описанием
        coin_description_json = {
            'страна': country if country else None,
            'номинал': nominal if nominal else None,
            'год': year if year else None,
            'var': var if var else None,
            'инфо': info if info else None,
            'состояние': condition if condition else None,
            'каталожный_номер': catalog if catalog else None
        }
        
        # Удаляем None значения для чистоты JSON
        coin_description_json = {k: v for k, v in coin_description_json.items() if v is not None}
        
        # Координаты уже извлечены выше
        if not coordinates_str:
            skipped_no_coordinates += 1
            continue
        
        # Разбиваем координаты по пробелам (может быть несколько монет в одной строке)
        coordinates_list = coordinates_str.split()
        
        for coin_str in coordinates_list:
            coin_str = coin_str.strip()
            if not coin_str:
                continue
            
            # Определяем формат
            if '*' not in coin_str:
                skipped_invalid_format += 1
                continue
            
            parts = coin_str.split('*')
            if len(parts) != 2:
                skipped_invalid_format += 1
                continue
            
            supply_str = parts[0].strip()
            location_str = parts[1].strip()
            
            # Проверяем, существует ли поставка
            if supply_str not in supplies_list:
                skipped_missing_supply += 1
                continue
            
            # Определяем тип: только поставка, контейнер, альбом 6, другие альбомы
            if location_str.endswith('*') or location_str == '*':
                continue
            
            if 'box' in location_str.lower():
                continue
            
            # Убираем плюс в конце, если есть
            location_clean = location_str.rstrip('+').strip()
            
            # Все альбомы, включая альбом 6, используют формат 5 цифр
            if len(location_clean) == 5 and location_clean.isdigit():
                album = int(location_clean[0])
                sheet = int(location_clean[1:3])
                row_digit = int(location_clean[3])
                cell = int(location_clean[4])
                
                if row_digit == 0:
                    row = 10
                else:
                    row = row_digit
                
                # Получаем supply_id
                cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_str,))
                supply_row = cursor.fetchone()
                if not supply_row:
                    skipped_missing_supply += 1
                    continue
                
                supply_id = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
                
                # Получаем supply_number для формирования идентификатора
                cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (supply_id,))
                supply_number_row = cursor.fetchone()
                supply_number = supply_number_row[0] if hasattr(supply_number_row, 'keys') else supply_number_row[0]
                
                # Формируем идентификатор (5 цифр для всех альбомов)
                code = f"{album}{sheet:02d}{row}{cell}"
                coin_identifier = f"{supply_number}*{code}"
                
                # Формируем JSON описание
                coin_description = json.dumps(coin_description_json, ensure_ascii=False)
                
                # Проверяем, существует ли ячейка
                cursor.execute('''
                    SELECT id FROM coin_locations
                    WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
                ''', (album, sheet, row, cell))
                
                existing_cell = cursor.fetchone()
                
                if existing_cell:
                    cell_id = existing_cell[0] if hasattr(existing_cell, 'keys') else existing_cell[0]
                    
                    # Обновляем существующую ячейку
                    cursor.execute('''
                        UPDATE coin_locations
                        SET coin_identifier = ?,
                            supply_id = ?,
                            coin_description = ?,
                            coins_count = NULL,
                            status = 'occupied',
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    ''', (coin_identifier, supply_id, coin_description, cell_id))
                else:
                    # Создаем новую ячейку
                    cursor.execute('''
                        INSERT INTO coin_locations
                        (coin_identifier, supply_id, coin_description, album_number, sheet_number, row_number, cell_number, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'occupied')
                    ''', (coin_identifier, supply_id, coin_description, album, sheet, row, cell))
                
                imported_count += 1
                
                if imported_count % 100 == 0:
                    print(f"Импортировано: {imported_count}...")
                    conn.commit()
    
    # Финальный коммит
    conn.commit()
    conn.close()
    
    # Выводим статистику
    print("\n" + "="*50)
    print("СТАТИСТИКА ИМПОРТА:")
    print("="*50)
    print(f"Импортировано монет: {imported_count}")
    print(f"Пропущено (нет страны): {skipped_no_country}")
    print(f"Пропущено (нет координат): {skipped_no_coordinates}")
    print(f"Пропущено (некорректный формат): {skipped_invalid_format}")
    print(f"Пропущено (поставка не найдена): {skipped_missing_supply}")
    print(f"Пропущено (нет описания): {skipped_no_description}")
    print("="*50)
    
    return True

def process_empty_cell(cursor, supply_str, album, sheet, row, cell):
    """Обработать пустую ячейку (очистить её)"""
    # Получаем supply_id
    cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_str,))
    supply_row = cursor.fetchone()
    if not supply_row:
        return
    
    # Проверяем, существует ли ячейка
    cursor.execute('''
        SELECT id FROM coin_locations
        WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
    ''', (album, sheet, row, cell))
    
    existing_cell = cursor.fetchone()
    
    if existing_cell:
        cell_id = existing_cell[0] if hasattr(existing_cell, 'keys') else existing_cell[0]
        
        # Формируем пустой идентификатор
        if album == 6:
            temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}"
        else:
            temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell}"
        
        # Очищаем ячейку
        cursor.execute('''
            UPDATE coin_locations
            SET coin_identifier = ?,
                supply_id = NULL,
                coin_description = NULL,
                coins_count = NULL,
                status = 'empty',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (temp_identifier, cell_id))

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Использование: python import_coins_from_file.py <путь_к_файлу.xlsx>")
        sys.exit(1)
    
    file_path = sys.argv[1]
    
    # Заменяем обратные слеши на прямые для Windows
    file_path = file_path.replace('\\', '/')
    
    success = import_coins_from_excel(file_path)
    
    if success:
        print("\nИмпорт завершен успешно!")
        sys.exit(0)
    else:
        print("\nИмпорт завершен с ошибками!")
        sys.exit(1)

