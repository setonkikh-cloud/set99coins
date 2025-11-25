#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Архивация временных и тестовых скриптов"""

import os
import shutil
from datetime import datetime

ARCHIVE_DIR = 'scripts_archive'
SUB_DIR = f'scripts_{datetime.now().strftime("%Y%m%d")}'

# Скрипты для архивации (тестовые, отладочные, временные)
scripts_to_archive = [
    # Анализ Firebird
    'analyze_firebird_data.py',
    'analyze_f230.py',
    'analyze_f230_deep.py',
    'analyze_t7_structure.py',
    
    # Проверки Firebird
    'check_firebird.py',
    'check_f1_f4_difference.py',
    'check_f156_record.py',
    'check_f189_calculation.py',
    'check_f189_f7.py',
    'check_f205_values.py',
    'check_f222_text.py',
    'check_f230_values.py',
    'check_f230_zero.py',
    'check_t1_f26.py',
    'check_t8_nonzero_fields.py',
    
    # Поиск в Firebird
    'find_firebird.py',
    'find_f26_order.py',
    'find_order_items_table.py',
    'find_suppliers_table.py',
    
    # Показать примеры
    'show_table_samples.py',
    'show_table_samples_fixed.py',
    'show_t2_samples.py',
    
    # Проверки и валидация
    'verify_f4_is_buyer.py',
    'read_firebird_structure.py',
    
    # Тестовые скрипты миграции
    'test_t2_read.py',
    'migrate_t2_by_id.py',
    'debug_problematic_contractors.py',
    
    # Временные скрипты
    'extract_contractors_from_csv.py',
    'extract_problematic_from_csv.py',
    'read_orders_csv.py',
    'list_problem_contractors_and_orders.py',
    
    # Старые скрипты обновления
    'add_ucoin_order_id_column.py',
    'app_20251029_backup.py',
    'check_database.py',
    'check_db_structure.py',
    'create_clean_database.py',
    'create_order_items_table.py',
    'create_orders_table.py',
    'create_supplies_table.py',
    'create_test_orders.py',
    'update_orders_table.py',
    'update_orders_table_full.py',
    'update_orders_add_reserved.py',
    'update_database_discounts.py',
    'update_database_tabs.py',
    'update_database_tags.py',
    'update_supplies_dates.py',
    'fix_reached_20_percent_type.py',
    
    # Временные файлы
    'temp_script.js',
    'firebird_structure.json',
    'migrate_final.txt',
    'migrate_fixed.txt',
    'migrate_output.txt',
    'migrate_test.txt',
    'migration_result.txt',
    'migration_run.txt',
    't2_samples.txt',
    'table_samples.txt',
    'table_samples_fixed.txt',
    'check_ucoin_platform.py',
]

# Создаем структуру архива
archive_path = os.path.join(ARCHIVE_DIR, SUB_DIR)
os.makedirs(archive_path, exist_ok=True)

moved_count = 0
not_found = []

print("Архивация скриптов...")
print("="*80)

for script in scripts_to_archive:
    if os.path.exists(script):
        try:
            dest = os.path.join(archive_path, script)
            shutil.move(script, dest)
            print(f"  Перемещен: {script}")
            moved_count += 1
        except Exception as e:
            print(f"  ОШИБКА при перемещении {script}: {e}")
    else:
        not_found.append(script)

print("="*80)
print(f"Перемещено файлов: {moved_count}")
if not_found:
    print(f"Не найдено: {len(not_found)}")

# Создаем README в архиве
readme_content = f"""# Архив скриптов

Дата архивации: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## Содержимое

Здесь хранятся временные, тестовые и отладочные скрипты, которые были использованы для:
- Анализа структуры старой базы Firebird
- Отладки процесса миграции
- Проверки данных
- Временные скрипты для извлечения данных из CSV

## Важные скрипты (оставлены в корне)

- `migrate_from_firebird.py` - основной скрипт миграции данных
- `verify_migration.py` - проверка результатов миграции
- `backup_db_multiple.py` - резервное копирование БД
- `check_new_db_structure.py` - проверка структуры новой БД
- `app.py` - основное приложение Flask
"""

with open(os.path.join(archive_path, 'README.md'), 'w', encoding='utf-8') as f:
    f.write(readme_content)

print(f"\nАрхив создан: {archive_path}")

