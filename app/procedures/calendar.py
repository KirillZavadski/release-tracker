import calendar as pycalendar
from datetime import date
from flask import request, jsonify
from flask_login import login_required, current_user

from app.models.models import db, CalendarEvent, User
from app.procedures.api import api_bp


@api_bp.route('/calendar/events', methods=['GET'])
@login_required
def get_calendar_events():
    today = date.today()
    year = request.args.get('year', default=today.year, type=int)
    month = request.args.get('month', default=today.month, type=int)

    if not (1 <= month <= 12):
        return jsonify({'error': 'Некорректный месяц'}), 400

    _, last_day = pycalendar.monthrange(year, month)
    start_date = date(year, month, 1)
    end_date = date(year, month, last_day)

    query = CalendarEvent.query.filter(
        CalendarEvent.due_date >= start_date,
        CalendarEvent.due_date <= end_date,
    )

    if getattr(current_user, 'is_admin', False):
        assignee_id = request.args.get('assignee_id', type=int)
        if assignee_id:
            query = query.filter(CalendarEvent.assignee_id == assignee_id)
    else:
        query = query.filter(CalendarEvent.assignee_id == current_user.id)

    events = query.order_by(CalendarEvent.due_date.asc(), CalendarEvent.id.asc()).all()

    return jsonify([
        {
            'id': ev.id,
            'title': ev.title,
            'due_date': ev.due_date.isoformat(),
            'assignee_id': ev.assignee_id,
            'assignee_name': ev.assignee.username if ev.assignee else '',
            'event_type': ev.event_type,
            'release_id': ev.release_id,
        }
        for ev in events
    ]), 200


@api_bp.route('/calendar/events', methods=['POST'])
@login_required
def create_calendar_event():
    if not getattr(current_user, 'is_admin', False):
        return jsonify({'error': 'Создавать события может только администратор'}), 403

    data = request.get_json() or {}
    title = str(data.get('title') or '').strip()
    raw_date = str(data.get('due_date') or '').strip()
    assignee_id = data.get('assignee_id', current_user.id)

    if not title:
        return jsonify({'error': 'Укажите название события'}), 400

    try:
        due_date = date.fromisoformat(raw_date)
    except ValueError:
        return jsonify({'error': 'Некорректная дата (ожидается ГГГГ-ММ-ДД)'}), 400

    try:
        assignee = db.session.get(User, int(assignee_id))
    except (TypeError, ValueError):
        return jsonify({'error': 'Некорректный ID исполнителя'}), 400

    if not assignee:
        return jsonify({'error': 'Исполнитель не найден'}), 404

    event = CalendarEvent(
        title=title,
        due_date=due_date,
        assignee_id=assignee.id,
        created_by_id=current_user.id,
        event_type='custom',
    )
    db.session.add(event)
    db.session.commit()

    return jsonify({
        'id': event.id,
        'title': event.title,
        'due_date': event.due_date.isoformat(),
        'assignee_id': event.assignee_id,
        'assignee_name': assignee.username,
        'event_type': event.event_type,
        'release_id': event.release_id,
    }), 201