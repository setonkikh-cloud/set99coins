#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для получения информации по комиссионеру "Ваучер"
"""

import sqlite3
import os

DATABASE = 'dataexpress_clean.db'

def get_db_connection():
    """Подключение к базе данных"""
    if not os.path.exists(DATABASE):
        print(f"Ошибка: база данных {DATABASE} не найдена")
        return None
    
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def check_voucher_commissions():
    """Проверить комиссии для комиссионера 'Ваучер'"""
    conn = get_db_connection()
    if not conn:
        return
    
    cursor = conn.cursor()
    
    # Находим контрагента "Ваучер"
    cursor.execute('''
        SELECT ROWID, login, full_name
        FROM contractors
        WHERE login LIKE '%Ваучер%' OR full_name LIKE '%Ваучер%'
    ''')
    
    contractors = cursor.fetchall()
    
    if not contractors:
        print("Комиссионер 'Ваучер' не найден")
        conn.close()
        return
    
    print("=" * 80)
    print("ИНФОРМАЦИЯ ПО КОМИССИОНЕРУ 'ВАУЧЕР'")
    print("=" * 80)
    
    for contractor_row in contractors:
        contractor_id = contractor_row[0]
        login = contractor_row[1] or ''
        full_name = contractor_row[2] or ''
        contractor_name = login or full_name or 'Без имени'
        
        print(f"\nКонтрагент: {contractor_name} (ID: {contractor_id})")
        print("-" * 80)
        
        # Находим все комиссионные поставки этого комиссионера
        cursor.execute('''
            SELECT ROWID, supply_number, commission_percent, purchase_date
            FROM supplies
            WHERE supplier_id = ? AND is_commission = 1
            ORDER BY purchase_date DESC
        ''', (contractor_id,))
        
        supplies = cursor.fetchall()
        
        if not supplies:
            print("Комиссионные поставки не найдены")
            continue
        
        total_to_pay = 0.0
        total_paid = 0.0
        
        print(f"\nНайдено комиссионных поставок: {len(supplies)}\n")
        
        # Для каждой поставки считаем выручку, к выплате, выплаченное, остаток
        for supply in supplies:
            supply_id = supply[0]
            supply_number = supply[1] or f"ID {supply_id}"
            commission_percent = supply[2] or 0
            purchase_date = supply[3] or ''
            
            # Выручка и сумма к выплате по этой поставке
            cursor.execute('''
                SELECT 
                    COALESCE(SUM(oi.total_price), 0) as total_revenue,
                    COALESCE(SUM(oi.total_price * (100.0 - COALESCE(?, 0)) / 100.0), 0) as to_pay_commissioner
                FROM order_items oi
                WHERE oi.supply_id = ?
            ''', (commission_percent, supply_id))
            
            revenue_result = cursor.fetchone()
            total_revenue = float(revenue_result[0]) if revenue_result and revenue_result[0] else 0.0
            to_pay_commissioner = float(revenue_result[1]) if revenue_result and len(revenue_result) > 1 and revenue_result[1] else 0.0
            
            # Выплаченное по этой поставке
            cursor.execute('''
                SELECT name FROM sqlite_master 
                WHERE type='table' AND name='supplier_payments'
            ''')
            table_exists = cursor.fetchone()
            
            if table_exists:
                cursor.execute('''
                    SELECT COALESCE(SUM(sum_payment), 0)
                    FROM supplier_payments
                    WHERE supplier_id = ? AND related_supplies LIKE ?
                ''', (contractor_id, f'%{supply_id}%'))
                paid_result = cursor.fetchone()
                paid = float(paid_result[0]) if paid_result and paid_result[0] else 0.0
            else:
                paid = 0.0
            
            # Если нет выплат по конкретной поставке, считаем общие выплаты комиссионеру
            # и распределяем пропорционально
            if paid == 0.0 and table_exists:
                # Общие выплаты комиссионеру
                cursor.execute('''
                    SELECT COALESCE(SUM(sum_payment), 0)
                    FROM supplier_payments
                    WHERE supplier_id = ?
                ''', (contractor_id,))
                total_paid_contractor = cursor.fetchone()
                total_paid_contractor_val = float(total_paid_contractor[0]) if total_paid_contractor and total_paid_contractor[0] else 0.0
                
                # Общая сумма к выплате комиссионеру
                cursor.execute('''
                    SELECT COALESCE(SUM(oi.total_price * (100.0 - COALESCE(s.commission_percent, 0)) / 100.0), 0)
                    FROM order_items oi
                    INNER JOIN supplies s ON oi.supply_id = s.ROWID
                    WHERE s.supplier_id = ? AND s.is_commission = 1
                ''', (contractor_id,))
                total_to_pay_contractor = cursor.fetchone()
                total_to_pay_contractor_val = float(total_to_pay_contractor[0]) if total_to_pay_contractor and total_to_pay_contractor[0] else 0.0
                
                # Распределяем выплаты пропорционально
                if total_to_pay_contractor_val > 0:
                    paid = (to_pay_commissioner / total_to_pay_contractor_val) * total_paid_contractor_val
                else:
                    paid = 0.0
            
            remaining = to_pay_commissioner - paid
            if remaining < 0:
                remaining = 0.0
            
            total_to_pay += to_pay_commissioner
            total_paid += paid
            
            print(f"Поставка №{supply_number} (комиссия {commission_percent}%):")
            print(f"  Выручка: {total_revenue:,.2f} руб")
            print(f"  К выплате: {to_pay_commissioner:,.2f} руб")
            print(f"  Выплачено: {paid:,.2f} руб")
            print(f"  Остаток: {remaining:,.2f} руб")
            if purchase_date:
                print(f"  Дата поставки: {purchase_date}")
            print()
        
        print("-" * 80)
        print(f"ИТОГО:")
        print(f"  К выплате: {total_to_pay:,.2f} руб")
        print(f"  Выплачено: {total_paid:,.2f} руб")
        print(f"  Остаток к выплате: {max(0, total_to_pay - total_paid):,.2f} руб")
        print("=" * 80)
    
    conn.close()

if __name__ == '__main__':
    check_voucher_commissions()

