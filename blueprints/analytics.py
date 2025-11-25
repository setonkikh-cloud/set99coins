from flask import Blueprint, jsonify, request
from datetime import datetime, timedelta

from utils import get_db_connection

analytics_bp = Blueprint('analytics', __name__)

@analytics_bp.route('/api/analytics/kpi', methods=['GET'])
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
        
        # Определяем период и параметры для безопасных запросов
        # Для полностью оплаченных заказов используем created_at (payment_date очищается при оплате)
        date_filter_where = ""
        date_params = []
        
        if period == 'custom' and date_from and date_to:
            # Валидация дат
            try:
                from datetime import datetime
                datetime.strptime(date_from, '%Y-%m-%d')
                datetime.strptime(date_to, '%Y-%m-%d')
                date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                date_params = [date_from, date_to]
            except ValueError:
                # Неверный формат даты - используем месяц по умолчанию
                date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'today':
            date_filter_where = "AND DATE(o.created_at) = DATE('now')"
        elif period == 'yesterday':
            date_filter_where = "AND DATE(o.created_at) = DATE('now', '-1 day')"
        elif period == 'week':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', '-7 days')"
        elif period == 'month':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = datetime(now.year, quarter_start_month, 1).strftime('%Y-%m-%d')
            date_filter_where = "AND DATE(o.created_at) >= ?"
            date_params = [quarter_start_date]
        elif period == 'year':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of year')"
        else:
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        
        print(f"Date filter: {date_filter_where}, params: {date_params}")
        
        # Фильтр по типу поставки
        supply_filter_where = ""
        if supply_type == 'commission':
            supply_filter_where = "AND s.is_commission = 1"
        elif supply_type == 'loan':
            supply_filter_where = "AND s.is_loan = 1"
        elif supply_type == 'normal':
            supply_filter_where = "AND (s.is_commission = 0 OR s.is_commission IS NULL) AND (s.is_loan = 0 OR s.is_loan IS NULL)"
        
        print(f"Supply filter: {supply_filter_where}")
        
        # Общая выручка - параметризованный запрос
        revenue_query = '''
            SELECT COALESCE(SUM(oi.total_price), 0)
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            ''' + date_filter_where + supply_filter_where
        print(f"Revenue query: {revenue_query}")
        cursor.execute(revenue_query, date_params)
        total_revenue = float(cursor.fetchone()[0] or 0)
        print(f"Total revenue: {total_revenue}")
        
        # Чистая прибыль (выручка - закупка проданных монет - расходы)
        # Стоимость закупки считается пропорционально: стоимость одной монеты * количество проданных
        profit_query = '''
            SELECT 
                COALESCE(SUM(oi.total_price), 0) as revenue,
                COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 0) as purchase_cost
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            ''' + date_filter_where + supply_filter_where
        cursor.execute(profit_query, date_params)
        profit_data = cursor.fetchone()
        revenue = float(profit_data[0] or 0)
        purchase_cost = float(profit_data[1] or 0)
        
        # Расходы за период
        # Формируем отдельный фильтр для расходов
        expense_date_filter_where = ""
        expense_date_params = []
        
        if period == 'custom' and date_from and date_to:
            # Валидация дат
            try:
                from datetime import datetime
                datetime.strptime(date_from, '%Y-%m-%d')
                datetime.strptime(date_to, '%Y-%m-%d')
                expense_date_filter_where = "AND DATE(expense_date) BETWEEN ? AND ?"
                expense_date_params = [date_from, date_to]
            except ValueError:
                expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        elif period == 'today':
            expense_date_filter_where = "AND DATE(expense_date) = DATE('now')"
        elif period == 'yesterday':
            expense_date_filter_where = "AND DATE(expense_date) = DATE('now', '-1 day')"
        elif period == 'week':
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', '-7 days')"
        elif period == 'month':
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = datetime(now.year, quarter_start_month, 1).strftime('%Y-%m-%d')
            expense_date_filter_where = "AND DATE(expense_date) >= ?"
            expense_date_params = [quarter_start_date]
        elif period == 'year':
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of year')"
        else:
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        
        expense_query = '''
            SELECT COALESCE(SUM(amount), 0)
            FROM expenses
            WHERE 1=1 ''' + expense_date_filter_where
        cursor.execute(expense_query, expense_date_params)
        total_expenses = float(cursor.fetchone()[0] or 0)
        
        net_profit = revenue - purchase_cost - total_expenses
        
        # Проданных монет
        sold_coins_query = '''
            SELECT COALESCE(SUM(oi.quantity), 0)
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            ''' + date_filter_where + supply_filter_where
        cursor.execute(sold_coins_query, date_params)
        sold_coins = int(cursor.fetchone()[0] or 0)
        
        # Средняя рентабельность (только для полностью распроданных поставок)
        # Учитываем поставки, которые полностью распроданы, и у которых есть продажи в выбранном периоде
        try:
            # Сначала получаем список полностью распроданных поставок с продажами в периоде
            profitability_supplies_query = '''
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
                    ''' + date_filter_where + '''
                ) period_sales ON s.ROWID = period_sales.supply_id
                WHERE s.total_coins > 0 
                      AND total_sold.sold = s.total_coins
                      ''' + supply_filter_where
            cursor.execute(profitability_supplies_query, date_params)
            supply_ids = [row[0] for row in cursor.fetchall()]
            
            if supply_ids:
                # Теперь считаем среднюю рентабельность для этих поставок
                placeholders = ','.join(['?' for _ in supply_ids])
                avg_profitability_query = '''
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
                    WHERE s.ROWID IN (''' + placeholders + ''')
                          AND s.total_coins > 0 
                          AND total_sold.sold = s.total_coins
                '''
                cursor.execute(avg_profitability_query, supply_ids)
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
        orders_date_filter_where = date_filter_where.replace('o.created_at', 'created_at')
        orders_date_params = date_params.copy()
        try:
            active_orders_query = '''
                SELECT COUNT(*)
                FROM orders
                WHERE status NOT IN ('Получен', 'Отменен')
                ''' + orders_date_filter_where
            cursor.execute(active_orders_query, orders_date_params)
            active_orders = int(cursor.fetchone()[0] or 0)
        except Exception as e:
            print(f"Ошибка при подсчете активных заказов: {e}")
            print(f"Filter: {orders_date_filter_where}, params: {orders_date_params}")
            active_orders = 0
        
        # Рост выручки (сравнение с предыдущим периодом)
        # Вычисляем предыдущий период
        from datetime import datetime, timedelta
        now = datetime.now()
        revenue_growth = 0.0
        revenue_growth_change = 0.0
        
        try:
            prev_date_filter_where = ""
            prev_date_params = []
            
            if period == 'month':
                # Предыдущий месяц
                prev_start = (now.replace(day=1) - timedelta(days=1)).replace(day=1)
                prev_end = now.replace(day=1) - timedelta(days=1)
                prev_date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                prev_date_params = [prev_start.strftime('%Y-%m-%d'), prev_end.strftime('%Y-%m-%d')]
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
                prev_date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                prev_date_params = [prev_start.strftime('%Y-%m-%d'), prev_end.strftime('%Y-%m-%d')]
            elif period == 'year':
                # Предыдущий год
                prev_start = datetime(now.year - 1, 1, 1)
                prev_end = datetime(now.year - 1, 12, 31)
                prev_date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                prev_date_params = [prev_start.strftime('%Y-%m-%d'), prev_end.strftime('%Y-%m-%d')]
            
            if prev_date_filter_where:
                prev_revenue_query = '''
                    SELECT COALESCE(SUM(oi.total_price), 0)
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    ''' + prev_date_filter_where + supply_filter_where
                cursor.execute(prev_revenue_query, prev_date_params)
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
            avg_turnover_query = '''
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
                      ''' + supply_filter_where
            cursor.execute(avg_turnover_query)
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
            prev_date_filter_where = ""
            prev_expense_date_filter_where = ""
            prev_orders_date_filter_where = ""
            prev_date_params = []
            
            if period == 'month':
                # Предыдущий месяц
                prev_start = (now.replace(day=1) - timedelta(days=1)).replace(day=1)
                prev_end = now.replace(day=1) - timedelta(days=1)
                prev_date_str = prev_start.strftime('%Y-%m-%d')
                prev_end_str = prev_end.strftime('%Y-%m-%d')
                prev_date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                prev_expense_date_filter_where = "AND DATE(expense_date) BETWEEN ? AND ?"
                prev_orders_date_filter_where = "AND DATE(created_at) BETWEEN ? AND ?"
                prev_date_params = [prev_date_str, prev_end_str]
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
                prev_date_str = prev_start.strftime('%Y-%m-%d')
                prev_end_str = prev_end.strftime('%Y-%m-%d')
                prev_date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                prev_expense_date_filter_where = "AND DATE(expense_date) BETWEEN ? AND ?"
                prev_orders_date_filter_where = "AND DATE(created_at) BETWEEN ? AND ?"
                prev_date_params = [prev_date_str, prev_end_str]
            elif period == 'year':
                # Предыдущий год
                prev_start = datetime(now.year - 1, 1, 1)
                prev_end = datetime(now.year - 1, 12, 31)
                prev_date_str = prev_start.strftime('%Y-%m-%d')
                prev_end_str = prev_end.strftime('%Y-%m-%d')
                prev_date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                prev_expense_date_filter_where = "AND DATE(expense_date) BETWEEN ? AND ?"
                prev_orders_date_filter_where = "AND DATE(created_at) BETWEEN ? AND ?"
                prev_date_params = [prev_date_str, prev_end_str]
            elif period == 'week':
                # Предыдущие 7 дней (до текущего периода)
                prev_start = now - timedelta(days=14)
                prev_end = now - timedelta(days=8)
                prev_date_str = prev_start.strftime('%Y-%m-%d')
                prev_end_str = prev_end.strftime('%Y-%m-%d')
                prev_date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                prev_expense_date_filter_where = "AND DATE(expense_date) BETWEEN ? AND ?"
                prev_orders_date_filter_where = "AND DATE(created_at) BETWEEN ? AND ?"
                prev_date_params = [prev_date_str, prev_end_str]
            
            if prev_date_filter_where:
                # Предыдущая выручка
                prev_revenue_query = '''
                    SELECT COALESCE(SUM(oi.total_price), 0)
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    ''' + prev_date_filter_where + supply_filter_where
                cursor.execute(prev_revenue_query, prev_date_params)
                prev_revenue = float(cursor.fetchone()[0] or 0)
                if prev_revenue > 0:
                    revenue_change = ((total_revenue - prev_revenue) / prev_revenue) * 100
                
                # Предыдущая прибыль
                prev_profit_query = '''
                    SELECT 
                        COALESCE(SUM(oi.total_price), 0) as revenue,
                        COALESCE(SUM(COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity), 0) as purchase_cost
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    ''' + prev_date_filter_where + supply_filter_where
                cursor.execute(prev_profit_query, prev_date_params)
                prev_profit_data = cursor.fetchone()
                prev_revenue_val = float(prev_profit_data[0] or 0)
                prev_purchase_cost = float(prev_profit_data[1] or 0)
                
                prev_expenses_query = '''
                    SELECT COALESCE(SUM(amount), 0)
                    FROM expenses
                    WHERE 1=1 ''' + prev_expense_date_filter_where
                cursor.execute(prev_expenses_query, prev_date_params)
                prev_expenses = float(cursor.fetchone()[0] or 0)
                prev_profit = prev_revenue_val - prev_purchase_cost - prev_expenses
                
                if prev_profit != 0:
                    profit_change = ((net_profit - prev_profit) / abs(prev_profit)) * 100
                
                # Предыдущие проданные монеты
                prev_coins_query = '''
                    SELECT COALESCE(SUM(oi.quantity), 0)
                    FROM order_items oi
                    INNER JOIN orders o ON oi.order_id = o.id
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE o.payment_status = 'Полностью'
                    ''' + prev_date_filter_where + supply_filter_where
                cursor.execute(prev_coins_query, prev_date_params)
                prev_coins = int(cursor.fetchone()[0] or 0)
                if prev_coins > 0:
                    coins_change = ((sold_coins - prev_coins) / prev_coins) * 100
                
                # Предыдущая средняя рентабельность
                try:
                    prev_profitability_supplies_query = '''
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
                            ''' + prev_date_filter_where + '''
                        ) period_sales ON s.ROWID = period_sales.supply_id
                        WHERE s.total_coins > 0 
                              AND total_sold.sold = s.total_coins
                              ''' + supply_filter_where
                    cursor.execute(prev_profitability_supplies_query, prev_date_params)
                    prev_supply_ids = [row[0] for row in cursor.fetchall()]
                    
                    if prev_supply_ids:
                        placeholders = ','.join(['?' for _ in prev_supply_ids])
                        prev_avg_profitability_query = '''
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
                            WHERE s.ROWID IN (''' + placeholders + ''')
                                  AND s.total_coins > 0 
                                  AND total_sold.sold = s.total_coins
                        '''
                        cursor.execute(prev_avg_profitability_query, prev_supply_ids)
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
                    prev_orders_query = '''
                        SELECT COUNT(*)
                        FROM orders
                        WHERE status NOT IN ('Получен', 'Отменен')
                        ''' + prev_orders_date_filter_where
                    cursor.execute(prev_orders_query, prev_date_params)
                    prev_orders = int(cursor.fetchone()[0] or 0)
                    if prev_orders > 0:
                        orders_change = ((active_orders - prev_orders) / prev_orders) * 100
                except Exception as e:
                    print(f"Ошибка при расчете изменения заказов: {e}")
                
                # Предыдущее среднее время оборота
                try:
                    prev_turnover_query = '''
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
                            ''' + prev_date_filter_where + '''
                            GROUP BY oi.supply_id
                        ) total_sold ON s.ROWID = total_sold.supply_id
                        WHERE s.total_coins > 0 
                              AND total_sold.sold = s.total_coins
                              AND s.purchase_date IS NOT NULL
                              AND julianday(total_sold.last_sale_date) >= julianday(s.purchase_date)
                              ''' + supply_filter_where
                    cursor.execute(prev_turnover_query, prev_date_params)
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

@analytics_bp.route('/api/analytics/charts', methods=['GET'])
def api_analytics_charts():
    """Получить данные для графиков аналитики"""
    try:
        period = request.args.get('period', 'month')
        date_from = request.args.get('dateFrom', '')
        date_to = request.args.get('dateTo', '')
        supply_type = request.args.get('supplyType', 'all')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Определяем период и параметры для безопасных запросов
        # Для полностью оплаченных заказов используем created_at (payment_date очищается при оплате)
        date_filter_where = ""
        date_params = []
        
        if period == 'custom' and date_from and date_to:
            # Валидация дат
            try:
                from datetime import datetime
                datetime.strptime(date_from, '%Y-%m-%d')
                datetime.strptime(date_to, '%Y-%m-%d')
                date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                date_params = [date_from, date_to]
            except ValueError:
                date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'today':
            date_filter_where = "AND DATE(o.created_at) = DATE('now')"
        elif period == 'yesterday':
            date_filter_where = "AND DATE(o.created_at) = DATE('now', '-1 day')"
        elif period == 'week':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', '-7 days')"
        elif period == 'month':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = datetime(now.year, quarter_start_month, 1).strftime('%Y-%m-%d')
            date_filter_where = "AND DATE(o.created_at) >= ?"
            date_params = [quarter_start_date]
        elif period == 'year':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of year')"
        else:
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        
        # Фильтр по типу поставки
        supply_filter_where = ""
        if supply_type == 'commission':
            supply_filter_where = "AND s.is_commission = 1"
        elif supply_type == 'loan':
            supply_filter_where = "AND s.is_loan = 1"
        elif supply_type == 'normal':
            supply_filter_where = "AND (s.is_commission = 0 OR s.is_commission IS NULL) AND (s.is_loan = 0 OR s.is_loan IS NULL)"
        
        # Выручка по дням
        revenue_by_days_query = '''
            SELECT 
                DATE(o.created_at) as date,
                COALESCE(SUM(oi.total_price), 0) as revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            ''' + date_filter_where + supply_filter_where + '''
            GROUP BY DATE(o.created_at)
            ORDER BY DATE(o.created_at)
        '''
        cursor.execute(revenue_by_days_query, date_params)
        revenue_data = cursor.fetchall()
        
        revenue_labels = [row[0] for row in revenue_data]
        revenue_values = [float(row[1] or 0) for row in revenue_data]
        
        # Прибыль и расходы по дням
        # Прибыль = выручка - стоимость закупки проданных монет (пропорционально)
        profit_by_days_query = '''
            SELECT 
                DATE(o.created_at) as date,
                COALESCE(SUM(oi.total_price - (COALESCE(s.total_amount, 0) / NULLIF(COALESCE(s.total_coins, 1), 0) * oi.quantity)), 0) as profit
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            ''' + date_filter_where + supply_filter_where + '''
            GROUP BY DATE(o.created_at)
            ORDER BY DATE(o.created_at)
        '''
        cursor.execute(profit_by_days_query, date_params)
        profit_data = cursor.fetchall()
        
        # Расходы за период
        expense_date_filter_where = ""
        expense_date_params = []
        
        if period == 'custom' and date_from and date_to:
            # Валидация дат
            try:
                from datetime import datetime
                datetime.strptime(date_from, '%Y-%m-%d')
                datetime.strptime(date_to, '%Y-%m-%d')
                expense_date_filter_where = "AND DATE(expense_date) BETWEEN ? AND ?"
                expense_date_params = [date_from, date_to]
            except ValueError:
                expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        elif period == 'today':
            expense_date_filter_where = "AND DATE(expense_date) = DATE('now')"
        elif period == 'yesterday':
            expense_date_filter_where = "AND DATE(expense_date) = DATE('now', '-1 day')"
        elif period == 'week':
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', '-7 days')"
        elif period == 'month':
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = datetime(now.year, quarter_start_month, 1).strftime('%Y-%m-%d')
            expense_date_filter_where = "AND DATE(expense_date) >= ?"
            expense_date_params = [quarter_start_date]
        elif period == 'year':
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of year')"
        else:
            expense_date_filter_where = "AND DATE(expense_date) >= DATE('now', 'start of month')"
        
        expenses_by_days_query = '''
            SELECT 
                DATE(expense_date) as date,
                COALESCE(SUM(amount), 0) as expenses
            FROM expenses
            WHERE 1=1 ''' + expense_date_filter_where + '''
            GROUP BY DATE(expense_date)
            ORDER BY DATE(expense_date)
        '''
        cursor.execute(expenses_by_days_query, expense_date_params)
        expenses_data = cursor.fetchall()
        
        profit_expenses_labels = list(set([row[0] for row in profit_data] + [row[0] for row in expenses_data]))
        profit_expenses_labels.sort()
        
        profit_dict = {row[0]: float(row[1] or 0) for row in profit_data}
        expenses_dict = {row[0]: float(row[1] or 0) for row in expenses_data}
        
        profit_values = [profit_dict.get(label, 0) for label in profit_expenses_labels]
        expenses_values = [expenses_dict.get(label, 0) for label in profit_expenses_labels]
        
        # Распределение по типам поставок
        supply_types_query = '''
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
            ''' + date_filter_where + '''
            GROUP BY type
        '''
        cursor.execute(supply_types_query, date_params)
        supply_types_data = cursor.fetchall()
        
        supply_types_labels = [row[0] for row in supply_types_data]
        supply_types_values = [float(row[1] or 0) for row in supply_types_data]
        
        # Топ-10 контрагентов
        top_contractors_query = '''
            SELECT 
                c.login as name,
                COALESCE(SUM(oi.total_price), 0) as revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN contractors c ON o.contractor_id = c.ROWID
            WHERE o.payment_status = 'Полностью'
            ''' + date_filter_where + '''
            GROUP BY c.ROWID, c.login
            ORDER BY revenue DESC
            LIMIT 10
        '''
        cursor.execute(top_contractors_query, date_params)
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
        sales_by_month_query = '''
            SELECT 
                strftime('%Y-%m', o.created_at) as month,
                COALESCE(SUM(oi.total_price), 0) as revenue
            FROM order_items oi
            INNER JOIN orders o ON oi.order_id = o.id
            INNER JOIN supplies s ON oi.supply_id = s.ROWID
            WHERE o.payment_status = 'Полностью'
            ''' + date_filter_where + supply_filter_where + '''
            GROUP BY strftime('%Y-%m', o.created_at)
            ORDER BY month
        '''
        cursor.execute(sales_by_month_query, date_params)
        sales_by_month_data = cursor.fetchall()
        
        sales_by_month_labels = [row[0] for row in sales_by_month_data]
        sales_by_month_values = [float(row[1] or 0) for row in sales_by_month_data]
        
        # Тепловая карта продаж по дням недели и дням месяца
        # SQLite: strftime('%w', date) возвращает 0=воскресенье, 1=понедельник, ..., 6=суббота
        # Нам нужно: 1=понедельник, 2=вторник, ..., 7=воскресенье
        heatmap_query = '''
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
            ''' + date_filter_where + '''
            GROUP BY day_of_week, day_of_month
            ORDER BY day_of_week, day_of_month
        '''
        cursor.execute(heatmap_query, date_params)
        heatmap_data_raw = cursor.fetchall()

        heatmap_data = []
        for row in heatmap_data_raw:
            heatmap_data.append({
                'day_of_week': int(row[0]),
                'day_of_month': int(row[1]),
                'sales_count': int(row[2] or 0)
            })
        
        # Распределение выручки по типам поставок (для круговой диаграммы)
        revenue_by_type_query = '''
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
            ''' + date_filter_where + supply_filter_where + '''
            GROUP BY supply_type
        '''
        cursor.execute(revenue_by_type_query, date_params)
        revenue_by_type_data = cursor.fetchall()
        
        revenue_by_type_labels = []
        revenue_by_type_values = []
        for row in revenue_by_type_data:
            revenue_by_type_labels.append(row[0] or 'Неизвестно')
            revenue_by_type_values.append(float(row[1] or 0))
        
        # Распределение расходов по категориям (для круговой диаграммы)
        # Используем уже созданный expense_date_filter_where
        expenses_by_category_query = '''
            SELECT
                COALESCE(category, 'Без категории') as category,
                COALESCE(SUM(amount), 0) as total_amount
            FROM expenses
            WHERE 1=1 ''' + expense_date_filter_where + '''
            GROUP BY category
            ORDER BY total_amount DESC
        '''
        cursor.execute(expenses_by_category_query, expense_date_params)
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

@analytics_bp.route('/api/analytics/tables', methods=['GET'])
def api_analytics_tables():
    """Получить данные для таблиц аналитики"""
    try:
        period = request.args.get('period', 'month')
        date_from = request.args.get('dateFrom', '')
        date_to = request.args.get('dateTo', '')
        supply_type = request.args.get('supplyType', 'all')
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Определяем период и параметры для безопасных запросов
        # Для полностью оплаченных заказов используем created_at (payment_date очищается при оплате)
        date_filter_where = ""
        date_params = []
        
        if period == 'custom' and date_from and date_to:
            # Валидация дат
            try:
                from datetime import datetime
                datetime.strptime(date_from, '%Y-%m-%d')
                datetime.strptime(date_to, '%Y-%m-%d')
                date_filter_where = "AND DATE(o.created_at) BETWEEN ? AND ?"
                date_params = [date_from, date_to]
            except ValueError:
                date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'today':
            date_filter_where = "AND DATE(o.created_at) = DATE('now')"
        elif period == 'yesterday':
            date_filter_where = "AND DATE(o.created_at) = DATE('now', '-1 day')"
        elif period == 'week':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', '-7 days')"
        elif period == 'month':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        elif period == 'quarter':
            # Квартал: вычисляем начало квартала в Python
            from datetime import datetime
            now = datetime.now()
            current_month = now.month
            quarter_start_month = ((current_month - 1) // 3) * 3 + 1
            quarter_start_date = datetime(now.year, quarter_start_month, 1).strftime('%Y-%m-%d')
            date_filter_where = "AND DATE(o.created_at) >= ?"
            date_params = [quarter_start_date]
        elif period == 'year':
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of year')"
        else:
            date_filter_where = "AND DATE(o.created_at) >= DATE('now', 'start of month')"
        
        # Фильтр по типу поставки
        supply_filter_where = ""
        if supply_type == 'commission':
            supply_filter_where = "AND s.is_commission = 1"
        elif supply_type == 'loan':
            supply_filter_where = "AND s.is_loan = 1"
        elif supply_type == 'normal':
            supply_filter_where = "AND (s.is_commission = 0 OR s.is_commission IS NULL) AND (s.is_loan = 0 OR s.is_loan IS NULL)"
        
        # Продажи по поставкам
        supplies_sales_query = '''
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
            WHERE 1=1 ''' + date_filter_where + supply_filter_where + '''
            GROUP BY s.ROWID, s.supply_number, s.total_coins, s.total_amount, s.is_commission, s.is_loan
            ORDER BY revenue DESC
        '''
        cursor.execute(supplies_sales_query, date_params)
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
        contractors_sales_query = '''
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
            ''' + date_filter_where + '''
            GROUP BY c.ROWID, c.login
            ORDER BY total_amount DESC
        '''
        cursor.execute(contractors_sales_query, date_params)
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
        suppliers_sales_query = '''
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
                ''' + date_filter_where + '''
                GROUP BY oi.supply_id
            ) period_sales ON s.ROWID = period_sales.supply_id
            WHERE 1=1 ''' + supply_filter_where + '''
            GROUP BY c.ROWID, c.login
            HAVING COUNT(DISTINCT s.ROWID) > 0
            ORDER BY total_revenue DESC
        '''
        cursor.execute(suppliers_sales_query, date_params)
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

