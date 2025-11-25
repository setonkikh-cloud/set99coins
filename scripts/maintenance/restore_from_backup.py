#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Восстановление базы данных из резервной копии
"""

import sqlite3
import os
import shutil
import glob

DB_PATH = 'dataexpress_clean.db'

# Находим последнюю резервную копию
backup_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backups_db')
backups = glob.glob(os.path.join(backup_dir, 'ВАЖНО_быстрая_копия_*.db'))
if not backups:
    print("[ERROR] Резервные копии не найдены")
    exit(1)

latest_backup = max(backups, key=os.path.getmtime)
print(f"[INFO] Используем резервную копию: {os.path.basename(latest_backup)}")

# Создаем резервную копию текущей БД
script_dir = os.path.dirname(os.path.abspath(__file__))
current_db = os.path.join(script_dir, DB_PATH)
current_backup = os.path.join(backup_dir, f'before_restore_{os.path.basename(current_db)}')

if os.path.exists(current_db):
    shutil.copy2(current_db, current_backup)
    print(f"[INFO] Создана резервная копия текущей БД: {os.path.basename(current_backup)}")

# Восстанавливаем из резервной копии
shutil.copy2(latest_backup, current_db)
print(f"[OK] База данных восстановлена из резервной копии")
print(f"[INFO] Теперь нужно определить правильную логику для разделения заказов")



