#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт резервного копирования проекта CoinsTrade
Создает полную копию проекта с датой и временем
"""

import os
import shutil
import datetime
from pathlib import Path

def backup_project():
    """Создает резервную копию проекта"""
    
    # Пути
    project_root = Path(r"D:\Dropbox\CURSOR2\CoinsTrade")
    backup_root = Path(r"D:\Dropbox\CURSOR2\CoinsTrade\backups")
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    backup_dir = backup_root / f"backup_{timestamp}"
    
    # Исключаемые директории и файлы
    exclude_dirs = {
        '__pycache__',
        '.git',
        'node_modules',
        '.venv',
        'venv',
        'env',
        'backups',
        'scripts_archive'
    }
    
    exclude_files = {
        '.pyc',
        '.pyo',
        '.pyd',
        '.db-journal',
        '.log'
    }
    
    print(f"Создание резервной копии проекта...")
    print(f"Источник: {project_root}")
    print(f"Назначение: {backup_dir}")
    
    # Создаем директорию для резервных копий
    backup_root.mkdir(exist_ok=True)
    
    # Создаем директорию для текущей копии
    backup_dir.mkdir(exist_ok=True)
    
    copied_files = 0
    copied_dirs = 0
    skipped_items = 0
    
    # Копируем файлы и директории
    for root, dirs, files in os.walk(project_root):
        # Фильтруем директории для исключения
        dirs[:] = [d for d in dirs if d not in exclude_dirs]
        
        # Получаем относительный путь
        rel_path = os.path.relpath(root, project_root)
        
        # Пропускаем саму директорию backups
        if rel_path.startswith('backups'):
            continue
        
        # Создаем структуру директорий в резервной копии
        if rel_path != '.':
            dest_dir = backup_dir / rel_path
            dest_dir.mkdir(parents=True, exist_ok=True)
            copied_dirs += 1
        
        # Копируем файлы
        for file in files:
            # Проверяем расширение файла
            if any(file.endswith(ext) for ext in exclude_files):
                skipped_items += 1
                continue
            
            src_file = os.path.join(root, file)
            if rel_path == '.':
                dest_file = backup_dir / file
            else:
                dest_file = backup_dir / rel_path / file
            
            try:
                shutil.copy2(src_file, dest_file)
                copied_files += 1
            except Exception as e:
                print(f"Ошибка копирования {src_file}: {e}")
                skipped_items += 1
    
    print(f"\nРезервная копия создана успешно!")
    print(f"Скопировано файлов: {copied_files}")
    print(f"Скопировано директорий: {copied_dirs}")
    print(f"Пропущено элементов: {skipped_items}")
    print(f"Путь к копии: {backup_dir}")
    
    # Создаем файл с информацией о резервной копии
    info_file = backup_dir / "backup_info.txt"
    with open(info_file, 'w', encoding='utf-8') as f:
        f.write(f"Резервная копия проекта CoinsTrade\n")
        f.write(f"Дата создания: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Исходный путь: {project_root}\n")
        f.write(f"Копия: {backup_dir}\n")
        f.write(f"\nСтатистика:\n")
        f.write(f"Файлов: {copied_files}\n")
        f.write(f"Директорий: {copied_dirs}\n")
        f.write(f"Пропущено: {skipped_items}\n")
    
    return backup_dir

if __name__ == "__main__":
    try:
        backup_dir = backup_project()
        print(f"\nРезервная копия сохранена в: {backup_dir}")
    except Exception as e:
        print(f"Ошибка создания резервной копии: {e}")
        import traceback
        traceback.print_exc()


