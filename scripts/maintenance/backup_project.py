#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скрипт для создания резервной копии проекта"""

import os
import shutil
import datetime
from pathlib import Path

def backup_project():
    """Создает резервную копию проекта"""
    project_dir = Path(__file__).parent
    backup_dir = project_dir / 'old_archives'
    
    # Создаем папку для архивов, если её нет
    backup_dir.mkdir(exist_ok=True)
    
    # Генерируем имя архива с датой и временем
    timestamp = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    backup_name = f'backup_{timestamp}'
    backup_path = backup_dir / backup_name
    
    # Исключаем папки и файлы для резервного копирования
    exclude_patterns = [
        '__pycache__',
        '*.pyc',
        '*.pyo',
        '.git',
        'old_archives',
        'backups',
        'backups_db',
        'node_modules',
        '*.db-journal',
        '*.log'
    ]
    
    print(f"=== Создание резервной копии проекта ===")
    print(f"Источник: {project_dir}")
    print(f"Назначение: {backup_path}")
    print()
    
    try:
        # Копируем проект
        shutil.copytree(
            project_dir,
            backup_path,
            ignore=shutil.ignore_patterns(*exclude_patterns),
            dirs_exist_ok=False
        )
        
        # Получаем размер архива
        total_size = sum(f.stat().st_size for f in backup_path.rglob('*') if f.is_file())
        size_mb = total_size / (1024 * 1024)
        
        print(f"Резервная копия создана успешно!")
        print(f"Размер: {size_mb:.2f} MB")
        print(f"Путь: {backup_path}")
        
    except Exception as e:
        print(f"Ошибка при создании резервной копии: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    backup_project()


