#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Создание полной резервной копии перед рефакторингом
"""
import shutil
import os
import datetime
from pathlib import Path

# Путь к корню проекта
PROJECT_ROOT = Path(__file__).parent.parent
BACKUPS_DIR = PROJECT_ROOT.parent / 'backups_refactoring'
BACKUPS_DIR.mkdir(exist_ok=True)

# Имя резервной копии с временной меткой
backup_name = f'backup_before_refactoring_{datetime.datetime.now().strftime("%Y%m%d_%H%M%S")}'
backup_path = BACKUPS_DIR / backup_name

# Паттерны для исключения
ignore_patterns = shutil.ignore_patterns(
    '*.pyc',
    '__pycache__',
    '.git',
    '*.db-journal',
    'backups*',
    'archive*',
    'old_*',
    'CoinsTrade',  # Вложенная папка
    'node_modules'
)

print(f"Создание резервной копии: {backup_name}")
print(f"Источник: {PROJECT_ROOT}")
print(f"Назначение: {backup_path}")

try:
    shutil.copytree(PROJECT_ROOT, backup_path, ignore=ignore_patterns)
    print(f"\n[OK] Резервная копия успешно создана!")
    print(f"Путь: {backup_path}")
    
    # Подсчитываем размер
    total_size = sum(f.stat().st_size for f in backup_path.rglob('*') if f.is_file())
    size_mb = total_size / (1024 * 1024)
    print(f"Размер: {size_mb:.2f} MB")
    
except Exception as e:
    print(f"\n[ERROR] Ошибка при создании резервной копии: {e}")
    import traceback
    traceback.print_exc()

