#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для организации проекта: создание резервной копии,
перемещение архивов, проверка мусорного кода
"""

import os
import shutil
import datetime
import glob
from pathlib import Path

def create_backup():
    """Создать резервную копию проекта"""
    timestamp = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    backup_name = f"backup_{timestamp}"
    project_root = Path(__file__).parent
    
    print(f"Создаю резервную копию: {backup_name}")
    
    # Файлы для резервной копии
    important_files = [
        'app.py',
        'dataexpress_clean.db',
        'templates',
        'static',
        'docs',
        'README.md'
    ]
    
    backup_dir = project_root / 'old_archives' / backup_name
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    for item in important_files:
        src = project_root / item
        if src.exists():
            dst = backup_dir / item
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            else:
                shutil.copy2(src, dst)
            print(f"  Скопировано: {item}")
    
    print(f"Резервная копия создана: {backup_dir}")
    return backup_dir

def move_old_archives():
    """Переместить все старые архивы в old_archives"""
    project_root = Path(__file__).parent
    old_archives_dir = project_root / 'old_archives'
    old_archives_dir.mkdir(exist_ok=True)
    
    moved_count = 0
    
    # Паттерны для поиска архивов
    patterns = [
        '*.backup*',
        '*backup_*',
        '*_backup*',
        'backup_*',
        '*archive*',
        '*migration_backups*',
        'SET99 CoinsTrade',
        'backups',
        'scripts_archive',
        'archive'
    ]
    
    for pattern in patterns:
        # Ищем файлы и папки
        for item in project_root.glob(pattern):
            if item.name == 'old_archives':
                continue
            if item.is_dir() and item.name.startswith('backup_') or item.name in ['backups', 'scripts_archive', 'archive', 'migration_backups']:
                dst = old_archives_dir / item.name
                if not dst.exists():
                    shutil.move(str(item), str(dst))
                    print(f"Перемещен каталог: {item.name}")
                    moved_count += 1
                else:
                    print(f"Пропущен (уже существует): {item.name}")
    
    # Перемещаем отдельные backup файлы
    for backup_file in project_root.glob('*.backup*'):
        if backup_file.name != 'organize_project.py':
            backup_subdir = old_archives_dir / 'backup_files'
            backup_subdir.mkdir(exist_ok=True)
            shutil.move(str(backup_file), str(backup_subdir / backup_file.name))
            print(f"Перемещен файл: {backup_file.name}")
            moved_count += 1
    
    print(f"Перемещено архивов: {moved_count}")
    return moved_count

def find_junk_code():
    """Найти потенциально мусорный код"""
    project_root = Path(__file__).parent
    junk_files = []
    
    # Паттерны для поиска временных/тестовых файлов
    junk_patterns = [
        'test_*.py',
        '*_test.py',
        'check_*.py',
        'fix_*.py',
        'analyze_*.py',
        'diagnose_*.py',
        'verify_*.py',
        'migrate_*.py',
        '*.txt',
        '*.csv',
        '*.log'
    ]
    
    important_files = [
        'app.py',
        'organize_project.py',
        'archive_scripts.py',
        'backup_project_2025-11-01.py',
        'backup_db_multiple.py',
        'README.md'
    ]
    
    for pattern in junk_patterns:
        for file in project_root.glob(pattern):
            if file.name not in important_files and file.is_file():
                # Проверяем, не в важных директориях
                if not any(parent.name in ['templates', 'static', 'docs'] for parent in file.parents):
                    junk_files.append(file)
    
    return junk_files

if __name__ == '__main__':
    print("=" * 60)
    print("Организация проекта SET99 CoinsTrade")
    print("=" * 60)
    print()
    
    # Создаем резервную копию
    print("1. Создание резервной копии...")
    backup_dir = create_backup()
    print()
    
    # Перемещаем архивы
    print("2. Перемещение старых архивов...")
    moved = move_old_archives()
    print()
    
    # Ищем мусорный код
    print("3. Поиск потенциально мусорного кода...")
    junk = find_junk_code()
    if junk:
        print(f"Найдено {len(junk)} потенциально мусорных файлов:")
        for f in sorted(junk):
            print(f"  - {f.name}")
    else:
        print("Мусорный код не найден")
    print()
    
    print("=" * 60)
    print("Организация завершена!")
    print(f"Резервная копия: {backup_dir}")
    print("=" * 60)



