#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Blueprint для работы с контрагентами
"""
from flask import Blueprint, render_template, jsonify, request
from utils import get_db_connection, fix_encoding, get_contractor_type_name

# Создаем Blueprint
contractors_bp = Blueprint('contractors', __name__)

@contractors_bp.route('/contractors')
def contractors():
    """Страница контрагентов"""
    return render_template('contractors.html')

@contractors_bp.route('/api/contractors')
def api_contractors():
    """API для получения списка контрагентов"""
    try:
        conn = get_db_connection()
        
        # Получаем всех контрагентов с информацией о торговой площадке и стране
        contractors = conn.execute('''
            SELECT 
                c.id,
                c.login,
                c.full_name,
                c.phone,
                c.contractor_type,
                c.address,
                c.sdek,
                c.platform_id,
                c.avatar_url,
                c.trading_platform_id,
                c.country_id,
                c.discount_enabled,
                c.discount_amount,
                c.discount_percent,
                c.delivery_free,
                c.delivery_amount,
                c.delivery_cost,
                tp.name as trading_platform_name,
                tp.logo_url as trading_platform_logo,
                tp.buyer_url_mask,
                tp.order_url_mask,
                co.name as country_name,
                co.code as country_code,
                co.flag_url as country_flag_url
            FROM contractors c
            LEFT JOIN trading_platforms tp ON c.trading_platform_id = tp.id
            LEFT JOIN countries co ON c.country_id = co.id
            ORDER BY c.id DESC
        ''').fetchall()
        
        result = []
        for contractor in contractors:
            result.append({
                'id': contractor['id'],
                'login': fix_encoding(contractor['login']),
                'full_name': fix_encoding(contractor['full_name']),
                'phone': contractor['phone'] or '',
                'contractor_type': contractor['contractor_type'],
                'contractor_type_name': get_contractor_type_name(contractor['contractor_type']),
                'address': fix_encoding(contractor['address']),
                'sdek': contractor['sdek'] or '',
                'platform_id': contractor['platform_id'] or '',
                'avatar_url': contractor['avatar_url'] or '',
                'trading_platform_id': contractor['trading_platform_id'],
                'trading_platform_name': contractor['trading_platform_name'],
                'trading_platform_logo': contractor['trading_platform_logo'],
                'buyer_url_mask': contractor['buyer_url_mask'],
                'order_url_mask': contractor['order_url_mask'],
                'country_id': contractor['country_id'],
                'country_name': contractor['country_name'],
                'country_code': contractor['country_code'],
                'country_flag_url': contractor['country_flag_url'],
                'discount_enabled': bool(contractor['discount_enabled']),
                'discount_amount': contractor['discount_amount'] or '0,00',
                'discount_percent': contractor['discount_percent'] or '0',
                'delivery_free': bool(contractor['delivery_free']),
                'delivery_amount': contractor['delivery_amount'] or '0,00',
                'delivery_cost': contractor['delivery_cost'] or '0,00'
            })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        print(f"Ошибка API contractors: {e}")
        return jsonify({'error': str(e)}), 500

@contractors_bp.route('/api/contractors/<int:contractor_id>')
def api_contractor_detail(contractor_id):
    """API для получения конкретного контрагента"""
    try:
        conn = get_db_connection()
        
        contractor = conn.execute('''
            SELECT 
                c.id,
                c.login,
                c.full_name,
                c.phone,
                c.contractor_type,
                c.address,
                c.sdek,
                c.platform_id,
                c.avatar_url,
                c.trading_platform_id,
                c.country_id,
                c.discount_enabled,
                c.discount_amount,
                c.discount_percent,
                c.delivery_free,
                c.delivery_amount,
                c.delivery_cost,
                c.tag_inactive,
                c.tag_foreigner,
                c.tag_scan,
                c.tag_postpaid,
                c.is_personal_meeting,
                tp.name as trading_platform_name,
                tp.logo_url as trading_platform_logo,
                tp.buyer_url_mask,
                tp.order_url_mask,
                co.name as country_name,
                co.code as country_code,
                co.flag_url as country_flag_url
            FROM contractors c
            LEFT JOIN trading_platforms tp ON c.trading_platform_id = tp.id
            LEFT JOIN countries co ON c.country_id = co.id
            WHERE c.id = ?
        ''', (contractor_id,)).fetchone()
        
        if contractor:
            # Безопасное получение is_personal_meeting (поле может отсутствовать в старых БД)
            # sqlite3.Row не поддерживает .get(), используем try-except
            is_personal_meeting_value = 0
            try:
                is_personal_meeting_value = contractor['is_personal_meeting'] or 0
            except (KeyError, IndexError):
                # Поле отсутствует - используем значение по умолчанию
                is_personal_meeting_value = 0
            
            result = {
                'id': contractor['id'],
                'login': fix_encoding(contractor['login']),
                'full_name': fix_encoding(contractor['full_name']),
                'phone': contractor['phone'] or '',
                'contractor_type': contractor['contractor_type'],
                'contractor_type_name': get_contractor_type_name(contractor['contractor_type']),
                'address': fix_encoding(contractor['address']),
                'sdek': contractor['sdek'] or '',
                'platform_id': contractor['platform_id'] or '',
                'avatar_url': contractor['avatar_url'] or '',
                'trading_platform_id': contractor['trading_platform_id'],
                'trading_platform_name': contractor['trading_platform_name'],
                'trading_platform_logo': contractor['trading_platform_logo'],
                'buyer_url_mask': contractor['buyer_url_mask'],
                'order_url_mask': contractor['order_url_mask'],
                'country_id': contractor['country_id'],
                'country_name': contractor['country_name'],
                'country_code': contractor['country_code'],
                'country_flag_url': contractor['country_flag_url'],
                'discount_enabled': bool(contractor['discount_enabled']),
                'discount_amount': contractor['discount_amount'] or '0,00',
                'discount_percent': contractor['discount_percent'] or '0',
                'delivery_free': bool(contractor['delivery_free']),
                'delivery_amount': contractor['delivery_amount'] or '0,00',
                'delivery_cost': contractor['delivery_cost'] or '0,00',
                'tag_inactive': bool(contractor['tag_inactive']),
                'tag_foreigner': bool(contractor['tag_foreigner']),
                'tag_scan': bool(contractor['tag_scan']),
                'tag_postpaid': bool(contractor['tag_postpaid']),
                'is_personal_meeting': bool(is_personal_meeting_value)
            }
            conn.close()
            return jsonify(result)
        else:
            conn.close()
            return jsonify({'error': 'Контрагент не найден'}), 404
        
    except Exception as e:
        print(f"Ошибка API contractor detail: {e}")
        return jsonify({'error': str(e)}), 500

@contractors_bp.route('/api/contractors/<int:contractor_id>/orders', methods=['GET'])
def api_contractor_orders(contractor_id):
    """API для получения заказов конкретного контрагента"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                o.id,
                o.item_number,
                o.quantity,
                o.total_amount,
                o.created_at,
                o.has_problem,
                o.status,
                o.payment_status,
                o.problem_description
            FROM orders o
            WHERE o.contractor_id = ?
            ORDER BY o.created_at DESC, o.id DESC
        ''', (contractor_id,))
        
        orders = cursor.fetchall()
        conn.close()
        
        result = []
        for order in orders:
            # Обрабатываем как Row объект или как tuple
            if hasattr(order, 'keys'):
                result.append({
                    'id': order['id'],
                    'item_number': order['item_number'] or order['id'],
                    'quantity': order['quantity'] or 0,
                    'total_amount': order['total_amount'] or 0,
                    'created_at': order['created_at'] or '',
                    'has_problem': bool(order['has_problem'] or 0),
                    'status': fix_encoding(order['status']) if order['status'] else '',
                    'payment_status': fix_encoding(order['payment_status']) if order['payment_status'] else '',
                    'problem_description': fix_encoding(order['problem_description']) if 'problem_description' in order.keys() and order['problem_description'] else ''
                })
            else:
                result.append({
                    'id': order[0] if len(order) > 0 else 0,
                    'item_number': order[1] if len(order) > 1 and order[1] else (order[0] if len(order) > 0 else 0),
                    'quantity': order[2] if len(order) > 2 else 0,
                    'total_amount': order[3] if len(order) > 3 else 0,
                    'created_at': order[4] if len(order) > 4 else '',
                    'has_problem': bool(order[5] if len(order) > 5 else 0),
                    'status': fix_encoding(order[6]) if len(order) > 6 and order[6] else '',
                    'payment_status': fix_encoding(order[7]) if len(order) > 7 and order[7] else '',
                    'problem_description': fix_encoding(order[8]) if len(order) > 8 and order[8] else ''
                })
        
        return jsonify(result)
        
    except Exception as e:
        import traceback
        print(f"Ошибка получения заказов контрагента: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@contractors_bp.route('/api/contractors/<int:contractor_id>/problem-orders', methods=['GET'])
def api_contractor_problem_orders(contractor_id):
    """API для получения проблемных заказов контрагента"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                o.id,
                o.item_number,
                o.status,
                o.payment_status,
                o.created_at,
                o.problem_description
            FROM orders o
            WHERE o.contractor_id = ? AND o.has_problem = 1
            ORDER BY o.created_at DESC, o.id DESC
        ''', (contractor_id,))
        
        orders = cursor.fetchall()
        conn.close()
        
        result = []
        for order in orders:
            # Обрабатываем как Row объект или как tuple
            if hasattr(order, 'keys'):
                result.append({
                    'id': order['id'],
                    'item_number': order['item_number'] or '',
                    'status': fix_encoding(order['status']) if order['status'] else '',
                    'payment_status': fix_encoding(order['payment_status']) if order['payment_status'] else '',
                    'created_at': order['created_at'] or '',
                    'problem_description': fix_encoding(order['problem_description']) if order['problem_description'] else ''
                })
            else:
                result.append({
                    'id': order[0] if len(order) > 0 else 0,
                    'item_number': order[1] if len(order) > 1 else '',
                    'status': fix_encoding(order[2]) if len(order) > 2 and order[2] else '',
                    'payment_status': fix_encoding(order[3]) if len(order) > 3 and order[3] else '',
                    'created_at': order[4] if len(order) > 4 else '',
                    'problem_description': fix_encoding(order[5]) if len(order) > 5 and order[5] else ''
                })
        
        return jsonify(result)
        
    except Exception as e:
        import traceback
        print(f"Ошибка получения проблемных заказов контрагента: {e}")
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@contractors_bp.route('/api/contractors/<int:contractor_id>/supplies', methods=['GET'])
def api_contractor_supplies(contractor_id):
    """API для получения поставок конкретного контрагента с расчетом рентабельности"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Получаем все поставки контрагента
        # ВАЖНО: используем ROWID, так как в order_items.supply_id хранится ROWID поставки
        cursor.execute('''
            SELECT 
                s.ROWID,
                s.supply_number,
                s.purchase_date,
                s.total_coins,
                s.total_amount
            FROM supplies s
            WHERE s.supplier_id = ?
            ORDER BY s.purchase_date DESC, s.ROWID DESC
        ''', (contractor_id,))
        
        supplies = cursor.fetchall()
        
        result = []
        for supply in supplies:
            supply_id = supply[0]  # Это ROWID
            total_amount = float(supply[4]) if supply[4] else 0
            supply_number = supply[1] or ''
            
            # Проверяем тип поставки (для правильного определения исключений)
            # Используем ROWID для поиска, так как supply_id - это ROWID
            cursor.execute('SELECT is_loan, loan_amount, is_commission, is_consignment FROM supplies WHERE ROWID = ?', (supply_id,))
            type_row = cursor.fetchone()
            is_loan = bool(type_row[0]) if type_row and type_row[0] else False
            loan_amount = float(type_row[1]) if type_row and type_row[1] else 0.0
            is_commission = bool(type_row[2]) if type_row and type_row[2] else False
            is_consignment = bool(type_row[3]) if type_row and type_row[3] else False
            
            # Исключаем из расчета рентабельности:
            # - активные займы (is_loan = 1 AND loan_amount > 0) - после погашения рассчитываем
            # - комиссионные, под реализацию
            # - бесплатные поставки (<= 1 рубль, Legacy, одна буква, V1, R1)
            is_active_loan = is_loan and loan_amount > 0
            is_free_supply = total_amount <= 1.0 or supply_number == 'Legacy' or (len(supply_number) == 1 and supply_number.isalpha() and not is_commission) or supply_number in ['V1', 'R1']
            
            # Получаем процент комиссии для комиссионных поставок
            cursor.execute('SELECT commission_percent FROM supplies WHERE ROWID = ?', (supply_id,))
            commission_row = cursor.fetchone()
            commission_percent = float(commission_row[0]) if commission_row and commission_row[0] else 0.0
            
            # Инициализируем переменные по умолчанию
            total_sales = 0.0
            profit = 0.0
            profitability = None
            
            # Получаем сумму всех продаж по этой поставке из order_items
            # Это нужно для всех типов поставок (кроме активных займов)
            if not is_active_loan:
                cursor.execute('''
                    SELECT COALESCE(SUM(oi.total_price), 0)
                    FROM order_items oi
                    LEFT JOIN orders o ON oi.order_id = o.id
                    WHERE oi.supply_id = ?
                      AND o.payment_status = 'Полностью'
                ''', (supply_id,))
                
                sales_row = cursor.fetchone()
                total_sales = float(sales_row[0]) if sales_row and sales_row[0] else 0.0
            
            # Рассчитываем прибыль и рентабельность в зависимости от типа поставки
            if is_commission:
                # Для комиссионных: прибыль = комиссионная доля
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
                'id': supply_id,
                'supply_number': supply[1] or '',
                'purchase_date': supply[2] or '',
                'total_coins': supply[3] or 0,
                'total_amount': total_amount,
                'total_sales': total_sales,
                'profit': profit,
                'profitability': round(profitability, 2) if profitability is not None else None,
                'supply_type': supply_type
            })
        
        conn.close()
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@contractors_bp.route('/api/contractors/<int:contractor_id>/commission-payments', methods=['GET'])
def api_contractor_commission_payments(contractor_id):
    """API для получения комиссионных выплат конкретного контрагента"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, существует ли таблица supplier_payments
        cursor.execute('''
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name='supplier_payments'
        ''')
        
        table_exists = cursor.fetchone()
        
        if not table_exists:
            # Если таблицы нет, возвращаем пустой объект с полями payments и total_amount
            conn.close()
            return jsonify({
                'payments': [],
                'total_amount': 0
            })
        
        # Получаем все выплаты по комиссиям для данного контрагента
        cursor.execute('''
            SELECT 
                id,
                supplier_id,
                date_payment,
                sum_payment,
                comment,
                related_supplies
            FROM supplier_payments
            WHERE supplier_id = ?
            ORDER BY date_payment DESC, id DESC
        ''', (contractor_id,))
        
        payments = cursor.fetchall()
        
        result = []
        total_amount = 0.0
        
        for payment in payments:
            amount = float(payment[3]) if payment[3] else 0
            total_amount += amount
            
            result.append({
                'id': payment[0],
                'supplier_id': payment[1],
                'date_payment': payment[2] or '',
                'sum_payment': amount,
                'comment': payment[4] or '',
                'related_supplies': payment[5] or ''
            })
        
        conn.close()
        
        # Добавляем общую сумму в ответ
        return jsonify({
            'payments': result,
            'total_amount': round(total_amount, 2)
        })
        
    except Exception as e:
        # Если ошибка (например, таблица не существует или другое), возвращаем пустой список
        return jsonify({
            'payments': [],
            'total_amount': 0
        })

@contractors_bp.route('/api/contractors/<int:contractor_id>', methods=['PUT'])
def api_update_contractor(contractor_id):
    """API для обновления данных контрагента"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Нет данных для обновления'}), 400
        
        conn = get_db_connection()
        
        # Проверяем, существует ли контрагент
        contractor = conn.execute('SELECT id FROM contractors WHERE id = ?', (contractor_id,)).fetchone()
        if not contractor:
            conn.close()
            return jsonify({'error': 'Контрагент не найден'}), 404
        
        # Обновляем данные
        update_fields = []
        update_values = []
        
        if 'login' in data:
            update_fields.append('login = ?')
            update_values.append(data['login'])
        
        if 'full_name' in data:
            update_fields.append('full_name = ?')
            update_values.append(data['full_name'])
        
        if 'phone' in data:
            update_fields.append('phone = ?')
            update_values.append(data['phone'])
        
        if 'address' in data:
            update_fields.append('address = ?')
            update_values.append(data['address'])
        
        
        if 'sdek' in data:
            update_fields.append('sdek = ?')
            update_values.append(data['sdek'])
        
        if 'platform_id' in data:
            update_fields.append('platform_id = ?')
            update_values.append(data['platform_id'])
        
        if 'avatar_url' in data:
            update_fields.append('avatar_url = ?')
            update_values.append(data['avatar_url'])
        
        if 'trading_platform_id' in data:
            update_fields.append('trading_platform_id = ?')
            update_values.append(data['trading_platform_id'])
        
        if 'country_id' in data:
            update_fields.append('country_id = ?')
            update_values.append(data['country_id'])
        
        if 'contractor_type' in data:
            # Валидация: роль контрагента должна быть от 1 до 7 (битовые флаги: 1=Покупатель, 2=Поставщик, 4=Комиссионер)
            # Возможные комбинации: 1, 2, 3(1+2), 4, 5(1+4), 6(2+4), 7(1+2+4)
            contractor_type = data['contractor_type']
            if not contractor_type or contractor_type == 0 or contractor_type < 1 or contractor_type > 7:
                conn.close()
                return jsonify({'error': 'Необходимо выбрать хотя бы одну роль контрагента (Покупатель, Поставщик или Комиссионер)'}), 400
            
            # ВАЛИДАЦИЯ: Комиссионер может быть только вместе с Поставщиком
            # Комиссионер = бит 4 (значение 4), Поставщик = бит 2 (значение 2)
            is_commissioner = (contractor_type & 4) == 4
            is_supplier = (contractor_type & 2) == 2
            
            if is_commissioner and not is_supplier:
                conn.close()
                return jsonify({'error': 'Комиссионер может быть выбран только вместе с ролью "Поставщик". Сначала выберите "Поставщик", затем "Комиссионер".'}), 400
            
            update_fields.append('contractor_type = ?')
            update_values.append(contractor_type)
        
        if 'discount_enabled' in data:
            update_fields.append('discount_enabled = ?')
            update_values.append(data['discount_enabled'])
        
        if 'discount_amount' in data:
            update_fields.append('discount_amount = ?')
            update_values.append(data['discount_amount'])
        
        if 'discount_percent' in data:
            update_fields.append('discount_percent = ?')
            update_values.append(data['discount_percent'])
        
        if 'delivery_free' in data:
            update_fields.append('delivery_free = ?')
            update_values.append(data['delivery_free'])
        
        if 'delivery_amount' in data:
            update_fields.append('delivery_amount = ?')
            update_values.append(data['delivery_amount'])
        
        if 'delivery_cost' in data:
            # Проверяем, изменилась ли стоимость доставки
            cursor = conn.cursor()
            cursor.execute('SELECT delivery_cost FROM contractors WHERE id = ?', (contractor_id,))
            old_delivery_cost = cursor.fetchone()
            old_value = old_delivery_cost[0] if old_delivery_cost and old_delivery_cost[0] else None
            new_value = data['delivery_cost']
            
            # Если стоимость изменилась - обновляем дату индексации
            if old_value != new_value:
                update_fields.append('delivery_cost = ?')
                update_values.append(data['delivery_cost'])
                update_fields.append('delivery_cost_updated_at = datetime(\'now\')')
            else:
                update_fields.append('delivery_cost = ?')
                update_values.append(data['delivery_cost'])
        
        # Поля меток
        if 'tag_inactive' in data:
            update_fields.append('tag_inactive = ?')
            update_values.append(data['tag_inactive'])
        
        if 'tag_foreigner' in data:
            update_fields.append('tag_foreigner = ?')
            update_values.append(data['tag_foreigner'])
        
        if 'tag_scan' in data:
            update_fields.append('tag_scan = ?')
            update_values.append(data['tag_scan'])
        
        if 'tag_postpaid' in data:
            update_fields.append('tag_postpaid = ?')
            update_values.append(data['tag_postpaid'])
        
        if 'is_personal_meeting' in data:
            update_fields.append('is_personal_meeting = ?')
            update_values.append(data['is_personal_meeting'])
        
        if update_fields:
            update_values.append(contractor_id)
            query = f"UPDATE contractors SET {', '.join(update_fields)} WHERE id = ?"
            
            conn.execute(query, update_values)
            conn.commit()
            
            print(f"Обновлен контрагент {contractor_id}: {', '.join(update_fields)}")
        
        conn.close()
        return jsonify({'success': True, 'message': 'Контрагент обновлен'})
        
    except Exception as e:
        print(f"Ошибка API update contractor: {e}")
        return jsonify({'error': str(e)}), 500

@contractors_bp.route('/api/contractors/<int:contractor_id>', methods=['DELETE'])
def api_delete_contractor(contractor_id):
    """API для удаления контрагента"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Проверяем, существует ли контрагент
        cursor.execute('SELECT id, login FROM contractors WHERE id = ?', (contractor_id,))
        contractor = cursor.fetchone()
        if not contractor:
            conn.close()
            return jsonify({'error': 'Контрагент не найден'}), 404
        
        # Проверяем, есть ли связанные заказы
        cursor.execute('SELECT COUNT(*) FROM orders WHERE contractor_id = ?', (contractor_id,))
        orders_count = cursor.fetchone()[0]
        
        # Проверяем, есть ли связанные поставки (как поставщик)
        cursor.execute('SELECT COUNT(*) FROM supplies WHERE supplier_id = ?', (contractor_id,))
        supplies_count = cursor.fetchone()[0]
        
        # Проверяем, есть ли связанные напоминания
        cursor.execute('SELECT COUNT(*) FROM reminder_history WHERE contractor_id = ?', (contractor_id,))
        reminders_count = cursor.fetchone()[0]
        
        if orders_count > 0 or supplies_count > 0:
            conn.close()
            return jsonify({
                'error': f'Невозможно удалить контрагента: у него есть связанные данные (заказов: {orders_count}, поставок: {supplies_count})',
                'orders_count': orders_count,
                'supplies_count': supplies_count
            }), 400
        
        # Удаляем связанные напоминания (если есть)
        if reminders_count > 0:
            cursor.execute('DELETE FROM reminder_history WHERE contractor_id = ?', (contractor_id,))
        
        # Удаляем контрагента
        cursor.execute('DELETE FROM contractors WHERE id = ?', (contractor_id,))
        conn.commit()
        
        contractor_login = contractor[1] if hasattr(contractor, '__getitem__') else contractor['login'] if hasattr(contractor, 'keys') else ''
        print(f"Удален контрагент {contractor_id} ({contractor_login})")
        
        conn.close()
        return jsonify({'success': True, 'message': f'Контрагент {contractor_login} успешно удален'})
        
    except Exception as e:
        print(f"Ошибка API delete contractor: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@contractors_bp.route('/api/contractors', methods=['POST'])
def api_create_contractor():
    """API для создания нового контрагента"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'Нет данных для создания'}), 400
        
        # Валидация обязательных полей
        if not data.get('trading_platform_id'):
            return jsonify({'error': 'Торговая площадка обязательна'}), 400
        
        if not data.get('country_id'):
            return jsonify({'error': 'Страна обязательна'}), 400
        
        if not data.get('contractor_type') or data.get('contractor_type') == 0:
            return jsonify({'error': 'Необходимо выбрать хотя бы одну роль контрагента'}), 400
        
        conn = get_db_connection()
        
        # Создаем нового контрагента
        insert_fields = []
        insert_values = []
        placeholders = []
        
        # Обязательные поля
        insert_fields.append('trading_platform_id')
        insert_values.append(data['trading_platform_id'])
        placeholders.append('?')
        
        insert_fields.append('country_id')
        insert_values.append(data['country_id'])
        placeholders.append('?')
        
        insert_fields.append('contractor_type')
        insert_values.append(data['contractor_type'])
        placeholders.append('?')
        
        # Опциональные поля
        if 'login' in data:
            insert_fields.append('login')
            insert_values.append(data['login'])
            placeholders.append('?')
        
        if 'full_name' in data:
            insert_fields.append('full_name')
            insert_values.append(data['full_name'])
            placeholders.append('?')
        
        if 'phone' in data:
            insert_fields.append('phone')
            insert_values.append(data['phone'])
            placeholders.append('?')
        
        if 'address' in data:
            insert_fields.append('address')
            insert_values.append(data['address'])
            placeholders.append('?')
        
        if 'sdek' in data:
            insert_fields.append('sdek')
            insert_values.append(data['sdek'])
            placeholders.append('?')
        
        if 'platform_id' in data:
            insert_fields.append('platform_id')
            insert_values.append(data['platform_id'])
            placeholders.append('?')
        
        if 'avatar_url' in data:
            insert_fields.append('avatar_url')
            insert_values.append(data['avatar_url'])
            placeholders.append('?')
        
        if 'discount_enabled' in data:
            insert_fields.append('discount_enabled')
            insert_values.append(data['discount_enabled'])
            placeholders.append('?')
        
        if 'discount_amount' in data:
            insert_fields.append('discount_amount')
            insert_values.append(data['discount_amount'])
            placeholders.append('?')
        
        if 'discount_percent' in data:
            insert_fields.append('discount_percent')
            insert_values.append(data['discount_percent'])
            placeholders.append('?')
        
        if 'delivery_free' in data:
            insert_fields.append('delivery_free')
            insert_values.append(data['delivery_free'])
            placeholders.append('?')
        
        if 'delivery_amount' in data:
            insert_fields.append('delivery_amount')
            insert_values.append(data['delivery_amount'])
            placeholders.append('?')
        
        if 'delivery_cost' in data:
            insert_fields.append('delivery_cost')
            insert_values.append(data['delivery_cost'])
            placeholders.append('?')
        
        # Поля меток
        if 'tag_inactive' in data:
            insert_fields.append('tag_inactive')
            insert_values.append(data['tag_inactive'])
            placeholders.append('?')
        
        if 'tag_foreigner' in data:
            insert_fields.append('tag_foreigner')
            insert_values.append(data['tag_foreigner'])
            placeholders.append('?')
        
        if 'tag_scan' in data:
            insert_fields.append('tag_scan')
            insert_values.append(data['tag_scan'])
            placeholders.append('?')
        
        if 'tag_postpaid' in data:
            insert_fields.append('tag_postpaid')
            insert_values.append(data['tag_postpaid'])
            placeholders.append('?')
        
        if 'is_personal_meeting' in data:
            insert_fields.append('is_personal_meeting')
            insert_values.append(data['is_personal_meeting'])
            placeholders.append('?')
        
        query = f"INSERT INTO contractors ({', '.join(insert_fields)}) VALUES ({', '.join(placeholders)})"
        
        cursor = conn.cursor()
        cursor.execute(query, insert_values)
        new_contractor_id = cursor.lastrowid
        conn.commit()
        
        print(f"Создан новый контрагент {new_contractor_id}")
        
        conn.close()
        return jsonify({'success': True, 'message': 'Контрагент создан', 'id': new_contractor_id})
        
    except Exception as e:
        print(f"Ошибка API create contractor: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

