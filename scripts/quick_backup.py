#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Быстрое создание резервной копии БД"""

import shutil
import os
from datetime import datetime

# Определяем путь к скрипту
script_dir = os.path.dirname(os.path.abspath(__file__))
db_file = os.path.join(script_dir, 'dataexpress_clean.db')
backup_dir = os.path.join(script_dir, 'backups_db')

if not os.path.exists(backup_dir):
    os.makedirs(backup_dir)

timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
backup_file = os.path.join(backup_dir, f'ВАЖНО_быстрая_копия_{timestamp}.db')

if os.path.exists(db_file):
    shutil.copy2(db_file, backup_file)
    size = os.path.getsize(backup_file) / 1024 / 1024
    print(f'Резервная копия создана: {backup_file} ({size:.2f} MB)')
else:
    print(f'ОШИБКА: Файл {db_file} не найден!')

