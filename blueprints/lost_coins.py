from flask import Blueprint, jsonify, request

from utils import get_db_connection

lost_coins_bp = Blueprint('lost_coins', __name__)


def ensure_lost_coins_table(cursor):
    """Создает таблицу lost_coins при первом обращении."""
    cursor.execute(
        '''
        CREATE TABLE IF NOT EXISTS lost_coins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            coin_name TEXT NOT NULL,
            supply_id INTEGER,
            order_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        '''
    )


def _parse_optional_int(value, field_name):
    """Пытается привести значение к int, возвращает None для пустых полей."""
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f'Некорректное значение для поля "{field_name}"')


@lost_coins_bp.route('/api/lost-coins', methods=['GET'])
def api_get_lost_coins():
    """Возвращает список всех потерянных монет."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_lost_coins_table(cursor)

        cursor.execute(
            '''
            SELECT id, coin_name, supply_id, order_id, created_at
            FROM lost_coins
            ORDER BY created_at DESC, id DESC
            '''
        )
        rows = cursor.fetchall()
        conn.close()

        result = []
        for row in rows:
            result.append(
                {
                    'id': row['id'],
                    'coin_name': row['coin_name'],
                    'supply_id': row['supply_id'],
                    'order_id': row['order_id'],
                    'created_at': row['created_at'],
                }
            )

        return jsonify(result)

    except Exception as exc:  # pragma: no cover - логирование на стороне Flask
        return jsonify({'error': str(exc)}), 500


@lost_coins_bp.route('/api/lost-coins', methods=['POST'])
def api_create_lost_coin():
    """Создает новую запись о потеряшке."""
    try:
        data = request.get_json() or {}
        coin_name = (data.get('coin_name') or '').strip()
        if not coin_name:
            return jsonify({'error': 'Поле "монета" обязательно'}), 400

        try:
            supply_id = _parse_optional_int(data.get('supply_id'), 'поставка')
            order_id = _parse_optional_int(data.get('order_id'), 'номер заказа')
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_lost_coins_table(cursor)
        cursor.execute(
            '''
            INSERT INTO lost_coins (coin_name, supply_id, order_id)
            VALUES (?, ?, ?)
            ''',
            (coin_name, supply_id, order_id),
        )
        new_id = cursor.lastrowid
        conn.commit()
        conn.close()

        return jsonify({'success': True, 'id': new_id})

    except Exception as exc:  # pragma: no cover
        return jsonify({'error': str(exc)}), 500


@lost_coins_bp.route('/api/lost-coins/<int:lost_coin_id>', methods=['PUT'])
def api_update_lost_coin(lost_coin_id):
    """Обновляет запись о потерянной монете."""
    try:
        data = request.get_json() or {}
        coin_name = (data.get('coin_name') or '').strip()
        if not coin_name:
            return jsonify({'error': 'Поле "монета" обязательно'}), 400

        try:
            supply_id = _parse_optional_int(data.get('supply_id'), 'поставка')
            order_id = _parse_optional_int(data.get('order_id'), 'номер заказа')
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400

        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_lost_coins_table(cursor)
        cursor.execute(
            '''
            UPDATE lost_coins
            SET coin_name = ?, supply_id = ?, order_id = ?
            WHERE id = ?
            ''',
            (coin_name, supply_id, order_id, lost_coin_id),
        )

        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Запись не найдена'}), 404

        conn.commit()
        conn.close()
        return jsonify({'success': True})

    except Exception as exc:  # pragma: no cover
        return jsonify({'error': str(exc)}), 500


@lost_coins_bp.route('/api/lost-coins/<int:lost_coin_id>', methods=['DELETE'])
def api_delete_lost_coin(lost_coin_id):
    """Удаляет запись после нахождения монеты."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        ensure_lost_coins_table(cursor)
        cursor.execute('DELETE FROM lost_coins WHERE id = ?', (lost_coin_id,))

        if cursor.rowcount == 0:
            conn.close()
            return jsonify({'error': 'Запись не найдена'}), 404

        conn.commit()
        conn.close()
        return jsonify({'success': True})

    except Exception as exc:  # pragma: no cover
        return jsonify({'error': str(exc)}), 500


