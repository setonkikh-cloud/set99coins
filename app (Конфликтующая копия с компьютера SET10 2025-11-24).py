#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DataExpress 4.0 - Новое приложение с нуля
Страница контрагентов
"""

from flask import Flask, render_template, jsonify, request, send_from_directory, redirect, Response
import sqlite3
import json
import os
import time
import requests
import datetime
import re
import pandas as pd
import logging
from logging.handlers import RotatingFileHandler
from werkzeug.utils import secure_filename

# Импортируем конфигурацию из отдельного модуля
from config import (
    DATABASE, UPLOAD_FOLDER, ALLOWED_EXTENSIONS,
    CDEK_CLIENT_ID, CDEK_CLIENT_SECRET,
    RUSSIAN_POST_LOGIN, RUSSIAN_POST_PASSWORD, RUSSIAN_POST_API_URL,
    CDEK_OAUTH_URL, CDEK_OAUTH_URL_SANDBOX,
    CDEK_API_URL, CDEK_API_URL_SANDBOX,
    CDEK_TRACK_URL, CDEK_TRACK_URL_SANDBOX
)
from utils import get_db_connection, fix_encoding, get_contractor_type_name
from blueprints.contractors import contractors_bp
# ВРЕМЕННО ОТКЛЮЧЕНО: Личные финансы
# from blueprints.personal_finance import personal_finance_bp

# ==================== НАСТРОЙКА ЛОГИРОВАНИЯ ====================
def setup_logging():
    """Настраивает структурированное логирование для приложения"""
    # Создаем папку для логов если её нет
    log_dir = os.path.join(os.path.dirname(__file__), 'logs')
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # Настройка формата логов
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    date_format = '%Y-%m-%d %H:%M:%S'
    
    # Настройка root logger
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    
    # Удаляем существующие handlers чтобы не дублировать логи
    logger.handlers.clear()
    
    # Handler для файла с ротацией (макс 10MB, хранить 5 файлов)
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, 'app.log'),
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(log_format, date_format))
    
    # Handler для консоли (только INFO и выше в продакшене)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(log_format, date_format))
    
    # Добавляем handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger

# Инициализируем логирование
logger = setup_logging()

app = Flask(__name__, static_folder='static')

# Регистрируем Blueprints
app.register_blueprint(contractors_bp)
# ВРЕМЕННО ОТКЛЮЧЕНО: Личные финансы
# app.register_blueprint(personal_finance_bp)

# Кэш Access Token CDEK в памяти процесса
_cdek_token_cache = {
    'access_token': None,
    'expires_at': 0
}

def get_cdek_access_token() -> str:
    # ВСЕГДА читаем ключи напрямую из переменных окружения с перезагрузкой .env
    # Это нужно потому что Flask reloader может искажать глобальные переменные
    try:
        from dotenv import load_dotenv
        import os as os_module
        script_dir = os_module.path.dirname(os_module.path.abspath(__file__))
        env_path = os_module.path.join(script_dir, '.env')
        # Явно указываем кодировку и override для перезаписи
        load_dotenv(env_path, encoding='utf-8', override=True)
        current_client_id = os.getenv('CDEK_CLIENT_ID', '')
        current_client_secret = os.getenv('CDEK_CLIENT_SECRET', '')
    except Exception as e:
        # Если не удалось загрузить из .env, пробуем из глобальных переменных
        logger.debug(f"get_cdek_access_token: ошибка при загрузке .env: {e}")
        current_client_id = CDEK_CLIENT_ID or os.getenv('CDEK_CLIENT_ID', '')
        current_client_secret = CDEK_CLIENT_SECRET or os.getenv('CDEK_CLIENT_SECRET', '')
    
    if not current_client_id or not current_client_secret:
        logger.warning(f"get_cdek_access_token: ключи не установлены! CLIENT_ID длина: {len(current_client_id)}, CLIENT_SECRET длина: {len(current_client_secret)}")
        return ''
    
    # Проверяем правильность ключа (должен начинаться с 9e1bPGqY)
    if len(current_client_id) >= 10 and current_client_id[:10] != '9e1bPGqYJ':
        logger.warning(f"get_cdek_access_token: ВНИМАНИЕ! CLIENT_ID выглядит неправильно: первые 10 символов: {current_client_id[:10]}, должно быть: 9e1bPGqYJ")
    
    now = time.time()
    if _cdek_token_cache['access_token'] and _cdek_token_cache['expires_at'] - 60 > now:
        logger.debug("get_cdek_access_token: используем кэшированный токен")
        return _cdek_token_cache['access_token']
    
    logger.debug(f"get_cdek_access_token: запрашиваем новый токен (CLIENT_ID длина: {len(current_client_id)})")
    
    # В CDEK OAuth параметры должны быть в теле (x-www-form-urlencoded)
    def request_token(url):
        return requests.post(
            url,
            data={
                'grant_type': 'client_credentials',
                'client_id': current_client_id,
                'client_secret': current_client_secret,
            },
            headers={'Accept': 'application/json'},
            timeout=15,
        )

    # Пытаемся в проде, затем в песочнице
    logger.debug(f"get_cdek_access_token: пробуем {CDEK_OAUTH_URL}")
    logger.debug(f"get_cdek_access_token: используем CLIENT_ID длиной {len(current_client_id)}, первые 10 символов: {current_client_id[:10]}...")
    resp = request_token(CDEK_OAUTH_URL)
    logger.debug(f"get_cdek_access_token: ответ от {CDEK_OAUTH_URL}, статус={resp.status_code}")
    if resp.status_code == 401:
        error_text = resp.text[:300] if resp.text else 'нет текста'
        logger.warning(f"get_cdek_access_token: ошибка 401, ответ: {error_text}")
        logger.debug(f"get_cdek_access_token: пробуем sandbox {CDEK_OAUTH_URL_SANDBOX}")
        resp = request_token(CDEK_OAUTH_URL_SANDBOX)
        logger.debug(f"get_cdek_access_token: ответ от sandbox, статус={resp.status_code}")
        if resp.status_code == 401:
            error_text = resp.text[:300] if resp.text else 'нет текста'
            logger.warning(f"get_cdek_access_token: ошибка 401 в sandbox, ответ: {error_text}")
    
    if resp.status_code != 200:
        logger.error(f"get_cdek_access_token: ошибка получения токена, статус={resp.status_code}, ответ={resp.text[:200]}")
        resp.raise_for_status()
    
    data = resp.json()
    token = data.get('access_token', '')
    expires_in = int(data.get('expires_in', 3600))
    logger.debug(f"get_cdek_access_token: токен получен, длина={len(token)}, expires_in={expires_in}")
    _cdek_token_cache['access_token'] = token
    _cdek_token_cache['expires_at'] = now + expires_in
    return token

def check_delivery_indexation(contractor_id, conn=None):
    """
    Проверяет, нужно ли индексировать стоимость доставки для контрагента.
    Возвращает True, если прошло более 180 дней (полгода) с последней индексации.
    
    Args:
        contractor_id: ID контрагента (ROWID)
        conn: Опциональное соединение с БД. Если не передано, создается новое.
    
    Returns:
        dict с ключами:
            - needs_indexation: bool - нужно ли индексировать
            - days_since_update: int - дней с последней индексации
            - last_update_date: str - дата последней индексации (или None)
            - current_delivery_cost: str - текущая стоимость доставки
    """
    should_close_conn = False
    try:
        if conn is None:
            conn = get_db_connection()
            should_close_conn = True
        
        cursor = conn.cursor()
        cursor.execute('''
            SELECT delivery_cost, delivery_cost_updated_at
            FROM contractors
            WHERE ROWID = ?
        ''', (contractor_id,))
        
        result = cursor.fetchone()
        if not result:
            if should_close_conn:
                conn.close()
            return {
                'needs_indexation': False,
                'days_since_update': 0,
                'last_update_date': None,
                'current_delivery_cost': None
            }
        
        if hasattr(result, 'keys'):
            delivery_cost = result['delivery_cost'] if 'delivery_cost' in result.keys() else None
            delivery_cost_updated_at = result['delivery_cost_updated_at'] if 'delivery_cost_updated_at' in result.keys() else None
        else:
            delivery_cost = result[0] if len(result) > 0 else None
            delivery_cost_updated_at = result[1] if len(result) > 1 else None
        
        # Если нет стоимости доставки - не нужно индексировать
        if not delivery_cost or delivery_cost == '' or delivery_cost == '0,00' or delivery_cost == '0.00':
            if should_close_conn:
                conn.close()
            return {
                'needs_indexation': False,
                'days_since_update': 0,
                'last_update_date': None,
                'current_delivery_cost': delivery_cost
            }
        
        # Если нет даты обновления - считаем, что нужно индексировать
        if not delivery_cost_updated_at:
            if should_close_conn:
                conn.close()
            return {
                'needs_indexation': True,
                'days_since_update': 999,
                'last_update_date': None,
                'current_delivery_cost': delivery_cost
            }
        
        # Вычисляем количество дней с последней индексации
        cursor.execute('''
            SELECT julianday('now') - julianday(?)
        ''', (delivery_cost_updated_at,))
        days_result = cursor.fetchone()
        days_since_update = int(days_result[0]) if days_result and days_result[0] else 0
        
        # Если прошло более 180 дней (полгода) - нужно индексировать
        needs_indexation = days_since_update >= 180
        
        if should_close_conn:
            conn.close()
        
        return {
            'needs_indexation': needs_indexation,
            'days_since_update': days_since_update,
            'last_update_date': delivery_cost_updated_at,
            'current_delivery_cost': delivery_cost
        }
        
    except Exception as e:
        logger.error(f"Ошибка при проверке индексации доставки для контрагента {contractor_id}: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        if should_close_conn:
            conn.close()
        return {
            'needs_indexation': False,
            'days_since_update': 0,
            'last_update_date': None,
            'current_delivery_cost': None
        }

def merge_duplicate_supplies_in_order(order_id):
    """
    Объединяет дублирующиеся поставки в заказе.
    Если в заказе есть несколько позиций с одним supply_id,
    объединяет их в одну (суммирует quantity, total_price, commission_share, loan_repayment).
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все позиции заказа, группируем по supply_id
        cursor.execute('''
            SELECT 
                supply_id,
                SUM(quantity) as total_quantity,
                SUM(total_price) as total_price_sum,
                SUM(commission_share) as total_commission,
                SUM(loan_repayment) as total_loan_repayment,
                GROUP_CONCAT(coin_description, '; ') as descriptions,
                MIN(id) as first_item_id
            FROM order_items
            WHERE order_id = ? AND supply_id IS NOT NULL
            GROUP BY supply_id
            HAVING COUNT(*) > 1
        ''', (order_id,))
        
        duplicates = cursor.fetchall()
        
        if not duplicates:
            conn.close()
            return 0  # Нет дубликатов
        
        merged_count = 0
        for dup in duplicates:
            supply_id = dup['supply_id'] if hasattr(dup, 'keys') else dup[0]
            total_quantity = float(dup['total_quantity'] if hasattr(dup, 'keys') else dup[1])
            total_price_sum = float(dup['total_price_sum'] if hasattr(dup, 'keys') else dup[2])
            total_commission = float(dup['total_commission'] if hasattr(dup, 'keys') else dup[3])
            total_loan_repayment = float(dup['total_loan_repayment'] if hasattr(dup, 'keys') else dup[4])
            descriptions = dup['descriptions'] if hasattr(dup, 'keys') else dup[5]
            first_item_id = dup['first_item_id'] if hasattr(dup, 'keys') else dup[6]
            
            # Обновляем первую позицию суммированными значениями
            cursor.execute('''
                UPDATE order_items SET
                    quantity = ?,
                    total_price = ?,
                    commission_share = ?,
                    loan_repayment = ?,
                    coin_description = ?
                WHERE id = ?
            ''', (total_quantity, total_price_sum, total_commission, total_loan_repayment, descriptions, first_item_id))
            
            # Удаляем остальные дубликаты с этим supply_id
            cursor.execute('''
                DELETE FROM order_items
                WHERE order_id = ? AND supply_id = ? AND id != ?
            ''', (order_id, supply_id, first_item_id))
            
            merged_count += 1
        
        conn.commit()
        conn.close()
        
        if merged_count > 0:
            logger.debug(f"Объединено {merged_count} дублирующихся поставок в заказе {order_id}")
        
        return merged_count
        
    except Exception as e:
        logger.error(f"Ошибка при объединении дублирующихся поставок в заказе {order_id}: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return 0

def subtract_from_order_36857(imported_order_id):
    """
    Вычитает монеты из заказа №36857 после импорта старого заказа.
    Для каждой позиции импортированного заказа находит соответствующую позицию
    в заказе 36857 (с тем же supply_id) и вычитает quantity и total_price.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Находим заказ 36857
        cursor.execute('SELECT id FROM orders WHERE id = 36857 OR ucoin_order_id = ?', ('55555555',))
        order_36857 = cursor.fetchone()
        
        if not order_36857:
            logger.debug("Заказ 36857 не найден, пропускаем вычитание")
            conn.close()
            return
        
        order_36857_id = order_36857['id'] if hasattr(order_36857, 'keys') else order_36857[0]
        
        # Получаем все позиции импортированного заказа
        cursor.execute('''
            SELECT supply_id, quantity, total_price
            FROM order_items
            WHERE order_id = ? AND supply_id IS NOT NULL
        ''', (imported_order_id,))
        
        imported_items = cursor.fetchall()
        
        if not imported_items:
            conn.close()
            return
        
        subtracted_count = 0
        for item in imported_items:
            supply_id = item['supply_id'] if hasattr(item, 'keys') else item[0]
            quantity_to_subtract = float(item['quantity'] if hasattr(item, 'keys') else item[1])
            price_to_subtract = float(item['total_price'] if hasattr(item, 'keys') else item[2])
            
            if not supply_id or quantity_to_subtract <= 0:
                continue
            
            # Находим позиции в заказе 36857 с таким же supply_id, где хватает монет
            cursor.execute('''
                SELECT id, quantity, total_price
                FROM order_items
                WHERE order_id = ? AND supply_id = ? AND quantity >= ?
                ORDER BY id
                LIMIT 1
            ''', (order_36857_id, supply_id, quantity_to_subtract))
            
            target_item = cursor.fetchone()
            
            if target_item:
                # Вычитаем из найденной позиции
                target_id = target_item['id'] if hasattr(target_item, 'keys') else target_item[0]
                current_quantity = float(target_item['quantity'] if hasattr(target_item, 'keys') else target_item[1])
                current_price = float(target_item['total_price'] if hasattr(target_item, 'keys') else target_item[2])
                
                new_quantity = current_quantity - quantity_to_subtract
                new_price = current_price - price_to_subtract
                
                if new_quantity <= 0 or new_price <= 0:
                    # Удаляем позицию, если после вычитания ничего не осталось
                    cursor.execute('DELETE FROM order_items WHERE id = ?', (target_id,))
                    logger.debug(f"Удалена позиция {target_id} из заказа 36857 (supply_id={supply_id})")
                else:
                    # Обновляем позицию
                    cursor.execute('''
                        UPDATE order_items SET
                            quantity = ?,
                            total_price = ?
                        WHERE id = ?
                    ''', (new_quantity, new_price, target_id))
                    logger.debug(f"Вычтено из позиции {target_id} в заказе 36857: qty={quantity_to_subtract}, price={price_to_subtract} (supply_id={supply_id})")
                
                subtracted_count += 1
            else:
                # Если не нашли позицию с достаточным количеством, ищем любую позицию с таким supply_id
                cursor.execute('''
                    SELECT id, quantity, total_price
                    FROM order_items
                    WHERE order_id = ? AND supply_id = ?
                    ORDER BY quantity DESC
                    LIMIT 1
                ''', (order_36857_id, supply_id))
                
                any_item = cursor.fetchone()
                if any_item:
                    target_id = any_item['id'] if hasattr(any_item, 'keys') else any_item[0]
                    current_quantity = float(any_item['quantity'] if hasattr(any_item, 'keys') else any_item[1])
                    current_price = float(any_item['total_price'] if hasattr(any_item, 'keys') else any_item[2])
                    
                    new_quantity = max(0, current_quantity - quantity_to_subtract)
                    new_price = max(0, current_price - price_to_subtract)
                    
                    if new_quantity <= 0 or new_price <= 0:
                        cursor.execute('DELETE FROM order_items WHERE id = ?', (target_id,))
                        logger.debug(f"Удалена позиция {target_id} из заказа 36857 (supply_id={supply_id}, было недостаточно)")
                    else:
                        cursor.execute('''
                            UPDATE order_items SET
                                quantity = ?,
                                total_price = ?
                            WHERE id = ?
                        ''', (new_quantity, new_price, target_id))
                        logger.debug(f"Вычтено из позиции {target_id} в заказе 36857: qty={quantity_to_subtract}, price={price_to_subtract} (supply_id={supply_id}, было недостаточно)")
                    
                    subtracted_count += 1
                else:
                    logger.debug(f"В заказе 36857 не найдена позиция с supply_id={supply_id}, пропускаем")
        
        # Пересчитываем total_amount заказа 36857
        cursor.execute('''
            SELECT COALESCE(SUM(total_price), 0) as total_amount,
                   COALESCE(SUM(quantity), 0) as total_quantity
            FROM order_items
            WHERE order_id = ?
        ''', (order_36857_id,))
        
        totals = cursor.fetchone()
        if totals:
            new_total_amount = float(totals['total_amount'] if hasattr(totals, 'keys') else totals[0])
            new_total_quantity = float(totals['total_quantity'] if hasattr(totals, 'keys') else totals[1])
            
            cursor.execute('''
                UPDATE orders SET
                    total_amount = ?,
                    quantity = ?
                WHERE id = ?
            ''', (new_total_amount, new_total_quantity, order_36857_id))
        
        conn.commit()
        conn.close()
        
        if subtracted_count > 0:
            logger.debug(f"Вычтено {subtracted_count} позиций из заказа 36857 после импорта заказа {imported_order_id}")
        
    except Exception as e:
        logger.error(f"Ошибка при вычитании из заказа 36857: {e}", exc_info=True)
        import traceback
        traceback.print_exc()

@app.route('/')
def index():
    """Главная страница - дашборд"""
    return render_template('dashboard.html')

# Маршрут /contractors перенесен в blueprints/contractors.py

@app.route('/reminders')
def reminders():
    """Страница напоминаний"""
    return render_template('reminders.html')

@app.route('/expenses')
def expenses():
    """Страница расходов"""
    return render_template('expenses.html')

@app.route('/analytics')
def analytics():
    """Страница аналитики"""
    return render_template('analytics.html')

# ВРЕМЕННО ОТКЛЮЧЕНО: Разделы "Альбомы" и "Список монет"
# @app.route('/inventory')
# def inventory():
#     """Страница склада (инвентаризация)"""
#     return render_template('inventory.html')

# @app.route('/coin-list')
# def coin_list():
#     """Страница списка монет"""
#     return render_template('coin_list.html')

@app.route('/trading-platforms')
def trading_platforms():
    """Страница справочника торговых площадок"""
    return render_template('trading_platforms.html')

@app.route('/static/<path:filename>')
def static_files(filename):
    """Служит статические файлы"""
    return send_from_directory('static', filename)

# Все маршруты контрагентов перенесены в blueprints/contractors.py
# Исключение: /api/contractors/<id>/delivery-indexation (использует функцию check_delivery_indexation из app.py)

@app.route('/api/contractors/<int:contractor_id>/delivery-indexation', methods=['GET'])
def api_check_delivery_indexation(contractor_id):
    """Проверить, нужно ли индексировать стоимость доставки для контрагента"""
    try:
        indexation_info = check_delivery_indexation(contractor_id)
        return jsonify(indexation_info)
    except Exception as e:
        logger.error(f"Ошибка API check delivery indexation: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/trading-platforms')
def api_trading_platforms():
    """API для получения списка торговых площадок"""
    try:
        conn = get_db_connection()
        
        platforms = conn.execute('''
            SELECT 
                id,
                name,
                logo_url,
                buyer_url_mask,
                order_url_mask,
                is_active
            FROM trading_platforms
            WHERE is_active = 1
            ORDER BY name
        ''').fetchall()
        
        result = []
        for platform in platforms:
            result.append({
                'id': platform['id'],
                'name': platform['name'],
                'logo_url': platform['logo_url'],
                'buyer_url_mask': platform['buyer_url_mask'],
                'order_url_mask': platform['order_url_mask']
            })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка API trading platforms: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/trading-platforms', methods=['POST'])
def api_create_trading_platform():
    """API для создания новой торговой площадки"""
    try:
        data = request.get_json() or {}
        
        if not data or not data.get('name'):
            return jsonify({'error': 'Название площадки обязательно'}), 400
        
        conn = get_db_connection()
        
        # Создаем новую площадку
        cursor = conn.execute('''
            INSERT INTO trading_platforms (name, logo_url, buyer_url_mask, order_url_mask, is_active)
            VALUES (?, ?, ?, ?, 1)
        ''', (
            data['name'],
            data.get('logo_url', ''),
            data.get('buyer_url_mask', ''),
            data.get('order_url_mask', '')
        ))
        
        platform_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        logger.info(f"Создана новая торговая площадка: {data['name']} (ID: {platform_id})")
        return jsonify({'success': True, 'id': platform_id, 'message': 'Торговая площадка создана'})
        
    except Exception as e:
        logger.error(f"Ошибка API create trading platform: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/trading-platforms/<int:platform_id>', methods=['PUT'])
def api_update_trading_platform(platform_id):
    """API для обновления торговой площадки"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Нет данных для обновления'}), 400
        
        conn = get_db_connection()
        
        # Проверяем, существует ли площадка
        platform = conn.execute('SELECT id FROM trading_platforms WHERE id = ?', (platform_id,)).fetchone()
        if not platform:
            conn.close()
            return jsonify({'error': 'Торговая площадка не найдена'}), 404
        
        # Обновляем данные
        update_fields = []
        update_values = []
        
        if 'name' in data:
            update_fields.append('name = ?')
            update_values.append(data['name'])
        
        if 'logo_url' in data:
            update_fields.append('logo_url = ?')
            update_values.append(data['logo_url'])
        
        if 'buyer_page_mask' in data:
            update_fields.append('buyer_page_mask = ?')
            update_values.append(data['buyer_page_mask'])
        
        if 'order_page_mask' in data:
            update_fields.append('order_page_mask = ?')
            update_values.append(data['order_page_mask'])
        
        if update_fields:
            update_values.append(platform_id)
            query = f"UPDATE trading_platforms SET {', '.join(update_fields)} WHERE id = ?"
            
            conn.execute(query, update_values)
            conn.commit()
            
            logger.info(f"Обновлена торговая площадка {platform_id}: {', '.join(update_fields)}")
        
        conn.close()
        return jsonify({'success': True, 'message': 'Торговая площадка обновлена'})
        
    except Exception as e:
        logger.error(f"Ошибка API update trading platform: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/trading-platforms/<int:platform_id>', methods=['DELETE'])
def api_delete_trading_platform(platform_id):
    """API для удаления торговой площадки"""
    try:
        conn = get_db_connection()
        
        # Проверяем, существует ли площадка
        platform = conn.execute('SELECT name FROM trading_platforms WHERE id = ?', (platform_id,)).fetchone()
        if not platform:
            conn.close()
            return jsonify({'error': 'Торговая площадка не найдена'}), 404
        
        # Помечаем как неактивную вместо удаления
        conn.execute('UPDATE trading_platforms SET is_active = 0 WHERE id = ?', (platform_id,))
        conn.commit()
        conn.close()
        
        logger.info(f"Удалена торговая площадка: {platform['name']} (ID: {platform_id})")
        return jsonify({'success': True, 'message': 'Торговая площадка удалена'})
        
    except Exception as e:
        logger.error(f"Ошибка API delete trading platform: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/countries')
def api_countries():
    """API для получения списка дружественных стран"""
    try:
        conn = get_db_connection()
        
        # Получаем только дружественные страны
        countries = conn.execute('''
            SELECT id, name, code, flag_url 
            FROM countries 
            WHERE is_friendly = 1 
            ORDER BY name
        ''').fetchall()
        
        conn.close()
        
        countries_list = []
        for country in countries:
            countries_list.append({
                'id': country['id'],
                'name': country['name'],
                'code': country['code'],
                'flag_url': country['flag_url']
            })
        
        return jsonify(countries_list)
        
    except Exception as e:
        logger.error(f"Ошибка API countries: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/all-countries')
def api_all_countries():
    """API для получения всех стран"""
    try:
        conn = get_db_connection()
        
        countries = conn.execute('''
            SELECT id, name, code, flag_url, is_friendly 
            FROM countries 
            ORDER BY name
        ''').fetchall()
        
        conn.close()
        
        countries_list = []
        for country in countries:
            countries_list.append({
                'id': country['id'],
                'name': country['name'],
                'code': country['code'],
                'flag_url': country['flag_url'],
                'is_friendly': country['is_friendly']
            })
        
        return jsonify(countries_list)
        
    except Exception as e:
        logger.error(f"Ошибка API all countries: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/countries', methods=['POST'])
def api_create_country():
    """API для создания новой страны"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Нет данных для создания'}), 400
        
        conn = get_db_connection()
        
        conn.execute('''
            INSERT INTO countries (name, code, flag_url, is_friendly)
            VALUES (?, ?, ?, ?)
        ''', (
            data.get('name', ''),
            data.get('code', ''),
            data.get('flag_url', ''),
            data.get('is_friendly', 0)
        ))
        
        conn.commit()
        country_id = conn.lastrowid
        conn.close()
        
        logger.info(f"Создана новая страна: {data.get('name')} (ID: {country_id})")
        return jsonify({'success': True, 'id': country_id, 'message': 'Страна создана'})
        
    except Exception as e:
        logger.error(f"Ошибка API create country: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/countries/<int:country_id>', methods=['PUT'])
def api_update_country(country_id):
    """API для обновления страны"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Нет данных для обновления'}), 400
        
        conn = get_db_connection()
        
        # Проверяем, существует ли страна
        country = conn.execute('SELECT id FROM countries WHERE id = ?', (country_id,)).fetchone()
        if not country:
            conn.close()
            return jsonify({'error': 'Страна не найдена'}), 404
        
        # Обновляем данные
        update_fields = []
        update_values = []
        
        if 'name' in data:
            update_fields.append('name = ?')
            update_values.append(data['name'])
        
        if 'code' in data:
            update_fields.append('code = ?')
            update_values.append(data['code'])
        
        if 'flag_url' in data:
            update_fields.append('flag_url = ?')
            update_values.append(data['flag_url'])
        
        if 'is_friendly' in data:
            update_fields.append('is_friendly = ?')
            update_values.append(data['is_friendly'])
        
        if update_fields:
            update_values.append(country_id)
            query = f"UPDATE countries SET {', '.join(update_fields)} WHERE id = ?"
            
            conn.execute(query, update_values)
            conn.commit()
        
        conn.close()
        
        logger.info(f"Обновлена страна: {data.get('name')} (ID: {country_id})")
        return jsonify({'success': True, 'message': 'Страна обновлена'})
        
    except Exception as e:
        logger.error(f"Ошибка API update country: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/countries/<int:country_id>', methods=['DELETE'])
def api_delete_country(country_id):
    """API для удаления страны"""
    try:
        conn = get_db_connection()
        
        # Проверяем, существует ли страна
        country = conn.execute('SELECT name FROM countries WHERE id = ?', (country_id,)).fetchone()
        if not country:
            conn.close()
            return jsonify({'error': 'Страна не найдена'}), 404
        
        # Удаляем страну
        conn.execute('DELETE FROM countries WHERE id = ?', (country_id,))
        conn.commit()
        conn.close()
        
        logger.info(f"Удалена страна: {country['name']} (ID: {country_id})")
        return jsonify({'success': True, 'message': 'Страна удалена'})
        
    except Exception as e:
        logger.error(f"Ошибка API delete country: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/countries')
def countries():
    """Страница справочника стран"""
    return render_template('countries.html')

@app.route('/supplies')
def supplies():
    """Страница поставок"""
    return render_template('supplies.html')

@app.route('/dashboard')
def dashboard():
    """Страница дашборда"""
    return render_template('dashboard.html')

# ==================== API ENDPOINTS ДЛЯ ДАШБОРДА ====================

@app.route('/api/orders', methods=['GET'])
def api_orders():
    """Получить список всех заказов"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем наличие колонки is_statistical и добавляем, если её нет
        cursor.execute('PRAGMA table_info(orders)')
        columns_info = cursor.fetchall()
        column_names = [col[1] for col in columns_info] if columns_info else []
        
        if 'is_statistical' not in column_names:
            try:
                cursor.execute('ALTER TABLE orders ADD COLUMN is_statistical INTEGER DEFAULT 0')
                conn.commit()
                logger.debug("Добавлена колонка is_statistical в orders")
                
                # Устанавливаем is_statistical = 1 для заказа 36857
                cursor.execute('UPDATE orders SET is_statistical = 1 WHERE id = 36857 OR ucoin_order_id = ?', ('55555555',))
                conn.commit()
                logger.debug("Установлен is_statistical = 1 для заказа 36857")
            except Exception as e:
                logger.debug(f"Ошибка при добавлении is_statistical: {e}")
        
        # ОПТИМИЗИРОВАННЫЙ ЗАПРОС: используем LEFT JOIN с агрегацией вместо подзапроса для каждого заказа
        # Исключаем статистические записи из списка заказов
        # Вычисляем calculated_coin_value из суммы order_items, если coin_value пустой
        cursor.execute('''
            SELECT 
                o.id,
                o.contractor_id,
                c.login as contractor_name,
                c.avatar_url as contractor_avatar,
                o.item_number,
                o.quantity,
                o.discount,
                o.coin_value,
                COALESCE(
                    NULLIF(o.coin_value, 0),
                    COALESCE(oi_sum.total_price_sum, 0)
                ) as calculated_coin_value,
                o.delivery_cost,
                o.deadline,
                o.status,
                o.payment_status,
                o.owed_amount,
                o.payment_date,
                o.storage_period,
                o.created_at,
                o.tracking_number,
                o.delivery_address,
                o.notes,
                o.total_amount,
                o.ucoin_order_id,
                o.is_completed,
                o.has_problem,
                o.problem_description,
                o.linked_order_id,
                CASE WHEN s000.order_id IS NOT NULL THEN 1 ELSE 0 END as has_supply_000,
                CASE WHEN linked_orders.order_id IS NOT NULL THEN 1 ELSE 0 END as has_linked_orders,
                tp.logo_url as trading_platform_logo,
                tp.order_url_mask
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.id
            LEFT JOIN trading_platforms tp ON c.trading_platform_id = tp.id
            LEFT JOIN (
                SELECT order_id, COALESCE(SUM(total_price), 0) as total_price_sum
                FROM order_items
                GROUP BY order_id
            ) oi_sum ON o.id = oi_sum.order_id
            LEFT JOIN (
                SELECT DISTINCT oi.order_id
                FROM order_items oi 
                INNER JOIN supplies s ON oi.supply_id = s.ROWID 
                WHERE s.supply_number = '000' OR s.supply_number LIKE '000%'
            ) s000 ON o.id = s000.order_id
            LEFT JOIN (
                SELECT DISTINCT linked_order_id as order_id
                FROM orders
                WHERE linked_order_id IS NOT NULL
            ) linked_orders ON o.id = linked_orders.order_id
            WHERE (o.is_statistical = 0 OR o.is_statistical IS NULL)
            ORDER BY 
                o.status ASC,
                c.login ASC,
                o.item_number ASC
        ''')
        
        orders = cursor.fetchall()
        conn.close()
        
        result = []
        for order in orders:
            # Используем calculated_coin_value, если coin_value пустой или 0
            coin_value = float(order['calculated_coin_value']) if order['calculated_coin_value'] else (float(order['coin_value']) if order['coin_value'] else 0.0)
            
            result.append({
                'id': order['id'],
                'contractor_id': order['contractor_id'],
                'contractor_name': fix_encoding(order['contractor_name']) if order['contractor_name'] else '',
                'contractor_avatar': order['contractor_avatar'] or '',
                'item_number': order['item_number'] or '',
                'quantity': int(order['quantity']) if order['quantity'] else 0,
                'discount': order['discount'] or '',
                'coin_value': coin_value,
                'delivery_cost': float(order['delivery_cost']) if order['delivery_cost'] else 0.0,
                'deadline': order['deadline'] or '',
                'status': fix_encoding(order['status']) if order['status'] else '',
                'payment_status': fix_encoding(order['payment_status']) if order['payment_status'] else '',
                'owed_amount': order['owed_amount'] or 0,
                'payment_date': order['payment_date'] or '',
                'storage_period': order['storage_period'] or '',
                'created_at': order['created_at'],
                'tracking_number': order['tracking_number'] or '',
                'delivery_address': fix_encoding(order['delivery_address']) if order['delivery_address'] else '',
                'notes': fix_encoding(order['notes']) if order['notes'] else '',
                'ucoin_order_id': order['ucoin_order_id'] or '',
                'is_completed': bool(order['is_completed'] or 0),
                'has_problem': bool(order['has_problem'] or 0),
                'problem_description': fix_encoding(order['problem_description']) if order['problem_description'] else '',
                'has_supply_000': bool(order['has_supply_000'] or 0),
                'total_amount': float(order['total_amount']) if order['total_amount'] else 0.0,
                'linked_order_id': order['linked_order_id'] if order['linked_order_id'] else None,
                'has_linked_orders': bool(order['has_linked_orders'] or 0),
                'trading_platform_logo': order['trading_platform_logo'] or '/static/images/platforms/ucoin.png',
                'order_url_mask': order['order_url_mask'] or 'https://ru.ucoin.net/swap-mgr/?sid={ID}'
            })
        
        return jsonify(result)
        
    except Exception as e:
        import traceback
        logger.error(f"Ошибка API orders: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>', methods=['GET'])
def api_order_detail(order_id):
    """Получить заказ по ID"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT o.*, 
                   c.id as contractor_id,
                   c.login as contractor_name,
                   c.full_name as contractor_full_name,
                   c.avatar_url as contractor_avatar,
                   c.is_personal_meeting as contractor_is_personal_meeting,
                   tp.logo_url as trading_platform_logo
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.id
            LEFT JOIN trading_platforms tp ON c.trading_platform_id = tp.id
            WHERE o.id = ?
        ''', (order_id,))
        
        row = cursor.fetchone()
        if row:
            # Безопасное преобразование Row в dict
            if hasattr(row, 'keys'):
                order = {key: row[key] for key in row.keys()}
            else:
                order = dict(row)
            # Убедимся, что contractor_id присутствует
            if order.get('contractor_id') is None:
                # Если JOIN не сработал, попробуем получить contractor_id напрямую
                cursor.execute('SELECT contractor_id FROM orders WHERE id = ?', (order_id,))
                direct_row = cursor.fetchone()
                if direct_row:
                    # Безопасное извлечение значения из Row объекта
                    if hasattr(direct_row, 'keys'):
                        order['contractor_id'] = direct_row['contractor_id']
                    elif isinstance(direct_row, (list, tuple)) and len(direct_row) > 0:
                        order['contractor_id'] = direct_row[0]
                    else:
                        order['contractor_id'] = dict(direct_row).get('contractor_id')
            
            # Рассчитываем стоимость монет из суммы всех позиций заказа
            cursor.execute('''
                SELECT COALESCE(SUM(total_price), 0) as total_price_sum
                FROM order_items
                WHERE order_id = ?
            ''', (order_id,))
            items_sum = cursor.fetchone()
            calculated_coin_value = 0.0
            if items_sum:
                # Получаем значение из результата (может быть Row, dict или tuple)
                try:
                    # Если это Row объект (sqlite3.Row)
                    if hasattr(items_sum, 'keys'):
                        # Пробуем получить по имени колонки
                        calculated_coin_value = float(items_sum['total_price_sum'] if items_sum['total_price_sum'] is not None else 0)
                    # Если это dict
                    elif isinstance(items_sum, dict):
                        calculated_coin_value = float(items_sum.get('total_price_sum', 0) or 0)
                    # Если это tuple или list
                    elif isinstance(items_sum, (list, tuple)) and len(items_sum) > 0:
                        calculated_coin_value = float(items_sum[0] if items_sum[0] is not None else 0)
                    else:
                        # Последняя попытка - обращение по индексу
                        calculated_coin_value = float(items_sum[0] if len(items_sum) > 0 and items_sum[0] is not None else 0)
                    
                    logger.debug(f"calculated_coin_value для заказа {order_id}: {calculated_coin_value}")
                except Exception as e:
                    logger.error(f"Ошибка при получении calculated_coin_value: {e}", exc_info=True)
                    logger.debug(f"  items_sum тип: {type(items_sum)}, значение: {items_sum}")
                    calculated_coin_value = 0.0
            
            # Всегда используем рассчитанное значение, если оно больше 0, или берем из базы
            if calculated_coin_value > 0:
                order['coin_value'] = calculated_coin_value
            elif not order.get('coin_value') or order.get('coin_value') == 0:
                order['coin_value'] = calculated_coin_value if calculated_coin_value > 0 else 0
            
            # Рассчитываем итоговую сумму (стоимость монет + доставка, с учетом скидки если есть)
            coin_value = float(order.get('coin_value') or 0)
            delivery_cost = float(order.get('delivery_cost') or 0)
            discount = order.get('discount') or ''
            
            # Если есть скидка, применяем её
            discounted_coin_value = coin_value
            if discount and discount.strip():
                try:
                    discount_percent = float(discount.replace('%', '').strip())
                    discounted_coin_value = coin_value * (1 - discount_percent / 100)
                except:
                    pass
            
            calculated_total = discounted_coin_value + delivery_cost
            
            # Всегда используем рассчитанное значение, если оно больше 0, или берем из базы
            if calculated_total > 0:
                order['total_amount'] = calculated_total
            elif not order.get('total_amount'):
                order['total_amount'] = coin_value + delivery_cost
            
            # Убеждаемся, что has_problem возвращается как boolean
            if 'has_problem' in order:
                order['has_problem'] = bool(order['has_problem'] or 0)
            
            # Получаем данные о зарезервированных монетах (элементы без supply_id или с supply_number = '000')
            cursor.execute('''
                SELECT 
                    oi.quantity, oi.total_price
                FROM order_items oi
                LEFT JOIN supplies s ON oi.supply_id = s.ROWID
                WHERE oi.order_id = ? 
                  AND (oi.supply_id IS NULL OR s.supply_number = '000' OR s.supply_number IS NULL)
                LIMIT 1
            ''', (order_id,))
            
            reserved_row = cursor.fetchone()
            if reserved_row:
                if hasattr(reserved_row, 'keys'):
                    order['reserved_item'] = {
                        'quantity': reserved_row['quantity'] or 0,
                        'total_price': float(reserved_row['total_price']) if reserved_row['total_price'] else 0.0
                    }
                else:
                    order['reserved_item'] = {
                        'quantity': reserved_row[0] or 0,
                        'total_price': float(reserved_row[1]) if reserved_row[1] else 0.0
                    }
            else:
                order['reserved_item'] = None
            
            conn.close()
            return jsonify(order)
        else:
            conn.close()
            return jsonify({'error': 'Заказ не найден'}), 404
            
    except Exception as e:
        import traceback
        logger.error(f"Ошибка API order detail: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/linked', methods=['GET'])
def api_order_linked(order_id):
    """Получить все связанные заказы (заказы, которые ссылаются на этот, и заказ, на который ссылается этот)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        linked_orders = []
        
        # 1. Заказы, которые ссылаются на этот заказ (linked_order_id = order_id)
        cursor.execute('''
            SELECT id, item_number, contractor_id, total_amount, status, payment_status
            FROM orders
            WHERE linked_order_id = ?
        ''', (order_id,))
        
        pointing_to = cursor.fetchall()
        for row in pointing_to:
            if hasattr(row, 'keys'):
                linked_orders.append({key: row[key] for key in row.keys()})
            else:
                linked_orders.append({
                    'id': row[0],
                    'item_number': row[1],
                    'contractor_id': row[2],
                    'total_amount': row[3],
                    'status': row[4],
                    'payment_status': row[5]
                })
        
        # 2. Заказ, на который ссылается этот заказ
        cursor.execute('''
            SELECT id, item_number, contractor_id, total_amount, status, payment_status, linked_order_id
            FROM orders
            WHERE id = ?
        ''', (order_id,))
        
        current_order = cursor.fetchone()
        if current_order:
            if hasattr(current_order, 'keys'):
                current_linked_id = current_order['linked_order_id']
            else:
                current_linked_id = current_order[6] if len(current_order) > 6 else None
            
            if current_linked_id:
                cursor.execute('''
                    SELECT id, item_number, contractor_id, total_amount, status, payment_status
                    FROM orders
                    WHERE id = ?
                ''', (current_linked_id,))
                
                linked_order = cursor.fetchone()
                if linked_order:
                    if hasattr(linked_order, 'keys'):
                        linked_dict = {key: linked_order[key] for key in linked_order.keys()}
                    else:
                        linked_dict = {
                            'id': linked_order[0],
                            'item_number': linked_order[1],
                            'contractor_id': linked_order[2],
                            'total_amount': linked_order[3],
                            'status': linked_order[4],
                            'payment_status': linked_order[5]
                        }
                    # Проверяем, нет ли уже этого заказа в списке
                    if not any(o['id'] == linked_dict['id'] for o in linked_orders):
                        linked_orders.append(linked_dict)
        
        conn.close()
        return jsonify(linked_orders)
        
    except Exception as e:
        import traceback
        logger.error(f"Ошибка API order linked: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard/loans', methods=['GET'])
def api_dashboard_loans():
    """Статистика по займам"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Убеждаемся что таблица loan_payments существует
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS loan_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supply_id INTEGER NOT NULL,
                payment_amount REAL NOT NULL,
                payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
            )
        ''')
        
        # Сумма к погашению: сумма продаж из поставок с займами минус уже погашенные суммы
        # Учитываем ТОЛЬКО полностью оплаченные заказы (payment_status = 'Полностью')
        # ВАЖНО: Используем подзапросы для правильного подсчета сумм, чтобы избежать дублирования из-за JOIN'ов
        # Логика должна соответствовать api_loans_detail
        cursor.execute('''
            SELECT 
                s.ROWID,
                s.loan_amount,
                COALESCE((
                    SELECT SUM(oi.total_price)
                    FROM order_items oi
                    LEFT JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = s.ROWID 
                      AND o.payment_status = 'Полностью'
                ), 0) as sold_amount,
                COALESCE((
                    SELECT SUM(lp.payment_amount)
                    FROM loan_payments lp
                    WHERE lp.supply_id = s.ROWID
                ), 0) as paid_amount
            FROM supplies s
            WHERE s.is_loan = 1 AND s.loan_amount > 0
        ''')
        
        loans = cursor.fetchall()
        
        active_count = 0
        total_amount = 0.0
        total_paid = 0.0  # Общая сумма уже погашенных займов
        
        for loan in loans:
            supply_id = loan[0]
            loan_amount = float(loan[1]) if loan[1] else 0.0
            sold_amount = float(loan[2]) if loan[2] else 0.0  # Сумма продаж из оплаченных заказов по этой поставке
            paid_amount = float(loan[3]) if loan[3] else 0.0  # Уже погашенное
            
            # Остаток по займу (полная сумма займа минус погашенное)
            remaining_loan = max(0.0, loan_amount - paid_amount)
            
            # Сумма к погашению (сумма продаж минус погашенное)
            # ВАЖНО: Погашение происходит ТОЛЬКО от продаж. Если продаж нет - погашать нечего
            # Если продаж еще нет (sold_amount = 0), то сумма к погашению = 0
            # Логика должна соответствовать api_loans_detail
            to_pay = max(0.0, sold_amount - paid_amount)
            
            # Суммируем все погашенные суммы
            total_paid += paid_amount
            
            # Считаем активным займ, если есть что погашать (to_pay > 0)
            # Это соответствует логике в модальном окне
            if to_pay > 0:
                active_count += 1
                # Общая сумма к погашению (верхняя строка) - все поставки с займами
                total_amount += to_pay
        
        conn.close()
        
        return jsonify({
            'active_count': active_count,
            'total_amount': total_amount,
            'transferred_amount': total_paid,  # Переименовано: теперь это сумма уже погашенных займов
            'pending_amount': 0.0  # Больше не используется, оставляем для совместимости
        })
    except Exception as e:
        logger.error(f"Ошибка в api_dashboard_loans: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/loans/detail', methods=['GET'])
def api_loans_detail():
    """Детальная информация по всем займам для модального окна"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Убеждаемся что таблица loan_payments существует
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS loan_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supply_id INTEGER NOT NULL,
                payment_amount REAL NOT NULL,
                payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
            )
        ''')
        
        # Получаем детальную информацию по каждой поставке с займом
        # Учитываем ТОЛЬКО полностью оплаченные заказы (как в api_dashboard_loans)
        # ВАЖНО: Используем подзапросы для правильного подсчета сумм, чтобы избежать дублирования из-за JOIN'ов
        cursor.execute('''
            SELECT 
                s.ROWID as supply_id,
                s.supply_number,
                s.loan_amount,
                s.purchase_date,
                COALESCE((
                    SELECT SUM(oi.total_price)
                    FROM order_items oi
                    LEFT JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = s.ROWID 
                      AND o.payment_status = 'Полностью'
                ), 0) as sold_amount,
                COALESCE((
                    SELECT SUM(lp.payment_amount)
                    FROM loan_payments lp
                    WHERE lp.supply_id = s.ROWID
                ), 0) as paid_amount
            FROM supplies s
            WHERE s.is_loan = 1 AND s.loan_amount > 0
            ORDER BY s.purchase_date ASC, s.ROWID ASC
        ''')
        
        loans = cursor.fetchall()
        
        result = []
        total_sold = 0.0
        total_remaining_loan = 0.0
        total_to_pay = 0.0
        
        for loan in loans:
            supply_id = loan[0]
            supply_number = loan[1] or f'ROWID {supply_id}'
            loan_amount = float(loan[2]) if loan[2] else 0.0
            purchase_date = loan[3] or ''
            sold_amount = float(loan[4]) if loan[4] else 0.0
            paid_amount = float(loan[5]) if loan[5] else 0.0
            
            # Остаток по займу (полная сумма займа минус погашенное)
            remaining_loan = max(0.0, loan_amount - paid_amount)
            
            # Сумма к погашению (сумма продаж минус погашенное)
            # ВАЖНО: Погашение происходит ТОЛЬКО от продаж. Если продаж нет - погашать нечего
            # Если продаж еще нет (sold_amount = 0), то сумма к погашению = 0
            to_pay = max(0.0, sold_amount - paid_amount)
            
            # Показываем ВСЕ активные займы (is_loan = 1), независимо от остатка
            # Это нужно для полного контроля над всеми займами
            # Если займ полностью погашен, но is_loan = 1, все равно показываем (возможно, нужно сбросить флаг)
            result.append({
                'supply_id': supply_id,
                'supply_number': supply_number,
                'loan_amount': loan_amount,
                'purchase_date': purchase_date,
                'sold_amount': sold_amount,
                'paid_amount': paid_amount,
                'remaining_loan': remaining_loan,
                'to_pay': to_pay
            })
            
            total_sold += sold_amount
            total_remaining_loan += remaining_loan
            total_to_pay += to_pay
        
        conn.close()
        
        return jsonify({
            'loans': result,
            'summary': {
                'total_sold': total_sold,
                'total_remaining_loan': total_remaining_loan,
                'total_to_pay': total_to_pay
            }
        })
    except Exception as e:
        logger.error(f"Ошибка в api_loans_detail: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/loans/repay/plan', methods=['POST'])
def api_repay_loans_plan():
    """Получить план погашения займов без фактического списания"""
    try:
        data = request.get_json()
        payment_amount = float(data.get('payment_amount', 0))
        
        if payment_amount <= 0:
            return jsonify({'error': 'Сумма должна быть больше нуля'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все активные займы с расчетом задолженности (to_pay)
        cursor.execute('''
            SELECT 
                s.ROWID,
                s.supply_number,
                s.loan_amount,
                s.purchase_date,
                COALESCE((
                    SELECT SUM(oi.total_price)
                    FROM order_items oi
                    LEFT JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = s.ROWID 
                      AND o.payment_status = 'Полностью'
                ), 0) as sold_amount,
                COALESCE((
                    SELECT SUM(lp.payment_amount)
                    FROM loan_payments lp
                    WHERE lp.supply_id = s.ROWID
                ), 0) as paid_amount
            FROM supplies s
            WHERE s.is_loan = 1 AND s.loan_amount > 0
            ORDER BY 
                CASE WHEN s.purchase_date IS NULL OR s.purchase_date = '' THEN 1 ELSE 0 END,
                s.purchase_date ASC,
                s.ROWID ASC
        ''')
        
        loans = cursor.fetchall()
        conn.close()
        
        if not loans:
            return jsonify({'error': 'Нет активных займов для погашения'}), 400
        
        remaining_payment = payment_amount
        plan = []
        
        # Рассчитываем план погашения
        for loan in loans:
            supply_id = loan[0]
            supply_number = loan[1] or f'ROWID {supply_id}'
            loan_amount = float(loan[2]) if loan[2] else 0.0
            purchase_date = loan[3] or 'нет даты'
            sold_amount = float(loan[4]) if loan[4] else 0.0
            already_paid = float(loan[5]) if loan[5] else 0.0
            
            # Задолженность = сумма продаж минус уже погашенное
            # ВАЖНО: Погашение происходит ТОЛЬКО от продаж. Если продаж нет - погашать нечего
            to_pay = max(0.0, sold_amount - already_paid)
            
            if to_pay <= 0:
                continue  # Нет задолженности по этому займу
            
            # Гасим полностью задолженность по этой поставке (или сколько осталось от вносимой суммы)
            payment_for_this_loan = min(remaining_payment, to_pay)
            
            if payment_for_this_loan > 0:
                remaining_loan_after = max(0.0, loan_amount - (already_paid + payment_for_this_loan))
                remaining_to_pay_after = max(0.0, to_pay - payment_for_this_loan)
                will_close = (remaining_loan_after <= 0) and (payment_for_this_loan >= to_pay)
                
                plan.append({
                    'supply_id': supply_id,
                    'supply_number': supply_number,
                    'purchase_date': purchase_date,
                    'loan_amount': loan_amount,
                    'sold_amount': sold_amount,
                    'already_paid': already_paid,
                    'to_pay_before': to_pay,
                    'payment': payment_for_this_loan,
                    'remaining_loan_after': remaining_loan_after,
                    'remaining_to_pay_after': remaining_to_pay_after,
                    'will_close': will_close
                })
                
                remaining_payment -= payment_for_this_loan
        
        total_distributed = payment_amount - remaining_payment
        
        return jsonify({
            'success': True,
            'payment_amount': payment_amount,
            'plan': plan,
            'distributed': total_distributed,
            'remaining': remaining_payment
        })
    except Exception as e:
        return jsonify({'error': f'Ошибка при расчете плана: {str(e)}'}), 500

@app.route('/api/loans/repay', methods=['POST'])
def api_repay_loans():
    """Погашение займов - распределение суммы от старого к новому"""
    try:
        data = request.get_json()
        payment_amount = float(data.get('payment_amount', 0))
        
        if payment_amount <= 0:
            return jsonify({'error': 'Сумма должна быть больше нуля'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем существует ли таблица loan_payments, если нет - создаем
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS loan_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supply_id INTEGER NOT NULL,
                payment_amount REAL NOT NULL,
                payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
            )
        ''')
        
        # Создаем таблицу для логирования всех операций с займами (для бухгалтерии)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS loan_operations_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                operation_type TEXT NOT NULL,
                total_payment_amount REAL NOT NULL,
                supply_id INTEGER,
                payment_amount REAL,
                loan_amount_before REAL,
                loan_amount_after REAL,
                is_loan_before INTEGER,
                is_loan_after INTEGER,
                operation_details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
            )
        ''')
        
        # Получаем список займов для логирования порядка
        cursor.execute('''
            SELECT 
                s.ROWID,
                s.supply_number,
                s.purchase_date,
                s.loan_amount,
                COALESCE((
                    SELECT SUM(oi.total_price)
                    FROM order_items oi
                    LEFT JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = s.ROWID 
                      AND o.payment_status = 'Полностью'
                ), 0) as sold_amount,
                COALESCE((
                    SELECT SUM(lp.payment_amount)
                    FROM loan_payments lp
                    WHERE lp.supply_id = s.ROWID
                ), 0) as paid_amount
            FROM supplies s
            WHERE s.is_loan = 1 AND s.loan_amount > 0
            ORDER BY 
                CASE WHEN s.purchase_date IS NULL OR s.purchase_date = '' THEN 1 ELSE 0 END,
                s.purchase_date ASC,
                s.ROWID ASC
        ''')
        
        loans_for_log = cursor.fetchall()
        loans_order = []
        for loan in loans_for_log:
            supply_id = loan[0]
            supply_number = loan[1] or f'ROWID {supply_id}'
            purchase_date = loan[2] or 'нет даты'
            sold_amount = float(loan[4]) if loan[4] else 0.0
            paid_amount = float(loan[5]) if loan[5] else 0.0
            to_pay = max(0.0, sold_amount - paid_amount) if sold_amount > 0 else max(0.0, float(loan[3]) - paid_amount)
            if to_pay > 0:
                loans_order.append(f"{supply_number}({purchase_date}, to_pay={to_pay:.2f}Р)")
        
        loans_order_str = " → ".join(loans_order) if loans_order else "нет займов с задолженностью"
        
        # Логируем начало операции погашения с порядком займов
        cursor.execute('''
            INSERT INTO loan_operations_log (operation_type, total_payment_amount, operation_details)
            VALUES (?, ?, ?)
        ''', ('repay_start', payment_amount, f'Начало погашения займов на сумму {payment_amount} Р. Порядок: {loans_order_str}'))
        
        # Получаем все активные займы с расчетом задолженности (to_pay)
        # Сортируем по дате покупки поставки (purchase_date) - старые → новые
        # ВАЖНО: Используем purchase_date, а не created_at, так как created_at может быть NULL
        # ВАЖНО: Гасим не остаток по займу, а задолженность (sold_amount - paid_amount)
        cursor.execute('''
            SELECT 
                s.ROWID,
                s.loan_amount,
                s.purchase_date,
                COALESCE((
                    SELECT SUM(oi.total_price)
                    FROM order_items oi
                    LEFT JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = s.ROWID 
                      AND o.payment_status = 'Полностью'
                ), 0) as sold_amount,
                COALESCE((
                    SELECT SUM(lp.payment_amount)
                    FROM loan_payments lp
                    WHERE lp.supply_id = s.ROWID
                ), 0) as paid_amount
            FROM supplies s
            WHERE s.is_loan = 1 AND s.loan_amount > 0
            ORDER BY 
                CASE WHEN s.purchase_date IS NULL OR s.purchase_date = '' THEN 1 ELSE 0 END,
                s.purchase_date ASC,
                s.ROWID ASC
        ''')
        
        loans = cursor.fetchall()
        
        if not loans:
            conn.close()
            return jsonify({'error': 'Нет активных займов для погашения'}), 400
        
        remaining_payment = payment_amount
        payments_made = []
        
        # Распределяем сумму от старого к новому займу
        # ВАЖНО: Гасим полностью задолженность (to_pay) по каждой поставке, начиная с самой старой
        for loan in loans:
            supply_id = loan[0]
            loan_amount = float(loan[1]) if loan[1] else 0.0
            sold_amount = float(loan[3]) if loan[3] else 0.0
            already_paid = float(loan[4]) if loan[4] else 0.0
            
            # Задолженность = сумма продаж минус уже погашенное
            # ВАЖНО: Погашение происходит ТОЛЬКО от продаж. Если продаж нет - погашать нечего
            to_pay = max(0.0, sold_amount - already_paid)
            
            if to_pay <= 0:
                continue  # Нет задолженности по этому займу
            
            # Гасим полностью задолженность по этой поставке (или сколько осталось от вносимой суммы)
            payment_for_this_loan = min(remaining_payment, to_pay)
            
            if payment_for_this_loan > 0:
                # Получаем текущий статус поставки для логирования
                cursor.execute('''
                    SELECT is_loan, loan_amount FROM supplies WHERE ROWID = ?
                ''', (supply_id,))
                supply_status = cursor.fetchone()
                is_loan_before = supply_status[0] if supply_status else 0
                loan_amount_before = float(supply_status[1]) if supply_status and supply_status[1] else 0.0
                
                # Рассчитываем остатки после погашения
                remaining_loan_after = max(0.0, loan_amount - (already_paid + payment_for_this_loan))
                remaining_to_pay_after = max(0.0, to_pay - payment_for_this_loan)
                
                # Записываем погашение в историю
                cursor.execute('''
                    INSERT INTO loan_payments (supply_id, payment_amount, payment_date)
                    VALUES (?, ?, CURRENT_TIMESTAMP)
                ''', (supply_id, payment_for_this_loan))
                payment_id = cursor.lastrowid
                
                # Логируем каждое погашение
                cursor.execute('''
                    INSERT INTO loan_operations_log (
                        operation_type, total_payment_amount, supply_id, payment_amount,
                        loan_amount_before, loan_amount_after, is_loan_before, is_loan_after,
                        operation_details
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    'payment', payment_amount, supply_id, payment_for_this_loan,
                    loan_amount_before, loan_amount_before, is_loan_before, is_loan_before,
                    f'Погашение задолженности {payment_for_this_loan} Р по поставке {supply_id}. Задолженность до: {to_pay} Р, после: {remaining_to_pay_after} Р. Погашено всего: {already_paid + payment_for_this_loan} Р'
                ))
                
                payments_made.append({
                    'supply_id': supply_id,
                    'loan_amount': loan_amount,
                    'sold_amount': sold_amount,
                    'already_paid': already_paid,
                    'to_pay_before': to_pay,
                    'payment': payment_for_this_loan,
                    'remaining_loan_after': remaining_loan_after,
                    'remaining_to_pay_after': remaining_to_pay_after
                })
                
                remaining_payment -= payment_for_this_loan
                
                # Проверяем, полностью ли погашена задолженность
                # Если задолженность полностью погашена, проверяем, нужно ли закрыть займ
                if payment_for_this_loan >= to_pay:
                    # Задолженность полностью погашена
                    # Проверяем, полностью ли погашен займ (остаток по займу = 0)
                    if remaining_loan_after <= 0:
                        # Займ полностью погашен - снимаем флаг is_loan
                        # ВАЖНО: НЕ удаляем историю погашений - она должна сохраняться для аудита
                        cursor.execute('''
                            UPDATE supplies SET is_loan = 0
                            WHERE ROWID = ?
                        ''', (supply_id,))
                        
                        # Логируем закрытие займа
                        cursor.execute('''
                            INSERT INTO loan_operations_log (
                                operation_type, total_payment_amount, supply_id, payment_amount,
                                loan_amount_before, loan_amount_after, is_loan_before, is_loan_after,
                                operation_details
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ''', (
                            'loan_closed', payment_amount, supply_id, payment_for_this_loan,
                            loan_amount_before, loan_amount_before, 1, 0,
                            f'Займ полностью погашен. Сумма займа: {loan_amount_before} Р, погашено всего: {already_paid + payment_for_this_loan} Р'
                        ))
            
            if remaining_payment <= 0:
                break  # Вся сумма распределена
        
        # Логируем завершение операции
        cursor.execute('''
            INSERT INTO loan_operations_log (operation_type, total_payment_amount, operation_details)
            VALUES (?, ?, ?)
        ''', ('repay_end', payment_amount, f'Завершение погашения. Распределено: {payment_amount - remaining_payment} Р, остаток: {remaining_payment} Р, закрыто займов: {len([p for p in payments_made if p.get("remaining_to_pay_after", 1) <= 0])}'))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'total_payment': payment_amount,
            'distributed': payment_amount - remaining_payment,
            'remaining': remaining_payment,
            'payments_made': payments_made,
            'loans_closed': len([p for p in payments_made if p.get('remaining_to_pay_after', 1) <= 0])
        })
        
    except Exception as e:
        logger.error(f"Ошибка API repay loans: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard/commissions', methods=['GET'])
def api_dashboard_commissions():
    """Статистика по комиссиям"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 1. Считаем общую выручку (сумма total_price) и сумму к выплате комиссионерам
        # Для каждой поставки: выручка * (100 - commission_percent) / 100 = сумма к выплате
        # Учитываем только оплаченные заказы (как в api_commissions_detail)
        cursor.execute('''
            SELECT 
                COALESCE(SUM(oi.total_price), 0) as total_revenue,
                COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0) as total_to_pay_commissioners
            FROM order_items oi
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            INNER JOIN orders o ON oi.order_id = o.id
            WHERE s.is_commission = 1 AND s.commission_percent > 0 AND o.payment_status = 'Полностью'
        ''')
        
        revenue_result = cursor.fetchone()
        total_revenue = float(revenue_result[0]) if revenue_result and revenue_result[0] else 0.0
        total_to_pay_commissioners = float(revenue_result[1]) if revenue_result and len(revenue_result) > 1 and revenue_result[1] else 0.0
        
        logger.debug(f"api_dashboard_commissions: total_revenue={total_revenue:,.2f}, total_to_pay_commissioners={total_to_pay_commissioners:,.2f}")
        
        # 2. Считаем сумму выплат из supplier_payments для комиссионеров
        # Получаем список всех комиссионеров (supplier_id для комиссионных поставок)
        cursor.execute('''
            SELECT DISTINCT supplier_id
            FROM supplies
            WHERE is_commission = 1
        ''')
        commission_supplier_ids = [row[0] for row in cursor.fetchall() if row[0]]
        
        # Проверяем существование таблицы supplier_payments
        cursor.execute('''
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='supplier_payments'
        ''')
        table_exists = cursor.fetchone()
        
        if table_exists and commission_supplier_ids:
            # Считаем выплаты для всех комиссионеров (как в модальном окне)
            placeholders = ','.join(['?'] * len(commission_supplier_ids))
            cursor.execute(f'''
                SELECT 
                    COALESCE(SUM(sum_payment), 0) as total_paid
                FROM supplier_payments
                WHERE supplier_id IN ({placeholders})
            ''', commission_supplier_ids)
            total_paid_result = cursor.fetchone()
            total_paid = float(total_paid_result[0]) if total_paid_result and total_paid_result[0] else 0.0
        else:
            total_paid = 0.0
        
        # 3. К выплате = сумма к выплате комиссионерам минус выплаченное
        # НЕ обнуляем отрицательные значения - это важная информация о переплате
        total_amount = total_to_pay_commissioners - total_paid
        # Если переплата, показываем 0, но логируем для отладки
        if total_amount < 0:
            logger.warning(f"api_dashboard_commissions: ПЕРЕПЛАТА! К выплате={total_to_pay_commissioners:,.2f}, Выплачено={total_paid:,.2f}, Разница={total_amount:,.2f}")
            total_amount = 0.0
        
        # 4. Считаем активные комиссионные поставки
        cursor.execute('''
            SELECT COUNT(*) as active_count
            FROM supplies
            WHERE is_commission = 1
        ''')
        active_count_result = cursor.fetchone()
        active_count = active_count_result[0] if active_count_result else 0
        
        # 5. Средний процент комиссии
        cursor.execute('''
            SELECT COALESCE(AVG(commission_percent), 0) as avg_percentage
            FROM supplies
            WHERE is_commission = 1 AND commission_percent IS NOT NULL AND commission_percent > 0
        ''')
        avg_percent_result = cursor.fetchone()
        avg_percent = round(float(avg_percent_result[0]) if avg_percent_result and avg_percent_result[0] else 0.0, 1)
        
        # 6. Выплачено сегодня
        if table_exists and commission_supplier_ids:
            # Считаем выплаты за сегодня для всех комиссионеров (как в модальном окне)
            placeholders = ','.join(['?'] * len(commission_supplier_ids))
            cursor.execute(f'''
                SELECT 
                    COALESCE(SUM(sum_payment), 0) as paid_today
                FROM supplier_payments
                WHERE supplier_id IN ({placeholders})
                AND DATE(date_payment) = DATE('now')
            ''', commission_supplier_ids)
            paid_today_result = cursor.fetchone()
            paid_today = float(paid_today_result[0]) if paid_today_result and paid_today_result[0] else 0.0
        else:
            paid_today = 0.0
        
        conn.close()
        
        return jsonify({
            'active_count': active_count,
            'total_amount': total_amount,
            'avg_percentage': avg_percent,
            'paid_today': paid_today
        })
    except Exception as e:
        logger.error(f"Ошибка в api_dashboard_commissions: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/commissions/pay', methods=['POST'])
def api_commissions_pay():
    """Выплата комиссий - распределение суммы по поставкам конкретного комиссионера, начиная с самой старой"""
    try:
        data = request.get_json()
        payment_amount = float(data.get('payment_amount', 0))
        contractor_id = data.get('contractor_id')
        
        if payment_amount <= 0:
            return jsonify({'error': 'Сумма должна быть больше нуля'}), 400
        
        if not contractor_id:
            return jsonify({'error': 'Не указан комиссионер для выплаты'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # ВАЛИДАЦИЯ 1: Проверяем существование контрагента
        cursor.execute('SELECT ROWID, login, full_name FROM contractors WHERE ROWID = ?', (contractor_id,))
        contractor = cursor.fetchone()
        if not contractor:
            conn.close()
            return jsonify({
                'error': f'Контрагент с ID {contractor_id} не найден в базе данных',
                'contractor_id': contractor_id
            }), 404
        
        # Получаем имя контрагента для сообщений об ошибках
        if hasattr(contractor, 'keys'):
            contractor_name = contractor['login'] or contractor['full_name'] or f'ID {contractor_id}'
        else:
            contractor_name = contractor[1] or contractor[2] if len(contractor) > 2 else f'ID {contractor_id}'
        
        # Проверяем существует ли таблица supplier_payments, если нет - создаем
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS supplier_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supplier_id INTEGER NOT NULL,
                date_payment TEXT DEFAULT CURRENT_TIMESTAMP,
                sum_payment REAL NOT NULL,
                comment TEXT,
                related_supplies TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supplier_id) REFERENCES contractors(ROWID)
            )
        ''')
        
        # Получаем все комиссионные поставки конкретного комиссионера, отсортированные по дате покупки (старые → новые)
        # Для каждой поставки считаем сумму к выплате и уже выплаченное
        # Учитываем только оплаченные заказы
        cursor.execute('''
            SELECT 
                s.ROWID as supply_id,
                s.supplier_id,
                s.purchase_date,
                s.supply_number,
                s.commission_percent,
                COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0) as to_pay_commissioner
            FROM supplies s
            LEFT JOIN order_items oi ON oi.supply_id = s.ROWID
            LEFT JOIN orders o ON oi.order_id = o.id AND o.payment_status = 'Полностью'
            WHERE s.supplier_id = ? AND s.is_commission = 1 AND s.commission_percent > 0
            GROUP BY s.ROWID, s.supplier_id, s.purchase_date, s.supply_number, s.commission_percent
            HAVING COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0) > 0
            ORDER BY COALESCE(s.purchase_date, s.created_at) ASC, s.ROWID ASC
        ''', (contractor_id,))
        
        supplies = cursor.fetchall()
        
        # ВАЛИДАЦИЯ 2: Проверяем, что контрагент является комиссионером (имеет комиссионные поставки)
        if not supplies:
            conn.close()
            return jsonify({
                'error': f'Контрагент "{contractor_name}" не является комиссионером или у него нет комиссионных поставок с оплаченными заказами',
                'contractor_id': contractor_id,
                'contractor_name': contractor_name,
                'hint': 'Убедитесь, что у контрагента есть комиссионные поставки с оплаченными заказами'
            }), 400
        
        # Считаем уже выплаченное для этого комиссионера
        cursor.execute('''
            SELECT COALESCE(SUM(sum_payment), 0)
            FROM supplier_payments
            WHERE supplier_id = ?
        ''', (contractor_id,))
        total_paid_result = cursor.fetchone()
        total_paid = float(total_paid_result[0]) if total_paid_result and total_paid_result[0] else 0.0
        
        # Считаем общую сумму к выплате для этого комиссионера
        total_to_pay = sum(float(supply[5]) if len(supply) > 5 and supply[5] else 0.0 for supply in supplies)
        
        # ВАЛИДАЦИЯ 3: Проверка на переплату (сумма выплаты не должна превышать сумму к выплате)
        remaining_to_pay = total_to_pay - total_paid
        if payment_amount > remaining_to_pay:
            conn.close()
            return jsonify({
                'error': f'Сумма выплаты ({payment_amount:,.2f} руб.) превышает остаток к выплате ({remaining_to_pay:,.2f} руб.)',
                'contractor_id': contractor_id,
                'contractor_name': contractor_name,
                'payment_amount': payment_amount,
                'total_to_pay': total_to_pay,
                'total_paid': total_paid,
                'remaining_to_pay': remaining_to_pay,
                'hint': f'Максимальная сумма выплаты для "{contractor_name}": {remaining_to_pay:,.2f} руб.'
            }), 400
        
        # Распределяем выплаты пропорционально по поставкам, начиная с самой старой
        remaining_payment = payment_amount
        supplies_paid = []
        
        # Распределяем сумму по поставкам комиссионера, начиная с самой старой
        for supply in supplies:
            if hasattr(supply, 'keys'):
                supply_id = supply['supply_id']
                supplier_id = supply['supplier_id']
                supply_number = supply['supply_number'] or ''
                to_pay_commissioner = float(supply['to_pay_commissioner']) if supply['to_pay_commissioner'] else 0.0
            else:
                supply_id = supply[0]
                supplier_id = supply[1]
                supply_number = supply[3] or ''
                to_pay_commissioner = float(supply[5]) if len(supply) > 5 and supply[5] else 0.0
            
            # Считаем уже выплаченное для этой поставки (пропорционально общим выплатам)
            # Если общая сумма к выплате > 0, распределяем выплаты пропорционально
            supply_paid = 0.0
            if total_to_pay > 0:
                supply_paid = (to_pay_commissioner / total_to_pay) * total_paid
            
            remaining_to_pay = to_pay_commissioner - supply_paid
            
            if remaining_to_pay <= 0:
                continue  # Эта поставка уже полностью выплачена
            
            # Определяем сколько выплачиваем для этой поставки
            payment_for_this_supply = min(remaining_payment, remaining_to_pay)
            
            if payment_for_this_supply > 0:
                # Записываем выплату в supplier_payments
                cursor.execute('''
                    INSERT INTO supplier_payments (supplier_id, sum_payment, date_payment, related_supplies, comment)
                    VALUES (?, ?, CURRENT_TIMESTAMP, ?, ?)
                ''', (supplier_id, payment_for_this_supply, supply_number, f'Выплата комиссии по поставке {supply_number}'))
                
                supplies_paid.append({
                    'supply_id': supply_id,
                    'supply_number': supply_number,
                    'to_pay': to_pay_commissioner,
                    'already_paid': supply_paid,
                    'payment': payment_for_this_supply,
                    'remaining_after': remaining_to_pay - payment_for_this_supply
                })
                
                remaining_payment -= payment_for_this_supply
            
            if remaining_payment <= 0:
                break  # Вся сумма распределена
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'total_payment': payment_amount,
            'distributed': payment_amount - remaining_payment,
            'remaining': remaining_payment,
            'supplies_paid': supplies_paid
        })
        
    except ValueError as e:
        # Ошибка преобразования типов (например, неверный формат суммы)
        logger.error(f"Ошибка валидации API pay commissions: {e}", exc_info=True)
        return jsonify({
            'error': 'Неверный формат данных',
            'details': str(e),
            'hint': 'Проверьте, что сумма выплаты указана в правильном формате (число)'
        }), 400
    except Exception as e:
        logger.error(f"Ошибка API pay commissions: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({
            'error': 'Внутренняя ошибка сервера при обработке выплаты комиссии',
            'details': str(e),
            'hint': 'Обратитесь к администратору системы. Детали ошибки записаны в лог сервера.'
        }), 500

@app.route('/api/commissions/detail', methods=['GET'])
def api_commissions_detail():
    """Детальная информация по комиссиям для модального окна выплат"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем список комиссионеров с их задолженностями
        # Комиссионер = контрагент, который является supplier_id для комиссионных поставок
        # Сначала получаем всех комиссионеров (контрагентов с комиссионными поставками)
        cursor.execute('''
            SELECT DISTINCT c.ROWID, c.login, c.full_name
            FROM contractors c
            INNER JOIN supplies s ON s.supplier_id = c.ROWID
            WHERE s.is_commission = 1
        ''')
        
        contractors = cursor.fetchall()
        
        # Проверяем существование таблицы supplier_payments один раз
        cursor.execute('''
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='supplier_payments'
        ''')
        table_exists = cursor.fetchone()
        
        commissions = []
        total_commission = 0.0
        total_paid = 0.0
        total_to_pay = 0.0
        
        # Для каждого комиссионера считаем накопленную комиссию и выплаченное
        for row in contractors:
            # Обрабатываем как Row объект или tuple
            try:
                if hasattr(row, 'keys'):
                    # sqlite3.Row использует имена колонок из SELECT, проверяем что есть
                    contractor_id = row[0]  # Первый элемент - ROWID
                    login_val = row[1] if len(row) > 1 else None  # Второй - login
                    full_name_val = row[2] if len(row) > 2 else None  # Третий - full_name
                    contractor_name = (login_val if login_val else None) or (full_name_val if full_name_val else None) or 'Без имени'
                else:
                    contractor_id = row[0]
                    login_val = row[1] if len(row) > 1 and row[1] else None
                    full_name_val = row[2] if len(row) > 2 and row[2] else None
                    contractor_name = (login_val if login_val else None) or (full_name_val if full_name_val else None) or 'Без имени'
            except Exception as e:
                logger.error(f"Ошибка обработки строки комиссионера: {e}, row={row}, type={type(row)}", exc_info=True)
                # Пробуем просто по индексу
                try:
                    contractor_id = row[0]
                    contractor_name = (row[1] if len(row) > 1 and row[1] else None) or (row[2] if len(row) > 2 and row[2] else None) or 'Без имени'
                except:
                    continue
            
            # Получаем все комиссионные поставки этого комиссионера
            cursor.execute('''
                SELECT s.ROWID, s.supply_number, s.commission_percent, s.purchase_date
                FROM supplies s
                WHERE s.supplier_id = ? AND s.is_commission = 1 AND s.commission_percent > 0
                ORDER BY s.purchase_date DESC
            ''', (contractor_id,))
            supplies_list = cursor.fetchall()
            
            # Считаем общую сумму к выплате и выручку
            # Учитываем только оплаченные заказы
            cursor.execute('''
                SELECT COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0) as to_pay_commissioner,
                       COALESCE(SUM(oi.total_price), 0) as total_revenue
                FROM order_items oi
                INNER JOIN supplies s ON oi.supply_id = s.ROWID
                INNER JOIN orders o ON oi.order_id = o.id
                WHERE s.supplier_id = ? AND s.is_commission = 1 AND s.commission_percent > 0 AND o.payment_status = 'Полностью'
            ''', (contractor_id,))
            commission_result = cursor.fetchone()
            to_pay_commissioner = float(commission_result[0]) if commission_result and commission_result[0] else 0.0
            total_revenue = float(commission_result[1]) if commission_result and len(commission_result) > 1 and commission_result[1] else 0.0
            
            # Сумма всех выплат из supplier_payments для этого комиссионера
            if table_exists:
                cursor.execute('''
                    SELECT COALESCE(SUM(sum_payment), 0)
                    FROM supplier_payments
                    WHERE supplier_id = ?
                ''', (contractor_id,))
                paid_result = cursor.fetchone()
                paid = float(paid_result[0]) if paid_result and paid_result[0] else 0.0
            else:
                paid = 0.0
            
            to_pay = to_pay_commissioner - paid
            if to_pay < 0:
                to_pay = 0.0
            
            # Детали по поставкам для tooltip
            supplies_details = []
            for supply_row in supplies_list:
                supply_id = supply_row[0]
                supply_number = supply_row[1] or f"ID {supply_id}"
                commission_percent = supply_row[2] or 0
                
                # Выручка и сумма к выплате по этой поставке
                # Учитываем только оплаченные заказы
                cursor.execute('''
                    SELECT 
                        COALESCE(SUM(oi.total_price), 0) as total_revenue,
                        COALESCE(SUM(oi.total_price * (100.0 - COALESCE(?, 0)) / 100.0), 0) as to_pay_commissioner
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = ? AND o.payment_status = 'Полностью'
                ''', (commission_percent, supply_id))
                supply_result = cursor.fetchone()
                supply_revenue = float(supply_result[0]) if supply_result and supply_result[0] else 0.0
                supply_to_pay = float(supply_result[1]) if supply_result and len(supply_result) > 1 and supply_result[1] else 0.0
                
                # Выплаченное по этой поставке (пока считаем пропорционально общим выплатам)
                supply_paid = 0.0
                if paid > 0 and to_pay_commissioner > 0:
                    supply_paid = (supply_to_pay / to_pay_commissioner) * paid
                
                supply_remaining = supply_to_pay - supply_paid
                if supply_remaining < 0:
                    supply_remaining = 0.0
                
                if supply_remaining > 0:  # Показываем только поставки с остатком к выплате
                    supplies_details.append({
                        'supply_number': supply_number,
                        'remaining': supply_remaining
                    })
            
            # Показываем комиссионера если есть хотя бы какая-то выручка (даже если уже выплачено)
            # Но для отображения в таблице показываем только тех, кому еще должны
            if total_revenue > 0:
                total_commission += total_revenue  # total_commission теперь = общая выручка
                total_paid += paid
                if to_pay > 0:
                    total_to_pay += to_pay
                
                # В модальное окно показываем только тех, кому еще должны (даже если сумма очень маленькая)
                if to_pay > 0:
                    commissions.append({
                        'contractor_id': contractor_id,
                        'contractor_name': contractor_name,
                        'total_commission': total_revenue,  # Общая выручка по поставкам этого комиссионера
                        'total_paid': paid,
                        'to_pay': to_pay,
                        'supplies': supplies_details  # Детали по поставкам для tooltip
                    })
                    logger.debug(f"commissions_detail: комиссионер {contractor_name} (ID={contractor_id}): выручка={total_revenue}, к выплате={to_pay_commissioner}, выплачено={paid}, остаток к выплате={to_pay}")
        
        conn.close()
        
        return jsonify({
            'commissions': commissions,
            'summary': {
                'total_commission': total_commission,
                'total_paid': total_paid,
                'total_to_pay': total_to_pay
            }
        })
    except Exception as e:
        logger.error(f"Ошибка в api_commissions_detail: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard/reservations', methods=['GET'])
def api_dashboard_reservations():
    """Статистика по бронированиям (ожидаемые поступления)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Активные бронирования: все незавершенные заказы с неполной оплатой
        # Учитываем только заказы с неполной оплатой (payment_status != 'Полностью')
        # и используем owed_amount если он задан и больше 0, иначе total_amount
        # Исключаем завершенные заказы (is_completed = 1)
        cursor.execute('''
            SELECT 
                COUNT(*) as active_count,
                COALESCE(SUM(
                    CASE 
                        WHEN owed_amount IS NOT NULL AND owed_amount > 0 THEN owed_amount
                        ELSE COALESCE(total_amount, 0)
                    END
                ), 0) as total_amount
            FROM orders
            WHERE (payment_status IS NULL OR payment_status != 'Полностью')
              AND (is_completed IS NULL OR is_completed = 0)
        ''')
        
        result1 = cursor.fetchone()
        
        # Ожидаемые поступления: сумма заказов со статусами от "Копит" до "Получен", которые не оплачены полностью
        cursor.execute('''
            SELECT 
                COALESCE(SUM(
                    CASE 
                        WHEN owed_amount IS NOT NULL AND owed_amount > 0 THEN owed_amount
                        ELSE COALESCE(total_amount, 0)
                    END
                ), 0) as expected_amount
            FROM orders
            WHERE status IN ('Копит', 'Жду решения', 'Скан', 'Расписать', 'Собрать', 'Упаковать', 'Готов к отправке', 'Встреча', 'В пути', 'Доставлен', 'Получен')
              AND (payment_status IS NULL OR payment_status != 'Полностью')
              AND (is_completed IS NULL OR is_completed = 0)
        ''')
        
        result2 = cursor.fetchone()
        
        # Неоплаченные заказы: количество и сумма заказов со статусом от "Готов к отправке" и выше, не оплаченных полностью
        cursor.execute('''
            SELECT 
                COUNT(*) as unpaid_count,
                COALESCE(SUM(
                    CASE 
                        WHEN owed_amount IS NOT NULL AND owed_amount > 0 THEN owed_amount
                        ELSE COALESCE(total_amount, 0)
                    END
                ), 0) as unpaid_amount
            FROM orders
            WHERE status IN ('Готов к отправке', 'Встреча', 'В пути', 'Доставлен', 'Получен')
              AND (payment_status IS NULL OR payment_status != 'Полностью')
              AND (is_completed IS NULL OR is_completed = 0)
        ''')
        
        result3 = cursor.fetchone()
        
        conn.close()
        
        return jsonify({
            'active_count': result1['active_count'] or 0,
            'expected_amount': result2['expected_amount'] or 0,  # Ожидаемые поступления
            'unpaid_count': result3['unpaid_count'] or 0,  # Количество неоплаченных заказов
            'unpaid_amount': result3['unpaid_amount'] or 0  # Сумма неоплаченных заказов
        })
        
    except Exception as e:
        logger.error(f"Ошибка в api_dashboard_reservations: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard/sales', methods=['GET'])
def api_dashboard_sales():
    """Статистика по распроданным поставкам"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все поставки с количеством закупленных и проданных монет
        cursor.execute('''
            SELECT 
                s.ROWID as supply_id,
                s.total_coins,
                s.total_amount,
                s.break_even_date,
                COALESCE(SUM(CASE WHEN o.payment_status = 'Полностью' THEN oi.quantity ELSE 0 END), 0) as sold_coins
            FROM supplies s
            LEFT JOIN order_items oi ON oi.supply_id = s.ROWID
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE s.is_loan = 0 AND s.is_commission = 0
            GROUP BY s.ROWID, s.total_coins, s.total_amount, s.break_even_date
        ''')
        
        supplies = cursor.fetchall()
        
        sold_out_count = 0  # Полностью распродан (продано строго равно закуплено)
        oversold_count = 0  # Перераспродажа (продано больше закуплено)
        total_profit = 0.0  # Сумма прибыли от всех поставок с продажами
        profitability_sum = 0.0
        profitability_count = 0
        completed_today = 0
        
        for supply in supplies:
            supply_id = supply[0]
            total_coins = int(supply[1] or 0) if supply[1] else 0
            total_amount = float(supply[2] or 0) if supply[2] else 0.0
            break_even_date = supply[3]
            sold_coins = int(supply[4] or 0) if supply[4] else 0
            
            # Получаем выручку от продаж для этой поставки (для всех поставок с продажами)
            cursor.execute('''
                SELECT COALESCE(SUM(oi.total_price), 0)
                FROM order_items oi
                LEFT JOIN orders o ON oi.order_id = o.id
                WHERE oi.supply_id = ? AND o.payment_status = 'Полностью'
            ''', (supply_id,))
            revenue_row = cursor.fetchone()
            revenue = float(revenue_row[0]) if revenue_row and revenue_row[0] else 0.0
            
            # Считаем прибыль для всех поставок, где есть продажи
            if total_amount > 0 and revenue > 0:
                # Для полностью распроданных поставок: прибыль = выручка - полная стоимость закупки
                # Для частично распроданных: прибыль = выручка - (стоимость закупки * доля проданных монет)
                if sold_coins > 0 and total_coins > 0:
                    # Пропорционально считаем стоимость закупки проданной части
                    sold_ratio = sold_coins / total_coins
                    purchase_cost = total_amount * sold_ratio
                    profit = revenue - purchase_cost
                    total_profit += profit  # Суммируем прибыль от всех поставок
                
                # Рентабельность считаем только для полностью распроданных поставок
                if sold_coins == total_coins and total_coins > 0:
                    sold_out_count += 1
                    profit_full = revenue - total_amount
                    profitability = (profit_full / total_amount) * 100
                    profitability_sum += profitability
                    profitability_count += 1
                    
                    # Проверяем завершено сегодня
                    if break_even_date:
                        try:
                            from datetime import datetime
                            if isinstance(break_even_date, str):
                                break_date = datetime.strptime(break_even_date[:10], '%Y-%m-%d').date()
                            else:
                                break_date = break_even_date
                            if break_date == datetime.now().date():
                                completed_today += 1
                        except:
                            pass
            
            # Перераспродажа: продано больше закуплено (проверяем независимо от расчета прибыли)
            if sold_coins > total_coins and total_coins > 0:
                oversold_count += 1
        
        # Средняя рентабельность только для полностью распроданных поставок
        avg_profitability = round(profitability_sum / profitability_count, 2) if profitability_count > 0 else 0.0
        
        # Получаем сумму всех расходов для учета в аналитике
        cursor.execute('''
            SELECT COALESCE(SUM(amount), 0)
            FROM expenses
        ''')
        expenses_result = cursor.fetchone()
        total_expenses = float(expenses_result[0]) if expenses_result and expenses_result[0] else 0.0
        
        # Чистая прибыль с учетом расходов
        net_profit = total_profit - total_expenses
        
        # Пересчитываем среднюю рентабельность с учетом расходов
        # Для расчета используем общую стоимость закупок полностью распроданных поставок
        cursor.execute('''
            SELECT COALESCE(SUM(s.total_amount), 0)
            FROM supplies s
            WHERE EXISTS (
                SELECT 1 FROM order_items oi
                LEFT JOIN orders o ON oi.order_id = o.id
                WHERE oi.supply_id = s.ROWID
                  AND o.payment_status = 'Полностью'
                GROUP BY oi.supply_id
                HAVING COALESCE(SUM(oi.quantity), 0) = s.total_coins
                  AND s.total_coins > 0
            )
        ''')
        total_purchase_result = cursor.fetchone()
        total_purchase_amount = float(total_purchase_result[0]) if total_purchase_result and total_purchase_result[0] else 0.0
        
        net_avg_profitability = avg_profitability
        if total_purchase_amount > 0 and total_expenses > 0:
            # Вычитаем расходы из прибыли пропорционально стоимости закупок
            expenses_ratio = (total_expenses / total_purchase_amount) * 100 if total_purchase_amount > 0 else 0
            net_avg_profitability = avg_profitability - expenses_ratio
        
        conn.close()
        
        return jsonify({
            'sold_out_count': sold_out_count,
            'oversold_count': oversold_count,  # Перераспродажа
            'total_revenue': round(net_profit, 2),  # Теперь это чистая прибыль (прибыль минус расходы)
            'avg_profitability': avg_profitability,
            'net_avg_profitability': round(net_avg_profitability, 2),  # Рентабельность с учетом расходов
            'total_expenses': total_expenses,
            'completed_today': completed_today
        })
        
    except Exception as e:
        logger.error(f"Ошибка в api_dashboard_sales: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/oversold', methods=['GET'])
def api_supplies_oversold():
    """Получить список перераспроданных поставок (продано больше закуплено)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем поставки, где продано больше закуплено
        cursor.execute('''
            SELECT 
                s.ROWID as supply_id,
                s.supply_number,
                s.total_coins,
                COALESCE(SUM(CASE WHEN o.payment_status = 'Полностью' THEN oi.quantity ELSE 0 END), 0) as sold_coins
            FROM supplies s
            LEFT JOIN order_items oi ON oi.supply_id = s.ROWID
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE s.is_loan = 0 AND s.is_commission = 0
            GROUP BY s.ROWID, s.supply_number, s.total_coins
            HAVING sold_coins > s.total_coins AND s.total_coins > 0
            ORDER BY (sold_coins - s.total_coins) DESC
        ''')
        
        supplies = cursor.fetchall()
        result = []
        
        for supply in supplies:
            supply_id = supply[0]
            supply_number = supply[1] or 'Без номера'
            total_coins = int(supply[2] or 0) if supply[2] else 0
            sold_coins = int(supply[3] or 0) if supply[3] else 0
            
            result.append({
                'supply_id': supply_id,
                'supply_number': supply_number,
                'total_coins': total_coins,
                'sold_coins': sold_coins
            })
        
        conn.close()
        
        return jsonify({
            'supplies': result
        })
        
    except Exception as e:
        logger.error(f"Ошибка в api_supplies_oversold: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard/notifications', methods=['GET'])
def api_dashboard_notifications():
    """Получить уведомления для дашборда о достижении целей по поставкам"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        notifications = []
        notification_id = 1
        
        # Получаем поставки, которые достигли окупаемости, но уведомление еще не отправлялось
        # ВАЖНО: проверяем только поставки с оплаченными продажами, которые покрывают стоимость закупки
        # Используем ROWID, так как id может быть NULL
        cursor.execute('''
            SELECT 
                s.ROWID as id,
                s.supply_number,
                s.break_even_date,
                s.purchase_date,
                s.total_amount,
                c.login as supplier_name,
                c.full_name as supplier_full_name,
                COALESCE(SUM(CASE WHEN o.payment_status = 'Полностью' THEN oi.total_price ELSE 0 END), 0) as paid_sales
            FROM supplies s
            LEFT JOIN contractors c ON s.supplier_id = c.id
            LEFT JOIN order_items oi ON oi.supply_id = s.ROWID
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE s.break_even_date IS NOT NULL
              AND (s.notification_break_even_sent IS NULL OR s.notification_break_even_sent = 0)
            GROUP BY s.ROWID, s.supply_number, s.break_even_date, s.purchase_date, s.total_amount, c.login, c.full_name
            HAVING paid_sales >= s.total_amount
            ORDER BY s.break_even_date DESC
            LIMIT 10
        ''')
        
        break_even_supplies = cursor.fetchall()
        
        for supply in break_even_supplies:
            # Обрабатываем как Row объект или tuple
            if hasattr(supply, 'keys'):
                supply_id = supply['id']
                supply_number = supply['supply_number'] or f'#{supply_id}'
                break_even_date = supply['break_even_date']
                purchase_date = supply['purchase_date'] or ''
                total_amount = float(supply['total_amount']) if supply['total_amount'] else 0.0
                supplier_name = supply['supplier_name'] or supply['supplier_full_name'] or 'Неизвестный поставщик'
                paid_sales = float(supply['paid_sales']) if supply['paid_sales'] else 0.0
            else:
                supply_id = supply[0]
                supply_number = supply[1] or f'#{supply_id}'
                break_even_date = supply[2]
                purchase_date = supply[3] or ''
                total_amount = float(supply[4]) if len(supply) > 4 and supply[4] else 0.0
                supplier_name = supply[5] or supply[6] or 'Неизвестный поставщик'
                paid_sales = float(supply[7]) if len(supply) > 7 and supply[7] else 0.0
            
            # Дополнительная проверка: убеждаемся, что оплаченные продажи действительно покрывают стоимость закупки
            # (хотя это уже проверяется в HAVING, но на всякий случай)
            if paid_sales < total_amount:
                continue  # Пропускаем эту поставку, если она еще не окупилась
            
            # Форматируем дату
            try:
                if purchase_date:
                    if isinstance(purchase_date, str):
                        date_obj = datetime.datetime.strptime(purchase_date[:10], '%Y-%m-%d')
                    else:
                        date_obj = purchase_date
                    formatted_date = date_obj.strftime('%d.%m.%Y')
                else:
                    formatted_date = 'неизвестная дата'
            except:
                formatted_date = str(purchase_date) if purchase_date else 'неизвестная дата'
            
            message = f'Поставка {supply_number} от {formatted_date}, поставщик {supplier_name} окупилась'
            
            notifications.append({
                'id': notification_id,
                'type': 'success',
                'message': message,
                'supply_id': supply_id,
                'achievement_type': 'break_even',
                'created_at': break_even_date if break_even_date else datetime.datetime.now().isoformat()
            })
            notification_id += 1
        
        # Получаем поставки, которые достигли 20% прибыли, но уведомление еще не отправлялось
        # Используем ROWID, так как id может быть NULL
        cursor.execute('''
            SELECT 
                s.ROWID as id,
                s.supply_number,
                s.reached_20_percent,
                s.purchase_date,
                c.login as supplier_name,
                c.full_name as supplier_full_name
            FROM supplies s
            LEFT JOIN contractors c ON s.supplier_id = c.id
            WHERE s.reached_20_percent IS NOT NULL
              AND (s.notification_20_percent_sent IS NULL OR s.notification_20_percent_sent = 0)
            ORDER BY s.reached_20_percent DESC
            LIMIT 10
        ''')
        
        profit_20_supplies = cursor.fetchall()
        
        for supply in profit_20_supplies:
            # Обрабатываем как Row объект или tuple
            if hasattr(supply, 'keys'):
                supply_id = supply['id']
                supply_number = supply['supply_number'] or f'#{supply_id}'
                reached_20_date = supply['reached_20_percent']
                purchase_date = supply['purchase_date'] or ''
                supplier_name = supply['supplier_name'] or supply['supplier_full_name'] or 'Неизвестный поставщик'
            else:
                supply_id = supply[0]
                supply_number = supply[1] or f'#{supply_id}'
                reached_20_date = supply[2]
                purchase_date = supply[3] or ''
                supplier_name = supply[4] or supply[5] or 'Неизвестный поставщик'
            
            # Форматируем дату
            try:
                if purchase_date:
                    if isinstance(purchase_date, str):
                        date_obj = datetime.datetime.strptime(purchase_date[:10], '%Y-%m-%d')
                    else:
                        date_obj = purchase_date
                    formatted_date = date_obj.strftime('%d.%m.%Y')
                else:
                    formatted_date = 'неизвестная дата'
            except:
                formatted_date = str(purchase_date) if purchase_date else 'неизвестная дата'
            
            message = f'Поставка {supply_number} от {formatted_date}, поставщик {supplier_name} достигла 20% рентабельности'
            
            notifications.append({
                'id': notification_id,
                'type': 'success',
                'message': message,
                'supply_id': supply_id,
                'achievement_type': '20_percent',
                'created_at': reached_20_date if reached_20_date else datetime.datetime.now().isoformat()
            })
            notification_id += 1
        
        # Получаем уведомления о доставке (изменения статусов заказов)
        try:
            cursor.execute('''
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='order_notifications'
            ''')
            table_exists = cursor.fetchone()
            
            if table_exists:
                # Проверяем наличие колонок supply_id и notification_type
                cursor.execute('PRAGMA table_info(order_notifications)')
                columns_info = cursor.fetchall()
                column_names = [col[1] for col in columns_info] if columns_info else []
                
                # Добавляем колонки, если их нет
                if 'supply_id' not in column_names:
                    try:
                        cursor.execute('ALTER TABLE order_notifications ADD COLUMN supply_id INTEGER')
                        conn.commit()
                        logger.debug("Добавлена колонка supply_id в order_notifications")
                    except Exception as e:
                        logger.debug(f"Ошибка при добавлении supply_id: {e}")
                
                if 'notification_type' not in column_names:
                    try:
                        cursor.execute('ALTER TABLE order_notifications ADD COLUMN notification_type TEXT')
                        conn.commit()
                        logger.debug("Добавлена колонка notification_type в order_notifications")
                    except Exception as e:
                        logger.debug(f"Ошибка при добавлении notification_type: {e}")
                
                cursor.execute('''
                    SELECT 
                        notif.id,
                        notif.order_id,
                        notif.supply_id,
                        notif.notification_type,
                        notif.message,
                        notif.created_at,
                        o.item_number,
                        c.login as contractor_name,
                        s.supply_number
                    FROM order_notifications notif
                    LEFT JOIN orders o ON notif.order_id = o.id
                    LEFT JOIN contractors c ON o.contractor_id = c.id
                    LEFT JOIN supplies s ON notif.supply_id = s.ROWID
                    WHERE notif.is_read = 0
                    ORDER BY notif.created_at DESC
                    LIMIT 20
                ''')
                
                delivery_notifications = cursor.fetchall()
            else:
                delivery_notifications = []
        except Exception as notif_error:
            logger.error(f"Ошибка при получении уведомлений о доставке: {notif_error}", exc_info=True)
            delivery_notifications = []
        
        for notif in delivery_notifications:
                # Обрабатываем как Row объект или tuple
                if hasattr(notif, 'keys'):
                    notif_id = notif['id']
                    order_id = notif['order_id']
                    supply_id = notif['supply_id']
                    notification_type = notif['notification_type'] or 'delivery'
                    message = notif['message'] or 'Изменение статуса доставки'
                    created_at = notif['created_at'] or datetime.datetime.now().isoformat()
                    item_number = notif['item_number'] or f'#{order_id}'
                    contractor_name = notif['contractor_name'] or 'Неизвестный'
                    supply_number = notif['supply_number'] if 'supply_number' in notif.keys() else None
                else:
                    notif_id = notif[0]
                    order_id = notif[1]
                    supply_id = notif[2]
                    notification_type = notif[3] or 'delivery'
                    message = notif[4] or 'Изменение статуса доставки'
                    created_at = notif[5] or datetime.datetime.now().isoformat()
                    item_number = notif[6] or f'#{order_id}'
                    contractor_name = notif[7] or 'Неизвестный'
                    supply_number = notif[8] if len(notif) > 8 else None
                
                # Определяем тип уведомления для отображения
                if notification_type == 'inventory_needed' or notification_type == 'negative_remaining':
                    notif_type = 'error'
                    achievement_type = 'inventory'
                elif notification_type == 'storage_expiring':
                    notif_type = 'warning'
                    achievement_type = 'storage_expiring'
                else:
                    notif_type = 'info'
                    achievement_type = 'delivery'
                
                notifications.append({
                    'id': f'{notification_type}_{notif_id}',
                    'type': notif_type,
                    'message': message,
                    'order_id': order_id,
                    'supply_id': supply_id,
                    'supply_number': supply_number,
                    'achievement_type': achievement_type,
                    'created_at': created_at
                })
                notification_id += 1
        
        # Проверяем сроки хранения для заказов со статусом "Доставлен"
        try:
            today = datetime.datetime.now().date()
            cursor.execute('''
                SELECT 
                    o.id,
                    o.storage_period,
                    o.status,
                    o.item_number,
                    c.login as contractor_name
                FROM orders o
                LEFT JOIN contractors c ON o.contractor_id = c.id
                WHERE o.status = 'Доставлен'
                  AND o.storage_period IS NOT NULL
                  AND o.storage_period != ''
            ''')
            
            orders_with_storage = cursor.fetchall()
            
            for order_row in orders_with_storage:
                if hasattr(order_row, 'keys'):
                    order_id = order_row['id']
                    storage_period_str = order_row['storage_period']
                    status = order_row['status']
                    item_number = order_row['item_number'] or f'#{order_id}'
                    contractor_name = order_row['contractor_name'] or 'Неизвестный'
                else:
                    order_id = order_row[0]
                    storage_period_str = order_row[1] if len(order_row) > 1 else None
                    status = order_row[2] if len(order_row) > 2 else None
                    item_number = order_row[3] if len(order_row) > 3 else f'#{order_id}'
                    contractor_name = order_row[4] if len(order_row) > 4 else 'Неизвестный'
                
                # Пропускаем если статус уже не "Доставлен"
                if status != 'Доставлен':
                    continue
                
                # Парсим дату окончания срока хранения
                try:
                    if isinstance(storage_period_str, str):
                        storage_deadline = datetime.datetime.strptime(storage_period_str[:10], '%Y-%m-%d').date()
                    else:
                        storage_deadline = storage_period_str
                    
                    # Вычисляем разницу в днях
                    days_remaining = (storage_deadline - today).days
                    
                    # Если осталось 2 дня или меньше, создаем/проверяем уведомление
                    if days_remaining <= 2:
                        # Проверяем, есть ли уже уведомление для этого заказа
                        cursor.execute('''
                            SELECT id FROM order_notifications
                            WHERE order_id = ? AND message LIKE '%срок хранения%' AND is_read = 0
                            LIMIT 1
                        ''', (order_id,))
                        existing_notif = cursor.fetchone()
                        
                        if not existing_notif:
                            # Создаем новое уведомление
                            if days_remaining < 0:
                                message = f"Заказ {item_number} ({contractor_name}): срок хранения истек {abs(days_remaining)} дн. назад"
                            elif days_remaining == 0:
                                message = f"Заказ {item_number} ({contractor_name}): срок хранения истекает сегодня"
                            else:
                                message = f"Заказ {item_number} ({contractor_name}): срок хранения истекает через {days_remaining} дн."
                            
                            cursor.execute('''
                                INSERT INTO order_notifications 
                                (order_id, message, created_at, is_read)
                                VALUES (?, ?, ?, 0)
                            ''', (order_id, message, datetime.datetime.now().isoformat()))
                            conn.commit()
                            logger.debug(f"Создано уведомление о сроке хранения для заказа {order_id}: {message}")
                        
                        # Добавляем уведомление в список для отображения
                        if days_remaining < 0:
                            notif_type = 'error'
                        elif days_remaining == 0:
                            notif_type = 'warning'
                        else:
                            notif_type = 'warning'
                        
                        notifications.append({
                            'id': f'storage_{order_id}',
                            'type': notif_type,
                            'message': f"Заказ {item_number} ({contractor_name}): срок хранения истекает {storage_deadline.strftime('%d.%m.%Y')}" + 
                                      (f" (осталось {days_remaining} дн.)" if days_remaining >= 0 else f" (просрочено {abs(days_remaining)} дн.)"),
                            'order_id': order_id,
                            'achievement_type': 'storage_expiring',
                            'created_at': datetime.datetime.now().isoformat()
                        })
                        notification_id += 1
                    elif days_remaining < -1:
                        # Удаляем уведомления для заказов, срок хранения которых истек более 1 дня назад
                        cursor.execute('''
                            DELETE FROM order_notifications
                            WHERE order_id = ? AND message LIKE '%срок хранения%'
                        ''', (order_id,))
                        conn.commit()
                        
                except Exception as date_error:
                    logger.error(f"Ошибка при обработке срока хранения для заказа {order_id}: {date_error}", exc_info=True)
                    continue
                    
        except Exception as storage_error:
            logger.error(f"Ошибка при проверке сроков хранения: {storage_error}", exc_info=True)
        
        conn.close()
        
        # Сортируем уведомления по дате создания (новые первыми)
        notifications.sort(key=lambda x: x.get('created_at', ''), reverse=True)
        
        # Если нет уведомлений, показываем информационное сообщение
        if not notifications:
            notifications = [{
                'id': 1,
                'type': 'info',
                'message': 'Система мониторинга активна. Нет новых достижений.',
                'created_at': datetime.datetime.now().isoformat()
            }]
        
        return jsonify(notifications)
        
    except Exception as e:
        logger.error(f"Ошибка API notifications: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard/notifications/mark-read', methods=['POST'])
def api_mark_notification_read():
    """Пометить уведомление как прочитанное"""
    try:
        data = request.get_json()
        achievement_type = data.get('achievement_type')
        notification_id = data.get('id')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Обработка уведомлений о доставке
        if achievement_type == 'delivery' and notification_id:
            # Извлекаем ID из строки вида "delivery_123"
            if isinstance(notification_id, str) and notification_id.startswith('delivery_'):
                notif_id = notification_id.replace('delivery_', '')
                try:
                    notif_id = int(notif_id)
                    cursor.execute('UPDATE order_notifications SET is_read = 1 WHERE id = ?', (notif_id,))
                    conn.commit()
                except:
                    pass
        
        # Обработка уведомлений о сроке хранения
        if achievement_type == 'storage_expiring' and notification_id:
            # Извлекаем order_id из строки вида "storage_123"
            if isinstance(notification_id, str) and notification_id.startswith('storage_'):
                order_id_str = notification_id.replace('storage_', '')
                try:
                    order_id = int(order_id_str)
                    cursor.execute('''
                        UPDATE order_notifications 
                        SET is_read = 1 
                        WHERE order_id = ? AND message LIKE '%срок хранения%'
                    ''', (order_id,))
                    conn.commit()
                except:
                    pass
        
        # Обработка уведомлений об инвентаризации
        if achievement_type == 'inventory' and notification_id:
            # Извлекаем ID из строки вида "inventory_needed_123" или "negative_remaining_123"
            if isinstance(notification_id, str):
                if notification_id.startswith('inventory_needed_'):
                    notif_id = notification_id.replace('inventory_needed_', '')
                elif notification_id.startswith('negative_remaining_'):
                    notif_id = notification_id.replace('negative_remaining_', '')
                else:
                    notif_id = notification_id
                
                try:
                    notif_id = int(notif_id)
                    cursor.execute('UPDATE order_notifications SET is_read = 1 WHERE id = ?', (notif_id,))
                    conn.commit()
                except:
                    pass
        
        # Обработка уведомлений о поставках (существующий код)
        if achievement_type in ['break_even', '20_percent']:
            supply_id = data.get('supply_id')
            
            if not supply_id:
                conn.close()
                return jsonify({'error': 'Не указан supply_id'}), 400
            
            # Используем ROWID для обновления, так как id может быть NULL
            if achievement_type == 'break_even':
                cursor.execute('''
                    UPDATE supplies 
                    SET notification_break_even_sent = 1 
                    WHERE ROWID = ?
                ''', (supply_id,))
            elif achievement_type == '20_percent':
                cursor.execute('''
                    UPDATE supplies 
                    SET notification_20_percent_sent = 1 
                    WHERE ROWID = ?
                ''', (supply_id,))
            else:
                conn.close()
                return jsonify({'error': 'Неверный тип достижения'}), 400
            
            conn.commit()
        
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка API mark notification read: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# ==================== API ОТСЛЕЖИВАНИЯ ОТПРАВЛЕНИЙ ====================

def detect_carrier_by_number(tracking_number: str) -> str:
    """Автоидентификация перевозчика по формату номера."""
    if not tracking_number:
        return 'unknown'
    num = tracking_number.upper().strip()
    digits = ''.join(c for c in num if c.isdigit())  # Только цифры
    
    # Почта России: 14 цифр (международные отправления) или 13 цифр (внутренние)
    # Также может начинаться с букв RP, RA, RR и заканчиваться на RU
    if num.startswith('RP') or num.startswith('RA') or num.startswith('RR') or num.endswith('RU'):
        return 'russian_post'
    if len(digits) == 14:
        # 14 цифр - это обычно Почта России (международные отправления)
        return 'russian_post'
    if len(digits) == 13:
        # 13 цифр - также может быть Почта России (внутренние отправления)
        return 'russian_post'
    
    # CDEK: обычно 10-12 цифр, или начинается с CDEK
    if num.startswith('CDEK') or (digits.isdigit() and 10 <= len(digits) <= 12):
        return 'cdek'
    
    return 'unknown'

def map_cdek_status_to_order_status(cdek_status: str) -> tuple:
    """
    Маппинг статуса СДЭК в наш статус заказа.
    Возвращает (order_status, delivery_status).
    """
    if not cdek_status:
        return (None, None)
    
    status_lower = cdek_status.lower()
    
    # Создан -> Готов к отправке (проверяем ПЕРВЫМ, чтобы не перехватить "Принят в обработку")
    if 'создан' in status_lower or 'created' in status_lower or 'created_order' in status_lower:
        return ('Готов к отправке', 'Создан')
    
    # Принят на склад до востребования -> Доставлен (проверяем РАНЬШЕ "В пути", так как это финальный статус)
    # Посылка уже доставлена на склад и доступна для получения
    # ВАЖНО: проверяем ТОЛЬКО полную фразу "Принят на склад до востребования", чтобы не перехватить другие статусы
    if 'принят на склад до востребования' in status_lower:
        return ('Доставлен', 'Принят на склад до востребования')
    
    # "Принят" или "ACCEPTED" БЕЗ контекста доставки - это может быть промежуточный статус "Принят в обработку"
    # Но его НЕ маппим на "В пути", если это не явно "принят на доставку"
    if 'принят' in status_lower:
        if 'принят на доставку' not in status_lower and 'доставк' not in status_lower:
            # Если просто "принят" без контекста - пропускаем, это может быть "Создан" уже обработан
            pass
    
    # В пути (начало движения, принят на доставку и т.д.)
    if any(word in status_lower for word in ['в пути', 'принят на доставку', 'отправлен', 'прибыл', 
                                             'in_transit', 'sent', 'arrived', 
                                             'сортировочный', 'sorting', 'выдан на отправку', 
                                             'выдан на отправку в г. транзите', 'транзит', 'transit']):
        return ('В пути', 'В пути')
    
    # "ACCEPTED" только с контекстом доставки/транзита
    if 'accepted' in status_lower:
        if any(word in status_lower for word in ['transit', 'delivery', 'shipment', 'доставк', 'pickup']):
            return ('В пути', 'В пути')
    
    # Готов к выдаче -> Доставлен
    if any(word in status_lower for word in ['готов к выдаче', 'поступил', 'заберите', 
                                              'ready_for_pickup', 'arrived_at_pickup_point',
                                              'готов к выдаче в пвз']):
        return ('Доставлен', 'Готов к выдаче')
    
    # Вручен -> Получен
    if any(word in status_lower for word in ['вручен', 'получен покупателем', 'delivered', 
                                             'received', 'handed']):
        return ('Получен', 'Вручен')
    
    return (None, None)

def map_russian_post_status_to_order_status(post_status: str) -> tuple:
    """
    Маппинг статуса Почты России в наш статус заказа.
    Возвращает (order_status, delivery_status).
    """
    if not post_status:
        return (None, None)
    
    status_lower = post_status.lower()
    
    # Вручен/Получен -> Получен
    if any(word in status_lower for word in ['вручен', 'получен', 'выдано', 'delivered', 'received']):
        return ('Получен', 'Вручен')
    
    # Прибыло в место вручения -> Доставлен
    if any(word in status_lower for word in ['прибыло в место вручения', 'прибыло в отделение', 
                                             'доставлено', 'готово к выдаче', 'arrived']):
        return ('Доставлен', 'Прибыло в место вручения')
    
    # В пути
    if any(word in status_lower for word in ['в пути', 'отправлено', 'покинуло', 'принято к перевозке',
                                             'в обработке', 'в сортировке', 'in_transit', 'sent']):
        return ('В пути', 'В пути')
    
    # Принято -> Готов к отправке
    if any(word in status_lower for word in ['принято', 'принята', 'created', 'создано']):
        return ('Готов к отправке', 'Принято')
    
    return (None, None)

@app.route('/api/tracking', methods=['GET'])
def api_tracking():
    """Единая точка получения статуса отправления по номеру.
    Пока возвращает заглушку, без реальных запросов к СДЭК/Почте РФ.
    """
    try:
        number = (request.args.get('number') or '').strip()
        if not number:
            return jsonify({'error': 'tracking number is required'}), 400

        logger.debug(f"api_tracking вызвана для номера: {number}")
        carrier = detect_carrier_by_number(number)
        logger.debug(f"определен перевозчик: {carrier}")

        # Если CDEK и заданы ключи — идем в реальный API
        if carrier == 'cdek':
            logger.debug(f"для {number}: начинаем запрос к CDEK API")
            try:
                # Попробуем с токеном, если ключи заданы; иначе — без авторизации (публичный эндпоинт CDEK тоже работает)
                if CDEK_CLIENT_ID and CDEK_CLIENT_SECRET:
                    try:
                        token = get_cdek_access_token()
                        if token:
                            headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/json'}
                            logger.debug(f"для {number}: токен получен, длина={len(token)}, отправляем запрос с авторизацией")
                        else:
                            headers = {}
                            logger.debug(f"для {number}: токен не получен, отправляем запрос без авторизации")
                    except Exception as token_error:
                        # Если не удалось получить токен, пробуем без авторизации
                        headers = {}
                        logger.warning(f"для {number}: ошибка получения токена - {token_error}")
                else:
                    headers = {}
                    logger.debug(f"для {number}: ключи не установлены, отправляем запрос без авторизации")
                
                # Используем правильный endpoint: /orders с параметром cdek_number
                # Сначала пробуем прод, при 401 пробуем обновить токен или использовать публичный endpoint
                url = CDEK_TRACK_URL
                params = {'cdek_number': number}
                try:
                    r = requests.get(url, headers=headers, params=params, timeout=15)
                    logger.debug(f"CDEK для {number}: первая попытка, статус={r.status_code}, URL={url}, params={params}")
                    if r.status_code == 401:
                        # При 401 пробуем обновить токен и повторить запрос
                        logger.debug(f"CDEK для {number}: получен 401, пробуем обновить токен")
                        try:
                            # Очищаем кэш токена, чтобы получить новый
                            _cdek_token_cache['access_token'] = None
                            _cdek_token_cache['expires_at'] = 0
                            new_token = get_cdek_access_token()
                            if new_token:
                                headers = {'Authorization': f'Bearer {new_token}', 'Accept': 'application/json'}
                                logger.debug(f"CDEK для {number}: токен обновлен, повторяем запрос")
                                r = requests.get(url, headers=headers, params=params, timeout=15)
                                logger.debug(f"CDEK для {number}: повторный запрос, статус={r.status_code}")
                                if r.status_code == 401:
                                    # Если и с новым токеном 401, пробуем без авторизации (публичный endpoint)
                                    logger.debug(f"CDEK для {number}: все еще 401, пробуем без авторизации")
                                    headers = {}
                                    r = requests.get(url, headers=headers, params=params, timeout=15)
                                    logger.debug(f"CDEK для {number}: запрос без авторизации, статус={r.status_code}")
                            else:
                                # Если не удалось получить токен, пробуем без авторизации
                                logger.warning(f"CDEK для {number}: не удалось получить токен, пробуем без авторизации")
                                headers = {}
                                r = requests.get(url, headers=headers, params=params, timeout=15)
                                logger.debug(f"CDEK для {number}: запрос без авторизации, статус={r.status_code}")
                        except Exception as token_error:
                            logger.warning(f"CDEK для {number}: ошибка обновления токена: {token_error}, пробуем без авторизации")
                            headers = {}
                            r = requests.get(url, headers=headers, params=params, timeout=15)
                            logger.debug(f"CDEK для {number}: запрос без авторизации, статус={r.status_code}")
                except Exception as req_error:
                    # Если запрос не удался, переходим к fallback
                    raise req_error
                
                # Проверяем статус ответа
                if r.status_code == 404:
                    # 404 Not Found - заказ не найден в системе СДЭК
                    error_info = 'Заказ не найден в системе СДЭК'
                    try:
                        if r.text:
                            try:
                                error_data = r.json()
                                error_info = error_data.get('message') or error_data.get('error_description') or error_info
                            except:
                                if '<html' in r.text.lower() or '<title>404' in r.text.lower():
                                    error_info = 'Заказ не найден в системе СДЭК'
                                else:
                                    error_info = r.text[:200] if len(r.text) < 200 else r.text[:200] + '...'
                            logger.debug(f"CDEK 404 для {number}: {error_info}")
                    except Exception as e:
                        logger.error(f"CDEK 404 для {number}: ошибка обработки - {e}", exc_info=True)
                    
                    return jsonify({
                        'number': number,
                        'carrier': 'cdek',
                        'status': 'Не найден',
                        'status_code': 404,
                        'error': error_info,
                        'events': []
                    })
                elif r.status_code == 410:
                    # 410 Gone - отправление больше не отслеживается или номер недействителен
                    error_info = 'Отправление больше не отслеживается или номер недействителен'
                    try:
                        if r.text:
                            try:
                                error_data = r.json()
                                error_info = error_data.get('message') or error_data.get('error_description') or error_info
                            except:
                                if '<html' in r.text.lower() or '<title>410' in r.text.lower():
                                    error_info = 'Отправление не найдено в системе СДЭК'
                                else:
                                    error_info = r.text[:200] if len(r.text) < 200 else r.text[:200] + '...'
                            logger.debug(f"CDEK 410 для {number}: {error_info}")
                    except Exception as e:
                        logger.error(f"CDEK 410 для {number}: ошибка обработки - {e}", exc_info=True)
                    
                    return jsonify({
                        'number': number,
                        'carrier': 'cdek',
                        'status': 'Не найден',
                        'status_code': 410,
                        'error': error_info,
                        'events': []
                    })
                elif r.status_code >= 400:
                    # Если другая ошибка - переходим к fallback
                    raise Exception(f'CDEK API вернул статус {r.status_code}')
                
                # Пытаемся распарсить JSON
                try:
                    payload = r.json() if r.text else {}
                    # Логируем ответ для отладки
                    if not payload:
                        logger.warning(f"CDEK API ответ для {number}: статус={r.status_code}, payload пустой или нет данных")
                except Exception as parse_error:
                    payload = {}
                    logger.error(f"CDEK API ошибка парсинга для {number}: {parse_error}, текст ответа: {r.text[:200] if r.text else 'нет текста'}", exc_info=True)
                
                # Приводим к унифицированному ответу
                events = []
                # СДЭК API v2 возвращает ответ в формате: {"entity": {...}} или {"entities": [...]}
                order_info = None
                if isinstance(payload, dict):
                    # Проверяем структуру ответа СДЭК API v2
                    if 'entity' in payload:
                        order_info = payload['entity']
                    elif 'entities' in payload and isinstance(payload['entities'], list) and len(payload['entities']) > 0:
                        order_info = payload['entities'][0]
                    else:
                        # Если нет entity, возможно payload - это сам объект заказа
                        order_info = payload
                
                # Извлекаем информацию о сроке хранения из ответа СДЭК, если она есть
                storage_expiration_date = None
                if order_info and isinstance(order_info, dict):
                    # Проверяем различные возможные поля для срока хранения
                    storage_fields = [
                        'storage_expiration_date', 'storage_expires_at', 'expires_at', 
                        'expiration_date', 'storage_deadline', 'deadline_date',
                        'storage_period_end', 'free_storage_until', 'storage_until'
                    ]
                    for field in storage_fields:
                        if field in order_info and order_info[field]:
                            storage_expiration_date = order_info[field]
                            logger.debug(f"CDEK: Найден срок хранения в поле '{field}': {storage_expiration_date}")
                            break
                    
                    # Также проверяем вложенные объекты (например, delivery или pickup_point)
                    for nested_key in ['delivery', 'pickup_point', 'recipient', 'delivery_point']:
                        if nested_key in order_info and isinstance(order_info[nested_key], dict):
                            nested_obj = order_info[nested_key]
                            for field in storage_fields:
                                if field in nested_obj and nested_obj[field]:
                                    storage_expiration_date = nested_obj[field]
                                    logger.debug(f"CDEK: Найден срок хранения в {nested_key}.{field}: {storage_expiration_date}")
                                    break
                            if storage_expiration_date:
                                break
                
                status_text = 'unknown'
                key_status_text = None  # Ключевой статус для маппинга
                
                if order_info and isinstance(order_info, dict):
                    # Извлекаем статусы из order_info
                    states = []
                    # В СДЭК API v2 статусы находятся в поле 'statuses' как массив объектов
                    if 'statuses' in order_info and isinstance(order_info['statuses'], list):
                        states = order_info['statuses']
                    elif 'status_history' in order_info:
                        states = order_info['status_history'] if isinstance(order_info['status_history'], list) else [order_info['status_history']]
                    elif 'history' in order_info:
                        states = order_info['history'] if isinstance(order_info['history'], list) else [order_info['history']]
                    
                    # Если states это не список, пытаемся конвертировать
                    if not isinstance(states, list):
                        if states:
                            states = [states]
                        else:
                            states = []
                    
                    for s in states:
                        if isinstance(s, dict):
                            # В СДЭК API v2 используется date_time для даты статуса
                            dt = s.get('date_time') or s.get('date') or s.get('timestamp') or s.get('datetime') or ''
                            # В СДЭК API v2 статус имеет name (название) и code (код)
                            txt = (s.get('name') or s.get('code') or s.get('status') or 
                                   s.get('description') or s.get('status_name') or '')
                            if txt:
                                # Форматируем дату: берем только дату из ISO формата
                                date_str = ''
                                if dt:
                                    try:
                                        # Если дата в формате ISO (2025-10-28T12:00:00+00:00), берем только дату
                                        date_str = dt.split('T')[0] if 'T' in dt else dt[:10]
                                    except:
                                        date_str = dt[:10] if len(dt) >= 10 else dt
                                events.append({'date': date_str, 'text': txt})
                    
                    # Если нет событий, но есть хотя бы один статус в order_info
                    if not events:
                        # Проверяем код статуса из СДЭК API v2
                        # Статусы в СДЭК API v2 имеют структуру: {"code": "...", "name": "...", "date_time": "..."}
                        if states and len(states) > 0:
                            # Берем последний (самый актуальный) статус
                            latest_status = states[0] if isinstance(states[0], dict) else {}
                            status_code = latest_status.get('code', '')
                            status_name = latest_status.get('name', '')
                            status_date = latest_status.get('date_time', '')
                            
                            if status_name:
                                events.append({'date': status_date[:10] if status_date else '', 'text': status_name})
                            elif status_code:
                                # Если нет name, используем code и пытаемся его расшифровать
                                events.append({'date': status_date[:10] if status_date else '', 'text': status_code})
                    
                    # Определяем ключевой статус по приоритету (самый важный из всех)
                    # Приоритет: Вручен > Принят на склад до востребования > Готов к выдаче > В пути > Создан > Принят (без контекста)
                    # Важно: "Принят на склад до востребования" означает что посылка уже доставлена и доступна для получения
                    status_priority = {
                        'вручен': 6, 'delivered': 6, 'получен покупателем': 6, 'handed': 6,
                        'принят на склад до востребования': 5,  # ТОЛЬКО полная фраза
                        'accepted_at_pickup_point': 5,  # Английский вариант
                        'готов к выдаче': 4, 'ready_for_pickup': 4, 'ready_to_pickup': 4, 
                        'поступил': 4, 'arrived_at_pickup_point': 4,
                        'в пути': 3, 'in_transit': 3, 'принят на доставку': 3,
                        'отправлен': 3, 'sent': 3, 'прибыл': 3, 'arrived': 3,
                        'создан': 2, 'created': 2, 'created_order': 2,
                        # "Принят" без контекста имеет самый низкий приоритет
                        'принят': 1, 'accepted': 1
                    }
                    
                    max_priority = 0
                    all_status_texts = []
                    
                    # Проверяем все события из статусов
                    for s in states:
                        if isinstance(s, dict):
                            # В СДЭК API v2 статус имеет поля: code, name, date_time
                            # Коды СДЭК: ACCEPTED_AT_PICK_UP_POINT, DELIVERED, IN_TRANSIT и т.д.
                            status_code = s.get('code', '')
                            status_name = s.get('name', '')
                            
                            # Используем name если есть, иначе code
                            txt = status_name if status_name else status_code
                            if txt:
                                all_status_texts.append(txt)
                                # Для маппинга проверяем и код и название
                                txt_lower = str(txt).lower()
                                code_lower = status_code.lower() if status_code else ''
                                
                                # Проверяем приоритет по названию
                                for key, priority in status_priority.items():
                                    # Проверяем точное вхождение ключа в текст статуса
                                    if (key in txt_lower or key in code_lower) and priority > max_priority:
                                        max_priority = priority
                                        key_status_text = txt
                    
                    # Проверяем прямой статус в order_info
                    if isinstance(order_info, dict):
                        for field in ['status', 'status_name', 'status_code', 'current_status']:
                            txt = order_info.get(field)
                            if txt:
                                all_status_texts.append(str(txt))
                                txt_lower = str(txt).lower()
                                for key, priority in status_priority.items():
                                    if key in txt_lower and priority > max_priority:
                                        max_priority = priority
                                        key_status_text = txt
                    
                    # Если не нашли по приоритету, выбираем статус умнее
                    # Приоритет: Создан > Принят (если оба есть, берем более ранний)
                    if not key_status_text and events:
                        # Проверяем, есть ли "Создан" среди событий
                        created_event = None
                        accepted_event = None
                        for event in events:
                            event_text = (event.get('text') or event.get('name') or '').lower()
                            if 'создан' in event_text or 'created' in event_text:
                                created_event = event.get('text') or event.get('name')
                                break
                            elif 'принят' in event_text and not accepted_event:
                                accepted_event = event.get('text') or event.get('name')
                        
                        # Если есть "Создан", используем его; иначе берем последнее событие
                        if created_event:
                            key_status_text = created_event
                        elif accepted_event:
                            key_status_text = accepted_event
                        else:
                            key_status_text = events[-1].get('text', 'unknown')
                    elif not key_status_text and all_status_texts:
                        # В списке статусов тоже ищем "Создан" первым
                        for status_txt in all_status_texts:
                            if 'создан' in str(status_txt).lower() or 'created' in str(status_txt).lower():
                                key_status_text = status_txt
                                break
                        if not key_status_text:
                            key_status_text = all_status_texts[-1]
                    elif not key_status_text and states:
                        # Берем название первого (самого актуального) статуса
                        latest_state = states[0] if isinstance(states[0], dict) else {}
                        key_status_text = latest_state.get('name') or latest_state.get('code') or 'unknown'
                
                if key_status_text:
                    status_text = key_status_text
                
                # Логируем если статус все еще unknown
                if status_text == 'unknown' and payload:
                    logger.debug(f"CDEK API: не удалось определить статус для {number}")
                    logger.debug(f"  payload структура: {type(payload)}")
                    logger.debug(f"  keys: {list(payload.keys()) if isinstance(payload, dict) else 'не словарь'}")
                    logger.debug(f"  order_info: {order_info if order_info else 'None'}")
                    logger.debug(f"  states: {len(states) if states else 0} статусов")
                    logger.debug(f"  events: {len(events)} событий")
                    # Если есть события, используем последнее как статус
                    if events:
                        status_text = events[-1].get('text', 'unknown')
                        logger.debug(f"  Используем последнее событие как статус: {status_text}")
                
                # Логируем структуру ответа СДЭК для отладки (только если не нашли срок хранения)
                if not storage_expiration_date and order_info and isinstance(order_info, dict):
                    logger.debug(f"CDEK: Проверяем структуру ответа для поиска срока хранения. Ключи в order_info: {list(order_info.keys())[:20]}")
                    # Логируем первые несколько уровней вложенности для поиска срока хранения
                    for key in list(order_info.keys())[:10]:
                        if isinstance(order_info[key], dict):
                            logger.debug(f"  {key}: {list(order_info[key].keys())[:10]}")
                
                # Сохраняем статус в БД если передан order_id
                order_id = request.args.get('order_id', type=int)
                status_changed = False
                
                if order_id:
                    order_status, delivery_status = map_cdek_status_to_order_status(status_text)
                    logger.debug(f"для заказа {order_id}: status_text='{status_text}', map_cdek_status вернул order_status={order_status}, delivery_status={delivery_status}")
                    
                    if order_status or delivery_status:
                        conn = get_db_connection()
                        cursor = conn.cursor()
                        
                        # Получаем текущий статус заказа
                        cursor.execute('SELECT status, delivery_status FROM orders WHERE id = ?', (order_id,))
                        current = cursor.fetchone()
                        
                        old_status = current[0] if current else None
                        old_delivery_status = current[1] if current else None
                        logger.debug(f"для заказа {order_id}: старый статус={old_status}, старая доставка={old_delivery_status}")
                        
                        # Обновляем статусы
                        update_fields = []
                        update_values = []
                        
                        if order_status and order_status != old_status:
                            update_fields.append('status = ?')
                            update_values.append(order_status)
                            status_changed = True
                            logger.debug(f"для заказа {order_id}: статус будет обновлен с '{old_status}' на '{order_status}'")
                        
                        if delivery_status and delivery_status != old_delivery_status:
                            update_fields.append('delivery_status = ?')
                            update_values.append(delivery_status)
                            if old_delivery_status and old_delivery_status != delivery_status:
                                status_changed = True
                            logger.debug(f"для заказа {order_id}: доставка будет обновлена с '{old_delivery_status}' на '{delivery_status}'")
                        
                        if not update_fields:
                            logger.debug(f"для заказа {order_id}: НЕТ ИЗМЕНЕНИЙ - статусы не обновляются")
                        
                        # Обновляем дату изменения статуса
                        # ВАЖНО: status_date обновляется только если статус меняется на "Доставлен" впервые
                        # или если его еще нет
                        if status_changed:
                            # Проверяем, есть ли уже status_date
                            cursor.execute('SELECT status_date FROM orders WHERE id = ?', (order_id,))
                            existing_status_date = cursor.fetchone()
                            existing_date = None
                            if existing_status_date:
                                if hasattr(existing_status_date, 'keys'):
                                    existing_date = existing_status_date['status_date'] if 'status_date' in existing_status_date.keys() else None
                                else:
                                    existing_date = existing_status_date[0] if len(existing_status_date) > 0 else None
                            
                            # Если статус меняется на "Доставлен" и status_date еще не установлен, устанавливаем его
                            # Если status_date уже есть, не обновляем его (сохраняем дату первого появления статуса)
                            if order_status == 'Доставлен' and not existing_date:
                                update_fields.append('status_date = ?')
                                update_values.append(datetime.datetime.now().strftime('%Y-%m-%d'))
                            elif order_status != 'Доставлен':
                                # Для других статусов обновляем status_date
                                update_fields.append('status_date = ?')
                                update_values.append(datetime.datetime.now().strftime('%Y-%m-%d'))
                        
                        # Автоматически устанавливаем срок хранения при статусе "Доставлен"
                        if order_status == 'Доставлен' and status_changed:
                            # Проверяем, не установлен ли уже storage_period
                            cursor.execute('SELECT storage_period FROM orders WHERE id = ?', (order_id,))
                            current_storage = cursor.fetchone()
                            current_storage_period = None
                            if current_storage:
                                if hasattr(current_storage, 'keys'):
                                    current_storage_period = current_storage['storage_period'] if 'storage_period' in current_storage.keys() else None
                                else:
                                    current_storage_period = current_storage[0] if len(current_storage) > 0 else None
                            
                            # Если срок хранения не установлен И не передан вручную в запросе, устанавливаем его автоматически
                            # Проверяем, не передан ли storage_period в запросе (если передан - значит пользователь вручную установил)
                            storage_period_from_request = request.args.get('storage_period')
                            if not current_storage_period and (storage_period_from_request is None or storage_period_from_request == ''):
                                storage_deadline = None
                                
                                # Если СДЭК предоставил дату срока хранения, используем её
                                if storage_expiration_date:
                                    try:
                                        # Парсим дату из ответа СДЭК (может быть в разных форматах)
                                        if isinstance(storage_expiration_date, str):
                                            # Пытаемся распарсить ISO формат или другие форматы
                                            if 'T' in storage_expiration_date:
                                                storage_deadline = storage_expiration_date.split('T')[0]
                                            else:
                                                storage_deadline = storage_expiration_date[:10]
                                        else:
                                            # Если это уже объект даты, конвертируем в строку
                                            storage_deadline = str(storage_expiration_date)[:10]
                                        logger.debug(f"Используем срок хранения из API СДЭК для заказа {order_id}: {storage_deadline}")
                                    except Exception as date_parse_error:
                                        logger.warning(f"Ошибка парсинга даты срока хранения от СДЭК: {date_parse_error}")
                                
                                # Если СДЭК не предоставил дату, используем дату доставки + 7 дней
                                if not storage_deadline:
                                    # Получаем дату доставки (status_date - когда статус изменился на "Доставлен")
                                    cursor.execute('SELECT status_date FROM orders WHERE id = ?', (order_id,))
                                    status_date_row = cursor.fetchone()
                                    delivery_date = None
                                    
                                    if status_date_row:
                                        if hasattr(status_date_row, 'keys'):
                                            status_date_str = status_date_row['status_date'] if 'status_date' in status_date_row.keys() else None
                                        else:
                                            status_date_str = status_date_row[0] if len(status_date_row) > 0 else None
                                        
                                        if status_date_str:
                                            try:
                                                if isinstance(status_date_str, str):
                                                    delivery_date = datetime.datetime.strptime(status_date_str[:10], '%Y-%m-%d').date()
                                                else:
                                                    delivery_date = status_date_str
                                            except:
                                                pass
                                    
                                    # Если не удалось определить дату доставки, используем сегодня (fallback)
                                    if not delivery_date:
                                        delivery_date = datetime.date.today()
                                        logger.debug(f"Не удалось определить дату доставки для заказа {order_id}, используем сегодня")
                                    
                                    # Срок хранения = дата доставки + 7 дней
                                    storage_deadline = (delivery_date + datetime.timedelta(days=7)).strftime('%Y-%m-%d')
                                    logger.debug(f"Установлен расчетный срок хранения для заказа {order_id}: {storage_deadline} (дата доставки {delivery_date} + 7 дней)")
                                
                                update_fields.append('storage_period = ?')
                                update_values.append(storage_deadline)
                        
                        # При изменении статуса на "Получен" удаляем уведомления о сроке хранения и очищаем срок хранения
                        if order_status == 'Получен' and status_changed:
                            cursor.execute('''
                                DELETE FROM order_notifications 
                                WHERE order_id = ? AND message LIKE '%срок хранения%'
                            ''', (order_id,))
                            # Очищаем срок хранения, так как заказ уже получен
                            cursor.execute('''
                                UPDATE orders SET storage_period = NULL WHERE id = ?
                            ''', (order_id,))
                            logger.debug(f"Удалены уведомления о сроке хранения и очищен срок хранения для заказа {order_id}")
                        
                        if update_fields:
                            update_values.append(order_id)
                            cursor.execute(
                                f"UPDATE orders SET {', '.join(update_fields)} WHERE id = ?",
                                update_values
                            )
                            conn.commit()
                            
                            # Создаем уведомление только при смене на ключевые статусы: "Доставлен" или "Получен"
                            key_statuses = ['Доставлен', 'Получен']
                            should_notify = status_changed and order_status and order_status in key_statuses
                            
                            logger.debug(f"уведомление для заказа {order_id}: status_changed={status_changed}, order_status={order_status}, should_notify={should_notify}")
                            
                            if should_notify:
                                # Проверяем, есть ли уже таблица order_notifications
                                cursor.execute('''
                                    SELECT name FROM sqlite_master 
                                    WHERE type='table' AND name='order_notifications'
                                ''')
                                table_exists = cursor.fetchone()
                                
                                if not table_exists:
                                    # Создаем таблицу если её нет
                                    cursor.execute('''
                                        CREATE TABLE order_notifications (
                                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                                            order_id INTEGER,
                                            supply_id INTEGER,
                                            notification_type TEXT,
                                            status_from TEXT,
                                            status_to TEXT,
                                            delivery_status_from TEXT,
                                            delivery_status_to TEXT,
                                            message TEXT,
                                            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                                            is_read INTEGER DEFAULT 0,
                                            FOREIGN KEY (order_id) REFERENCES orders (id)
                                        )
                                    ''')
                                    conn.commit()
                                
                                # Получаем информацию о заказе для уведомления
                                cursor.execute('''
                                    SELECT o.item_number, c.login as contractor_name
                                    FROM orders o
                                    LEFT JOIN contractors c ON o.contractor_id = c.id
                                    WHERE o.id = ?
                                ''', (order_id,))
                                order_info = cursor.fetchone()
                                
                                contractor_name = order_info[1] if order_info else 'Неизвестный'
                                item_number = order_info[0] if order_info else f'#{order_id}'
                                
                                # Формируем сообщение
                                message = f"Заказ {item_number} ({contractor_name}): статус изменен"
                                if old_status != order_status:
                                    message += f" с '{old_status}' на '{order_status}'"
                                
                                # Создаем уведомление
                                cursor.execute('''
                                    INSERT INTO order_notifications 
                                    (order_id, status_from, status_to, delivery_status_from, delivery_status_to, message)
                                    VALUES (?, ?, ?, ?, ?, ?)
                                ''', (order_id, old_status, order_status, old_delivery_status, delivery_status, message))
                                conn.commit()
                                logger.debug(f"Уведомление создано для заказа {order_id}: {message}")
                        
                        conn.close()

                return jsonify({
                    'number': number,
                    'carrier': 'cdek',
                    'status': status_text,
                    'status_text': status_text,  # Дублируем для совместимости с фронтендом
                    'events': events,
                    'status_changed': status_changed
                })
            except Exception as cdek_error:
                # Если запрос к CDEK не удался, возвращаем fallback с информацией об ошибке
                logger.error(f"Ошибка CDEK API для номера {number}: {cdek_error}", exc_info=True)
                # Возвращаем ошибку вместо fallback, чтобы пользователь видел проблему
                return jsonify({
                    'number': number,
                    'carrier': 'cdek',
                    'status': 'unknown',
                    'status_text': 'unknown',
                    'error': f'Ошибка запроса к API СДЭК: {str(cdek_error)}',
                    'events': []
                }), 200  # Возвращаем 200, чтобы фронтенд мог обработать ошибку
        
        # Если Почта России - просто возвращаем информацию для ручной проверки
        elif carrier == 'russian_post':
            logger.debug(f"для {number}: Почта России - возвращаем информацию для ручной проверки")
            tracking_url = f'https://www.pochta.ru/tracking#{number}'
            return jsonify({
                'number': number,
                'carrier': 'russian_post',
                'status': 'Проверка вручную',
                'status_text': 'Проверка вручную',  # Дублируем для совместимости
                'events': [{
                    'date': '',
                    'text': 'Отслеживание Почты России - проверка вручную на сайте'
                }],
                'tracking_url': tracking_url
            })

        # Fallback: заглушка
        logger.debug(f"для {number}: переходим к fallback, carrier={carrier}")
        return jsonify({
            'number': number,
            'carrier': carrier,
            'status': 'unknown',
            'status_text': 'unknown',  # Дублируем для совместимости
            'events': []
        })
    except Exception as e:
        logger.error(f"ОБЩАЯ ОШИБКА api_tracking для {number}: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/cdek/create-order', methods=['POST'])
def api_cdek_create_order():
    """Создание заказа в СДЭК и получение номера отслеживания"""
    try:
        data = request.get_json()
        order_id = data.get('order_id')  # ID заказа в нашей системе
        
        if not order_id:
            return jsonify({'error': 'order_id is required'}), 400
        
        # Получаем данные заказа
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT o.*, 
                   c.full_name, c.phone, c.sdek, c.address,
                   c.country_id, co.name as country_name
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.id
            LEFT JOIN countries co ON c.country_id = co.id
            WHERE o.id = ?
        ''', (order_id,))
        
        order_row = cursor.fetchone()
        if not order_row:
            conn.close()
            return jsonify({'error': 'Заказ не найден'}), 404
        
        # Преобразуем Row в dict
        if hasattr(order_row, 'keys'):
            order = dict(order_row)
        else:
            columns = [desc[0] for desc in cursor.description]
            order = dict(zip(columns, order_row))
        
        conn.close()
        
        # Валидация данных контрагента
        missing_fields = []
        if not order.get('full_name'):
            missing_fields.append('ФИО получателя')
        if not order.get('phone'):
            missing_fields.append('Телефон получателя')
        if not order.get('sdek'):
            missing_fields.append('Отделение СДЭК (ПВЗ)')
        
        if missing_fields:
            return jsonify({
                'error': 'Недостаточно данных для создания заказа СДЭК',
                'missing_fields': missing_fields,
                'contractor_id': order.get('contractor_id')
            }), 400
        
        # Получаем данные из запроса (габариты, вес и код ПВЗ доставки)
        length = float(data.get('length', 0))  # см
        width = float(data.get('width', 0))    # см
        height = float(data.get('height', 0))  # см
        weight = float(data.get('weight', 0))  # кг
        delivery_point_code = data.get('delivery_point')  # Код ПВЗ доставки (может быть передан из фронтенда)
        
        if not all([length > 0, width > 0, height > 0, weight > 0]):
            return jsonify({'error': 'Необходимо указать габариты (длина, ширина, высота) и вес посылки'}), 400
        
        # Получаем токен СДЭК
        if not CDEK_CLIENT_ID or not CDEK_CLIENT_SECRET:
            return jsonify({'error': 'Ключи СДЭК не настроены'}), 500
        
        token = get_cdek_access_token()
        if not token:
            return jsonify({'error': 'Не удалось получить токен авторизации СДЭК'}), 500
        
        # Подготовка данных для создания заказа в СДЭК
        # Формат согласно документации СДЭК API v2
        
        # Парсим ПВЗ из поля sdek (формат может быть разный, например "FRN2" или "ПВЗ [FRN2] ул. Мира д. 29")
        sdek_code = order.get('sdek', '').strip()
        # Извлекаем код ПВЗ (обычно в квадратных скобках или просто код)
        import re
        pvz_match = re.search(r'\[([A-Z0-9]+)\]', sdek_code)
        if pvz_match:
            pvz_code = pvz_match.group(1)
        else:
            # Если нет скобок, берем первые буквы/цифры
            pvz_match = re.match(r'^([A-Z0-9]+)', sdek_code)
            if pvz_match:
                pvz_code = pvz_match.group(1)
            else:
                pvz_code = sdek_code.split()[0] if sdek_code else ''
        
        # Нормализуем телефон (убираем пробелы, дефисы)
        phone = re.sub(r'[^\d+]', '', order.get('phone', ''))
        if not phone or len(phone) < 10:
            return jsonify({
                'error': 'Не указан корректный телефон получателя',
                'missing_field': 'phone',
                'contractor_id': order.get('contractor_id')
            }), 400
        
        if phone and not phone.startswith('+'):
            if phone.startswith('8'):
                phone = '+7' + phone[1:]
            elif phone.startswith('7'):
                phone = '+' + phone
            else:
                phone = '+7' + phone
        
        # Формируем запрос для создания заказа в СДЭК согласно API v2
        # Код ПВЗ отправления всегда SPB24
        shipment_point_code = "SPB24"
        
        # Код ПВЗ доставки: сначала пытаемся взять из запроса (если был введен в модальном окне),
        # если нет - извлекаем из поля sdek контрагента
        if not delivery_point_code:
            if pvz_code and len(pvz_code) > 0:
                delivery_point_code = pvz_code
            else:
                # Если код ПВЗ не найден, возвращаем ошибку (на фронтенде должно быть предложено ввести)
                return jsonify({
                    'error': 'Не указан код ПВЗ доставки',
                    'missing_field': 'delivery_point',
                    'contractor_id': order.get('contractor_id')
                }), 400
        
        cdek_order_data = {
            "type": 1,  # 1 - доставка, 2 - доставка со вскрытием
            "number": str(order_id),  # Номер заказа в нашей системе
            "tariff_code": 136,  # Тариф "Посылка склад-склад"
            "shipment_point": shipment_point_code,  # Код ПВЗ отправления (SPB24)
            "delivery_point": delivery_point_code,  # Код ПВЗ доставки
            "from": {
                "location": {
                    "code": 270,  # Код города Санкт-Петербург
                    "address": "пр. Юрия Гагарина 2, корп. 4",
                    "address_full": "Санкт-Петербург, пр. Юрия Гагарина 2, корп. 4"
                },
                "name": "SET99 Coins",
                "company": "SET99 Coins",
                "phone": "+79991234567"
            },
            "to": {
                "location": {
                    "code": delivery_point_code  # Код ПВЗ доставки (например, MSK1, FRN2 и т.д.)
                },
                "name": order.get('full_name', ''),
                "phone": phone
            },
            "recipient": {
                "name": order.get('full_name', ''),
                "phones": [{
                    "number": phone
                }]
            },
            "packages": [{
                "number": "1",
                "weight": int(weight * 1000),  # Вес в граммах
                "length": int(length * 10),    # Длина в мм
                "width": int(width * 10),      # Ширина в мм
                "height": int(height * 10),    # Высота в мм
                "items": [{
                    "name": "ГРЗ",
                    "ware_key": str(order_id),
                    "amount": 1,
                    "cost": int(float(order.get('total_amount', 0)) * 100),  # Стоимость в копейках
                    "weight": int(weight * 1000),  # Вес в граммах
                    "payment": {
                        "value": 0
                    }
                }]
            }]
        }
        
        # Отправляем запрос на создание заказа в СДЭК
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
        
        # Пробуем сначала прод, потом песочницу
        url = CDEK_API_URL + 'orders'
        try:
            logger.debug(f"Отправляем запрос на создание заказа СДЭК: {url}")
            logger.debug(f"Данные заказа: {json.dumps(cdek_order_data, ensure_ascii=False, indent=2)}")
            
            r = requests.post(url, headers=headers, json=cdek_order_data, timeout=30)
            logger.debug(f"Ответ СДЭК, статус: {r.status_code}")
            
            if r.status_code == 401:
                # Пробуем песочницу
                url = CDEK_API_URL_SANDBOX + 'orders'
                r = requests.post(url, headers=headers, json=cdek_order_data, timeout=30)
                logger.debug(f"Ответ СДЭК (sandbox), статус: {r.status_code}")
            
            # Статусы 200, 201, 202 - успешные (202 = Accepted - заказ принят, но может быть еще в обработке)
            if r.status_code not in [200, 201, 202]:
                error_text = r.text[:1000] if r.text else 'Неизвестная ошибка'
                logger.error(f"Ошибка создания заказа СДЭК: {r.status_code}")
                logger.error(f"Полный текст ошибки: {error_text}")
                try:
                    error_json = r.json()
                    logger.error(f"JSON ошибки: {json.dumps(error_json, ensure_ascii=False, indent=2)}")
                    # Извлекаем понятное сообщение об ошибке
                    if isinstance(error_json, dict):
                        error_message = error_json.get('message') or error_json.get('error') or error_json.get('error_description') or error_text
                    else:
                        error_message = error_text
                except:
                    error_message = error_text
                
                return jsonify({
                    'error': f'Ошибка создания заказа в СДЭК (код {r.status_code})',
                    'details': error_message,
                    'full_response': error_text[:500]  # Первые 500 символов для отладки
                }), r.status_code
            
            cdek_response = r.json()
            logger.debug(f"Ответ СДЭК: {json.dumps(cdek_response, ensure_ascii=False, indent=2)}")
            
            # Извлекаем номер отслеживания из ответа
            # API CDEK может возвращать данные в разных форматах
            tracking_number = None
            
            # Вариант 1: entity.cdek_number или entity.number
            if 'entity' in cdek_response:
                entity = cdek_response['entity']
                if isinstance(entity, dict):
                    tracking_number = entity.get('cdek_number') or entity.get('number') or entity.get('tracking_number')
                elif isinstance(entity, list) and len(entity) > 0:
                    # Если entity - массив, берем первый элемент
                    first_entity = entity[0]
                    if isinstance(first_entity, dict):
                        tracking_number = first_entity.get('cdek_number') or first_entity.get('number') or first_entity.get('tracking_number')
            
            # Вариант 2: напрямую в корне ответа
            if not tracking_number:
                tracking_number = cdek_response.get('cdek_number') or cdek_response.get('number') or cdek_response.get('tracking_number')
            
            # Вариант 3: в requests (если ответ в формате с requests)
            if not tracking_number and 'requests' in cdek_response:
                requests_list = cdek_response['requests']
                if isinstance(requests_list, list) and len(requests_list) > 0:
                    first_request = requests_list[0]
                    if isinstance(first_request, dict):
                        entity = first_request.get('entity')
                        if isinstance(entity, dict):
                            tracking_number = entity.get('cdek_number') or entity.get('number') or entity.get('tracking_number')
            
            logger.debug(f"Извлеченный номер отслеживания: {tracking_number}")
            
            # Если статус 202 (Accepted) и нет номера отслеживания, но есть UUID - 
            # заказ принят, но еще обрабатывается. Номер отслеживания будет доступен позже.
            cdek_uuid = None
            if r.status_code == 202:
                if 'entity' in cdek_response:
                    entity = cdek_response['entity']
                    if isinstance(entity, dict):
                        cdek_uuid = entity.get('uuid')
                        logger.info(f"Заказ принят (202), UUID: {cdek_uuid}, но номер отслеживания еще не доступен")
                    elif isinstance(entity, list) and len(entity) > 0:
                        first_entity = entity[0]
                        if isinstance(first_entity, dict):
                            cdek_uuid = first_entity.get('uuid')
                            logger.info(f"Заказ принят (202), UUID: {cdek_uuid}, но номер отслеживания еще не доступен")
            
            # Сохраняем номер отслеживания, UUID и габариты в наш заказ
            # Сначала получаем UUID из ответа, если есть
            cdek_order_uuid = None
            if 'entity' in cdek_response:
                entity = cdek_response['entity']
                if isinstance(entity, dict):
                    cdek_order_uuid = entity.get('uuid')
                elif isinstance(entity, list) and len(entity) > 0:
                    first_entity = entity[0]
                    if isinstance(first_entity, dict):
                        cdek_order_uuid = first_entity.get('uuid')
            
            if tracking_number or cdek_order_uuid:
                conn = get_db_connection()
                cursor = conn.cursor()
                
                # Сохраняем номер отслеживания и UUID
                if tracking_number and cdek_order_uuid:
                    cursor.execute('''
                        UPDATE orders 
                        SET tracking_number = ?, delivery_address = COALESCE(delivery_address, '') || ' | CDEK_UUID: ' || ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    ''', (tracking_number, cdek_order_uuid, order_id))
                elif tracking_number:
                    cursor.execute('''
                        UPDATE orders 
                        SET tracking_number = ?, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    ''', (tracking_number, order_id))
                elif cdek_order_uuid:
                    # Сохраняем только UUID, если tracking_number еще нет
                    cursor.execute('''
                        UPDATE orders 
                        SET delivery_address = COALESCE(delivery_address, '') || ' | CDEK_UUID: ' || ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    ''', (cdek_order_uuid, order_id))
                
                # Сохраняем габариты в поле delivery_address или в notes (временно)
                # В будущем можно добавить отдельные поля для габаритов
                dimensions_str = f"{length}x{width}x{height} см, {weight} кг"
                cursor.execute('''
                    UPDATE orders 
                    SET delivery_address = COALESCE(delivery_address, '') || ' | Габариты: ' || ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (dimensions_str, order_id))
                
                conn.commit()
                conn.close()
                logger.info(f"Номер отслеживания {tracking_number} и габариты сохранены в заказ {order_id}")
            
            # Подготавливаем ответ
            response_data = {
                'success': True,
                'order_id': order_id,
                'tracking_number': tracking_number,
                'cdek_response': cdek_response
            }
            
            # Добавляем UUID если есть
            if 'entity' in cdek_response:
                entity = cdek_response['entity']
                if isinstance(entity, dict):
                    response_data['cdek_order_uuid'] = entity.get('uuid')
                elif isinstance(entity, list) and len(entity) > 0:
                    first_entity = entity[0]
                    if isinstance(first_entity, dict):
                        response_data['cdek_order_uuid'] = first_entity.get('uuid')
            
            # Если tracking_number не найден, добавляем предупреждение
            if not tracking_number:
                if r.status_code == 202 and cdek_uuid:
                    response_data['warning'] = f'Заказ CDEK принят (UUID: {cdek_uuid}), но номер отслеживания еще не доступен. Заказ находится в обработке. Попробуйте обновить статус позже.'
                    response_data['cdek_uuid'] = cdek_uuid
                    response_data['status'] = 'accepted'
                    logger.info(f"Заказ CDEK принят (202), UUID: {cdek_uuid}, но номер отслеживания еще не доступен")
                else:
                    response_data['warning'] = 'Номер отслеживания не найден в ответе CDEK. Проверьте консоль сервера для деталей.'
                    logger.warning(f"Номер отслеживания не найден в ответе CDEK для заказа {order_id}")
                    logger.debug(f"Структура ответа: {json.dumps(cdek_response, ensure_ascii=False, indent=2)}")
            
            return jsonify(response_data)
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка запроса к СДЭК: {e}", exc_info=True)
            return jsonify({
                'error': f'Ошибка при запросе к API СДЭК: {str(e)}'
            }), 500
        
    except Exception as e:
        logger.error(f"Ошибка API create CDEK order: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/cdek/print-label/<int:order_id>', methods=['GET'])
def api_cdek_print_label(order_id):
    """Получение этикетки СДЭК для печати через API CDEK"""
    try:
        import requests
        import re
        
        # Получаем данные заказа
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT o.*, 
                   c.full_name, c.phone, c.sdek, c.address,
                   co.name as country_name
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.id
            LEFT JOIN countries co ON c.country_id = co.id
            WHERE o.id = ?
        ''', (order_id,))
        
        order_row = cursor.fetchone()
        if not order_row:
            conn.close()
            return jsonify({'error': 'Заказ не найден'}), 404
        
        # Преобразуем Row в dict
        if hasattr(order_row, 'keys'):
            order = dict(order_row)
        else:
            columns = [desc[0] for desc in cursor.description]
            order = dict(zip(columns, order_row))
        
        conn.close()
        
        tracking_number = order.get('tracking_number', '')
        delivery_address = order.get('delivery_address', '')
        
        # Извлекаем UUID из delivery_address, если сохранен
        cdek_uuid = None
        if delivery_address and 'CDEK_UUID:' in delivery_address:
            uuid_match = re.search(r'CDEK_UUID:\s*([a-f0-9\-]+)', delivery_address, re.IGNORECASE)
            if uuid_match:
                cdek_uuid = uuid_match.group(1)
        
        # Если нет UUID и нет tracking_number - возвращаем ошибку
        if not tracking_number and not cdek_uuid:
            return jsonify({'error': 'У заказа нет номера отслеживания СДЭК или UUID заказа'}), 400
        
        # Пытаемся получить этикетку через CDEK API
        # Если есть UUID - используем его, иначе tracking_number
        order_identifier = cdek_uuid if cdek_uuid else tracking_number
        
        # Получаем токен авторизации
        token = get_cdek_access_token()
        if not token:
            # Если не удалось получить токен, используем HTML генерацию
            logger.warning("Не удалось получить токен CDEK, используем HTML генерацию")
            label_html = generate_cdek_label_html(order)
            return label_html, 200, {'Content-Type': 'text/html; charset=utf-8'}
        
        # Пробуем получить этикетку через CDEK API
        # CDEK API v2: POST /orders/{uuid}/labels или GET для получения информации
        # Используем endpoint для получения информации о заказе, затем этикетки
        headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
        
        # Сначала получаем информацию о заказе по tracking_number или UUID
        if cdek_uuid:
            # Используем UUID для получения этикетки
            url = CDEK_API_URL + f'orders/{cdek_uuid}'
            try:
                r = requests.get(url, headers=headers, timeout=30)
                if r.status_code == 401:
                    url = CDEK_API_URL_SANDBOX + f'orders/{cdek_uuid}'
                    r = requests.get(url, headers=headers, timeout=30)
                
                if r.status_code == 200:
                    order_info = r.json()
                    # Получаем этикетку
                    label_url = CDEK_API_URL + f'orders/{cdek_uuid}/labels'
                    try:
                        label_r = requests.post(label_url, headers=headers, json={'format': 'A6'}, timeout=30)
                        if label_r.status_code == 401:
                            label_url = CDEK_API_URL_SANDBOX + f'orders/{cdek_uuid}/labels'
                            label_r = requests.post(label_url, headers=headers, json={'format': 'A6'}, timeout=30)
                        
                        if label_r.status_code == 200:
                            # CDEK возвращает PDF в base64 или как бинарные данные
                            content_type = label_r.headers.get('Content-Type', '')
                            if 'application/pdf' in content_type:
                                from flask import Response
                                return Response(
                                    label_r.content,
                                    mimetype='application/pdf',
                                    headers={'Content-Disposition': f'inline; filename=cdek_label_{order_id}.pdf'}
                                )
                            elif 'application/json' in content_type:
                                # Возможно, это base64 строка
                                label_data = label_r.json()
                                if 'entity' in label_data and isinstance(label_data['entity'], list):
                                    for item in label_data['entity']:
                                        if 'url' in item:
                                            # Если есть URL, редиректим на него
                                            return redirect(item['url'])
                                        elif 'base64' in item:
                                            import base64
                                            pdf_data = base64.b64decode(item['base64'])
                                            from flask import Response
                                            return Response(
                                                pdf_data,
                                                mimetype='application/pdf',
                                                headers={'Content-Disposition': f'inline; filename=cdek_label_{order_id}.pdf'}
                                            )
                    except Exception as e:
                        logger.error(f"Ошибка получения этикетки через API: {e}", exc_info=True)
            except Exception as e:
                logger.error(f"Ошибка получения информации о заказе через API: {e}", exc_info=True)
        
        # Если не удалось получить через API, используем HTML генерацию
        logger.info("Используем HTML генерацию этикетки")
        label_html = generate_cdek_label_html(order)
        return label_html, 200, {'Content-Type': 'text/html; charset=utf-8'}
        
    except Exception as e:
        logger.error(f"Ошибка генерации бланка СДЭК: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        # В случае ошибки возвращаем HTML версию
        try:
            label_html = generate_cdek_label_html(order)
            return label_html, 200, {'Content-Type': 'text/html; charset=utf-8'}
        except:
            return jsonify({'error': str(e)}), 500

def generate_cdek_label_html(order):
    """Генерация HTML бланка СДЭК 150x100мм для печати"""
    import datetime
    
    tracking_number = order.get('tracking_number', '')
    recipient_name = order.get('full_name', '')
    recipient_phone = order.get('phone', '')
    recipient_address = order.get('sdek', '')
    
    # Извлекаем номер из tracking_number (например, из "10180308568" берем последние 4 цифры)
    order_number = tracking_number[-4:] if len(tracking_number) >= 4 else tracking_number
    
    # Получаем габариты из delivery_address (если сохранены)
    import re
    dimensions = '—'
    weight_str = '0.00'
    if order.get('delivery_address') and 'Габариты:' in order.get('delivery_address', ''):
        try:
            dims_match = re.search(r'Габариты:\s*([\d.]+)x([\d.]+)x([\d.]+)\s*см,\s*([\d.]+)\s*кг', order.get('delivery_address', ''))
            if dims_match:
                dimensions = f"{dims_match.group(1)} х {dims_match.group(2)} х {dims_match.group(3)}"
                weight_str = dims_match.group(4)
        except:
            pass
    
    # Форматируем дату
    now = datetime.datetime.now()
    date_str = now.strftime('%d.%m.%Y %H:%M:%S')
    
    # Генерируем штрих-код (используем номер отслеживания)
    # Для реального штрих-кода нужна библиотека, пока используем текст
    barcode_text = tracking_number
    
    html = f'''<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Бланк СДЭК - {tracking_number}</title>
    <style>
        @page {{
            size: 100mm 150mm; /* Ширина x Высота */
            margin: 0;
        }}
        body {{
            width: 100mm;
            height: 150mm;
            margin: 0;
            padding: 3mm;
            font-family: Arial, sans-serif;
            font-size: 10pt;
            box-sizing: border-box;
        }}
        .label-container {{
            width: 100%;
            height: 100%;
            border: 1px solid #000;
            padding: 2mm;
            box-sizing: border-box;
        }}
        .header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 3mm;
        }}
        .barcode-vertical {{
            writing-mode: vertical-lr;
            text-orientation: upright;
            font-size: 8pt;
            font-weight: bold;
            letter-spacing: 2px;
        }}
        .order-number {{
            font-size: 24pt;
            font-weight: bold;
        }}
        .section {{
            margin-bottom: 3mm;
        }}
        .section-title {{
            font-weight: bold;
            margin-bottom: 1mm;
            font-size: 9pt;
        }}
        .section-content {{
            font-size: 8pt;
            line-height: 1.3;
        }}
        .package-info {{
            display: flex;
            flex-wrap: wrap;
            gap: 5mm;
            margin: 2mm 0;
            font-size: 8pt;
        }}
        .package-info span {{
            margin-right: 3mm;
        }}
        .barcode-horizontal {{
            text-align: center;
            margin: 2mm 0;
            font-size: 12pt;
            font-weight: bold;
            letter-spacing: 1px;
            border: 1px solid #000;
            padding: 2mm;
        }}
        .footer {{
            display: flex;
            justify-content: space-between;
            align-items: flex-end;
            margin-top: 2mm;
            font-size: 7pt;
        }}
        .cdek-logo {{
            font-weight: bold;
            font-size: 10pt;
        }}
    </style>
</head>
<body>
    <div class="label-container">
        <div class="header">
            <div class="barcode-vertical">{barcode_text}</div>
            <div class="order-number">{order_number}</div>
        </div>
        
        <div class="section">
            <div class="section-title">Получатель</div>
            <div class="section-content">
                {recipient_address}<br>
                Тел. {recipient_phone}<br>
                {recipient_name} (CDEK ID)
            </div>
        </div>
        
        <div class="section">
            <div class="section-title">Отправитель</div>
            <div class="section-content">
                Санкт-Петербург<br>
                "БУБОРГ" ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ
            </div>
        </div>
        
        <div class="section">
            <div class="package-info">
                <span>№ места 1</span>
                <span>Всего мест 1</span>
                <span>Вес, кг {weight_str}</span>
                <span>Габариты, см {dimensions}</span>
                <span>Тариф Посылка склад-склад</span>
            </div>
        </div>
        
        <div class="section">
            <div class="section-content">
                № ИМ {tracking_number}
            </div>
            <div class="barcode-horizontal">
                [ITM]{barcode_text}
            </div>
            <div class="section-content">
                ПВЗ {recipient_address}
            </div>
        </div>
        
        <div class="footer">
            <div>{date_str} NewSelfcare</div>
            <div class="cdek-logo">СДЭК</div>
        </div>
    </div>
</body>
</html>'''
    
    return html

@app.route('/api/tracking/check-all', methods=['POST'])
def api_tracking_check_all():
    """Автоматическая проверка статусов всех активных заказов (вызывается каждый час)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все заказы со статусами от "Готов к отправке" по "Доставлен" с номерами отслеживания
        # Проверяем только те, которые еще не получены покупателем
        # Заказы со статусом "Получен" уже доставлены и не требуют проверки
        cursor.execute('''
            SELECT id, tracking_number, status
            FROM orders
            WHERE tracking_number IS NOT NULL 
              AND tracking_number != ''
              AND status IN ('Готов к отправке', 'В пути', 'Доставлен')
        ''')
        
        active_orders = cursor.fetchall()
        conn.close()
        
        checked_count = 0
        updated_count = 0
        
        for order in active_orders:
            order_id = order[0]
            tracking_number = order[1]
            
            if tracking_number:
                # Вызываем напрямую функцию проверки через внутренний запрос
                with app.test_request_context(f'/api/tracking?number={tracking_number}&order_id={order_id}'):
                    response = api_tracking()
                    if hasattr(response, 'get_json'):
                        data = response.get_json()
                        if data.get('status_changed'):
                            updated_count += 1
                checked_count += 1
        
        return jsonify({
            'success': True,
            'checked': checked_count,
            'updated': updated_count
        })
        
    except Exception as e:
        logger.error(f"Ошибка API check all tracking: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

# ==================== API ENDPOINTS ДЛЯ ПОСТАВОК ====================

@app.route('/api/supplies/next-number', methods=['GET'])
def api_supplies_next_number():
    """Получить следующий номер для обычной поставки (максимальный номер + 1)"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        
        # Проверяем, нужен ли номер для поставки "В пути"
        in_transit = request.args.get('in_transit', 'false').lower() == 'true'
        
        if in_transit:
            # Для поставок "В пути" - отдельная нумерация: "В пути-1", "В пути-2", ...
            cursor.execute('''
                SELECT MAX(CAST(REPLACE(supply_number, 'В пути-', '') AS INTEGER)) 
                FROM supplies 
                WHERE supply_number IS NOT NULL 
                  AND supply_number != '' 
                  AND supply_number LIKE 'В пути-%'
            ''')
            
            result = cursor.fetchone()
            max_number = result[0] if result and result[0] is not None else 0
            next_number = f'В пути-{max_number + 1}'
        else:
            # Для обычных поставок - находим максимальный номер (только числовые номера)
            # Исключаем: Legacy, буквенные номера, комиссионные, под реализацию, "В пути-"
            # Займы НЕ исключаем, так как это обычные поставки с особым способом оплаты
            cursor.execute('''
                SELECT MAX(CAST(supply_number AS INTEGER)) 
                FROM supplies 
                WHERE supply_number IS NOT NULL 
                  AND supply_number != '' 
                  AND supply_number GLOB '[0-9]*'
                  AND supply_number NOT LIKE 'В пути-%'
                  AND (is_commission = 0 OR is_commission IS NULL)
                  AND (is_consignment = 0 OR is_consignment IS NULL)
            ''')
            
            result = cursor.fetchone()
            max_number = result[0] if result and result[0] is not None else 0
            next_number = str(max_number + 1)
        
        conn.close()
        return jsonify({'next_number': next_number})
        
    except Exception as e:
        logger.error(f"Ошибка API next-number: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e), 'next_number': '1'}), 500

@app.route('/api/supplies', methods=['GET'])
def api_supplies():
    """Получить список всех поставок"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Убеждаемся, что новые колонки для ручных значений существуют
        ensure_supply_manual_override_columns(cursor)

        # Используем ROWID, так как id может быть NULL
        # Вычисляем остаток монет через order_items
        cursor.execute('''
            SELECT 
                s.ROWID as id, s.supply_number, s.supplier_id, s.purchase_date, s.total_coins, s.total_amount,
                s.is_loan, s.loan_amount, s.is_commission, s.commission_percent, s.is_consignment,
                s.is_sold_out, s.is_audit, s.break_even_date, s.reached_20_percent,
                c.login as supplier_name, c.full_name as supplier_full_name,
                COALESCE(SUM(oi.quantity), 0) as sold_coins,
                s.total_amount_manual_override, s.total_coins_manual_override
            FROM supplies s
            LEFT JOIN contractors c ON s.supplier_id = c.ROWID
            LEFT JOIN order_items oi ON s.ROWID = oi.supply_id
            GROUP BY s.ROWID, s.supply_number, s.supplier_id, s.purchase_date, s.total_coins, s.total_amount,
                     s.is_loan, s.loan_amount, s.is_commission, s.commission_percent, s.is_consignment,
                     s.is_sold_out, s.is_audit, s.break_even_date, s.reached_20_percent,
                     c.login, c.full_name,
                     s.total_amount_manual_override, s.total_coins_manual_override
            ORDER BY 
                CASE WHEN s.supply_number GLOB '[A-Za-z]*' THEN 0 ELSE 1 END,
                s.purchase_date DESC, s.ROWID DESC
        ''')
        
        supplies_data = cursor.fetchall()
        
        # Создаем таблицу уведомлений заранее
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS order_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                supply_id INTEGER,
                notification_type TEXT,
                message TEXT,
                is_read INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        ''')
        
        result = []
        negative_remaining_supplies = []
        notifications_to_insert = []  # Собираем уведомления для вставки
        
        for supply in supplies_data:
            try:
                is_row = hasattr(supply, 'keys')
                def get_value(key, index, default=None):
                    if is_row:
                        return supply[key] if key in supply.keys() else default
                    return supply[index] if len(supply) > index else default
                
                # Отладка для поставки 432
                supply_number_val = get_value('supply_number', 1, '')
                if supply_number_val == '432':
                    logger.debug(f"=== ОТЛАДКА: Поставка 432 ===")
                    logger.debug(f"ROWID (id): {get_value('id', 0)}")
                    logger.debug(f"supply_number: {supply_number_val}")
                    logger.debug(f"supplier_id в БД: {get_value('supplier_id', 2)}")
                    logger.debug(f"supplier_name (login): {get_value('supplier_name', 15)}")
                    logger.debug(f"supplier_full_name: {get_value('supplier_full_name', 16)}")
                
                # Приводим total_coins к числу, так как в БД может быть строка
                total_coins_raw = get_value('total_coins', 4)
                if total_coins_raw is None:
                    total_coins = 0
                elif isinstance(total_coins_raw, str):
                    try:
                        total_coins = int(float(total_coins_raw))
                    except (ValueError, TypeError):
                        total_coins = 0
                else:
                    total_coins = int(total_coins_raw) if total_coins_raw else 0
                
                sold_coins = get_value('sold_coins', 17, 0) or 0
                # Приводим sold_coins к числу
                if isinstance(sold_coins, str):
                    try:
                        sold_coins = int(float(sold_coins))
                    except (ValueError, TypeError):
                        sold_coins = 0
                else:
                    sold_coins = int(sold_coins) if sold_coins else 0
                
                remaining_coins = total_coins - sold_coins
                
                # Проверка на отрицательный остаток - собираем для вставки позже
                if remaining_coins < 0:
                    supply_number = supply[1] or 'Без номера'
                    negative_remaining_supplies.append({
                        'supply_number': supply_number,
                        'supply_id': supply[0],
                        'remaining_coins': remaining_coins
                    })
                    
                    # Добавляем уведомление в список для вставки
                    notifications_to_insert.append({
                        'supply_id': supply[0],
                        'supply_number': supply_number,
                        'remaining_coins': remaining_coins
                    })
                
                # Рассчитываем рентабельность только для обычных поставок
                is_loan = bool(supply[6])
                loan_amount = float(supply[7]) if supply[7] else 0.0
                is_commission = bool(supply[8])
                is_consignment = bool(get_value('is_consignment', 10, False))
                total_amount = float(get_value('total_amount', 5, 0.0) or 0.0)
                
                profitability = None
                # Исключаем из расчета рентабельности:
                # - активные займы (is_loan = 1 AND loan_amount > 0) - после погашения рассчитываем
                # - комиссионные, под реализацию
                # - поставки с нулевой или очень маленькой стоимостью (бесплатные монеты, например "R")
                # - поставки с номером "Legacy" или начинающиеся с одной буквы (кроме комиссионных)
                supply_number = supply_number_val or ''
                is_active_loan = is_loan and loan_amount > 0  # Только активные займы исключаем
                is_free_supply = total_amount <= 1.0 or supply_number == 'Legacy' or (len(supply_number) == 1 and supply_number.isalpha() and not is_commission) or supply_number in ['V1', 'R1']
                
                # Инициализируем переменные
                total_sales = 0.0
                profit = 0.0
                
                # Получаем сумму продаж из order_items для полностью оплаченных заказов
                # Это нужно для всех типов поставок (кроме активных займов)
                if not is_active_loan:
                    cursor.execute('''
                        SELECT COALESCE(SUM(oi.total_price), 0)
                        FROM order_items oi
                        LEFT JOIN orders o ON oi.order_id = o.id
                        WHERE oi.supply_id = ?
                          AND o.payment_status = 'Полностью'
                    ''', (supply[0],))
                    
                    sales_row = cursor.fetchone()
                    total_sales = float(sales_row[0]) if sales_row and sales_row[0] else 0.0
                
                # Рассчитываем прибыль и рентабельность в зависимости от типа поставки
                if is_commission:
                    # Для комиссионных: прибыль = комиссионная доля
                    commission_percent = float(supply[9]) if supply[9] else 0.0
                    profit = total_sales * (commission_percent / 100.0) if commission_percent > 0 else 0.0
                    profitability = None  # Рентабельность не рассчитывается для комиссионных
                elif is_free_supply:
                    # Для бесплатных: прибыль = выручка (так как закупка = 0)
                    profit = total_sales
                    profitability = None  # Рентабельность не рассчитывается для бесплатных
                elif not is_active_loan and not is_consignment and total_amount > 1.0:
                    # Для обычных поставок: прибыль = выручка - закупка
                    profit = total_sales - total_amount
                    profitability = (profit / total_amount) * 100 if total_amount > 0 else None
                else:
                    # Для займов и под реализацию - не рассчитываем
                    profit = 0.0
                    profitability = None
                
                # Проверяем количество проданных монет для выявления несоответствий
                cursor.execute('''
                    SELECT COALESCE(SUM(oi.quantity), 0) as sold_coins
                    FROM order_items oi
                    LEFT JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = ?
                      AND o.payment_status = 'Полностью'
                ''', (supply[0],))
                sold_coins_row = cursor.fetchone()
                sold_coins = int(sold_coins_row[0]) if sold_coins_row and sold_coins_row[0] else 0
                # total_coins уже обработан выше (строки 4476-4486), не перезаписываем
                
                # Если продано больше, чем всего в поставке - добавляем в список для уведомления
                if sold_coins > total_coins and total_coins > 0:
                    supply_number = supply_number_val or 'Без номера'
                    notifications_to_insert.append({
                        'supply_id': supply[0],
                        'supply_number': supply_number,
                        'sold_coins': sold_coins,
                        'total_coins': total_coins
                    })
                
                # Определяем тип поставки
                supply_type = 'Обычная'
                if is_active_loan:
                    supply_type = 'Займ'
                elif is_commission:
                    supply_type = 'Комиссия'
                elif is_consignment:
                    supply_type = 'Под реализацию'
                elif is_free_supply:
                    supply_type = 'Бесплатная'
                
                result.append({
                    'id': get_value('id', 0),
                    'supply_number': supply_number_val,
                    'supplier_id': get_value('supplier_id', 2),
                    'purchase_date': get_value('purchase_date', 3),
                    'total_coins': total_coins,
                    'total_amount': total_amount,
                    'total_amount_manual_override': bool(get_value('total_amount_manual_override', 18, 0)),
                    'total_coins_manual_override': bool(get_value('total_coins_manual_override', 19, 0)),
                    'is_loan': is_loan,
                    'loan_amount': get_value('loan_amount', 7),
                    'is_commission': is_commission,
                    'commission_percent': get_value('commission_percent', 9),
                    'is_consignment': is_consignment,
                    'is_sold_out': bool(get_value('is_sold_out', 11, 0)),
                    'is_audit': bool(get_value('is_audit', 12, 0)),
                    'break_even_date': get_value('break_even_date', 13),
                    'reached_20_percent': get_value('reached_20_percent', 14),
                    'supplier_name': get_value('supplier_name', 15),
                    'supplier_full_name': get_value('supplier_full_name', 16),
                    'sold_coins': sold_coins,
                    'remaining_coins': remaining_coins,
                    'total_sales': total_sales,
                    'profit': profit,
                    'profitability': round(profitability, 2) if profitability is not None else None,
                    'supply_type': supply_type
                })
            except Exception as e:
                logger.error(f"Ошибка при обработке поставки {supply[0] if len(supply) > 0 else 'неизвестно'}: {e}", exc_info=True)
                import traceback
                traceback.print_exc()
                # Продолжаем обработку остальных поставок
                continue
        
        # Вставляем уведомления после обработки всех поставок
        for notif in notifications_to_insert:
            try:
                # Определяем тип уведомления и сообщение
                if 'remaining_coins' in notif:
                    # Отрицательный остаток
                    notification_type = 'negative_remaining'
                    message = f'Поставка {notif["supply_number"]}: отрицательный остаток монет ({notif["remaining_coins"]} шт.). Требуется проверка!'
                else:
                    # Продано больше, чем всего
                    notification_type = 'inventory_needed'
                    message = f'Поставка {notif["supply_number"]}: продано {notif["sold_coins"]} монет, а всего {notif["total_coins"]} шт. Требуется инвентаризация!'
                
                # Проверяем, нет ли уже такого уведомления
                cursor.execute('''
                    SELECT id FROM order_notifications 
                    WHERE supply_id = ? AND notification_type = ? AND is_read = 0
                ''', (notif['supply_id'], notification_type))
                
                if not cursor.fetchone():
                    cursor.execute('''
                        INSERT INTO order_notifications (supply_id, notification_type, message)
                        VALUES (?, ?, ?)
                    ''', (
                        notif['supply_id'],
                        notification_type,
                        message
                    ))
            except Exception as e:
                logger.error(f"Ошибка при создании уведомления для поставки {notif['supply_id']}: {e}", exc_info=True)
                # Продолжаем обработку остальных уведомлений
                continue
        
        conn.commit()
        conn.close()
        
        # Логируем поставки с отрицательным остатком
        if negative_remaining_supplies:
            logger.warning(f"ВНИМАНИЕ! Найдено поставок с отрицательным остатком: {len(negative_remaining_supplies)}")
            for s in negative_remaining_supplies:
                logger.warning(f"  - Поставка {s['supply_number']} (ID {s['supply_id']}): остаток {s['remaining_coins']} шт.")
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка API supplies: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>', methods=['GET'])
def api_supply_detail(supply_id):
    """Получить детали поставки"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        
        # Используем ROWID, так как id может быть NULL
        cursor.execute('''
            SELECT 
                s.ROWID as id, s.supplier_id, s.supply_number, s.purchase_date, s.total_coins, s.total_amount,
                s.is_loan, s.loan_amount, s.is_commission, s.commission_percent, s.is_consignment,
                s.is_sold_out, s.is_audit, s.break_even_date, s.reached_20_percent, s.notes,
                s.total_amount_manual_override, s.total_coins_manual_override,
                c.login as supplier_name, c.full_name as supplier_full_name
            FROM supplies s
            LEFT JOIN contractors c ON s.supplier_id = c.id
            WHERE s.ROWID = ?
        ''', (supply_id,))
        
        supply = cursor.fetchone()
        
        if not supply:
            conn.close()
            return jsonify({'error': 'Поставка не найдена'}), 404
        
        # Рассчитываем рентабельность только для обычных поставок
        # Row объекты имеют метод keys(), но также поддерживают индексацию
        is_row_object = hasattr(supply, 'keys')
        
        try:
            is_loan = bool(supply['is_loan']) if is_row_object else bool(supply[6])
            loan_amount = float(supply['loan_amount']) if is_row_object else (float(supply[7]) if len(supply) > 7 and supply[7] else 0.0)
            is_commission = bool(supply['is_commission']) if is_row_object else bool(supply[8])
            if is_row_object:
                # Row объекты не имеют метода .get(), используем try/except
                try:
                    is_consignment = bool(supply['is_consignment']) if supply['is_consignment'] is not None else False
                except (KeyError, TypeError):
                    is_consignment = False
            else:
                is_consignment = bool(supply[10]) if len(supply) > 10 and supply[10] is not None else False
            total_amount = float(supply['total_amount']) if is_row_object else float(supply[5] if supply[5] else 0)
        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"Ошибка при чтении полей поставки {supply_id}: {e}", exc_info=True)
            logger.debug(f"Тип supply: {type(supply)}, is_row_object: {is_row_object}")
            if is_row_object:
                logger.debug(f"Доступные ключи: {list(supply.keys())}")
            raise
        
        profitability = None
        # Исключаем из расчета рентабельности:
        # - активные займы (is_loan = 1 AND loan_amount > 0) - после погашения рассчитываем
        # - комиссионные, под реализацию
        # - поставки с нулевой или очень маленькой стоимостью (бесплатные монеты, например "R")
        # - поставки с номером "Legacy" или начинающиеся с одной буквы (кроме комиссионных)
        supply_number = supply['supply_number'] if is_row_object else supply[2]
        is_active_loan = is_loan and loan_amount > 0  # Только активные займы исключаем
        is_free_supply = total_amount <= 1.0 or supply_number == 'Legacy' or (isinstance(supply_number, str) and len(supply_number) == 1 and supply_number.isalpha() and not is_commission) or supply_number in ['V1', 'R1']
        
        if not is_active_loan and not is_commission and not is_consignment and total_amount > 1.0 and not is_free_supply:
            # Получаем сумму продаж из order_items для полностью оплаченных заказов
            cursor.execute('''
                SELECT COALESCE(SUM(oi.total_price), 0)
                FROM order_items oi
                LEFT JOIN orders o ON oi.order_id = o.id
                WHERE oi.supply_id = ?
                  AND o.payment_status = 'Полностью'
            ''', (supply_id,))
            
            sales_row = cursor.fetchone()
            total_sales = float(sales_row[0]) if sales_row and sales_row[0] else 0.0
            profit = total_sales - total_amount
            profitability = (profit / total_amount) * 100
        
        # Обрабатываем total_coins (может быть строкой или числом)
        try:
            total_coins_raw = supply['total_coins'] if is_row_object else supply[4]
        except (KeyError, IndexError, TypeError) as e:
            logger.error(f"Ошибка доступа к total_coins для supply_id={supply_id}: {e}", exc_info=True)
            total_coins_raw = None
        
        if total_coins_raw is None:
            total_coins = 0
        elif isinstance(total_coins_raw, str):
            try:
                total_coins = int(float(total_coins_raw))
            except (ValueError, TypeError):
                total_coins = 0
        else:
            total_coins = int(total_coins_raw) if total_coins_raw else 0
        
        # Обрабатываем как Row объект или tuple
        if is_row_object:
            result = {
                'id': supply['id'],
                'supplier_id': supply['supplier_id'],
                'supply_number': supply['supply_number'],
                'purchase_date': supply['purchase_date'],
                'total_coins': total_coins,
                'total_amount': supply['total_amount'],
                'total_amount_manual_override': bool(supply['total_amount_manual_override'] or 0) if 'total_amount_manual_override' in supply.keys() else False,
                'total_coins_manual_override': bool(supply['total_coins_manual_override'] or 0) if 'total_coins_manual_override' in supply.keys() else False,
                'is_loan': is_loan,
                'loan_amount': supply['loan_amount'],
                'is_commission': is_commission,
                'commission_percent': supply['commission_percent'],
                'is_consignment': is_consignment,
                'is_sold_out': bool(supply['is_sold_out']),
                'is_audit': bool(supply['is_audit']),
                'break_even_date': supply['break_even_date'],
                'reached_20_percent': supply['reached_20_percent'],
                'notes': supply['notes'],
                'supplier_name': supply['supplier_name'],
                'supplier_full_name': supply['supplier_full_name'],
                'profitability': round(profitability, 2) if profitability is not None else None
            }
        else:
            result = {
                'id': supply[0],
                'supplier_id': supply[1],
                'supply_number': supply[2],
                'purchase_date': supply[3],
                'total_coins': total_coins,
                'total_amount': supply[5],
                'total_amount_manual_override': bool(supply[16]) if len(supply) > 16 else False,
                'total_coins_manual_override': bool(supply[17]) if len(supply) > 17 else False,
                'is_loan': bool(supply[6]),
                'loan_amount': supply[7],
                'is_commission': bool(supply[8]),
                'commission_percent': supply[9],
                'is_consignment': bool(supply[10]) if len(supply) > 10 and supply[10] is not None else False,
                'is_sold_out': bool(supply[11]) if len(supply) > 11 else False,
                'is_audit': bool(supply[12]) if len(supply) > 12 else False,
                'break_even_date': supply[13] if len(supply) > 13 else None,
                'reached_20_percent': supply[14] if len(supply) > 14 else None,
                'notes': supply[15] if len(supply) > 15 else None,
                'supplier_name': supply[18] if len(supply) > 18 else None,
                'supplier_full_name': supply[19] if len(supply) > 19 else None,
                'profitability': round(profitability, 2) if profitability is not None else None
            }
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка в api_supply_detail для supply_id={supply_id}: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies', methods=['POST'])
def api_create_supply():
    """Создать новую поставку"""
    try:
        data = request.get_json()
        
        # Проверяем обязательные поля
        supply_number = data.get('supply_number')
        if not supply_number or not supply_number.strip():
            return jsonify({'error': 'Номер поставки обязателен для заполнения'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        
        # Проверяем уникальность номера поставки
        cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_number.strip(),))
        existing = cursor.fetchone()
        if existing:
            conn.close()
            supply_id = existing['ROWID'] if hasattr(existing, 'keys') else existing[0]
            return jsonify({
                'error': f'Поставка с номером "{supply_number}" уже существует (ID: {supply_id})'
            }), 400
        
        cursor.execute('''
            INSERT INTO supplies 
            (supplier_id, supply_number, purchase_date, total_coins, total_amount,
             is_loan, loan_amount, is_commission, commission_percent, is_consignment,
             is_sold_out, is_audit, break_even_date, reached_20_percent, notes,
             total_amount_manual_override, total_coins_manual_override)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data.get('supplier_id'),
            supply_number.strip(),
            data.get('purchase_date'),
            data.get('total_coins', 0),
            data.get('total_amount', 0.00),
            data.get('is_loan', False),
            data.get('loan_amount', 0.00),
            data.get('is_commission', False),
            data.get('commission_percent', 0),
            data.get('is_consignment', False),
            data.get('is_sold_out', False),
            data.get('is_audit', False),
            data.get('break_even_date'),
            data.get('reached_20_percent'),
            data.get('notes', ''),
            1 if data.get('total_amount_manual_override') else 0,
            1 if data.get('total_coins_manual_override') else 0
        ))
        
        supply_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        logger.info(f"Создана новая поставка: {data.get('supply_number')} (ID: {supply_id})")
        
        # Автоматически рассчитываем даты, если они не заполнены
        calculate_supply_dates_auto(supply_id)
        
        return jsonify({'id': supply_id, 'message': 'Поставка создана успешно'}), 201
        
    except Exception as e:
        logger.error(f"Ошибка API create supply: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>', methods=['PUT'])
def api_update_supply(supply_id):
    """Обновить поставку"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        
        # Если изменяется номер поставки, проверяем уникальность
        if 'supply_number' in data:
            new_supply_number = data['supply_number']
            if not new_supply_number or not str(new_supply_number).strip():
                conn.close()
                return jsonify({'error': 'Номер поставки не может быть пустым'}), 400
            
            # Проверяем, не используется ли этот номер в другой поставке
            cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ? AND ROWID != ?', 
                         (str(new_supply_number).strip(), supply_id))
            existing = cursor.fetchone()
            if existing:
                conn.close()
                existing_id = existing['ROWID'] if hasattr(existing, 'keys') else existing[0]
                return jsonify({
                    'error': f'Поставка с номером "{new_supply_number}" уже существует (ID: {existing_id})'
                }), 400
        
        # Формируем список полей для обновления
        update_fields = []
        values = []
        
        for field in ['supplier_id', 'supply_number', 'purchase_date', 'total_coins', 'total_amount',
                     'is_loan', 'loan_amount', 'is_commission', 'commission_percent', 'is_consignment',
                     'is_sold_out', 'is_audit', 'break_even_date', 'reached_20_percent', 'notes',
                     'total_amount_manual_override', 'total_coins_manual_override']:
            if field in data:
                update_fields.append(f"{field} = ?")
                # Для supply_number обрезаем пробелы
                if field == 'supply_number':
                    values.append(str(data[field]).strip())
                else:
                    values.append(data[field])
        
        if update_fields:
            values.append(supply_id)
            # Используем ROWID, так как id может быть NULL
            query = f"UPDATE supplies SET {', '.join(update_fields)}, updated_at = CURRENT_TIMESTAMP WHERE ROWID = ?"
            cursor.execute(query, values)
            conn.commit()
            logger.info(f"Обновлена поставка {supply_id}: {', '.join(update_fields)}")
        
        conn.close()
        
        # Автоматически рассчитываем даты, если они не заполнены
        calculate_supply_dates_auto(supply_id)
        
        return jsonify({'message': 'Поставка обновлена успешно'})
        
    except Exception as e:
        logger.error(f"Ошибка API update supply: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>', methods=['DELETE'])
def api_delete_supply(supply_id):
    """Удалить поставку"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Получаем информацию о поставке перед удалением
        # Используем ROWID, так как id может быть NULL
        cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (supply_id,))
        supply = cursor.fetchone()
        
        if not supply:
            conn.close()
            return jsonify({'error': 'Поставка не найдена'}), 404
        
        # Удаляем поставку (каскадное удаление удалит связанные записи)
        cursor.execute('DELETE FROM supplies WHERE ROWID = ?', (supply_id,))
        conn.commit()
        conn.close()
        
        logger.info(f"Удалена поставка: {supply[0]} (ID: {supply_id})")
        return jsonify({'message': 'Поставка удалена успешно'})
        
    except Exception as e:
        logger.error(f"Ошибка API delete supply: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/coins', methods=['GET'])
def api_supply_coins(supply_id):
    """Получить монеты в поставке"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, coin_description, quantity, unit_price, total_price
            FROM supply_coins
            WHERE supply_id = ?
            ORDER BY id
        ''', (supply_id,))
        
        coins = cursor.fetchall()
        
        result = []
        for coin in coins:
            result.append({
                'id': coin[0],
                'coin_description': coin[1],
                'quantity': coin[2],
                'unit_price': coin[3],
                'total_price': coin[4]
            })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка API supply coins: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

def calculate_supply_dates_auto(supply_id, conn=None):
    """Автоматический расчет дат окупаемости и 20% прибыли для поставки (только для пустых полей)
    
    Args:
        supply_id: ID поставки (ROWID)
        conn: Опциональное соединение с БД. Если не передано, создается новое.
    """
    should_close_conn = False
    try:
        if conn is None:
            conn = get_db_connection()
            should_close_conn = True
        cursor = conn.cursor()
        
        # Получаем данные поставки
        # Используем ROWID, так как id может быть NULL
        # ОПТИМИЗАЦИЯ: получаем поля уведомлений сразу, чтобы не делать отдельные запросы
        cursor.execute('''
            SELECT total_amount, purchase_date, break_even_date, reached_20_percent,
                   notification_break_even_sent, notification_20_percent_sent
            FROM supplies
            WHERE ROWID = ?
        ''', (supply_id,))
        
        supply = cursor.fetchone()
        if not supply:
            if should_close_conn:
                conn.close()
            return False
        
        # Обрабатываем как Row объект или tuple
        if hasattr(supply, 'keys'):
            total_amount = float(supply['total_amount']) if supply['total_amount'] else 0
            current_break_even = supply['break_even_date']
            current_20_percent = supply['reached_20_percent']
            # Row объекты не поддерживают .get(), используем проверку через in
            notification_break_even_sent = (supply['notification_break_even_sent'] if 'notification_break_even_sent' in supply.keys() and supply['notification_break_even_sent'] else 0) or 0
            notification_20_percent_sent = (supply['notification_20_percent_sent'] if 'notification_20_percent_sent' in supply.keys() and supply['notification_20_percent_sent'] else 0) or 0
        else:
            total_amount = float(supply[0]) if supply[0] else 0
            current_break_even = supply[2] if len(supply) > 2 else None
            current_20_percent = supply[3] if len(supply) > 3 else None
            notification_break_even_sent = supply[4] if len(supply) > 4 else 0
            notification_20_percent_sent = supply[5] if len(supply) > 5 else 0
        
        # Если оба поля уже заполнены, ничего не делаем
        if current_break_even and current_20_percent:
            if should_close_conn:
                conn.close()
            return False
        
        # Получаем все продажи по поставке из order_items, отсортированные по дате заказа
        # Используем только полностью оплаченные заказы
        # ОПТИМИЗАЦИЯ: используем INNER JOIN вместо LEFT JOIN (быстрее, т.к. нам нужны только оплаченные заказы)
        cursor.execute('''
            SELECT DATE(o.created_at) as order_date, SUM(oi.total_price) as amount
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            WHERE oi.supply_id = ?
              AND o.payment_status = 'Полностью'
            GROUP BY DATE(o.created_at)
            ORDER BY order_date ASC
        ''', (supply_id,))
        
        sales = cursor.fetchall()
        
        break_even_date = None
        reached_20_percent_date = None
        
        if sales:
            cumulative_amount = 0.0
            target_20_percent = total_amount * 1.2  # 120% от стоимости поставки
            
            for sale in sales:
                # Обрабатываем как Row объект или tuple
                if hasattr(sale, 'keys'):
                    sale_date = sale['order_date']
                    sale_amount = float(sale['amount']) if sale['amount'] else 0.0
                else:
                    sale_date = sale[0]
                    sale_amount = float(sale[1]) if sale[1] else 0.0
                
                cumulative_amount += sale_amount
                
                # Проверяем окупаемость (100%) - только если поле пустое
                if not current_break_even and break_even_date is None and cumulative_amount >= total_amount:
                    break_even_date = sale_date
                
                # Проверяем достижение 20% прибыли (120%) - только если поле пустое
                if not current_20_percent and reached_20_percent_date is None and cumulative_amount >= target_20_percent:
                    reached_20_percent_date = sale_date
                    break  # Достигли цели, дальше не считаем
        
        # Обновляем только пустые поля
        update_fields = []
        update_values = []
        
        # Проверяем, нужно ли отправить уведомление об окупаемости
        if not current_break_even and break_even_date:
            update_fields.append('break_even_date = ?')
            update_values.append(break_even_date)
            # ОПТИМИЗАЦИЯ: используем уже полученное значение notification_break_even_sent вместо отдельного запроса
            if not notification_break_even_sent:
                update_fields.append('notification_break_even_sent = ?')
                update_values.append(1)
        
        # Проверяем, нужно ли отправить уведомление о достижении 20% прибыли
        if not current_20_percent and reached_20_percent_date:
            update_fields.append('reached_20_percent = ?')
            update_values.append(reached_20_percent_date)
            # ОПТИМИЗАЦИЯ: используем уже полученное значение notification_20_percent_sent вместо отдельного запроса
            if not notification_20_percent_sent:
                update_fields.append('notification_20_percent_sent = ?')
                update_values.append(1)
        
        if update_fields:
            update_values.append(supply_id)
            # Используем ROWID, так как id может быть NULL
            query = f"UPDATE supplies SET {', '.join(update_fields)}, updated_at = CURRENT_TIMESTAMP WHERE ROWID = ?"
            cursor.execute(query, update_values)
            # Коммитим только если передано соединение (в батч-режиме коммит будет общий)
            if should_close_conn:
                conn.commit()
        
        if should_close_conn:
            conn.close()
        
        return True
        
    except Exception as e:
        logger.error(f"Ошибка автоматического расчета дат для поставки {supply_id}: {e}", exc_info=True)
        if should_close_conn and conn:
            try:
                conn.close()
            except:
                pass
        return False

@app.route('/api/supplies/<int:supply_id>/calculate-dates', methods=['POST'])
def api_calculate_supply_dates(supply_id):
    """Рассчитать даты окупаемости и 20% прибыли для поставки"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Получаем данные поставки
        cursor.execute('''
            SELECT total_amount, purchase_date
            FROM supplies
            WHERE id = ?
        ''', (supply_id,))
        
        supply = cursor.fetchone()
        if not supply:
            conn.close()
            return jsonify({'error': 'Поставка не найдена'}), 404
        
        total_amount = float(supply[0])
        purchase_date = supply[1]
        
        # Получаем все продажи по поставке, отсортированные по дате
        cursor.execute('''
            SELECT order_date, amount
            FROM supply_sales
            WHERE supply_id = ?
            ORDER BY order_date ASC
        ''', (supply_id,))
        
        sales = cursor.fetchall()
        
        break_even_date = None
        reached_20_percent_date = None
        
        if sales:
            cumulative_amount = 0.0
            target_20_percent = total_amount * 1.2  # 120% от стоимости поставки
            
            for sale_date, sale_amount in sales:
                cumulative_amount += float(sale_amount)
                
                # Проверяем окупаемость (100%)
                if break_even_date is None and cumulative_amount >= total_amount:
                    break_even_date = sale_date
                
                # Проверяем достижение 20% прибыли (120%)
                if reached_20_percent_date is None and cumulative_amount >= target_20_percent:
                    reached_20_percent_date = sale_date
                    break  # Достигли цели, дальше не считаем
        
        # Обновляем даты в базе данных ТОЛЬКО для пустых полей
        # Получаем текущие значения дат
        cursor.execute('''
            SELECT break_even_date, reached_20_percent
            FROM supplies
            WHERE id = ?
        ''', (supply_id,))
        
        current_dates = cursor.fetchone()
        current_break_even = current_dates[0] if current_dates else None
        current_20_percent = current_dates[1] if current_dates else None
        
        # Обновляем только пустые поля
        update_fields = []
        update_values = []
        
        # Проверяем, нужно ли отправить уведомление об окупаемости
        notification_break_even_needed = False
        if not current_break_even and break_even_date:
            update_fields.append('break_even_date = ?')
            update_values.append(break_even_date)
            # Проверяем, не было ли уже отправлено уведомление
            # Используем ROWID, так как id может быть NULL
            cursor.execute('SELECT notification_break_even_sent FROM supplies WHERE ROWID = ?', (supply_id,))
            notification_sent = cursor.fetchone()
            if not notification_sent or not notification_sent[0]:
                notification_break_even_needed = True
                update_fields.append('notification_break_even_sent = ?')
                update_values.append(1)
        
        # Проверяем, нужно ли отправить уведомление о достижении 20% прибыли
        notification_20_percent_needed = False
        if not current_20_percent and reached_20_percent_date:
            update_fields.append('reached_20_percent = ?')
            update_values.append(reached_20_percent_date)
            # Проверяем, не было ли уже отправлено уведомление
            # Используем ROWID, так как id может быть NULL
            cursor.execute('SELECT notification_20_percent_sent FROM supplies WHERE ROWID = ?', (supply_id,))
            notification_sent = cursor.fetchone()
            if not notification_sent or not notification_sent[0]:
                notification_20_percent_needed = True
                update_fields.append('notification_20_percent_sent = ?')
                update_values.append(1)
        
        if update_fields:
            update_values.append(supply_id)
            # Используем ROWID, так как id может быть NULL
            query = f"UPDATE supplies SET {', '.join(update_fields)}, updated_at = CURRENT_TIMESTAMP WHERE ROWID = ?"
            cursor.execute(query, update_values)
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'break_even_date': break_even_date,
            'reached_20_percent_date': reached_20_percent_date,
            'total_sales': sum(float(sale[1]) for sale in sales),
            'target_amount': total_amount,
            'target_20_percent': target_20_percent
        })
        
    except Exception as e:
        logger.error(f"Ошибка API calculate supply dates: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/coins-stats', methods=['GET'])
def api_supply_coins_stats(supply_id):
    """Получить статистику монет по поставке"""
    try:
        conn = sqlite3.connect(DATABASE)
        cursor = conn.cursor()
        
        # Получаем общее количество монет в поставке
        # Используем ROWID, так как id может быть NULL
        cursor.execute('''
            SELECT total_coins
            FROM supplies
            WHERE ROWID = ?
        ''', (supply_id,))
        
        supply = cursor.fetchone()
        if not supply:
            conn.close()
            return jsonify({'error': 'Поставка не найдена'}), 404
        
        # Обрабатываем total_coins (может быть строкой или числом)
        total_coins_raw = supply[0]
        if total_coins_raw is None:
            total_coins = 0
        elif isinstance(total_coins_raw, str):
            try:
                total_coins = int(float(total_coins_raw))
            except (ValueError, TypeError):
                total_coins = 0
        else:
            total_coins = int(total_coins_raw) if total_coins_raw else 0
        
        # Получаем количество проданных монет из order_items для полностью оплаченных заказов
        cursor.execute('''
            SELECT COALESCE(SUM(oi.quantity), 0) as sold_coins
            FROM order_items oi
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE oi.supply_id = ?
              AND o.payment_status = 'Полностью'
        ''', (supply_id,))
        
        sold_result = cursor.fetchone()
        sold_coins = sold_result[0] if sold_result else 0
        
        # Вычисляем оставшиеся монеты
        remaining_coins = max(0, total_coins - sold_coins)
        
        # Проверяем на несоответствие: продано больше, чем всего в поставке
        needs_inventory = sold_coins > total_coins and total_coins > 0
        
        conn.close()
        
        return jsonify({
            'total_coins': total_coins,
            'sold_coins': sold_coins,
            'remaining_coins': remaining_coins,
            'needs_inventory': needs_inventory
        })
        
    except Exception as e:
        logger.error(f"Ошибка API supply coins stats: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/loan-info', methods=['GET'])
def api_supply_loan_info(supply_id):
    """Получить информацию о займе по поставке с расчетом остатка"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем данные поставки
        # Используем ROWID, так как id может быть NULL
        cursor.execute('''
            SELECT loan_amount, is_loan
            FROM supplies
            WHERE ROWID = ?
        ''', (supply_id,))
        
        supply = cursor.fetchone()
        if not supply:
            conn.close()
            return jsonify({'error': 'Поставка не найдена'}), 404
        
        loan_amount = float(supply[0]) if supply[0] else 0.0
        is_loan = bool(supply[1])
        
        # Если флаг is_loan = 0, но loan_amount > 0 - все равно считаем что займ был (возможно уже погашен)
        # Если loan_amount = 0 или нет - займа точно нет
        if not is_loan and loan_amount <= 0:
            conn.close()
            return jsonify({
                'loan_amount': 0,
                'paid_amount': 0,
                'remaining_amount': 0,
                'is_loan': False
            })
        
        # Рассчитываем сумму погашений:
        # 1. Автоматические погашения от продаж из оплаченных заказов (total_price из order_items)
        # 2. Прямые погашения из loan_payments
        
        # Убеждаемся что таблица loan_payments существует
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS loan_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supply_id INTEGER NOT NULL,
                payment_amount REAL NOT NULL,
                payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
            )
        ''')
        
        # 1. Сумма продаж из оплаченных заказов (монеты проданы, деньги получены от покупателя)
        # Это то, что нужно перевести в банк (красная часть - задолженность)
        cursor.execute('''
            SELECT COALESCE(SUM(oi.total_price), 0)
            FROM order_items oi
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE oi.supply_id = ? 
              AND o.payment_status = 'Полностью'
        ''', (supply_id,))
        
        sold_amount_row = cursor.fetchone()
        sold_amount = float(sold_amount_row[0]) if sold_amount_row and sold_amount_row[0] else 0.0
        
        # 2. Сумма, уже переведенная в банк (из loan_payments - прямые погашения)
        # Это то, что уже погашено (зеленая часть)
        cursor.execute('''
            SELECT COALESCE(SUM(payment_amount), 0)
            FROM loan_payments
            WHERE supply_id = ?
        ''', (supply_id,))
        
        paid_row = cursor.fetchone()
        paid_amount = float(paid_row[0]) if paid_row and paid_row[0] else 0.0
        
        # Логика для трехцветного прогресс-бара:
        # - Белая часть = loan_amount - sold_amount (монеты еще не проданы)
        # - Красная часть = sold_amount - paid_amount (продано, но не оплачено в банк)
        # - Зеленая часть = paid_amount (продано и оплачено в банк)
        unpaid_sold_amount = max(0.0, sold_amount - paid_amount)  # Продано, но не оплачено (красная)
        not_sold_amount = max(0.0, loan_amount - sold_amount)  # Не продано (белая)
        remaining_amount = unpaid_sold_amount  # Остаток к погашению = продано, но не оплачено
        
        conn.close()
        
        return jsonify({
            'loan_amount': loan_amount,
            'paid_amount': paid_amount,  # Оплачено в банк (зеленая)
            'sold_amount': sold_amount,  # Продано (красная + зеленая)
            'unpaid_sold_amount': unpaid_sold_amount,  # Продано, но не оплачено (красная)
            'not_sold_amount': not_sold_amount,  # Не продано (белая)
            'remaining_amount': remaining_amount,  # Остаток к погашению = продано, но не оплачено
            'is_loan': True,
            'percent_paid': (paid_amount / loan_amount * 100) if loan_amount > 0 else 0,
            'percent_unpaid_sold': (unpaid_sold_amount / loan_amount * 100) if loan_amount > 0 else 0,
            'percent_not_sold': (not_sold_amount / loan_amount * 100) if loan_amount > 0 else 0
        })
        
    except Exception as e:
        logger.error(f"Ошибка API supply loan info: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/commission-info', methods=['GET'])
def api_supply_commission_info(supply_id):
    """Получить информацию о комиссии по поставке с расчетом накопленной суммы"""
    try:
        logger.debug(f"api_supply_commission_info: вызвана для supply_id={supply_id}")
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем данные поставки (используем ROWID, так как id может быть NULL)
        cursor.execute('''
            SELECT commission_percent, is_commission
            FROM supplies
            WHERE ROWID = ?
        ''', (supply_id,))
        
        supply = cursor.fetchone()
        if not supply:
            conn.close()
            return jsonify({'error': 'Поставка не найдена'}), 404
        
        # Получаем данные из результата запроса
        if hasattr(supply, 'keys'):
            commission_percent_raw = supply['commission_percent']
            is_commission_raw = supply['is_commission']
        else:
            commission_percent_raw = supply[0]
            is_commission_raw = supply[1]
        
        try:
            commission_percent = int(commission_percent_raw) if commission_percent_raw is not None else 0
        except (ValueError, TypeError):
            commission_percent = 0
        # Проверяем is_commission: может быть 1/0 (int), True/False (bool), или строка
        if isinstance(is_commission_raw, bool):
            is_commission = is_commission_raw
        elif isinstance(is_commission_raw, (int, float)):
            is_commission = bool(is_commission_raw != 0)
        elif isinstance(is_commission_raw, str):
            is_commission = is_commission_raw.lower() in ('1', 'true', 'yes', 'on')
        else:
            is_commission = bool(is_commission_raw)
        
        if not is_commission:
            conn.close()
            return jsonify({
                'commission_percent': 0,
                'accumulated_amount': 0,
                'total_paid': 0,
                'owed_amount': 0,
                'payments': [],
                'is_commission': False,
                'supplier_id': None
            })
        
        # Получаем supplier_id и supply_number для этой поставки
        cursor.execute('''
            SELECT supplier_id, supply_number
            FROM supplies
            WHERE ROWID = ?
        ''', (supply_id,))
        supply_result = cursor.fetchone()
        if supply_result:
            if hasattr(supply_result, 'keys'):
                # sqlite3.Row объект - используем индексацию
                try:
                    supplier_id = supply_result['supplier_id'] if supply_result['supplier_id'] else None
                except (KeyError, IndexError, TypeError):
                    supplier_id = None
                try:
                    supply_number = supply_result['supply_number'] if supply_result['supply_number'] else None
                except (KeyError, IndexError, TypeError):
                    supply_number = None
            else:
                supplier_id = supply_result[0] if len(supply_result) > 0 and supply_result[0] else None
                supply_number = supply_result[1] if len(supply_result) > 1 and supply_result[1] else None
        else:
            supplier_id = None
            supply_number = None
        
        # Рассчитываем общую выручку (сумма всех total_price) из order_items для этой поставки
        # Учитываем только оплаченные заказы (как в api_commissions_detail)
        cursor.execute('''
            SELECT COALESCE(SUM(oi.total_price), 0)
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            WHERE oi.supply_id = ? AND o.payment_status = 'Полностью'
        ''', (supply_id,))
        accumulated_row = cursor.fetchone()
        if accumulated_row:
            if hasattr(accumulated_row, 'keys'):
                # Если это Row объект, используем индекс 0
                total_revenue = float(accumulated_row[0]) if accumulated_row[0] is not None else 0.0
            else:
                total_revenue = float(accumulated_row[0]) if accumulated_row[0] is not None else 0.0
        else:
            total_revenue = 0.0
        
        # Дополнительная проверка на корректность значения
        if not isinstance(total_revenue, (int, float)) or total_revenue < 0:
            total_revenue = 0.0
        
        # accumulated_amount = общая выручка (для отображения)
        accumulated_amount = total_revenue
        
        # Рассчитываем сумму, которую нужно отдать комиссионеру
        # Если комиссия 30%, то комиссионеру нужно отдать 70% от выручки
        commission_percent_float = float(commission_percent) / 100.0
        owed_to_commissioner = total_revenue * (1.0 - commission_percent_float)
        
        # Получаем выплаты из supplier_payments, распределяя их пропорционально между всеми поставками комиссионера
        # Проверяем существование таблицы
        cursor.execute('''
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='supplier_payments'
        ''')
        table_exists = cursor.fetchone()
        
        total_paid = 0.0
        payments = []
        
        if table_exists and supplier_id:
            # Сначала получаем общую сумму к выплате по ВСЕМ поставкам этого комиссионера
            cursor.execute('''
                SELECT COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0) as total_to_pay_all
                FROM order_items oi
                INNER JOIN supplies s ON oi.supply_id = s.ROWID
                INNER JOIN orders o ON oi.order_id = o.id
                WHERE s.supplier_id = ? AND s.is_commission = 1 AND o.payment_status = 'Полностью'
            ''', (supplier_id,))
            total_result = cursor.fetchone()
            total_to_pay_all = float(total_result[0]) if total_result and total_result[0] else 0.0
            
            # Получаем все выплаты комиссионеру
            cursor.execute('''
                SELECT date_payment, sum_payment, comment, related_supplies
                FROM supplier_payments
                WHERE supplier_id = ?
                ORDER BY date_payment DESC, id DESC
            ''', (supplier_id,))
            
            all_payments = cursor.fetchall()
            total_paid_all = 0.0
            
            # Сначала считаем общую сумму всех выплат
            for payment_row in all_payments:
                try:
                    if hasattr(payment_row, 'keys'):
                        # sqlite3.Row объект - используем индексацию
                        try:
                            payment_amount = float(payment_row['sum_payment']) if payment_row['sum_payment'] is not None else 0.0
                        except (ValueError, TypeError, KeyError, IndexError):
                            payment_amount = 0.0
                    else:
                        try:
                            payment_amount = float(payment_row[1]) if len(payment_row) > 1 and payment_row[1] is not None else 0.0
                        except (ValueError, TypeError):
                            payment_amount = 0.0
                    total_paid_all += payment_amount
                except Exception as e:
                    logger.error(f"ошибка подсчета выплаты: {e}", exc_info=True)
                    continue
            
            # Теперь распределяем выплаты пропорционально для расчета суммы, но в таблице показываем только те, что относятся к этой поставке
            if total_to_pay_all > 0 and owed_to_commissioner > 0:
                # Доля этой поставки в общей сумме к выплате
                supply_share = owed_to_commissioner / total_to_pay_all
                # Сумма выплат, приходящаяся на эту поставку (для расчета "Выплачено")
                total_paid = total_paid_all * supply_share
                
                # Формируем список выплат - показываем только те, что явно относятся к этой поставке
                for payment_row in all_payments:
                    try:
                        if hasattr(payment_row, 'keys'):
                            # sqlite3.Row объект - используем индексацию
                            try:
                                payment_date = str(payment_row['date_payment']) if payment_row['date_payment'] else ''
                            except (KeyError, IndexError, TypeError):
                                payment_date = ''
                            try:
                                payment_amount = float(payment_row['sum_payment']) if payment_row['sum_payment'] is not None else 0.0
                            except (ValueError, TypeError, KeyError, IndexError):
                                payment_amount = 0.0
                            try:
                                comment = str(payment_row['comment']) if payment_row['comment'] else ''
                            except (KeyError, IndexError, TypeError):
                                comment = ''
                            try:
                                related = str(payment_row['related_supplies']) if payment_row['related_supplies'] else ''
                            except (KeyError, IndexError, TypeError):
                                related = ''
                        else:
                            payment_date = str(payment_row[0]) if len(payment_row) > 0 and payment_row[0] else ''
                            try:
                                payment_amount = float(payment_row[1]) if len(payment_row) > 1 and payment_row[1] is not None else 0.0
                            except (ValueError, TypeError):
                                payment_amount = 0.0
                            comment = str(payment_row[2]) if len(payment_row) > 2 and payment_row[2] else ''
                            related = str(payment_row[3]) if len(payment_row) > 3 and payment_row[3] else ''
                        
                        # Показываем выплату только если она относится к этой конкретной поставке
                        if supply_number and related and isinstance(related, str):
                            related_list = [s.strip() for s in related.split(',') if s.strip()]
                            if supply_number in related_list:
                                # Выплата относится к этой поставке - показываем полную сумму
                                payments.append({
                                    'date': payment_date,
                                    'amount': round(payment_amount, 2),
                                    'comment': comment,
                                    'related_supplies': related
                                })
                    except Exception as payment_error:
                        # Пропускаем проблемную запись, но продолжаем обработку остальных
                        logger.error(f"ошибка обработки выплаты: {payment_error}", exc_info=True)
                        continue
            else:
                # Если нет общей суммы к выплате, но есть выплаты - показываем их как есть (для обратной совместимости)
                for payment_row in all_payments:
                    try:
                        if hasattr(payment_row, 'keys'):
                            # sqlite3.Row объект - используем индексацию
                            try:
                                payment_date = str(payment_row['date_payment']) if payment_row['date_payment'] else ''
                            except (KeyError, IndexError, TypeError):
                                payment_date = ''
                            try:
                                payment_amount = float(payment_row['sum_payment']) if payment_row['sum_payment'] is not None else 0.0
                            except (ValueError, TypeError, KeyError, IndexError):
                                payment_amount = 0.0
                            try:
                                comment = str(payment_row['comment']) if payment_row['comment'] else ''
                            except (KeyError, IndexError, TypeError):
                                comment = ''
                            try:
                                related = str(payment_row['related_supplies']) if payment_row['related_supplies'] else ''
                            except (KeyError, IndexError, TypeError):
                                related = ''
                        else:
                            payment_date = str(payment_row[0]) if len(payment_row) > 0 and payment_row[0] else ''
                            try:
                                payment_amount = float(payment_row[1]) if len(payment_row) > 1 and payment_row[1] is not None else 0.0
                            except (ValueError, TypeError):
                                payment_amount = 0.0
                            comment = str(payment_row[2]) if len(payment_row) > 2 and payment_row[2] else ''
                            related = str(payment_row[3]) if len(payment_row) > 3 and payment_row[3] else ''
                        
                        # Проверяем, относится ли выплата к этой поставке (старая логика для обратной совместимости)
                        if supply_number and related and isinstance(related, str):
                            related_list = [s.strip() for s in related.split(',') if s.strip()]
                            if supply_number in related_list:
                                total_paid += payment_amount
                                payments.append({
                                    'date': payment_date,
                                    'amount': payment_amount,
                                    'comment': comment,
                                    'related_supplies': related
                                })
                    except Exception as payment_error:
                        logger.error(f"ошибка обработки выплаты (else блок): {payment_error}", exc_info=True)
                        continue
        
        # Задолженность = сумма к выплате комиссионеру (70% от выручки при комиссии 30%) минус уже выплаченное
        owed_amount = owed_to_commissioner - total_paid
        if owed_amount < 0:
            owed_amount = 0.0
        
        conn.close()
        
        logger.debug(f"api_supply_commission_info: для supply_id={supply_id}, supplier_id={supplier_id}")
        logger.debug(f"total_revenue={accumulated_amount}, owed_to_commissioner={owed_to_commissioner}, total_paid={total_paid}, owed_amount={owed_amount}")
        logger.debug(f"количество выплат в массиве: {len(payments)}")
        
        return jsonify({
            'commission_percent': commission_percent,
            'accumulated_amount': accumulated_amount,
            'total_paid': total_paid,
            'owed_amount': owed_amount,
            'payments': payments,
            'is_commission': True,
            'supplier_id': supplier_id
        })
        
    except Exception as e:
        import traceback
        logger.error(f"Ошибка API supply commission info для supply_id={supply_id}: {e}", exc_info=True)
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/orders', methods=['GET'])
def api_supply_orders(supply_id):
    """Получить заказы, связанные с поставкой через order_items"""
    try:
        logger.debug(f"=== API: Запрос заказов для поставки supply_id={supply_id} ===")
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Сначала проверяем, существует ли поставка и какой у неё supplier_id
        cursor.execute('SELECT ROWID, supplier_id, supply_number FROM supplies WHERE ROWID = ?', (supply_id,))
        supply_info = cursor.fetchone()
        if supply_info:
            logger.debug(f"Поставка найдена: ROWID={supply_info[0]}, supplier_id={supply_info[1]}, supply_number={supply_info[2]}")
        else:
            logger.warning(f"Поставка с ROWID={supply_id} не найдена!")
        
        # Проверяем, какие supply_id есть в order_items
        cursor.execute('SELECT DISTINCT supply_id FROM order_items WHERE supply_id IS NOT NULL LIMIT 10')
        supply_ids_in_items = cursor.fetchall()
        logger.debug(f"Примеры supply_id в order_items: {[s[0] for s in supply_ids_in_items]}")
        
        cursor.execute('''
            SELECT DISTINCT
                o.id,
                o.item_number,
                o.contractor_id,
                c.login as contractor_name,
                c.full_name as contractor_full_name,
                o.created_at,
                o.total_amount,
                o.payment_status,
                o.status,
                o.discount,
                o.delivery_cost,
                o.coin_value,
                c.discount_enabled,
                c.discount_amount,
                c.discount_percent,
                SUM(oi.quantity) as total_quantity,
                SUM(oi.total_price) as items_total
            FROM orders o
            INNER JOIN order_items oi ON o.id = oi.order_id
            LEFT JOIN contractors c ON o.contractor_id = c.id
            WHERE oi.supply_id = ?
            GROUP BY o.id, o.item_number, o.contractor_id, o.created_at, o.total_amount, 
                     o.payment_status, o.status, o.discount, o.delivery_cost, o.coin_value,
                     c.login, c.full_name, c.discount_enabled, c.discount_amount, c.discount_percent
            ORDER BY o.created_at DESC
        ''', (supply_id,))
        
        orders = cursor.fetchall()
        logger.debug(f"Найдено заказов: {len(orders)}")
        
        result = []
        for order in orders:
            # Обрабатываем как Row объект или как tuple
            if hasattr(order, 'keys'):
                # Это Row объект
                order_id = order['id']
                items_total = float(order['items_total'] or 0)
                discount_str = order['discount'] if 'discount' in order.keys() and order['discount'] else ''
                delivery_cost = float(order['delivery_cost'] if 'delivery_cost' in order.keys() and order['delivery_cost'] else 0)
                
                # Получаем общую сумму всех order_items заказа (coin_value)
                # Сначала получаем сумму напрямую из order_items, чтобы проверить порог скидки правильно
                cursor.execute('''
                    SELECT COALESCE(SUM(total_price), 0)
                    FROM order_items
                    WHERE order_id = ?
                ''', (order_id,))
                coin_value_row = cursor.fetchone()
                coin_value_from_items = float(coin_value_row[0]) if coin_value_row and coin_value_row[0] else 0.0
                
                # Используем coin_value из заказа, если он есть и больше суммы order_items (может быть с учетом резервных)
                # Иначе используем сумму order_items
                coin_value_from_order = float(order['coin_value'] if 'coin_value' in order.keys() and order['coin_value'] else 0)
                if coin_value_from_order > coin_value_from_items:
                    coin_value = coin_value_from_order
                else:
                    coin_value = coin_value_from_items
                
                # Определяем скидку: сначала из заказа, потом из персональных настроек контрагента
                discount_percent = 0
                if discount_str and str(discount_str).strip():
                    try:
                        discount_clean = str(discount_str).replace('%', '').strip()
                        if discount_clean:
                            discount_percent = float(discount_clean)
                    except:
                        pass
                
                # Если скидки нет в заказе, проверяем персональные настройки контрагента
                if discount_percent == 0 and 'discount_enabled' in order.keys() and order['discount_enabled']:
                    discount_enabled = bool(order['discount_enabled'])
                    discount_amount = float(order['discount_amount'] if 'discount_amount' in order.keys() and order['discount_amount'] else 0)
                    discount_percent_from_contractor = float(order['discount_percent'] if 'discount_percent' in order.keys() and order['discount_percent'] else 0)
                    
                    # Если скидка включена и сумма заказа >= порога скидки
                    # Используем coin_value (сумму всех order_items без скидки) для проверки порога
                    if discount_enabled and coin_value >= discount_amount and discount_percent_from_contractor > 0:
                        discount_percent = discount_percent_from_contractor
                
                # Вычисляем сумму с учетом скидки для данной поставки
                discounted_items_total = items_total
                if coin_value > 0 and discount_percent > 0:
                    # Применяем скидку пропорционально доле items_total от coin_value
                    proportion = items_total / coin_value if coin_value > 0 else 0
                    discounted_coin_value = coin_value * (1 - discount_percent / 100)
                    discounted_items_total = discounted_coin_value * proportion
                    logger.debug(f"Заказ {order_id}, скидка {discount_percent}%, items_total={items_total}, coin_value={coin_value}, proportion={proportion:.4f}, discounted={discounted_items_total:.2f}")
                
                result.append({
                    'id': order_id,
                    'item_number': order['item_number'] or order_id,
                    'contractor_id': order['contractor_id'],
                    'contractor_name': fix_encoding(order['contractor_name']) if order['contractor_name'] else (fix_encoding(order['contractor_full_name']) if 'contractor_full_name' in order.keys() and order['contractor_full_name'] else 'Неизвестный'),
                    'created_at': order['created_at'],
                    'total_amount': order['total_amount'] or 0,
                    'payment_status': order['payment_status'] or '',
                    'status': order['status'] or '',
                    'quantity': order['total_quantity'] or 0,
                    'items_total': discounted_items_total  # Сумма с учетом скидки
                })
            else:
                # Это tuple (старый формат)
                # Индексы: 0=id, 1=item_number, 2=contractor_id, 3=contractor_name, 4=contractor_full_name,
                #          5=created_at, 6=total_amount, 7=payment_status, 8=status,
                #          9=discount, 10=delivery_cost, 11=coin_value, 12=discount_enabled,
                #          13=discount_amount, 14=discount_percent, 15=total_quantity, 16=items_total
                order_id = order[0]
                items_total = float(order[16] or 0) if len(order) > 16 else 0
                discount_str = order[9] if len(order) > 9 else ''
                delivery_cost = float(order[10] if len(order) > 10 and order[10] else 0)
                coin_value_from_order = float(order[11] if len(order) > 11 and order[11] else 0)
                
                # Получаем общую сумму всех order_items заказа (coin_value)
                # Сначала получаем сумму напрямую из order_items, чтобы проверить порог скидки правильно
                cursor.execute('''
                    SELECT COALESCE(SUM(total_price), 0)
                    FROM order_items
                    WHERE order_id = ?
                ''', (order_id,))
                coin_value_row = cursor.fetchone()
                coin_value_from_items = float(coin_value_row[0]) if coin_value_row and coin_value_row[0] else 0.0
                
                # Используем coin_value из заказа, если он есть и больше суммы order_items (может быть с учетом резервных)
                # Иначе используем сумму order_items
                if coin_value_from_order > coin_value_from_items:
                    coin_value = coin_value_from_order
                else:
                    coin_value = coin_value_from_items
                
                # Определяем скидку: сначала из заказа, потом из персональных настроек контрагента
                discount_percent = 0
                if discount_str and str(discount_str).strip():
                    try:
                        discount_clean = str(discount_str).replace('%', '').strip()
                        if discount_clean:
                            discount_percent = float(discount_clean)
                    except:
                        pass
                
                # Если скидки нет в заказе, проверяем персональные настройки контрагента
                if discount_percent == 0 and len(order) > 12:
                    discount_enabled = bool(order[12] if len(order) > 12 else False)
                    discount_amount = float(order[13] if len(order) > 13 and order[13] else 0)
                    discount_percent_from_contractor = float(order[14] if len(order) > 14 and order[14] else 0)
                    
                    # Если скидка включена и сумма заказа >= порога скидки
                    # Используем coin_value (сумму всех order_items без скидки) для проверки порога
                    if discount_enabled and coin_value >= discount_amount and discount_percent_from_contractor > 0:
                        discount_percent = discount_percent_from_contractor
                
                # Вычисляем сумму с учетом скидки для данной поставки
                discounted_items_total = items_total
                if coin_value > 0 and discount_percent > 0:
                    # Применяем скидку пропорционально доле items_total от coin_value
                    proportion = items_total / coin_value if coin_value > 0 else 0
                    discounted_coin_value = coin_value * (1 - discount_percent / 100)
                    discounted_items_total = discounted_coin_value * proportion
                    logger.debug(f"Заказ {order_id}, скидка {discount_percent}%, items_total={items_total}, coin_value={coin_value}, proportion={proportion:.4f}, discounted={discounted_items_total:.2f}")
                
                result.append({
                    'id': order_id,
                    'item_number': order[1] or order_id,
                    'contractor_id': order[2],
                    'contractor_name': fix_encoding(order[3]) if order[3] else (fix_encoding(order[4]) if len(order) > 4 and order[4] else 'Неизвестный'),
                    'created_at': order[5] if len(order) > 5 else '',
                    'total_amount': order[6] if len(order) > 6 else 0,
                    'payment_status': order[7] if len(order) > 7 else '',
                    'status': order[8] if len(order) > 8 else '',
                    'quantity': order[15] if len(order) > 15 else 0,
                    'items_total': discounted_items_total  # Сумма с учетом скидки
                })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка API supply orders: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/sales', methods=['GET'])
def api_supply_sales(supply_id):
    """Получить продажи из поставки"""
    try:
        conn = sqlite3.connect('dataexpress_clean.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, order_number, order_date, quantity, amount
            FROM supply_sales
            WHERE supply_id = ?
            ORDER BY order_date DESC, id DESC
        ''', (supply_id,))
        
        sales = cursor.fetchall()
        
        result = []
        for sale in sales:
            result.append({
                'id': sale[0],
                'order_number': sale[1],
                'order_date': sale[2],
                'quantity': sale[3],
                'amount': sale[4]
            })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка API supply sales: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/sales', methods=['POST'])
def api_create_supply_sale(supply_id):
    """Создать новую продажу для поставки"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO supply_sales 
            (supply_id, order_number, order_date, quantity, amount)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            supply_id,
            data.get('order_number'),
            data.get('order_date'),
            data.get('quantity', 0),
            data.get('amount', 0.00)
        ))
        
        sale_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        # Автоматически рассчитываем даты после добавления продажи
        calculate_supply_dates_auto(supply_id)
        
        return jsonify({'id': sale_id, 'message': 'Продажа добавлена успешно'}), 201
        
    except Exception as e:
        logger.error(f"Ошибка API create supply sale: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/sales/<int:sale_id>', methods=['PUT'])
def api_update_supply_sale(supply_id, sale_id):
    """Обновить продажу"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        update_fields = []
        values = []
        
        for field in ['order_number', 'order_date', 'quantity', 'amount']:
            if field in data:
                update_fields.append(f"{field} = ?")
                values.append(data[field])
        
        if update_fields:
            values.append(sale_id)
            values.append(supply_id)
            query = f"UPDATE supply_sales SET {', '.join(update_fields)} WHERE id = ? AND supply_id = ?"
            cursor.execute(query, values)
            conn.commit()
        
        conn.close()
        
        # Автоматически рассчитываем даты после изменения продажи
        calculate_supply_dates_auto(supply_id)
        
        return jsonify({'message': 'Продажа обновлена успешно'})
        
    except Exception as e:
        logger.error(f"Ошибка API update supply sale: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/sales/<int:sale_id>', methods=['DELETE'])
def api_delete_supply_sale(supply_id, sale_id):
    """Удалить продажу"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('DELETE FROM supply_sales WHERE id = ? AND supply_id = ?', (sale_id, supply_id))
        conn.commit()
        conn.close()
        
        # Автоматически рассчитываем даты после удаления продажи
        calculate_supply_dates_auto(supply_id)
        
        return jsonify({'message': 'Продажа удалена успешно'})
        
    except Exception as e:
        logger.error(f"Ошибка API delete supply sale: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# API для заказов (дополнительные методы)


@app.route('/api/orders/<int:order_id>', methods=['PUT'])
def api_update_order(order_id):
    """Обновить заказ (поддерживает частичное обновление)"""
    data = {}
    try:
        data = request.get_json() or {}
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Подготавливаем поля для обновления (только те, что переданы)
        update_fields = []
        update_values = []
        
        # Проверяем, нужно ли удалять монеты из листов
        should_remove_coins = False
        
        if 'contractor_id' in data:
            update_fields.append('contractor_id = ?')
            update_values.append(data.get('contractor_id'))
        
        # Проверяем изменение статуса с "Встреча" на "Получен"
        status_changed_to_received = False
        if 'status' in data:
            new_status = data.get('status')
            # Получаем текущий статус
            cursor.execute('SELECT status FROM orders WHERE id = ?', (order_id,))
            current_status_row = cursor.fetchone()
            old_status = None
            if current_status_row:
                old_status = current_status_row['status'] if hasattr(current_status_row, 'keys') else current_status_row[0]
            
            # Если статус меняется с "Встреча" на "Получен" - удаляем монеты
            if old_status == 'Встреча' and new_status == 'Получен':
                should_remove_coins = True
                status_changed_to_received = True
                logger.debug(f"Заказ {order_id}: статус изменен с 'Встреча' на 'Получен', удаляем монеты из листов")
            
            update_fields.append('status = ?')
            update_values.append(new_status)
        
        if 'payment_status' in data:
            new_payment_status = data.get('payment_status')
            update_fields.append('payment_status = ?')
            update_values.append(new_payment_status)
            
            # Если статус оплаты меняется на "Полностью", автоматически обнуляем задолженность
            if new_payment_status == 'Полностью':
                # Проверяем текущий статус оплаты
                cursor.execute('SELECT payment_status FROM orders WHERE id = ?', (order_id,))
                old_payment_status_row = cursor.fetchone()
                old_payment_status = None
                if old_payment_status_row:
                    if hasattr(old_payment_status_row, 'keys'):
                        old_payment_status = old_payment_status_row['payment_status'] if 'payment_status' in old_payment_status_row.keys() else None
                    else:
                        old_payment_status = old_payment_status_row[0] if len(old_payment_status_row) > 0 else None
                
                # Если статус действительно меняется на "Полностью", обнуляем owed_amount и очищаем payment_date
                if old_payment_status != 'Полностью':
                    update_fields.append('owed_amount = ?')
                    update_values.append(0)
                    # Очищаем дату погашения, так как заказ полностью оплачен
                    update_fields.append('payment_date = ?')
                    update_values.append('')
                    logger.debug(f"Заказ {order_id}: статус оплаты изменен на 'Полностью', обнуляем owed_amount и очищаем payment_date")
                    
                    # Проверяем, есть ли в заказе монеты из поставок "под реализацию"
                    # Если есть - нужно показать форму выбора монет для фиксации выплат
                    cursor.execute('''
                        SELECT DISTINCT s.ROWID as supply_id, s.supply_number
                        FROM order_items oi
                        INNER JOIN supplies s ON oi.supply_id = s.ROWID
                        WHERE oi.order_id = ? 
                          AND s.is_consignment = 1
                    ''', (order_id,))
                    consignment_supplies = cursor.fetchall()
                    
                    # Сохраняем информацию о поставках "под реализацию" для возврата в ответе
                    has_consignment_supplies = len(consignment_supplies) > 0
        
        if 'delivery_status' in data:
            update_fields.append('delivery_status = ?')
            update_values.append(data.get('delivery_status'))
        
        if 'coin_value' in data:
            update_fields.append('coin_value = ?')
            update_values.append(data.get('coin_value', 0))
            if 'owed_amount' not in data:
                should_recalculate_owed = True
        
        if 'total_amount' in data:
            update_fields.append('total_amount = ?')
            update_values.append(data.get('total_amount'))
        
        if 'discount' in data:
            update_fields.append('discount = ?')
            update_values.append(data.get('discount', ''))
            if 'owed_amount' not in data:
                should_recalculate_owed = True
        
        if 'delivery_cost' in data:
            update_fields.append('delivery_cost = ?')
            update_values.append(data.get('delivery_cost', 0))
            if 'owed_amount' not in data:
                should_recalculate_owed = True
        
        if 'quantity' in data:
            update_fields.append('quantity = ?')
            update_values.append(data.get('quantity', 0))
        
        tracking_number_changed = False
        if 'tracking_number' in data:
            # Получаем текущий tracking_number
            cursor.execute('SELECT tracking_number FROM orders WHERE id = ?', (order_id,))
            current_tracking = cursor.fetchone()
            old_tracking = None
            if current_tracking:
                old_tracking = current_tracking['tracking_number'] if hasattr(current_tracking, 'keys') else current_tracking[0]
            
            new_tracking = data.get('tracking_number', '').strip()
            # Если tracking_number добавляется (был пустой, стал не пустой) - удаляем монеты
            # ВАЖНО: При удалении tracking_number (был не пустой, стал пустой) монеты НЕ возвращаем
            if new_tracking and not old_tracking:
                should_remove_coins = True
                tracking_number_changed = True
                logger.debug(f"Заказ {order_id}: добавлен tracking_number '{new_tracking}', удаляем монеты из листов")
            # Если tracking_number удаляется (был не пустой, стал пустой) - просто очищаем поле, монеты не возвращаем
            
            update_fields.append('tracking_number = ?')
            update_values.append(new_tracking)
            
            # Автоматически обновляем tracking_number во всех связанных заказах (объединенная отправка)
            # Находим все связанные заказы:
            # 1. Заказы, которые ссылаются на этот заказ (linked_order_id = order_id)
            # 2. Заказ, на который ссылается этот заказ (если есть linked_order_id)
            linked_order_ids = []
            
            # 1. Заказы, которые ссылаются на этот заказ
            cursor.execute('SELECT id FROM orders WHERE linked_order_id = ?', (order_id,))
            orders_linking_to_this = cursor.fetchall()
            for row in orders_linking_to_this:
                linked_id = row['id'] if hasattr(row, 'keys') else row[0]
                if linked_id != order_id:
                    linked_order_ids.append(linked_id)
            
            # 2. Заказ, на который ссылается этот заказ
            cursor.execute('SELECT linked_order_id FROM orders WHERE id = ?', (order_id,))
            current_linked = cursor.fetchone()
            if current_linked:
                linked_id = current_linked['linked_order_id'] if hasattr(current_linked, 'keys') else current_linked[0]
                if linked_id and linked_id != order_id:
                    linked_order_ids.append(linked_id)
            
            # Обновляем tracking_number во всех связанных заказах (даже если пустой - для синхронизации)
            if linked_order_ids:
                for linked_id in linked_order_ids:
                    cursor.execute('UPDATE orders SET tracking_number = ? WHERE id = ?', (new_tracking, linked_id))
                    if new_tracking:
                        logger.debug(f"Заказ {order_id}: tracking_number '{new_tracking}' автоматически скопирован в связанный заказ {linked_id}")
                    else:
                        logger.debug(f"Заказ {order_id}: tracking_number очищен в связанном заказе {linked_id}")
        
        if 'delivery_address' in data:
            update_fields.append('delivery_address = ?')
            update_values.append(data.get('delivery_address'))
        
        if 'notes' in data:
            update_fields.append('notes = ?')
            update_values.append(data.get('notes'))
        
        is_completed_changed = False
        is_completed_new_value = None
        if 'is_completed' in data:
            # Получаем текущее значение is_completed
            cursor.execute('SELECT is_completed FROM orders WHERE id = ?', (order_id,))
            current_order = cursor.fetchone()
            current_is_completed = current_order['is_completed'] if current_order else 0
            
            is_completed_new_value = 1 if data.get('is_completed') else 0
            is_completed_changed = (current_is_completed != is_completed_new_value)
            
            update_fields.append('is_completed = ?')
            update_values.append(is_completed_new_value)
        
        if 'has_problem' in data:
            update_fields.append('has_problem = ?')
            update_values.append(1 if data.get('has_problem') else 0)
        
        if 'problem_description' in data:
            update_fields.append('problem_description = ?')
            update_values.append(data.get('problem_description', ''))
        
        if 'payment_date' in data:
            update_fields.append('payment_date = ?')
            update_values.append(data.get('payment_date', ''))
        
        # Автоматический пересчет owed_amount при изменении coin_value, discount, delivery_cost
        # НЕ пересчитываем, если owed_amount явно передан в запросе (пользователь вручную изменил)
        should_recalculate_owed = False
        if 'owed_amount' not in data:
            # Проверяем, изменились ли поля, влияющие на owed_amount
            if 'coin_value' in data or 'discount' in data or 'delivery_cost' in data or 'total_amount' in data:
                should_recalculate_owed = True
        else:
            # Если owed_amount явно передан, используем его
            update_fields.append('owed_amount = ?')
            update_values.append(data.get('owed_amount', 0))
        
        if 'item_number' in data:
            new_item_number = (data.get('item_number') or '').strip()
            new_contractor_id = data.get('contractor_id') or None
            
            # Получаем текущий contractor_id если не передан
            if new_contractor_id is None:
                cursor.execute('SELECT contractor_id FROM orders WHERE id = ?', (order_id,))
                current_order = cursor.fetchone()
                if current_order:
                    new_contractor_id = current_order['contractor_id'] if hasattr(current_order, 'keys') else current_order[0]
            
            # Проверка уникальности item_number в рамках контрагента
            if new_contractor_id and new_item_number:
                cursor.execute('''
                    SELECT id FROM orders 
                    WHERE contractor_id = ? AND item_number = ? AND id != ?
                    LIMIT 1
                ''', (new_contractor_id, new_item_number, order_id))
                existing = cursor.fetchone()
                if existing:
                    existing_id = existing['id'] if hasattr(existing, 'keys') else existing[0]
                    conn.close()
                    return jsonify({
                        'error': f'У этого контрагента уже есть заказ с номером сделки "{new_item_number}" (ID: {existing_id})'
                    }), 400
            
            update_fields.append('item_number = ?')
            update_values.append(new_item_number)
        
        if 'ucoin_order_id' in data:
            new_ucoin_id = (data.get('ucoin_order_id') or '').strip()
            if new_ucoin_id:
                cursor.execute('''
                    SELECT id FROM orders 
                    WHERE ucoin_order_id = ? AND id != ?
                    LIMIT 1
                ''', (new_ucoin_id, order_id))
                existing = cursor.fetchone()
                if existing:
                    existing_id = existing['id'] if hasattr(existing, 'keys') else existing[0]
                    conn.close()
                    return jsonify({
                        'error': f'ID сделки на uCoin "{new_ucoin_id}" уже используется в заказе {existing_id}'
                    }), 400
            
            update_fields.append('ucoin_order_id = ?')
            update_values.append(new_ucoin_id)
        
        if 'linked_order_id' in data:
            linked_order_id = data.get('linked_order_id')
            # Проверяем, что связанный заказ существует и не является самим собой
            if linked_order_id and linked_order_id == order_id:
                conn.close()
                return jsonify({'error': 'Заказ не может быть связан сам с собой'}), 400
            
            # Если linked_order_id передан как пустая строка или null, устанавливаем NULL
            if linked_order_id == '' or linked_order_id is None:
                update_fields.append('linked_order_id = NULL')
            else:
                # Проверяем существование связанного заказа
                cursor.execute('SELECT id FROM orders WHERE id = ?', (linked_order_id,))
                if not cursor.fetchone():
                    conn.close()
                    return jsonify({'error': f'Связанный заказ #{linked_order_id} не найден'}), 400
                
                update_fields.append('linked_order_id = ?')
                update_values.append(linked_order_id)
        
        # Если updated_at передан вручную, используем его, иначе обновляем автоматически
        if 'updated_at' in data:
            update_fields.append('updated_at = ?')
            update_values.append(data.get('updated_at'))
        else:
            # Добавляем updated_at автоматически только если он не был передан вручную
            update_fields.append('updated_at = CURRENT_TIMESTAMP')
        
        # Обработка срока хранения (storage_period)
        if 'storage_period' in data:
            storage_period_value = data.get('storage_period')
            # Если передано пустое значение или null, очищаем поле
            if storage_period_value == '' or storage_period_value is None:
                update_fields.append('storage_period = NULL')
            else:
                update_fields.append('storage_period = ?')
                update_values.append(storage_period_value)
        
        # Автоматический пересчет owed_amount перед обновлением
        if should_recalculate_owed:
            # Получаем текущие значения заказа для расчета
            cursor.execute('''
                SELECT coin_value, discount, delivery_cost, payment_status
                FROM orders
                WHERE id = ?
            ''', (order_id,))
            current_order = cursor.fetchone()
            
            if current_order:
                if hasattr(current_order, 'keys'):
                    current_coin_value = float(current_order['coin_value'] or 0) if 'coin_value' in current_order.keys() else 0
                    current_discount = current_order['discount'] or '' if 'discount' in current_order.keys() else ''
                    current_delivery_cost = float(current_order['delivery_cost'] or 0) if 'delivery_cost' in current_order.keys() else 0
                    current_payment_status = current_order['payment_status'] or '' if 'payment_status' in current_order.keys() else ''
                else:
                    current_coin_value = float(current_order[0] or 0) if len(current_order) > 0 else 0
                    current_discount = current_order[1] or '' if len(current_order) > 1 else ''
                    current_delivery_cost = float(current_order[2] or 0) if len(current_order) > 2 else 0
                    current_payment_status = current_order[3] or '' if len(current_order) > 3 else ''
                
                # Используем новые значения, если они переданы, иначе старые
                coin_value = float(data.get('coin_value', current_coin_value))
                discount_str = data.get('discount', current_discount) or ''
                delivery_cost = float(data.get('delivery_cost', current_delivery_cost))
                payment_status = data.get('payment_status', current_payment_status) or ''
                
                # Если статус "Полностью оплачен", owed_amount = 0
                if payment_status == 'Полностью':
                    recalculated_owed_amount = 0.0
                else:
                    # Применяем скидку
                    discounted_coin_value = coin_value
                    discount_percent = 0
                    if discount_str:
                        try:
                            discount_percent = float(discount_str.replace('%', '').strip())
                            if discount_percent > 0:
                                discounted_coin_value = coin_value * (1 - discount_percent / 100)
                        except:
                            pass
                    
                    # Правильный расчет: стоимость монет со скидкой + доставка (если нет скидки)
                    final_delivery_cost = 0
                    if discount_percent == 0:
                        final_delivery_cost = delivery_cost
                    
                    base_owed_amount = discounted_coin_value + final_delivery_cost
                    
                    # Учитываем платежи, если статус "Рассрочка"
                    if payment_status == 'Рассрочка':
                        cursor.execute('''
                            SELECT COALESCE(SUM(payment_amount), 0) as total_paid
                            FROM order_payments
                            WHERE order_id = ?
                        ''', (order_id,))
                        payments_result = cursor.fetchone()
                        total_paid = 0.0
                        if payments_result:
                            if hasattr(payments_result, 'keys'):
                                total_paid = float(payments_result['total_paid'] or 0)
                            else:
                                total_paid = float(payments_result[0] or 0)
                        
                        recalculated_owed_amount = max(0.0, base_owed_amount - total_paid)
                    else:
                        recalculated_owed_amount = base_owed_amount
                
                # Добавляем пересчитанный owed_amount в update_fields
                update_fields.append('owed_amount = ?')
                update_values.append(recalculated_owed_amount)
                logger.debug(f"Заказ {order_id}: автоматически пересчитан owed_amount = {recalculated_owed_amount:.2f} (coin_value={coin_value}, discount={discount_str}, delivery_cost={delivery_cost}, payment_status={payment_status})")
        
        if not update_fields:
            conn.close()
            return jsonify({'error': 'Нет полей для обновления'}), 400
        
        # Получаем старые значения статусов ПЕРЕД обновлением для создания уведомлений
        old_status = None
        old_delivery_status = None
        if 'status' in data or 'delivery_status' in data:
            cursor.execute('SELECT status, delivery_status FROM orders WHERE id = ?', (order_id,))
            old_row = cursor.fetchone()
            if old_row:
                if hasattr(old_row, 'keys'):
                    old_status = old_row['status'] if 'status' in old_row.keys() else None
                    old_delivery_status = old_row['delivery_status'] if 'delivery_status' in old_row.keys() else None
                else:
                    old_status = old_row[0] if len(old_row) > 0 else None
                    old_delivery_status = old_row[1] if len(old_row) > 1 else None
        
        # Добавляем order_id в конец для WHERE
        update_values.append(order_id)
        
        # Выполняем обновление
        query = f"UPDATE orders SET {', '.join(update_fields)} WHERE id = ?"
        cursor.execute(query, update_values)
        
        # Если изменился payment_status или owed_amount - пересчитываем комиссию для всех позиций заказа
        if 'payment_status' in data or 'owed_amount' in data:
            # Получаем актуальные данные заказа после обновления
            cursor.execute('''
                SELECT total_amount, owed_amount, payment_status
                FROM orders
                WHERE id = ?
            ''', (order_id,))
            updated_order = cursor.fetchone()
            
            if updated_order:
                if hasattr(updated_order, 'keys'):
                    total_amount = float(updated_order['total_amount'] if 'total_amount' in updated_order.keys() and updated_order['total_amount'] else 0)
                    owed_amount = float(updated_order['owed_amount'] if 'owed_amount' in updated_order.keys() and updated_order['owed_amount'] else 0)
                    payment_status = updated_order['payment_status'] if 'payment_status' in updated_order.keys() and updated_order['payment_status'] else ''
                else:
                    total_amount = float(updated_order[0] or 0) if len(updated_order) > 0 else 0
                    owed_amount = float(updated_order[1] or 0) if len(updated_order) > 1 else 0
                    payment_status = updated_order[2] if len(updated_order) > 2 else ''
                
                # Рассчитываем долю оплаты
                paid_ratio = 1.0
                if payment_status == 'Полностью' or (total_amount > 0 and owed_amount == 0):
                    paid_ratio = 1.0
                elif total_amount > 0 and owed_amount > 0:
                    paid_amount = total_amount - owed_amount
                    paid_ratio = paid_amount / total_amount if total_amount > 0 else 0.0
                    paid_ratio = max(0.0, min(1.0, paid_ratio))
                
                # Получаем все позиции заказа с комиссионными поставками
                cursor.execute('''
                    SELECT oi.id, oi.total_price, oi.supply_id, s.commission_percent
                    FROM order_items oi
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE oi.order_id = ? AND s.is_commission = 1 AND s.commission_percent > 0
                ''', (order_id,))
                items = cursor.fetchall()
                
                # Пересчитываем комиссию для каждой позиции
                for item in items:
                    if hasattr(item, 'keys'):
                        item_id = item['id']
                        item_total_price = float(item['total_price'] or 0)
                        commission_percent = float(item['commission_percent'] or 0)
                    else:
                        item_id = item[0]
                        item_total_price = float(item[1] or 0) if len(item) > 1 else 0
                        commission_percent = float(item[3] or 0) if len(item) > 3 else 0
                    
                    # Пересчитываем комиссию от оплаченной части
                    paid_amount_for_item = item_total_price * paid_ratio
                    new_commission_share = paid_amount_for_item * (commission_percent / 100)
                    
                    cursor.execute('''
                        UPDATE order_items
                        SET commission_share = ?
                        WHERE id = ?
                    ''', (new_commission_share, item_id))
                    
                    logger.debug(f"Пересчитана комиссия для item_id={item_id}: {commission_percent}% от {paid_amount_for_item:.2f} (оплачено {paid_ratio*100:.1f}% от {item_total_price}) = {new_commission_share:.2f}")
        
        # Если статус оплаты изменился на "Полностью", пересчитываем даты для всех связанных поставок
        # ОПТИМИЗАЦИЯ: используем одно соединение для всех пересчетов вместо открытия нового для каждой поставки
        if 'payment_status' in data and data['payment_status'] == 'Полностью':
            # Получаем все уникальные supply_id из order_items этого заказа
            cursor.execute('''
                SELECT DISTINCT oi.supply_id
                FROM order_items oi
                WHERE oi.order_id = ? AND oi.supply_id IS NOT NULL
            ''', (order_id,))
            supply_ids = cursor.fetchall()
            
            # Пересчитываем даты для каждой поставки используя одно соединение
            for supply_row in supply_ids:
                supply_id = supply_row[0] if hasattr(supply_row, '__getitem__') else supply_row['supply_id']
                if supply_id:
                    calculate_supply_dates_auto(supply_id, conn)
            
            # Коммитим все изменения одним запросом
            conn.commit()
        
        # Автоматически устанавливаем срок хранения при статусе "Доставлен"
        new_status = data.get('status') if 'status' in data else None
        if new_status == 'Доставлен' and new_status != old_status:
            # Проверяем, не установлен ли уже storage_period
            cursor.execute('SELECT storage_period FROM orders WHERE id = ?', (order_id,))
            current_storage = cursor.fetchone()
            current_storage_period = None
            if current_storage:
                if hasattr(current_storage, 'keys'):
                    current_storage_period = current_storage['storage_period'] if 'storage_period' in current_storage.keys() else None
                else:
                    current_storage_period = current_storage[0] if len(current_storage) > 0 else None
            
            # Если срок хранения не установлен И не передан вручную в запросе, устанавливаем его автоматически
            # Проверяем, не передан ли storage_period в запросе (если передан - значит пользователь вручную установил)
            storage_period_from_request = data.get('storage_period')
            if not current_storage_period and (storage_period_from_request is None or storage_period_from_request == ''):
                # Получаем дату доставки (status_date - когда статус изменился на "Доставлен")
                cursor.execute('SELECT status_date FROM orders WHERE id = ?', (order_id,))
                status_date_row = cursor.fetchone()
                delivery_date = None
                
                if status_date_row:
                    if hasattr(status_date_row, 'keys'):
                        status_date_str = status_date_row['status_date'] if 'status_date' in status_date_row.keys() else None
                    else:
                        status_date_str = status_date_row[0] if len(status_date_row) > 0 else None
                    
                    if status_date_str:
                        try:
                            if isinstance(status_date_str, str):
                                delivery_date = datetime.datetime.strptime(status_date_str[:10], '%Y-%m-%d').date()
                            else:
                                delivery_date = status_date_str
                        except:
                            pass
                
                # Если не удалось определить дату доставки, используем сегодня (fallback)
                if not delivery_date:
                    delivery_date = datetime.date.today()
                    logger.debug(f"Не удалось определить дату доставки для заказа {order_id}, используем сегодня")
                
                # Срок хранения = дата доставки + 7 дней
                storage_deadline = (delivery_date + datetime.timedelta(days=7)).strftime('%Y-%m-%d')
                cursor.execute('UPDATE orders SET storage_period = ? WHERE id = ?', (storage_deadline, order_id))
                logger.debug(f"Установлен срок хранения для заказа {order_id}: {storage_deadline} (дата доставки {delivery_date} + 7 дней)")
        
        # При изменении статуса на "Получен" удаляем уведомления о сроке хранения и очищаем срок хранения
        if new_status == 'Получен' and new_status != old_status:
            cursor.execute('''
                DELETE FROM order_notifications 
                WHERE order_id = ? AND message LIKE '%срок хранения%'
            ''', (order_id,))
            # Очищаем срок хранения, так как заказ уже получен
            cursor.execute('''
                UPDATE orders SET storage_period = NULL WHERE id = ?
            ''', (order_id,))
            logger.debug(f"Удалены уведомления о сроке хранения и очищен срок хранения для заказа {order_id}")
        
        conn.commit()
        
        # Удаляем монеты из листов, если нужно
        if should_remove_coins:
            remove_coins_from_sheets_for_order(order_id, conn)
            conn.commit()
        
        # Отслеживание результата напоминаний: если заказ помечен как завершенный
        if is_completed_changed and is_completed_new_value == 1:
            # Получаем contractor_id заказа
            cursor.execute('SELECT contractor_id FROM orders WHERE id = ?', (order_id,))
            order_contractor = cursor.fetchone()
            if order_contractor:
                contractor_id = order_contractor['contractor_id'] if hasattr(order_contractor, 'keys') else order_contractor[0]
                
                if contractor_id:
                    # Находим последнее активное напоминание для этого контрагента без order_id_after_reminder
                    cursor.execute('''
                        SELECT id, reminder_date
                        FROM reminder_history
                        WHERE contractor_id = ?
                        AND is_active = 1
                        AND order_id_after_reminder IS NULL
                        ORDER BY reminder_date DESC
                        LIMIT 1
                    ''', (contractor_id,))
                    
                    reminder = cursor.fetchone()
                    if reminder:
                        reminder_id = reminder['id'] if hasattr(reminder, 'keys') else reminder[0]
                        reminder_date = reminder['reminder_date'] if hasattr(reminder, 'keys') else reminder[1]
                        
                        # Проверяем, что заказ создан после напоминания
                        cursor.execute('''
                            SELECT created_at FROM orders WHERE id = ?
                        ''', (order_id,))
                        order_created = cursor.fetchone()
                        if order_created:
                            order_created_at = order_created['created_at'] if hasattr(order_created, 'keys') else order_created[0]
                            
                            # Если заказ создан после напоминания, обновляем reminder_history
                            if order_created_at and reminder_date and order_created_at >= reminder_date:
                                cursor.execute('''
                                    UPDATE reminder_history
                                    SET order_id_after_reminder = ?,
                                        came_after_reminder = 1
                                    WHERE id = ?
                                ''', (order_id, reminder_id))
                                conn.commit()
                                logger.debug(f"Обновлено напоминание {reminder_id} для контрагента {contractor_id}: заказ {order_id} создан после напоминания")
        
        # Создаем уведомление при изменении статуса на "Доставлен" или "Получен"
        new_delivery_status = data.get('delivery_status') if 'delivery_status' in data else None
        
        if new_status and new_status in ['Доставлен', 'Получен'] and new_status != old_status:
            # Проверяем, есть ли таблица order_notifications
            cursor.execute('''
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='order_notifications'
            ''')
            table_exists = cursor.fetchone()
            
            if not table_exists:
                # Создаем таблицу если её нет
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS order_notifications (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        order_id INTEGER,
                        supply_id INTEGER,
                        notification_type TEXT,
                        status_from TEXT,
                        status_to TEXT,
                        delivery_status_from TEXT,
                        delivery_status_to TEXT,
                        message TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        is_read INTEGER DEFAULT 0,
                        FOREIGN KEY (order_id) REFERENCES orders (id)
                    )
                ''')
                conn.commit()
            
            # Получаем информацию о заказе для уведомления
            cursor.execute('''
                SELECT o.item_number, c.login as contractor_name
                FROM orders o
                LEFT JOIN contractors c ON o.contractor_id = c.id
                WHERE o.id = ?
            ''', (order_id,))
            order_info = cursor.fetchone()
            
            contractor_name = 'Неизвестный'
            item_number = f'#{order_id}'
            if order_info:
                if hasattr(order_info, 'keys'):
                    item_number = order_info['item_number'] if 'item_number' in order_info.keys() and order_info['item_number'] else item_number
                    contractor_name = order_info['contractor_name'] if 'contractor_name' in order_info.keys() and order_info['contractor_name'] else contractor_name
                else:
                    item_number = order_info[0] or item_number
                    contractor_name = order_info[1] or contractor_name
            
            # Формируем сообщение
            message = f"Заказ {item_number} ({contractor_name}): статус изменен"
            if old_status != new_status:
                message += f" с '{old_status or 'неизвестно'}' на '{new_status}'"
            
            # Создаем уведомление
            cursor.execute('''
                INSERT INTO order_notifications 
                (order_id, status_from, status_to, delivery_status_from, delivery_status_to, message)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (order_id, old_status, new_status, old_delivery_status, new_delivery_status, message))
            conn.commit()
            logger.debug(f"Уведомление создано в api_update_order для заказа {order_id}: {message}")
        
        # КРИТИЧНО: После обновления загружаем полные данные заказа из БД и возвращаем их
        # чтобы фронтенд получил актуальные данные
        cursor.execute('''
            SELECT o.*, 
                   c.id as contractor_id,
                   c.login as contractor_name,
                   c.full_name as contractor_full_name,
                   c.avatar_url as contractor_avatar,
                   tp.logo_url as trading_platform_logo
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.id
            LEFT JOIN trading_platforms tp ON c.trading_platform_id = tp.id
            WHERE o.id = ?
        ''', (order_id,))
        
        row = cursor.fetchone()
        if row:
            # Безопасное преобразование Row в dict
            if hasattr(row, 'keys'):
                order = dict(row)
            else:
                # Если это tuple, преобразуем в dict по именам колонок
                columns = [desc[0] for desc in cursor.description]
                order = dict(zip(columns, row))
            
            # Рассчитываем стоимость монет из суммы всех позиций заказа
            cursor.execute('''
                SELECT COALESCE(SUM(total_price), 0) as total_price_sum
                FROM order_items
                WHERE order_id = ?
            ''', (order_id,))
            items_sum = cursor.fetchone()
            calculated_coin_value = 0.0
            if items_sum:
                try:
                    if hasattr(items_sum, 'keys'):
                        calculated_coin_value = float(items_sum['total_price_sum'] if items_sum['total_price_sum'] is not None else 0)
                    elif isinstance(items_sum, dict):
                        calculated_coin_value = float(items_sum.get('total_price_sum', 0) or 0)
                    elif isinstance(items_sum, (list, tuple)) and len(items_sum) > 0:
                        calculated_coin_value = float(items_sum[0] if items_sum[0] is not None else 0)
                    else:
                        calculated_coin_value = float(items_sum[0] if len(items_sum) > 0 and items_sum[0] is not None else 0)
                except Exception as e:
                    logger.error(f"Ошибка при получении calculated_coin_value: {e}", exc_info=True)
                    calculated_coin_value = 0.0
            
            if calculated_coin_value > 0:
                order['coin_value'] = calculated_coin_value
            elif not order.get('coin_value') or order.get('coin_value') == 0:
                order['coin_value'] = calculated_coin_value if calculated_coin_value > 0 else 0
            
            # Рассчитываем итоговую сумму
            coin_value = float(order.get('coin_value') or 0)
            delivery_cost = float(order.get('delivery_cost') or 0)
            discount = order.get('discount') or ''
            
            discounted_coin_value = coin_value
            if discount and discount.strip():
                try:
                    discount_percent = float(discount.replace('%', '').strip())
                    discounted_coin_value = coin_value * (1 - discount_percent / 100)
                except:
                    pass
            
            calculated_total = discounted_coin_value + delivery_cost
            
            if calculated_total > 0:
                order['total_amount'] = calculated_total
            elif not order.get('total_amount'):
                order['total_amount'] = coin_value + delivery_cost
            
            # КРИТИЧНО: Обновляем coin_value и total_amount в БД, если они отличаются от текущих значений
            # Это нужно для синхронизации данных в БД с реальной суммой из order_items
            cursor.execute('SELECT coin_value, total_amount FROM orders WHERE id = ?', (order_id,))
            current_values = cursor.fetchone()
            if current_values:
                current_coin_value = float(current_values['coin_value'] if hasattr(current_values, 'keys') else current_values[0] or 0)
                current_total_amount = float(current_values['total_amount'] if hasattr(current_values, 'keys') else current_values[1] or 0)
                
                # Обновляем, если значения отличаются
                if abs(current_coin_value - calculated_coin_value) > 0.01 or abs(current_total_amount - calculated_total) > 0.01:
                    cursor.execute('''
                        UPDATE orders 
                        SET coin_value = ?, total_amount = ?
                        WHERE id = ?
                    ''', (calculated_coin_value, calculated_total, order_id))
                    conn.commit()
                    logger.debug(f"Обновлены coin_value и total_amount для заказа {order_id}: coin_value {current_coin_value} -> {calculated_coin_value}, total_amount {current_total_amount} -> {calculated_total}")
            
            # Убеждаемся, что has_problem возвращается как boolean
            if 'has_problem' in order:
                order['has_problem'] = bool(order['has_problem'] or 0)
            
            # Проверяем индексацию доставки для контрагента
            contractor_id = order.get('contractor_id')
            if contractor_id:
                delivery_indexation_info = check_delivery_indexation(contractor_id, conn)
                if delivery_indexation_info and delivery_indexation_info.get('needs_indexation'):
                    order['delivery_indexation_warning'] = delivery_indexation_info
            
            # Если статус оплаты изменился на "Полностью" и есть поставки "под реализацию" - добавляем флаг
            if 'payment_status' in data and data.get('payment_status') == 'Полностью':
                # Проверяем еще раз (на случай если проверка выше не сработала)
                cursor.execute('''
                    SELECT DISTINCT s.ROWID as supply_id, s.supply_number
                    FROM order_items oi
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE oi.order_id = ? 
                      AND s.is_consignment = 1
                ''', (order_id,))
                consignment_supplies = cursor.fetchall()
                
                if consignment_supplies:
                    # Формируем список поставок с их монетами
                    consignment_data = []
                    # Проверяем, существует ли таблица supplier_payments для учета уже зафиксированных выплат
                    has_supplier_payments_table = False
                    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='supplier_payments'")
                    if cursor.fetchone():
                        has_supplier_payments_table = True
                    
                    for supply_row in consignment_supplies:
                        supply_id = supply_row['supply_id'] if hasattr(supply_row, 'keys') else supply_row[0]
                        supply_number = supply_row['supply_number'] if hasattr(supply_row, 'keys') else supply_row[1]
                        
                        # Если по этому заказу и поставке уже фиксировалась выплата "под реализацию" - пропускаем
                        if has_supplier_payments_table:
                            try:
                                cursor.execute('''
                                    SELECT COUNT(*) FROM supplier_payments
                                    WHERE order_id = ? AND supply_id = ? AND payment_type = 'consignment'
                                ''', (order_id, supply_id))
                                payment_count_row = cursor.fetchone()
                                payment_count = 0
                                if payment_count_row:
                                    if hasattr(payment_count_row, 'keys'):
                                        # sqlite3.Row поддерживает обращение по индексу
                                        payment_count = list(payment_count_row)[0]
                                    else:
                                        payment_count = payment_count_row[0] if len(payment_count_row) > 0 else 0
                                if payment_count and payment_count > 0:
                                    continue
                            except sqlite3.OperationalError:
                                # Колонка supply_id могла отсутствовать до миграции - просто продолжаем без проверки
                                pass
                        
                        # Получаем монеты из расписания этой поставки
                        cursor.execute('''
                            SELECT id, coin_name, quantity, desired_amount, sold_quantity
                            FROM supply_consignment_coins
                            WHERE supply_id = ?
                            ORDER BY id
                        ''', (supply_id,))
                        coins = cursor.fetchall()
                        
                        coins_list = []
                        for coin in coins:
                            if hasattr(coin, 'keys'):
                                coins_list.append({
                                    'id': coin['id'],
                                    'coin_name': coin['coin_name'],
                                    'quantity': coin['quantity'],
                                    'desired_amount': float(coin['desired_amount']) if coin['desired_amount'] else 0.0,
                                    'sold_quantity': coin['sold_quantity'] or 0
                                })
                            else:
                                coins_list.append({
                                    'id': coin[0],
                                    'coin_name': coin[1],
                                    'quantity': coin[2],
                                    'desired_amount': float(coin[3]) if coin[3] else 0.0,
                                    'sold_quantity': coin[4] or 0
                                })
                        
                        # Получаем количество монет из этой поставки в заказе
                        cursor.execute('''
                            SELECT SUM(oi.quantity) as total_quantity, SUM(oi.total_price) as total_price
                            FROM order_items oi
                            WHERE oi.order_id = ? AND oi.supply_id = ?
                        ''', (order_id, supply_id))
                        order_supply_data = cursor.fetchone()
                        order_quantity = 0
                        order_total_price = 0.0
                        if order_supply_data:
                            if hasattr(order_supply_data, 'keys'):
                                order_quantity = order_supply_data['total_quantity'] or 0
                                order_total_price = float(order_supply_data['total_price'] or 0)
                            else:
                                order_quantity = order_supply_data[0] or 0
                                order_total_price = float(order_supply_data[1] or 0)
                        
                        consignment_data.append({
                            'supply_id': supply_id,
                            'supply_number': supply_number,
                            'coins': coins_list,
                            'order_quantity': order_quantity,
                            'order_total_price': order_total_price
                        })
                    
                    order['show_consignment_form'] = True
                    order['consignment_supplies'] = consignment_data
            
            conn.close()
            return jsonify(order)
        else:
            conn.close()
            return jsonify({'success': True})  # Если заказ не найден после обновления - странно, но возвращаем success
        
    except sqlite3.IntegrityError as e:
        conn.close()
        if 'UNIQUE constraint' in str(e):
            return jsonify({'error': 'Заказ с таким номером сделки для данного контрагента уже существует'}), 400
        return jsonify({'error': str(e)}), 500
    except Exception as e:
        logger.error(f"Ошибка API update order: {e}", exc_info=True)
        conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>', methods=['DELETE'])
def api_delete_order(order_id):
    """Удалить заказ"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Сначала удаляем связанные позиции состава заказа
        cursor.execute('DELETE FROM order_items WHERE order_id = ?', (order_id,))
        
        # Затем удаляем сам заказ
        cursor.execute('DELETE FROM orders WHERE id = ?', (order_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка API delete order: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/items', methods=['GET'])
def api_get_order_items(order_id):
    """Получить состав заказа"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                oi.id, oi.order_id, oi.supply_id, oi.supply_coin_id, oi.coin_description,
                oi.quantity, oi.unit_price, oi.total_price, oi.loan_repayment, oi.commission_share,
                oi.created_at,
                s.supply_number, s.is_commission, s.is_loan, s.loan_amount
            FROM order_items oi
            LEFT JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE oi.order_id = ?
            ORDER BY oi.id
        ''', (order_id,))
        
        items = []
        for row in cursor.fetchall():
            # Обрабатываем как Row объект или tuple
            if hasattr(row, 'keys'):
                items.append({
                    'id': row['id'],
                    'order_id': row['order_id'],
                    'supply_id': row['supply_id'],
                    'supply_coin_id': row['supply_coin_id'],
                    'coin_description': row['coin_description'],
                    'quantity': row['quantity'],
                    'unit_price': float(row['unit_price']) if row['unit_price'] else 0.0,
                    'total_price': float(row['total_price']) if row['total_price'] else 0.0,
                    'loan_repayment': float(row['loan_repayment']) if row['loan_repayment'] else 0.0,
                    'commission_share': float(row['commission_share']) if row['commission_share'] else 0.0,
                    'created_at': row['created_at'],
                    'supply_number': row['supply_number'] if row['supply_number'] else '',
                    'is_commission': bool(row['is_commission']) if 'is_commission' in row.keys() and row['is_commission'] else False,
                    'is_loan': bool(row['is_loan']) if 'is_loan' in row.keys() and row['is_loan'] else False,
                    'loan_amount': float(row['loan_amount']) if 'loan_amount' in row.keys() and row['loan_amount'] else 0.0
                })
            else:
                items.append({
                    'id': row[0],
                    'order_id': row[1],
                    'supply_id': row[2],
                    'supply_coin_id': row[3],
                    'coin_description': row[4],
                    'quantity': row[5],
                    'unit_price': float(row[6]) if row[6] else 0.0,
                    'total_price': float(row[7]) if row[7] else 0.0,
                    'loan_repayment': float(row[8]) if row[8] else 0.0,
                    'commission_share': float(row[9]) if row[9] else 0.0,
                    'created_at': row[10],
                    'supply_number': row[11] if len(row) > 11 and row[11] else '',
                    'is_commission': bool(row[12]) if len(row) > 12 and row[12] else False,
                    'is_loan': bool(row[13]) if len(row) > 13 and row[13] else False,
                    'loan_amount': float(row[14]) if len(row) > 14 and row[14] else 0.0
                })
        
        conn.close()
        return jsonify(items)
        
    except Exception as e:
        logger.error(f"Ошибка API get order items: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/items', methods=['POST'])
def api_create_order_item(order_id):
    """Добавить позицию в состав заказа"""
    data = None
    try:
        data = request.get_json()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Автоматически рассчитываем commission_share для комиссионных поставок
        # Учитываем оплаченную сумму (пропорционально оплате заказа)
        commission_share = 0.0
        supply_id = data.get('supply_id')
        total_price = float(data.get('total_price', 0))
        
        if supply_id and total_price > 0:
            # Получаем данные поставки для расчета комиссии
            cursor.execute('''
                SELECT is_commission, commission_percent
                FROM supplies
                WHERE ROWID = ?
            ''', (supply_id,))
            supply = cursor.fetchone()
            
            if supply:
                if hasattr(supply, 'keys'):
                    is_commission = bool(supply['is_commission']) if supply['is_commission'] else False
                    commission_percent = float(supply['commission_percent']) if supply['commission_percent'] else 0.0
                else:
                    is_commission = bool(supply[0]) if supply[0] else False
                    commission_percent = float(supply[1]) if supply[1] else 0.0
                
                # Если поставка комиссионная и процент указан - рассчитываем комиссию
                if is_commission and commission_percent > 0:
                    # Получаем информацию о заказе для расчета оплаченной доли
                    cursor.execute('''
                        SELECT total_amount, owed_amount, payment_status
                        FROM orders
                        WHERE id = ?
                    ''', (order_id,))
                    order_info = cursor.fetchone()
                    
                    paid_ratio = 1.0  # По умолчанию считаем, что оплачено полностью
                    if order_info:
                        if hasattr(order_info, 'keys'):
                            total_amount = float(order_info['total_amount'] if 'total_amount' in order_info.keys() and order_info['total_amount'] else 0)
                            owed_amount = float(order_info['owed_amount'] if 'owed_amount' in order_info.keys() and order_info['owed_amount'] else 0)
                            payment_status = order_info['payment_status'] if 'payment_status' in order_info.keys() and order_info['payment_status'] else ''
                        else:
                            total_amount = float(order_info[0] or 0) if len(order_info) > 0 else 0
                            owed_amount = float(order_info[1] or 0) if len(order_info) > 1 else 0
                            payment_status = order_info[2] if len(order_info) > 2 else ''
                        
                        # Если заказ полностью оплачен - комиссия от полной суммы
                        if payment_status == 'Полностью' or (total_amount > 0 and owed_amount == 0):
                            paid_ratio = 1.0
                        # Если заказ не полностью оплачен - считаем пропорцию
                        elif total_amount > 0 and owed_amount > 0:
                            paid_amount = total_amount - owed_amount
                            paid_ratio = paid_amount / total_amount if total_amount > 0 else 0.0
                            paid_ratio = max(0.0, min(1.0, paid_ratio))  # Ограничиваем от 0 до 1
                    
                    # Комиссия рассчитывается от оплаченной части суммы
                    paid_amount_for_item = total_price * paid_ratio
                    commission_share = paid_amount_for_item * (commission_percent / 100)
                    logger.debug(f"Рассчитана комиссия для supply_id={supply_id}: {commission_percent}% от {paid_amount_for_item:.2f} (оплачено {paid_ratio*100:.1f}% от {total_price}) = {commission_share:.2f}")
        
        # Используем рассчитанное значение, если не передано явно
        final_commission_share = data.get('commission_share')
        if final_commission_share is None:
            final_commission_share = commission_share
        else:
            final_commission_share = float(final_commission_share)
        
        cursor.execute('''
            INSERT INTO order_items (
                order_id, supply_id, supply_coin_id, coin_description,
                quantity, unit_price, total_price, loan_repayment, commission_share,
                created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (
            order_id,
            supply_id,
            data.get('supply_coin_id'),
            data.get('coin_description'),
            data.get('quantity', 0),
            data.get('unit_price', 0),
            total_price,
            data.get('loan_repayment', 0),
            final_commission_share
        ))
        
        conn.commit()
        item_id = cursor.lastrowid
        
        # Объединяем дублирующиеся поставки
        merge_duplicate_supplies_in_order(order_id)
        
        # Пересчитываем quantity, coin_value и total_amount заказа из суммы всех позиций
        cursor.execute('''
            SELECT 
                COALESCE(SUM(quantity), 0) as total_quantity,
                COALESCE(SUM(total_price), 0) as total_price,
                COALESCE(SUM(total_price), 0) as total_amount
            FROM order_items
            WHERE order_id = ?
        ''', (order_id,))
        
        totals_result = cursor.fetchone()
        # Обрабатываем разные типы результатов (Row, tuple, dict)
        new_quantity = 0
        new_coin_value = 0
        new_total_amount = 0.0
        
        if totals_result:
            if hasattr(totals_result, 'keys'):  # Row object
                new_quantity = int(totals_result['total_quantity'] if 'total_quantity' in totals_result.keys() else totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result['total_price'] if 'total_price' in totals_result.keys() else totals_result[1] if len(totals_result) > 1 else 0)
                new_total_amount = float(totals_result['total_amount'] if 'total_amount' in totals_result.keys() else totals_result[2] if len(totals_result) > 2 else totals_result[1] if len(totals_result) > 1 else 0)
            elif isinstance(totals_result, dict):
                new_quantity = int(totals_result.get('total_quantity', 0))
                new_coin_value = float(totals_result.get('total_price', 0))
                new_total_amount = float(totals_result.get('total_amount', 0))
            else:
                new_quantity = int(totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result[1] if len(totals_result) > 1 else 0)
                new_total_amount = float(totals_result[2] if len(totals_result) > 2 else totals_result[1] if len(totals_result) > 1 else 0)
        
        # Получаем текущие значения заказа для расчета total_amount и owed_amount с учетом скидки и доставки
        cursor.execute('SELECT discount, delivery_cost, payment_status FROM orders WHERE id = ?', (order_id,))
        order_data = cursor.fetchone()
        discount = ''
        delivery_cost = 0.0
        payment_status = ''
        if order_data:
            if hasattr(order_data, 'keys'):
                # sqlite3.Row объект - доступ через []
                discount = order_data['discount'] if 'discount' in order_data.keys() else ''
                delivery_cost = float(order_data['delivery_cost'] if 'delivery_cost' in order_data.keys() and order_data['delivery_cost'] is not None else 0)
                payment_status = order_data['payment_status'] if 'payment_status' in order_data.keys() else ''
            else:
                discount = order_data[0] if len(order_data) > 0 else ''
                delivery_cost = float(order_data[1] if len(order_data) > 1 else 0)
                payment_status = order_data[2] if len(order_data) > 2 else ''
        
        # Применяем скидку если есть
        discounted_coin_value = new_coin_value
        discount_percent = 0
        if discount and discount.strip():
            try:
                discount_percent = float(discount.replace('%', '').strip())
                if discount_percent > 0:
                    discounted_coin_value = new_coin_value * (1 - discount_percent / 100)
            except:
                pass
        
        # Итоговая сумма = стоимость монет (со скидкой) + доставка
        final_total_amount = discounted_coin_value + delivery_cost
        
        # Пересчитываем owed_amount
        if payment_status == 'Полностью':
            recalculated_owed_amount = 0.0
        else:
            # Правильный расчет: стоимость монет со скидкой + доставка (если нет скидки)
            final_delivery_cost = 0
            if discount_percent == 0:
                final_delivery_cost = delivery_cost
            recalculated_owed_amount = discounted_coin_value + final_delivery_cost
        
        # Обновляем quantity, coin_value, total_amount и owed_amount в заказе
        cursor.execute('''
            UPDATE orders SET
                quantity = ?,
                coin_value = ?,
                total_amount = ?,
                owed_amount = ?
            WHERE id = ?
        ''', (new_quantity, new_coin_value, final_total_amount, recalculated_owed_amount, order_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'id': item_id, 
            'success': True,
            'quantity': new_quantity,
            'coin_value': new_coin_value,
            'total_amount': final_total_amount
        }), 201
        
    except Exception as e:
        logger.error(f"Ошибка API create order item: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/items/<int:item_id>', methods=['PUT'])
def api_update_order_item(order_id, item_id):
    """Обновить позицию в составе заказа"""
    try:
        data = request.get_json()
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Автоматически рассчитываем commission_share для комиссионных поставок
        # Учитываем оплаченную сумму (пропорционально оплате заказа)
        commission_share = 0.0
        supply_id = data.get('supply_id')
        total_price = float(data.get('total_price', 0))
        
        if supply_id and total_price > 0:
            # Получаем данные поставки для расчета комиссии
            cursor.execute('''
                SELECT is_commission, commission_percent
                FROM supplies
                WHERE ROWID = ?
            ''', (supply_id,))
            supply = cursor.fetchone()
            
            if supply:
                if hasattr(supply, 'keys'):
                    is_commission = bool(supply['is_commission']) if supply['is_commission'] else False
                    commission_percent = float(supply['commission_percent']) if supply['commission_percent'] else 0.0
                else:
                    is_commission = bool(supply[0]) if supply[0] else False
                    commission_percent = float(supply[1]) if supply[1] else 0.0
                
                # Если поставка комиссионная и процент указан - рассчитываем комиссию
                if is_commission and commission_percent > 0:
                    # Получаем информацию о заказе для расчета оплаченной доли
                    cursor.execute('''
                        SELECT total_amount, owed_amount, payment_status
                        FROM orders
                        WHERE id = ?
                    ''', (order_id,))
                    order_info = cursor.fetchone()
                    
                    paid_ratio = 1.0  # По умолчанию считаем, что оплачено полностью
                    if order_info:
                        if hasattr(order_info, 'keys'):
                            total_amount = float(order_info['total_amount'] if 'total_amount' in order_info.keys() and order_info['total_amount'] else 0)
                            owed_amount = float(order_info['owed_amount'] if 'owed_amount' in order_info.keys() and order_info['owed_amount'] else 0)
                            payment_status = order_info['payment_status'] if 'payment_status' in order_info.keys() and order_info['payment_status'] else ''
                        else:
                            total_amount = float(order_info[0] or 0) if len(order_info) > 0 else 0
                            owed_amount = float(order_info[1] or 0) if len(order_info) > 1 else 0
                            payment_status = order_info[2] if len(order_info) > 2 else ''
                        
                        # Если заказ полностью оплачен - комиссия от полной суммы
                        if payment_status == 'Полностью' or (total_amount > 0 and owed_amount == 0):
                            paid_ratio = 1.0
                        # Если заказ не полностью оплачен - считаем пропорцию
                        elif total_amount > 0 and owed_amount > 0:
                            paid_amount = total_amount - owed_amount
                            paid_ratio = paid_amount / total_amount if total_amount > 0 else 0.0
                            paid_ratio = max(0.0, min(1.0, paid_ratio))  # Ограничиваем от 0 до 1
                    
                    # Комиссия рассчитывается от оплаченной части суммы
                    paid_amount_for_item = total_price * paid_ratio
                    commission_share = paid_amount_for_item * (commission_percent / 100)
                    logger.debug(f"Пересчитана комиссия для item_id={item_id}, supply_id={supply_id}: {commission_percent}% от {paid_amount_for_item:.2f} (оплачено {paid_ratio*100:.1f}% от {total_price}) = {commission_share:.2f}")
        
        # Используем рассчитанное значение, если не передано явно
        final_commission_share = data.get('commission_share')
        if final_commission_share is None:
            final_commission_share = commission_share
        else:
            final_commission_share = float(final_commission_share)
        
        cursor.execute('''
            UPDATE order_items SET
                supply_id = ?,
                supply_coin_id = ?,
                coin_description = ?,
                quantity = ?,
                unit_price = ?,
                total_price = ?,
                loan_repayment = ?,
                commission_share = ?
            WHERE id = ? AND order_id = ?
        ''', (
            supply_id,
            data.get('supply_coin_id'),
            data.get('coin_description'),
            data.get('quantity', 0),
            data.get('unit_price', 0),
            total_price,
            data.get('loan_repayment', 0),
            final_commission_share,
            item_id,
            order_id
        ))
        
        # Объединяем дублирующиеся поставки
        merge_duplicate_supplies_in_order(order_id)
        
        # Пересчитываем quantity, coin_value и total_amount заказа из суммы всех позиций
        cursor.execute('''
            SELECT 
                COALESCE(SUM(quantity), 0) as total_quantity,
                COALESCE(SUM(total_price), 0) as total_price,
                COALESCE(SUM(total_price), 0) as total_amount
            FROM order_items
            WHERE order_id = ?
        ''', (order_id,))
        
        totals_result = cursor.fetchone()
        # Обрабатываем разные типы результатов (Row, tuple, dict)
        new_quantity = 0
        new_coin_value = 0
        new_total_amount = 0.0
        
        if totals_result:
            if hasattr(totals_result, 'keys'):  # Row object
                new_quantity = int(totals_result['total_quantity'] if 'total_quantity' in totals_result.keys() else totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result['total_price'] if 'total_price' in totals_result.keys() else totals_result[1] if len(totals_result) > 1 else 0)
                new_total_amount = float(totals_result['total_amount'] if 'total_amount' in totals_result.keys() else totals_result[2] if len(totals_result) > 2 else totals_result[1] if len(totals_result) > 1 else 0)
            elif isinstance(totals_result, dict):
                new_quantity = int(totals_result.get('total_quantity', 0))
                new_coin_value = float(totals_result.get('total_price', 0))
                new_total_amount = float(totals_result.get('total_amount', 0))
            else:
                new_quantity = int(totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result[1] if len(totals_result) > 1 else 0)
                new_total_amount = float(totals_result[2] if len(totals_result) > 2 else totals_result[1] if len(totals_result) > 1 else 0)
        
        # Получаем текущие значения заказа для расчета owed_amount
        cursor.execute('SELECT discount, delivery_cost, payment_status FROM orders WHERE id = ?', (order_id,))
        order_data = cursor.fetchone()
        discount = ''
        delivery_cost = 0.0
        payment_status = ''
        if order_data:
            if hasattr(order_data, 'keys'):
                discount = order_data['discount'] if 'discount' in order_data.keys() else ''
                delivery_cost = float(order_data['delivery_cost'] if 'delivery_cost' in order_data.keys() and order_data['delivery_cost'] is not None else 0)
                payment_status = order_data['payment_status'] if 'payment_status' in order_data.keys() else ''
            else:
                discount = order_data[0] if len(order_data) > 0 else ''
                delivery_cost = float(order_data[1] if len(order_data) > 1 else 0)
                payment_status = order_data[2] if len(order_data) > 2 else ''
        
        # Применяем скидку если есть
        discounted_coin_value = new_coin_value
        discount_percent = 0
        if discount and discount.strip():
            try:
                discount_percent = float(discount.replace('%', '').strip())
                if discount_percent > 0:
                    discounted_coin_value = new_coin_value * (1 - discount_percent / 100)
            except:
                pass
        
        # Итоговая сумма = стоимость монет (со скидкой) + доставка
        final_total_amount = discounted_coin_value + delivery_cost
        
        # Пересчитываем owed_amount
        if payment_status == 'Полностью':
            recalculated_owed_amount = 0.0
        else:
            final_delivery_cost = 0
            if discount_percent == 0:
                final_delivery_cost = delivery_cost
            recalculated_owed_amount = discounted_coin_value + final_delivery_cost
        
        # Обновляем quantity, coin_value, total_amount и owed_amount в таблице orders
        cursor.execute('''
            UPDATE orders SET
                quantity = ?,
                coin_value = ?,
                total_amount = ?,
                owed_amount = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (new_quantity, new_coin_value, final_total_amount, recalculated_owed_amount, order_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True, 
            'quantity': new_quantity,
            'coin_value': new_coin_value,
            'total_amount': new_total_amount
        })
        
    except Exception as e:
        logger.error(f"Ошибка API update order item: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/items', methods=['DELETE'])
def api_delete_all_order_items(order_id):
    """Удалить все позиции из состава заказа"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('DELETE FROM order_items WHERE order_id = ?', (order_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Все позиции удалены'})
        
    except Exception as e:
        logger.error(f"Ошибка API delete all order items: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/items/<int:item_id>', methods=['DELETE'])
def api_delete_order_item(order_id, item_id):
    """Удалить позицию из состава заказа"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('DELETE FROM order_items WHERE id = ? AND order_id = ?', (item_id, order_id))
        
        # Пересчитываем quantity, coin_value, total_amount и owed_amount заказа
        cursor.execute('''
            SELECT 
                COALESCE(SUM(quantity), 0) as total_quantity,
                COALESCE(SUM(total_price), 0) as total_price
            FROM order_items
            WHERE order_id = ?
        ''', (order_id,))
        
        totals_result = cursor.fetchone()
        new_quantity = 0
        new_coin_value = 0
        
        if totals_result:
            if hasattr(totals_result, 'keys'):
                new_quantity = int(totals_result['total_quantity'] if 'total_quantity' in totals_result.keys() else totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result['total_price'] if 'total_price' in totals_result.keys() else totals_result[1] if len(totals_result) > 1 else 0)
            else:
                new_quantity = int(totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result[1] if len(totals_result) > 1 else 0)
        
        # Получаем текущие значения заказа для расчета
        cursor.execute('SELECT discount, delivery_cost, payment_status FROM orders WHERE id = ?', (order_id,))
        order_data = cursor.fetchone()
        discount = ''
        delivery_cost = 0.0
        payment_status = ''
        if order_data:
            if hasattr(order_data, 'keys'):
                discount = order_data['discount'] if 'discount' in order_data.keys() else ''
                delivery_cost = float(order_data['delivery_cost'] if 'delivery_cost' in order_data.keys() and order_data['delivery_cost'] is not None else 0)
                payment_status = order_data['payment_status'] if 'payment_status' in order_data.keys() else ''
            else:
                discount = order_data[0] if len(order_data) > 0 else ''
                delivery_cost = float(order_data[1] if len(order_data) > 1 else 0)
                payment_status = order_data[2] if len(order_data) > 2 else ''
        
        # Применяем скидку если есть
        discounted_coin_value = new_coin_value
        discount_percent = 0
        if discount and discount.strip():
            try:
                discount_percent = float(discount.replace('%', '').strip())
                if discount_percent > 0:
                    discounted_coin_value = new_coin_value * (1 - discount_percent / 100)
            except:
                pass
        
        # Итоговая сумма = стоимость монет (со скидкой) + доставка
        final_total_amount = discounted_coin_value + delivery_cost
        
        # Пересчитываем owed_amount
        if payment_status == 'Полностью':
            recalculated_owed_amount = 0.0
        else:
            final_delivery_cost = 0
            if discount_percent == 0:
                final_delivery_cost = delivery_cost
            recalculated_owed_amount = discounted_coin_value + final_delivery_cost
        
        # Обновляем quantity, coin_value, total_amount и owed_amount в заказе
        cursor.execute('''
            UPDATE orders SET
                quantity = ?,
                coin_value = ?,
                total_amount = ?,
                owed_amount = ?
            WHERE id = ?
        ''', (new_quantity, new_coin_value, final_total_amount, recalculated_owed_amount, order_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка API delete order item: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/items', methods=['PUT'])
def api_save_order_items(order_id):
    """Сохранить весь состав заказа (массовое обновление)"""
    try:
        data = request.get_json()
        items = data.get('items', [])
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Удаляем старые позиции
        cursor.execute('DELETE FROM order_items WHERE order_id = ?', (order_id,))
        
        # Добавляем новые позиции
        for item in items:
            cursor.execute('''
                INSERT INTO order_items (
                    order_id, supply_id, supply_coin_id, coin_description,
                    quantity, unit_price, total_price, loan_repayment, commission_share,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (
                order_id,
                item.get('supply_id'),
                item.get('supply_coin_id'),
                item.get('coin_description'),
                item.get('quantity', 0),
                item.get('unit_price', 0),
                item.get('total_price', 0),
                item.get('loan_repayment', 0),
                item.get('commission_share', 0)
            ))
        
        conn.commit()
        
        # Объединяем дублирующиеся поставки
        merge_duplicate_supplies_in_order(order_id)
        
        # Пересчитываем quantity, coin_value, total_amount и owed_amount заказа
        cursor.execute('''
            SELECT 
                COALESCE(SUM(quantity), 0) as total_quantity,
                COALESCE(SUM(total_price), 0) as total_price
            FROM order_items
            WHERE order_id = ?
        ''', (order_id,))
        
        totals_result = cursor.fetchone()
        new_quantity = 0
        new_coin_value = 0
        
        if totals_result:
            if hasattr(totals_result, 'keys'):
                new_quantity = int(totals_result['total_quantity'] if 'total_quantity' in totals_result.keys() else totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result['total_price'] if 'total_price' in totals_result.keys() else totals_result[1] if len(totals_result) > 1 else 0)
            else:
                new_quantity = int(totals_result[0] if len(totals_result) > 0 else 0)
                new_coin_value = float(totals_result[1] if len(totals_result) > 1 else 0)
        
        # Получаем текущие значения заказа для расчета
        cursor.execute('SELECT discount, delivery_cost, payment_status FROM orders WHERE id = ?', (order_id,))
        order_data = cursor.fetchone()
        discount = ''
        delivery_cost = 0.0
        payment_status = ''
        if order_data:
            if hasattr(order_data, 'keys'):
                discount = order_data['discount'] if 'discount' in order_data.keys() else ''
                delivery_cost = float(order_data['delivery_cost'] if 'delivery_cost' in order_data.keys() and order_data['delivery_cost'] is not None else 0)
                payment_status = order_data['payment_status'] if 'payment_status' in order_data.keys() else ''
            else:
                discount = order_data[0] if len(order_data) > 0 else ''
                delivery_cost = float(order_data[1] if len(order_data) > 1 else 0)
                payment_status = order_data[2] if len(order_data) > 2 else ''
        
        # Применяем скидку если есть
        discounted_coin_value = new_coin_value
        discount_percent = 0
        if discount and discount.strip():
            try:
                discount_percent = float(discount.replace('%', '').strip())
                if discount_percent > 0:
                    discounted_coin_value = new_coin_value * (1 - discount_percent / 100)
            except:
                pass
        
        # Итоговая сумма = стоимость монет (со скидкой) + доставка
        final_total_amount = discounted_coin_value + delivery_cost
        
        # Пересчитываем owed_amount
        if payment_status == 'Полностью':
            recalculated_owed_amount = 0.0
        else:
            final_delivery_cost = 0
            if discount_percent == 0:
                final_delivery_cost = delivery_cost
            recalculated_owed_amount = discounted_coin_value + final_delivery_cost
        
        # Обновляем quantity, coin_value, total_amount и owed_amount в заказе
        cursor.execute('''
            UPDATE orders SET
                quantity = ?,
                coin_value = ?,
                total_amount = ?,
                owed_amount = ?
            WHERE id = ?
        ''', (new_quantity, new_coin_value, final_total_amount, recalculated_owed_amount, order_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка API save order items: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders', methods=['POST'])
def api_create_order():
    """Создать новый заказ"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Вычисляем следующий номер сделки для контрагента
        contractor_id = data.get('contractor_id')
        item_number = data.get('item_number')
        
        if contractor_id and not item_number:
            # Находим максимальный номер сделки для этого контрагента
            cursor.execute('''
                SELECT MAX(CAST(item_number AS INTEGER)) 
                FROM orders 
                WHERE contractor_id = ? AND item_number IS NOT NULL 
                AND item_number != '' AND item_number GLOB '[0-9]*'
            ''', (contractor_id,))
            result = cursor.fetchone()
            max_number = result[0] if result and result[0] is not None else 0
            item_number = str(max_number + 1)
        
        # Проверка уникальности item_number для контрагента
        if contractor_id and item_number and item_number.strip():
            cursor.execute('''
                SELECT id FROM orders 
                WHERE contractor_id = ? AND item_number = ?
                LIMIT 1
            ''', (contractor_id, item_number.strip()))
            existing = cursor.fetchone()
            if existing:
                existing_id = existing['id'] if hasattr(existing, 'keys') else existing[0]
                conn.close()
                return jsonify({
                    'error': f'У этого контрагента уже есть заказ с номером сделки "{item_number}" (ID: {existing_id})'
                }), 400
        
        # Проверка уникальности ucoin_order_id
        ucoin_order_id = (data.get('ucoin_order_id') or '').strip()
        if ucoin_order_id:
            cursor.execute('''
                SELECT id FROM orders WHERE ucoin_order_id = ?
                LIMIT 1
            ''', (ucoin_order_id,))
            existing = cursor.fetchone()
            if existing:
                existing_id = existing['id'] if hasattr(existing, 'keys') else existing[0]
                conn.close()
                return jsonify({
                    'error': f'ID сделки на uCoin "{ucoin_order_id}" уже используется в заказе {existing_id}'
                }), 400
        
        cursor.execute('''
            INSERT INTO orders (
                contractor_id, item_number, ucoin_order_id, created_at, status, payment_status, 
                delivery_status, total_amount, tracking_number, 
                delivery_address, notes, payment_date, owed_amount, linked_order_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            contractor_id,
            item_number or '',
            ucoin_order_id,
            data.get('created_at'),
            data.get('status'),
            data.get('payment_status'),
            data.get('delivery_status'),
            data.get('total_amount'),
            data.get('tracking_number'),
            data.get('delivery_address'),
            data.get('notes'),
            data.get('payment_date', ''),
            data.get('owed_amount', 0),
            data.get('linked_order_id') or None
        ))
        
        conn.commit()
        order_id = cursor.lastrowid
        
        # Проверяем индексацию доставки для контрагента
        delivery_indexation_info = None
        if contractor_id:
            delivery_indexation_info = check_delivery_indexation(contractor_id, conn)
        
        # Автоматически включаем контрагента обратно в ротацию напоминаний при создании нового заказа
        if contractor_id:
            cursor.execute('''
                UPDATE contractors
                SET tag_inactive = 0
                WHERE ROWID = ? AND tag_inactive = 1
            ''', (contractor_id,))
            if cursor.rowcount > 0:
                conn.commit()
                logger.debug(f"Контрагент {contractor_id} автоматически включен обратно в ротацию напоминаний (создан новый заказ {order_id})")
        
        # Отслеживание результата напоминаний: если создан новый заказ для контрагента с активным напоминанием
        if contractor_id:
            # Находим последнее активное напоминание для этого контрагента без order_id_after_reminder
            cursor.execute('''
                SELECT id, reminder_date
                FROM reminder_history
                WHERE contractor_id = ?
                AND is_active = 1
                AND order_id_after_reminder IS NULL
                ORDER BY reminder_date DESC
                LIMIT 1
            ''', (contractor_id,))
            
            reminder = cursor.fetchone()
            if reminder:
                reminder_id = reminder['id'] if hasattr(reminder, 'keys') else reminder[0]
                reminder_date = reminder['reminder_date'] if hasattr(reminder, 'keys') else reminder[1]
                
                # Получаем дату создания заказа
                order_created_at = data.get('created_at') or datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                
                # Если заказ создан после напоминания, обновляем reminder_history
                if order_created_at and reminder_date and order_created_at >= reminder_date:
                    cursor.execute('''
                        UPDATE reminder_history
                        SET order_id_after_reminder = ?,
                            came_after_reminder = 1
                        WHERE id = ?
                    ''', (order_id, reminder_id))
                    conn.commit()
                    logger.debug(f"Обновлено напоминание {reminder_id} для контрагента {contractor_id}: заказ {order_id} создан после напоминания")
        
        # Получаем полные данные созданного заказа для возврата
        cursor.execute('''
            SELECT o.*, c.login as contractor_name, c.avatar_url as contractor_avatar
            FROM orders o
            LEFT JOIN contractors c ON o.contractor_id = c.ROWID
            WHERE o.id = ?
        ''', (order_id,))
        order = cursor.fetchone()
        
        # Получаем описание колонок до закрытия соединения
        columns = [desc[0] for desc in cursor.description] if hasattr(cursor, 'description') and cursor.description else []
        
        conn.close()
        
        if order:
            if hasattr(order, 'keys'):
                order_dict = dict(order)
            else:
                # Преобразуем tuple в dict
                order_dict = dict(zip(columns, order)) if columns else {}
            
            # Добавляем информацию об индексации доставки, если нужно
            if delivery_indexation_info and delivery_indexation_info.get('needs_indexation'):
                order_dict['delivery_indexation_warning'] = delivery_indexation_info
            
            return jsonify(order_dict)
        
        response_data = {'id': order_id, 'success': True}
        # Добавляем информацию об индексации доставки, если нужно
        if delivery_indexation_info and delivery_indexation_info.get('needs_indexation'):
            response_data['delivery_indexation_warning'] = delivery_indexation_info
        
        return jsonify(response_data)
        
    except sqlite3.IntegrityError as e:
        conn.close()
        if 'UNIQUE constraint' in str(e):
            return jsonify({'error': 'Заказ с таким номером сделки для данного контрагента уже существует'}), 400
        return jsonify({'error': str(e)}), 500
    except Exception as e:
        logger.error(f"Ошибка API create order: {e}", exc_info=True)
        conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/import-excel', methods=['POST'])
def api_import_order_excel():
    """Импорт заказа из Excel файла"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'Файл не был загружен'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'Файл не выбран'}), 400
        
        # Проверяем, передается ли order_id для обновления существующего заказа
        order_id_to_update = request.form.get('order_id', type=int)
        
        # Извлекаем данные из имени файла
        filename = file.filename
        # Формат: "контрагент - set99 (SID ucoin_id), дата - uCoin.net.xlsx"
        match = re.search(r'(.+?)\s*-\s*set99\s*\(SID\s*(\d+)\),\s*(\d{2}\.\d{2}\.\d{4})', filename)
        if not match:
            return jsonify({'success': False, 'error': 'Неверный формат имени файла. Ожидается: "контрагент - set99 (SID номер), дата - uCoin.net.xlsx"'}), 400
        
        contractor_name = match.group(1).strip()
        ucoin_order_id = match.group(2)
        order_date_str = match.group(3)
        
        # Конвертируем дату из формата ДД.ММ.ГГГГ в формат БД
        try:
            date_parts = order_date_str.split('.')
            order_date = f"{date_parts[2]}-{date_parts[1]}-{date_parts[0]}"
        except:
            return jsonify({'success': False, 'error': f'Неверный формат даты: {order_date_str}'}), 400
        
        # Ищем контрагента в БД
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Ищем по login или full_name
        cursor.execute('''
            SELECT id FROM contractors 
            WHERE (login = ? OR full_name = ?) AND (contractor_type & 1) = 1
            LIMIT 1
        ''', (contractor_name, contractor_name))
        contractor = cursor.fetchone()
        
        if not contractor:
            return jsonify({'success': False, 'error': f'Контрагент "{contractor_name}" не найден в базе'}), 400
        
        contractor_id = contractor['id']
        
        # Читаем Excel файл
        try:
            df = pd.read_excel(file)
        except Exception as e:
            return jsonify({'success': False, 'error': f'Ошибка чтения Excel файла: {str(e)}'}), 400
        
        # Проверяем наличие необходимых колонок: только Цена и Qty для вычисления стоимости
        required_cols = ['Цена, RUB', 'Qty.']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            return jsonify({'success': False, 'error': f'Отсутствуют колонки: {", ".join(missing_cols)}'}), 400
        
        # Колонка с наименованием поставки - ищем по разным возможным названиям или по позиции (колонка 10, индекс 9)
        supply_name_col = None
        possible_supply_names = ['Ваш комментарий', 'Номер поставки', 'Поставка', 'Поставка №', 'Номер Поставки', 'Supply Number', 'Supply']
        
        for col_name in possible_supply_names:
            if col_name in df.columns:
                supply_name_col = col_name
                break
        
        # Если не нашли по названию, пробуем по позиции (колонка 10, индекс 9)
        if not supply_name_col and len(df.columns) > 9:
            supply_name_col = df.columns[9]
        
        if not supply_name_col:
            return jsonify({'success': False, 'error': 'Не найдена колонка с наименованием поставки. Ожидается колонка "Ваш комментарий" или колонка 10 (индекс 9)'}), 400
        
        # КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ: Заменяем ошибочную поставку 406 на R1 во всем DataFrame
        if supply_name_col in df.columns:
            df[supply_name_col] = df[supply_name_col].replace('406', 'R1')
            # Также обрабатываем случаи, когда значение может быть числом или строкой с пробелами
            df[supply_name_col] = df[supply_name_col].apply(lambda x: 'R1' if str(x).strip() == '406' else x)
            logger.warning("ВНИМАНИЕ: Все вхождения поставки 406 заменены на R1 в импортируемом файле")
        
        # Группируем по поставкам
        grouped = df.groupby(supply_name_col)
        
        # ПРОВЕРКА: Проверяем, что все поставки существуют в базе
        # Собираем уникальные названия поставок из файла, исключая пустые и некорректные значения
        unique_supplies = df[supply_name_col].dropna().unique()
        missing_supplies = []
        
        for supply_name in unique_supplies:
            supply_name_str = str(supply_name).strip()
            # Пропускаем пустые строки, '000', 'nan' и другие некорректные значения
            if not supply_name_str or supply_name_str == '000' or supply_name_str == 'nan' or supply_name_str.lower() == 'none':
                continue
            
            # КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ: Поставка 406 - ошибочная, заменяем на R1
            if supply_name_str == '406':
                logger.warning(f"Обнаружена ошибочная поставка 406, заменяем на R1")
                supply_name_str = 'R1'
                
            cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_name_str,))
            existing = cursor.fetchone()
            
            if not existing:
                # Находим первую строку с этой поставкой для указания номера строки
                first_row_idx = df[df[supply_name_col] == supply_name].index[0]
                # В Excel строки начинаются с 1, плюс заголовок = +2, минус индекс (0-based) = +1
                excel_row_number = first_row_idx + 2
                missing_supplies.append({
                    'supply_name': supply_name_str,
                    'row_number': excel_row_number,
                    'excel_row': first_row_idx + 2  # +2 потому что в Excel строки с 1, плюс заголовок
                })
        
        # Если есть отсутствующие поставки - возвращаем ошибку с деталями
        if missing_supplies:
            error_messages = []
            for missing in missing_supplies:
                error_messages.append(f"Строка {missing['excel_row']}: поставка '{missing['supply_name']}' не найдена в базе")
            
            error_text = "Не найдены следующие поставки:\n" + "\n".join(error_messages)
            error_text += "\n\nПожалуйста, создайте отсутствующие поставки вручную и повторите импорт."
            
            conn.close()
            return jsonify({
                'success': False, 
                'error': error_text,
                'missing_supplies': [m['supply_name'] for m in missing_supplies],
                'details': missing_supplies
            }), 400
        
        # Вычисляем общее количество и стоимость для заказа (сумма по всем поставкам)
        total_quantity = int(df['Qty.'].sum())
        total_amount = float((df['Цена, RUB'] * df['Qty.']).sum())
        
        # Если order_id передан - обновляем существующий заказ, иначе создаем новый
        if order_id_to_update:
            # Получаем текущий статус заказа перед обновлением
            cursor.execute('SELECT status FROM orders WHERE id = ?', (order_id_to_update,))
            current_status_row = cursor.fetchone()
            current_status = current_status_row[0] if current_status_row and (isinstance(current_status_row, tuple) or hasattr(current_status_row, '__getitem__')) else None
            
            # Обновляем существующий заказ
            cursor.execute('''
                UPDATE orders SET
                    quantity = ?,
                    total_amount = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (total_quantity, total_amount, order_id_to_update))
            
            # Удаляем ВСЕ старые позиции заказа перед импортом новых данных
            # Это гарантирует, что не останется старых или резервных позиций
            cursor.execute('''
                DELETE FROM order_items 
                WHERE order_id = ?
            ''', (order_id_to_update,))
            
            # Автоматически меняем статус на "Собрать" если заказ в ранних статусах
            # Статусы до "Собрать": "Копит", "Жду решения", "Скан", "Расписать"
            early_statuses = ['Копит', 'Жду решения', 'Скан', 'Расписать']
            if current_status in early_statuses:
                cursor.execute('''
                    UPDATE orders SET status = 'Собрать' WHERE id = ?
                ''', (order_id_to_update,))
                logger.debug(f"Заказ {order_id_to_update} автоматически переведен из статуса '{current_status}' в 'Собрать' после импорта Excel")
            
            order_id = order_id_to_update
        else:
            # Вычисляем следующий номер сделки для контрагента
            cursor.execute('''
                SELECT MAX(CAST(item_number AS INTEGER)) 
                FROM orders 
                WHERE contractor_id = ? AND item_number IS NOT NULL 
                AND item_number != '' AND item_number GLOB '[0-9]*'
            ''', (contractor_id,))
            result = cursor.fetchone()
            max_number = result[0] if result and result[0] is not None else 0
            item_number = str(max_number + 1)
            
            # Проверка уникальности item_number для контрагента
            if contractor_id and item_number and item_number.strip():
                cursor.execute('''
                    SELECT id FROM orders 
                    WHERE contractor_id = ? AND item_number = ?
                    LIMIT 1
                ''', (contractor_id, item_number.strip()))
                existing = cursor.fetchone()
                if existing:
                    existing_id = existing['id'] if hasattr(existing, 'keys') else existing[0]
                    conn.close()
                    return jsonify({
                        'error': f'У этого контрагента уже есть заказ с номером сделки "{item_number}" (ID: {existing_id})'
                    }), 400
            
            # Создаем новый заказ
            # При импорте Excel файл уже расписан, поэтому сразу ставим статус "Собрать"
            cursor.execute('''
                INSERT INTO orders (
                    contractor_id, item_number, ucoin_order_id, created_at, status, payment_status,
                    quantity, total_amount
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                contractor_id, item_number, ucoin_order_id, order_date, 'Собрать', 'Не оплачен',
                total_quantity, total_amount
            ))
            order_id = cursor.lastrowid
        
        # Обрабатываем каждую поставку
        for supply_name, group_df in grouped:
            # Пропускаем пустые, NaN или некорректные поставки
            supply_name_str = str(supply_name).strip() if supply_name and pd.notna(supply_name) else ''
            
            # Пропускаем пустые строки, '000' и другие некорректные значения
            if not supply_name_str or supply_name_str == '000' or supply_name_str == 'nan' or supply_name_str.lower() == 'none':
                logger.debug(f"Пропускаем некорректную поставку: '{supply_name}'")
                continue
            
            # КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ: Поставка 406 - ошибочная, заменяем на R1
            if supply_name_str == '406':
                logger.warning(f"Обнаружена ошибочная поставка 406, заменяем на R1")
                supply_name_str = 'R1'
            
            # Вычисляем количество и стоимость для поставки
            supply_quantity = int(group_df['Qty.'].sum())
            supply_amount = float((group_df['Цена, RUB'] * group_df['Qty.']).sum())
            
            # ИНВЕНТАРИЗАЦИЯ: Освобождаем ячейки проданных монет
            # Колонка 11 (индекс 10) содержит код: 5 цифр для альбомов 1-5,7-9 или 4 цифры для альбома 6
            # Префикс (номер поставки) берется из колонки 10 (supply_name_str)
            coin_identifier_col_idx = 10  # Индекс 10 = колонка 11
            if len(df.columns) > coin_identifier_col_idx:
                coin_identifier_col = df.columns[coin_identifier_col_idx]
                
                # Обрабатываем каждую строку в группе поставки
                for idx, row in group_df.iterrows():
                    coin_code_raw = row[coin_identifier_col] if coin_identifier_col in row else None
                    
                    if coin_code_raw and pd.notna(coin_code_raw):
                        coin_code_str = str(coin_code_raw).strip()
                        
                        # Формируем полный идентификатор: префикс (номер поставки) + "*" + код
                        # Альбом 6: 4 цифры (6 + лист(2) + ряд(1)) + может быть плюс в конце для сохранения 5-значного формата
                        # Остальные альбомы: 5 цифр (альбом(1) + лист(2) + ряд(1) + ячейка(1))
                        # Убираем плюс в конце, если есть (для альбома 6)
                        coin_code_clean = coin_code_str.rstrip('+')
                        if len(coin_code_clean) == 4 and coin_code_clean.isdigit() and coin_code_clean[0] == '6':
                            # Альбом 6: 4 цифры - 6 + лист(2) + ряд(1)
                            full_identifier = f"{supply_name_str}*{coin_code_clean}"
                            
                            # Для альбома 6: уменьшаем количество монет в ряду (coins_count)
                            # Если coins_count > 1, уменьшаем на 1, иначе помечаем ряд как пустой
                            cursor.execute('''
                                SELECT coins_count FROM coin_locations
                                WHERE coin_identifier = ? AND album_number = 6
                                LIMIT 1
                            ''', (full_identifier,))
                            row_data = cursor.fetchone()
                            
                            if row_data:
                                current_count = row_data[0] if hasattr(row_data, 'keys') else row_data[0]
                                if current_count and current_count > 1:
                                    # Уменьшаем количество монет в ряду
                                    cursor.execute('''
                                        UPDATE coin_locations
                                        SET coins_count = coins_count - 1, updated_at = CURRENT_TIMESTAMP
                                        WHERE coin_identifier = ? AND album_number = 6
                                    ''', (full_identifier,))
                                    logger.debug(f"Уменьшено количество монет в ряду {full_identifier} (было {current_count}, стало {current_count - 1})")
                                else:
                                    # Количество = 0 или 1, помечаем ряд как пустой
                                    cursor.execute('''
                                        UPDATE coin_locations
                                        SET status = 'empty', coins_count = 0, updated_at = CURRENT_TIMESTAMP
                                        WHERE coin_identifier = ? AND album_number = 6
                                    ''', (full_identifier,))
                                    logger.debug(f"Ряд {full_identifier} помечен как пустой (альбом 6)")
                            else:
                                # Ячейка не найдена - просто логируем, не создаем автоматически
                                logger.debug(f"Ячейка {full_identifier} не найдена в базе (альбом 6). Запись не создана - создавайте листы вручную через интерфейс.")
                        elif len(coin_code_str) == 5 and coin_code_str.isdigit():
                            # Остальные альбомы: 5 цифр - альбом(1) + лист(2) + ряд(1) + ячейка(1)
                            full_identifier = f"{supply_name_str}*{coin_code_str}"
                            
                            # Обновляем статус ячейки на 'empty' (освобождаем ячейку)
                            cursor.execute('''
                                UPDATE coin_locations
                                SET status = 'empty', updated_at = CURRENT_TIMESTAMP
                                WHERE coin_identifier = ?
                            ''', (full_identifier,))
                            
                            if cursor.rowcount > 0:
                                logger.debug(f"Освобождена ячейка {full_identifier} (монета продана)")
                            else:
                                # Ячейка не найдена - просто логируем, не создаем автоматически
                                logger.debug(f"Ячейка {full_identifier} не найдена в базе. Запись не создана - создавайте листы вручную через интерфейс.")
                        else:
                            logger.warning(f"Некорректный формат кода: {coin_code_str} (ожидается 4 цифры для альбома 6 или 5 цифр для остальных)")
            
            # Пропускаем поставки с нулевым количеством или стоимостью
            if supply_quantity <= 0 or supply_amount <= 0:
                logger.debug(f"Пропускаем поставку с нулевыми значениями: '{supply_name_str}' (qty={supply_quantity}, amount={supply_amount})")
                continue
            
            # Получаем supply_id из существующей поставки (уже проверили выше)
            cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_name_str,))
            existing_supply = cursor.fetchone()
            
            # Поставка уже проверена выше, поэтому должна существовать
            if not existing_supply:
                logger.warning(f"Поставка '{supply_name_str}' не найдена в базе, пропускаем")
                continue
            
            if hasattr(existing_supply, 'keys'):
                supply_id = existing_supply['ROWID']
            else:
                supply_id = existing_supply[0]  # ROWID из tuple
            logger.debug(f"Используем существующую поставку: supply_number={supply_name_str}, ROWID={supply_id}")
            
            # Получаем данные поставки для расчета комиссии
            commission_share = 0.0
            cursor.execute('''
                SELECT is_commission, commission_percent
                FROM supplies
                WHERE ROWID = ?
            ''', (supply_id,))
            supply_info = cursor.fetchone()
            
            if supply_info:
                if hasattr(supply_info, 'keys'):
                    is_commission = bool(supply_info['is_commission']) if supply_info['is_commission'] else False
                    commission_percent = float(supply_info['commission_percent']) if supply_info['commission_percent'] else 0.0
                else:
                    is_commission = bool(supply_info[0]) if supply_info[0] else False
                    commission_percent = float(supply_info[1]) if supply_info[1] else 0.0
                
                # Если поставка комиссионная и процент указан - рассчитываем комиссию
                if is_commission and commission_percent > 0:
                    # Получаем информацию о заказе для расчета оплаченной доли
                    cursor.execute('''
                        SELECT total_amount, owed_amount, payment_status
                        FROM orders
                        WHERE id = ?
                    ''', (order_id,))
                    order_info = cursor.fetchone()
                    
                    paid_ratio = 1.0  # По умолчанию считаем, что оплачено полностью
                    if order_info:
                        if hasattr(order_info, 'keys'):
                            total_amount = float(order_info['total_amount'] if 'total_amount' in order_info.keys() and order_info['total_amount'] else 0)
                            owed_amount = float(order_info['owed_amount'] if 'owed_amount' in order_info.keys() and order_info['owed_amount'] else 0)
                            payment_status = order_info['payment_status'] if 'payment_status' in order_info.keys() and order_info['payment_status'] else ''
                        else:
                            total_amount = float(order_info[0] or 0) if len(order_info) > 0 else 0
                            owed_amount = float(order_info[1] or 0) if len(order_info) > 1 else 0
                            payment_status = order_info[2] if len(order_info) > 2 else ''
                        
                        # Если заказ полностью оплачен - комиссия от полной суммы
                        if payment_status == 'Полностью' or (total_amount > 0 and owed_amount == 0):
                            paid_ratio = 1.0
                        # Если заказ не полностью оплачен - считаем пропорцию
                        elif total_amount > 0 and owed_amount > 0:
                            paid_amount = total_amount - owed_amount
                            paid_ratio = paid_amount / total_amount if total_amount > 0 else 0.0
                            paid_ratio = max(0.0, min(1.0, paid_ratio))  # Ограничиваем от 0 до 1
                    
                    # Комиссия рассчитывается от оплаченной части суммы
                    paid_amount_for_item = supply_amount * paid_ratio
                    commission_share = paid_amount_for_item * (commission_percent / 100)
                    logger.debug(f"Excel импорт: Рассчитана комиссия для supply_id={supply_id} ({supply_name_str}): {commission_percent}% от {paid_amount_for_item:.2f} (оплачено {paid_ratio*100:.1f}% от {supply_amount}) = {commission_share:.2f}")
            
            # Создаем позицию заказа, связывающую заказ с поставкой
            # Это нужно, чтобы в карточке заказа отображались поставки
            cursor.execute('''
                INSERT INTO order_items (
                    order_id, supply_id, coin_description, quantity, total_price, commission_share
                ) VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                order_id,
                supply_id,
                supply_name_str,  # Описание = наименование поставки
                    supply_quantity,
                    supply_amount,
                    commission_share
                ))
        
        conn.commit()
        
        # Объединяем дублирующиеся поставки
        merge_duplicate_supplies_in_order(order_id)
        
        conn.close()
        
        return jsonify({
            'success': True,
            'order_id': order_id,
            'total_items': len(df),
            'supplies_linked': len(grouped)
        })
        
    except Exception as e:
        import traceback
        logger.error(f"Ошибка импорта Excel: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/upload-file', methods=['POST'])
def api_upload_order_file(order_id):
    """Загрузить файл uCoin для заказа без импорта"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'Файл не был загружен'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'Файл не выбран'}), 400
        
        # Проверяем расширение файла
        if not ('.' in file.filename and file.filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS):
            return jsonify({'success': False, 'error': 'Недопустимый формат файла. Разрешены только .xlsx и .xls'}), 400
        
        # Проверяем существование заказа
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM orders WHERE id = ?', (order_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'success': False, 'error': 'Заказ не найден'}), 404
        
        # Создаем таблицу для хранения информации о файлах, если её нет
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS order_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        ''')
        
        # Создаем папку для загрузки, если её нет
        if not os.path.exists(UPLOAD_FOLDER):
            os.makedirs(UPLOAD_FOLDER)
        
        # Генерируем уникальное имя файла
        timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_filename = secure_filename(file.filename)
        file_extension = safe_filename.rsplit('.', 1)[1].lower()
        unique_filename = f"{order_id}_{timestamp}.{file_extension}"
        file_path = os.path.join(UPLOAD_FOLDER, unique_filename)
        
        # Сохраняем файл
        file.save(file_path)
        
        # Сохраняем информацию о файле в БД
        cursor.execute('''
            INSERT INTO order_files (order_id, filename, original_filename, file_path)
            VALUES (?, ?, ?, ?)
        ''', (order_id, unique_filename, file.filename, file_path))
        
        # Проверяем статус заказа и обновляем, если нужно
        # При загрузке файла всегда переводим в "Собрать", если статус еще не "Собрать" или выше
        cursor.execute('SELECT status FROM orders WHERE id = ?', (order_id,))
        order_status = cursor.fetchone()
        
        status_updated = False
        if order_status:
            # Получаем текущий статус (поддерживаем разные форматы ответа БД)
            if hasattr(order_status, 'keys'):
                current_status = order_status['status']
            elif isinstance(order_status, tuple):
                current_status = order_status[0]
            else:
                current_status = order_status[0] if len(order_status) > 0 else None
            
            # Статусы, которые идут после "Собрать" в цепочке (не меняем их)
            later_statuses = ['Упаковать', 'Готов к отправке', 'Встреча', 'В пути', 'Доставлен', 'Получен']
            
            # Если статус не "Собрать" и не один из более поздних - меняем на "Собрать"
            if current_status and current_status != 'Собрать' and current_status not in later_statuses:
                cursor.execute('''
                    UPDATE orders SET status = 'Собрать' WHERE id = ?
                ''', (order_id,))
                status_updated = True
                logger.debug(f"Заказ {order_id} автоматически переведен из статуса '{current_status}' в 'Собрать' после загрузки файла")
        
        conn.commit()
        file_id = cursor.lastrowid
        conn.close()
        
        return jsonify({
            'success': True,
            'file_id': file_id,
            'filename': file.filename,
            'message': 'Файл успешно загружен',
            'status_updated': status_updated,
            'new_status': 'Собрать' if status_updated else None
        })
        
    except Exception as e:
        logger.error(f"Ошибка загрузки файла: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        # Закрываем соединение с БД, если оно было открыто
        if 'conn' in locals():
            try:
                conn.rollback()
                conn.close()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/files', methods=['GET'])
def api_get_order_files(order_id):
    """Получить список загруженных файлов для заказа"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Убеждаемся что таблица существует
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS order_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        ''')
        
        cursor.execute('''
            SELECT id, filename, original_filename, uploaded_at
            FROM order_files
            WHERE order_id = ?
            ORDER BY uploaded_at DESC
        ''', (order_id,))
        
        files = cursor.fetchall()
        conn.close()
        
        result = []
        for file_row in files:
            result.append({
                'id': file_row[0],
                'filename': file_row[1],
                'original_filename': file_row[2],
                'uploaded_at': file_row[3]
            })
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка получения списка файлов: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/files/<int:file_id>/download', methods=['GET'])
def api_download_order_file(order_id, file_id):
    """Скачать загруженный файл"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT file_path, original_filename
            FROM order_files
            WHERE id = ? AND order_id = ?
        ''', (file_id, order_id))
        
        file_info = cursor.fetchone()
        conn.close()
        
        if not file_info:
            return jsonify({'error': 'Файл не найден'}), 404
        
        file_path = file_info[0]
        original_filename = file_info[1]
        
        if not os.path.exists(file_path):
            return jsonify({'error': 'Файл не существует на диске'}), 404
        
        return send_from_directory(
            os.path.dirname(file_path),
            os.path.basename(file_path),
            as_attachment=True,
            download_name=original_filename
        )
        
    except Exception as e:
        logger.error(f"Ошибка скачивания файла: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/files/<int:file_id>', methods=['DELETE'])
def api_delete_order_file(order_id, file_id):
    """Удалить файл, прикрепленный к заказу"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем информацию о файле
        cursor.execute('''
            SELECT file_path, original_filename
            FROM order_files
            WHERE id = ? AND order_id = ?
        ''', (file_id, order_id))
        
        file_row = cursor.fetchone()
        if not file_row:
            conn.close()
            return jsonify({'error': 'Файл не найден'}), 404
        
        file_path = file_row[0]
        original_filename = file_row[1]
        
        # Удаляем запись из БД
        cursor.execute('DELETE FROM order_files WHERE id = ? AND order_id = ?', (file_id, order_id))
        
        # Удаляем физический файл
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception as e:
                logger.warning(f"не удалось удалить файл {file_path}: {e}")
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': f'Файл "{original_filename}" успешно удален'
        })
        
    except Exception as e:
        logger.error(f"Ошибка удаления файла: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/files/<int:file_id>/import', methods=['POST'])
def api_import_from_uploaded_file(order_id, file_id):
    """Импортировать данные из ранее загруженного файла"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT file_path, original_filename
            FROM order_files
            WHERE id = ? AND order_id = ?
        ''', (file_id, order_id))
        
        file_info = cursor.fetchone()
        if not file_info:
            conn.close()
            return jsonify({'success': False, 'error': 'Файл не найден'}), 404
        
        file_path = file_info[0]
        original_filename = file_info[1]
        
        if not os.path.exists(file_path):
            conn.close()
            return jsonify({'success': False, 'error': 'Файл не существует на диске'}), 404
        
        # Читаем Excel файл и импортируем данные
        # Используем ту же логику что и в api_import_order_excel
        filename = original_filename
        
        # Извлекаем данные из имени файла
        match = re.search(r'(.+?)\s*-\s*set99\s*\(SID\s*(\d+)\),\s*(\d{2}\.\d{2}\.\d{4})', filename)
        if not match:
            conn.close()
            return jsonify({'success': False, 'error': 'Неверный формат имени файла. Ожидается: "контрагент - set99 (SID номер), дата - uCoin.net.xlsx"'}), 400
        
        contractor_name = match.group(1).strip()
        ucoin_order_id = match.group(2)
        order_date_str = match.group(3)
        
        # Конвертируем дату
        try:
            date_parts = order_date_str.split('.')
            order_date = f"{date_parts[2]}-{date_parts[1]}-{date_parts[0]}"
        except:
            conn.close()
            return jsonify({'success': False, 'error': f'Неверный формат даты: {order_date_str}'}), 400
        
        # Ищем контрагента
        cursor.execute('''
            SELECT id FROM contractors 
            WHERE (login = ? OR full_name = ?) AND (contractor_type & 1) = 1
            LIMIT 1
        ''', (contractor_name, contractor_name))
        contractor = cursor.fetchone()
        
        if not contractor:
            conn.close()
            return jsonify({'success': False, 'error': f'Контрагент "{contractor_name}" не найден в базе'}), 400
        
        contractor_id = contractor[0] if isinstance(contractor, tuple) else contractor['id']
        
        # Читаем Excel файл
        try:
            df = pd.read_excel(file_path)
        except Exception as e:
            conn.close()
            return jsonify({'success': False, 'error': f'Ошибка чтения Excel файла: {str(e)}'}), 400
        
        # Проверяем наличие необходимых колонок
        # Для колонки с номером поставки ищем по разным возможным названиям или по позиции
        # Может быть на индексе 8 (колонка 9) или индексе 9 (колонка 10) в зависимости от формата файла
        supply_number_col = None
        possible_supply_names = ['Ваш комментарий', 'Номер поставки', 'Поставка', 'Поставка №', 'Номер Поставки', 'Номер', 'Supply Number', 'Supply']
        
        for col_name in possible_supply_names:
            if col_name in df.columns:
                supply_number_col = col_name
                break
        
        # Если не нашли по названию, пробуем по позиции
        # Сначала пробуем индекс 9 (колонка 10), потом индекс 8 (колонка 9)
        if not supply_number_col:
            if len(df.columns) > 9:
                supply_number_col = df.columns[9]
            elif len(df.columns) > 8:
                supply_number_col = df.columns[8]
        
        # Проверяем обязательные колонки
        required_columns = ['Qty.', 'Цена, RUB']
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            conn.close()
            return jsonify({'success': False, 'error': f'Отсутствуют необходимые колонки: {", ".join(missing_columns)}'}), 400
        
        if not supply_number_col:
            conn.close()
            return jsonify({'success': False, 'error': 'Не найдена колонка с номером поставки. Ожидается колонка "Номер поставки", "Номер", "Ваш комментарий" или колонка 9-10 (индекс 8-9)'}), 400
        
        # Группируем по поставкам
        grouped = df.groupby(supply_number_col)
        
        # Получаем текущий статус заказа перед обновлением
        cursor.execute('SELECT status FROM orders WHERE id = ?', (order_id,))
        current_status_row = cursor.fetchone()
        current_status = current_status_row[0] if current_status_row and (isinstance(current_status_row, tuple) or hasattr(current_status_row, '__getitem__')) else None
        
        # Обновляем существующий заказ
        cursor.execute('''
            UPDATE orders 
            SET contractor_id = ?, ucoin_order_id = ?, created_at = ?
            WHERE id = ?
        ''', (contractor_id, ucoin_order_id, order_date, order_id))
        
        # Удаляем старые элементы заказа
        cursor.execute('DELETE FROM order_items WHERE order_id = ?', (order_id,))
        
        # Автоматически меняем статус на "Собрать" если заказ в ранних статусах
        # Статусы до "Собрать": "Копит", "Жду решения", "Скан", "Расписать"
        early_statuses = ['Копит', 'Жду решения', 'Скан', 'Расписать']
        if current_status in early_statuses:
            cursor.execute('''
                UPDATE orders SET status = 'Собрать' WHERE id = ?
            ''', (order_id,))
            logger.debug(f"Заказ {order_id} автоматически переведен из статуса '{current_status}' в 'Собрать' после импорта из загруженного файла")
        
        # Добавляем новые элементы
        total_quantity = 0
        total_amount = 0.0
        
        for supply_name, group_df in grouped:
            supply_quantity = int(group_df['Qty.'].sum())
            supply_amount = float((group_df['Цена, RUB'] * group_df['Qty.']).sum())
            
            # Ищем поставку по номеру
            supply_name_str = str(supply_name).strip() if supply_name and pd.notna(supply_name) else ''
            cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_name_str,))
            supply = cursor.fetchone()
            
            supply_id = supply[0] if supply else None
            
            # ИНВЕНТАРИЗАЦИЯ: Освобождаем ячейки проданных монет
            # Колонка 11 (индекс 10) содержит код: 5 цифр для альбомов 1-5,7-9 или 4 цифры для альбома 6
            # Префикс (номер поставки) берется из колонки 10 (supply_name_str)
            coin_identifier_col_idx = 10  # Индекс 10 = колонка 11
            if len(df.columns) > coin_identifier_col_idx:
                coin_identifier_col = df.columns[coin_identifier_col_idx]
                
                # Обрабатываем каждую строку в группе поставки
                for idx, row in group_df.iterrows():
                    coin_code_raw = row[coin_identifier_col] if coin_identifier_col in row else None
                    
                    if coin_code_raw and pd.notna(coin_code_raw):
                        coin_code_str = str(coin_code_raw).strip()
                        
                        # Формируем полный идентификатор: префикс (номер поставки) + "*" + код
                        # Альбом 6: 4 цифры (6 + лист(2) + ряд(1)) + может быть плюс в конце для сохранения 5-значного формата
                        # Остальные альбомы: 5 цифр (альбом(1) + лист(2) + ряд(1) + ячейка(1))
                        # Убираем плюс в конце, если есть (для альбома 6)
                        coin_code_clean = coin_code_str.rstrip('+')
                        if len(coin_code_clean) == 4 and coin_code_clean.isdigit() and coin_code_clean[0] == '6':
                            # Альбом 6: 4 цифры - 6 + лист(2) + ряд(1)
                            full_identifier = f"{supply_name_str}*{coin_code_clean}"
                            
                            # Для альбома 6: уменьшаем количество монет в ряду (coins_count)
                            # Если coins_count > 1, уменьшаем на 1, иначе помечаем ряд как пустой
                            cursor.execute('''
                                SELECT coins_count FROM coin_locations
                                WHERE coin_identifier = ? AND album_number = 6
                                LIMIT 1
                            ''', (full_identifier,))
                            row_data = cursor.fetchone()
                            
                            if row_data:
                                current_count = row_data[0] if hasattr(row_data, 'keys') else row_data[0]
                                if current_count and current_count > 1:
                                    # Уменьшаем количество монет в ряду
                                    cursor.execute('''
                                        UPDATE coin_locations
                                        SET coins_count = coins_count - 1, updated_at = CURRENT_TIMESTAMP
                                        WHERE coin_identifier = ? AND album_number = 6
                                    ''', (full_identifier,))
                                    logger.debug(f"Уменьшено количество монет в ряду {full_identifier} (было {current_count}, стало {current_count - 1})")
                                else:
                                    # Количество = 0 или 1, помечаем ряд как пустой
                                    cursor.execute('''
                                        UPDATE coin_locations
                                        SET status = 'empty', coins_count = 0, updated_at = CURRENT_TIMESTAMP
                                        WHERE coin_identifier = ? AND album_number = 6
                                    ''', (full_identifier,))
                                    logger.debug(f"Ряд {full_identifier} помечен как пустой (альбом 6)")
                            else:
                                # Ячейка не найдена - просто логируем, не создаем автоматически
                                logger.debug(f"Ячейка {full_identifier} не найдена в базе (альбом 6). Запись не создана - создавайте листы вручную через интерфейс.")
                        elif len(coin_code_str) == 5 and coin_code_str.isdigit():
                            # Остальные альбомы: 5 цифр - альбом(1) + лист(2) + ряд(1) + ячейка(1)
                            full_identifier = f"{supply_name_str}*{coin_code_str}"
                            
                            # Обновляем статус ячейки на 'empty' (освобождаем ячейку)
                            cursor.execute('''
                                UPDATE coin_locations
                                SET status = 'empty', updated_at = CURRENT_TIMESTAMP
                                WHERE coin_identifier = ?
                            ''', (full_identifier,))
                            
                            if cursor.rowcount > 0:
                                logger.debug(f"Освобождена ячейка {full_identifier} (монета продана)")
                            else:
                                # Ячейка не найдена - просто логируем, не создаем автоматически
                                logger.debug(f"Ячейка {full_identifier} не найдена в базе. Запись не создана - создавайте листы вручную через интерфейс.")
                        else:
                            logger.warning(f"Некорректный формат кода: {coin_code_str} (ожидается 4 цифры для альбома 6 или 5 цифр для остальных)")
            
            # Получаем данные поставки для расчета комиссии
            commission_share = 0.0
            if supply_id:
                cursor.execute('''
                    SELECT is_commission, commission_percent
                    FROM supplies
                    WHERE ROWID = ?
                ''', (supply_id,))
                supply_info = cursor.fetchone()
                
                if supply_info:
                    if hasattr(supply_info, 'keys'):
                        is_commission = bool(supply_info['is_commission']) if supply_info['is_commission'] else False
                        commission_percent = float(supply_info['commission_percent']) if supply_info['commission_percent'] else 0.0
                    else:
                        is_commission = bool(supply_info[0]) if supply_info[0] else False
                        commission_percent = float(supply_info[1]) if supply_info[1] else 0.0
                    
                    # Если поставка комиссионная и процент указан - рассчитываем комиссию
                    if is_commission and commission_percent > 0:
                        # Получаем информацию о заказе для расчета оплаченной доли
                        cursor.execute('''
                            SELECT total_amount, owed_amount, payment_status
                            FROM orders
                            WHERE id = ?
                        ''', (order_id,))
                        order_info = cursor.fetchone()
                        
                        paid_ratio = 1.0  # По умолчанию считаем, что оплачено полностью
                        if order_info:
                            if hasattr(order_info, 'keys'):
                                total_amount = float(order_info['total_amount'] if 'total_amount' in order_info.keys() and order_info['total_amount'] else 0)
                                owed_amount = float(order_info['owed_amount'] if 'owed_amount' in order_info.keys() and order_info['owed_amount'] else 0)
                                payment_status = order_info['payment_status'] if 'payment_status' in order_info.keys() and order_info['payment_status'] else ''
                            else:
                                total_amount = float(order_info[0] or 0) if len(order_info) > 0 else 0
                                owed_amount = float(order_info[1] or 0) if len(order_info) > 1 else 0
                                payment_status = order_info[2] if len(order_info) > 2 else ''
                            
                            # Если заказ полностью оплачен - комиссия от полной суммы
                            if payment_status == 'Полностью' or (total_amount > 0 and owed_amount == 0):
                                paid_ratio = 1.0
                            # Если заказ не полностью оплачен - считаем пропорцию
                            elif total_amount > 0 and owed_amount > 0:
                                paid_amount = total_amount - owed_amount
                                paid_ratio = paid_amount / total_amount if total_amount > 0 else 0.0
                                paid_ratio = max(0.0, min(1.0, paid_ratio))  # Ограничиваем от 0 до 1
                        
                        # Комиссия рассчитывается от оплаченной части суммы
                        paid_amount_for_item = supply_amount * paid_ratio
                        commission_share = paid_amount_for_item * (commission_percent / 100)
                        logger.debug(f"импорт из файла: Рассчитана комиссия для supply_id={supply_id} ({supply_name}): {commission_percent}% от {paid_amount_for_item:.2f} (оплачено {paid_ratio*100:.1f}% от {supply_amount}) = {commission_share:.2f}")
            
            cursor.execute('''
                INSERT INTO order_items (order_id, supply_id, quantity, total_price, coin_description, commission_share)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (order_id, supply_id, supply_quantity, supply_amount, supply_name, commission_share))
            
            total_quantity += supply_quantity
            total_amount += supply_amount
        
        # Обновляем общие данные заказа
        cursor.execute('''
            UPDATE orders 
            SET quantity = ?, coin_value = ?, total_amount = ?
            WHERE id = ?
        ''', (total_quantity, total_amount, total_amount, order_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'order_id': order_id,
            'total_items': len(df),
            'supplies_linked': len(grouped)
        })
        
    except Exception as e:
        logger.error(f"Ошибка импорта из загруженного файла: {e}", exc_info=True)
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/orders/completed-with-reserved', methods=['GET'])
def api_completed_orders_with_reserved():
    """Получить список завершенных заказов, в которых есть позиция 'Зарезервировано'"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Ищем завершенные заказы (status = 'Получен' и is_completed = 1)
        # у которых есть позиции с coin_description = 'Зарезервировано' или supply_id IS NULL
        cursor.execute('''
            SELECT DISTINCT
                o.id,
                o.item_number,
                o.ucoin_order_id,
                o.created_at,
                o.status,
                o.payment_status,
                o.delivery_status,
                o.total_amount,
                o.is_completed,
                c.login as contractor_name,
                c.full_name as contractor_full_name,
                c.avatar_url as contractor_avatar,
                GROUP_CONCAT(oi.id) as reserved_item_ids,
                GROUP_CONCAT(oi.coin_description) as coin_descriptions,
                GROUP_CONCAT(oi.quantity) as quantities,
                GROUP_CONCAT(oi.total_price) as total_prices
            FROM orders o
            INNER JOIN order_items oi ON o.id = oi.order_id
            LEFT JOIN contractors c ON o.contractor_id = c.ROWID
            WHERE o.status = 'Получен' 
                AND o.is_completed = 1
                AND (oi.supply_id IS NULL 
                     OR oi.coin_description = 'Зарезервировано'
                     OR oi.coin_description LIKE '%Зарезервировано%')
            GROUP BY o.id
            ORDER BY o.created_at DESC
        ''')
        
        orders = []
        for row in cursor.fetchall():
            if hasattr(row, 'keys'):
                order_dict = {
                    'id': row['id'],
                    'item_number': row['item_number'],
                    'ucoin_order_id': row['ucoin_order_id'],
                    'created_at': row['created_at'],
                    'status': row['status'],
                    'payment_status': row['payment_status'],
                    'delivery_status': row['delivery_status'],
                    'total_amount': float(row['total_amount']) if row['total_amount'] else 0.0,
                    'is_completed': bool(row['is_completed']) if row['is_completed'] else False,
                    'contractor_name': row['contractor_name'],
                    'contractor_full_name': row['contractor_full_name'],
                    'contractor_avatar': row['contractor_avatar'],
                    'reserved_item_ids': row['reserved_item_ids'] if row['reserved_item_ids'] else '',
                    'coin_descriptions': row['coin_descriptions'] if row['coin_descriptions'] else '',
                    'quantities': row['quantities'] if row['quantities'] else '',
                    'total_prices': row['total_prices'] if row['total_prices'] else ''
                }
            else:
                order_dict = {
                    'id': row[0],
                    'item_number': row[1],
                    'ucoin_order_id': row[2],
                    'created_at': row[3],
                    'status': row[4],
                    'payment_status': row[5],
                    'delivery_status': row[6],
                    'total_amount': float(row[7]) if row[7] else 0.0,
                    'is_completed': bool(row[8]) if row[8] else False,
                    'contractor_name': row[9] if len(row) > 9 else '',
                    'contractor_full_name': row[10] if len(row) > 10 else '',
                    'contractor_avatar': row[11] if len(row) > 11 else '',
                    'reserved_item_ids': row[12] if len(row) > 12 else '',
                    'coin_descriptions': row[13] if len(row) > 13 else '',
                    'quantities': row[14] if len(row) > 14 else '',
                    'total_prices': row[15] if len(row) > 15 else ''
                }
            orders.append(order_dict)
        
        conn.close()
        return jsonify(orders)
        
    except Exception as e:
        logger.error(f"Ошибка получения завершенных заказов с 'Зарезервировано': {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/import-old-excel', methods=['POST'])
def api_import_old_order_excel():
    """Временный импорт старых заказов из .xls файлов (формат order-2295023_5.xls)"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'Файл не был загружен'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'Файл не выбран'}), 400
        
        # Проверяем формат файла
        if not file.filename.endswith(('.xls', '.xlsx')):
            return jsonify({'success': False, 'error': 'Поддерживаются только файлы .xls и .xlsx'}), 400
        
        # Сохраняем файл временно для чтения
        import tempfile
        import xlrd
        
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.xls')
        file.save(temp_file.name)
        temp_file.close()
        
        try:
            # Читаем .xls файл через xlrd
            workbook = xlrd.open_workbook(temp_file.name)
            sheet = workbook.sheet_by_index(0)  # Первый лист
            
            # Ищем номер заказа и дату (строка 5, индекс 4)
            order_info_line = None
            contractor_name = None
            ucoin_order_id = None
            deal_number = ''  # Инициализируем переменную
            order_date = None
            
            for row_idx in range(min(15, sheet.nrows)):
                row = sheet.row(row_idx)
                
                # Ищем строку с "Заказ №" - проверяем все колонки в строке
                order_info_line = None
                for col_idx in range(min(10, len(row))):
                    cell_value = row[col_idx].value
                    if cell_value:
                        cell_str = str(cell_value).strip()
                        # Проверяем наличие "Заказ" и "№" в ячейке
                        if 'Заказ' in cell_str and '№' in cell_str:
                            order_info_line = cell_str
                            logger.debug(f"Найдена строка с 'Заказ №' в строке {row_idx + 1}, колонка {col_idx + 1}: '{order_info_line}'")
                            break
                        # Также проверяем, может быть номер заказа в другой форме
                        elif 'заказ' in cell_str.lower() and ('2295023' in cell_str or any(char.isdigit() for char in cell_str)):
                            logger.debug(f"Найдена потенциальная строка заказа в строке {row_idx + 1}, колонка {col_idx + 1}: '{cell_str}'")
                            # Проверяем, может быть это объединенная ячейка - читаем соседние колонки
                            full_text = cell_str
                            for next_col in range(col_idx + 1, min(col_idx + 5, len(row))):
                                if row[next_col].value:
                                    full_text += ' ' + str(row[next_col].value).strip()
                            if '№' in full_text or 'заказ' in full_text.lower():
                                order_info_line = full_text
                                logger.debug(f"Найдена объединенная строка заказа: '{order_info_line}'")
                                break
                
                if order_info_line:
                    # Парсим: "Заказ № 2295023/5 от 03.04.2024" или "ЗАКАЗ № 2295023/5 от 03.04.2024"
                    # 2295023 - uCoin ID, 5 - номер сделки с конкретным покупателем
                    match = re.search(r'Заказ\s*№\s*(\d+)(?:/(\d+))?\s*от\s*(\d{2})\.(\d{2})\.(\d{4})', order_info_line, re.IGNORECASE)
                    if match:
                        ucoin_order_id = match.group(1)  # "2295023" - только uCoin ID
                        deal_number = match.group(2) if match.group(2) else ''  # "5" - номер сделки
                        day = match.group(3)
                        month = match.group(4)
                        year = match.group(5)
                        order_date = f"{year}-{month}-{day}"
                        logger.debug(f"Распарсен номер заказа: ucoin_order_id={ucoin_order_id}, deal_number={deal_number}, date={order_date}")
                    else:
                        logger.warning(f"Не удалось распарсить строку заказа: '{order_info_line}'")
                        # Пробуем более простой паттерн - просто ищем номер
                        simple_match = re.search(r'(\d{7})', order_info_line)
                        if simple_match:
                            ucoin_order_id = simple_match.group(1)
                            logger.debug(f"Найден номер заказа простым паттерном: {ucoin_order_id}")
                
                # Ищем контрагента - ищем строку с "Заказчик" и берем значение из следующей колонки
                # Проверяем все колонки в строке на наличие "Заказчик"
                for col_idx in range(min(5, len(row))):
                    cell_value = row[col_idx].value
                    if cell_value:
                        cell_str = str(cell_value).strip()
                        if 'Заказчик' in cell_str or 'заказчик' in cell_str.lower():
                            logger.debug(f"Найдено 'Заказчик' в строке {row_idx + 1}, колонка {col_idx + 1}")
                            # Выводим все значения строки для отладки
                            row_values = []
                            for check_col in range(min(10, len(row))):
                                val = row[check_col].value if check_col < len(row) else None
                                row_values.append(f"col{check_col+1}={repr(val)}")
                            logger.debug(f"Вся строка {row_idx + 1}: {', '.join(row_values)}")
                            
                            # Если нашли "Заказчик", проверяем следующие колонки (B, C, D)
                            for next_col_idx in range(col_idx + 1, min(col_idx + 4, len(row))):
                                next_cell = row[next_col_idx].value if next_col_idx < len(row) else None
                                logger.debug(f"Проверяем колонку {next_col_idx + 1} после 'Заказчик': type={type(next_cell)}, value={repr(next_cell)}")
                                if next_cell:
                                    potential_name = str(next_cell).strip()
                                    logger.debug(f"После str().strip(): '{potential_name}'")
                                    if potential_name and potential_name.lower() not in ['заказчик', 'customer', '']:
                                        contractor_name = potential_name
                                        logger.debug(f"Найден контрагент через 'Заказчик' в строке {row_idx + 1}, колонка {next_col_idx + 1}: {contractor_name}")
                                        break
                            if contractor_name:
                                break
                
                # Также проверяем строку 7 (индекс 6), колонку C (индекс 2) - там может быть никнейм
                if row_idx == 6 and len(row) > 2 and row[2].value and not contractor_name:
                    potential_name = str(row[2].value).strip()
                    logger.debug(f"Проверяем строку 7 (индекс 6), колонку C (индекс 2): '{potential_name}'")
                    if potential_name and potential_name.lower() not in ['заказчик', 'customer', '']:
                        contractor_name = potential_name
                        logger.debug(f"Найден контрагент в строке 7, колонка C: {contractor_name}")
            
            # Если контрагент не найден через "Заказчик", проверяем строку 11 (индекс 10) и строку 12 (индекс 11)
            # В строке 11 может быть "Заказчик", а в строке 12 (колонка B) - никнейм
            if not contractor_name:
                if sheet.nrows > 10:
                    row_11 = sheet.row(10)
                    logger.debug(f"Проверяем строку 11 (индекс 10), колонок: {len(row_11)}")
                    # Выводим все значения строки 11 для отладки
                    row_11_values = []
                    for col_idx in range(min(10, len(row_11))):
                        val = row_11[col_idx].value if col_idx < len(row_11) else None
                        row_11_values.append(f"col{col_idx+1}={val}")
                    logger.debug(f"Строка 11 содержит: {', '.join(row_11_values)}")
                    
                    # Если в строке 11 есть "Заказчик", проверяем строку 12 (индекс 11) - там может быть никнейм
                    has_customer_label = False
                    for col_idx in range(min(5, len(row_11))):
                        if row_11[col_idx].value and 'заказчик' in str(row_11[col_idx].value).lower():
                            has_customer_label = True
                            break
                    
                    if has_customer_label:
                        # Если в строке 11 есть "Заказчик", проверяем ту же строку 11, но другие колонки (B, C, D)
                        logger.debug(f"В строке 11 найден 'Заказчик', проверяем другие колонки этой же строки")
                        excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар']
                        for col_idx in range(1, min(5, len(row_11))):
                            if row_11[col_idx].value:
                                potential_name = str(row_11[col_idx].value).strip()
                                logger.debug(f"Проверяем колонку {col_idx + 1} строки 11: '{potential_name}'")
                                if potential_name and potential_name.lower() not in excluded_values:
                                    contractor_name = potential_name
                                    logger.debug(f"Найден контрагент в строке 11, колонка {col_idx + 1}: {contractor_name}")
                                    break
                        
                        # Если не нашли в строке 11, проверяем строку 12 (индекс 11)
                        if not contractor_name and sheet.nrows > 11:
                            row_12 = sheet.row(11)
                            logger.debug(f"Проверяем строку 12 (индекс 11), колонок: {len(row_12)}")
                            row_12_values = []
                            for col_idx in range(min(10, len(row_12))):
                                val = row_12[col_idx].value if col_idx < len(row_12) else None
                                row_12_values.append(f"col{col_idx+1}={val}")
                            logger.debug(f"Строка 12 содержит: {', '.join(row_12_values)}")
                            
                            # Проверяем колонку B (индекс 1) строки 12
                            if len(row_12) > 1 and row_12[1].value:
                                potential_name = str(row_12[1].value).strip()
                                logger.debug(f"Значение в колонке B строки 12: '{potential_name}'")
                                excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар']
                                if potential_name and potential_name.lower() not in excluded_values:
                                    contractor_name = potential_name
                                    logger.debug(f"Найден контрагент в строке 12, колонка B: {contractor_name}")
                    
                    # Если все еще не нашли, проверяем колонку B строки 11
                    if not contractor_name and len(row_11) > 1:
                        col_b_value = row_11[1].value
                        if col_b_value:
                            potential_name = str(col_b_value).strip()
                            excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар']
                            if potential_name and potential_name.lower() not in excluded_values:
                                contractor_name = potential_name
                                logger.debug(f"Найден контрагент в строке 11, колонка B: {contractor_name}")
                    
                    # Если не нашли в колонке B, проверяем другие колонки в строке 11
                    if not contractor_name:
                        excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар']
                        for col_idx in range(2, min(5, len(row_11))):
                            if row_11[col_idx].value:
                                potential_name = str(row_11[col_idx].value).strip()
                                if potential_name and potential_name.lower() not in excluded_values:
                                    contractor_name = potential_name
                                    logger.debug(f"Найден контрагент в строке 11, колонка {col_idx + 1}: {contractor_name}")
                                    break
            
            # Если все еще не нашли, ищем в других строках (8-12) во второй колонке
            if not contractor_name:
                for check_row_idx in range(7, min(13, sheet.nrows)):
                    check_row = sheet.row(check_row_idx)
                    if len(check_row) > 1 and check_row[1].value:
                        potential_name = str(check_row[1].value).strip()
                        excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар', 'ucoin', 'тел']
                        if potential_name and potential_name.lower() not in excluded_values and len(potential_name) > 2:
                            # Проверяем, что это похоже на никнейм (не число, не дата)
                            if not potential_name.isdigit() and not re.match(r'^\d{2}\.\d{2}\.\d{4}', potential_name):
                                contractor_name = potential_name
                                logger.debug(f"Найден контрагент в строке {check_row_idx + 1}, колонка B: {contractor_name}")
                                break
            
            if not contractor_name:
                return jsonify({'success': False, 'error': 'Не найден контрагент в файле. Ожидается строка с "Заказчик" или никнейм в строке 11, колонка B'}), 400
            
            if not ucoin_order_id:
                return jsonify({'success': False, 'error': 'Не найден номер заказа в файле (ожидается в строке 5)'}), 400
            
            # Ищем заголовки - ищем строку с "№" в первой колонке
            header_row_idx = None
            for row_idx in range(10, min(20, sheet.nrows)):
                row = sheet.row(row_idx)
                if len(row) > 0:
                    first_cell = str(row[0].value).strip() if row[0].value else ''
                    if first_cell == '№' or first_cell == '№':
                        header_row_idx = row_idx
                        break
            
            if header_row_idx is None:
                return jsonify({'success': False, 'error': 'Не найдены заголовки таблицы (ожидается строка с "№")'}), 400
            
            # Определяем индексы колонок по структуре Excel
            # Колонка A (индекс 0): № (номер позиции)
            # Колонка B (индекс 1): Номер поставки
            # Колонка H (индекс 7): Количество (8-я колонка, судя по логам)
            # Колонка J (индекс 9): Сумма (10-я колонка, судя по логам)
            # Цена не используется, нужна только сумма
            supply_col_idx = 1  # Колонка B
            qty_col_idx = 7     # Колонка H (количество, 8-я колонка)
            total_col_idx = 9   # Колонка J (сумма, 10-я колонка)
            
            logger.debug(f"Индексы колонок - supply={supply_col_idx} (колонка B), qty={qty_col_idx} (колонка H, индекс 7), total={total_col_idx} (колонка J, индекс 9)")
            logger.debug(f"Строка заголовков: {header_row_idx + 1}")
            
            # Подключаемся к БД
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Ищем контрагента по login (никнейм)
            cursor.execute('''
                SELECT id FROM contractors 
                WHERE login = ? AND (contractor_type & 1) = 1
                LIMIT 1
            ''', (contractor_name,))
            contractor = cursor.fetchone()
            
            if not contractor:
                conn.close()
                # Не удаляем файл сразу, он может понадобиться после создания контрагента
                # Возвращаем специальный код ошибки с данными для создания контрагента
                return jsonify({
                    'success': False, 
                    'error': f'Контрагент с никнеймом "{contractor_name}" не найден в базе',
                    'contractor_not_found': True,
                    'contractor_data': {
                        'login': contractor_name,
                        'name': contractor_name  # Используем никнейм как имя по умолчанию
                    }
                }), 400
            
            contractor_id = contractor[0] if isinstance(contractor, tuple) else contractor['id']
            
            # Проверяем, существует ли уже заказ с таким ucoin_order_id
            cursor.execute('SELECT id FROM orders WHERE ucoin_order_id = ?', (ucoin_order_id,))
            existing_order = cursor.fetchone()
            
            if existing_order:
                conn.close()
                os.unlink(temp_file.name)
                return jsonify({
                    'success': False,
                    'error': f'ID сделки на uCoin "{ucoin_order_id}" уже используется в заказе {existing_order[0] if isinstance(existing_order, tuple) else existing_order["id"]}'
                }), 400
            
            # Создаем заказ
            order_date_db = order_date if order_date else datetime.datetime.now().strftime('%Y-%m-%d')
            # Используем deal_number как item_number
            item_number = deal_number if deal_number else ''
            
            # Проверка уникальности item_number для контрагента
            if contractor_id and item_number and item_number.strip():
                cursor.execute('''
                    SELECT id FROM orders 
                    WHERE contractor_id = ? AND item_number = ?
                    LIMIT 1
                ''', (contractor_id, item_number.strip()))
                existing = cursor.fetchone()
                if existing:
                    existing_id = existing['id'] if hasattr(existing, 'keys') else existing[0]
                    conn.close()
                    os.unlink(temp_file.name)
                    return jsonify({
                        'error': f'У этого контрагента уже есть заказ с номером сделки "{item_number}" (ID: {existing_id})'
                    }), 400
            
            # Для старых заказов: статус "Получен", завершен, дата из файла
            cursor.execute('''
                INSERT INTO orders (
                    contractor_id, item_number, ucoin_order_id, created_at, 
                    status, payment_status, delivery_status, 
                    total_amount, owed_amount, is_completed, status_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                contractor_id,
                item_number,  # номер сделки с покупателем
                ucoin_order_id,  # uCoin ID
                order_date_db,
                'Получен',  # Статус для старых заказов - они уже получены
                'Полностью',  # Предполагаем что старые заказы полностью оплачены
                'Получен',
                0,  # total_amount - посчитаем из позиций
                0,  # owed_amount - нет задолженности
                1,  # is_completed - ставим галочку "Завершен" для старых заказов
                order_date_db  # status_date - дата из файла (когда заказ был получен)
            ))
            
            order_id = cursor.lastrowid
            
            # Читаем позиции заказа (начиная со строки после заголовков)
            total_order_amount = 0
            delivery_cost = 0.0  # Стоимость доставки (СДЭК)
            missing_supplies = []
            items_processed = 0
            
            logger.debug(f"Начинаем чтение позиций с строки {header_row_idx + 2} до {sheet.nrows}")
            
            for row_idx in range(header_row_idx + 1, sheet.nrows):
                row = sheet.row(row_idx)
                
                # Выводим первые 5 строк для отладки (независимо от содержимого)
                if row_idx < header_row_idx + 6:
                    row_debug = []
                    for col_idx in range(min(10, len(row))):
                        val = row[col_idx].value if col_idx < len(row) else None
                        row_debug.append(f"col{col_idx+1}={repr(val)}")
                    logger.debug(f"Строка {row_idx + 1} (индекс {row_idx}): {', '.join(row_debug)}")
                
                # Пропускаем пустые строки
                if len(row) == 0:
                    if row_idx < header_row_idx + 6:
                        logger.debug(f"Строка {row_idx + 1} пропущена - пустая (len=0)")
                    continue
                
                # Получаем данные позиции (читаем из нужных колонок)
                # Безопасное преобразование в float (обрабатывает None и пустые строки)
                def safe_float(value, default=0.0):
                    if value is None:
                        return default
                    if isinstance(value, str) and value.strip() == '':
                        return default
                    try:
                        return float(value)
                    except (ValueError, TypeError):
                        return default
                
                supply_number_raw = str(row[supply_col_idx].value).strip() if len(row) > supply_col_idx and row[supply_col_idx].value is not None and str(row[supply_col_idx].value).strip() != '' else ''
                quantity = safe_float(row[qty_col_idx].value if len(row) > qty_col_idx else None)
                total_price = safe_float(row[total_col_idx].value if len(row) > total_col_idx else None)
                
                # Проверяем первую колонку на "Итого" (для пропуска итоговых строк)
                first_cell_str = ''
                if len(row) > 0 and row[0].value is not None:
                    first_cell_str = str(row[0].value).strip()
                    if 'Итого' in first_cell_str or 'итого' in first_cell_str.lower():
                        if row_idx < header_row_idx + 6:
                            logger.debug(f"Строка {row_idx + 1} пропущена - найдено 'Итого' в первой колонке: '{first_cell_str}'")
                        continue
                
                if row_idx < header_row_idx + 6:
                    logger.debug(f"Строка {row_idx + 1} - supply='{supply_number_raw}', qty={quantity}, total={total_price}")
                
                # Пропускаем если нулевые значения (нет суммы и количества)
                if total_price == 0 and quantity == 0:
                    if row_idx < header_row_idx + 6:
                        logger.debug(f"Строка {row_idx + 1} пропущена - нулевые значения (total=0, qty=0)")
                    continue
                
                # Обработка особых случаев:
                # 000 → поставка R
                # А-Coin → поставка A
                # СДЭК → это доставка, не поставка
                # Почта России → это доставка, не поставка
                supply_number = supply_number_raw
                if supply_number == '000':
                    supply_number = 'R'
                elif supply_number.upper() in ['А-COIN', 'A-COIN', 'А-COIN', 'А-COIN']:
                    supply_number = 'A'
                elif 'СДЭК' in supply_number.upper() or supply_number.upper() == 'СДЭК':
                    # Это стоимость доставки, сохраняем отдельно
                    delivery_cost += total_price
                    if row_idx < header_row_idx + 6:
                        logger.debug(f"Строка {row_idx + 1} - СДЭК (доставка): {total_price}")
                    continue  # Пропускаем добавление позиции
                elif 'ПОЧТА РОССИИ' in supply_number.upper() or ('ПОЧТА' in supply_number.upper() and 'РОССИИ' in supply_number.upper()):
                    # Это стоимость доставки, сохраняем отдельно
                    delivery_cost += total_price
                    if row_idx < header_row_idx + 6:
                        logger.debug(f"Строка {row_idx + 1} - Почта России (доставка): {total_price}")
                    continue  # Пропускаем добавление позиции
                
                # Пропускаем если нет поставки
                if not supply_number or supply_number == '':
                    if row_idx < header_row_idx + 6:
                        logger.debug(f"Строка {row_idx + 1} пропущена - нет номера поставки (supply_number_raw='{supply_number_raw}')")
                    continue
                
                # Ищем поставку по номеру
                cursor.execute('''
                    SELECT ROWID FROM supplies 
                    WHERE supply_number = ?
                    LIMIT 1
                ''', (supply_number,))
                supply = cursor.fetchone()
                
                if not supply:
                    missing_supplies.append({
                        'row': row_idx + 1,
                        'supply_number': supply_number
                    })
                    # Если поставка не найдена, создаем позицию с ALERT
                    supply_id = None
                    coin_description = 'ALERT'
                    if row_idx < header_row_idx + 6:
                        logger.warning(f"Строка {row_idx + 1} - поставка '{supply_number}' не найдена, создаем с ALERT")
                else:
                    supply_id = supply[0] if isinstance(supply, tuple) else supply['ROWID']
                    coin_description = ''
                    if row_idx < header_row_idx + 6:
                        logger.debug(f"Строка {row_idx + 1} - найдена поставка '{supply_number}', supply_id={supply_id}")
                
                # Добавляем позицию заказа
                cursor.execute('''
                    INSERT INTO order_items (
                        order_id, supply_id, coin_description,
                        quantity, unit_price, total_price,
                        commission_share, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (
                    order_id,
                    supply_id,
                    coin_description,
                    quantity,
                    0.0,  # unit_price - не используется, нужна только сумма
                    total_price,
                    0.0  # commission_share - для старых заказов не рассчитываем
                ))
                
                items_processed += 1
                logger.debug(f"Добавлена позиция #{items_processed}: supply_id={supply_id}, supply_number={supply_number}, qty={quantity}, total={total_price}, description='{coin_description}'")
                
                total_order_amount += total_price
            
            logger.debug(f"Всего обработано позиций: {items_processed}, общая сумма: {total_order_amount}, доставка: {delivery_cost}")
            
            # Обновляем общую сумму заказа (включая доставку)
            total_with_delivery = total_order_amount + delivery_cost
            cursor.execute('''
                UPDATE orders 
                SET total_amount = ?, delivery_cost = ?, quantity = (
                    SELECT COALESCE(SUM(quantity), 0) FROM order_items WHERE order_id = ?
                )
                WHERE id = ?
            ''', (total_with_delivery, delivery_cost, order_id, order_id))
            
            conn.commit()
            
            # Объединяем дублирующиеся поставки
            merge_duplicate_supplies_in_order(order_id)
            
            # Вычитаем из заказа 36857 (если это старый заказ)
            subtract_from_order_36857(order_id)
            
            conn.close()
            
            # Удаляем временный файл
            os.unlink(temp_file.name)
            
            result = {
                'success': True,
                'order_id': order_id,
                'ucoin_order_id': ucoin_order_id,
                'contractor_name': contractor_name,
                'total_amount': total_order_amount,
                'items_count': sheet.nrows - header_row_idx - 1
            }
            
            if missing_supplies:
                result['warnings'] = f'Не найдено поставок: {len(missing_supplies)}. Созданы позиции с ALERT (выделены красным).'
                result['missing_supplies'] = missing_supplies
            
            return jsonify(result)
            
        except xlrd.XLRDError as e:
            os.unlink(temp_file.name)
            return jsonify({'success': False, 'error': f'Ошибка чтения .xls файла: {str(e)}'}), 400
        except Exception as e:
            if os.path.exists(temp_file.name):
                os.unlink(temp_file.name)
            logger.error(f"Ошибка импорта старого заказа: {e}", exc_info=True)
            import traceback
            traceback.print_exc()
            return jsonify({'success': False, 'error': f'Ошибка импорта: {str(e)}'}), 500
        
    except Exception as e:
        print(f"Ошибка импорта старого заказа: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/consignment-coins', methods=['GET'])
def api_get_consignment_coins(supply_id):
    """Получить расписание монет для поставки 'Под реализацию'"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, coin_name, quantity, desired_amount, sold_quantity
            FROM supply_consignment_coins
            WHERE supply_id = ?
            ORDER BY id
        ''', (supply_id,))
        
        coins = cursor.fetchall()
        result = []
        
        for coin in coins:
            if hasattr(coin, 'keys'):
                result.append({
                    'id': coin['id'],
                    'coin_name': coin['coin_name'],
                    'quantity': coin['quantity'],
                    'desired_amount': float(coin['desired_amount']) if coin['desired_amount'] else 0.0,
                    'sold_quantity': coin['sold_quantity'] or 0
                })
            else:
                result.append({
                    'id': coin[0],
                    'coin_name': coin[1],
                    'quantity': coin[2],
                    'desired_amount': float(coin[3]) if coin[3] else 0.0,
                    'sold_quantity': coin[4] or 0
                })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка API get consignment coins: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/consignment-coins', methods=['POST'])
def api_create_consignment_coin(supply_id):
    """Добавить монету в расписание"""
    try:
        data = request.get_json()
        
        coin_name = data.get('coin_name', '').strip()
        quantity = int(data.get('quantity', 0))
        desired_amount = float(data.get('desired_amount', 0.0))
        
        if not coin_name:
            return jsonify({'error': 'Название монеты обязательно'}), 400
        
        if quantity <= 0:
            return jsonify({'error': 'Количество должно быть больше 0'}), 400
        
        if desired_amount <= 0:
            return jsonify({'error': 'Желаемая сумма должна быть больше 0'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO supply_consignment_coins (supply_id, coin_name, quantity, desired_amount, sold_quantity)
            VALUES (?, ?, ?, ?, 0)
        ''', (supply_id, coin_name, quantity, desired_amount))
        
        conn.commit()
        coin_id = cursor.lastrowid
        conn.close()
        
        return jsonify({'id': coin_id, 'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка API create consignment coin: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/consignment-coins/<int:coin_id>', methods=['PUT'])
def api_update_consignment_coin(supply_id, coin_id):
    """Обновить монету в расписании"""
    try:
        data = request.get_json()
        
        coin_name = data.get('coin_name', '').strip()
        quantity = int(data.get('quantity', 0))
        desired_amount = float(data.get('desired_amount', 0.0))
        
        if not coin_name:
            return jsonify({'error': 'Название монеты обязательно'}), 400
        
        if quantity <= 0:
            return jsonify({'error': 'Количество должно быть больше 0'}), 400
        
        if desired_amount <= 0:
            return jsonify({'error': 'Желаемая сумма должна быть больше 0'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE supply_consignment_coins
            SET coin_name = ?, quantity = ?, desired_amount = ?
            WHERE id = ? AND supply_id = ?
        ''', (coin_name, quantity, desired_amount, coin_id, supply_id))
        
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Монета не найдена'}), 404
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка API update consignment coin: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/consignment-payment', methods=['POST'])
def api_save_consignment_payment(order_id):
    """Сохранить выплату по поставке 'под реализацию'"""
    try:
        data = request.get_json()
        
        supply_id = data.get('supply_id')
        selected_coins = data.get('selected_coins', [])  # Список {coin_id, quantity}
        payment_amount = float(data.get('payment_amount', 0))
        profit_amount = float(data.get('profit_amount', 0))
        
        if not supply_id:
            return jsonify({'error': 'Не указан ID поставки'}), 400
        
        if not selected_coins:
            return jsonify({'error': 'Не выбраны монеты для выплаты'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Обновляем sold_quantity для выбранных монет
        for coin_data in selected_coins:
            coin_id = coin_data.get('coin_id')
            quantity = int(coin_data.get('quantity', 0))
            
            if coin_id and quantity > 0:
                # Получаем текущее значение sold_quantity
                cursor.execute('SELECT sold_quantity FROM supply_consignment_coins WHERE id = ?', (coin_id,))
                current_sold = cursor.fetchone()
                current_sold_quantity = 0
                if current_sold:
                    if hasattr(current_sold, 'keys'):
                        current_sold_quantity = current_sold['sold_quantity'] or 0
                    else:
                        current_sold_quantity = current_sold[0] or 0
                
                # Увеличиваем sold_quantity
                new_sold_quantity = current_sold_quantity + quantity
                cursor.execute('''
                    UPDATE supply_consignment_coins 
                    SET sold_quantity = ? 
                    WHERE id = ?
                ''', (new_sold_quantity, coin_id))
        
        # Получаем информацию о поставке для создания записи о выплате
        cursor.execute('SELECT supplier_id, supply_number FROM supplies WHERE ROWID = ?', (supply_id,))
        supply_info = cursor.fetchone()
        supplier_id = None
        supply_number = ''
        if supply_info:
            if hasattr(supply_info, 'keys'):
                supplier_id = supply_info['supplier_id']
                supply_number = supply_info['supply_number'] or ''
            else:
                supplier_id = supply_info[0]
                supply_number = supply_info[1] or ''
        
        # Создаем запись о выплате в таблице supplier_payments
        # Проверяем, существует ли таблица
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS supplier_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contractor_id INTEGER,
                supply_id INTEGER,
                order_id INTEGER,
                payment_type TEXT,
                amount REAL,
                payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
                notes TEXT,
                FOREIGN KEY (contractor_id) REFERENCES contractors(id),
                FOREIGN KEY (supply_id) REFERENCES supplies(ROWID),
                FOREIGN KEY (order_id) REFERENCES orders(id)
            )
        ''')
        
        # Проверяем наличие всех нужных колонок (особенно contractor_id/supplier_id)
        cursor.execute("PRAGMA table_info(supplier_payments)")
        payment_columns = [row['name'] if hasattr(row, 'keys') else row[1] for row in cursor.fetchall()]
        payment_columns_lower = [col.lower() for col in payment_columns]
        
        # Определяем какое имя столбца использовать для контрагента
        # (в старой схеме использовался supplier_id, в новой contractor_id)
        contractor_column = None
        if 'contractor_id' in payment_columns:
            contractor_column = 'contractor_id'
        elif 'supplier_id' in payment_columns:
            contractor_column = 'supplier_id'
        else:
            cursor.execute('ALTER TABLE supplier_payments ADD COLUMN contractor_id INTEGER')
            contractor_column = 'contractor_id'
        
        # Для дальнейшей логики обновляем список колонок
        if contractor_column == 'contractor_id' and 'contractor_id' not in payment_columns:
            payment_columns.append('contractor_id')
        if contractor_column == 'supplier_id' and 'supplier_id' not in payment_columns:
            payment_columns.append('supplier_id')
        
        # SQLite не позволяет добавлять колонки с DEFAULT значениями, которые не являются константами
        # Поэтому добавляем колонки без DEFAULT, значения будут NULL или устанавливаются при INSERT
        if 'supply_id' not in payment_columns:
            cursor.execute('ALTER TABLE supplier_payments ADD COLUMN supply_id INTEGER')
        if 'order_id' not in payment_columns:
            cursor.execute('ALTER TABLE supplier_payments ADD COLUMN order_id INTEGER')
        if 'payment_type' not in payment_columns:
            cursor.execute("ALTER TABLE supplier_payments ADD COLUMN payment_type TEXT")
        if 'amount' not in payment_columns:
            cursor.execute('ALTER TABLE supplier_payments ADD COLUMN amount REAL')
        if 'payment_date' not in payment_columns:
            cursor.execute("ALTER TABLE supplier_payments ADD COLUMN payment_date TEXT")
        if 'notes' not in payment_columns:
            cursor.execute("ALTER TABLE supplier_payments ADD COLUMN notes TEXT")
        conn.commit()
        
        # Вставляем запись о выплате
        # Устанавливаем payment_date вручную, так как DEFAULT CURRENT_TIMESTAMP может не работать при ALTER TABLE
        payment_date = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute(f'''
            INSERT INTO supplier_payments 
            ({contractor_column}, supply_id, order_id, payment_type, amount, payment_date, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            supplier_id,
            supply_id,
            order_id,
            'consignment',  # Тип выплаты: consignment (под реализацию)
            payment_amount,
            payment_date,
            f'Выплата по поставке {supply_number} (заказ {order_id})'
        ))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Выплата зафиксирована'})
        
    except Exception as e:
        logger.error(f"Ошибка API save consignment payment: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/<int:supply_id>/consignment-coins/<int:coin_id>', methods=['DELETE'])
def api_delete_consignment_coin(supply_id, coin_id):
    """Удалить монету из расписания"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            DELETE FROM supply_consignment_coins
            WHERE id = ? AND supply_id = ?
        ''', (coin_id, supply_id))
        
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Монета не найдена'}), 404
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка API delete consignment coin: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

# ==================== Ручная ведомость поставки ====================

def ensure_supply_manual_override_columns(cursor):
    """Гарантирует наличие колонок для ручных расчетов"""
    try:
        cursor.execute("PRAGMA table_info(supplies)")
        columns = [row['name'] if hasattr(row, 'keys') else row[1] for row in cursor.fetchall()]
        altered = False
        if 'total_amount_manual_override' not in columns:
            cursor.execute("ALTER TABLE supplies ADD COLUMN total_amount_manual_override INTEGER DEFAULT 0")
            altered = True
        if 'total_coins_manual_override' not in columns:
            cursor.execute("ALTER TABLE supplies ADD COLUMN total_coins_manual_override INTEGER DEFAULT 0")
            altered = True
        if altered:
            cursor.connection.commit()
    except sqlite3.OperationalError as e:
        logger.debug(f"ensure_supply_manual_override_columns: {e}")


def ensure_supply_manual_items_table(cursor):
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS supply_manual_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            supply_id INTEGER NOT NULL,
            coin_name TEXT,
            quantity REAL DEFAULT 0,
            price REAL DEFAULT 0,
            amount REAL DEFAULT 0,
            amount_manual INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (supply_id) REFERENCES supplies(ROWID)
        )
    ''')
    cursor.connection.commit()


def recalc_supply_manual_totals(cursor, supply_id):
    cursor.execute('''
        SELECT 
            COALESCE(SUM(quantity), 0) AS total_quantity,
            COALESCE(SUM(amount), 0) AS total_amount
        FROM supply_manual_items
        WHERE supply_id = ?
    ''', (supply_id,))
    totals_row = cursor.fetchone()
    total_quantity = float(totals_row['total_quantity'] if hasattr(totals_row, 'keys') else totals_row[0])
    total_amount = float(totals_row['total_amount'] if hasattr(totals_row, 'keys') else totals_row[1])

    cursor.execute('''
        SELECT total_coins_manual_override, total_amount_manual_override
        FROM supplies
        WHERE ROWID = ?
    ''', (supply_id,))
    overrides = cursor.fetchone()
    coins_override = False
    amount_override = False
    if overrides:
        if hasattr(overrides, 'keys'):
            coins_override = bool(overrides['total_coins_manual_override'] or 0)
            amount_override = bool(overrides['total_amount_manual_override'] or 0)
        else:
            coins_override = bool(overrides[0])
            amount_override = bool(overrides[1])

    if not coins_override:
        cursor.execute('''
            UPDATE supplies
            SET total_coins = ?, updated_at = CURRENT_TIMESTAMP
            WHERE ROWID = ?
        ''', (total_quantity, supply_id))
    if not amount_override:
        cursor.execute('''
            UPDATE supplies
            SET total_amount = ?, updated_at = CURRENT_TIMESTAMP
            WHERE ROWID = ?
        ''', (total_amount, supply_id))

    cursor.connection.commit()
    return total_quantity, total_amount


@app.route('/api/supplies/<int:supply_id>/manual-items', methods=['GET'])
def api_get_manual_supply_items(supply_id):
    """Получить ручные позиции поставки"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        ensure_supply_manual_items_table(cursor)

        cursor.execute('''
            SELECT id, coin_name, quantity, price, amount, amount_manual
            FROM supply_manual_items
            WHERE supply_id = ?
            ORDER BY id
        ''', (supply_id,))
        rows = cursor.fetchall()

        items = []
        total_quantity = 0.0
        total_amount = 0.0
        for row in rows:
            if hasattr(row, 'keys'):
                item = {
                    'id': row['id'],
                    'coin_name': row['coin_name'] or '',
                    'quantity': float(row['quantity'] or 0),
                    'price': float(row['price'] or 0),
                    'amount': float(row['amount'] or 0),
                    'amount_manual': bool(row['amount_manual'] or 0)
                }
            else:
                item = {
                    'id': row[0],
                    'coin_name': row[1] or '',
                    'quantity': float(row[2] or 0),
                    'price': float(row[3] or 0),
                    'amount': float(row[4] or 0),
                    'amount_manual': bool(row[5] or 0)
                }
            total_quantity += item['quantity']
            total_amount += item['amount']
            items.append(item)

        cursor.execute('''
            SELECT total_amount_manual_override, total_coins_manual_override
            FROM supplies
            WHERE ROWID = ?
        ''', (supply_id,))
        overrides = cursor.fetchone()
        overrides_data = {
            'total_amount_manual_override': False,
            'total_coins_manual_override': False
        }
        if overrides:
            if hasattr(overrides, 'keys'):
                overrides_data['total_amount_manual_override'] = bool(overrides['total_amount_manual_override'] or 0)
                overrides_data['total_coins_manual_override'] = bool(overrides['total_coins_manual_override'] or 0)
            else:
                overrides_data['total_amount_manual_override'] = bool(overrides[0] or 0)
                overrides_data['total_coins_manual_override'] = bool(overrides[1] or 0)

        conn.close()
        return jsonify({
            'items': items,
            'totals': {
                'quantity': total_quantity,
                'amount': total_amount
            },
            'overrides': overrides_data
        })
    except Exception as e:
        logger.error(f"Ошибка API get manual supply items: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/supplies/<int:supply_id>/manual-items', methods=['POST'])
def api_create_manual_supply_item(supply_id):
    """Создать новую ручную позицию"""
    try:
        data = request.get_json() or {}
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        ensure_supply_manual_items_table(cursor)

        coin_name = (data.get('coin_name') or '').strip()
        quantity = float(data.get('quantity') or 0)
        price = float(data.get('price') or 0)
        amount_manual = bool(data.get('amount_manual'))
        if amount_manual:
            amount = float(data.get('amount') or 0)
        else:
            amount = round(quantity * price, 2)

        cursor.execute('''
            INSERT INTO supply_manual_items (supply_id, coin_name, quantity, price, amount, amount_manual, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (supply_id, coin_name, quantity, price, amount, 1 if amount_manual else 0))
        new_item_id = cursor.lastrowid

        totals = recalc_supply_manual_totals(cursor, supply_id)
        conn.close()
        return jsonify({'success': True, 'id': new_item_id, 'totals': {'quantity': totals[0], 'amount': totals[1]}})
    except Exception as e:
        logger.error(f"Ошибка API create manual supply item: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/supplies/<int:supply_id>/manual-items/<int:item_id>', methods=['PUT'])
def api_update_manual_supply_item(supply_id, item_id):
    """Обновить ручную позицию"""
    try:
        data = request.get_json() or {}
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        ensure_supply_manual_items_table(cursor)

        coin_name = (data.get('coin_name') or '').strip()
        quantity = float(data.get('quantity') or 0)
        price = float(data.get('price') or 0)
        amount_manual = bool(data.get('amount_manual'))
        if amount_manual:
            amount = float(data.get('amount') or 0)
        else:
            amount = round(quantity * price, 2)

        cursor.execute('''
            UPDATE supply_manual_items
            SET coin_name = ?, quantity = ?, price = ?, amount = ?, amount_manual = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND supply_id = ?
        ''', (coin_name, quantity, price, amount, 1 if amount_manual else 0, item_id, supply_id))

        totals = recalc_supply_manual_totals(cursor, supply_id)
        conn.close()
        return jsonify({'success': True, 'totals': {'quantity': totals[0], 'amount': totals[1]}})
    except Exception as e:
        logger.error(f"Ошибка API update manual supply item: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/supplies/<int:supply_id>/manual-items/<int:item_id>', methods=['DELETE'])
def api_delete_manual_supply_item(supply_id, item_id):
    """Удалить ручную позицию"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_supply_manual_override_columns(cursor)
        ensure_supply_manual_items_table(cursor)

        cursor.execute('DELETE FROM supply_manual_items WHERE id = ? AND supply_id = ?', (item_id, supply_id))
        totals = recalc_supply_manual_totals(cursor, supply_id)
        conn.close()
        return jsonify({'success': True, 'totals': {'quantity': totals[0], 'amount': totals[1]}})
    except Exception as e:
        logger.error(f"Ошибка API delete manual supply item: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

# ==================== РАСХОДЫ (EXPENSES) ====================

@app.route('/api/expenses', methods=['GET'])
def api_expenses():
    """Получить список всех расходов"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Создаем таблицу если её нет
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                expense_date TEXT NOT NULL,
                note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Получаем все расходы, отсортированные по дате (новые сначала)
        cursor.execute('''
            SELECT id, category, amount, expense_date, note, created_at, updated_at
            FROM expenses
            ORDER BY expense_date DESC, id DESC
        ''')
        
        expenses = cursor.fetchall()
        result = []
        
        for exp in expenses:
            result.append({
                'id': exp['id'],
                'category': exp['category'] or '',
                'amount': float(exp['amount']),
                'expense_date': exp['expense_date'],
                'note': exp['note'] or '',
                'created_at': exp['created_at'],
                'updated_at': exp['updated_at']
            })
        
        conn.close()
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Ошибка в api_expenses: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/expenses', methods=['POST'])
def api_create_expense():
    """Создать новый расход"""
    try:
        data = request.get_json()
        
        category = data.get('category', '').strip()
        amount = float(data.get('amount', 0))
        expense_date = data.get('expense_date', '')
        note = data.get('note', '').strip()
        
        if not category:
            return jsonify({'error': 'Категория обязательна'}), 400
        
        if amount <= 0:
            return jsonify({'error': 'Сумма должна быть больше нуля'}), 400
        
        if not expense_date:
            expense_date = datetime.datetime.now().strftime('%Y-%m-%d')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Создаем таблицу если её нет
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                expense_date TEXT NOT NULL,
                note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            INSERT INTO expenses (category, amount, expense_date, note)
            VALUES (?, ?, ?, ?)
        ''', (category, amount, expense_date, note if note else None))
        
        expense_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'id': expense_id})
        
    except Exception as e:
        logger.error(f"Ошибка в api_create_expense: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/expenses/<int:expense_id>', methods=['PUT'])
def api_update_expense(expense_id):
    """Обновить расход"""
    try:
        data = request.get_json()
        
        category = data.get('category', '').strip()
        amount = float(data.get('amount', 0))
        expense_date = data.get('expense_date', '')
        note = data.get('note', '').strip()
        
        if not category:
            return jsonify({'error': 'Категория обязательна'}), 400
        
        if amount <= 0:
            return jsonify({'error': 'Сумма должна быть больше нуля'}), 400
        
        if not expense_date:
            expense_date = datetime.datetime.now().strftime('%Y-%m-%d')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE expenses
            SET category = ?, amount = ?, expense_date = ?, note = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (category, amount, expense_date, note if note else None, expense_id))
        
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Расход не найден'}), 404
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка в api_update_expense: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/expenses/<int:expense_id>', methods=['DELETE'])
def api_delete_expense(expense_id):
    """Удалить расход"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('DELETE FROM expenses WHERE id = ?', (expense_id,))
        
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Расход не найден'}), 404
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True})
        
    except Exception as e:
        logger.error(f"Ошибка в api_delete_expense: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/expenses/categories', methods=['GET'])
def api_expense_categories():
    """Получить список категорий расходов"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем уникальные категории
        cursor.execute('''
            SELECT DISTINCT category
            FROM expenses
            WHERE category IS NOT NULL AND category != ''
            ORDER BY category
        ''')
        
        categories = [row[0] for row in cursor.fetchall()]
        
        # Добавляем стандартные категории, если их еще нет
        standard_categories = ['Упаковка', 'Расходные материалы', 'Оплата аккаунта', 'uCoin Fee', 'uCoin PRO', 'Доставка', 'Программа учета', 'Компенсация']
        for cat in standard_categories:
            if cat not in categories:
                categories.append(cat)
        
        categories.sort()
        
        conn.close()
        
        return jsonify(categories)
        
    except Exception as e:
        logger.error(f"Ошибка в api_expense_categories: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

@app.route('/api/dashboard/expenses', methods=['GET'])
def api_dashboard_expenses():
    """Статистика по расходам для дашборда"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Создаем таблицу если её нет
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                expense_date TEXT NOT NULL,
                note TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Расходы за текущий месяц
        current_month_start = datetime.datetime.now().replace(day=1).strftime('%Y-%m-%d')
        cursor.execute('''
            SELECT COALESCE(SUM(amount), 0) as month_total
            FROM expenses
            WHERE expense_date >= ?
        ''', (current_month_start,))
        
        month_result = cursor.fetchone()
        month_total = float(month_result[0]) if month_result and month_result[0] else 0.0
        
        # Всего расходов
        cursor.execute('''
            SELECT COALESCE(SUM(amount), 0) as total
            FROM expenses
        ''')
        
        total_result = cursor.fetchone()
        total = float(total_result[0]) if total_result and total_result[0] else 0.0
        
        # Последние 5 расходов
        cursor.execute('''
            SELECT id, category, amount, expense_date
            FROM expenses
            ORDER BY expense_date DESC, id DESC
            LIMIT 5
        ''')
        
        recent_expenses = []
        for exp in cursor.fetchall():
            recent_expenses.append({
                'id': exp['id'],
                'category': exp['category'] or '',
                'amount': float(exp['amount']),
                'expense_date': exp['expense_date']
            })
        
        conn.close()
        
        return jsonify({
            'month_total': month_total,
            'total': total,
            'recent_expenses': recent_expenses
        })
        
    except Exception as e:
        logger.error(f"Ошибка в api_dashboard_expenses: {e}", exc_info=True)
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

# ==================== API ENDPOINTS ДЛЯ АНАЛИТИКИ ====================

@app.route('/api/analytics/kpi', methods=['GET'])
def api_analytics_kpi():
    """Получить KPI показатели для аналитики"""
    try:
        period = request.args.get('period', 'month')
        date_from = request.args.get('dateFrom', '')
        date_to = request.args.get('dateTo', '')
        supply_type = request.args.get('supplyType', 'all')
        
        print(f"API KPI вызван: period={period}, dateFrom={date_from}, dateTo={date_to}, supplyType={supply_type}")
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Определяем период
        # Для полностью оплаченных заказов используем created_at (payment_date очищается при оплате)
        if period == 'custom' and date_from and date_to:
            date_filter = f"AND DATE(o.created_at) BETWEEN '{date_from}' AND '{date_to}'"
        elif period == 'today':
            date_filter = "AND DATE(o.created_at) = DATE('now')"
        elif period == 'yesterday':
            date_filter = "AND DATE(o.created_at) = DATE('now', '-1 day')"
        elif period == 'week':
            date_filter = "AND DATE(o.created_at) >= DATE('now', '-7 days')"
        elif period == 'month':
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = (datetime(now.year, quarter_start_month, 1)).strftime('%Y-%m-%d')
            date_filter = f"AND DATE(o.created_at) >= '{quarter_start_date}'"
        elif period == 'year':
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of year')"
        else:
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        
        print(f"Date filter: {date_filter}")
        
        # Фильтр по типу поставки
        supply_filter = ""
        if supply_type == 'commission':
            supply_filter = "AND s.is_commission = 1"
        elif supply_type == 'loan':
            supply_filter = "AND s.is_loan = 1"
        elif supply_type == 'normal':
            supply_filter = "AND (s.is_commission = 0 OR s.is_commission IS NULL) AND (s.is_loan = 0 OR s.is_loan IS NULL)"
        
        print(f"Supply filter: {supply_filter}")
        
        # Общая выручка
        revenue_query = f'''
            SELECT COALESCE(SUM(oi.total_price), 0)
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            {supply_filter}
        '''
        print(f"Revenue query: {revenue_query}")
        cursor.execute(revenue_query)
        total_revenue = float(cursor.fetchone()[0] or 0)
        print(f"Total revenue: {total_revenue}")
        
        # Чистая прибыль (выручка - закупка проданных монет - расходы)
        # Стоимость закупки считается пропорционально: стоимость одной монеты * количество проданных
        cursor.execute(f'''
            SELECT 
                COALESCE(SUM(oi.total_price), 0) as revenue,
                COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 0) as purchase_cost
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            {supply_filter}
        ''')
        profit_data = cursor.fetchone()
        revenue = float(profit_data[0] or 0)
        purchase_cost = float(profit_data[1] or 0)
        
        # Расходы за период
        # Формируем отдельный фильтр для расходов
        if period == 'custom' and date_from and date_to:
            expense_date_filter = f"AND DATE(expense_date) BETWEEN '{date_from}' AND '{date_to}'"
        elif period == 'today':
            expense_date_filter = "AND DATE(expense_date) = DATE('now')"
        elif period == 'yesterday':
            expense_date_filter = "AND DATE(expense_date) = DATE('now', '-1 day')"
        elif period == 'week':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', '-7 days')"
        elif period == 'month':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = (datetime(now.year, quarter_start_month, 1)).strftime('%Y-%m-%d')
            expense_date_filter = f"AND DATE(expense_date) >= '{quarter_start_date}'"
        elif period == 'year':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of year')"
        else:
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        
        cursor.execute(f'''
            SELECT COALESCE(SUM(amount), 0)
            FROM expenses
            WHERE 1=1 {expense_date_filter}
        ''')
        total_expenses = float(cursor.fetchone()[0] or 0)
        
        net_profit = revenue - purchase_cost - total_expenses
        
        # Проданных монет
        cursor.execute(f'''
            SELECT COALESCE(SUM(oi.quantity), 0)
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            {supply_filter}
        ''')
        sold_coins = int(cursor.fetchone()[0] or 0)
        
        # Средняя рентабельность (только для полностью распроданных поставок)
        # Учитываем поставки, которые полностью распроданы, и у которых есть продажи в выбранном периоде
        try:
            # Сначала получаем список полностью распроданных поставок с продажами в периоде
            cursor.execute(f'''
                SELECT DISTINCT s.ROWID
                FROM supplies s
                INNER JOIN (
                    SELECT 
                        oi.supply_id,
                        SUM(oi.quantity) as sold
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    WHERE o.payment_status = 'Полностью'
                    GROUP BY oi.supply_id
                ) total_sold ON s.ROWID = total_sold.supply_id
                INNER JOIN (
                    SELECT DISTINCT oi.supply_id
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    WHERE o.payment_status = 'Полностью'
                    {date_filter}
                ) period_sales ON s.ROWID = period_sales.supply_id
                WHERE s.total_coins > 0 
                      AND total_sold.sold = s.total_coins
                      {supply_filter}
            ''')
            supply_ids = [row[0] for row in cursor.fetchall()]
            
            if supply_ids:
                # Теперь считаем среднюю рентабельность для этих поставок
                placeholders = ','.join(['?' for _ in supply_ids])
                cursor.execute(f'''
                    SELECT 
                        COALESCE(AVG(
                            CASE 
                                WHEN s.total_coins > 0 
                                     AND total_sold.sold = s.total_coins
                                THEN ((total_sold.total_sales - s.total_amount) / NULLIF(s.total_amount, 0) * 100)
                                ELSE NULL
                            END
                        ), 0) as avg_profitability
                    FROM supplies s
                    INNER JOIN (
                        SELECT 
                            oi.supply_id,
                            SUM(oi.quantity) as sold,
                            SUM(oi.total_price) as total_sales
                        FROM order_items oi
                        INNER JOIN orders o ON oi.order_id = o.id
                        WHERE o.payment_status = 'Полностью'
                        GROUP BY oi.supply_id
                    ) total_sold ON s.ROWID = total_sold.supply_id
                    WHERE s.ROWID IN ({placeholders})
                          AND s.total_coins > 0 
                          AND total_sold.sold = s.total_coins
                ''', supply_ids)
                avg_profitability = float(cursor.fetchone()[0] or 0)
            else:
                avg_profitability = 0.0
        except Exception as e:
            print(f"Ошибка при расчете средней рентабельности: {e}")
            import traceback
            traceback.print_exc()
            avg_profitability = 0.0
        
        # Активных заказов
        # Формируем отдельный фильтр для orders (без префикса o.)
        # Заменяем в правильном порядке: сначала DATE(o.created_at), потом o.created_at
        orders_date_filter = date_filter.replace('DATE(o.created_at)', 'DATE(created_at)').replace('o.created_at', 'created_at')
        try:
            cursor.execute(f'''
                SELECT COUNT(*)
                FROM orders
                WHERE status NOT IN ('Получен', 'Отменен')
                {orders_date_filter}
            ''')
            active_orders = int(cursor.fetchone()[0] or 0)
        except Exception as e:
            print(f"Ошибка при подсчете активных заказов: {e}")
            print(f"Filter: {orders_date_filter}")
            active_orders = 0
        
        # Рост выручки (сравнение с предыдущим периодом)
        # Вычисляем предыдущий период
        from datetime import datetime, timedelta
        now = datetime.now()
        revenue_growth = 0.0
        revenue_growth_change = 0.0
        
        try:
            if period == 'month':
                # Предыдущий месяц
                prev_start = (now.replace(day=1) - timedelta(days=1)).replace(day=1)
                prev_end = now.replace(day=1) - timedelta(days=1)
                prev_date_filter = f"AND DATE(o.created_at) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
            elif period == 'quarter':
                # Предыдущий квартал
                current_month = now.month
                quarter_start_month = ((current_month - 1) // 3) * 3 + 1
                prev_quarter = ((quarter_start_month - 1) // 3) * 3 + 1
                if prev_quarter <= 0:
                    prev_quarter = 10
                    prev_year = now.year - 1
                else:
                    prev_year = now.year
                prev_start = datetime(prev_year, prev_quarter, 1)
                prev_end = (datetime(prev_year, prev_quarter + 2, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
                prev_date_filter = f"AND DATE(o.created_at) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
            elif period == 'year':
                # Предыдущий год
                prev_start = datetime(now.year - 1, 1, 1)
                prev_end = datetime(now.year - 1, 12, 31)
                prev_date_filter = f"AND DATE(o.created_at) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
            else:
                prev_date_filter = ""
            
            if prev_date_filter:
                cursor.execute(f'''
                    SELECT COALESCE(SUM(oi.total_price), 0)
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    {prev_date_filter}
                    {supply_filter}
                ''')
                prev_revenue = float(cursor.fetchone()[0] or 0)
                if prev_revenue > 0:
                    revenue_growth = ((total_revenue - prev_revenue) / prev_revenue) * 100
                    revenue_growth_change = revenue_growth
        except Exception as e:
            print(f"Ошибка при расчете роста выручки: {e}")
        
        # Среднее время оборота поставки (от закупки до полной продажи)
        # Берем только полностью распроданные поставки
        # Время оборота = дата последней продажи - дата закупки
        try:
            cursor.execute(f'''
                SELECT 
                    AVG(
                        CASE 
                            WHEN total_sold.sold = s.total_coins 
                                 AND s.total_coins > 0 
                                 AND s.purchase_date IS NOT NULL
                                 AND julianday(total_sold.last_sale_date) >= julianday(s.purchase_date)
                            THEN (julianday(total_sold.last_sale_date) - julianday(s.purchase_date))
                            ELSE NULL
                        END
                    ) as avg_turnover_days
                FROM supplies s
                INNER JOIN (
                    SELECT 
                        oi.supply_id,
                        SUM(oi.quantity) as sold,
                        MAX(o.created_at) as last_sale_date
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    WHERE o.payment_status = 'Полностью'
                    GROUP BY oi.supply_id
                ) total_sold ON s.ROWID = total_sold.supply_id
                WHERE s.total_coins > 0 
                      AND total_sold.sold = s.total_coins
                      AND s.purchase_date IS NOT NULL
                      AND julianday(total_sold.last_sale_date) >= julianday(s.purchase_date)
                      {supply_filter}
            ''')
            avg_turnover_result = cursor.fetchone()
            avg_turnover = float(avg_turnover_result[0] or 0) if avg_turnover_result and avg_turnover_result[0] else 0.0
            print(f"Среднее время оборота: {avg_turnover} дней")
        except Exception as e:
            print(f"Ошибка при расчете среднего времени оборота: {e}")
            import traceback
            traceback.print_exc()
            avg_turnover = 0.0
        
        # Сравнение с предыдущим периодом для всех метрик
        revenue_change = 0.0
        profit_change = 0.0
        coins_change = 0.0
        profitability_change = 0.0
        expenses_change = 0.0
        orders_change = 0.0
        turnover_change = 0.0
        
        try:
            # Вычисляем предыдущий период (используем ту же логику, что и для revenue_growth)
            prev_date_filter = ""
            prev_expense_date_filter = ""
            prev_orders_date_filter = ""
            
            if period == 'month':
                # Предыдущий месяц
                prev_start = (now.replace(day=1) - timedelta(days=1)).replace(day=1)
                prev_end = now.replace(day=1) - timedelta(days=1)
                prev_date_filter = f"AND DATE(o.created_at) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_expense_date_filter = f"AND DATE(expense_date) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_orders_date_filter = prev_date_filter.replace('o.created_at', 'created_at').replace('DATE(o.created_at)', 'DATE(created_at)')
            elif period == 'quarter':
                # Предыдущий квартал
                current_month = now.month
                quarter_start_month = ((current_month - 1) // 3) * 3 + 1
                prev_quarter = ((quarter_start_month - 1) // 3) * 3 + 1
                if prev_quarter <= 0:
                    prev_quarter = 10
                    prev_year = now.year - 1
                else:
                    prev_year = now.year
                prev_start = datetime(prev_year, prev_quarter, 1)
                prev_end = (datetime(prev_year, prev_quarter + 2, 28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
                prev_date_filter = f"AND DATE(o.created_at) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_expense_date_filter = f"AND DATE(expense_date) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_orders_date_filter = prev_date_filter.replace('o.created_at', 'created_at').replace('DATE(o.created_at)', 'DATE(created_at)')
            elif period == 'year':
                # Предыдущий год
                prev_start = datetime(now.year - 1, 1, 1)
                prev_end = datetime(now.year - 1, 12, 31)
                prev_date_filter = f"AND DATE(o.created_at) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_expense_date_filter = f"AND DATE(expense_date) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_orders_date_filter = prev_date_filter.replace('o.created_at', 'created_at').replace('DATE(o.created_at)', 'DATE(created_at)')
            elif period == 'week':
                # Предыдущие 7 дней (до текущего периода)
                prev_start = now - timedelta(days=14)
                prev_end = now - timedelta(days=8)
                prev_date_filter = f"AND DATE(o.created_at) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_expense_date_filter = f"AND DATE(expense_date) BETWEEN '{prev_start.strftime('%Y-%m-%d')}' AND '{prev_end.strftime('%Y-%m-%d')}'"
                prev_orders_date_filter = prev_date_filter.replace('o.created_at', 'created_at').replace('DATE(o.created_at)', 'DATE(created_at)')
            
            if prev_date_filter:
                # Предыдущая выручка
                cursor.execute(f'''
                    SELECT COALESCE(SUM(oi.total_price), 0)
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    {prev_date_filter}
                    {supply_filter}
                ''')
                prev_revenue = float(cursor.fetchone()[0] or 0)
                if prev_revenue > 0:
                    revenue_change = ((total_revenue - prev_revenue) / prev_revenue) * 100
                
                # Предыдущая прибыль
                cursor.execute(f'''
                    SELECT 
                        COALESCE(SUM(oi.total_price), 0) as revenue,
                        COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 0) as purchase_cost
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    {prev_date_filter}
                    {supply_filter}
                ''')
                prev_profit_data = cursor.fetchone()
                prev_revenue_val = float(prev_profit_data[0] or 0)
                prev_purchase_cost = float(prev_profit_data[1] or 0)
                
                cursor.execute(f'''
                    SELECT COALESCE(SUM(amount), 0)
                    FROM expenses
                    WHERE 1=1 {prev_expense_date_filter}
                ''')
                prev_expenses = float(cursor.fetchone()[0] or 0)
                prev_profit = prev_revenue_val - prev_purchase_cost - prev_expenses
                
                if prev_profit != 0:
                    profit_change = ((net_profit - prev_profit) / abs(prev_profit)) * 100
                
                # Предыдущие проданные монеты
                cursor.execute(f'''
                    SELECT COALESCE(SUM(oi.quantity), 0)
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    {prev_date_filter}
                    {supply_filter}
                ''')
                prev_coins = int(cursor.fetchone()[0] or 0)
                if prev_coins > 0:
                    coins_change = ((sold_coins - prev_coins) / prev_coins) * 100
                
                # Предыдущая средняя рентабельность
                try:
                    cursor.execute(f'''
                        SELECT DISTINCT s.ROWID
                        FROM supplies s
                        INNER JOIN (
                            SELECT 
                                oi.supply_id,
                                SUM(oi.quantity) as sold
                            FROM order_items oi
                            INNER JOIN orders o ON oi.order_id = o.id
                            WHERE o.payment_status = 'Полностью'
                            GROUP BY oi.supply_id
                        ) total_sold ON s.ROWID = total_sold.supply_id
                        INNER JOIN (
                            SELECT DISTINCT oi.supply_id
                            FROM order_items oi
                            INNER JOIN orders o ON oi.order_id = o.id
                            WHERE o.payment_status = 'Полностью'
                            {prev_date_filter}
                        ) period_sales ON s.ROWID = period_sales.supply_id
                        WHERE s.total_coins > 0 
                              AND total_sold.sold = s.total_coins
                              {supply_filter}
                    ''')
                    prev_supply_ids = [row[0] for row in cursor.fetchall()]
                    
                    if prev_supply_ids:
                        placeholders = ','.join(['?' for _ in prev_supply_ids])
                        cursor.execute(f'''
                            SELECT 
                                COALESCE(AVG(
                                    CASE 
                                        WHEN s.total_coins > 0 
                                             AND total_sold.sold = s.total_coins
                                        THEN ((total_sold.total_sales - s.total_amount) / NULLIF(s.total_amount, 0) * 100)
                                        ELSE NULL
                                    END
                                ), 0) as avg_profitability
                            FROM supplies s
                            INNER JOIN (
                                SELECT 
                                    oi.supply_id,
                                    SUM(oi.quantity) as sold,
                                    SUM(oi.total_price) as total_sales
                                FROM order_items oi
                                INNER JOIN orders o ON oi.order_id = o.id
                                WHERE o.payment_status = 'Полностью'
                                GROUP BY oi.supply_id
                            ) total_sold ON s.ROWID = total_sold.supply_id
                            WHERE s.ROWID IN ({placeholders})
                                  AND s.total_coins > 0 
                                  AND total_sold.sold = s.total_coins
                        ''', prev_supply_ids)
                        prev_profitability = float(cursor.fetchone()[0] or 0)
                        if prev_profitability != 0:
                            profitability_change = ((avg_profitability - prev_profitability) / abs(prev_profitability)) * 100
                except Exception as e:
                    print(f"Ошибка при расчете изменения рентабельности: {e}")
                
                # Предыдущие расходы
                if prev_expenses > 0:
                    expenses_change = ((total_expenses - prev_expenses) / prev_expenses) * 100
                
                # Предыдущие активные заказы
                try:
                    cursor.execute(f'''
                        SELECT COUNT(*)
                        FROM orders
                        WHERE status NOT IN ('Получен', 'Отменен')
                        {prev_orders_date_filter}
                    ''')
                    prev_orders = int(cursor.fetchone()[0] or 0)
                    if prev_orders > 0:
                        orders_change = ((active_orders - prev_orders) / prev_orders) * 100
                except Exception as e:
                    print(f"Ошибка при расчете изменения заказов: {e}")
                
                # Предыдущее среднее время оборота
                try:
                    cursor.execute(f'''
                        SELECT 
                            AVG(
                                CASE 
                                    WHEN total_sold.sold = s.total_coins 
                                         AND s.total_coins > 0 
                                         AND s.purchase_date IS NOT NULL
                                         AND julianday(total_sold.last_sale_date) >= julianday(s.purchase_date)
                                    THEN (julianday(total_sold.last_sale_date) - julianday(s.purchase_date))
                                    ELSE NULL
                                END
                            ) as avg_turnover_days
                        FROM supplies s
                        INNER JOIN (
                            SELECT 
                                oi.supply_id,
                                SUM(oi.quantity) as sold,
                                MAX(o.created_at) as last_sale_date
                            FROM order_items oi
                            INNER JOIN orders o ON oi.order_id = o.id
                            WHERE o.payment_status = 'Полностью'
                            {prev_date_filter}
                            GROUP BY oi.supply_id
                        ) total_sold ON s.ROWID = total_sold.supply_id
                        WHERE s.total_coins > 0 
                              AND total_sold.sold = s.total_coins
                              AND s.purchase_date IS NOT NULL
                              AND julianday(total_sold.last_sale_date) >= julianday(s.purchase_date)
                              {supply_filter}
                    ''')
                    prev_turnover_result = cursor.fetchone()
                    prev_turnover = float(prev_turnover_result[0] or 0) if prev_turnover_result and prev_turnover_result[0] else 0.0
                    if prev_turnover > 0:
                        turnover_change = ((avg_turnover - prev_turnover) / prev_turnover) * 100
                except Exception as e:
                    print(f"Ошибка при расчете изменения времени оборота: {e}")
                    
        except Exception as e:
            print(f"Ошибка при расчете изменений: {e}")
            import traceback
            traceback.print_exc()
        
        conn.close()
        
        return jsonify({
            'total_revenue': total_revenue,
            'net_profit': net_profit,
            'sold_coins': sold_coins,
            'avg_profitability': avg_profitability,
            'total_expenses': total_expenses,
            'active_orders': active_orders,
            'revenue_growth': revenue_growth,
            'avg_turnover': avg_turnover,
            'revenue_change': revenue_change,
            'profit_change': profit_change,
            'coins_change': coins_change,
            'profitability_change': profitability_change,
            'expenses_change': expenses_change,
            'orders_change': orders_change,
            'revenue_growth_change': revenue_growth_change,
            'turnover_change': turnover_change
        })
    except Exception as e:
        print(f"Ошибка в api_analytics_kpi: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/analytics/charts', methods=['GET'])
def api_analytics_charts():
    """Получить данные для графиков аналитики"""
    try:
        period = request.args.get('period', 'month')
        date_from = request.args.get('dateFrom', '')
        date_to = request.args.get('dateTo', '')
        supply_type = request.args.get('supplyType', 'all')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Определяем период
        # Для полностью оплаченных заказов используем created_at (payment_date очищается при оплате)
        if period == 'custom' and date_from and date_to:
            date_filter = f"AND DATE(o.created_at) BETWEEN '{date_from}' AND '{date_to}'"
        elif period == 'today':
            date_filter = "AND DATE(o.created_at) = DATE('now')"
        elif period == 'yesterday':
            date_filter = "AND DATE(o.created_at) = DATE('now', '-1 day')"
        elif period == 'week':
            date_filter = "AND DATE(o.created_at) >= DATE('now', '-7 days')"
        elif period == 'month':
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = (datetime(now.year, quarter_start_month, 1)).strftime('%Y-%m-%d')
            date_filter = f"AND DATE(o.created_at) >= '{quarter_start_date}'"
        elif period == 'year':
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of year')"
        else:
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        
        # Фильтр по типу поставки
        supply_filter = ""
        if supply_type == 'commission':
            supply_filter = "AND s.is_commission = 1"
        elif supply_type == 'loan':
            supply_filter = "AND s.is_loan = 1"
        elif supply_type == 'normal':
            supply_filter = "AND (s.is_commission = 0 OR s.is_commission IS NULL) AND (s.is_loan = 0 OR s.is_loan IS NULL)"
        
        # Выручка по дням
        cursor.execute(f'''
            SELECT 
                DATE(o.created_at) as date,
                COALESCE(SUM(oi.total_price), 0) as revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            {supply_filter}
            GROUP BY DATE(o.created_at)
            ORDER BY DATE(o.created_at)
        ''')
        revenue_data = cursor.fetchall()
        
        revenue_labels = [row[0] for row in revenue_data]
        revenue_values = [float(row[1] or 0) for row in revenue_data]
        
        # Прибыль и расходы по дням
        # Прибыль = выручка - стоимость закупки проданных монет (пропорционально)
        cursor.execute(f'''
            SELECT 
                DATE(o.created_at) as date,
                COALESCE(SUM(oi.total_price - (COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity)), 0) as profit
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            {supply_filter}
            GROUP BY DATE(o.created_at)
            ORDER BY DATE(o.created_at)
        ''')
        profit_data = cursor.fetchall()
        
        # Расходы за период
        if period == 'custom' and date_from and date_to:
            expense_date_filter = f"AND DATE(expense_date) BETWEEN '{date_from}' AND '{date_to}'"
        elif period == 'today':
            expense_date_filter = "AND DATE(expense_date) = DATE('now')"
        elif period == 'yesterday':
            expense_date_filter = "AND DATE(expense_date) = DATE('now', '-1 day')"
        elif period == 'week':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', '-7 days')"
        elif period == 'month':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = (datetime(now.year, quarter_start_month, 1)).strftime('%Y-%m-%d')
            expense_date_filter = f"AND DATE(expense_date) >= '{quarter_start_date}'"
        elif period == 'year':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of year')"
        else:
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        
        cursor.execute(f'''
            SELECT 
                DATE(expense_date) as date,
                COALESCE(SUM(amount), 0) as expenses
            FROM expenses
            WHERE 1=1 {expense_date_filter}
            GROUP BY DATE(expense_date)
            ORDER BY DATE(expense_date)
        ''')
        expenses_data = cursor.fetchall()
        
        profit_expenses_labels = list(set([row[0] for row in profit_data] + [row[0] for row in expenses_data]))
        profit_expenses_labels.sort()
        
        profit_dict = {row[0]: float(row[1] or 0) for row in profit_data}
        expenses_dict = {row[0]: float(row[1] or 0) for row in expenses_data}
        
        profit_values = [profit_dict.get(label, 0) for label in profit_expenses_labels]
        expenses_values = [expenses_dict.get(label, 0) for label in profit_expenses_labels]
        
        # Распределение по типам поставок
        cursor.execute(f'''
            SELECT 
                CASE 
                    WHEN s.is_commission = 1 THEN 'Комиссионные'
                    WHEN s.is_loan = 1 THEN 'Займы'
                    ELSE 'Обычные'
                END as type,
                COALESCE(SUM(oi.total_price), 0) as revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            GROUP BY type
        ''')
        supply_types_data = cursor.fetchall()
        
        supply_types_labels = [row[0] for row in supply_types_data]
        supply_types_values = [float(row[1] or 0) for row in supply_types_data]
        
        # Топ-10 контрагентов
        cursor.execute(f'''
            SELECT 
                c.login as name,
                COALESCE(SUM(oi.total_price), 0) as revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN contractors c ON o.contractor_id = c.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            GROUP BY c.ROWID, c.login
            ORDER BY revenue DESC
            LIMIT 10
        ''')
        top_contractors_data = cursor.fetchall()
        
        top_contractors_labels = [row[0] or 'Неизвестно' for row in top_contractors_data]
        top_contractors_values = [float(row[1] or 0) for row in top_contractors_data]
        
        # Накопительная выручка (используем те же данные, что и для revenue_data)
        cumulative_revenue_labels = revenue_labels
        cumulative_revenue_values = revenue_values
        
        # Комбинированный график (Выручка + Прибыль + Расходы)
        combined_labels = profit_expenses_labels
        combined_revenue = []
        combined_profit = profit_values
        combined_expenses = expenses_values
        
        # Для комбинированного графика нужна выручка по тем же датам
        revenue_dict = {row[0]: float(row[1] or 0) for row in revenue_data}
        combined_revenue = [revenue_dict.get(label, 0) for label in combined_labels]
        
        # Продажи по месяцам
        cursor.execute(f'''
            SELECT 
                strftime('%Y-%m', o.created_at) as month,
                COALESCE(SUM(oi.total_price), 0) as revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            {supply_filter}
            GROUP BY strftime('%Y-%m', o.created_at)
            ORDER BY month
        ''')
        sales_by_month_data = cursor.fetchall()
        
        sales_by_month_labels = [row[0] for row in sales_by_month_data]
        sales_by_month_values = [float(row[1] or 0) for row in sales_by_month_data]
        
        # Тепловая карта продаж по дням недели и дням месяца
        # SQLite: strftime('%w', date) возвращает 0=воскресенье, 1=понедельник, ..., 6=суббота
        # Нам нужно: 1=понедельник, 2=вторник, ..., 7=воскресенье
        cursor.execute(f'''
            SELECT
                CASE
                    WHEN CAST(strftime('%w', o.created_at) AS INTEGER) = 0 THEN 7  -- Воскресенье -> 7
                    ELSE CAST(strftime('%w', o.created_at) AS INTEGER)  -- Понедельник=1, ..., Суббота=6
                END as day_of_week,
                CAST(strftime('%d', o.created_at) AS INTEGER) as day_of_month,
                COUNT(DISTINCT o.id) as sales_count
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            GROUP BY day_of_week, day_of_month
            ORDER BY day_of_week, day_of_month
        ''')
        heatmap_data_raw = cursor.fetchall()

        heatmap_data = []
        for row in heatmap_data_raw:
            heatmap_data.append({
                'day_of_week': int(row[0]),
                'day_of_month': int(row[1]),
                'sales_count': int(row[2] or 0)
            })
        
        # Распределение выручки по типам поставок (для круговой диаграммы)
        cursor.execute(f'''
            SELECT
                CASE
                    WHEN s.is_commission = 1 THEN 'Комиссионные'
                    WHEN s.is_loan = 1 THEN 'Займы'
                    ELSE 'Обычные'
                END as supply_type,
                COALESCE(SUM(oi.total_price), 0) as total_revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            {supply_filter}
            GROUP BY supply_type
        ''')
        revenue_by_type_data = cursor.fetchall()
        
        revenue_by_type_labels = []
        revenue_by_type_values = []
        for row in revenue_by_type_data:
            revenue_by_type_labels.append(row[0] or 'Неизвестно')
            revenue_by_type_values.append(float(row[1] or 0))
        
        # Распределение расходов по категориям (для круговой диаграммы)
        # Фильтр по дате для расходов - нужно адаптировать фильтр для таблицы expenses
        expense_date_filter = ""
        if period == 'custom' and date_from and date_to:
            expense_date_filter = f"AND DATE(expense_date) BETWEEN '{date_from}' AND '{date_to}'"
        elif period == 'today':
            expense_date_filter = "AND DATE(expense_date) = DATE('now')"
        elif period == 'yesterday':
            expense_date_filter = "AND DATE(expense_date) = DATE('now', '-1 day')"
        elif period == 'week':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', '-7 days')"
        elif period == 'month':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = (datetime(now.year, quarter_start_month, 1)).strftime('%Y-%m-%d')
            expense_date_filter = f"AND DATE(expense_date) >= '{quarter_start_date}'"
        elif period == 'year':
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of year')"
        else:
            expense_date_filter = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        
        cursor.execute(f'''
            SELECT
                COALESCE(category, 'Без категории') as category,
                COALESCE(SUM(amount), 0) as total_amount
            FROM expenses
            WHERE 1=1 {expense_date_filter}
            GROUP BY category
            ORDER BY total_amount DESC
        ''')
        expenses_by_category_data = cursor.fetchall()
        
        expenses_by_category_labels = []
        expenses_by_category_values = []
        for row in expenses_by_category_data:
            expenses_by_category_labels.append(row[0] or 'Без категории')
            expenses_by_category_values.append(float(row[1] or 0))

        conn.close()
        
        return jsonify({
            'revenue_data': {
                'labels': revenue_labels,
                'values': revenue_values
            },
            'profit_expenses_data': {
                'labels': profit_expenses_labels,
                'profit': profit_values,
                'expenses': expenses_values
            },
            'supply_types_data': {
                'labels': supply_types_labels,
                'values': supply_types_values
            },
            'top_contractors_data': {
                'labels': top_contractors_labels,
                'values': top_contractors_values
            },
            'cumulative_revenue_data': {
                'labels': cumulative_revenue_labels,
                'values': cumulative_revenue_values
            },
            'combined_data': {
                'labels': combined_labels,
                'revenue': combined_revenue,
                'profit': combined_profit,
                'expenses': combined_expenses
            },
            'sales_by_month_data': {
                'labels': sales_by_month_labels,
                'values': sales_by_month_values
            },
            'heatmap_data': heatmap_data,
            'revenue_by_type_data': {
                'labels': revenue_by_type_labels,
                'values': revenue_by_type_values
            },
            'expenses_by_category_data': {
                'labels': expenses_by_category_labels,
                'values': expenses_by_category_values
            }
        })
    except Exception as e:
        print(f"Ошибка в api_analytics_charts: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/analytics/tables', methods=['GET'])
def api_analytics_tables():
    """Получить данные для таблиц аналитики"""
    try:
        period = request.args.get('period', 'month')
        date_from = request.args.get('dateFrom', '')
        date_to = request.args.get('dateTo', '')
        supply_type = request.args.get('supplyType', 'all')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Определяем период
        # Для полностью оплаченных заказов используем created_at (payment_date очищается при оплате)
        if period == 'custom' and date_from and date_to:
            date_filter = f"AND DATE(o.created_at) BETWEEN '{date_from}' AND '{date_to}'"
        elif period == 'today':
            date_filter = "AND DATE(o.created_at) = DATE('now')"
        elif period == 'yesterday':
            date_filter = "AND DATE(o.created_at) = DATE('now', '-1 day')"
        elif period == 'week':
            date_filter = "AND DATE(o.created_at) >= DATE('now', '-7 days')"
        elif period == 'month':
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = (datetime(now.year, quarter_start_month, 1)).strftime('%Y-%m-%d')
            date_filter = f"AND DATE(o.created_at) >= '{quarter_start_date}'"
        elif period == 'year':
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of year')"
        else:
            date_filter = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        
        # Фильтр по типу поставки
        supply_filter = ""
        if supply_type == 'commission':
            supply_filter = "AND s.is_commission = 1"
        elif supply_type == 'loan':
            supply_filter = "AND s.is_loan = 1"
        elif supply_type == 'normal':
            supply_filter = "AND (s.is_commission = 0 OR s.is_commission IS NULL) AND (s.is_loan = 0 OR s.is_loan IS NULL)"
        
        # Продажи по поставкам
        cursor.execute(f'''
            SELECT 
                s.supply_number,
                CASE 
                    WHEN s.is_commission = 1 THEN 'Комиссионная'
                    WHEN s.is_loan = 1 THEN 'Займ'
                    ELSE 'Обычная'
                END as type,
                COALESCE(s.total_coins, 0) as purchased,
                COALESCE(SUM(oi.quantity), 0) as sold,
                COALESCE(s.total_coins, 0) - COALESCE(SUM(oi.quantity), 0) as remaining,
                COALESCE(SUM(oi.total_price), 0) as revenue,
                COALESCE(SUM(oi.total_price), 0) - COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 0) as profit,
                CASE 
                    WHEN COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 0) > 0 
                    THEN ((COALESCE(SUM(oi.total_price), 0) - COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 0)) / COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 1) * 100)
                    ELSE 0
                END as profitability
            FROM supplies s
            LEFT JOIN order_items oi ON s.ROWID = oi.supply_id
            LEFT JOIN orders o ON oi.order_id = o.id AND o.payment_status = 'Полностью'
            WHERE 1=1 {date_filter}
            {supply_filter}
            GROUP BY s.ROWID, s.supply_number, s.total_coins, s.total_amount, s.is_commission, s.is_loan
            ORDER BY revenue DESC
        ''')
        supplies_data = []
        for row in cursor.fetchall():
            supplies_data.append({
                'supply_number': row[0] or 'Без номера',
                'type': row[1] or 'Обычная',
                'purchased': int(row[2] or 0),
                'sold': int(row[3] or 0),
                'remaining': int(row[4] or 0),
                'revenue': float(row[5] or 0),
                'profit': float(row[6] or 0),
                'profitability': float(row[7] or 0)
            })
        
        # Продажи по контрагентам
        cursor.execute(f'''
            SELECT 
                c.login as name,
                COUNT(DISTINCT o.id) as orders_count,
                COALESCE(SUM(oi.total_price), 0) as total_amount,
                COALESCE(AVG(oi.total_price), 0) as avg_order,
                MAX(o.created_at) as last_order_date
            FROM contractors c
            INNER JOIN orders o ON c.ROWID = o.contractor_id
            INNER JOIN order_items oi ON o.id = oi.order_id
            WHERE o.payment_status = 'Полностью'
            {date_filter}
            GROUP BY c.ROWID, c.login
            ORDER BY total_amount DESC
        ''')
        contractors_data = []
        for row in cursor.fetchall():
            contractors_data.append({
                'name': row[0] or 'Неизвестно',
                'orders_count': int(row[1] or 0),
                'total_amount': float(row[2] or 0),
                'avg_order': float(row[3] or 0),
                'last_order_date': row[4] or ''
            })
        
        # Продажи по поставщикам
        # Выручка считается только за выбранный период, но средние показатели (рентабельность, время оборота) 
        # считаются по всем полностью распроданным поставкам поставщика
        cursor.execute(f'''
            SELECT 
                c.login as supplier_name,
                COUNT(DISTINCT s.ROWID) as supplies_count,
                COALESCE(SUM(s.total_amount), 0) as total_purchase,
                COALESCE(SUM(period_sales.total_revenue), 0) as total_revenue,
                COALESCE(AVG(
                    CASE 
                        WHEN all_sales.total_sold = s.total_coins AND s.total_coins > 0
                        THEN ((all_sales.total_revenue - s.total_amount) / NULLIF(s.total_amount, 0) * 100)
                        ELSE NULL
                    END
                ), 0) as avg_profitability,
                COALESCE(AVG(
                    CASE 
                        WHEN all_sales.total_sold = s.total_coins 
                             AND s.total_coins > 0 
                             AND s.purchase_date IS NOT NULL
                             AND julianday(all_sales.last_sale_date) >= julianday(s.purchase_date)
                        THEN (julianday(all_sales.last_sale_date) - julianday(s.purchase_date))
                        ELSE NULL
                    END
                ), 0) as avg_turnover,
                SUM(CASE WHEN all_sales.total_sold > s.total_coins THEN 1 ELSE 0 END) as oversold_count
            FROM contractors c
            INNER JOIN supplies s ON c.ROWID = s.supplier_id
            LEFT JOIN (
                SELECT 
                    oi.supply_id,
                    SUM(oi.quantity) as total_sold,
                    SUM(oi.total_price) as total_revenue,
                    MAX(o.created_at) as last_sale_date
                FROM order_items oi
                INNER JOIN orders o ON oi.order_id = o.id
                WHERE o.payment_status = 'Полностью'
                GROUP BY oi.supply_id
            ) all_sales ON s.ROWID = all_sales.supply_id
            LEFT JOIN (
                SELECT 
                    oi.supply_id,
                    SUM(oi.total_price) as total_revenue
                FROM order_items oi
                INNER JOIN orders o ON oi.order_id = o.id
                WHERE o.payment_status = 'Полностью'
                {date_filter}
                GROUP BY oi.supply_id
            ) period_sales ON s.ROWID = period_sales.supply_id
            WHERE 1=1 {supply_filter}
            GROUP BY c.ROWID, c.login
            HAVING COUNT(DISTINCT s.ROWID) > 0
            ORDER BY total_revenue DESC
        ''')
        suppliers_data = []
        for row in cursor.fetchall():
            suppliers_data.append({
                'supplier_name': row[0] or 'Неизвестно',
                'supplies_count': int(row[1] or 0),
                'total_purchase': float(row[2] or 0),
                'total_revenue': float(row[3] or 0),
                'avg_profitability': float(row[4] or 0),
                'avg_turnover': float(row[5] or 0),
                'oversold_count': int(row[6] or 0)
            })
        
        conn.close()
        
        return jsonify({
            'supplies_data': supplies_data,
            'contractors_data': contractors_data,
            'suppliers_data': suppliers_data
        })
    except Exception as e:
        print(f"Ошибка в api_analytics_tables: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

# ==================== API для системы напоминаний ====================

@app.route('/api/reminders/dashboard', methods=['GET'])
def api_reminders_dashboard():
    """Получить количество контрагентов, которым пора напомнить (для дашборда)"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Находим контрагентов, которым пора напомнить
        # ИСПРАВЛЕНО: учитываем последний заказ (не только завершенный) и используем created_at
        cursor.execute('''
            SELECT COUNT(DISTINCT c.ROWID) as count
            FROM contractors c
            INNER JOIN (
                -- Находим последний заказ для каждого контрагента
                SELECT 
                    o.contractor_id,
                    o.created_at as order_date,
                    ROW_NUMBER() OVER (
                        PARTITION BY o.contractor_id 
                        ORDER BY 
                            CASE WHEN o.is_completed = 1 THEN 0 ELSE 1 END,
                            o.created_at DESC,
                            o.id DESC
                    ) as rn
                FROM orders o
            ) last_order ON c.ROWID = last_order.contractor_id AND last_order.rn = 1
            WHERE c.contractor_type & 1 = 1  -- Только покупатели
            AND (c.tag_inactive IS NULL OR c.tag_inactive = 0)  -- Только активные
            AND (c.tag_foreigner IS NULL OR c.tag_foreigner = 0)  -- Не иностранцы
            AND (c.country_id IS NULL OR c.country_id IN (SELECT id FROM countries WHERE is_friendly = 1))  -- Дружественные страны или страна не установлена
            AND last_order.order_date IS NOT NULL
            AND (
                -- Прошло более 30 дней с последнего заказа
                julianday('now') - julianday(last_order.order_date) >= 30
            )
            AND (
                -- Нет активных напоминаний ИЛИ прошло более 26 дней с последнего напоминания
                NOT EXISTS (
                    SELECT 1
                    FROM reminder_history rh
                    WHERE rh.contractor_id = c.ROWID
                    AND rh.is_active = 1
                    AND julianday('now') - julianday(rh.reminder_date) < 26
                )
            )
            AND (
                -- Контрагент не заблокирован (меньше 5 напоминаний подряд без заказа)
                NOT EXISTS (
                    SELECT 1
                    FROM reminder_history rh
                    WHERE rh.contractor_id = c.ROWID
                    AND rh.is_active = 1
                    AND rh.reminder_count >= 5
                    AND (
                        -- Последнее напоминание было без последующего заказа
                        rh.order_id_after_reminder IS NULL
                        OR rh.came_after_reminder = 0
                    )
                    AND rh.reminder_date = (
                        SELECT MAX(rh2.reminder_date)
                        FROM reminder_history rh2
                        WHERE rh2.contractor_id = c.ROWID
                        AND rh2.is_active = 1
                    )
                )
            )
        ''')
        
        result = cursor.fetchone()
        count = result[0] if result else 0
        
        conn.close()
        return jsonify({'count': count})
        
    except Exception as e:
        print(f"Ошибка в api_reminders_dashboard: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/reminders/list', methods=['GET'])
def api_reminders_list():
    """Получить список контрагентов, которым пора напомнить"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Находим контрагентов с детальной информацией
        # ИСПРАВЛЕНО: учитываем последний заказ (не только завершенный) и используем created_at для определения возраста
        cursor.execute('''
            SELECT DISTINCT
                c.ROWID as contractor_id,
                c.login,
                c.full_name,
                c.trading_platform_id,
                c.platform_id,
                tp.buyer_url_mask,
                last_order.order_date as last_completed_order_date,
                last_order.order_id as last_completed_order_id,
                julianday('now') - julianday(last_order.order_date) as days_since_last_order,
                COALESCE(MAX(rh.reminder_count), 0) as reminder_count,
                MAX(rh.reminder_date) as last_reminder_date
            FROM contractors c
            LEFT JOIN trading_platforms tp ON c.trading_platform_id = tp.id
            LEFT JOIN reminder_history rh ON c.ROWID = rh.contractor_id AND rh.is_active = 1
            INNER JOIN (
                -- Находим последний заказ для каждого контрагента (приоритет: завершенные, затем все остальные)
                SELECT 
                    o.contractor_id,
                    o.id as order_id,
                    o.created_at as order_date,
                    o.is_completed,
                    ROW_NUMBER() OVER (
                        PARTITION BY o.contractor_id 
                        ORDER BY 
                            CASE WHEN o.is_completed = 1 THEN 0 ELSE 1 END,  -- Сначала завершенные
                            o.created_at DESC,  -- Затем по дате создания
                            o.id DESC
                    ) as rn
                FROM orders o
                WHERE o.contractor_id IN (
                    SELECT ROWID FROM contractors 
                    WHERE contractor_type & 1 = 1
                    AND (tag_inactive IS NULL OR tag_inactive = 0)
                    AND (tag_foreigner IS NULL OR tag_foreigner = 0)
                    AND (country_id IS NULL OR country_id IN (SELECT id FROM countries WHERE is_friendly = 1))
                )
            ) last_order ON c.ROWID = last_order.contractor_id AND last_order.rn = 1
            WHERE c.contractor_type & 1 = 1  -- Только покупатели
            AND (c.tag_inactive IS NULL OR c.tag_inactive = 0)  -- Только активные
            AND (c.tag_foreigner IS NULL OR c.tag_foreigner = 0)  -- Не иностранцы
            AND (c.country_id IS NULL OR c.country_id IN (SELECT id FROM countries WHERE is_friendly = 1))  -- Дружественные страны или страна не установлена
            AND last_order.order_date IS NOT NULL  -- У контрагента есть хотя бы один заказ
            AND (
                -- Прошло более 30 дней с последнего заказа (по дате создания)
                julianday('now') - julianday(last_order.order_date) >= 30
            )
            AND (
                -- Нет активных напоминаний ИЛИ прошло более 26 дней с последнего напоминания
                NOT EXISTS (
                    SELECT 1
                    FROM reminder_history rh2
                    WHERE rh2.contractor_id = c.ROWID
                    AND rh2.is_active = 1
                    AND julianday('now') - julianday(rh2.reminder_date) < 26
                )
            )
            AND (
                -- Контрагент не заблокирован
                NOT EXISTS (
                    SELECT 1
                    FROM reminder_history rh3
                    WHERE rh3.contractor_id = c.ROWID
                    AND rh3.is_active = 1
                    AND rh3.reminder_count >= 5
                    AND (
                        rh3.order_id_after_reminder IS NULL
                        OR rh3.came_after_reminder = 0
                    )
                    AND rh3.reminder_date = (
                        SELECT MAX(rh4.reminder_date)
                        FROM reminder_history rh4
                        WHERE rh4.contractor_id = c.ROWID
                        AND rh4.is_active = 1
                    )
                )
            )
            GROUP BY c.ROWID, c.login, c.full_name, c.trading_platform_id, c.platform_id, tp.buyer_url_mask,
                     last_order.order_date, last_order.order_id
            ORDER BY days_since_last_order DESC
        ''')
        
        contractors = []
        for row in cursor.fetchall():
            contractors.append({
                'contractor_id': row['contractor_id'],
                'login': row['login'] or '',
                'full_name': row['full_name'] or '',
                'trading_platform_id': row['trading_platform_id'],
                'platform_id': row['platform_id'] or '',  # ID контрагента на торговой площадке
                'buyer_url_mask': row['buyer_url_mask'] or '',
                'last_completed_order_date': row['last_completed_order_date'] or '',
                'last_completed_order_id': row['last_completed_order_id'],
                'days_since_last_order': int(row['days_since_last_order'] or 0),
                'reminder_count': int(row['reminder_count'] or 0),
                'last_reminder_date': row['last_reminder_date'] or ''
            })
        
        print(f"DEBUG: Найдено контрагентов для напоминания: {len(contractors)}")
        
        conn.close()
        return jsonify({'contractors': contractors})
        
    except Exception as e:
        print(f"Ошибка в api_reminders_list: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e), 'debug': traceback.format_exc()}), 500

@app.route('/api/reminders/mark', methods=['POST'])
def api_reminders_mark():
    """Отметить, что напоминание отправлено контрагенту"""
    try:
        data = request.get_json()
        contractor_id = data.get('contractor_id')
        
        if not contractor_id:
            return jsonify({'error': 'contractor_id обязателен'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем текущий счетчик напоминаний для контрагента
        cursor.execute('''
            SELECT MAX(reminder_count) as max_count
            FROM reminder_history
            WHERE contractor_id = ? AND is_active = 1
        ''', (contractor_id,))
        
        result = cursor.fetchone()
        next_count = (result['max_count'] or 0) + 1
        
        # Добавляем запись о напоминании
        cursor.execute('''
            INSERT INTO reminder_history 
            (contractor_id, reminder_date, reminder_count, is_active)
            VALUES (?, datetime('now'), ?, 1)
        ''', (contractor_id, next_count))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'reminder_count': next_count})
        
    except Exception as e:
        print(f"Ошибка в api_reminders_mark: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/reminders/stats', methods=['GET'])
def api_reminders_stats():
    """Получить статистику эффективности напоминаний"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Общая статистика
        cursor.execute('''
            SELECT 
                COUNT(*) as total_reminders,
                SUM(CASE WHEN came_after_reminder = 1 THEN 1 ELSE 0 END) as came_after_reminder,
                SUM(CASE WHEN came_after_reminder = 0 AND order_id_after_reminder IS NULL THEN 1 ELSE 0 END) as not_came
            FROM reminder_history
            WHERE is_active = 1
        ''')
        
        stats = cursor.fetchone()
        
        # Статистика по контрагентам, которые пришли сами
        cursor.execute('''
            SELECT COUNT(DISTINCT o.contractor_id) as came_by_themselves
            FROM orders o
            INNER JOIN contractors c ON o.contractor_id = c.ROWID
            WHERE o.is_completed = 1
            AND c.contractor_type & 1 = 1
            AND (c.tag_inactive IS NULL OR c.tag_inactive = 0)  -- Только активные
            AND (c.tag_foreigner IS NULL OR c.tag_foreigner = 0)  -- Не иностранцы
            AND (c.country_id IS NULL OR c.country_id IN (SELECT id FROM countries WHERE is_friendly = 1))  -- Дружественные страны или страна не установлена
            AND NOT EXISTS (
                SELECT 1
                FROM reminder_history rh
                WHERE rh.contractor_id = o.contractor_id
                AND rh.is_active = 1
                AND rh.reminder_date <= o.created_at
                AND (
                    rh.order_id_after_reminder IS NULL
                    OR rh.order_id_after_reminder != o.id
                )
            )
            AND julianday(o.created_at) - julianday(
                (
                    SELECT COALESCE(o2.updated_at, o2.created_at)
                    FROM orders o2
                    WHERE o2.contractor_id = o.contractor_id
                    AND o2.is_completed = 1
                    AND o2.id < o.id
                    ORDER BY o2.updated_at DESC, o2.id DESC
                    LIMIT 1
                )
            ) < 30
        ''')
        
        came_by_themselves = cursor.fetchone()['came_by_themselves'] or 0
        
        conn.close()
        
        return jsonify({
            'total_reminders': stats['total_reminders'] or 0,
            'came_after_reminder': stats['came_after_reminder'] or 0,
            'not_came': stats['not_came'] or 0,
            'came_by_themselves': came_by_themselves,
            'effectiveness': round((stats['came_after_reminder'] or 0) / max(stats['total_reminders'] or 1, 1) * 100, 1)
        })
        
    except Exception as e:
        print(f"Ошибка в api_reminders_stats: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/supplies/list', methods=['GET'])
def api_supplies_list():
    """Получить список всех поставок для выпадающего списка"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                s.ROWID, 
                s.supply_number, 
                s.total_coins, 
                s.total_amount, 
                s.purchase_date,
                COALESCE(SUM(CASE WHEN o.payment_status = 'Полностью' THEN oi.quantity ELSE 0 END), 0) as sold_coins
            FROM supplies s
            LEFT JOIN order_items oi ON s.ROWID = oi.supply_id
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE s.supply_number IS NOT NULL AND s.supply_number != ''
            GROUP BY s.ROWID, s.supply_number, s.total_coins, s.total_amount, s.purchase_date
            HAVING (s.total_coins - COALESCE(SUM(CASE WHEN o.payment_status = 'Полностью' THEN oi.quantity ELSE 0 END), 0)) > 0
            ORDER BY 
                CASE 
                    WHEN s.supply_number GLOB '[0-9]*' THEN 0
                    ELSE 1
                END,
                CASE 
                    WHEN s.supply_number GLOB '[0-9]*' THEN CAST(s.supply_number AS INTEGER)
                    ELSE 0
                END DESC,
                s.supply_number COLLATE NOCASE ASC
        ''')
        
        supplies = cursor.fetchall()
        result = []
        
        for supply in supplies:
            supply_id = supply[0]
            supply_number = supply[1] or 'Без номера'
            total_coins = int(supply[2] or 0) if supply[2] else 0
            total_amount = float(supply[3] or 0) if supply[3] else 0.0
            purchase_date = supply[4] or ''
            
            result.append({
                'supply_id': supply_id,
                'supply_number': supply_number,
                'total_coins': total_coins,
                'total_amount': total_amount,
                'purchase_date': purchase_date
            })
        
        conn.close()
        
        return jsonify({
            'supplies': result
        })
        
    except Exception as e:
        print(f"Ошибка в api_supplies_list: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

# ============================================================================
# API ДЛЯ ИНВЕНТАРИЗАЦИИ
# ============================================================================

@app.route('/api/inventory/sessions', methods=['GET'])
def api_inventory_sessions():
    """Получить список всех сессий инвентаризации"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                id, inventory_date, status, checked_sheets, total_cells,
                checked_cells, matches, mismatches, empty_cells, damaged_cells,
                notes, created_at, completed_at
            FROM inventory_sessions
            ORDER BY inventory_date DESC, created_at DESC
        ''')
        
        sessions = cursor.fetchall()
        result = []
        
        for session in sessions:
            if hasattr(session, 'keys'):
                result.append({
                    'id': session['id'],
                    'inventory_date': session['inventory_date'],
                    'status': session['status'],
                    'checked_sheets': session['checked_sheets'],
                    'total_cells': session['total_cells'],
                    'checked_cells': session['checked_cells'],
                    'matches': session['matches'],
                    'mismatches': session['mismatches'],
                    'empty_cells': session['empty_cells'],
                    'damaged_cells': session['damaged_cells'],
                    'notes': session['notes'],
                    'created_at': session['created_at'],
                    'completed_at': session['completed_at']
                })
            else:
                result.append({
                    'id': session[0],
                    'inventory_date': session[1],
                    'status': session[2],
                    'checked_sheets': session[3],
                    'total_cells': session[4],
                    'checked_cells': session[5],
                    'matches': session[6],
                    'mismatches': session[7],
                    'empty_cells': session[8],
                    'damaged_cells': session[9],
                    'notes': session[10],
                    'created_at': session[11],
                    'completed_at': session[12]
                })
        
        conn.close()
        return jsonify({'sessions': result})
        
    except Exception as e:
        print(f"Ошибка в api_inventory_sessions: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/sessions', methods=['POST'])
def api_create_inventory_session():
    """Создать новую сессию инвентаризации"""
    try:
        data = request.get_json()
        inventory_date = data.get('inventory_date')
        
        if not inventory_date:
            return jsonify({'error': 'Не указана дата инвентаризации'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO inventory_sessions (inventory_date, status, created_at)
            VALUES (?, 'planned', CURRENT_TIMESTAMP)
        ''', (inventory_date,))
        
        session_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'session_id': session_id}), 201
        
    except Exception as e:
        print(f"Ошибка в api_create_inventory_session: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/sessions/<int:session_id>/sheet/<int:album>/<int:sheet>', methods=['GET'])
def api_get_inventory_sheet(session_id, album, sheet):
    """Получить данные листа для проверки при инвентаризации"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все ячейки для этого листа
        cursor.execute('''
            SELECT 
                cl.id, cl.coin_identifier, cl.supply_id, cl.coin_description,
                cl.row_number, cl.cell_number, cl.status,
                s.supply_number, cl.coins_count
            FROM coin_locations cl
            LEFT JOIN supplies s ON cl.supply_id = s.ROWID
            WHERE cl.album_number = ? AND cl.sheet_number = ?
            ORDER BY cl.row_number ASC, cl.cell_number ASC
        ''', (album, sheet))
        
        cells = cursor.fetchall()
        
        # Если лист не существует (нет ячеек), возвращаем пустой результат
        if not cells:
            conn.close()
            return jsonify({
                'session_id': session_id,
                'album_number': album,
                'sheet_number': sheet,
                'max_row': 0,
                'max_cell': 0,
                'cells': [],
                'error': 'Лист не найден. Создайте лист сначала.'
            })
        
        # Получаем максимальные значения для определения размера сетки
        max_row = 0
        max_cell = 0
        cells_data = []
        
        for cell in cells:
            if hasattr(cell, 'keys'):
                row = cell['row_number']
                cell_num = cell['cell_number']
                cells_data.append({
                    'id': cell['id'],
                    'coin_identifier': cell['coin_identifier'],
                    'supply_id': cell['supply_id'],
                    'supply_number': cell['supply_number'],
                    'coin_description': cell['coin_description'],
                    'row_number': row,
                    'cell_number': cell_num,
                    'status': cell['status'] or 'empty'
                })
            else:
                row = cell[4]
                cell_num = cell[5]
                cells_data.append({
                    'id': cell[0],
                    'coin_identifier': cell[1],
                    'supply_id': cell[2],
                    'supply_number': cell[7],
                    'coin_description': cell[3],
                    'row_number': row,
                    'cell_number': cell_num,
                    'status': cell[6] or 'empty'
                })
            
            if row > max_row:
                max_row = row
            if cell_num > max_cell:
                max_cell = cell_num
        
        conn.close()
        
        return jsonify({
            'session_id': session_id,
            'album_number': album,
            'sheet_number': sheet,
            'max_row': max_row,
            'max_cell': max_cell,
            'cells': cells_data
        })
        
    except Exception as e:
        print(f"Ошибка в api_get_inventory_sheet: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/sheets/<int:album>/<int:sheet>', methods=['GET'])
def api_get_sheet_data(album, sheet):
    """Получить данные листа для отображения (без сессии инвентаризации)"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все ячейки для этого листа
        cursor.execute('''
            SELECT 
                cl.id, cl.coin_identifier, cl.supply_id, cl.coin_description,
                cl.row_number, cl.cell_number, cl.status,
                s.supply_number, cl.coins_count
            FROM coin_locations cl
            LEFT JOIN supplies s ON cl.supply_id = s.ROWID
            WHERE cl.album_number = ? AND cl.sheet_number = ?
            ORDER BY cl.row_number ASC, cl.cell_number ASC
        ''', (album, sheet))
        
        cells = cursor.fetchall()
        
        # Если лист не существует (нет ячеек), возвращаем пустой результат
        if not cells:
            conn.close()
            return jsonify({
                'album_number': album,
                'sheet_number': sheet,
                'max_row': 0,
                'max_cell': 0,
                'cells': [],
                'error': 'Лист не найден'
            })
        
        # Получаем максимальные значения для определения размера сетки
        max_row = 0
        max_cell = 0
        cells_data = []
        
        for cell in cells:
            try:
                if hasattr(cell, 'keys'):
                    # Row factory возвращает dict-like объект (sqlite3.Row)
                    row = cell['row_number']
                    cell_num = cell['cell_number']
                    # coins_count может быть None, 0, или числом от 1 до 5
                    # sqlite3.Row не имеет метода .get(), используем прямое обращение с проверкой
                    coins_count = None
                    if 'coins_count' in cell.keys():
                        coins_count = cell['coins_count']
                        if coins_count is not None:
                            try:
                                coins_count = int(coins_count)
                            except (ValueError, TypeError):
                                coins_count = None
                    cells_data.append({
                        'id': cell['id'],
                        'coin_identifier': cell['coin_identifier'],
                        'supply_id': cell['supply_id'],
                        'supply_number': cell['supply_number'],
                        'coin_description': cell['coin_description'],
                        'row_number': row,
                        'cell_number': cell_num,
                        'status': cell['status'] or 'empty',
                        'coins_count': coins_count
                    })
                else:
                    # Tuple: порядок колонок: id(0), coin_identifier(1), supply_id(2), coin_description(3),
                    # row_number(4), cell_number(5), status(6), supply_number(7), coins_count(8)
                    row = cell[4]
                    cell_num = cell[5]
                    coins_count = None
                    if len(cell) > 8:
                        try:
                            coins_count = int(cell[8]) if cell[8] is not None else None
                        except (ValueError, TypeError, IndexError):
                            coins_count = None
                    cells_data.append({
                        'id': cell[0],
                        'coin_identifier': cell[1],
                        'supply_id': cell[2],
                        'supply_number': cell[7] if len(cell) > 7 else None,
                        'coin_description': cell[3],
                        'row_number': row,
                        'cell_number': cell_num,
                        'status': cell[6] or 'empty',
                        'coins_count': coins_count
                    })
                
                if row > max_row:
                    max_row = row
                if cell_num > max_cell:
                    max_cell = cell_num
            except (KeyError, IndexError, TypeError) as e:
                print(f"Ошибка обработки ячейки: {e}, cell={cell}")
                continue
        
        conn.close()
        
        return jsonify({
            'album_number': album,
            'sheet_number': sheet,
            'max_row': max_row,
            'max_cell': max_cell,
            'cells': cells_data
        })
        
    except Exception as e:
        print(f"Ошибка в api_get_sheet_data: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/cells/<int:cell_id>', methods=['PUT'])
def api_update_cell_status(cell_id):
    """Обновить статус ячейки при инвентаризации"""
    try:
        data = request.get_json()
        new_status = data.get('status')  # 'occupied', 'empty', 'damaged'
        inventory_session_id = data.get('inventory_session_id')
        
        if new_status not in ['occupied', 'empty', 'damaged']:
            return jsonify({'error': 'Неверный статус. Допустимые: occupied, empty, damaged'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Обновляем статус ячейки
        cursor.execute('''
            UPDATE coin_locations
            SET status = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (new_status, cell_id))
        
        # Если указана сессия инвентаризации, создаем запись результата
        if inventory_session_id:
            # Получаем данные ячейки
            cursor.execute('''
                SELECT coin_identifier, coin_description, album_number, sheet_number
                FROM coin_locations
                WHERE id = ?
            ''', (cell_id,))
            cell_data = cursor.fetchone()
            
            if cell_data:
                coin_identifier = cell_data[0] if hasattr(cell_data, 'keys') else cell_data[0]
                coin_description = cell_data[1] if hasattr(cell_data, 'keys') else cell_data[1]
                
                # Определяем статус результата
                result_status = 'match' if new_status == 'occupied' else ('empty' if new_status == 'empty' else 'damaged')
                
                # Проверяем, есть ли уже запись для этой ячейки в этой сессии
                cursor.execute('''
                    SELECT id FROM inventory_results
                    WHERE inventory_session_id = ? AND coin_location_id = ?
                ''', (inventory_session_id, cell_id))
                existing = cursor.fetchone()
                
                if existing:
                    # Обновляем существующую запись
                    cursor.execute('''
                        UPDATE inventory_results
                        SET status = ?, checked_at = CURRENT_TIMESTAMP
                        WHERE inventory_session_id = ? AND coin_location_id = ?
                    ''', (result_status, inventory_session_id, cell_id))
                else:
                    # Создаем новую запись
                    cursor.execute('''
                        INSERT INTO inventory_results 
                        (inventory_session_id, coin_location_id, expected_coin_identifier, 
                         expected_coin_description, status, checked_at)
                        VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ''', (inventory_session_id, cell_id, coin_identifier, coin_description, result_status))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'cell_id': cell_id, 'status': new_status})
        
    except Exception as e:
        print(f"Ошибка в api_update_cell_status: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/sheet-formats', methods=['GET'])
def api_sheet_formats():
    """Получить список форматов листов"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, format_name, rows_count, cells_per_row, total_cells, description
            FROM sheet_formats
            ORDER BY format_name ASC
        ''')
        
        formats = cursor.fetchall()
        result = []
        
        for fmt in formats:
            if hasattr(fmt, 'keys'):
                result.append({
                    'id': fmt['id'],
                    'format_name': fmt['format_name'],
                    'rows_count': fmt['rows_count'],
                    'cells_per_row': fmt['cells_per_row'],
                    'total_cells': fmt['total_cells'],
                    'description': fmt['description']
                })
            else:
                result.append({
                    'id': fmt[0],
                    'format_name': fmt[1],
                    'rows_count': fmt[2],
                    'cells_per_row': fmt[3],
                    'total_cells': fmt[4],
                    'description': fmt[5]
                })
        
        conn.close()
        return jsonify({'formats': result})
        
    except Exception as e:
        print(f"Ошибка в api_sheet_formats: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/albums/<int:album>/sheets', methods=['GET'])
def api_get_album_sheets(album):
    """Получить список листов альбома с миниатюрами (статистика)"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все листы альбома с их статистикой и форматом
        # ВАЖНО: Показываем только "полные" листы, которые были созданы вручную через интерфейс
        # Исключаем одиночные записи, созданные автоматически при импорте Excel
        # Лист считается "полным", если количество ячеек соответствует одному из форматов листов
        # Для альбома 6: создается 35 ячеек (7 рядов × 5 ячеек)
        if album == 6:
            # Альбом 6: проверяем, что лист имеет 35 ячеек (7 рядов × 5 ячеек)
            # Исключаем одиночные записи (меньше 5 ячеек - это явно не полный лист)
            cursor.execute('''
                SELECT 
                    cl.sheet_number,
                    COUNT(*) as total_cells,
                    SUM(CASE WHEN cl.status = 'occupied' THEN 1 ELSE 0 END) as occupied_cells,
                    SUM(CASE WHEN cl.status = 'empty' THEN 1 ELSE 0 END) as empty_cells,
                    SUM(CASE WHEN cl.status = 'damaged' THEN 1 ELSE 0 END) as damaged_cells
                FROM coin_locations cl
                WHERE cl.album_number = ?
                GROUP BY cl.sheet_number
                HAVING COUNT(*) >= 5
                ORDER BY cl.sheet_number ASC
            ''', (album,))
        else:
            # Остальные альбомы: проверяем, что количество ячеек соответствует формату
            # Или хотя бы больше 1 (исключаем одиночные записи)
            cursor.execute('''
                SELECT 
                    cl.sheet_number,
                    COUNT(*) as total_cells,
                    SUM(CASE WHEN cl.status = 'occupied' THEN 1 ELSE 0 END) as occupied_cells,
                    SUM(CASE WHEN cl.status = 'empty' THEN 1 ELSE 0 END) as empty_cells,
                    SUM(CASE WHEN cl.status = 'damaged' THEN 1 ELSE 0 END) as damaged_cells
                FROM coin_locations cl
                WHERE cl.album_number = ?
                GROUP BY cl.sheet_number
                HAVING COUNT(*) IN (SELECT total_cells FROM sheet_formats) OR COUNT(*) > 1
                ORDER BY cl.sheet_number ASC
            ''', (album,))
        
        sheets = cursor.fetchall()
        result = []
        
        # Получаем форматы листов для определения format_id
        cursor.execute('SELECT id, total_cells FROM sheet_formats')
        formats = cursor.fetchall()
        formats_map = {}
        for fmt in formats:
            if hasattr(fmt, 'keys'):
                formats_map[fmt['total_cells']] = fmt['id']
            else:
                formats_map[fmt[1]] = fmt[0]
        
        for sheet in sheets:
            try:
                if hasattr(sheet, 'keys'):
                    sheet_num = sheet['sheet_number']
                    total = sheet['total_cells']
                    occupied = sheet['occupied_cells']
                    empty = sheet['empty_cells']
                    damaged = sheet['damaged_cells']
                else:
                    sheet_num = sheet[0]
                    total = sheet[1]
                    occupied = sheet[2]
                    empty = sheet[3]
                    damaged = sheet[4]
            except (KeyError, IndexError, TypeError) as e:
                print(f"Ошибка обработки данных листа: {e}, sheet={sheet}")
                continue
            
            # Определяем format_id по количеству ячеек
            format_id = formats_map.get(total, None)
            
            # Определяем статус листа для миниатюры
            # Зеленый = все заняты, Белый = есть пустые, Красный = есть поврежденные
            if damaged > 0:
                status = 'damaged'  # Красный
            elif empty == 0 and occupied == total:
                status = 'full'  # Зеленый (все заняты)
            else:
                status = 'partial'  # Белый (есть пустые)
            
            result.append({
                'sheet_number': sheet_num,
                'total_cells': total,
                'occupied_cells': occupied,
                'empty_cells': empty,
                'damaged_cells': damaged,
                'status': status,
                'format_id': format_id
            })
        
        conn.close()
        return jsonify({'sheets': result, 'album_number': album})
        
    except Exception as e:
        print(f"Ошибка в api_get_album_sheets для альбома {album}: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()
        return jsonify({'error': str(e), 'album_number': album}), 500

@app.route('/api/inventory/sheets', methods=['POST'])
def api_create_sheet():
    """Создать новый лист в альбоме"""
    conn = None
    try:
        data = request.get_json()
        album_number = data.get('album_number')
        sheet_number = data.get('sheet_number')
        format_id = data.get('format_id')
        
        if not album_number or not sheet_number or not format_id:
            return jsonify({'error': 'Не указаны обязательные параметры: album_number, sheet_number, format_id'}), 400
        
        if album_number < 1 or album_number > 9:
            return jsonify({'error': 'Номер альбома должен быть от 1 до 9'}), 400
        
        if sheet_number < 1 or sheet_number > 99:
            return jsonify({'error': 'Номер листа должен быть от 1 до 99'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, существует ли уже такой лист
        # Для альбома 6 проверяем, что лист имеет хотя бы 5 ячеек (один ряд)
        # Для остальных альбомов проверяем, что количество ячеек соответствует формату
        if album_number == 6:
            cursor.execute('''
                SELECT COUNT(*) as cnt FROM coin_locations
                WHERE album_number = ? AND sheet_number = ?
                HAVING COUNT(*) >= 5
            ''', (album_number, sheet_number))
        else:
            cursor.execute('''
                SELECT COUNT(*) as cnt FROM coin_locations
                WHERE album_number = ? AND sheet_number = ?
                HAVING COUNT(*) IN (SELECT total_cells FROM sheet_formats)
            ''', (album_number, sheet_number))
        exists_row = cursor.fetchone()
        if exists_row:
            if hasattr(exists_row, 'keys'):
                exists = exists_row['cnt']
            else:
                exists = exists_row[0] if exists_row else 0
            
            if exists > 0:
                conn.close()
                return jsonify({'error': f'Лист {sheet_number} в альбоме {album_number} уже существует'}), 400
        
        # Получаем формат листа
        # Альбом 6 теперь использует тип 2 (format_id = 6) - 7 рядов × 5 ячеек
        if album_number == 6:
            # Альбом 6: используем формат типа 2 (format_id = 6)
            # Если format_id не указан, используем 6 по умолчанию
            if not format_id:
                format_id = 6
            
        cursor.execute('''
            SELECT rows_count, cells_per_row, total_cells
            FROM sheet_formats
            WHERE id = ?
        ''', (format_id,))
        format_data = cursor.fetchone()
        
        if not format_data:
            conn.close()
            return jsonify({'error': 'Формат листа не найден'}), 404
        
        if hasattr(format_data, 'keys'):
            rows_count = format_data['rows_count']
            cells_per_row = format_data['cells_per_row']
        else:
            rows_count = format_data[0]
            cells_per_row = format_data[1]
        
        # Создаем пустые ячейки для листа
        # Нумерация: сначала заполняем все ячейки в первом ряду (cell=1,2,3...), потом переходим к следующему ряду
        # Формат кода зависит от альбома:
        # - Альбом 6: 4 цифры (6 + лист(2) + ряд(1)) - визуально 35 ячеек (7 рядов × 5 ячеек), но логически каждый ряд - контейнер
        # - Остальные альбомы: 5 цифр (альбом(1) + лист(2) + ряд(1) + ячейка(1))
        cells_created = 0
        for row in range(1, rows_count + 1):
            if album_number == 6:
                # Альбом 6: создаем 5 ячеек в каждом ряду (визуально как тип 2)
                # Но все ячейки в ряду относятся к одному ряду-контейнеру
                # Формат кода: 6 + лист(2) + ряд(1) = 4 цифры
                for cell in range(1, cells_per_row + 1):
                    temp_identifier = f"EMPTY_{album_number}_{sheet_number:02d}_{row}_{cell}"
                    cursor.execute('''
                        INSERT INTO coin_locations 
                        (coin_identifier, album_number, sheet_number, row_number, cell_number, status, coins_count)
                        VALUES (?, ?, ?, ?, ?, 'empty', 0)
                    ''', (temp_identifier, album_number, sheet_number, row, cell))
                    cells_created += 1
            else:
                # Остальные альбомы: создаем запись для каждой ячейки
                # Формат кода: альбом(1) + лист(2) + ряд(1) + ячейка(1) = 5 цифр
                for cell in range(1, cells_per_row + 1):
                    # ВАЖНО: row - это номер ряда (1,2,3,4), cell - это номер ячейки в ряду (1,2,3,4,5,6)
                    # Для пустых ячеек создаем временный идентификатор вида "EMPTY_{album}_{sheet}_{row}_{cell}"
                    # Этот идентификатор будет заменен на реальный при добавлении монеты
                    temp_identifier = f"EMPTY_{album_number}_{sheet_number:02d}_{row}_{cell}"
                    cursor.execute('''
                        INSERT INTO coin_locations 
                        (coin_identifier, album_number, sheet_number, row_number, cell_number, status)
                        VALUES (?, ?, ?, ?, ?, 'empty')
                    ''', (temp_identifier, album_number, sheet_number, row, cell))
                    cells_created += 1
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'album_number': album_number,
            'sheet_number': sheet_number,
            'cells_created': cells_created
        }), 201
        
    except Exception as e:
        print(f"Ошибка в api_create_sheet: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()
        return jsonify({'error': str(e), 'details': traceback.format_exc()}), 500

@app.route('/api/inventory/cells/<int:cell_id>/coin', methods=['POST'])
def api_add_coin_to_cell(cell_id):
    """Добавить монету в ячейку"""
    try:
        data = request.get_json()
        supply_id = data.get('supply_id')
        coin_description = data.get('coin_description', '')
        inventory_session_id = data.get('inventory_session_id')
        
        if not supply_id:
            return jsonify({'error': 'Не указан supply_id (номер поставки)'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем данные ячейки
        cursor.execute('''
            SELECT album_number, sheet_number, row_number, cell_number, status
            FROM coin_locations
            WHERE id = ?
        ''', (cell_id,))
        cell_data = cursor.fetchone()
        
        if not cell_data:
            conn.close()
            return jsonify({'error': 'Ячейка не найдена'}), 404
        
        if hasattr(cell_data, 'keys'):
            album = cell_data['album_number']
            sheet = cell_data['sheet_number']
            cell_status = cell_data['status']
        else:
            album = cell_data[0]
            sheet = cell_data[1]
            cell_status = cell_data[4] if len(cell_data) > 4 else 'empty'
        
        # Проверяем, не повреждена ли ячейка
        if cell_status == 'damaged':
            conn.close()
            return jsonify({'error': 'Нельзя добавить монету в поврежденную ячейку'}), 400
        
        # Проверяем, не поврежден ли лист (40% поврежденных ячеек)
        cursor.execute('''
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'damaged' THEN 1 ELSE 0 END) as damaged_count
            FROM coin_locations
            WHERE album_number = ? AND sheet_number = ?
        ''', (album, sheet))
        sheet_stats = cursor.fetchone()
        
        if sheet_stats:
            if hasattr(sheet_stats, 'keys'):
                total = sheet_stats['total'] or 0
                damaged_count = sheet_stats['damaged_count'] or 0
            else:
                total = sheet_stats[0] or 0
                damaged_count = sheet_stats[1] or 0
            
            if total > 0 and (damaged_count / total) >= 0.4:
                conn.close()
                return jsonify({
                    'error': 'Нельзя добавить монету: лист поврежден (40% или более ячеек повреждены)'
                }), 400
        
        if hasattr(cell_data, 'keys'):
            row = cell_data['row_number']
            cell = cell_data['cell_number']
        else:
            row = cell_data[2]
            cell = cell_data[3]
        
        # Получаем номер поставки
        cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (supply_id,))
        supply_row = cursor.fetchone()
        if not supply_row:
            conn.close()
            return jsonify({'error': 'Поставка не найдена'}), 404
        
        supply_number = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
        
        # Формируем идентификатор монеты: номер_поставки + "*" + код
        # Для альбома 6: 4 цифры (6 + лист(2) + ряд(1)), первая всегда 6
        # Все альбомы, включая альбом 6, работают одинаково - 5 цифр (альбом(1) + лист(2) + ряд(1) + ячейка(1))
        # Но для альбома 6 есть ограничение: в ряду все монеты должны быть одинаковые
        code = f"{album}{sheet:02d}{row}{cell}"
        coin_identifier = f"{supply_number}*{code}"
        
        # Для альбома 6 проверяем, что в ряду все монеты одинаковые
        if album == 6:
            # Проверяем, есть ли уже монеты в этом ряду
            cursor.execute('''
                SELECT coin_description, supply_id
                FROM coin_locations
                WHERE album_number = ? AND sheet_number = ? AND row_number = ? 
                  AND status = 'occupied'
                LIMIT 1
            ''', (album, sheet, row))
            existing_coin = cursor.fetchone()
            
            if existing_coin:
                # В ряду уже есть монеты - проверяем, что они совпадают с добавляемой
                existing_description = existing_coin[0] if hasattr(existing_coin, 'keys') else existing_coin[0]
                existing_supply_id = existing_coin[1] if hasattr(existing_coin, 'keys') else existing_coin[1]
                
                # Сравниваем описания монет
                if existing_description != coin_description:
                    conn.close()
                    return jsonify({
                        'error': 'В альбоме 6 в каждом ряду могут быть монеты только одного типа. В этом ряду уже есть другая монета.'
                    }), 400
                
                # Проверяем, что поставка совпадает (опционально, но логично)
                if existing_supply_id != supply_id:
                    conn.close()
                    return jsonify({
                        'error': 'В альбоме 6 в каждом ряду могут быть монеты только из одной поставки.'
                    }), 400
        
        # Обновляем только одну ячейку (для всех альбомов, включая альбом 6)
        cursor.execute('''
            UPDATE coin_locations
            SET coin_identifier = ?,
                supply_id = ?,
                coin_description = ?,
                status = 'occupied',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (coin_identifier, supply_id, coin_description, cell_id))
        
        # Если указана сессия инвентаризации, создаем запись результата
        if inventory_session_id:
            cursor.execute('''
                INSERT OR REPLACE INTO inventory_results 
                (inventory_session_id, coin_location_id, expected_coin_identifier, 
                 expected_coin_description, status, checked_at)
                VALUES (?, ?, ?, ?, 'match', CURRENT_TIMESTAMP)
            ''', (inventory_session_id, cell_id, coin_identifier, coin_description))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'cell_id': cell_id,
            'coin_identifier': coin_identifier,
            'status': 'occupied'
        })
        
    except Exception as e:
        print(f"Ошибка в api_add_coin_to_cell: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/cells/<int:cell_id>/coin', methods=['DELETE'])
def api_remove_coin_from_cell(cell_id):
    """Удалить монету из ячейки"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем данные ячейки
        cursor.execute('''
            SELECT album_number, sheet_number, row_number, cell_number
            FROM coin_locations
            WHERE id = ?
        ''', (cell_id,))
        cell_data = cursor.fetchone()
        
        if not cell_data:
            conn.close()
            return jsonify({'error': 'Ячейка не найдена'}), 404
        
        # Получаем координаты ячейки
        if hasattr(cell_data, 'keys'):
            album = cell_data['album_number']
            sheet = cell_data['sheet_number']
            row = cell_data['row_number']
            cell = cell_data['cell_number']
        else:
            album = cell_data[0]
            sheet = cell_data[1]
            row = cell_data[2]
            cell = cell_data[3]
        
        # Формируем временный идентификатор для пустой ячейки
        temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell}"
        
        # Обновляем ячейку - очищаем данные о монете
        cursor.execute('''
            UPDATE coin_locations
            SET coin_identifier = ?,
                supply_id = NULL,
                coin_description = NULL,
                status = 'empty',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (temp_identifier, cell_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'cell_id': cell_id,
            'status': 'empty'
        })
        
    except Exception as e:
        print(f"Ошибка в api_remove_coin_from_cell: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/sessions/<int:session_id>', methods=['DELETE'])
def api_delete_inventory_session(session_id):
    """Удалить сессию инвентаризации"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем существование сессии
        cursor.execute('SELECT id FROM inventory_sessions WHERE id = ?', (session_id,))
        session = cursor.fetchone()
        
        if not session:
            conn.close()
            return jsonify({'error': 'Сессия не найдена'}), 404
        
        # Удаляем результаты инвентаризации
        cursor.execute('DELETE FROM inventory_results WHERE inventory_session_id = ?', (session_id,))
        
        # Удаляем сессию
        cursor.execute('DELETE FROM inventory_sessions WHERE id = ?', (session_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Сессия удалена'})
        
    except Exception as e:
        print(f"Ошибка в api_delete_inventory_session: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/sheets/<int:album>/<int:sheet>', methods=['DELETE'])
def api_delete_sheet(album, sheet):
    """Удалить лист из альбома"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, существует ли лист
        cursor.execute('''
            SELECT COUNT(*) FROM coin_locations
            WHERE album_number = ? AND sheet_number = ?
        ''', (album, sheet))
        exists = cursor.fetchone()[0]
        
        if exists == 0:
            conn.close()
            return jsonify({'error': f'Лист {sheet} в альбоме {album} не найден'}), 404
        
        # Проверяем, есть ли занятые ячейки
        cursor.execute('''
            SELECT COUNT(*) FROM coin_locations
            WHERE album_number = ? AND sheet_number = ? AND status = 'occupied'
        ''', (album, sheet))
        occupied_count = cursor.fetchone()[0]
        
        if occupied_count > 0:
            conn.close()
            return jsonify({
                'error': f'Нельзя удалить лист: в нем есть {occupied_count} занятых ячеек. Сначала освободите все ячейки.'
            }), 400
        
        # Сначала получаем ID всех ячеек листа для удаления результатов инвентаризации
        cursor.execute('''
            SELECT id FROM coin_locations
            WHERE album_number = ? AND sheet_number = ?
        ''', (album, sheet))
        cell_ids = [row[0] for row in cursor.fetchall()]
        
        # Удаляем связанные результаты инвентаризации
        if cell_ids:
            placeholders = ','.join(['?'] * len(cell_ids))
            cursor.execute(f'''
                DELETE FROM inventory_results
                WHERE coin_location_id IN ({placeholders})
            ''', cell_ids)
        
        # Удаляем все ячейки листа
        cursor.execute('''
            DELETE FROM coin_locations
            WHERE album_number = ? AND sheet_number = ?
        ''', (album, sheet))
        
        cells_deleted = cursor.rowcount
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': f'Лист {sheet} из альбома {album} удален',
            'cells_deleted': cells_deleted
        })
        
    except Exception as e:
        print(f"Ошибка в api_delete_sheet: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/cells/<int:cell_id>/mark-damaged', methods=['POST'])
def api_mark_cell_damaged(cell_id):
    """Отметить ячейку как поврежденную"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, существует ли ячейка
        cursor.execute('SELECT id FROM coin_locations WHERE id = ?', (cell_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Ячейка не найдена'}), 404
        
        # Обновляем статус ячейки на damaged
        cursor.execute('''
            UPDATE coin_locations
            SET status = 'damaged',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (cell_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'cell_id': cell_id, 'status': 'damaged'})
        
    except Exception as e:
        print(f"Ошибка в api_mark_cell_damaged: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/sheets/<int:album>/<int:sheet>/replace', methods=['POST'])
def api_replace_sheet(album, sheet):
    """Заменить поврежденный лист на новый"""
    conn = None
    try:
        data = request.get_json()
        new_format_id = data.get('format_id')  # Может быть другой формат
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все занятые ячейки старого листа
        cursor.execute('''
            SELECT id, row_number, cell_number, coin_identifier, supply_id, coin_description, status
            FROM coin_locations
            WHERE album_number = ? AND sheet_number = ? AND status = 'occupied'
        ''', (album, sheet))
        occupied_cells = cursor.fetchall()
        
        # Получаем формат нового листа
        if new_format_id:
            cursor.execute('''
                SELECT rows_count, cells_per_row, total_cells
                FROM sheet_formats
                WHERE id = ?
            ''', (new_format_id,))
            format_data = cursor.fetchone()
            if not format_data:
                conn.close()
                return jsonify({'error': 'Формат листа не найден'}), 404
            
            if hasattr(format_data, 'keys'):
                rows_count = format_data['rows_count']
                cells_per_row = format_data['cells_per_row']
            else:
                rows_count = format_data[0]
                cells_per_row = format_data[1]
        else:
            # Используем формат старого листа (определяем по количеству ячеек)
            cursor.execute('''
                SELECT COUNT(*) FROM coin_locations
                WHERE album_number = ? AND sheet_number = ?
            ''', (album, sheet))
            total_cells = cursor.fetchone()[0]
            
            # Определяем формат по количеству ячеек (предполагаем стандартный формат)
            # Можно улучшить, добавив format_id в coin_locations
            if total_cells == 24:
                rows_count = 4
                cells_per_row = 6
            else:
                # Пробуем найти формат по количеству ячеек
                cursor.execute('''
                    SELECT rows_count, cells_per_row FROM sheet_formats
                    WHERE total_cells = ?
                    LIMIT 1
                ''', (total_cells,))
                format_row = cursor.fetchone()
                if format_row:
                    rows_count = format_row[0] if hasattr(format_row, 'keys') else format_row[0]
                    cells_per_row = format_row[1] if hasattr(format_row, 'keys') else format_row[1]
                else:
                    rows_count = 4
                    cells_per_row = 6
        
        # Удаляем все ячейки старого листа
        cursor.execute('''
            DELETE FROM coin_locations
            WHERE album_number = ? AND sheet_number = ?
        ''', (album, sheet))
        
        # Создаем новые ячейки для листа
        for row in range(1, rows_count + 1):
            for cell in range(1, cells_per_row + 1):
                code = f"{album}{sheet:02d}{row}{cell}"
                
                # Ищем соответствующую занятую ячейку из старого листа
                occupied_cell = None
                for oc in occupied_cells:
                    if hasattr(oc, 'keys'):
                        oc_row = oc['row_number']
                        oc_cell = oc['cell_number']
                    else:
                        oc_row = oc[1]
                        oc_cell = oc[2]
                    
                    if oc_row == row and oc_cell == cell:
                        occupied_cell = oc
                        break
                
                if occupied_cell:
                    # Восстанавливаем занятую ячейку
                    if hasattr(occupied_cell, 'keys'):
                        coin_identifier = occupied_cell['coin_identifier']
                        supply_id = occupied_cell['supply_id']
                        coin_description = occupied_cell['coin_description']
                        status = occupied_cell['status']
                    else:
                        coin_identifier = occupied_cell[3]  # Исправлено: было [2], должно быть [3] (coin_identifier)
                        supply_id = occupied_cell[4]
                        coin_description = occupied_cell[5]
                        status = occupied_cell[6]
                    
                    cursor.execute('''
                        INSERT INTO coin_locations 
                        (coin_identifier, album_number, sheet_number, row_number, cell_number, 
                         supply_id, coin_description, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (coin_identifier, album, sheet, row, cell, supply_id, coin_description, status))
                else:
                    # Создаем пустую ячейку
                    temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell}"
                    cursor.execute('''
                        INSERT INTO coin_locations 
                        (coin_identifier, album_number, sheet_number, row_number, cell_number, status)
                        VALUES (?, ?, ?, ?, ?, 'empty')
                    ''', (temp_identifier, album, sheet, row, cell))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': f'Лист {album}{sheet:02d} заменен',
            'occupied_cells_restored': len(occupied_cells)
        })
        
    except Exception as e:
        print(f"Ошибка в api_replace_sheet: {e}")
        import traceback
        traceback.print_exc()
        if conn:
            conn.close()
        return jsonify({'error': str(e)}), 500

# ==================== API ENDPOINTS ДЛЯ КОНТЕЙНЕРОВ ====================

@app.route('/api/inventory/containers', methods=['GET'])
def api_get_containers():
    """Получить список всех контейнеров"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, name, description, created_at, updated_at
            FROM containers
            ORDER BY name ASC
        ''')
        
        containers = cursor.fetchall()
        result = []
        for container in containers:
            if hasattr(container, 'keys'):
                result.append({
                    'id': container['id'],
                    'name': container['name'],
                    'description': container['description'],
                    'created_at': container['created_at'],
                    'updated_at': container['updated_at']
                })
            else:
                result.append({
                    'id': container[0],
                    'name': container[1],
                    'description': container[2],
                    'created_at': container[3],
                    'updated_at': container[4]
                })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        print(f"Ошибка в api_get_containers: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/containers', methods=['POST'])
def api_create_container():
    """Создать новый контейнер"""
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        
        if not name:
            return jsonify({'error': 'Название контейнера обязательно'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, нет ли уже контейнера с таким именем
        cursor.execute('SELECT id FROM containers WHERE name = ?', (name,))
        existing = cursor.fetchone()
        if existing:
            conn.close()
            return jsonify({'error': f'Контейнер с названием "{name}" уже существует'}), 400
        
        cursor.execute('''
            INSERT INTO containers (name, description, created_at, updated_at)
            VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        ''', (name, description))
        
        container_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'id': container_id,
            'name': name,
            'description': description
        }), 201
        
    except Exception as e:
        print(f"Ошибка в api_create_container: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/containers/<int:container_id>', methods=['PUT'])
def api_update_container(container_id):
    """Обновить контейнер"""
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        description = data.get('description', '').strip()
        
        if not name:
            return jsonify({'error': 'Название контейнера обязательно'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, существует ли контейнер
        cursor.execute('SELECT id FROM containers WHERE id = ?', (container_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({'error': 'Контейнер не найден'}), 404
        
        # Проверяем, нет ли другого контейнера с таким именем
        cursor.execute('SELECT id FROM containers WHERE name = ? AND id != ?', (name, container_id))
        existing = cursor.fetchone()
        if existing:
            conn.close()
            return jsonify({'error': f'Контейнер с названием "{name}" уже существует'}), 400
        
        cursor.execute('''
            UPDATE containers 
            SET name = ?, description = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (name, description, container_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'id': container_id,
            'name': name,
            'description': description
        })
        
    except Exception as e:
        print(f"Ошибка в api_update_container: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/containers/<int:container_id>', methods=['DELETE'])
def api_delete_container(container_id):
    """Удалить контейнер"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, есть ли монеты в контейнере
        cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE container_id = ?', (container_id,))
        coins_count_row = cursor.fetchone()
        coins_count = coins_count_row[0] if coins_count_row else 0
        
        if coins_count > 0:
            conn.close()
            return jsonify({
                'error': f'Невозможно удалить контейнер: в нем находится {coins_count} монет(ы). Сначала переместите монеты.'
            }), 400
        
        # Удаляем контейнер
        cursor.execute('DELETE FROM containers WHERE id = ?', (container_id,))
        
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Контейнер не найден'}), 404
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Контейнер удален'})
        
    except Exception as e:
        print(f"Ошибка в api_delete_container: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/containers/<int:container_id>/coins', methods=['GET'])
def api_get_container_coins(container_id):
    """Получить список монет в контейнере"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                cl.id, cl.coin_identifier, cl.supply_id, cl.coin_description,
                cl.status, cl.created_at, cl.updated_at,
                s.supply_number
            FROM coin_locations cl
            LEFT JOIN supplies s ON cl.supply_id = s.ROWID
            WHERE cl.container_id = ?
            ORDER BY cl.created_at DESC
        ''', (container_id,))
        
        coins = cursor.fetchall()
        result = []
        for coin in coins:
            if hasattr(coin, 'keys'):
                result.append({
                    'id': coin['id'],
                    'coin_identifier': coin['coin_identifier'],
                    'supply_id': coin['supply_id'],
                    'supply_number': coin['supply_number'],
                    'coin_description': coin['coin_description'],
                    'status': coin['status'],
                    'created_at': coin['created_at'],
                    'updated_at': coin['updated_at']
                })
            else:
                result.append({
                    'id': coin[0],
                    'coin_identifier': coin[1],
                    'supply_id': coin[2],
                    'coin_description': coin[3],
                    'status': coin[4],
                    'created_at': coin[5],
                    'updated_at': coin[6],
                    'supply_number': coin[7]
                })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        print(f"Ошибка в api_get_container_coins: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/inventory/clear-all-cells', methods=['POST'])
def api_clear_all_cells():
    """Очистить все ячейки перед импортом (не удаляя листы)"""
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Подсчитываем количество ячеек до очистки
        cursor.execute('SELECT COUNT(*) FROM coin_locations')
        total_before = cursor.fetchone()[0]
        
        cursor.execute('''
            SELECT COUNT(*) FROM coin_locations 
            WHERE status = 'occupied' OR status = 'damaged'
        ''')
        occupied_before = cursor.fetchone()[0]
        
        # Очищаем все ячейки
        # Устанавливаем status = 'empty' для обычных ячеек, 'damaged' остается 'damaged'
        # Очищаем coin_identifier, supply_id, coin_description, coins_count для ВСЕХ ячеек (включая damaged)
        # Для coin_identifier используем временный идентификатор EMPTY_... (так как поле NOT NULL)
        # Получаем все ячейки и обновляем их по одной, чтобы гарантировать правильное формирование идентификатора
        cursor.execute('SELECT id, album_number, sheet_number, row_number, cell_number, status FROM coin_locations')
        all_cells = cursor.fetchall()
        
        affected_rows = 0
        for cell in all_cells:
            if hasattr(cell, 'keys'):
                cell_id = cell['id']
                album = cell['album_number']
                sheet = cell['sheet_number']
                row = cell['row_number']
                cell_num = cell['cell_number']
                current_status = cell['status']
            else:
                cell_id = cell[0]
                album = cell[1]
                sheet = cell[2]
                row = cell[3]
                cell_num = cell[4]
                current_status = cell[5] if len(cell) > 5 else 'empty'
            
            # Формируем временный идентификатор
            temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell_num}"
            
            # Определяем новый статус
            new_status = 'damaged' if current_status == 'damaged' else 'empty'
            
            # Обновляем ячейку
            cursor.execute('''
                UPDATE coin_locations
                SET coin_identifier = ?,
                    supply_id = NULL,
                    coin_description = NULL,
                    coins_count = NULL,
                    status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (temp_identifier, new_status, cell_id))
            affected_rows += cursor.rowcount
        
        # Проверяем результат перед коммитом
        cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE status = "empty"')
        empty_after = cursor.fetchone()[0]
        cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE status = "damaged"')
        damaged_after = cursor.fetchone()[0]
        
        conn.commit()
        
        return jsonify({
            'success': True,
            'message': 'Все ячейки очищены',
            'stats': {
                'total_before': total_before,
                'occupied_before': occupied_before,
                'cleared': affected_rows,
                'empty_after': empty_after,
                'damaged_after': damaged_after
            }
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка очистки ячеек: {e}")
        print(traceback.format_exc())
        if conn:
            conn.rollback()
        return jsonify({
            'success': False,
            'error': f'Ошибка очистки ячеек: {str(e)}'
        }), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/inventory/import-coins', methods=['POST'])
def api_import_coins():
    """Импорт монет из Excel файла"""
    conn = None
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'Файл не был загружен'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'error': 'Файл не выбран'}), 400
        
        # Проверяем расширение файла
        if not ('.' in file.filename and file.filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS):
            return jsonify({'success': False, 'error': 'Недопустимый формат файла. Разрешены только .xlsx и .xls'}), 400
        
        # Автоматически очищаем все ячейки только перед первым импортом
        # Проверяем, есть ли занятые ячейки - если нет, значит это первый импорт
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, есть ли занятые ячейки
        cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE status = "occupied"')
        occupied_count = cursor.fetchone()[0]
        
        print(f"DEBUG ИМПОРТ: Найдено занятых ячеек в базе: {occupied_count}")
        
        # Если есть занятые ячейки, значит уже был импорт - не очищаем
        # Если занятых ячеек нет, значит это первый импорт - очищаем все
        if occupied_count == 0:
            print(f"DEBUG ИМПОРТ: Первый импорт - очищаем все ячейки")
            # Получаем все ячейки и очищаем их
            cursor.execute('SELECT id, album_number, sheet_number, row_number, cell_number, status FROM coin_locations')
            all_cells = cursor.fetchall()
            
            for cell in all_cells:
                if hasattr(cell, 'keys'):
                    cell_id = cell['id']
                    album = cell['album_number']
                    sheet = cell['sheet_number']
                    row = cell['row_number']
                    cell_num = cell['cell_number']
                    current_status = cell['status']
                else:
                    cell_id = cell[0]
                    album = cell[1]
                    sheet = cell[2]
                    row = cell[3]
                    cell_num = cell[4]
                    current_status = cell[5] if len(cell) > 5 else 'empty'
                
                # Формируем временный идентификатор
                temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell_num}"
                
                # Определяем новый статус
                new_status = 'damaged' if current_status == 'damaged' else 'empty'
                
                # Обновляем ячейку
                cursor.execute('''
                    UPDATE coin_locations
                    SET coin_identifier = ?,
                        supply_id = NULL,
                        coin_description = NULL,
                        coins_count = NULL,
                        status = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (temp_identifier, new_status, cell_id))
            
            conn.commit()
        
        conn.close()
        conn = None  # Сбрасываем переменную
        
        # Читаем Excel файл (нужно перемотать файл, так как он уже был прочитан)
        file.seek(0)
        try:
            df = pd.read_excel(file)
        except Exception as e:
            return jsonify({'success': False, 'error': f'Ошибка чтения Excel файла: {str(e)}'}), 400
        
        # Проверяем, что файл содержит данные
        if len(df.columns) == 0 or len(df) == 0:
            return jsonify({'success': False, 'error': 'Файл пуст или не содержит данных'}), 400
        
        # Определяем колонки по названиям (на случай если порядок изменится)
        # Колонки: A=Страна, B=Номинал, C=Год, D=Var., E=Наименование/Инфо, F=Состояние, 
        # G=Цена (исключаем), H=Количество, I=Номер/Каталожный номер, J=Валюта (исключаем),
        # K=Координаты, L=Резерв (исключаем), M=Добавлено (исключаем)
        
        # Ищем колонки по названиям или используем индексы
        col_names = [str(col).strip() for col in df.columns]
        
        # Пытаемся найти колонки по названиям
        col_country = None  # A - Страна
        col_nominal = None  # B - Номинал
        col_year = None  # C - Год
        col_var = None  # D - Var.
        col_info = None  # E - Наименование/Инфо
        col_condition = None  # F - Состояние
        col_catalog = None  # I - Номер/Каталожный номер
        col_coordinates = None  # K - Координаты
        
        for idx, name in enumerate(col_names):
            if 'страна' in name.lower() or idx == 0:
                col_country = idx
            elif 'номинал' in name.lower() or idx == 1:
                col_nominal = idx
            elif 'год' in name.lower() or idx == 2:
                col_year = idx
            elif 'var' in name.lower() or idx == 3:
                col_var = idx
            elif 'наименование' in name.lower() or 'инфо' in name.lower() or idx == 4:
                col_info = idx
            elif 'состояние' in name.lower() or idx == 5:
                col_condition = idx
            elif 'номер' in name.lower() or idx == 8:
                col_catalog = idx
            elif idx == 10:  # Колонка K - координаты
                col_coordinates = idx
        
        # Если не нашли по названиям, используем индексы по умолчанию
        if col_country is None:
            col_country = 0
        if col_nominal is None:
            col_nominal = 1
        if col_year is None:
            col_year = 2
        if col_var is None:
            col_var = 3
        if col_info is None:
            col_info = 4
        if col_condition is None:
            col_condition = 5
        if col_catalog is None:
            col_catalog = 8
        if col_coordinates is None:
            col_coordinates = 10
        
        # Открываем новое соединение для работы с данными (после очистки)
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем список всех поставок для проверки
        cursor.execute('SELECT supply_number FROM supplies')
        supplies_list = [row[0] if hasattr(row, 'keys') else row[0] for row in cursor.fetchall()]
        
        # Получаем список всех форматов листов
        cursor.execute('SELECT id, format_name, rows_count, cells_per_row, total_cells FROM sheet_formats')
        formats = cursor.fetchall()
        formats_list = []
        for fmt in formats:
            if hasattr(fmt, 'keys'):
                formats_list.append({
                    'id': fmt['id'],
                    'name': fmt['format_name'],
                    'rows': fmt['rows_count'],
                    'cells_per_row': fmt['cells_per_row'],
                    'total': fmt['total_cells']
                })
            else:
                formats_list.append({
                    'id': fmt[0],
                    'name': fmt[1],
                    'rows': fmt[2],
                    'cells_per_row': fmt[3],
                    'total': fmt[4]
                })
        
        conn.close()
        
        # Парсим файл
        parsed_coins = []
        skipped_supply_only = []  # Только поставка без альбома
        skipped_invalid_format = []  # Некорректный формат
        skipped_damaged = []  # Поврежденные ячейки
        skipped_missing_supply = []  # Поставка не найдена
        skipped_no_description = []  # Нет описания (пустые поля)
        skipped_no_coordinates = []  # Нет координат
        questions = []  # Вопросы для модальных окон
        
        import json as json_lib
        
        # Обрабатываем каждую строку файла
        for row_idx, (_, row) in enumerate(df.iterrows(), start=1):
            # Извлекаем описания монеты
            country = str(row.iloc[col_country]).strip() if col_country < len(row) and not pd.isna(row.iloc[col_country]) else ''
            nominal = str(row.iloc[col_nominal]).strip() if col_nominal < len(row) and not pd.isna(row.iloc[col_nominal]) else ''
            year = str(row.iloc[col_year]).strip() if col_year < len(row) and not pd.isna(row.iloc[col_year]) else ''
            var = str(row.iloc[col_var]).strip() if col_var < len(row) and not pd.isna(row.iloc[col_var]) else ''
            info = str(row.iloc[col_info]).strip() if col_info < len(row) and not pd.isna(row.iloc[col_info]) else ''
            condition = str(row.iloc[col_condition]).strip() if col_condition < len(row) and not pd.isna(row.iloc[col_condition]) else ''
            catalog = str(row.iloc[col_catalog]).strip() if col_catalog < len(row) and not pd.isna(row.iloc[col_catalog]) else ''
            
            # Извлекаем координаты из колонки K (нужно сделать это раньше, чтобы использовать для пустых ячеек)
            coordinates_str = ''
            if col_coordinates < len(row) and not pd.isna(row.iloc[col_coordinates]):
                coordinates_str = str(row.iloc[col_coordinates]).strip()
            
            # Проверяем, есть ли описание (хотя бы страна, номинал, год)
            # Если описания нет, но есть координаты - это пустая ячейка в файле
            if not country and not nominal and not year:
                if coordinates_str:
                    # Есть координаты, но нет описания - это пустая ячейка
                    # Обрабатываем её отдельно
                    coordinates_list = coordinates_str.split()
                    for coin_str in coordinates_list:
                        coin_str = coin_str.strip()
                        if not coin_str:
                            continue
                        
                        # Определяем формат координат
                        if '*' not in coin_str:
                            continue
                        
                        parts = coin_str.split('*')
                        if len(parts) != 2:
                            continue
                        
                        supply_str = parts[0].strip()
                        location_str = parts[1].strip()
                        
                        # Проверяем, существует ли поставка
                        if supply_str not in supplies_list:
                            continue
                        
                        # Определяем тип: только поставка, контейнер, альбом 6, другие альбомы
                        if location_str.endswith('*') or location_str == '*':
                            continue
                        
                        if 'box' in location_str.lower():
                            continue
                        
                        # Убираем плюс в конце, если есть
                        location_clean = location_str.rstrip('+').strip()
                        
                        # Все альбомы, включая альбом 6, используют формат 5 цифр (альбом(1) + лист(2) + ряд(1) + ячейка(1))
                        if len(location_clean) == 5 and location_clean.isdigit():
                            album = int(location_clean[0])
                            sheet = int(location_clean[1:3])
                            row_digit = int(location_clean[3])
                            cell = int(location_clean[4])
                            
                            if row_digit == 0:
                                row = 10
                            else:
                                row = row_digit
                            
                            parsed_coins.append({
                                'type': 'album',
                                'supply': supply_str,
                                'album': album,
                                'sheet': sheet,
                                'row': row,
                                'cell': cell,
                                'description': None,  # Пустое описание - ячейка должна быть пустой
                                'is_empty': True,  # Флаг пустой ячейки
                                'excel_row': row_idx,
                                'original': coin_str
                            })
                else:
                    # Нет координат и нет описания - пропускаем
                    skipped_no_description.append({
                        'row': row_idx,
                        'coordinates': '',
                        'reason': 'Нет описания (пустые поля: страна, номинал, год) и нет координат'
                    })
                continue
            
            # Формируем JSON с описанием
            coin_description_json = {
                'страна': country if country else None,
                'номинал': nominal if nominal else None,
                'год': year if year else None,
                'var': var if var else None,
                'инфо': info if info else None,
                'состояние': condition if condition else None,
                'каталожный_номер': catalog if catalog else None
            }
            
            # Удаляем None значения для чистоты JSON
            coin_description_json = {k: v for k, v in coin_description_json.items() if v is not None}
            
            # Координаты уже извлечены выше
            if not coordinates_str:
                skipped_no_coordinates.append({
                    'row': row_idx,
                    'description': coin_description_json,
                    'reason': 'Нет координат'
                })
                continue
            
            # Разбиваем координаты по пробелам (может быть несколько монет в одной строке)
            coordinates_list = coordinates_str.split()
            
            for coin_str in coordinates_list:
                coin_str = coin_str.strip()
                if not coin_str:
                    continue
                
                # Определяем формат
                if '*' not in coin_str:
                    # Некорректный формат
                    skipped_invalid_format.append({
                        'row': row_idx,
                        'value': coin_str,
                        'reason': 'Нет символа *'
                    })
                    continue
                
                parts = coin_str.split('*')
                if len(parts) != 2:
                    skipped_invalid_format.append({
                        'row': row_idx,
                        'value': coin_str,
                        'reason': 'Некорректный формат (несколько *)'
                    })
                    continue
                
                supply_str = parts[0].strip()
                location_str = parts[1].strip()
                
                # Проверяем, существует ли поставка
                if supply_str not in supplies_list:
                    skipped_missing_supply.append({
                        'row': row_idx,
                        'value': coin_str,
                        'supply': supply_str
                    })
                    continue
                
                # Определяем тип: только поставка, контейнер, альбом 6, другие альбомы
                if location_str.endswith('*') or location_str == '*':
                    # Только поставка (440*)
                    skipped_supply_only.append({
                        'row': row_idx,
                        'value': coin_str,
                        'supply': supply_str
                    })
                    continue
                
                if 'box' in location_str.lower():
                    # Контейнер (423*box)
                    container_name = location_str.lower().replace('box', '').strip() or 'box'
                    parsed_coins.append({
                        'type': 'container',
                        'supply': supply_str,
                        'container_name': container_name,
                        'description': json_lib.dumps(coin_description_json, ensure_ascii=False),
                        'row': row_idx,
                        'original': coin_str
                    })
                    continue
                
                # Убираем плюс в конце, если есть (для альбома 6)
                location_clean = location_str.rstrip('+').strip()
                
                # Все альбомы, включая альбом 6, используют формат 5 цифр (альбом(1) + лист(2) + ряд(1) + ячейка(1))
                if len(location_clean) == 5 and location_clean.isdigit():
                    album = int(location_clean[0])
                    sheet = int(location_clean[1:3])
                    row_digit = int(location_clean[3])
                    cell = int(location_clean[4])
                    
                    # Если 4-я цифра = 0, то это ряд 10, иначе это обычный ряд (1-9)
                    # Это работает для всех альбомов, где есть 10 рядов
                    if row_digit == 0:
                        row = 10
                    else:
                        row = row_digit
                    
                    coin_entry = {
                        'type': 'album',
                        'supply': supply_str,
                        'album': album,
                        'sheet': sheet,
                        'row': row,
                        'cell': cell,
                        'description': json_lib.dumps(coin_description_json, ensure_ascii=False),
                        'excel_row': row_idx,
                        'original': coin_str
                    }
                    parsed_coins.append(coin_entry)
                    
                    # Логируем для отладки
                    if row_idx <= 20:  # Логируем только первые 20 строк, чтобы не засорять консоль
                        print(f"DEBUG ИМПОРТ: Строка {row_idx}: {country} {nominal} {year} -> координаты {coin_str}")
                else:
                    # Некорректный формат
                    skipped_invalid_format.append({
                        'row': row_idx,
                        'value': coin_str,
                        'reason': f'Некорректная длина или формат: {location_clean}'
                    })
        
        # Возвращаем результат для обработки на фронтенде
        return jsonify({
            'success': True,
            'parsed_coins': parsed_coins,
            'skipped_supply_only': skipped_supply_only,
            'skipped_invalid_format': skipped_invalid_format,
            'skipped_missing_supply': skipped_missing_supply,
            'skipped_no_description': skipped_no_description,
            'skipped_no_coordinates': skipped_no_coordinates,
            'formats': formats_list,
            'total_rows': len(df),
            'total_parsed': len(parsed_coins)
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка импорта монет: {e}")
        print(traceback.format_exc())
        if conn:
            conn.rollback()
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        if conn:
            conn.close()

@app.route('/api/inventory/process-coin', methods=['POST'])
def api_process_coin():
    """Обработать одну монету с проверками и возвратом вопросов для модальных окон"""
    try:
        data = request.get_json()
        coin_data = data.get('coin')
        action = data.get('action')  # 'check' - только проверить, 'apply' - применить действие
        
        if not coin_data:
            return jsonify({'success': False, 'error': 'Не указаны данные монеты'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, это первый импорт или нет
        # Если занятых ячеек нет - это первый импорт (перезаписываем все)
        # Если есть занятые ячейки - это последующий импорт (проверяем конфликты)
        cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE status = "occupied"')
        occupied_count = cursor.fetchone()[0]
        is_first_import = (occupied_count == 0)
        
        # Получаем supply_id
        supply_number = coin_data.get('supply')
        cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_number,))
        supply_row = cursor.fetchone()
        if not supply_row:
            conn.close()
            return jsonify({'success': False, 'error': f'Поставка {supply_number} не найдена'}), 404
        
        supply_id = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
        
        coin_type = coin_data.get('type')
        is_empty_in_file = coin_data.get('is_empty', False)  # Флаг пустой ячейки в файле
        question = None
        can_apply = False
        
        # Альбом 6 теперь работает как обычные альбомы (тип 2), но с проверкой одинаковости монет в ряду
        if coin_type == 'album6':
            # Старая логика для album6 - перенаправляем на обработку как album
            # Преобразуем album6 в album с указанием cell
            coin_data['type'] = 'album'
            coin_data['cell'] = coin_data.get('cell', 1)  # По умолчанию ячейка 1
            coin_type = 'album'
        
        if coin_type == 'album':
            # Другие альбомы
            album = coin_data.get('album')
            sheet = coin_data.get('sheet')
            row = coin_data.get('row')
            cell = coin_data.get('cell')
            
            # Проверяем, существует ли ячейка
            cursor.execute('''
                SELECT id, status, coin_identifier, supply_id, coin_description
                FROM coin_locations
                WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
                LIMIT 1
            ''', (album, sheet, row, cell))
            cell_data = cursor.fetchone()
            
            if not cell_data:
                # Ячейка не существует - нужно создать лист
                # Для альбомов 1-6 автоматически используем соответствующий формат
                if album in [1, 2, 3, 4, 5, 6]:
                    # Автоматически создаем лист с правильным format_id
                    can_apply = True
                else:
                    # Для остальных альбомов спрашиваем
                    question = {
                        'type': 'sheet_missing',
                        'message': f'Лист {sheet} в альбоме {album} не существует. Выберите формат листа для создания.',
                        'album': album,
                        'sheet': sheet,
                        'formats': data.get('formats', [])
                    }
            else:
                # Ячейка существует
                if hasattr(cell_data, 'keys'):
                    cell_id = cell_data['id']
                    status = cell_data['status']
                    existing_coin_id = cell_data['coin_identifier']
                    existing_supply_id = cell_data['supply_id']
                    existing_description = cell_data.get('coin_description', '') if hasattr(cell_data, 'get') else (cell_data[4] if len(cell_data) > 4 else '')
                else:
                    cell_id = cell_data[0]
                    status = cell_data[1]
                    existing_coin_id = cell_data[2]
                    existing_supply_id = cell_data[3]
                    existing_description = cell_data[4] if len(cell_data) > 4 else ''
                
                if status == 'damaged':
                    # Ячейка повреждена
                    question = None
                    can_apply = False
                    conn.close()
                    return jsonify({
                        'success': False,
                        'skipped': True,
                        'reason': 'damaged',
                        'message': f'Ячейка {album}{sheet:02d}{row}{cell} повреждена'
                    })
                
                if existing_coin_id and existing_coin_id.startswith('EMPTY_'):
                    # Ячейка пустая
                    if is_empty_in_file:
                        # В файле тоже пусто - всё ок, пропускаем
                        question = None
                        can_apply = False
                        conn.close()
                        return jsonify({
                            'success': False,
                            'skipped': True,
                            'reason': 'empty_in_file_and_db',
                            'message': f'Ячейка {album}{sheet:02d}{row}{cell} пустая в файле и в базе. Пропущено.'
                        })
                    else:
                        # В файле есть монета, у нас пусто - записываем новое значение
                        can_apply = True
                else:
                    # Ячейка занята
                    if is_empty_in_file:
                        # В файле ячейка пустая, а у нас была занята - проверяем, была ли продана
                        if is_first_import:
                            # При первом импорте просто очищаем
                            can_apply = True
                        else:
                            # При последующих импортах проверяем, была ли монета продана
                            if existing_supply_id and existing_description:
                                was_sold = check_if_coin_was_sold(existing_supply_id, existing_description, conn)
                                if was_sold:
                                    # Монета была продана - всё ок, очищаем ячейку
                                    can_apply = True
                                else:
                                    # Монета не была продана - спрашиваем что делать
                                    existing_supply = None
                                    if existing_supply_id:
                                        cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (existing_supply_id,))
                                        supply_row = cursor.fetchone()
                                        if supply_row:
                                            existing_supply = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
                                    
                                    question = {
                                        'type': 'album_empty_in_file_occupied_in_db',
                                        'message': f'В ячейке {album}{sheet:02d}{row}{cell} была монета из поставки {existing_supply or "неизвестной"}, но в файле ячейка пустая. Монета не была продана. Что делать?',
                                        'album': album,
                                        'sheet': sheet,
                                        'row': row,
                                        'cell': cell,
                                        'existing_supply': existing_supply,
                                        'existing_description': existing_description,
                                        'cell_id': cell_id
                                    }
                            else:
                                # Нет данных о поставке или описании - просто очищаем
                                can_apply = True
                    elif is_first_import:
                        # При первом импорте просто перезаписываем без вопросов
                        can_apply = True
                    else:
                        # При последующих импортах проверяем конфликты
                        new_description = coin_data.get('description', '')
                        
                        # Сравниваем описания (JSON)
                        import json as json_lib
                        descriptions_match = False
                        if existing_description and new_description:
                            try:
                                existing_desc_json = json_lib.loads(existing_description) if existing_description else {}
                                new_desc_json = json_lib.loads(new_description) if new_description else {}
                                # Сравниваем весь JSON целиком
                                descriptions_match = (existing_desc_json == new_desc_json)
                            except:
                                # Если не JSON, сравниваем как строки
                                descriptions_match = (existing_description == new_description)
                        elif not existing_description and not new_description:
                            descriptions_match = True
                        
                        if existing_supply_id == supply_id and descriptions_match:
                            # Та же поставка и то же описание - пропускаем без вопросов
                            question = None
                            can_apply = False
                            conn.close()
                            return jsonify({
                                'success': False,
                                'skipped': True,
                                'reason': 'same_supply_same_description',
                                'message': f'В ячейке {album}{sheet:02d}{row}{cell} уже есть монета из поставки {supply_number} с таким же описанием. Пропущено.'
                            })
                        else:
                            # Разная поставка или разное описание - показываем модальное окно
                            existing_supply = None
                            if existing_supply_id:
                                cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (existing_supply_id,))
                                supply_row = cursor.fetchone()
                                if supply_row:
                                    existing_supply = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
                            
                            question = {
                                'type': 'album_description_conflict',
                                'message': f'В ячейке {album}{sheet:02d}{row}{cell} уже есть монета из поставки {existing_supply or "неизвестной"}. Описание отличается. Что делать?',
                                'album': album,
                                'sheet': sheet,
                                'row': row,
                                'cell': cell,
                                'supply': supply_number,
                                'existing_supply': existing_supply,
                                'existing_description': existing_description,
                                'new_description': new_description,
                                'cell_id': cell_id
                            }
        
        elif coin_type == 'container':
            # Контейнер
            container_name = coin_data.get('container_name', 'box')
            
            # Ищем контейнер
            cursor.execute('SELECT id FROM containers WHERE name = ?', (container_name,))
            container_row = cursor.fetchone()
            
            if not container_row:
                # Контейнер не существует - нужно создать
                if action == 'apply':
                    cursor.execute('''
                        INSERT INTO containers (name, description, created_at, updated_at)
                        VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ''', (container_name, f'Контейнер {container_name}'))
                    container_id = cursor.lastrowid
                    conn.commit()
                    can_apply = True
                else:
                    question = {
                        'type': 'container_missing',
                        'message': f'Контейнер "{container_name}" не существует. Создать?',
                        'container_name': container_name
                    }
            else:
                container_id = container_row[0] if hasattr(container_row, 'keys') else container_row[0]
                can_apply = True
        
        conn.close()
        
        return jsonify({
            'success': True,
            'question': question,
            'can_apply': can_apply
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка обработки монеты: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/inventory/apply-coin', methods=['POST'])
def api_apply_coin():
    """Применить действие для монеты (добавить в ячейку/ряд/контейнер)"""
    try:
        data = request.get_json()
        coin_data = data.get('coin')
        action_data = data.get('action_data')  # Дополнительные данные действия (format_id, coins_count, etc.)
        
        if not coin_data:
            return jsonify({'success': False, 'error': 'Не указаны данные монеты'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем supply_id
        supply_number = coin_data.get('supply')
        cursor.execute('SELECT ROWID FROM supplies WHERE supply_number = ?', (supply_number,))
        supply_row = cursor.fetchone()
        if not supply_row:
            conn.close()
            return jsonify({'success': False, 'error': f'Поставка {supply_number} не найдена'}), 404
        
        supply_id = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
        coin_type = coin_data.get('type')
        is_empty = coin_data.get('is_empty', False)
        action_data_action = action_data.get('action') if action_data else None
        
        # Альбом 6 теперь работает как обычные альбомы (тип 2)
        if coin_type == 'album6':
            # Преобразуем album6 в album
            coin_data['type'] = 'album'
            coin_data['cell'] = coin_data.get('cell', 1)
            coin_type = 'album'
        
        # Если нужно очистить ячейку (action='clear' или is_empty=True)
        if action_data_action == 'clear' or is_empty:
            if coin_type == 'album':
                album = coin_data.get('album')
                sheet = coin_data.get('sheet')
                row = coin_data.get('row')
                cell = coin_data.get('cell')
                temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell}"
                
                cursor.execute('''
                    UPDATE coin_locations
                    SET coin_identifier = ?,
                        supply_id = NULL,
                        coin_description = NULL,
                        status = 'empty',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
                ''', (temp_identifier, album, sheet, row, cell))
                
                conn.commit()
                conn.close()
                return jsonify({'success': True, 'message': 'Ячейка очищена'})
        
        if coin_type == 'album':
            # Другие альбомы
            album = coin_data.get('album')
            sheet = coin_data.get('sheet')
            row = coin_data.get('row')
            cell = coin_data.get('cell')
            
            print(f"[api_apply_coin] Обработка альбома: album={album}, sheet={sheet}, row={row}, cell={cell}")
            
            # Проверяем, существует ли ячейка
            cursor.execute('''
                SELECT id FROM coin_locations
                WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
                LIMIT 1
            ''', (album, sheet, row, cell))
            cell_data = cursor.fetchone()
            
            if not cell_data:
                # Нужно создать лист или заменить существующий
                format_id = action_data.get('format_id')
                print(f"[api_apply_coin] Ячейка не найдена, создаем/заменяем лист с format_id={format_id}")
                if not format_id:
                    conn.close()
                    return jsonify({'success': False, 'error': 'Не указан format_id для создания листа'}), 400
                
                # Проверяем, существует ли уже лист (может быть с другим форматом)
                cursor.execute('''
                    SELECT COUNT(*) FROM coin_locations
                    WHERE album_number = ? AND sheet_number = ?
                ''', (album, sheet))
                existing_cells_count = cursor.fetchone()[0]
                
                # Если лист существует, удаляем его (заменяем на новый формат)
                if existing_cells_count > 0:
                    print(f"[api_apply_coin] Лист уже существует, удаляем старый лист для замены формата")
                    # Удаляем результаты инвентаризации для этого листа
                    cursor.execute('''
                        SELECT id FROM coin_locations
                        WHERE album_number = ? AND sheet_number = ?
                    ''', (album, sheet))
                    cell_ids = [row[0] if hasattr(row, 'keys') else row[0] for row in cursor.fetchall()]
                    if cell_ids:
                        placeholders = ','.join(['?'] * len(cell_ids))
                        cursor.execute(f'''
                            DELETE FROM inventory_results
                            WHERE coin_location_id IN ({placeholders})
                        ''', cell_ids)
                    # Удаляем все ячейки листа
                    cursor.execute('''
                        DELETE FROM coin_locations
                        WHERE album_number = ? AND sheet_number = ?
                    ''', (album, sheet))
                    conn.commit()
                
                # Получаем формат
                cursor.execute('''
                    SELECT rows_count, cells_per_row
                    FROM sheet_formats
                    WHERE id = ?
                ''', (format_id,))
                format_row = cursor.fetchone()
                if not format_row:
                    conn.close()
                    return jsonify({'success': False, 'error': f'Формат листа {format_id} не найден'}), 404
                
                rows_count = format_row[0] if hasattr(format_row, 'keys') else format_row[0]
                cells_per_row = format_row[1] if hasattr(format_row, 'keys') else format_row[1]
                
                # Создаем ячейки листа
                for r in range(1, rows_count + 1):
                    for c in range(1, cells_per_row + 1):
                        temp_identifier = f"EMPTY_{album}_{sheet:02d}_{r}_{c}"
                        cursor.execute('''
                            INSERT INTO coin_locations 
                            (coin_identifier, album_number, sheet_number, row_number, cell_number, status)
                            VALUES (?, ?, ?, ?, ?, 'empty')
                        ''', (temp_identifier, album, sheet, r, c))
                
                conn.commit()
                print(f"[api_apply_coin] Лист создан/заменен: {rows_count} рядов × {cells_per_row} ячеек")
                
                # Проверяем, что запрашиваемая ячейка находится в пределах созданного листа
                if row > rows_count or cell > cells_per_row:
                    conn.close()
                    return jsonify({
                        'success': False,
                        'needs_format_selection': True,
                        'error': f'Ячейка {album}{sheet:02d}{row}{cell} находится вне диапазона листа (формат: {rows_count} рядов × {cells_per_row} ячеек). Запрошен ряд {row}, но в листе только {rows_count} рядов.',
                        'album': album,
                        'sheet': sheet,
                        'requested_row': row,
                        'requested_cell': cell,
                        'current_format': {
                            'rows': rows_count,
                            'cells_per_row': cells_per_row
                        }
                    }), 400
            
            # Получаем ID ячейки
            cursor.execute('''
                SELECT id FROM coin_locations
                WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
                LIMIT 1
            ''', (album, sheet, row, cell))
            cell_data = cursor.fetchone()
            if not cell_data:
                conn.close()
                print(f"[api_apply_coin] ОШИБКА: Ячейка {album}{sheet:02d}{row}{cell} не найдена после создания листа")
                return jsonify({
                    'success': False, 
                    'error': f'Ячейка {album}{sheet:02d}{row}{cell} не найдена после создания листа. Проверьте координаты.'
                }), 404
            
            print(f"[api_apply_coin] Ячейка найдена: id={cell_data[0] if hasattr(cell_data, 'keys') else cell_data[0]}")
            
            cell_id = cell_data[0] if hasattr(cell_data, 'keys') else cell_data[0]
            
            # Получаем описание из coin_data или action_data
            coin_description = coin_data.get('description', '') or action_data.get('coin_description', '')
            
            # Для альбома 6 проверяем, что в ряду все монеты одинаковые
            if album == 6:
                # Проверяем, есть ли уже монеты в этом ряду
                cursor.execute('''
                    SELECT coin_description, supply_id
                    FROM coin_locations
                    WHERE album_number = ? AND sheet_number = ? AND row_number = ? 
                      AND status = 'occupied' AND id != ?
                    LIMIT 1
                ''', (album, sheet, row, cell_id))
                existing_coin_in_row = cursor.fetchone()
                
                if existing_coin_in_row:
                    # В ряду уже есть монеты - проверяем, что они совпадают с добавляемой
                    existing_row_description = existing_coin_in_row[0] if hasattr(existing_coin_in_row, 'keys') else existing_coin_in_row[0]
                    existing_row_supply_id = existing_coin_in_row[1] if hasattr(existing_coin_in_row, 'keys') else existing_coin_in_row[1]
                    
                    # Сравниваем описания
                    import json as json_lib
                    descriptions_match = False
                    if existing_row_description and coin_description:
                        try:
                            existing_desc_json = json_lib.loads(existing_row_description) if existing_row_description else {}
                            new_desc_json = json_lib.loads(coin_description) if coin_description else {}
                            descriptions_match = (existing_desc_json == new_desc_json)
                        except:
                            descriptions_match = (existing_row_description == coin_description)
                    
                    if not descriptions_match:
                        conn.close()
                        return jsonify({
                            'success': False,
                            'error': 'В альбоме 6 в каждом ряду могут быть монеты только одного типа. В этом ряду уже есть другая монета.'
                        }), 400
                    
                    if existing_row_supply_id != supply_id:
                        conn.close()
                        return jsonify({
                            'success': False,
                            'error': 'В альбоме 6 в каждом ряду могут быть монеты только из одной поставки.'
                        }), 400
            
            # Формируем идентификатор (5 цифр для всех альбомов, включая альбом 6)
            code = f"{album}{sheet:02d}{row}{cell}"
            coin_identifier = f"{supply_number}*{code}"
            
            # Обновляем ячейку
            cursor.execute('''
                UPDATE coin_locations
                SET coin_identifier = ?,
                    supply_id = ?,
                    coin_description = ?,
                    status = 'occupied',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (coin_identifier, supply_id, coin_description, cell_id))
            
        elif coin_type == 'container':
            # Контейнер
            container_name = coin_data.get('container_name', 'box')
            
            # Ищем или создаем контейнер
            cursor.execute('SELECT id FROM containers WHERE name = ?', (container_name,))
            container_row = cursor.fetchone()
            
            if not container_row:
                cursor.execute('''
                    INSERT INTO containers (name, description, created_at, updated_at)
                    VALUES (?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                ''', (container_name, f'Контейнер {container_name}'))
                container_id = cursor.lastrowid
                conn.commit()
            else:
                container_id = container_row[0] if hasattr(container_row, 'keys') else container_row[0]
            
            # Получаем описание из coin_data или action_data
            coin_description = coin_data.get('description', '') or action_data.get('coin_description', '')
            
            # Добавляем монету в контейнер
            coin_identifier = f"{supply_number}*container_{container_id}"
            cursor.execute('''
                INSERT INTO coin_locations 
                (coin_identifier, container_id, supply_id, coin_description, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'occupied', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            ''', (coin_identifier, container_id, supply_id, coin_description))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Монета успешно добавлена'
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка применения монеты: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.rollback()
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

def check_if_coin_was_sold(supply_id, coin_description, conn=None):
    """
    Проверить, была ли монета продана (есть ли в заказах с tracking_number или статусом "Получен")
    Возвращает True если монета была продана, False если нет
    """
    should_close = False
    if conn is None:
        conn = get_db_connection()
        should_close = True
    
    try:
        cursor = conn.cursor()
        
        # Проверяем, есть ли монета в заказах с tracking_number или статусом "Получен"
        cursor.execute('''
            SELECT COUNT(*) 
            FROM order_items oi
            LEFT JOIN orders o ON oi.order_id = o.id
            WHERE oi.supply_id = ? 
              AND oi.coin_description = ?
              AND (
                  (o.tracking_number IS NOT NULL AND o.tracking_number != '')
                  OR o.status = 'Получен'
              )
        ''', (supply_id, coin_description))
        
        result = cursor.fetchone()
        count = result[0] if result else 0
        
        return count > 0
        
    except Exception as e:
        print(f"Ошибка проверки продажи монеты: {e}")
        return False
    finally:
        if should_close and conn:
            conn.close()

def remove_coins_from_sheets_for_order(order_id, conn=None):
    """
    Удалить монеты из листов для заказа
    Вызывается когда:
    1. Добавляется tracking_number (если его не было)
    2. Статус меняется с "Встреча" на "Получен"
    """
    should_close = False
    if conn is None:
        conn = get_db_connection()
        should_close = True
    
    try:
        cursor = conn.cursor()
        
        # Получаем все позиции заказа
        cursor.execute('''
            SELECT supply_id, coin_description, quantity
            FROM order_items
            WHERE order_id = ?
        ''', (order_id,))
        order_items = cursor.fetchall()
        
        if not order_items:
            print(f"DEBUG: Заказ {order_id} не содержит позиций, нечего удалять")
            return
        
        removed_count = 0
        
        for item in order_items:
            if hasattr(item, 'keys'):
                supply_id = item['supply_id']
                coin_description = item['coin_description']
                quantity = item['quantity']
            else:
                supply_id = item[0]
                coin_description = item[1]
                quantity = item[2]
            
            if not supply_id or not coin_description:
                continue
            
            # Ищем монеты в coin_locations по supply_id и coin_description
            # Все альбомы, включая альбом 6, работают одинаково - удаляем по одной монете за раз
            remaining_quantity = quantity
            
            cursor.execute('''
                SELECT id, album_number, sheet_number, row_number, cell_number
                FROM coin_locations
                WHERE supply_id = ? 
                  AND coin_description = ?
                  AND status = 'occupied'
                ORDER BY album_number, sheet_number, row_number, cell_number
                LIMIT ?
            ''', (supply_id, coin_description, remaining_quantity))
            cells = cursor.fetchall()
            
            for cell in cells:
                if remaining_quantity <= 0:
                    break
                
                if hasattr(cell, 'keys'):
                    cell_id = cell['id']
                    album = cell['album_number']
                    sheet = cell['sheet_number']
                    row = cell['row_number']
                    cell_num = cell['cell_number']
                else:
                    cell_id = cell[0]
                    album = cell[1]
                    sheet = cell[2]
                    row = cell[3]
                    cell_num = cell[4]
                
                temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell_num}"
                
                cursor.execute('''
                    UPDATE coin_locations
                    SET coin_identifier = ?,
                        supply_id = NULL,
                        coin_description = NULL,
                        status = 'empty',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (temp_identifier, cell_id))
                
                remaining_quantity -= 1
                removed_count += 1
        
        print(f"DEBUG: Заказ {order_id}: удалено {removed_count} монет из листов")
        
    except Exception as e:
        import traceback
        print(f"Ошибка удаления монет из листов для заказа {order_id}: {e}")
        print(traceback.format_exc())
    finally:
        if should_close and conn:
            conn.close()

@app.route('/api/orders/<int:order_id>/assembly', methods=['GET'])
def api_get_order_assembly_data(order_id):
    """Получить данные для сборки заказа (монеты с координатами из Excel файла)"""
    try:
        import pandas as pd
        import json as json_lib
        import os
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем последний загруженный Excel файл для заказа
        cursor.execute('''
            SELECT id, file_path, original_filename
            FROM order_files
            WHERE order_id = ?
            ORDER BY uploaded_at DESC
            LIMIT 1
        ''', (order_id,))
        
        file_info = cursor.fetchone()
        
        if not file_info:
            conn.close()
            return jsonify({
                'success': False,
                'error': 'Для заказа не загружен Excel файл'
            }), 404
        
        file_id = file_info[0] if hasattr(file_info, 'keys') else file_info[0]
        file_path = file_info[1] if hasattr(file_info, 'keys') else file_info[1]
        original_filename = file_info[2] if hasattr(file_info, 'keys') else file_info[2]
        
        if not os.path.exists(file_path):
            conn.close()
            return jsonify({
                'success': False,
                'error': f'Файл {original_filename} не найден на сервере'
            }), 404
        
        # Читаем Excel файл
        try:
            df = pd.read_excel(file_path)
        except Exception as e:
            conn.close()
            return jsonify({
                'success': False,
                'error': f'Ошибка чтения Excel файла: {str(e)}'
            }), 400
        
        # Проверяем наличие необходимых колонок
        required_cols = ['Цена, RUB', 'Qty.']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            conn.close()
            return jsonify({
                'success': False,
                'error': f'Отсутствуют колонки в файле: {", ".join(missing_cols)}'
            }), 400
        
        # Ищем колонки с описанием монеты
        # Ожидаемые колонки: Страна, Номинал, Год, Var., Инфо, Состояние, Каталожный номер
        country_col = None
        nominal_col = None
        year_col = None
        var_col = None
        info_col = None
        condition_col = None
        catalog_col = None
        
        # Ищем колонки по возможным названиям
        possible_names = {
            'country': ['Страна', 'Country', 'Страна монеты'],
            'nominal': ['Номинал', 'Nominal', 'Номинал монеты'],
            'year': ['Год', 'Year', 'Год выпуска'],
            'var': ['Var.', 'Variety', 'Разновидность'],
            'info': ['Инфо', 'Info', 'Наименование', 'Название'],
            'condition': ['Состояние', 'Condition', 'Сохранность'],
            'catalog': ['Каталожный номер', 'Catalog', 'Catalog Number', 'KM#']
        }
        
        for col in df.columns:
            col_lower = str(col).lower()
            if not country_col and any(name.lower() in col_lower for name in possible_names['country']):
                country_col = col
            if not nominal_col and any(name.lower() in col_lower for name in possible_names['nominal']):
                nominal_col = col
            if not year_col and any(name.lower() in col_lower for name in possible_names['year']):
                year_col = col
            if not var_col and any(name.lower() in col_lower for name in possible_names['var']):
                var_col = col
            if not info_col and any(name.lower() in col_lower for name in possible_names['info']):
                info_col = col
            if not condition_col and any(name.lower() in col_lower for name in possible_names['condition']):
                condition_col = col
            if not catalog_col and any(name.lower() in col_lower for name in possible_names['catalog']):
                catalog_col = col
        
        if not country_col or not nominal_col or not year_col:
            conn.close()
            return jsonify({
                'success': False,
                'error': 'В файле не найдены обязательные колонки: Страна, Номинал, Год'
            }), 400
        
        assembly_items = []
        
        # Обрабатываем каждую строку Excel файла
        for idx, row in df.iterrows():
            # Извлекаем данные монеты из файла
            country = str(row[country_col]).strip() if country_col and pd.notna(row.get(country_col)) else ''
            nominal = str(row[nominal_col]).strip() if nominal_col and pd.notna(row.get(nominal_col)) else ''
            year = str(row[year_col]).strip() if year_col and pd.notna(row.get(year_col)) else ''
            var = str(row[var_col]).strip() if var_col and pd.notna(row.get(var_col)) else ''
            info = str(row[info_col]).strip() if info_col and pd.notna(row.get(info_col)) else ''
            condition = str(row[condition_col]).strip() if condition_col and pd.notna(row.get(condition_col)) else ''
            catalog = str(row[catalog_col]).strip() if catalog_col and pd.notna(row.get(catalog_col)) else ''
            
            # Отладка: выводим извлеченные данные
            print(f"DEBUG: Строка {idx+2}: country={country}, year={year}, catalog={catalog}, var={var}, condition={condition}")
            
            # Пропускаем пустые строки (обязательны только страна и год)
            if not country or not year:
                print(f"DEBUG: Пропущена строка - нет страны или года: country={country}, year={year}")
                continue
            
            # Получаем цену и количество из файла
            quantity = int(row['Qty.']) if pd.notna(row.get('Qty.')) else 1
            unit_price = float(row['Цена, RUB']) if pd.notna(row.get('Цена, RUB')) else 0.0
            
            # Формируем полное название монеты для отображения
            coin_name_parts = []
            if country: coin_name_parts.append(country)
            if year: coin_name_parts.append(year)
            if nominal: coin_name_parts.append(nominal)
            if var: coin_name_parts.append(f"Var. {var}")
            if info: coin_name_parts.append(info)
            if condition: coin_name_parts.append(f"({condition})")
            
            coin_name = ' '.join(coin_name_parts) if coin_name_parts else f"{country} {year} {nominal}"
            
            # Ищем монеты в базе данных по отдельным полям описания
            # ЛОГИКА ПОИСКА: страна, год, каталожный номер, var, состояние
            # Используем JSON функции SQLite для поиска по полям внутри JSON
            # Ищем сначала в обычных поставках (не комиссионных), затем в комиссионных
            # Приоритет: обычные поставки с наименьшим номером
            
            # Строим условия для поиска по JSON полям
            # Основные поля: страна, год, каталожный номер, var, состояние
            where_conditions = [
                "cl.status = 'occupied'",
                "cl.coin_description IS NOT NULL",
                "json_extract(cl.coin_description, '$.страна') = ?",
                "json_extract(cl.coin_description, '$.год') = ?"
            ]
            where_params = [country, year]
            
            # Каталожный номер - обязательное поле для поиска
            if catalog:
                where_conditions.append("json_extract(cl.coin_description, '$.каталожный_номер') = ?")
                where_params.append(catalog)
            else:
                where_conditions.append("(json_extract(cl.coin_description, '$.каталожный_номер') IS NULL OR json_extract(cl.coin_description, '$.каталожный_номер') = '' OR json_extract(cl.coin_description, '$.каталожный_номер') = 'null')")
            
            # Var - обязательное поле для поиска
            if var:
                where_conditions.append("json_extract(cl.coin_description, '$.var') = ?")
                where_params.append(var)
            else:
                where_conditions.append("(json_extract(cl.coin_description, '$.var') IS NULL OR json_extract(cl.coin_description, '$.var') = '' OR json_extract(cl.coin_description, '$.var') = 'null')")
            
            # Состояние - обязательное поле для поиска
            if condition:
                where_conditions.append("json_extract(cl.coin_description, '$.состояние') = ?")
                where_params.append(condition)
            else:
                where_conditions.append("(json_extract(cl.coin_description, '$.состояние') IS NULL OR json_extract(cl.coin_description, '$.состояние') = '' OR json_extract(cl.coin_description, '$.состояние') = 'null')")
            
            where_params.append(quantity)  # Для LIMIT
            
            query = f'''
                SELECT 
                    cl.id, cl.album_number, cl.sheet_number, cl.row_number, cl.cell_number,
                    cl.supply_id, s.supply_number, s.is_commission
                FROM coin_locations cl
                LEFT JOIN supplies s ON cl.supply_id = s.ROWID
                WHERE {' AND '.join(where_conditions)}
                ORDER BY 
                    s.is_commission ASC,  -- Сначала обычные поставки (0 или NULL)
                    CASE 
                        WHEN s.supply_number GLOB '[0-9]*' THEN CAST(s.supply_number AS INTEGER)
                        ELSE 999999
                    END ASC,  -- Потом по номеру поставки (числовое сравнение, если возможно)
                    s.supply_number ASC,  -- Если не число - по тексту
                    cl.album_number, cl.sheet_number, cl.row_number, cl.cell_number
                LIMIT ?
            '''
            
            # Отладка: выводим SQL запрос и параметры
            print(f"DEBUG: SQL запрос: {query}")
            print(f"DEBUG: Параметры: {where_params}")
            
            # Сначала пробуем точный поиск
            cursor.execute(query, where_params)
            coins = cursor.fetchall()
            
            # Если не найдено, пробуем более гибкий поиск - получаем все монеты и фильтруем в Python
            if not coins:
                print(f"DEBUG: Точный поиск не дал результатов, пробуем гибкий поиск (фильтрация в Python)")
                
                # Сначала проверяем, есть ли вообще монеты с такой страной
                check_query = '''
                    SELECT COUNT(*) 
                    FROM coin_locations cl
                    WHERE cl.status = 'occupied'
                      AND cl.coin_description IS NOT NULL
                      AND json_extract(cl.coin_description, '$.страна') = ?
                '''
                cursor.execute(check_query, [country])
                country_result = cursor.fetchone()
                country_count = country_result[0] if country_result else 0
                print(f"DEBUG: Всего монет с страной '{country}': {country_count}")
                
                # Проверяем, есть ли монеты с таким годом (как строка и как число)
                check_year_str = '''
                    SELECT COUNT(*) 
                    FROM coin_locations cl
                    WHERE cl.status = 'occupied'
                      AND cl.coin_description IS NOT NULL
                      AND json_extract(cl.coin_description, '$.год') = ?
                '''
                cursor.execute(check_year_str, [year])
                year_result = cursor.fetchone()
                year_count_str = year_result[0] if year_result else 0
                
                # Пробуем как число
                try:
                    year_int = int(year)
                    check_year_int = '''
                        SELECT COUNT(*) 
                        FROM coin_locations cl
                        WHERE cl.status = 'occupied'
                          AND cl.coin_description IS NOT NULL
                          AND CAST(json_extract(cl.coin_description, '$.год') AS INTEGER) = ?
                    '''
                    cursor.execute(check_year_int, [year_int])
                    year_int_result = cursor.fetchone()
                    year_count_int = year_int_result[0] if year_int_result else 0
                    print(f"DEBUG: Монет с годом '{year}' (как строка): {year_count_str}, (как число): {year_count_int}")
                except:
                    print(f"DEBUG: Монет с годом '{year}' (как строка): {year_count_str}")
                
                # Получаем все монеты с такой страной и годом (пробуем оба варианта)
                query_flexible = '''
                    SELECT 
                        cl.id, cl.album_number, cl.sheet_number, cl.row_number, cl.cell_number,
                        cl.supply_id, cl.coin_description,
                        s.supply_number, s.is_commission
                    FROM coin_locations cl
                    LEFT JOIN supplies s ON cl.supply_id = s.ROWID
                    WHERE cl.status = 'occupied'
                      AND cl.coin_description IS NOT NULL
                      AND json_extract(cl.coin_description, '$.страна') = ?
                      AND (json_extract(cl.coin_description, '$.год') = ? 
                           OR CAST(json_extract(cl.coin_description, '$.год') AS TEXT) = ?)
                    ORDER BY 
                        s.is_commission ASC,
                        CASE 
                            WHEN s.supply_number GLOB '[0-9]*' THEN CAST(s.supply_number AS INTEGER)
                            ELSE 999999
                        END ASC,
                        s.supply_number ASC,
                        cl.album_number, cl.sheet_number, cl.row_number, cl.cell_number
                    LIMIT 200
                '''
                
                print(f"DEBUG: Гибкий SQL запрос: {query_flexible}")
                print(f"DEBUG: Гибкие параметры: [{country}, {year}, {year}]")
                print(f"DEBUG: Ищем монету: страна={country}, год={year}, catalog={catalog}, var={var}, condition={condition}")
                
                cursor.execute(query_flexible, [country, year, year])
                all_candidates = cursor.fetchall()
                
                print(f"DEBUG: Найдено кандидатов: {len(all_candidates)}")
                
                # Фильтруем в Python по каталожному номеру, var и состоянию
                filtered_coins = []
                for candidate in all_candidates:
                    if hasattr(candidate, 'keys'):
                        coin_desc_text = candidate['coin_description'] if 'coin_description' in candidate.keys() else ''
                    else:
                        coin_desc_text = candidate[6] if len(candidate) > 6 else ''
                    
                    if not coin_desc_text:
                        continue
                    
                    try:
                        coin_desc_data = json_lib.loads(coin_desc_text)
                    except:
                        continue
                    
                    # Проверяем каталожный номер
                    coin_catalog = str(coin_desc_data.get('каталожный_номер', '') or '').strip()
                    if catalog:
                        catalog_normalized = catalog.strip()
                        coin_catalog_normalized = coin_catalog.strip()
                        # Сравниваем без учета регистра и возможных пробелов
                        if coin_catalog_normalized.lower() != catalog_normalized.lower():
                            print(f"DEBUG: Каталожный номер не совпадает: файл='{catalog}', база='{coin_catalog}'")
                            continue
                    else:
                        # Если каталожный номер не указан в файле, ищем только те, где он тоже пустой
                        if coin_catalog:
                            continue
                    
                    # Проверяем var
                    coin_var = str(coin_desc_data.get('var', '') or '').strip()
                    if var:
                        var_normalized = var.strip()
                        coin_var_normalized = coin_var.strip()
                        # Сравниваем без учета регистра
                        if coin_var_normalized.lower() != var_normalized.lower():
                            print(f"DEBUG: Var не совпадает: файл='{var}', база='{coin_var}'")
                            continue
                    else:
                        # Если var не указан в файле, ищем только те, где он тоже пустой
                        if coin_var:
                            continue
                    
                    # Проверяем состояние
                    coin_condition = str(coin_desc_data.get('состояние', '') or '').strip()
                    if condition:
                        condition_normalized = condition.strip()
                        coin_condition_normalized = coin_condition.strip()
                        # Сравниваем без учета регистра
                        if coin_condition_normalized.lower() != condition_normalized.lower():
                            print(f"DEBUG: Состояние не совпадает: файл='{condition}', база='{coin_condition}'")
                            continue
                    else:
                        # Если состояние не указано в файле, ищем только те, где оно тоже пустое
                        if coin_condition:
                            continue
                    
                    print(f"DEBUG: Монета подходит! catalog={coin_catalog}, var={coin_var}, condition={coin_condition}")
                    
                    # Если дошли сюда - монета подходит
                    if hasattr(candidate, 'keys'):
                        filtered_coins.append({
                            'id': candidate['id'],
                            'album_number': candidate['album_number'],
                            'sheet_number': candidate['sheet_number'],
                            'row_number': candidate['row_number'],
                            'cell_number': candidate['cell_number'],
                            'supply_id': candidate['supply_id'],
                            'supply_number': candidate['supply_number'],
                            'is_commission': candidate['is_commission']
                        })
                    else:
                        filtered_coins.append({
                            'id': candidate[0],
                            'album_number': candidate[1],
                            'sheet_number': candidate[2],
                            'row_number': candidate[3],
                            'cell_number': candidate[4],
                            'supply_id': candidate[5],
                            'supply_number': candidate[6] if len(candidate) > 6 else '',
                            'is_commission': candidate[7] if len(candidate) > 7 else 0
                        })
                    
                    if len(filtered_coins) >= quantity:
                        break
                
                # Преобразуем обратно в формат, который ожидает код ниже
                coins = []
                for fc in filtered_coins:
                    coins.append((
                        fc['id'],
                        fc['album_number'],
                        fc['sheet_number'],
                        fc['row_number'],
                        fc['cell_number'],
                        fc['supply_id'],
                        fc['supply_number'],
                        fc['is_commission']
                    ))
                
                if coins:
                    print(f"DEBUG: Гибкий поиск (фильтрация в Python) нашел {len(coins)} монет")
            
            # Отладка: выводим информацию о поиске
            print(f"DEBUG: Поиск монеты: {country} {year} {nominal}")
            print(f"DEBUG: Найдено монет: {len(coins)}")
            if coins:
                print(f"DEBUG: Первая найденная монета: {coins[0]}")
            
            # Формируем записи для каждой найденной монеты
            for coin in coins:
                if hasattr(coin, 'keys'):
                    coin_location_id = coin['id']
                    album = coin['album_number'] or 0
                    sheet = coin['sheet_number'] or 0
                    row_num = coin['row_number'] or 0
                    cell_num = coin['cell_number'] or 0
                    supply_id = coin['supply_id']
                    supply_number = coin['supply_number'] or ''
                else:
                    coin_location_id = coin[0]
                    album = coin[1] or 0
                    sheet = coin[2] or 0
                    row_num = coin[3] or 0
                    cell_num = coin[4] or 0
                    supply_id = coin[5]
                    supply_number = coin[6] or '' if len(coin) > 6 else ''
                
                # Формируем пятизначный код координат
                coordinates = f"{album}{sheet:02d}{row_num}{cell_num}"
                
                # Отладка: выводим координаты
                print(f"DEBUG: Координаты: album={album}, sheet={sheet}, row={row_num}, cell={cell_num}, coordinates={coordinates}")
                
                assembly_items.append({
                    'order_item_id': None,  # Будет создан при сохранении
                    'coin_location_id': coin_location_id,
                    'coin_name': coin_name,
                    'coordinates': coordinates,
                    'supply_id': supply_id,
                    'supply_number': supply_number,
                    'unit_price': unit_price,
                    'quantity': 1,  # Каждая монета - отдельная строка
                    'status': 'pending'  # pending, found, not_found
                })
            
            # Если монет не найдено в базе, создаем запись без координат
            if not coins:
                print(f"DEBUG: Монета не найдена в базе: {coin_name}")
                for i in range(quantity):
                    assembly_items.append({
                        'order_item_id': None,
                        'coin_location_id': None,
                        'coin_name': coin_name,
                        'coordinates': '',
                        'supply_id': None,
                        'supply_number': '',
                        'unit_price': unit_price,
                        'quantity': 1,
                        'status': 'pending'
                    })
        
        # Сортируем по координатам (от меньшего к большему)
        assembly_items.sort(key=lambda x: (x['coordinates'] or '99999'))
        
        # Отладка: выводим итоговую информацию
        print(f"DEBUG: Всего элементов для сборки: {len(assembly_items)}")
        items_with_coords = [item for item in assembly_items if item.get('coordinates') and item.get('coordinates') != '']
        print(f"DEBUG: Элементов с координатами: {len(items_with_coords)}")
        if items_with_coords:
            print(f"DEBUG: Пример координат: {items_with_coords[0].get('coordinates')}")
        
        conn.close()
        
        return jsonify({
            'success': True,
            'items': assembly_items,
            'total_count': len(assembly_items)
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка получения данных для сборки заказа: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/inventory/coin-by-coordinates', methods=['GET'])
def api_get_coin_by_coordinates():
    """Получить монету по координатам"""
    try:
        album = request.args.get('album', type=int)
        sheet = request.args.get('sheet', type=int)
        row = request.args.get('row', type=int)
        cell = request.args.get('cell', type=int)
        
        if not all([album is not None, sheet is not None, row is not None, cell is not None]):
            return jsonify({'success': False, 'error': 'Не указаны все координаты'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                cl.id, cl.supply_id, cl.coin_description,
                s.supply_number
            FROM coin_locations cl
            LEFT JOIN supplies s ON cl.supply_id = s.ROWID
            WHERE cl.album_number = ? 
              AND cl.sheet_number = ?
              AND cl.row_number = ?
              AND cl.cell_number = ?
              AND cl.status = 'occupied'
            LIMIT 1
        ''', (album, sheet, row, cell))
        
        coin = cursor.fetchone()
        conn.close()
        
        if not coin:
            return jsonify({
                'success': False,
                'error': 'Монета не найдена по указанным координатам'
            }), 404
        
        if hasattr(coin, 'keys'):
            return jsonify({
                'success': True,
                'coin': {
                    'id': coin['id'],
                    'supply_id': coin['supply_id'],
                    'supply_number': coin['supply_number'] or '',
                    'coin_description': coin['coin_description']
                }
            })
        else:
            return jsonify({
                'success': True,
                'coin': {
                    'id': coin[0],
                    'supply_id': coin[1],
                    'supply_number': coin[3] or '' if len(coin) > 3 else '',
                    'coin_description': coin[2] if len(coin) > 2 else None
                }
            })
        
    except Exception as e:
        import traceback
        print(f"Ошибка получения монеты по координатам: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/inventory/untouched-cells', methods=['POST'])
def api_get_untouched_cells():
    """Получить все занятые ячейки, которые не были затронуты файлом"""
    try:
        data = request.get_json()
        processed_cells = data.get('processed_cells', [])  # Список обработанных ячеек в формате ["6_1_2", "1_2_3_4"]
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все занятые ячейки
        cursor.execute('''
            SELECT id, album_number, sheet_number, row_number, cell_number, 
                   supply_id, coin_description, coins_count, status
            FROM coin_locations
            WHERE status = 'occupied'
        ''')
        all_occupied = cursor.fetchall()
        
        untouched_cells = []
        
        for cell in all_occupied:
            if hasattr(cell, 'keys'):
                cell_id = cell['id']
                album = cell['album_number']
                sheet = cell['sheet_number']
                row = cell['row_number']
                cell_num = cell['cell_number']
                supply_id = cell['supply_id']
                coin_description = cell.get('coin_description', '') if hasattr(cell, 'get') else (cell[6] if len(cell) > 6 else '')
                coins_count = cell.get('coins_count', 0) if hasattr(cell, 'get') else (cell[7] if len(cell) > 7 else 0)
            else:
                cell_id = cell[0]
                album = cell[1]
                sheet = cell[2]
                row = cell[3]
                cell_num = cell[4]
                supply_id = cell[5]
                coin_description = cell[6] if len(cell) > 6 else ''
                coins_count = cell[7] if len(cell) > 7 else 0
            
            # Формируем ключ для проверки (5 цифр для всех альбомов, включая альбом 6)
            key = f"{album}_{sheet}_{row}_{cell_num}"
            
            # Если ячейка не была обработана, добавляем её в список
            if key not in processed_cells:
                # Получаем номер поставки
                supply_number = None
                if supply_id:
                    cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (supply_id,))
                    supply_row = cursor.fetchone()
                    if supply_row:
                        supply_number = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
                
                # Формируем координаты для отображения (5 цифр для всех альбомов)
                coordinates = f"{album}{sheet:02d}{row}{cell_num}"
                cell_type = 'album'
                
                untouched_cells.append({
                    'cell_id': cell_id,
                    'type': cell_type,
                    'album': album,
                    'sheet': sheet,
                    'row': row,
                    'cell': cell_num,
                    'coordinates': coordinates,
                    'supply_number': supply_number,
                    'coin_description': coin_description
                })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'untouched_cells': untouched_cells,
            'total': len(untouched_cells)
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка получения незатронутых ячеек: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list', methods=['GET'])
def api_get_coin_list():
    """Получить список всех монет из coin_locations с группировкой одинаковых монет"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все занятые ячейки с информацией о поставках
        cursor.execute('''
            SELECT 
                cl.id,
                cl.album_number,
                cl.sheet_number,
                cl.row_number,
                cl.cell_number,
                cl.coin_identifier,
                cl.coin_description,
                cl.supply_id,
                s.supply_number,
                s.is_commission
            FROM coin_locations cl
            LEFT JOIN supplies s ON cl.supply_id = s.ROWID
            WHERE cl.status = 'occupied'
            ORDER BY cl.album_number, cl.sheet_number, cl.row_number, cl.cell_number
        ''')
        
        all_cells = cursor.fetchall()
        coins_map = {}  # Группировка по описанию монеты
        coordinates_map = {}  # Для поиска конфликтов
        
        import json as json_lib
        
        for cell in all_cells:
            # Проверяем тип объекта (sqlite3.Row или tuple)
            if hasattr(cell, 'keys'):
                cell_id = cell['id']
                album = cell['album_number']
                sheet = cell['sheet_number']
                row = cell['row_number']
                cell_num = cell['cell_number']
                coin_identifier = cell['coin_identifier']
                coin_description = cell['coin_description'] if 'coin_description' in cell.keys() and cell['coin_description'] is not None else ''
                supply_id = cell['supply_id'] if 'supply_id' in cell.keys() and cell['supply_id'] is not None else None
                supply_number = cell['supply_number'] if 'supply_number' in cell.keys() and cell['supply_number'] is not None else ''
                is_commission = cell['is_commission'] if 'is_commission' in cell.keys() and cell['is_commission'] is not None else 0
            else:
                cell_id = cell[0]
                album = cell[1]
                sheet = cell[2]
                row = cell[3]
                cell_num = cell[4]
                coin_identifier = cell[5]
                coin_description = cell[6] if len(cell) > 6 and cell[6] is not None else ''
                supply_id = cell[7] if len(cell) > 7 and cell[7] is not None else None
                supply_number = cell[8] if len(cell) > 8 and cell[8] is not None else ''
                is_commission = cell[9] if len(cell) > 9 and cell[9] is not None else 0
            
            # Проверяем и обрабатываем None значения
            try:
                album = int(album) if album is not None else 0
                sheet = int(sheet) if sheet is not None else 0
                row = int(row) if row is not None else 0
                cell_num = int(cell_num) if cell_num is not None else 0
            except (ValueError, TypeError) as e:
                print(f"Пропущена запись с некорректными координатами: id={cell_id}, error={e}")
                continue
            
            # Формируем координаты (5 цифр для всех альбомов)
            coordinates = f"{album}{sheet:02d}{row}{cell_num}"
            
            # Разбираем описание (JSON)
            description_data = {}
            if coin_description:
                try:
                    description_data = json_lib.loads(coin_description)
                except:
                    description_data = {}
            
            # Извлекаем данные из описания
            country = str(description_data.get('страна', '') or '')
            nominal = str(description_data.get('номинал', '') or '')
            year = str(description_data.get('год', '') or '')
            var = str(description_data.get('var', '') or '')
            info = str(description_data.get('инфо', '') or '')
            condition = str(description_data.get('состояние', '') or '')
            catalog = str(description_data.get('каталожный_номер', '') or '')
            diameter = description_data.get('диаметр')
            
            # Обрабатываем supply_number
            supply_number = str(supply_number or '')
            
            # Ключ для группировки: все поля описания (БЕЗ поставки и координат)
            group_key = f"{country}|{nominal}|{year}|{var}|{info}|{condition}|{catalog}"
            
            # Данные экземпляра
            instance_data = {
                'id': cell_id,
                'supply': supply_number,
                'supply_id': supply_id,
                'is_commission': bool(is_commission),
                'coordinates': coordinates,
                'album': album,
                'sheet': sheet,
                'row': row,
                'cell': cell_num,
                'coin_identifier': coin_identifier
            }
            
            # Группируем монеты
            if group_key not in coins_map:
                coins_map[group_key] = {
                    'country': country,
                    'nominal': nominal,
                    'year': year,
                    'var': var,
                    'info': info,
                    'condition': condition,
                    'catalog': catalog,
                    'diameter': diameter,
                    'instances': [],  # Список всех экземпляров
                    'quantity': 0  # Количество экземпляров
                }
            
            coins_map[group_key]['instances'].append(instance_data)
            coins_map[group_key]['quantity'] += 1
            
            # Собираем карту координат для поиска конфликтов
            if coordinates not in coordinates_map:
                coordinates_map[coordinates] = []
            coordinates_map[coordinates].append({
                'id': cell_id,
                'country': country,
                'nominal': nominal,
                'year': year,
                'var': var,
                'info': info,
                'condition': condition,
                'catalog': catalog,
                'supply': supply_number,
                'coordinates': coordinates
            })
        
        # Находим конфликты (одинаковые координаты для разных монет)
        conflicts = {}
        for coord, coin_list in coordinates_map.items():
            if len(coin_list) > 1:
                # Проверяем, действительно ли это разные монеты
                unique_coins = {}
                for coin in coin_list:
                    key = f"{coin.get('country', '')}|{coin.get('nominal', '')}|{coin.get('year', '')}|{coin.get('var', '')}|{coin.get('info', '')}|{coin.get('condition', '')}|{coin.get('catalog', '')}"
                    if key not in unique_coins:
                        unique_coins[key] = []
                    unique_coins[key].append(coin)
                
                if len(unique_coins) > 1 or len(coin_list) > 1:
                    conflicts[coord] = coin_list
        
        # Преобразуем coins_map в список для фронтенда
        grouped_coins = []
        for group_key, coin_group in coins_map.items():
            grouped_coins.append({
                'country': coin_group['country'],
                'nominal': coin_group['nominal'],
                'year': coin_group['year'],
                'var': coin_group['var'],
                'info': coin_group['info'],
                'condition': coin_group['condition'],
                'catalog': coin_group['catalog'],
                'diameter': coin_group['diameter'],
                'quantity': coin_group['quantity'],
                'group_key': group_key  # Для идентификации группы на фронтенде
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'coins': grouped_coins,  # Сгруппированные монеты
            'conflicts': conflicts,
            'total': len(grouped_coins),
            'total_instances': sum(c['quantity'] for c in grouped_coins),
            'conflicts_count': len(conflicts)
        })
        
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        print(f"Ошибка получения списка монет: {e}")
        print(error_trace)
        if 'conn' in locals():
            try:
                conn.close()
            except:
                pass
        # Возвращаем более детальную информацию об ошибке
        error_msg = f"{str(e)}\n\nДетали:\n{error_trace[:500]}"
        return jsonify({'success': False, 'error': error_msg}), 500

@app.route('/api/coin-list/<group_key>', methods=['GET'])
def api_get_coin_details(group_key):
    """Получить детализацию монеты (все экземпляры) по ключу группы"""
    try:
        # Декодируем group_key (он может быть URL-encoded)
        from urllib.parse import unquote
        group_key = unquote(group_key)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все занятые ячейки
        cursor.execute('''
            SELECT 
                cl.id,
                cl.album_number,
                cl.sheet_number,
                cl.row_number,
                cl.cell_number,
                cl.coin_identifier,
                cl.coin_description,
                cl.supply_id,
                s.supply_number,
                s.is_commission
            FROM coin_locations cl
            LEFT JOIN supplies s ON cl.supply_id = s.ROWID
            WHERE cl.status = 'occupied'
            ORDER BY 
                s.is_commission ASC,  -- Сначала обычные поставки (0 или NULL)
                CASE 
                    WHEN s.supply_number GLOB '[0-9]*' THEN CAST(s.supply_number AS INTEGER)
                    ELSE 999999
                END ASC,  -- Потом по номеру поставки (числовое сравнение, если возможно)
                s.supply_number ASC,  -- Если не число - по тексту
                cl.album_number, cl.sheet_number, cl.row_number, cl.cell_number
        ''')
        
        all_cells = cursor.fetchall()
        instances = []
        
        import json as json_lib
        
        for cell in all_cells:
            if hasattr(cell, 'keys'):
                cell_id = cell['id']
                album = cell['album_number']
                sheet = cell['sheet_number']
                row = cell['row_number']
                cell_num = cell['cell_number']
                coin_identifier = cell['coin_identifier']
                coin_description = cell['coin_description'] if 'coin_description' in cell.keys() and cell['coin_description'] is not None else ''
                supply_id = cell['supply_id'] if 'supply_id' in cell.keys() and cell['supply_id'] is not None else None
                supply_number = cell['supply_number'] if 'supply_number' in cell.keys() and cell['supply_number'] is not None else ''
                is_commission = cell['is_commission'] if 'is_commission' in cell.keys() and cell['is_commission'] is not None else 0
            else:
                cell_id = cell[0]
                album = cell[1]
                sheet = cell[2]
                row = cell[3]
                cell_num = cell[4]
                coin_identifier = cell[5]
                coin_description = cell[6] if len(cell) > 6 and cell[6] is not None else ''
                supply_id = cell[7] if len(cell) > 7 and cell[7] is not None else None
                supply_number = cell[8] if len(cell) > 8 and cell[8] is not None else ''
                is_commission = cell[9] if len(cell) > 9 and cell[9] is not None else 0
            
            try:
                album = int(album) if album is not None else 0
                sheet = int(sheet) if sheet is not None else 0
                row = int(row) if row is not None else 0
                cell_num = int(cell_num) if cell_num is not None else 0
            except (ValueError, TypeError):
                continue
            
            # Разбираем описание
            description_data = {}
            if coin_description:
                try:
                    description_data = json_lib.loads(coin_description)
                except:
                    description_data = {}
            
            # Извлекаем данные
            country = str(description_data.get('страна', '') or '')
            nominal = str(description_data.get('номинал', '') or '')
            year = str(description_data.get('год', '') or '')
            var = str(description_data.get('var', '') or '')
            info = str(description_data.get('инфо', '') or '')
            condition = str(description_data.get('состояние', '') or '')
            catalog = str(description_data.get('каталожный_номер', '') or '')
            diameter = description_data.get('диаметр')
            
            # Формируем ключ группы
            current_group_key = f"{country}|{nominal}|{year}|{var}|{info}|{condition}|{catalog}"
            
            # Если это наша группа - добавляем экземпляр
            if current_group_key == group_key:
                coordinates = f"{album}{sheet:02d}{row}{cell_num}"
                supply_number = str(supply_number or '')
                
                # Формируем идентификатор для списка (как в Excel: 423*10111)
                identifier_str = f"{supply_number}*{coordinates}"
                
                instances.append({
                    'id': cell_id,
                    'supply': supply_number,
                    'supply_id': supply_id,
                    'is_commission': bool(is_commission),
                    'coordinates': coordinates,
                    'album': album,
                    'sheet': sheet,
                    'row': row,
                    'cell': cell_num,
                    'coin_identifier': coin_identifier,
                    'identifier_str': identifier_str  # Для отображения в списке
                })
        
        # Формируем описание монеты (берем из первого экземпляра)
        coin_description_data = {
            'country': '',
            'nominal': '',
            'year': '',
            'var': '',
            'info': '',
            'condition': '',
            'catalog': '',
            'diameter': None
        }
        
        if instances:
            # Получаем описание из первого экземпляра
            first_instance_id = instances[0]['id']
            cursor.execute('SELECT coin_description FROM coin_locations WHERE id = ?', (first_instance_id,))
            desc_row = cursor.fetchone()
            if desc_row:
                desc_text = desc_row[0] if hasattr(desc_row, 'keys') else desc_row[0]
                if desc_text:
                    try:
                        desc_data = json_lib.loads(desc_text)
                        coin_description_data = {
                            'country': str(desc_data.get('страна', '') or ''),
                            'nominal': str(desc_data.get('номинал', '') or ''),
                            'year': str(desc_data.get('год', '') or ''),
                            'var': str(desc_data.get('var', '') or ''),
                            'info': str(desc_data.get('инфо', '') or ''),
                            'condition': str(desc_data.get('состояние', '') or ''),
                            'catalog': str(desc_data.get('каталожный_номер', '') or ''),
                            'diameter': desc_data.get('диаметр')
                        }
                    except:
                        pass
        
        conn.close()
        
        return jsonify({
            'success': True,
            'coin': coin_description_data,
            'instances': instances,
            'quantity': len(instances)
        })
        
    except Exception as e:
        import traceback
        error_trace = traceback.format_exc()
        print(f"Ошибка получения детализации монеты: {e}")
        print(error_trace)
        if 'conn' in locals():
            try:
                conn.close()
            except:
                pass
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list/clear-all', methods=['POST'])
def api_clear_all_coins():
    """Полностью очистить все монеты из coin_locations"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Подсчитываем количество записей перед удалением
        cursor.execute('SELECT COUNT(*) FROM coin_locations WHERE status = "occupied"')
        count_before = cursor.fetchone()[0]
        
        # Очищаем все занятые ячейки
        # Сначала получаем все записи для обработки
        cursor.execute('''
            SELECT id, album_number, sheet_number, row_number, cell_number
            FROM coin_locations
            WHERE status = 'occupied'
        ''')
        
        all_occupied = cursor.fetchall()
        deleted_count = 0
        
        for record in all_occupied:
            if hasattr(record, 'keys'):
                record_id = record['id']
                album = record['album_number'] or 0
                sheet = record['sheet_number'] or 0
                row = record['row_number'] or 0
                cell_num = record['cell_number'] or 0
            else:
                record_id = record[0]
                album = record[1] or 0
                sheet = record[2] or 0
                row = record[3] or 0
                cell_num = record[4] or 0
            
            # Формируем пустой идентификатор
            if album == 6:
                temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}"
            else:
                temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell_num}"
            
            # Обновляем запись
            cursor.execute('''
                UPDATE coin_locations
                SET coin_identifier = ?,
                    supply_id = NULL,
                    coin_description = NULL,
                    coins_count = NULL,
                    status = 'empty',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (temp_identifier, record_id))
            deleted_count += 1
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'deleted_count': deleted_count,
            'message': f'Очищено {deleted_count} записей монет'
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка очистки монет: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list/parse-text', methods=['POST'])
def api_parse_coin_text():
    """Парсить данные монеты из скопированного текста со страницы ucoin.net"""
    try:
        data = request.get_json()
        text = data.get('text', '').strip()
        
        if not text:
            return jsonify({'success': False, 'error': 'Не указан текст'}), 400
        
        coin_data = {}
        questions = []  # Вопросы, если что-то непонятно
        
        import re
        
        # Разбиваем текст на строки для анализа
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        
        # Паттерны для поиска различных полей
        patterns = {
            'country': [
                r'страна[:\s]+(.+?)(?:\n|$)',
                r'country[:\s]+(.+?)(?:\n|$)',
                r'государство[:\s]+(.+?)(?:\n|$)',
                # Ищем в начале текста (первая строка часто содержит страну)
                r'^([А-ЯЁ][а-яё\s]+(?:острова|остров|республика|королевство|империя|княжество|герцогство|штаты|союз|федерация|эмираты|королевство|царство|ханство|султанат|папство|республика|демократическая|народная|социалистическая|федеративная|конфедерация|сообщество|содружество|альянс|лига|союз|империя|королевство|царство|ханство|султанат|папство|республика|демократическая|народная|социалистическая|федеративная|конфедерация|сообщество|содружество|альянс|лига))',
            ],
            'nominal': [
                r'номинал[:\s]+(.+?)(?:\n|$)',
                r'denomination[:\s]+(.+?)(?:\n|$)',
                # Ищем паттерны типа "10 центов", "2 рубля" и т.д.
                r'(\d+[\.,]?\d*)\s*(центов?|копеек?|рубл[ейя]|доллар[ов]?|цент[ов]?|евро|франк[ов]?|фунт[ов]?|пенс[ов]?|пенни|йен|юан[ей]|рупи[й]|песо|крон[аы]?|марок?|лир[аы]?|динар[ов]?|риал[ов]?|дирхам[ов]?|шекел[ей]?|бат[ов]?|вон|ринггит[ов]?]|тенге|сом[ов]?|манат[ов]?|сомони|афгани|така|рупи[йя]|лари|драм[ов]?|лей|лев[ов]?|злот[ых]?|фор[интов]?|гульден[ов]?|шиллинг[ов]?|фартинг[ов]?|гине[йя]|соверен[ов]?|талер[ов]?|дукат[ов]?|реал[ов]?|эскудо|песет[аы]?)',
                r'(\d+[\.,]?\d*)\s*(cent|cents|kopek|kopeks|ruble|rubles|dollar|dollars|euro|franc|francs|pound|pounds|pence|penny|yen|yuan|rupee|rupees|peso|pesos|krona|kronor|mark|marks|lira|lire|dinar|dinars|rial|rials|dirham|dirhams|shekel|shekels|baht|won|ringgit|tenge|som|manat|somoni|afghani|taka|rupee|rupees|lari|dram|drams|lei|lev|leva|zloty|zlotys|forint|forints|gulden|guldens|shilling|shillings|farthing|farthings|guinea|guineas|sovereign|sovereigns|taler|talers|ducat|ducats|real|reals|escudo|escudos|peseta|pesetas)',
            ],
            'year': [
                r'год[:\s]+(\d{4})',
                r'year[:\s]+(\d{4})',
                # Ищем год в формате YYYY (1900-2099)
                r'\b(19\d{2}|20\d{2})\b',
            ],
            'catalog': [
                r'номер[:\s]+KM#?\s*(\d+)',
                r'номер[:\s]+KM\s*#?\s*(\d+)',
                r'KM#?\s*(\d+)',
                r'KM\s*#?\s*(\d+)',
                r'км[:\s]+#?\s*(\d+)',
                r'каталожный[:\s]+номер[:\s]+(.+?)(?:\n|$)',
                r'catalog[:\s]+number[:\s]+(.+?)(?:\n|$)',
                r'каталог[:\s]+(.+?)(?:\n|$)',
            ],
            'condition': [
                r'состояние[:\s]+(.+?)(?:\n|$)',
                r'condition[:\s]+(.+?)(?:\n|$)',
                r'сохран[:\s]+(.+?)(?:\n|$)',
                r'grade[:\s]+(.+?)(?:\n|$)',
                r'\b(unc|au|xf|vf|f|vg|g|ag|пруф|proof|uncirculated|brilliant|unc|au|xf|vf|f|vg|g|ag|ms|pf|pr|bu|sp|pl|dpl|fdc|gem|choice|select|fine|very\s+fine|extremely\s+fine|about\s+uncirculated|uncirculated|brilliant\s+uncirculated|proof|proof-like|specimen|pattern)\b',
            ],
            'var': [
                r'вариант[:\s]+(.+?)(?:\n|$)',
                r'variant[:\s]+(.+?)(?:\n|$)',
                r'var[:\s]+(.+?)(?:\n|$)',
                r'разновидность[:\s]+(.+?)(?:\n|$)',
            ],
            'info': [
                r'период[:\s]+(.+?)(?:\n|$)',
                r'правитель[:\s]+(.+?)(?:\n|$)',
                r'правители[:\s]+(.+?)(?:\n|$)',
                r'инфо[:\s]+(.+?)(?:\n|$)',
                r'info[:\s]+(.+?)(?:\n|$)',
                r'наименование[:\s]+(.+?)(?:\n|$)',
                r'название[:\s]+(.+?)(?:\n|$)',
                r'легенда[:\s]+(.+?)(?:\n|$)',
                r'legend[:\s]+(.+?)(?:\n|$)',
            ],
            'diameter': [
                r'диаметр[:\s]+\(mm\)[:\s]+(\d+[\.,]?\d*)',
                r'диаметр[:\s]+\(мм\)[:\s]+(\d+[\.,]?\d*)',
                r'диаметр[:\s]+(\d+[\.,]?\d*)\s*mm',
                r'диаметр[:\s]+(\d+[\.,]?\d*)\s*мм',
                r'диаметр[:\s]+(\d+[\.,]?\d*)',
                r'diameter[:\s]+\(mm\)[:\s]+(\d+[\.,]?\d*)',
                r'diameter[:\s]+(\d+[\.,]?\d*)\s*mm',
                r'diameter[:\s]+(\d+[\.,]?\d*)',
            ],
        }
        
        # Ищем каждое поле
        for field, field_patterns in patterns.items():
            for pattern in field_patterns:
                match = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
                if match:
                    # Берем первую группу, если она есть, иначе весь матч
                    if match.lastindex and match.lastindex >= 1:
                        value = match.group(1).strip()
                    else:
                        value = match.group(0).strip()
                    
                    # Очищаем значение от лишних символов
                    value = re.sub(r'\s+', ' ', value)  # Убираем множественные пробелы
                    value = value.strip('.,;:!?')  # Убираем знаки препинания в конце
                    
                    # Для диаметра конвертируем запятую в точку и преобразуем в число
                    if field == 'diameter':
                        value = value.replace(',', '.')
                        try:
                            value = float(value)
                        except ValueError:
                            value = None
                    
                    if value and len(str(value)) > 0:
                        # Если поле уже заполнено, проверяем, не является ли новое значение более полным
                        if field in coin_data:
                            if field == 'diameter':
                                # Для диаметра берем большее значение
                                if value > coin_data[field]:
                                    coin_data[field] = value
                            else:
                                if len(str(value)) > len(str(coin_data[field])):
                                    coin_data[field] = value
                        else:
                            coin_data[field] = value
                    break
        
        # Дополнительная логика для извлечения номинала, если не найден
        if 'nominal' not in coin_data:
            # Пытаемся найти номинал в начале текста или в заголовке
            for line in lines[:10]:  # Проверяем первые 10 строк
                # Ищем паттерн типа "10 центов" или "2 pounds"
                nominal_match = re.search(r'(\d+[\.,]?\d*)\s+(центов?|копеек?|рубл[ейя]|доллар[ов]?|цент[ов]?|евро|франк[ов]?|фунт[ов]?|пенс[ов]?|йен|юан[ей]|рупи[й]|песо|крон[аы]?|марок?|лир[аы]?|динар[ов]?|риал[ов]?|дирхам[ов]?|шекел[ей]?|бат[ов]?|вон|ринггит[ов]?|тенге|сом[ов]?|манат[ов]?|сомони|афгани|така|рупи[йя]|лари|драм[ов]?|лей|лев[ов]?|злот[ых]?|фор[интов]?|гульден[ов]?|шиллинг[ов]?|фартинг[ов]?|гине[йя]|соверен[ов]?|талер[ов]?|дукат[ов]?|реал[ов]?|эскудо|песет[аы]?)', line, re.IGNORECASE)
                if nominal_match:
                    coin_data['nominal'] = f"{nominal_match.group(1)} {nominal_match.group(2)}"
                    break
        
        # Дополнительная логика для извлечения страны, если не найдена
        if 'country' not in coin_data:
            # Пытаемся найти страну в начале текста (часто первая строка)
            first_lines = lines[:5]  # Проверяем первые 5 строк
            for line in first_lines:
                line_clean = line.strip()
                # Если строка не содержит цифр и не слишком длинная, возможно это страна
                if not re.search(r'\d', line_clean) and len(line_clean) > 3 and len(line_clean) < 100:
                    # Проверяем, не содержит ли она известные слова-исключения
                    exclude_words = ['центов', 'копеек', 'рублей', 'год', 'цена', 'стоимость', 'тираж', 'монетный', 'двор', 
                                   'королева', 'король', 'император', 'императрица', 'царь', 'царь', 'правитель', 'период']
                    # Проверяем, не является ли это периодом (содержит скобки с годами)
                    if not re.search(r'\(.*\d{4}.*\)', line_clean):
                        if not any(word in line_clean.lower() for word in exclude_words):
                            coin_data['country'] = line_clean
                            break
        
        # Ищем период и правителя в тексте отдельно (они могут быть в разных строках)
        period_info = []
        
        # Ищем период (строка типа "Королева Юлиана (1952 - 1980)")
        for line in lines[:10]:
            period_match = re.search(r'(.+?)\s*\((\d{4})\s*[-–—]\s*(\d{4})\)', line)
            if period_match:
                period_text = period_match.group(1).strip()
                period_info.append(f"Период: {period_text} ({period_match.group(2)}-{period_match.group(3)})")
                break
        
        # Ищем правителя (строка "Правитель	Беатрикс / Юлиана")
        ruler_match = re.search(r'правитель[:\s\t]+(.+?)(?:\n|$)', text, re.IGNORECASE | re.MULTILINE)
        if ruler_match:
            ruler_text = ruler_match.group(1).strip()
            # Очищаем от табуляций и лишних пробелов
            ruler_text = re.sub(r'\s+', ' ', ruler_text)
            period_info.append(f"Правитель: {ruler_text}")
        
        # Объединяем период и правителя в поле info
        if period_info:
            if 'info' in coin_data:
                coin_data['info'] = coin_data['info'] + '; ' + '; '.join(period_info)
            else:
                coin_data['info'] = '; '.join(period_info)
        
        # Если что-то критически важное не найдено, добавляем в вопросы
        if 'country' not in coin_data:
            questions.append('Не удалось определить страну. Пожалуйста, укажите вручную.')
        if 'nominal' not in coin_data:
            questions.append('Не удалось определить номинал. Пожалуйста, укажите вручную.')
        
        return jsonify({
            'success': True,
            'coin_data': coin_data,
            'questions': questions if questions else None
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка парсинга текста: {e}")
        print(traceback.format_exc())
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list/delete', methods=['POST'])
def api_delete_coins():
    """Удалить выбранные монеты из coin_locations"""
    try:
        data = request.get_json()
        coin_ids = data.get('coin_ids', [])
        
        if not coin_ids:
            return jsonify({'success': False, 'error': 'Не указаны ID монет для удаления'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        deleted_count = 0
        for coin_id in coin_ids:
            # Получаем данные ячейки для формирования пустого идентификатора
            cursor.execute('''
                SELECT album_number, sheet_number, row_number, cell_number
                FROM coin_locations
                WHERE id = ?
            ''', (coin_id,))
            cell_data = cursor.fetchone()
            
            if cell_data:
                if hasattr(cell_data, 'keys'):
                    album = cell_data['album_number']
                    sheet = cell_data['sheet_number']
                    row = cell_data['row_number']
                    cell_num = cell_data['cell_number']
                else:
                    album = cell_data[0]
                    sheet = cell_data[1]
                    row = cell_data[2]
                    cell_num = cell_data[3]
                
                # Формируем пустой идентификатор
                if album == 6:
                    temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}"
                else:
                    temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell_num}"
                
                # Очищаем ячейку
                cursor.execute('''
                    UPDATE coin_locations
                    SET coin_identifier = ?,
                        supply_id = NULL,
                        coin_description = NULL,
                        coins_count = NULL,
                        status = 'empty',
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (temp_identifier, coin_id))
                deleted_count += 1
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'deleted_count': deleted_count
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка удаления монет: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list/<int:coin_id>', methods=['PUT'])
def api_update_coin(coin_id):
    """Обновить данные монеты"""
    try:
        data = request.get_json()
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем текущее описание монеты
        cursor.execute('''
            SELECT coin_description
            FROM coin_locations
            WHERE id = ?
        ''', (coin_id,))
        coin_row = cursor.fetchone()
        
        if not coin_row:
            conn.close()
            return jsonify({'success': False, 'error': 'Монета не найдена'}), 404
        
        coin_description = coin_row[0] if hasattr(coin_row, 'keys') else coin_row[0]
        
        # Разбираем существующее описание или создаем новое
        import json as json_lib
        description_data = {}
        if coin_description:
            try:
                description_data = json_lib.loads(coin_description)
            except:
                description_data = {}
        
        # Обновляем поля описания
        if data.get('country'):
            description_data['страна'] = data['country']
        if data.get('nominal'):
            description_data['номинал'] = data['nominal']
        if data.get('year'):
            description_data['год'] = data['year']
        if data.get('var'):
            description_data['var'] = data['var']
        if data.get('info'):
            description_data['инфо'] = data['info']
        if data.get('condition'):
            description_data['состояние'] = data['condition']
        if data.get('catalog'):
            description_data['каталожный_номер'] = data['catalog']
        if data.get('diameter'):
            description_data['диаметр'] = data['diameter']
        
        # Удаляем пустые значения
        description_data = {k: v for k, v in description_data.items() if v}
        
        # Сохраняем обновленное описание
        new_description = json_lib.dumps(description_data, ensure_ascii=False) if description_data else None
        
        cursor.execute('''
            UPDATE coin_locations
            SET coin_description = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (new_description, coin_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Монета успешно обновлена'
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка обновления монеты: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list/update-group', methods=['PUT'])
def api_update_coin_group():
    """Обновить все экземпляры монеты по group_key"""
    try:
        data = request.get_json()
        old_group_key = data.get('old_group_key')
        new_coin_data = {
            'country': data.get('country', ''),
            'nominal': data.get('nominal', ''),
            'year': data.get('year', ''),
            'var': data.get('var', ''),
            'info': data.get('info', ''),
            'condition': data.get('condition', ''),
            'catalog': data.get('catalog', ''),
            'diameter': data.get('diameter')
        }
        
        if not old_group_key:
            return jsonify({'success': False, 'error': 'Не указан old_group_key'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Формируем новый group_key
        country = str(new_coin_data['country'] or '')
        nominal = str(new_coin_data['nominal'] or '')
        year = str(new_coin_data['year'] or '')
        var = str(new_coin_data['var'] or '')
        info = str(new_coin_data['info'] or '')
        condition = str(new_coin_data['condition'] or '')
        catalog = str(new_coin_data['catalog'] or '')
        new_group_key = f"{country}|{nominal}|{year}|{var}|{info}|{condition}|{catalog}"
        
        # Получаем все экземпляры монеты с старым group_key
        cursor.execute('''
            SELECT id, coin_description
            FROM coin_locations
            WHERE status = 'occupied' AND coin_description IS NOT NULL
        ''')
        
        all_cells = cursor.fetchall()
        updated_count = 0
        
        import json as json_lib
        
        for cell in all_cells:
            try:
                if hasattr(cell, 'keys'):
                    cell_id = cell['id']
                    coin_description = cell['coin_description']
                else:
                    cell_id = cell[0]
                    coin_description = cell[1]
                
                if not coin_description:
                    continue
                
                try:
                    description_data = json_lib.loads(coin_description)
                except:
                    continue
                
                # Извлекаем поля из описания
                cell_country = str(description_data.get('страна', '') or '')
                cell_nominal = str(description_data.get('номинал', '') or '')
                cell_year = str(description_data.get('год', '') or '')
                cell_var = str(description_data.get('var', '') or '')
                cell_info = str(description_data.get('инфо', '') or '')
                cell_condition = str(description_data.get('состояние', '') or '')
                cell_catalog = str(description_data.get('каталожный_номер', '') or '')
                
                # Формируем ключ для этой ячейки
                cell_group_key = f"{cell_country}|{cell_nominal}|{cell_year}|{cell_var}|{cell_info}|{cell_condition}|{cell_catalog}"
                
                # Если это наша группа - обновляем описание
                if cell_group_key == old_group_key:
                    # Обновляем поля описания (кроме состояния, если оно не передано)
                    if new_coin_data['country']:
                        description_data['страна'] = new_coin_data['country']
                    if new_coin_data['nominal']:
                        description_data['номинал'] = new_coin_data['nominal']
                    if new_coin_data['year']:
                        description_data['год'] = new_coin_data['year']
                    if new_coin_data['var']:
                        description_data['var'] = new_coin_data['var']
                    if new_coin_data['info']:
                        description_data['инфо'] = new_coin_data['info']
                    # Состояние обновляем только если оно передано и не пустое
                    if new_coin_data['condition'] and new_coin_data['condition'].strip():
                        description_data['состояние'] = new_coin_data['condition'].strip()
                    if new_coin_data['catalog']:
                        description_data['каталожный_номер'] = new_coin_data['catalog']
                    if new_coin_data['diameter'] is not None:
                        description_data['диаметр'] = new_coin_data['diameter']
                    
                    # Удаляем пустые значения
                    description_data = {k: v for k, v in description_data.items() if v}
                    
                    # Сохраняем обновленное описание
                    new_description = json_lib.dumps(description_data, ensure_ascii=False) if description_data else None
                    
                    cursor.execute('''
                        UPDATE coin_locations
                        SET coin_description = ?,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    ''', (new_description, cell_id))
                    
                    updated_count += 1
            except Exception as e:
                import traceback
                print(f"Ошибка обработки ячейки: {e}")
                print(traceback.format_exc())
                continue
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'updated_count': updated_count,
            'message': f'Обновлено {updated_count} экземпляров монеты'
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка обновления группы монет: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list/<int:coin_id>', methods=['DELETE'])
def api_delete_coin(coin_id):
    """Удалить одну монету из coin_locations"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем данные ячейки для формирования пустого идентификатора
        cursor.execute('''
            SELECT album_number, sheet_number, row_number, cell_number
            FROM coin_locations
            WHERE id = ?
        ''', (coin_id,))
        cell_data = cursor.fetchone()
        
        if not cell_data:
            conn.close()
            return jsonify({'success': False, 'error': 'Монета не найдена'}), 404
        
        if hasattr(cell_data, 'keys'):
            album = cell_data['album_number'] or 0
            sheet = cell_data['sheet_number'] or 0
            row = cell_data['row_number'] or 0
            cell_num = cell_data['cell_number'] or 0
        else:
            album = cell_data[0] or 0
            sheet = cell_data[1] or 0
            row = cell_data[2] or 0
            cell_num = cell_data[3] or 0
        
        # Формируем пустой идентификатор
        if album == 6:
            temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}"
        else:
            temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell_num}"
        
        # Очищаем ячейку
        cursor.execute('''
            UPDATE coin_locations
            SET coin_identifier = ?,
                supply_id = NULL,
                coin_description = NULL,
                coins_count = NULL,
                status = 'empty',
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (temp_identifier, coin_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Монета успешно удалена'
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка удаления монеты: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/coin-list', methods=['POST'])
def api_add_coin():
    """Добавить новую монету на склад"""
    try:
        data = request.get_json()
        
        # Извлекаем данные
        country = data.get('country', '').strip()
        nominal = data.get('nominal', '').strip()
        year = data.get('year', '').strip()
        var = data.get('var', '').strip()
        info = data.get('info', '').strip()
        condition = data.get('condition', '').strip()
        catalog = data.get('catalog', '').strip()
        diameter = data.get('diameter')
        supply_id = data.get('supply_id')
        album = data.get('album')
        sheet = data.get('sheet')
        row = data.get('row')
        cell = data.get('cell')
        coins_count = data.get('coins_count')
        
        # Проверяем обязательные поля
        if not country or not nominal:
            return jsonify({'success': False, 'error': 'Страна и Номинал обязательны'}), 400
        
        if not supply_id:
            return jsonify({'success': False, 'error': 'Поставка обязательна'}), 400
        
        if not album or not sheet or not row or not cell:
            return jsonify({'success': False, 'error': 'Координаты обязательны (альбом, лист, ряд, ячейка)'}), 400
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем номер поставки
        cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (supply_id,))
        supply_row = cursor.fetchone()
        if not supply_row:
            conn.close()
            return jsonify({'success': False, 'error': 'Поставка не найдена'}), 404
        
        supply_number = supply_row[0] if hasattr(supply_row, 'keys') else supply_row[0]
        
        # Формируем JSON описание монеты
        import json as json_lib
        coin_description_json = {
            'страна': country,
            'номинал': nominal,
            'год': year if year else None,
            'var': var if var else None,
            'инфо': info if info else None,
            'состояние': condition if condition else None,
            'каталожный_номер': catalog if catalog else None,
            'диаметр': diameter if diameter else None
        }
        # Удаляем None значения
        coin_description_json = {k: v for k, v in coin_description_json.items() if v is not None}
        coin_description = json_lib.dumps(coin_description_json, ensure_ascii=False) if coin_description_json else None
        
        # Проверяем, существует ли ячейка (для всех альбомов, включая альбом 6)
        # ВАЖНО: проверяем ВСЕ записи с такими координатами, а не только одну
        cursor.execute('''
            SELECT id, status, supply_id, coin_description
            FROM coin_locations
            WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
        ''', (album, sheet, row, cell))
        
        all_cells = cursor.fetchall()
        
        # Проверяем, есть ли уже занятые ячейки с такими координатами
        occupied_cells = []
        for cell_row in all_cells:
            if hasattr(cell_row, 'keys'):
                cell_status = cell_row['status']
            else:
                cell_status = cell_row[1] if len(cell_row) > 1 else 'empty'
            
            if cell_status == 'occupied':
                occupied_cells.append(cell_row)
        
        # Если есть занятые ячейки - это конфликт
        if occupied_cells:
            # Берем первую занятую ячейку для информации
            cell_data = occupied_cells[0]
            if hasattr(cell_data, 'keys'):
                existing_supply_id = cell_data['supply_id'] if 'supply_id' in cell_data.keys() else None
                existing_coin_description = cell_data['coin_description'] if 'coin_description' in cell_data.keys() else None
            else:
                existing_supply_id = cell_data[2] if len(cell_data) > 2 else None
                existing_coin_description = cell_data[3] if len(cell_data) > 3 else None
            
            # Ячейка занята - возвращаем ошибку конфликта
            import json as json_lib
            conflict_message = f'Ячейка {album}-{sheet:02d}-{row}-{cell} уже занята'
            
            # Получаем информацию о существующей монете
            if existing_supply_id:
                cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (existing_supply_id,))
                existing_supply_row = cursor.fetchone()
                if existing_supply_row:
                    existing_supply_number = existing_supply_row[0] if hasattr(existing_supply_row, 'keys') else existing_supply_row[0]
                    conflict_message += f' (поставка {existing_supply_number})'
            
            if existing_coin_description:
                try:
                    existing_desc = json_lib.loads(existing_coin_description)
                    existing_coin_name = f"{existing_desc.get('страна', '')} {existing_desc.get('год', '')} {existing_desc.get('номинал', '')}".strip()
                    if existing_coin_name:
                        conflict_message += f': {existing_coin_name}'
                except:
                    pass
            
            conn.close()
            return jsonify({
                'success': False,
                'error': conflict_message,
                'conflict': True,
                'coordinates': f"{album}{sheet:02d}{row}{cell}"
            }), 409  # 409 Conflict
        
        # Если ячейка не существует - создаем её
        if not all_cells:
            temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell}"
            cursor.execute('''
                INSERT INTO coin_locations 
                (coin_identifier, album_number, sheet_number, row_number, cell_number, status)
                VALUES (?, ?, ?, ?, ?, 'empty')
            ''', (temp_identifier, album, sheet, row, cell))
            conn.commit()
            # Получаем созданную ячейку
            cursor.execute('''
                SELECT id, status, supply_id, coin_description
                FROM coin_locations
                WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
                LIMIT 1
            ''', (album, sheet, row, cell))
            cell_data = cursor.fetchone()
        else:
            # Берем первую свободную ячейку
            cell_data = all_cells[0]
        
        # Проверка уже выполнена выше - если дошли сюда, значит ячейка свободна
        
        # Для альбома 6 проверяем, что в ряду все монеты одинаковые
        if album == 6:
            # Проверяем, есть ли уже монеты в этом ряду
            cursor.execute('''
                SELECT coin_description, supply_id
                FROM coin_locations
                WHERE album_number = ? AND sheet_number = ? AND row_number = ? 
                  AND status = 'occupied' AND cell_number != ?
                LIMIT 1
            ''', (album, sheet, row, cell))
            existing_coin_in_row = cursor.fetchone()
            
            if existing_coin_in_row:
                # В ряду уже есть монеты - проверяем, что они совпадают с добавляемой
                existing_row_description = existing_coin_in_row[0] if hasattr(existing_coin_in_row, 'keys') else existing_coin_in_row[0]
                existing_row_supply_id = existing_coin_in_row[1] if hasattr(existing_coin_in_row, 'keys') else existing_coin_in_row[1]
                
                # Сравниваем описания
                import json as json_lib
                descriptions_match = False
                if existing_row_description and coin_description:
                    try:
                        existing_desc_json = json_lib.loads(existing_row_description) if existing_row_description else {}
                        new_desc_json = json_lib.loads(coin_description) if coin_description else {}
                        descriptions_match = (existing_desc_json == new_desc_json)
                    except:
                        descriptions_match = (existing_row_description == coin_description)
                
                if not descriptions_match:
                    conn.close()
                    return jsonify({
                        'success': False,
                        'error': 'В альбоме 6 в каждом ряду могут быть монеты только одного типа. В этом ряду уже есть другая монета.'
                    }), 400
                
                if existing_row_supply_id != supply_id:
                    conn.close()
                    return jsonify({
                        'success': False,
                        'error': 'В альбоме 6 в каждом ряду могут быть монеты только из одной поставки.'
                    }), 400
        
        # ПОВТОРНАЯ ПРОВЕРКА: проверяем еще раз ВСЕ записи с такими координатами (на случай параллельных запросов)
        cursor.execute('''
            SELECT id, status, supply_id, coin_description
            FROM coin_locations
            WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
        ''', (album, sheet, row, cell))
        
        final_all_cells = cursor.fetchall()
        
        # Проверяем, есть ли уже занятые ячейки
        final_occupied = []
        for c in final_all_cells:
            if hasattr(c, 'keys'):
                c_status = c['status']
            else:
                c_status = c[1] if len(c) > 1 else 'empty'
            
            if c_status == 'occupied':
                final_occupied.append(c)
        
        if final_occupied:
            # Ячейка занята - возвращаем ошибку конфликта
            import json as json_lib
            final_cell = final_occupied[0]
            if hasattr(final_cell, 'keys'):
                final_supply_id = final_cell['supply_id'] if 'supply_id' in final_cell.keys() else None
            else:
                final_supply_id = final_cell[2] if len(final_cell) > 2 else None
            
            conflict_message = f'Ячейка {album}-{sheet:02d}-{row}-{cell} уже занята'
            
            if final_supply_id:
                cursor.execute('SELECT supply_number FROM supplies WHERE ROWID = ?', (final_supply_id,))
                final_supply_row = cursor.fetchone()
                if final_supply_row:
                    final_supply_number = final_supply_row[0] if hasattr(final_supply_row, 'keys') else final_supply_row[0]
                    conflict_message += f' (поставка {final_supply_number})'
            
            conn.close()
            return jsonify({
                'success': False,
                'error': conflict_message,
                'conflict': True,
                'coordinates': f"{album}{sheet:02d}{row}{cell}"
            }), 409  # 409 Conflict
        
        # Получаем ID ячейки для обновления (берем первую свободную или созданную)
        cell_id_for_update = None
        if not final_all_cells:
            # Ячейка не существует - создаем её
            temp_identifier = f"EMPTY_{album}_{sheet:02d}_{row}_{cell}"
            cursor.execute('''
                INSERT INTO coin_locations 
                (coin_identifier, album_number, sheet_number, row_number, cell_number, status)
                VALUES (?, ?, ?, ?, ?, 'empty')
            ''', (temp_identifier, album, sheet, row, cell))
            conn.commit()
            # Получаем созданную ячейку
            cursor.execute('''
                SELECT id
                FROM coin_locations
                WHERE album_number = ? AND sheet_number = ? AND row_number = ? AND cell_number = ?
                LIMIT 1
            ''', (album, sheet, row, cell))
            created_cell = cursor.fetchone()
            if created_cell:
                cell_id_for_update = created_cell['id'] if hasattr(created_cell, 'keys') else created_cell[0]
        else:
            # Берем первую свободную ячейку
            for c in final_all_cells:
                if hasattr(c, 'keys'):
                    c_status = c['status']
                else:
                    c_status = c[1] if len(c) > 1 else 'empty'
                
                if c_status != 'occupied':
                    cell_id_for_update = c['id'] if hasattr(c, 'keys') else c[0]
                    break
        
        # Формируем идентификатор (5 цифр для всех альбомов, включая альбом 6)
        code = f"{album}{sheet:02d}{row}{cell}"
        coin_identifier = f"{supply_number}*{code}"
        
        # Обновляем конкретную ячейку по ID (более безопасно, чем по координатам)
        # Используем условие WHERE status != 'occupied' чтобы предотвратить перезапись занятых ячеек
        if cell_id_for_update:
            cursor.execute('''
                UPDATE coin_locations
                SET coin_identifier = ?,
                    supply_id = ?,
                    coin_description = ?,
                    status = 'occupied',
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status != 'occupied'
            ''', (coin_identifier, supply_id, coin_description, cell_id_for_update))
            
            # Проверяем, была ли обновлена хотя бы одна строка
            if cursor.rowcount == 0:
                # Ячейка уже была занята (статус изменился между проверкой и обновлением)
                conn.close()
                return jsonify({
                    'success': False,
                    'error': f'Ячейка {album}-{sheet:02d}-{row}-{cell} уже занята (конфликт при параллельном добавлении)',
                    'conflict': True,
                    'coordinates': f"{album}{sheet:02d}{row}{cell}"
                }), 409  # 409 Conflict
        else:
            # Если не удалось получить ID ячейки - ошибка
            conn.close()
            return jsonify({
                'success': False,
                'error': f'Не удалось определить ячейку для обновления',
                'conflict': True,
                'coordinates': f"{album}{sheet:02d}{row}{cell}"
            }), 500
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Монета успешно добавлена'
        })
        
    except Exception as e:
        import traceback
        print(f"Ошибка добавления монеты: {e}")
        print(traceback.format_exc())
        if 'conn' in locals():
            conn.close()
        return jsonify({'success': False, 'error': str(e)}), 500

# API для платежей по заказам
@app.route('/api/orders/<int:order_id>/payments', methods=['GET'])
def api_get_order_payments(order_id):
    """Получить список платежей по заказу"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, order_id, payment_amount, payment_date, payment_method, notes, created_at
            FROM order_payments
            WHERE order_id = ?
            ORDER BY payment_date DESC, created_at DESC
        ''', (order_id,))
        
        payments = []
        for row in cursor.fetchall():
            if hasattr(row, 'keys'):
                payments.append({
                    'id': row['id'],
                    'order_id': row['order_id'],
                    'payment_amount': float(row['payment_amount']),
                    'payment_date': row['payment_date'],
                    'payment_method': row['payment_method'] or '',
                    'notes': row['notes'] or '',
                    'created_at': row['created_at']
                })
            else:
                payments.append({
                    'id': row[0],
                    'order_id': row[1],
                    'payment_amount': float(row[2]),
                    'payment_date': row[3],
                    'payment_method': row[4] or '' if len(row) > 4 else '',
                    'notes': row[5] or '' if len(row) > 5 else '',
                    'created_at': row[6] if len(row) > 6 else ''
                })
        
        conn.close()
        return jsonify(payments)
        
    except Exception as e:
        print(f"Ошибка API get order payments: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/payments', methods=['POST'])
def api_add_order_payment(order_id):
    """Добавить платеж по заказу"""
    try:
        data = request.get_json()
        payment_amount = float(data.get('payment_amount', 0))
        payment_date = data.get('payment_date', '').strip()
        payment_method = data.get('payment_method', '').strip()
        notes = data.get('notes', '').strip()
        
        if payment_amount <= 0:
            return jsonify({'error': 'Сумма платежа должна быть больше 0'}), 400
        
        if not payment_date:
            from datetime import datetime
            payment_date = datetime.now().strftime('%Y-%m-%d')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем существование заказа
        cursor.execute('SELECT id, total_amount, owed_amount, payment_status FROM orders WHERE id = ?', (order_id,))
        order = cursor.fetchone()
        if not order:
            conn.close()
            return jsonify({'error': 'Заказ не найден'}), 404
        
        if hasattr(order, 'keys'):
            current_owed = float(order['owed_amount'] or 0)
        else:
            current_owed = float(order[2] or 0) if len(order) > 2 else 0
        
        # Добавляем платеж
        cursor.execute('''
            INSERT INTO order_payments (order_id, payment_amount, payment_date, payment_method, notes)
            VALUES (?, ?, ?, ?, ?)
        ''', (order_id, payment_amount, payment_date, payment_method, notes))
        
        # Пересчитываем owed_amount с учетом платежей
        cursor.execute('''
            SELECT COALESCE(SUM(payment_amount), 0) as total_paid
            FROM order_payments
            WHERE order_id = ?
        ''', (order_id,))
        
        total_paid_result = cursor.fetchone()
        total_paid = 0.0
        if total_paid_result:
            if hasattr(total_paid_result, 'keys'):
                total_paid = float(total_paid_result['total_paid'] or 0)
            else:
                total_paid = float(total_paid_result[0] or 0)
        
        # Получаем total_amount заказа
        if hasattr(order, 'keys'):
            total_amount = float(order['total_amount'] or 0)
            payment_status = order['payment_status'] or ''
        else:
            total_amount = float(order[1] or 0) if len(order) > 1 else 0
            payment_status = order[3] or '' if len(order) > 3 else ''
        
        # Рассчитываем новый owed_amount
        new_owed_amount = max(0.0, total_amount - total_paid)
        
        # Если оплачено полностью, обновляем статус
        if new_owed_amount == 0 and payment_status != 'Полностью':
            cursor.execute('''
                UPDATE orders
                SET owed_amount = ?,
                    payment_status = 'Полностью',
                    payment_date = ?
                WHERE id = ?
            ''', (0.0, payment_date, order_id))
        else:
            cursor.execute('''
                UPDATE orders
                SET owed_amount = ?
                WHERE id = ?
            ''', (new_owed_amount, order_id))
        
        conn.commit()
        payment_id = cursor.lastrowid
        conn.close()
        
        return jsonify({
            'success': True,
            'id': payment_id,
            'owed_amount': new_owed_amount,
            'total_paid': total_paid
        })
        
    except Exception as e:
        print(f"Ошибка API add order payment: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/orders/<int:order_id>/payments/<int:payment_id>', methods=['DELETE'])
def api_delete_order_payment(order_id, payment_id):
    """Удалить платеж по заказу"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Удаляем платеж
        cursor.execute('DELETE FROM order_payments WHERE id = ? AND order_id = ?', (payment_id, order_id))
        
        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Платеж не найден'}), 404
        
        # Пересчитываем owed_amount
        cursor.execute('SELECT total_amount, payment_status FROM orders WHERE id = ?', (order_id,))
        order = cursor.fetchone()
        
        if order:
            if hasattr(order, 'keys'):
                total_amount = float(order['total_amount'] or 0)
            else:
                total_amount = float(order[0] or 0) if len(order) > 0 else 0
            
            cursor.execute('''
                SELECT COALESCE(SUM(payment_amount), 0) as total_paid
                FROM order_payments
                WHERE order_id = ?
            ''', (order_id,))
            
            total_paid_result = cursor.fetchone()
            total_paid = 0.0
            if total_paid_result:
                if hasattr(total_paid_result, 'keys'):
                    total_paid = float(total_paid_result['total_paid'] or 0)
                else:
                    total_paid = float(total_paid_result[0] or 0)
            
            new_owed_amount = max(0.0, total_amount - total_paid)
            
            # Если был статус "Полностью", но теперь есть долг - меняем статус
            if hasattr(order, 'keys'):
                payment_status = order['payment_status'] or ''
            else:
                payment_status = order[1] or '' if len(order) > 1 else ''
            
            if new_owed_amount > 0 and payment_status == 'Полностью':
                cursor.execute('''
                    UPDATE orders
                    SET owed_amount = ?,
                        payment_status = 'Рассрочка'
                    WHERE id = ?
                ''', (new_owed_amount, order_id))
            else:
                cursor.execute('''
                    UPDATE orders
                    SET owed_amount = ?
                    WHERE id = ?
                ''', (new_owed_amount, order_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'owed_amount': new_owed_amount
        })
        
    except Exception as e:
        logger.error(f"Ошибка API delete order payment: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    logger.info("SET99 CoinsTrade v2.10 - Новое приложение")
    logger.info("Приложение запущено на http://localhost:5002")
    app.run(host='0.0.0.0', port=5002, debug=True)
