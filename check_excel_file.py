#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import pandas as pd
import sys

file = r'C:\Users\seton\Downloads\Ksan  - set99 (SID 2816444), 14.11.2025 - uCoin.net.xlsx'

try:
    df = pd.read_excel(file)
    
    print("=" * 60)
    print("АНАЛИЗ ФАЙЛА EXCEL")
    print("=" * 60)
    print(f"\nВсего колонок: {len(df.columns)}")
    print(f"\nСписок колонок с индексами:")
    for i, col in enumerate(df.columns):
        print(f"  [{i}] '{col}' (тип: {type(col).__name__})")
    
    print(f"\n\nКолонка 9 (индекс 9): '{df.columns[9] if len(df.columns) > 9 else 'НЕТ'}'")
    print(f"Колонка 10 (индекс 10): '{df.columns[10] if len(df.columns) > 10 else 'НЕТ'}'")
    
    # Проверяем, есть ли колонка "Ваш комментарий"
    possible_names = ['Ваш комментарий', 'Номер поставки', 'Поставка', 'Поставка №', 'Номер Поставки', 'Supply Number', 'Supply']
    print(f"\n\nПоиск колонки с номером поставки:")
    found = False
    for name in possible_names:
        if name in df.columns:
            idx = list(df.columns).index(name)
            print(f"  [OK] НАЙДЕНО: '{name}' на индексе {idx}")
            found = True
        else:
            # Проверяем частичное совпадение
            for col in df.columns:
                if str(col).strip() == name.strip():
                    idx = list(df.columns).index(col)
                    print(f"  [OK] НАЙДЕНО (точное совпадение после strip): '{col}' на индексе {idx}")
                    found = True
                    break
    
    if not found:
        print("  [ERROR] НЕ НАЙДЕНО ни одной из ожидаемых колонок")
        print(f"\n  Доступные колонки:")
        for i, col in enumerate(df.columns):
            print(f"    - '{col}'")
    
    # Проверяем, что происходит в коде
    print(f"\n\nПроверка логики кода:")
    supply_number_col = None
    for col_name in possible_names:
        if col_name in df.columns:
            supply_number_col = col_name
            print(f"  [OK] Найдена колонка по названию: '{col_name}'")
            break
    
    if not supply_number_col and len(df.columns) > 9:
        supply_number_col = df.columns[9]
        print(f"  [OK] Взята колонка по индексу 9: '{supply_number_col}'")
    
    if not supply_number_col:
        print(f"  [ERROR] Колонка не найдена! len(df.columns) = {len(df.columns)}")
    
    # Показываем первые 3 строки колонки 9
    if len(df.columns) > 9:
        print(f"\n\nПервые 3 значения из колонки 9 ('{df.columns[9]}'):")
        for i in range(min(3, len(df))):
            val = df.iloc[i, 9]
            print(f"  Строка {i+1}: {val} (тип: {type(val).__name__})")
    
except Exception as e:
    print(f"Ошибка: {e}")
    import traceback
    traceback.print_exc()

