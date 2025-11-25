#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для очистки и организации проекта CoinsTrade
"""

import os
import shutil
from datetime import datetime

# Пути
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.join(PROJECT_ROOT, 'scripts')
OLD_BACKUPS_DIR = os.path.join(PROJECT_ROOT, 'old_backups')
ARCHIVE_DIR = os.path.join(PROJECT_ROOT, 'archive')
TEMP_DIR = os.path.join(PROJECT_ROOT, 'temp')

# Создаем папки
for dir_path in [SCRIPTS_DIR, OLD_BACKUPS_DIR, ARCHIVE_DIR, TEMP_DIR]:
    os.makedirs(dir_path, exist_ok=True)

# Скрипты для перемещения в scripts/
scripts_to_move = [
    'add_is_completed_field.py',
    'add_unique_index.py',
    'analyze_excel_vs_db.py',
    'analyze_legacy_P_supply.py',
    'analyze_loans.py',
    'analyze_orders.py',
    'analyze_payments_import.py',
    'analyze_ucoin_ids.py',
    'archive_scripts.py',
    'backup_db_before_cleanup.py',
    'backup_db_multiple.py',
    'backup_project_2025-11-01.py',
    'backup_project.py',
    'check_000_items_distribution.py',
    'check_000_supplies.py',
    'check_all_v3_orders.py',
    'check_backup_orders.py',
    'check_commission_share.py',
    'check_database_issues.py',
    'check_discount_format.py',
    'check_gelo_order_discount.py',
    'check_mindprison_fix.py',
    'check_order_1.py',
    'check_order_2.py',
    'check_order_statuses.py',
    'check_orders_in_backups.py',
    'check_orders_with_discount.py',
    'check_P_supply.py',
    'check_specific_differences.py',
    'check_spoiled_orders.py',
    'check_supply_id_issue.py',
    'check_v3_commission.py',
    'check_v3_supply.py',
    'compare_databases_migration.py',
    'compare_firebird_to_sqlite.py',
    'find_orders_with_single_P_supply.py',
    'fix_discount_amount_5.py',
    'fix_discount_percent_0.py',
    'fix_legacy_P_supply.py',
    'fix_mindprison_by_ucoin.py',
    'fix_mindprison_orders.py',
    'fix_owed_amount_for_unpaid_orders.py',
    'fix_wrong_received_status.py',
    'get_missing_orders.py',
    'get_orders_with_000.py',
    'import_old_payments.py',
    'import_v3_payments.py',
    'move_junk_to_archive.py',
    'move_template_backups.py',
    'organize_project.py',
    'quick_backup.py',
    'recalculate_all_owed_amounts.py',
    'recalculate_v3_commission.py',
    'remove_order_duplicates.py',
    'reset_completed_status.py',
    'restore_completed_status.py',
    'restore_from_backup.py',
    'restore_orders_from_backup.py',
    'restore_spoiled_orders.py',
    'set_completed_status_once.py',
    'test_supplies_api.py',
]

# Старые бэкапы для перемещения
backups_to_move = [
    'backup_dataexpress_clean_20251104_103548.db',
    'backup_dataexpress_clean_20251104_105615.db',
    'backup_dataexpress_clean_20251104_123207.db',
    'backup_dataexpress_clean_20251104_123505.db',
    'backup_dataexpress_clean_20251104_125631.db',
    'backup_dataexpress_clean_20251103_153503.db',
    'backup_dataexpress_clean_20251103_154216.db',
    'backup_dataexpress_clean_20251103_154551.db',
]

# Конфликтующие копии БД
conflict_dbs = [
    'dataexpress_clean (Конфликтующая копия с компьютера SETHOME 2025-11-05 1).db',
    'dataexpress_clean (Конфликтующая копия с компьютера SETHOME 2025-11-05).db',
]

# Старые backup файлы app.py
app_backups = [
    'app.py.backup_before_fix_2025-11-05_08-15-50',
    'app.py.backup_before_owed_amount_fix_2025-11-05_08-11-40',
    'app.py.backup_before_owed_fix_2025-11-05_08-58-37',
    'app.py.backup_before_reservations_fix_2025-11-05_08-12-02',
]

# Временные файлы
temp_files = [
    'alex_buch_orders_ucoin_ids.txt',
    'detailed_differences_20251105_162511.txt',
    'detailed_differences_20251105_162519.txt',
    'detailed_report.txt',
    'firebird_sqlite_comparison_20251105_163337.csv',
    'firebird_sqlite_comparison_20251105_163337.txt',
    'migration_report_20251105_162236.txt',
    'migration_report_20251105_162257.txt',
    'migration_report_20251105_162330.txt',
    'migration_report_20251105_162357.txt',
    'missing_orders_list.txt',
]

# Документация для перемещения в docs/
docs_to_move = [
    'АНАЛИЗ_КОМИССИОННЫХ_ПОСТАВОК.md',
    'ИНСТРУКЦИЯ_ОТДЕЛЬНОЕ_ОКНО.md',
    'ИТОГОВЫЙ_ОТЧЕТ_МИГРАЦИИ.md',
    'ПЛАН_МИГРАЦИИ.md',
]

def move_files(file_list, dest_dir, description):
    """Переместить файлы в указанную папку"""
    moved = 0
    for filename in file_list:
        src = os.path.join(PROJECT_ROOT, filename)
        if os.path.exists(src):
            try:
                dest = os.path.join(dest_dir, filename)
                shutil.move(src, dest)
                print(f"  Перемещен: {filename}")
                moved += 1
            except Exception as e:
                print(f"  Ошибка перемещения {filename}: {e}")
    if moved > 0:
        print(f"  Всего перемещено {moved} файлов в {description}")
    return moved

def main():
    print("=" * 60)
    print("Очистка и организация проекта CoinsTrade")
    print("=" * 60)
    
    # Перемещаем скрипты
    print("\n1. Перемещение скриптов в scripts/...")
    move_files(scripts_to_move, SCRIPTS_DIR, "scripts/")
    
    # Перемещаем старые бэкапы
    print("\n2. Перемещение старых бэкапов в old_backups/...")
    move_files(backups_to_move, OLD_BACKUPS_DIR, "old_backups/")
    move_files(conflict_dbs, OLD_BACKUPS_DIR, "old_backups/")
    
    # Перемещаем backup файлы app.py
    print("\n3. Перемещение backup файлов app.py в archive/...")
    move_files(app_backups, ARCHIVE_DIR, "archive/")
    
    # Перемещаем временные файлы
    print("\n4. Перемещение временных файлов в temp/...")
    move_files(temp_files, TEMP_DIR, "temp/")
    
    # Перемещаем документацию
    print("\n5. Перемещение документации в docs/...")
    docs_dir = os.path.join(PROJECT_ROOT, 'docs')
    os.makedirs(docs_dir, exist_ok=True)
    move_files(docs_to_move, docs_dir, "docs/")
    
    print("\n" + "=" * 60)
    print("Очистка завершена!")
    print("=" * 60)

if __name__ == '__main__':
    main()

