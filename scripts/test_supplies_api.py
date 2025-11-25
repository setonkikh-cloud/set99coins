#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тест API /api/supplies для диагностики ошибки 500"""

import sqlite3
import traceback

DATABASE = 'dataexpress_clean.db'

try:
    conn = sqlite3.connect(DATABASE)
    cursor = conn.cursor()
    
    print("Тестирую SQL запрос из api_supplies...")
    
    cursor.execute('''
        SELECT 
            s.ROWID as id, s.supply_number, s.supplier_id, s.purchase_date, s.total_coins, s.total_amount,
            s.is_loan, s.loan_amount, s.is_commission, s.commission_percent,
            s.is_sold_out, s.is_audit, s.break_even_date, s.reached_20_percent,
            c.login as supplier_name, c.full_name as supplier_full_name,
            COALESCE(SUM(oi.quantity), 0) as sold_coins
        FROM supplies s
        LEFT JOIN contractors c ON s.supplier_id = c.id
        LEFT JOIN order_items oi ON s.ROWID = oi.supply_id
        GROUP BY s.ROWID, s.supply_number, s.supplier_id, s.purchase_date, s.total_coins, s.total_amount,
                 s.is_loan, s.loan_amount, s.is_commission, s.commission_percent,
                 s.is_sold_out, s.is_audit, s.break_even_date, s.reached_20_percent,
                 c.login, c.full_name
        ORDER BY 
            CASE WHEN s.supply_number GLOB '[A-Za-z]*' THEN 0 ELSE 1 END,
            s.purchase_date DESC, s.ROWID DESC
        LIMIT 5
    ''')
    
    supplies_data = cursor.fetchall()
    
    print(f"Получено записей: {len(supplies_data)}")
    
    if supplies_data:
        print(f"\nКоличество полей в первой записи: {len(supplies_data[0])}")
        print(f"Первая запись: {supplies_data[0]}")
        
        for i, supply in enumerate(supplies_data[:3]):
            print(f"\n--- Поставка {i+1} ---")
            print(f"ID (supply[0]): {supply[0]}")
            print(f"supply_number (supply[1]): {supply[1]}")
            print(f"supplier_id (supply[2]): {supply[2]}")
            print(f"purchase_date (supply[3]): {supply[3]}")
            print(f"total_coins (supply[4]): {supply[4]}")
            print(f"total_amount (supply[5]): {supply[5]}")
            print(f"is_loan (supply[6]): {supply[6]}")
            print(f"loan_amount (supply[7]): {supply[7]}")
            print(f"is_commission (supply[8]): {supply[8]}")
            print(f"commission_percent (supply[9]): {supply[9]}")
            print(f"is_sold_out (supply[10]): {supply[10]}")
            print(f"is_audit (supply[11]): {supply[11]}")
            print(f"break_even_date (supply[12]): {supply[12]}")
            print(f"reached_20_percent (supply[13]): {supply[13]}")
            print(f"supplier_name (supply[14]): {supply[14]}")
            print(f"supplier_full_name (supply[15]): {supply[15]}")
            print(f"sold_coins (supply[16]): {supply[16]}")
            
            # Тестируем обработку
            total_coins = supply[4] or 0
            sold_coins = supply[16] or 0
            remaining_coins = total_coins - sold_coins
            print(f"Остаток: {remaining_coins}")
    
    print("\nТест завершен успешно!")
    
except Exception as e:
    print(f"ОШИБКА: {e}")
    traceback.print_exc()
finally:
    conn.close()


