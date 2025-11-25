#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Анализ Excel файла с выплатами для импорта
"""

import pandas as pd
import sys

# Настройка вывода для корректного отображения кириллицы
if sys.platform == 'win32':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')

excel_file = r'D:\Dropbox\CURSOR2\temp1.xlsx'

print("=" * 80)
print("АНАЛИЗ ФАЙЛА С ВЫПЛАТАМИ")
print("=" * 80)

# Читаем Excel файл
df = pd.read_excel(excel_file)

print("\n1. СТРУКТУРА ДАННЫХ:")
print("-" * 80)
print(f"Количество строк: {len(df)}")
print(f"Количество столбцов: {len(df.columns)}")
print("\nНазвания столбцов:")
for i, col in enumerate(df.columns):
    print(f"  {i+1}. {col}")

print("\n2. ПЕРВЫЕ 10 СТРОК:")
print("-" * 80)
pd.set_option('display.max_columns', None)
pd.set_option('display.width', None)
pd.set_option('display.max_colwidth', 50)
print(df.head(10).to_string())

print("\n3. АНАЛИЗ ДАННЫХ О ВЫПЛАТАХ:")
print("-" * 80)

# Ищем колонки с выплатами
payment_cols = []
date_cols = []
for col in df.columns:
    if 'выплат' in str(col).lower() or 'payment' in str(col).lower():
        payment_cols.append(col)
    if 'дата' in str(col).lower() or 'date' in str(col).lower():
        date_cols.append(col)

print(f"Колонки с суммами выплат: {payment_cols}")
print(f"Колонки с датами: {date_cols}")

# Анализируем выплаты
if payment_cols:
    payment_col = payment_cols[0]
    print(f"\nАнализ колонки '{payment_col}':")
    print(f"  - Всего записей с выплатами: {df[payment_col].notna().sum()}")
    print(f"  - Всего записей без выплат: {df[payment_col].isna().sum()}")
    print(f"  - Сумма всех выплат: {df[payment_col].sum():.2f}")
    
    # Группировка выплат по дате
    if date_cols:
        date_col = date_cols[-1]  # Последняя колонка с датой (обычно это дата выплаты)
        print(f"\nВыплаты по датам (из колонки '{date_col}'):")
        # Фильтруем только строки с выплатами
        df_payments = df[df[payment_col].notna()].copy()
        if len(df_payments) > 0:
            payments_by_date = df_payments.groupby(date_col)[payment_col].agg(['count', 'sum']).reset_index()
            payments_by_date.columns = ['Дата', 'Количество выплат', 'Сумма']
            print(payments_by_date.to_string(index=False))
        else:
            print("Нет данных о выплатах")

print("\n4. ИНФОРМАЦИЯ О ЗАКАЗАХ:")
print("-" * 80)
order_col = df.columns[0]  # Первая колонка - номер заказа
print(f"Колонка с номерами заказов: '{order_col}'")
print(f"  - Уникальных заказов: {df[order_col].nunique()}")
print(f"  - Всего записей: {len(df)}")
print(f"  - Диапазон номеров: {df[order_col].min()} - {df[order_col].max()}")

print("\n5. ПРЕДЛОЖЕНИЕ ПО ИМПОРТУ:")
print("-" * 80)
print("""
Варианты сопоставления заказов между старой и новой системой:

1. По ucoin_order_id (если есть в обеих системах)
2. По item_number (номер сделки) - если он совпадает
3. По комбинации: дата продажи + сумма + количество монет
4. ПРОСТОЙ ВАРИАНТ: Привязать все выплаты напрямую к поставке V3
   (без привязки к конкретным заказам, так как номера заказов не совпадают)

Рекомендация: Использовать вариант 4 - привязать выплаты напрямую к поставке V3,
так как:
- Все выплаты относятся к одной поставке V3
- Номера заказов в старой и новой системе не совпадают
- В таблице supplier_payments есть поле related_supplies для указания поставки
- Можно указать комментарий с информацией о том, что это исторические выплаты
""")

print("\n6. СТРУКТУРА ДЛЯ ИМПОРТА:")
print("-" * 80)
print("""
Для каждой строки с выплатой создать запись в supplier_payments:
- supplier_id: ID комиссионера поставки V3
- date_payment: дата выплаты (из колонки "Дата")
- sum_payment: сумма выплаты (из колонки "Сумма выплат")
- comment: "Исторические выплаты по поставке V3 (импорт из старой системы)"
- related_supplies: "V3"
""")


"""
Анализ Excel файла с выплатами для импорта
"""

import pandas as pd
import sys

# Настройка вывода для корректного отображения кириллицы
if sys.platform == 'win32':
    import sys
    sys.stdout.reconfigure(encoding='utf-8')

excel_file = r'D:\Dropbox\CURSOR2\temp1.xlsx'

print("=" * 80)
print("АНАЛИЗ ФАЙЛА С ВЫПЛАТАМИ")
print("=" * 80)

# Читаем Excel файл
df = pd.read_excel(excel_file)

print("\n1. СТРУКТУРА ДАННЫХ:")
print("-" * 80)
print(f"Количество строк: {len(df)}")
print(f"Количество столбцов: {len(df.columns)}")
print("\nНазвания столбцов:")
for i, col in enumerate(df.columns):
    print(f"  {i+1}. {col}")

print("\n2. ПЕРВЫЕ 10 СТРОК:")
print("-" * 80)
pd.set_option('display.max_columns', None)
pd.set_option('display.width', None)
pd.set_option('display.max_colwidth', 50)
print(df.head(10).to_string())

print("\n3. АНАЛИЗ ДАННЫХ О ВЫПЛАТАХ:")
print("-" * 80)

# Ищем колонки с выплатами
payment_cols = []
date_cols = []
for col in df.columns:
    if 'выплат' in str(col).lower() or 'payment' in str(col).lower():
        payment_cols.append(col)
    if 'дата' in str(col).lower() or 'date' in str(col).lower():
        date_cols.append(col)

print(f"Колонки с суммами выплат: {payment_cols}")
print(f"Колонки с датами: {date_cols}")

# Анализируем выплаты
if payment_cols:
    payment_col = payment_cols[0]
    print(f"\nАнализ колонки '{payment_col}':")
    print(f"  - Всего записей с выплатами: {df[payment_col].notna().sum()}")
    print(f"  - Всего записей без выплат: {df[payment_col].isna().sum()}")
    print(f"  - Сумма всех выплат: {df[payment_col].sum():.2f}")
    
    # Группировка выплат по дате
    if date_cols:
        date_col = date_cols[-1]  # Последняя колонка с датой (обычно это дата выплаты)
        print(f"\nВыплаты по датам (из колонки '{date_col}'):")
        # Фильтруем только строки с выплатами
        df_payments = df[df[payment_col].notna()].copy()
        if len(df_payments) > 0:
            payments_by_date = df_payments.groupby(date_col)[payment_col].agg(['count', 'sum']).reset_index()
            payments_by_date.columns = ['Дата', 'Количество выплат', 'Сумма']
            print(payments_by_date.to_string(index=False))
        else:
            print("Нет данных о выплатах")

print("\n4. ИНФОРМАЦИЯ О ЗАКАЗАХ:")
print("-" * 80)
order_col = df.columns[0]  # Первая колонка - номер заказа
print(f"Колонка с номерами заказов: '{order_col}'")
print(f"  - Уникальных заказов: {df[order_col].nunique()}")
print(f"  - Всего записей: {len(df)}")
print(f"  - Диапазон номеров: {df[order_col].min()} - {df[order_col].max()}")

print("\n5. ПРЕДЛОЖЕНИЕ ПО ИМПОРТУ:")
print("-" * 80)
print("""
Варианты сопоставления заказов между старой и новой системой:

1. По ucoin_order_id (если есть в обеих системах)
2. По item_number (номер сделки) - если он совпадает
3. По комбинации: дата продажи + сумма + количество монет
4. ПРОСТОЙ ВАРИАНТ: Привязать все выплаты напрямую к поставке V3
   (без привязки к конкретным заказам, так как номера заказов не совпадают)

Рекомендация: Использовать вариант 4 - привязать выплаты напрямую к поставке V3,
так как:
- Все выплаты относятся к одной поставке V3
- Номера заказов в старой и новой системе не совпадают
- В таблице supplier_payments есть поле related_supplies для указания поставки
- Можно указать комментарий с информацией о том, что это исторические выплаты
""")

print("\n6. СТРУКТУРА ДЛЯ ИМПОРТА:")
print("-" * 80)
print("""
Для каждой строки с выплатой создать запись в supplier_payments:
- supplier_id: ID комиссионера поставки V3
- date_payment: дата выплаты (из колонки "Дата")
- sum_payment: сумма выплаты (из колонки "Сумма выплат")
- comment: "Исторические выплаты по поставке V3 (импорт из старой системы)"
- related_supplies: "V3"
""")

