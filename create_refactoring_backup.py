#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт создания резервной копии проекта перед рефакторингом
"""
import os
import shutil
import datetime
from pathlib import Path

def create_backup():
    """Создает полную резервную копию проекта"""
    
    # Определяем пути
    project_root = Path(__file__).parent.absolute()
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_name = f"refactoring_backup_{timestamp}"
    backup_path = project_root / "backups" / backup_name
    
    # Создаем папку для бэкапа
    backup_path.mkdir(parents=True, exist_ok=True)
    
    print(f"Создание резервной копии в: {backup_path}")
    
    # Список файлов и папок для копирования
    items_to_copy = [
        # Основные файлы
        "app.py",
        "config.py",
        "utils.py",
        "requirements.txt",
        "README.md",
        
        # Папки
        "blueprints",
        "templates",
        "static",
        "docs",
        "scripts",
        
        # База данных
        "dataexpress_clean.db",
    ]
    
    # Копируем файлы и папки
    copied_items = []
    skipped_items = []
    
    for item in items_to_copy:
        source = project_root / item
        destination = backup_path / item
        
        try:
            if source.exists():
                if source.is_file():
                    # Создаем родительскую папку если нужно
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, destination)
                    copied_items.append(f"Файл: {item}")
                elif source.is_dir():
                    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(
                        '__pycache__', '*.pyc', '.DS_Store'
                    ))
                    copied_items.append(f"Папка: {item}")
            else:
                skipped_items.append(f"{item} (не найден)")
        except Exception as e:
            print(f"ОШИБКА при копировании {item}: {e}")
            skipped_items.append(f"{item} (ошибка: {e})")
    
    # Создаем файл с описанием бэкапа
    info_file = backup_path / "BACKUP_INFO.txt"
    with open(info_file, 'w', encoding='utf-8') as f:
        f.write(f"Резервная копия проекта CoinsTrade\n")
        f.write(f"Дата создания: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Причина: Рефакторинг и оптимизация проекта\n\n")
        f.write(f"Скопировано:\n")
        for item in copied_items:
            f.write(f"  [OK] {item}\n")
        if skipped_items:
            f.write(f"\nПропущено:\n")
            for item in skipped_items:
                f.write(f"  [SKIP] {item}\n")
        f.write(f"\nПуть к оригиналу: {project_root}\n")
        f.write(f"Путь к бэкапу: {backup_path}\n")
    
    print(f"\n[OK] Резервная копия создана успешно!")
    print(f"  Путь: {backup_path}")
    print(f"  Скопировано элементов: {len(copied_items)}")
    if skipped_items:
        print(f"  Пропущено элементов: {len(skipped_items)}")
    
    return backup_path

if __name__ == '__main__':
    try:
        backup_path = create_backup()
        print(f"\n[OK] Готово! Резервная копия сохранена в: {backup_path}")
    except Exception as e:
        print(f"\n[ERROR] ОШИБКА при создании резервной копии: {e}")
        import traceback
        traceback.print_exc()

