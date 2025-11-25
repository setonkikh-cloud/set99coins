#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перемещение бэкапов шаблонов в архив"""

import shutil
from pathlib import Path

project_root = Path(__file__).parent
templates_dir = project_root / 'templates'
archive_dir = project_root / 'old_archives' / 'templates_backups'
if not archive_dir.exists():
    archive_dir.mkdir(parents=True)

moved = 0
for backup_file in templates_dir.glob('*.backup*'):
    try:
        shutil.move(str(backup_file), str(archive_dir / backup_file.name))
        print(f"Перемещен: {backup_file.name}")
        moved += 1
    except Exception as e:
        print(f"Ошибка при перемещении {backup_file.name}: {e}")

print(f"\nПеремещено бэкапов шаблонов: {moved}")

