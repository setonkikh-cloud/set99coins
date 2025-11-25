#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Пакетный импорт старых заказов из папки.

Скрипт отправляет каждый .xls/.xlsx файл из указанной директории
на API /api/orders/import-old-excel и собирает отчёт об успешных и
проблемных попытках.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import requests

API_ENDPOINT = '/api/orders/import-old-excel'
DISK_BUFFER_SIZE = 8192


def import_file(file_path: Path, base_url: str, timeout: int = 60) -> Dict[str, Any]:
    """Импорт одного файла через API."""
    url = f'{base_url.rstrip("/")}{API_ENDPOINT}'
    with file_path.open('rb', buffering=DISK_BUFFER_SIZE) as fh:
        files = {'file': (file_path.name, fh, 'application/vnd.ms-excel')}
        response = requests.post(url, files=files, timeout=timeout)

    result: Dict[str, Any] = {
        'file': str(file_path),
        'status_code': response.status_code,
        'success': response.ok
    }

    try:
        payload = response.json()
    except ValueError:
        payload = {'raw_response': response.text}

    if response.ok and payload.get('success'):
        result['details'] = {
            'order_id': payload.get('order_id'),
            'ucoin_order_id': payload.get('ucoin_order_id'),
            'contractor_name': payload.get('contractor_name'),
            'warnings': payload.get('warnings')
        }
    else:
        result['success'] = False
        result['error'] = payload.get('error') or payload.get('raw_response') or 'Unknown error'
        result['details'] = payload

    return result


def batch_import(folder: Path, base_url: str) -> Dict[str, Any]:
    """Импортирует все подходящие файлы из папки и возвращает отчёт."""
    files: List[Path] = sorted([p for p in folder.glob('*.xls*') if p.is_file()])
    if not files:
        raise FileNotFoundError(f'В каталоге {folder} нет файлов .xls/.xlsx')

    summary: Dict[str, Any] = {
        'folder': str(folder),
        'base_url': base_url,
        'total': len(files),
        'processed': []
    }

    for idx, file_path in enumerate(files, start=1):
        print(f'[{idx}/{len(files)}] Импорт {file_path.name}...', end=' ', flush=True)
        try:
            result = import_file(file_path, base_url)
            summary['processed'].append(result)
            print('OK' if result.get('success') else 'ERROR')
        except Exception as exc:
            error_entry = {
                'file': str(file_path),
                'success': False,
                'error': str(exc),
                'status_code': None
            }
            summary['processed'].append(error_entry)
            print('ERROR')

    summary['success_count'] = sum(1 for r in summary['processed'] if r.get('success'))
    summary['error_count'] = summary['total'] - summary['success_count']
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description='Пакетный импорт старых заказов')
    parser.add_argument('--folder', required=True, help='Путь к папке со старыми заказами (.xls/.xlsx)')
    parser.add_argument('--base-url', default='http://127.0.0.1:5000',
                        help='Базовый адрес работающего сервера (по умолчанию http://127.0.0.1:5000)')
    parser.add_argument('--report', default='import_old_orders_report.json',
                        help='Путь к JSON отчёту (по умолчанию import_old_orders_report.json)')
    args = parser.parse_args()

    folder = Path(args.folder).expanduser()
    if not folder.is_dir():
        print(f'Каталог {folder} не найден или не является директорией', file=sys.stderr)
        sys.exit(1)

    try:
        report = batch_import(folder, args.base_url)
    except Exception as exc:
        print(f'Ошибка пакетного импорта: {exc}', file=sys.stderr)
        sys.exit(1)

    report_path = Path(args.report).expanduser()
    try:
        with report_path.open('w', encoding='utf-8') as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print(f'\nГотово. Успешно: {report["success_count"]}, с ошибкой: {report["error_count"]}')
        print(f'Отчёт сохранён в {report_path}')
    except Exception as exc:
        print(f'Не удалось сохранить отчёт: {exc}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Пакетный импорт старых заказов из папки.

Скрипт отправляет каждый .xls/.xlsx файл в указанной директории
на существующий API /api/orders/import-old-excel и собирает отчёт
об успешных и неудачных попытках.

Использование:
    python scripts/import_old_orders_batch.py --folder "C:\\path\\to\\old" \
        --base-url http://127.0.0.1:5000 \
        --report report_import.json

Перед запуском необходимо, чтобы сервер CoinsTrade уже работал
и был доступен по адресу base-url.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List, Dict, Any

import requests

API_ENDPOINT = '/api/orders/import-old-excel'


def import_file(file_path: Path, base_url: str, timeout: int = 60) -> Dict[str, Any]:
    """
    Отправляет одиночный файл на API и возвращает результат.
    """
    url = f'{base_url.rstrip("/")}{API_ENDPOINT}'
    with file_path.open('rb') as fh:
        files = {'file': (file_path.name, fh, 'application/vnd.ms-excel')}
        response = requests.post(url, files=files, timeout=timeout)

    result: Dict[str, Any] = {
        'file': str(file_path),
        'status_code': response.status_code
    }

    try:
        payload = response.json()
    except ValueError:
        payload = {'raw_response': response.text}

    if response.ok and payload.get('success'):
        result['success'] = True
        result['details'] = {
            'order_id': payload.get('order_id'),
            'ucoin_order_id': payload.get('ucoin_order_id'),
            'contractor_name': payload.get('contractor_name'),
            'warnings': payload.get('warnings')
        }
    else:
        result['success'] = False
        result['error'] = payload.get('error') or payload.get('raw_response') or 'Unknown error'
        result['details'] = payload

    return result


def batch_import(folder: Path, base_url: str) -> Dict[str, Any]:
    """
    Импортирует все .xls/.xlsx файлы из папки.
    """
    files: List[Path] = sorted([p for p in folder.glob('*.xls*') if p.is_file()])
    if not files:
        raise FileNotFoundError(f'В папке {folder} нет файлов .xls/.xlsx')

    summary: Dict[str, Any] = {
        'base_url': base_url,
        'folder': str(folder),
        'total': len(files),
        'processed': []
    }

    for idx, file_path in enumerate(files, start=1):
        print(f'[{idx}/{len(files)}] Импорт {file_path.name} ...', end=' ', flush=True)
        try:
            result = import_file(file_path, base_url)
            summary['processed'].append(result)
            print('OK' if result.get('success') else 'ERROR')
        except Exception as exc:
            error_entry = {
                'file': str(file_path),
                'success': False,
                'error': str(exc),
                'status_code': None
            }
            summary['processed'].append(error_entry)
            print('ERROR')

    summary['success_count'] = sum(1 for item in summary['processed'] if item.get('success'))
    summary['error_count'] = summary['total'] - summary['success_count']
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description='Пакетный импорт старых заказов')
    parser.add_argument('--folder', required=True,
                        help='Путь к папке со старыми заказами (.xls/.xlsx)')
    parser.add_argument('--base-url', default='http://127.0.0.1:5000',
                        help='Базовый URL запущенного сервера CoinsTrade (по умолчанию http://127.0.0.1:5000)')
    parser.add_argument('--report', default='import_old_orders_report.json',
                        help='Путь к файлу отчёта (JSON). По умолчанию import_old_orders_report.json')
    args = parser.parse_args()

    folder = Path(args.folder).expanduser()
    if not folder.exists() or not folder.is_dir():
        print(f'Папка {folder} не найдена или не является директорией', file=sys.stderr)
        sys.exit(1)

    try:
        report = batch_import(folder, args.base_url)
    except Exception as exc:
        print(f'Ошибка пакетного импорта: {exc}', file=sys.stderr)
        sys.exit(1)

    report_path = Path(args.report).expanduser()
    try:
        with report_path.open('w', encoding='utf-8') as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print(f'\nГотово. Успешно: {report["success_count"]}, с ошибкой: {report["error_count"]}')
        print(f'Отчёт сохранён в {report_path}')
    except Exception as exc:
        print(f'Не удалось сохранить отчёт: {exc}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()

