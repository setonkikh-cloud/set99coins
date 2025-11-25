#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Перемещение мусорных файлов в архив
"""

import os
import shutil
from pathlib import Path

# Список файлов для перемещения в архив (проверенные - не используются)
junk_files = [
    'analyze_supplier_mapping.py',
    'analyze_supply_supplier_mismatch.py',
    'check_all_supplies_suppliers.py',
    'check_new_db_structure.py',
    'check_order_40392.py',
    'check_supply_432.py',
    'contractor_check.txt',
    'diagnose_supplier_migration.py',
    'env_cdek.env.txt',
    'env_cdek.txt',
    'fix_all_supplies_suppliers.py',
    'fix_order_statuses.py',
    'fix_supplier_migration.py',
    'fix_supply_432.py',
    'manual_contractors_data.txt',
    'migrate_from_firebird.py',
    'migration_log.txt',
    'name_fixed.txt',
    'problematic_contractors_and_orders.txt',
    'test_cdek_api.py',
    'update_result.txt',
    'verify_migration.py',
    'verify_supplier_assignments.py',
    'всезаказы.csv',
    'Текстовый документ.txt'
]

project_root = Path(__file__).parent
old_archives_dir = project_root / 'old_archives'
junk_archive_dir = old_archives_dir / 'junk_code'
junk_archive_dir.mkdir(parents=True, exist_ok=True)

moved = 0
for filename in junk_files:
    file_path = project_root / filename
    if file_path.exists():
        try:
            shutil.move(str(file_path), str(junk_archive_dir / filename))
            print(f"Перемещен: {filename}")
            moved += 1
        except Exception as e:
            print(f"Ошибка при перемещении {filename}: {e}")

print(f"\nПеремещено мусорных файлов: {moved}")



