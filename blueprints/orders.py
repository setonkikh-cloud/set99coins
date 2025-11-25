from flask import Blueprint, jsonify, request, send_from_directory, Response
import os
import json
import sqlite3
import datetime
import pandas as pd
from werkzeug.utils import secure_filename

from utils import get_db_connection, fix_encoding
from config import DATABASE, UPLOAD_FOLDER, ALLOWED_EXTENSIONS
from blueprints.supplies import calculate_supply_dates_auto
from services.order_utils import (
    merge_duplicate_supplies_in_order,
    subtract_from_order_36857,
    remove_coins_from_sheets_for_order,
)

orders_bp = Blueprint('orders', __name__)

@orders_bp.route('/api/orders', methods=['GET'])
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
                o.discount_manual_override,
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
                'discount_manual_override': bool(order['discount_manual_override']) if 'discount_manual_override' in order.keys() else False,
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

@orders_bp.route('/api/orders/<int:order_id>', methods=['GET'])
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
            order['discount_manual_override'] = bool(order.get('discount_manual_override', 0))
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

@orders_bp.route('/api/orders/<int:order_id>/linked', methods=['GET'])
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

@orders_bp.route('/api/dashboard/loans', methods=['GET'])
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

@orders_bp.route('/api/loans/detail', methods=['GET'])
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

@orders_bp.route('/api/loans/repay/plan', methods=['POST'])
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

@orders_bp.route('/api/loans/repay', methods=['POST'])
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

@orders_bp.route('/api/dashboard/commissions', methods=['GET'])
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

@orders_bp.route('/api/commissions/pay', methods=['POST'])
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

@orders_bp.route('/api/commissions/detail', methods=['GET'])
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

@orders_bp.route('/api/dashboard/reservations', methods=['GET'])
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

@orders_bp.route('/api/dashboard/sales', methods=['GET'])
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

@orders_bp.route('/api/supplies/oversold', methods=['GET'])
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

@orders_bp.route('/api/dashboard/notifications', methods=['GET'])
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

@orders_bp.route('/api/dashboard/notifications/mark-read', methods=['POST'])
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

# API для заказов (дополнительные методы)


@orders_bp.route('/api/orders/<int:order_id>', methods=['PUT'])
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
        
        if 'discount_manual_override' in data:
            update_fields.append('discount_manual_override = ?')
            update_values.append(1 if data.get('discount_manual_override') else 0)
        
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

@orders_bp.route('/api/orders/<int:order_id>', methods=['DELETE'])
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

@orders_bp.route('/api/orders/<int:order_id>/items', methods=['GET'])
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

@orders_bp.route('/api/orders/<int:order_id>/items', methods=['POST'])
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

@orders_bp.route('/api/orders/<int:order_id>/items/<int:item_id>', methods=['PUT'])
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

@orders_bp.route('/api/orders/<int:order_id>/items', methods=['DELETE'])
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

@orders_bp.route('/api/orders/<int:order_id>/items/<int:item_id>', methods=['DELETE'])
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

@orders_bp.route('/api/orders/<int:order_id>/items', methods=['PUT'])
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

@orders_bp.route('/api/orders', methods=['POST'])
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
                delivery_address, notes, payment_date, owed_amount, linked_order_id,
                discount_manual_override
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
            data.get('linked_order_id') or None,
            1 if data.get('discount_manual_override') else 0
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
            order_dict['discount_manual_override'] = bool(order_dict.get('discount_manual_override', 0))
            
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

@orders_bp.route('/api/orders/import-excel', methods=['POST'])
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

@orders_bp.route('/api/orders/<int:order_id>/upload-file', methods=['POST'])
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

@orders_bp.route('/api/orders/<int:order_id>/files', methods=['GET'])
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

@orders_bp.route('/api/orders/<int:order_id>/files/<int:file_id>/download', methods=['GET'])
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

@orders_bp.route('/api/orders/<int:order_id>/files/<int:file_id>', methods=['DELETE'])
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

@orders_bp.route('/api/orders/<int:order_id>/files/<int:file_id>/import', methods=['POST'])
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

@orders_bp.route('/api/orders/completed-with-reserved', methods=['GET'])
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

@orders_bp.route('/api/orders/import-old-excel', methods=['POST'])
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
                                    print(f"DEBUG: Найден контрагент в строке 11, колонка {col_idx + 1}: {contractor_name}")
                                    break
                        
                        # Если не нашли в строке 11, проверяем строку 12 (индекс 11)
                        if not contractor_name and sheet.nrows > 11:
                            row_12 = sheet.row(11)
                            logger.debug(f"Проверяем строку 12 (индекс 11), колонок: {len(row_12)}")
                            row_12_values = []
                            for col_idx in range(min(10, len(row_12))):
                                val = row_12[col_idx].value if col_idx < len(row_12) else None
                                row_12_values.append(f"col{col_idx+1}={val}")
                            print(f"DEBUG: Строка 12 содержит: {', '.join(row_12_values)}")
                            
                            # Проверяем колонку B (индекс 1) строки 12
                            if len(row_12) > 1 and row_12[1].value:
                                potential_name = str(row_12[1].value).strip()
                                print(f"DEBUG: Значение в колонке B строки 12: '{potential_name}'")
                                excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар']
                                if potential_name and potential_name.lower() not in excluded_values:
                                    contractor_name = potential_name
                                    print(f"DEBUG: Найден контрагент в строке 12, колонка B: {contractor_name}")
                    
                    # Если все еще не нашли, проверяем колонку B строки 11
                    if not contractor_name and len(row_11) > 1:
                        col_b_value = row_11[1].value
                        if col_b_value:
                            potential_name = str(col_b_value).strip()
                            excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар']
                            if potential_name and potential_name.lower() not in excluded_values:
                                contractor_name = potential_name
                                print(f"DEBUG: Найден контрагент в строке 11, колонка B: {contractor_name}")
                    
                    # Если не нашли в колонке B, проверяем другие колонки в строке 11
                    if not contractor_name:
                        excluded_values = ['заказчик', 'customer', '', 'наименование товара', 'наименование', 'товар']
                        for col_idx in range(2, min(5, len(row_11))):
                            if row_11[col_idx].value:
                                potential_name = str(row_11[col_idx].value).strip()
                                if potential_name and potential_name.lower() not in excluded_values:
                                    contractor_name = potential_name
                                    print(f"DEBUG: Найден контрагент в строке 11, колонка {col_idx + 1}: {contractor_name}")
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
                                print(f"DEBUG: Найден контрагент в строке {check_row_idx + 1}, колонка B: {contractor_name}")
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
            
            print(f"DEBUG: Индексы колонок - supply={supply_col_idx} (колонка B), qty={qty_col_idx} (колонка H, индекс 7), total={total_col_idx} (колонка J, индекс 9)")
            print(f"DEBUG: Строка заголовков: {header_row_idx + 1}")
            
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
            
            print(f"DEBUG: Начинаем чтение позиций с строки {header_row_idx + 2} до {sheet.nrows}")
            
            for row_idx in range(header_row_idx + 1, sheet.nrows):
                row = sheet.row(row_idx)
                
                # Выводим первые 5 строк для отладки (независимо от содержимого)
                if row_idx < header_row_idx + 6:
                    row_debug = []
                    for col_idx in range(min(10, len(row))):
                        val = row[col_idx].value if col_idx < len(row) else None
                        row_debug.append(f"col{col_idx+1}={repr(val)}")
                    print(f"DEBUG: Строка {row_idx + 1} (индекс {row_idx}): {', '.join(row_debug)}")
                
                # Пропускаем пустые строки
                if len(row) == 0:
                    if row_idx < header_row_idx + 6:
                        print(f"DEBUG: Строка {row_idx + 1} пропущена - пустая (len=0)")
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
                            print(f"DEBUG: Строка {row_idx + 1} пропущена - найдено 'Итого' в первой колонке: '{first_cell_str}'")
                        continue
                
                if row_idx < header_row_idx + 6:
                    print(f"DEBUG: Строка {row_idx + 1} - supply='{supply_number_raw}', qty={quantity}, total={total_price}")
                
                # Пропускаем если нулевые значения (нет суммы и количества)
                if total_price == 0 and quantity == 0:
                    if row_idx < header_row_idx + 6:
                        print(f"DEBUG: Строка {row_idx + 1} пропущена - нулевые значения (total=0, qty=0)")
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
                        print(f"DEBUG: Строка {row_idx + 1} - СДЭК (доставка): {total_price}")
                    continue  # Пропускаем добавление позиции
                elif 'ПОЧТА РОССИИ' in supply_number.upper() or ('ПОЧТА' in supply_number.upper() and 'РОССИИ' in supply_number.upper()):
                    # Это стоимость доставки, сохраняем отдельно
                    delivery_cost += total_price
                    if row_idx < header_row_idx + 6:
                        print(f"DEBUG: Строка {row_idx + 1} - Почта России (доставка): {total_price}")
                    continue  # Пропускаем добавление позиции
                
                # Пропускаем если нет поставки
                if not supply_number or supply_number == '':
                    if row_idx < header_row_idx + 6:
                        print(f"DEBUG: Строка {row_idx + 1} пропущена - нет номера поставки (supply_number_raw='{supply_number_raw}')")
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
                        print(f"DEBUG: Строка {row_idx + 1} - поставка '{supply_number}' не найдена, создаем с ALERT")
                else:
                    supply_id = supply[0] if isinstance(supply, tuple) else supply['ROWID']
                    coin_description = ''
                    if row_idx < header_row_idx + 6:
                        print(f"DEBUG: Строка {row_idx + 1} - найдена поставка '{supply_number}', supply_id={supply_id}")
                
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
                print(f"DEBUG: Добавлена позиция #{items_processed}: supply_id={supply_id}, supply_number={supply_number}, qty={quantity}, total={total_price}, description='{coin_description}'")
                
                total_order_amount += total_price
            
            print(f"DEBUG: Всего обработано позиций: {items_processed}, общая сумма: {total_order_amount}, доставка: {delivery_cost}")
            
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
            print(f"Ошибка импорта старого заказа: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({'success': False, 'error': f'Ошибка импорта: {str(e)}'}), 500
        
    except Exception as e:
        print(f"Ошибка импорта старого заказа: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'success': False, 'error': str(e)}), 500

