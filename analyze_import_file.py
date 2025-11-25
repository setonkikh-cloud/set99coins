#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Анализ файла для импорта монет"""

import pandas as pd
import re

file_path = r'C:\Users\seton\Downloads\112200.xlsx'

df = pd.read_excel(file_path)

print(f'Всего строк: {len(df)}')
print(f'Колонки: {list(df.columns)}')
print('\n' + '='*60)
print('Примеры данных (первые 30 строк):')
print('='*60)

for i in range(min(30, len(df))):
    val = str(df.iloc[i, 0]) if pd.notna(df.iloc[i, 0]) else ''
    if val.strip():
        print(f'{i+1:3d}. {val}')

print('\n' + '='*60)
print('Анализ форматов:')
print('='*60)

samples = [str(df.iloc[i, 0]) for i in range(len(df)) if pd.notna(df.iloc[i, 0]) and str(df.iloc[i, 0]).strip()]

patterns = {
    'с_альбомом': [],      # 380*6012+ (формат: поставка*альбомлистряд+)
    'только_поставка': [],  # 440* (только поставка, без альбома)
    'контейнер': [],        # 423*box (контейнер)
    'множественные': []     # 380*6012+ 380*6016+ (несколько монет в одной строке)
}

for s in samples:
    s = s.strip()
    if not s:
        continue
    
    # Проверяем формат с альбомом (содержит + в конце)
    if '*' in s and '+' in s:
        patterns['с_альбомом'].append(s)
    # Проверяем контейнер
    elif 'box' in s.lower():
        patterns['контейнер'].append(s)
    # Проверяем только поставку (заканчивается на *)
    elif s.endswith('*') and not '+' in s:
        patterns['только_поставка'].append(s)
    # Множественные монеты в одной строке
    if '*' in s and len(s.split()) > 1:
        patterns['множественные'].append(s)

print(f'\n1. С альбомом (формат поставка*альбомлистряд+): {len(patterns["с_альбомом"])} записей')
if patterns['с_альбомом']:
    print('   Примеры:')
    for ex in patterns['с_альбомом'][:5]:
        print(f'     - {ex}')

print(f'\n2. Только поставка (440*): {len(patterns["только_поставка"])} записей')
if patterns['только_поставка']:
    print('   Примеры:')
    for ex in patterns['только_поставка'][:5]:
        print(f'     - {ex}')

print(f'\n3. Контейнер (423*box): {len(patterns["контейнер"])} записей')
if patterns['контейнер']:
    print('   Примеры:')
    for ex in patterns['контейнер'][:5]:
        print(f'     - {ex}')

print(f'\n4. Множественные монеты в одной строке: {len(patterns["множественные"])} записей')
if patterns['множественные']:
    print('   Примеры:')
    for ex in patterns['множественные'][:5]:
        print(f'     - {ex}')

# Парсинг примеров с альбомом
print('\n' + '='*60)
print('Парсинг примеров с альбомом:')
print('='*60)

for ex in patterns['с_альбомом'][:10]:
    # Формат: 380*6012+ или 123*6011+
    # поставка*альбом(1)лист(2)ряд(1)+
    parts = ex.split('*')
    if len(parts) == 2:
        supply = parts[0].strip()
        location = parts[1].strip().rstrip('+').strip()
        print(f'\n  "{ex}"')
        print(f'    Поставка: {supply}')
        print(f'    Локация: {location}')
        
        # Парсим локацию
        if location.isdigit() and len(location) >= 3:
            album = int(location[0])
            if len(location) == 4:
                # Альбом 6: 4 цифры (6012 = альбом 6, лист 01, ряд 2)
                sheet = int(location[1:3])
                row = int(location[3])
                print(f'    Альбом: {album}, Лист: {sheet}, Ряд: {row}')
            elif len(location) == 5:
                # Обычные альбомы: 5 цифр (91263 = альбом 9, лист 12, ячейка 63)
                sheet = int(location[1:3])
                cell = int(location[3:5])
                print(f'    Альбом: {album}, Лист: {sheet}, Ячейка: {cell}')





