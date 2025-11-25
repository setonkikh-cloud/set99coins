#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Диагностический скрипт для проверки логики расчета суммы к погашению займов
"""

import sqlite3
from datetime import datetime

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    """Получает соединение с базой данных"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_loan_repayment_logic():
    """Проверяет логику расчета суммы к погашению"""
    
    print("=" * 80)
    print("ДИАГНОСТИКА РАСЧЕТА СУММЫ К ПОГАШЕНИЮ ЗАЙМОВ")
    print("=" * 80)
    print(f"Дата проверки: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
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
        
        # Получаем все поставки с займами
        cursor.execute('''
            SELECT 
                s.ROWID as supply_id,
                s.supply_number,
                s.loan_amount,
                s.purchase_date,
                s.is_loan,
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
        
        print(f"Найдено поставок с займами: {len(loans)}\n")
        
        total_amount = 0.0
        total_paid = 0.0
        active_count = 0
        
        # Детальная информация по каждой поставке
        print("-" * 80)
        print("ДЕТАЛИ ПО КАЖДОЙ ПОСТАВКЕ С ЗАЙМОМ:")
        print("-" * 80)
        
        for idx, loan in enumerate(loans, 1):
            supply_id = loan['supply_id']
            supply_number = loan['supply_number'] or f'ROWID {supply_id}'
            loan_amount = float(loan['loan_amount']) if loan['loan_amount'] else 0.0
            purchase_date = loan['purchase_date'] or ''
            is_loan = bool(loan['is_loan'])
            sold_amount = float(loan['sold_amount']) if loan['sold_amount'] else 0.0
            paid_amount = float(loan['paid_amount']) if loan['paid_amount'] else 0.0
            
            # Сумма к погашению
            to_pay = max(0.0, sold_amount - paid_amount)
            
            print(f"\n[{idx}] Поставка: {supply_number} (ROWID: {supply_id})")
            print(f"    Дата закупки: {purchase_date}")
            print(f"    Сумма займа: {loan_amount:,.2f} руб.")
            print(f"    is_loan: {is_loan}")
            print(f"    Сумма продаж (из оплаченных заказов): {sold_amount:,.2f} руб.")
            print(f"    Уже погашено: {paid_amount:,.2f} руб.")
            print(f"    Сумма к погашению: {to_pay:,.2f} руб.")
            
            # Показываем детали по заказам
            cursor.execute('''
                SELECT 
                    o.id as order_id,
                    o.item_number,
                    o.payment_status,
                    oi.quantity,
                    oi.total_price,
                    o.created_at
                FROM order_items oi
                LEFT JOIN orders o ON oi.order_id = o.id
                WHERE oi.supply_id = ?
                ORDER BY o.created_at DESC
            ''', (supply_id,))
            
            order_items = cursor.fetchall()
            
            if order_items:
                print(f"    Заказы по этой поставке ({len(order_items)} позиций):")
                for oi in order_items:
                    order_id = oi['order_id']
                    item_number = oi['item_number'] or 'N/A'
                    payment_status = oi['payment_status'] or 'N/A'
                    quantity = oi['quantity'] or 0
                    total_price = float(oi['total_price']) if oi['total_price'] else 0.0
                    created_at = oi['created_at'] or 'N/A'
                    
                    is_counted = "[УЧИТЫВАЕТСЯ]" if payment_status == 'Полностью' else "[НЕ учитывается]"
                    print(f"      - Заказ #{order_id} ({item_number}): {total_price:,.2f} руб. "
                          f"[Статус: {payment_status}] {is_counted}")
            else:
                print(f"    Заказов по этой поставке нет")
            
            # Показываем детали по погашениям
            cursor.execute('''
                SELECT 
                    id,
                    payment_amount,
                    payment_date,
                    created_at
                FROM loan_payments
                WHERE supply_id = ?
                ORDER BY created_at DESC
            ''', (supply_id,))
            
            payments = cursor.fetchall()
            
            if payments:
                print(f"    Погашения ({len(payments)} записей):")
                for payment in payments:
                    payment_id = payment['id']
                    payment_amount = float(payment['payment_amount']) if payment['payment_amount'] else 0.0
                    payment_date = payment['payment_date'] or 'N/A'
                    created_at = payment['created_at'] or 'N/A'
                    print(f"      - Погашение #{payment_id}: {payment_amount:,.2f} руб. "
                          f"[Дата: {payment_date}]")
            else:
                print(f"    Погашений нет")
            
            # Суммируем
            total_paid += paid_amount
            if to_pay > 0:
                active_count += 1
                total_amount += to_pay
        
        print("\n" + "=" * 80)
        print("ИТОГОВАЯ СТАТИСТИКА:")
        print("=" * 80)
        print(f"Активных займов (с суммой к погашению > 0): {active_count}")
        print(f"Общая сумма к погашению: {total_amount:,.2f} руб.")
        print(f"Общая сумма уже погашенных займов: {total_paid:,.2f} руб.")
        print("=" * 80)
        
        # Дополнительная проверка: все заказы с payment_status = 'Полностью'
        print("\n" + "=" * 80)
        print("ПРОВЕРКА: ВСЕ ЗАКАЗЫ СО СТАТУСОМ 'Полностью'")
        print("=" * 80)
        
        cursor.execute('''
            SELECT 
                o.id,
                o.item_number,
                o.payment_status,
                o.total_amount,
                o.owed_amount,
                o.created_at,
                o.updated_at
            FROM orders o
            WHERE o.payment_status = 'Полностью'
            ORDER BY o.updated_at DESC
            LIMIT 20
        ''')
        
        fully_paid_orders = cursor.fetchall()
        print(f"Последние 20 заказов со статусом 'Полностью':\n")
        
        for order in fully_paid_orders:
            order_id = order['id']
            item_number = order['item_number'] or 'N/A'
            payment_status = order['payment_status']
            total_amount = float(order['total_amount']) if order['total_amount'] else 0.0
            owed_amount = float(order['owed_amount']) if order['owed_amount'] else 0.0
            created_at = order['created_at'] or 'N/A'
            updated_at = order['updated_at'] or 'N/A'
            
            print(f"  Заказ #{order_id} ({item_number}): {total_amount:,.2f} руб. "
                  f"[owed_amount: {owed_amount:,.2f}] Обновлен: {updated_at}")
        
        conn.close()
        
    except Exception as e:
        print(f"\nОШИБКА: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    check_loan_repayment_logic()

