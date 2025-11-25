#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Комплексная уборка проекта CoinsTrade
- Удаление DEBUG print'ов из app.py
- Организация файлов по папкам
- Очистка мусорных файлов
- Актуализация документации
"""

import os
import re
import shutil
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent.parent

def remove_debug_prints():
    """Удаляет DEBUG print'ы из app.py"""
    app_py = PROJECT_ROOT / 'app.py'
    if not app_py.exists():
        print("app.py не найден")
        return
    
    with open(app_py, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Удаляем DEBUG print'ы
    # Паттерн: print(f"DEBUG: ...") или print("DEBUG: ...")
    patterns = [
        (r'print\(f?"DEBUG[^"]*"[^)]*\)\s*\n', ''),  # DEBUG print с f-string
        (r'print\("DEBUG[^"]*"\)\s*\n', ''),  # DEBUG print без f-string
        (r'print\(f?"DEBUG[^"]*"[^)]*\)', ''),  # DEBUG print в одну строку
    ]
    
    original_content = content
    for pattern, replacement in patterns:
        content = re.sub(pattern, replacement, content)
    
    # Удаляем пустые строки (более 2 подряд)
    content = re.sub(r'\n{3,}', '\n\n', content)
    
    if content != original_content:
        # Создаем backup
        backup_path = PROJECT_ROOT / 'archive' / f'app.py.backup_before_cleanup_{datetime.now().strftime("%Y%m%d_%H%M%S")}.py'
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(app_py, backup_path)
        
        with open(app_py, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"[OK] Удалены DEBUG print'ы из app.py (backup: {backup_path.name})")
    else:
        print("[INFO] DEBUG print'ы не найдены в app.py")

def organize_template_backups():
    """Перемещает backup файлы из templates в archive"""
    templates_dir = PROJECT_ROOT / 'templates'
    archive_dir = PROJECT_ROOT / 'archive' / 'templates_backups'
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    moved = 0
    for file in templates_dir.glob('*.backup*'):
        try:
            shutil.move(str(file), str(archive_dir / file.name))
            moved += 1
        except Exception as e:
            print(f"[ERROR] Не удалось переместить {file.name}: {e}")
    
    if moved > 0:
        print(f"[OK] Перемещено {moved} backup файлов из templates в archive")
    else:
        print("[INFO] Backup файлы в templates не найдены")

def clean_conflicting_db_files():
    """Удаляет конфликтующие файлы БД"""
    conflicting_patterns = [
        'dataexpress_clean (Конфликтующая копия*).db',
        'dataexpress_clean (Конфликтующая копия*).db'
    ]
    
    removed = 0
    for pattern in conflicting_patterns:
        for file in PROJECT_ROOT.glob(pattern):
            try:
                # Перемещаем в backups_db вместо удаления
                backups_db_dir = PROJECT_ROOT / 'backups_db'
                backups_db_dir.mkdir(exist_ok=True)
                shutil.move(str(file), str(backups_db_dir / file.name))
                removed += 1
            except Exception as e:
                print(f"[ERROR] Не удалось переместить {file.name}: {e}")
    
    if removed > 0:
        print(f"[OK] Перемещено {removed} конфликтующих файлов БД в backups_db")
    else:
        print("[INFO] Конфликтующие файлы БД не найдены")

def organize_scripts():
    """Организует скрипты по категориям"""
    scripts_dir = PROJECT_ROOT / 'scripts'
    
    categories = {
        'database': ['check_', 'analyze_', 'create_', 'add_', 'fix_', 'migrate_', 'import_'],
        'inventory': ['sheet', 'album', 'format', 'inventory', 'container'],
        'maintenance': ['cleanup', 'backup', 'restore', 'organize'],
        'temp': ['temp_']
    }
    
    # Создаем папки для категорий
    for category in categories.keys():
        (scripts_dir / category).mkdir(exist_ok=True)
    
    moved = 0
    for script_file in scripts_dir.glob('*.py'):
        if script_file.name == 'cleanup_project_comprehensive.py':
            continue  # Пропускаем сам скрипт уборки
        
        moved_to_category = False
        for category, prefixes in categories.items():
            if any(script_file.name.startswith(prefix) for prefix in prefixes):
                try:
                    shutil.move(str(script_file), str(scripts_dir / category / script_file.name))
                    moved += 1
                    moved_to_category = True
                    break
                except Exception as e:
                    print(f"[ERROR] Не удалось переместить {script_file.name}: {e}")
        
        if not moved_to_category:
            # Оставляем в корне scripts
            pass
    
    if moved > 0:
        print(f"[OK] Организовано {moved} скриптов по категориям")
    else:
        print("[INFO] Скрипты уже организованы")

def update_readme():
    """Актуализирует README.md"""
    readme_path = PROJECT_ROOT / 'README.md'
    
    current_date = datetime.now().strftime("%d.%m.%Y")
    
    # Обновляем дату последнего обновления
    if readme_path.exists():
        with open(readme_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Обновляем дату
        content = re.sub(
            r'\*\*Последнее обновление:\*\* \d{2}\.\d{2}\.\d{4}',
            f'**Последнее обновление:** {current_date}',
            content
        )
        
        # Добавляем информацию о контейнерах, если её нет
        if 'контейнер' not in content.lower() or 'container' not in content.lower():
            # Найдем место для добавления информации о контейнерах
            pass  # Пока пропускаем, чтобы не сломать структуру
        
        with open(readme_path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"[OK] README.md обновлен (дата: {current_date})")

def evaluate_docs():
    """Оценивает документацию и создает отчет"""
    docs_dir = PROJECT_ROOT / 'docs'
    report = []
    
    if not docs_dir.exists():
        print("[INFO] Папка docs не найдена")
        return
    
    # Список актуальных документов
    current_docs = {
        'README.md': 'Главный файл проекта',
        'CHANGELOG.md': 'История изменений',
        'ПРАВИЛА_ПРОЕКТА.md': 'Правила разработки',
        'НАСТРОЙКА_АВТОЗАПУСКА.md': 'Инструкция по настройке',
        'НАСТРОЙКА_СДЭК.md': 'Настройка интеграции СДЭК',
    }
    
    # Список устаревших документов (можно удалить)
    outdated_docs = [
        'ОТЧЕТ_СЕССИИ_2025-10-31.md',  # Старый отчет
        'ОТЧЕТ_СЕССИИ_2025-11-03.md',  # Старый отчет
        'ОТЧЕТ_О_НАВЕДЕНИИ_ПОРЯДКА_2025-11-03.md',  # Старый отчет
        'КОНТЕКСТ_РАБОТЫ.md',  # Устаревший контекст
        'КОСЯКИ.md',  # Можно объединить с НЕРЕШЕННЫЕ_ПРОБЛЕМЫ
    ]
    
    # Проверяем наличие файлов
    for doc_file in docs_dir.glob('*.md'):
        if doc_file.name in current_docs:
            report.append(f"[OK] {doc_file.name} - актуальный")
        elif doc_file.name in outdated_docs:
            report.append(f"[WARN] {doc_file.name} - устаревший (можно удалить)")
        else:
            report.append(f"[?] {doc_file.name} - требует проверки")
    
    # Сохраняем отчет
    report_path = PROJECT_ROOT / 'docs' / 'DOCS_EVALUATION.md'
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(f"# Оценка документации\n\n")
        f.write(f"Дата оценки: {datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n")
        f.write("## Статус документов:\n\n")
        f.write('\n'.join(report))
    
    print(f"[OK] Создан отчет об оценке документации: {report_path.name}")
    for line in report:
        print(line)

def main():
    print("=" * 60)
    print("КОМПЛЕКСНАЯ УБОРКА ПРОЕКТА CoinsTrade")
    print("=" * 60)
    print()
    
    print("1. Удаление DEBUG print'ов из app.py...")
    remove_debug_prints()
    print()
    
    print("2. Организация backup файлов из templates...")
    organize_template_backups()
    print()
    
    print("3. Очистка конфликтующих файлов БД...")
    clean_conflicting_db_files()
    print()
    
    print("4. Организация скриптов по категориям...")
    organize_scripts()
    print()
    
    print("5. Актуализация README.md...")
    update_readme()
    print()
    
    print("6. Оценка документации...")
    evaluate_docs()
    print()
    
    print("=" * 60)
    print("[OK] Уборка проекта завершена!")
    print("=" * 60)

if __name__ == '__main__':
    main()

