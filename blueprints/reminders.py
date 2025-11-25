from flask import Blueprint, jsonify, request
import traceback

from utils import get_db_connection

reminders_bp = Blueprint('reminders', __name__)

@reminders_bp.route('/api/reminders/dashboard', methods=['GET'])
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

@reminders_bp.route('/api/reminders/list', methods=['GET'])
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

@reminders_bp.route('/api/reminders/mark', methods=['POST'])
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

@reminders_bp.route('/api/reminders/stats', methods=['GET'])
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

