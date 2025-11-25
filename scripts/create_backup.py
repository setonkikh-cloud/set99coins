#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Создание резервной копии проекта"""
import shutil
import os
import datetime
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUP_DIR = os.path.join(os.path.dirname(PROJECT_ROOT), 'backups_refactoring')

def create_backup():
    """Создает резервную копию проекта"""
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_name = f'backup_after_contractors_blueprint_{timestamp}'
    backup_path = os.path.join(BACKUP_DIR, backup_name)
    
    os.makedirs(BACKUP_DIR, exist_ok=True)
    
    print(f'Создание резервной копии: {backup_name}')
    shutil.copytree(PROJECT_ROOT, backup_path)
    print(f'Резервная копия создана: {backup_path}')
    return backup_path

if __name__ == '__main__':
    try:
        create_backup()
    except Exception as e:
        print(f'Ошибка создания резервной копии: {e}')
        sys.exit(1)
