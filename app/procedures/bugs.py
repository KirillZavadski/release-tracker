from flask import jsonify, request, session
from flask_login import current_user, login_required

from app.models.models import Bug, Release, Service, db
from app.models.enums import BugStatus
from app.procedures.api import api_bp

from sqlalchemy.exc import SQLAlchemyError


def _get_current_user_id() -> int | None:
    if getattr(current_user, 'is_authenticated', False):
        return int(current_user.id)
    user_id = session.get('user_id')
    return int(user_id) if user_id is not None else None


def _is_admin_user() -> bool:
    if getattr(current_user, 'is_authenticated', False):
        if getattr(current_user, 'is_admin', False) is True:
            return True
        role = getattr(current_user, 'role', None)
        if isinstance(role, str) and role.lower() == 'admin':
            return True
    return bool(session.get('is_admin'))


def _parse_bug_status(raw_value: object) -> BugStatus | None:
    if isinstance(raw_value, BugStatus):
        return raw_value
    if not isinstance(raw_value, str):
        return None
    normalized = raw_value.strip().upper()
    for item in BugStatus:
        if item.name == normalized or item.value.upper() == normalized:
            return item
    return None


def _can_access_service(service: Service, user_id: int) -> bool:
    if _is_admin_user():
        return True
    if getattr(service, 'user_id', None) == user_id:
        return True
    members = getattr(service, 'members', None)
    if members is not None:
        return any(getattr(m, 'id', m) == user_id for m in members)
    return False


def _accessible_service_ids(user_id: int) -> list[int] | None:
    if _is_admin_user():
        return None
    owned = Service.query.filter_by(user_id=user_id).all()
    ids = {s.id for s in owned}
    for s in Service.query.all():
        if _can_access_service(s, user_id):
            ids.add(s.id)
    return list(ids)


@api_bp.route('/bugs', methods=['GET'])
@login_required
def list_bugs():
    user_id = _get_current_user_id()
    if user_id is None:
        return jsonify({'error': 'Пользователь не найден в сессии'}), 401

    query = Bug.query
    service_ids = _accessible_service_ids(user_id)
    if service_ids is not None:
        if not service_ids:
            return jsonify({'bugs': []}), 200
        query = query.filter(Bug.service_id.in_(service_ids))

    service_id_param = request.args.get('service_id', type=int)
    release_id_param = request.args.get('release_id', type=int)
    status_param = request.args.get('status')

    if service_id_param is not None:
        query = query.filter(Bug.service_id == service_id_param)
    if release_id_param is not None:
        query = query.filter(Bug.release_id == release_id_param)
    if status_param:
        parsed_status = _parse_bug_status(status_param)
        if parsed_status is None:
            return jsonify({'error': 'Некорректный статус бага'}), 400
        query = query.filter(Bug.status == parsed_status)

    bugs = query.order_by(Bug.id.desc()).all()
    return jsonify({'bugs': [b.to_dict() for b in bugs]}), 200


@api_bp.route('/bugs', methods=['POST'])
@login_required
def create_bug():
    user_id = _get_current_user_id()
    if user_id is None:
        return jsonify({'error': 'Пользователь не найден в сессии'}), 401

    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    description = data.get('description')
    service_id = data.get('service_id')
    release_id = data.get('release_id')

    if not title:
        return jsonify({'error': 'Поле title обязательно'}), 400
    if service_id is None:
        return jsonify({'error': 'Поле service_id обязательно'}), 400

    try:
        service_id = int(service_id)
        release_id = int(release_id) if release_id is not None else None
    except (TypeError, ValueError):
        return jsonify({'error': 'Некорректный формат service_id или release_id'}), 400

    service = db.session.get(Service, service_id)
    if service is None:
        return jsonify({'error': 'Сервис не найден'}), 404

    if not _can_access_service(service, user_id):
        return jsonify({'error': 'Нет доступа к выбранному сервису'}), 403

    if release_id is not None:
        release = db.session.get(Release, release_id)
        if release is None:
            return jsonify({'error': 'Релиз не найден'}), 404
        if release.service_id != service.id:
            return jsonify({'error': 'Релиз принадлежит другому сервису'}), 400

    if 'assignee_id' in data and data['assignee_id'] is not None:
        return jsonify({'error': 'Назначение ответственных в этом модуле недоступно'}), 403

    bug = Bug(
        title=title,
        description=description,
        status=BugStatus.OPEN,
        service_id=service.id,
        release_id=release_id,
        reporter_id=user_id,
        assignee_id=None,
    )

    try:
        db.session.add(bug)
        db.session.commit()
    except SQLAlchemyError as e:
        db.session.rollback()
        err_msg = str(getattr(e, 'orig', e))
        return jsonify({
            'error': 'Ошибка проверки релиза на уровне базы данных',
            'details': err_msg,
        }), 400

    return jsonify({'bug': bug.to_dict()}), 201


@api_bp.route('/bugs/<int:bug_id>', methods=['DELETE'])
@login_required
def delete_bug(bug_id: int):
    user_id = _get_current_user_id()
    if user_id is None:
        return jsonify({'error': 'Пользователь не найден в сессии'}), 401

    bug = db.session.get(Bug, bug_id)
    if bug is None:
        return jsonify({'error': 'Баг не найден'}), 404

    service = db.session.get(Service, bug.service_id)
    if service is None or not _can_access_service(service, user_id):
        return jsonify({'error': 'Нет доступа к этому багу'}), 403

    db.session.delete(bug)
    db.session.commit()
    return jsonify({'deleted_id': bug_id}), 200


@api_bp.route('/bugs/<int:bug_id>/release', methods=['POST'])
@login_required
def attach_bug_to_release(bug_id: int):
    user_id = _get_current_user_id()
    if user_id is None:
        return jsonify({'error': 'Пользователь не найден в сессии'}), 401

    data = request.get_json(silent=True) or {}
    release_id = data.get('release_id')
    if release_id is None:
        return jsonify({'error': 'Поле release_id обязательно'}), 400

    bug = db.session.get(Bug, bug_id)
    if bug is None:
        return jsonify({'error': 'Баг не найден'}), 404

    service = db.session.get(Service, bug.service_id)
    if service is None or not _can_access_service(service, user_id):
        return jsonify({'error': 'Нет доступа к этому багу'}), 403

    release = db.session.get(Release, int(release_id))
    if release is None:
        return jsonify({'error': 'Релиз не найден'}), 404
    if release.service_id != bug.service_id:
        return jsonify({'error': 'Релиз относится к другому сервису'}), 400

    bug.release_id = release.id
    db.session.commit()
    return jsonify({'bug': bug.to_dict()}), 200


@api_bp.route('/bugs/<int:bug_id>/release', methods=['DELETE'])
@login_required
def detach_bug_from_release(bug_id: int):
    user_id = _get_current_user_id()
    if user_id is None:
        return jsonify({'error': 'Пользователь не найден в сессии'}), 401

    bug = db.session.get(Bug, bug_id)
    if bug is None:
        return jsonify({'error': 'Баг не найден'}), 404

    service = db.session.get(Service, bug.service_id)
    if service is None or not _can_access_service(service, user_id):
        return jsonify({'error': 'Нет доступа к этому багу'}), 403

    bug.release_id = None
    db.session.commit()
    return jsonify({'bug': bug.to_dict()}), 200


@api_bp.route('/bugs/<int:bug_id>/status', methods=['PATCH'])
@login_required
def update_bug_status(bug_id: int):
    user_id = _get_current_user_id()
    if user_id is None:
        return jsonify({'error': 'Пользователь не найден в сессии'}), 401

    data = request.get_json(silent=True) or {}
    next_status = _parse_bug_status(data.get('status'))
    if next_status is None:
        return jsonify({'error': 'Некорректный целевой статус'}), 400

    bug = db.session.get(Bug, bug_id)
    if bug is None:
        return jsonify({'error': 'Баг не найден'}), 404

    service = db.session.get(Service, bug.service_id)
    if service is None or not _can_access_service(service, user_id):
        return jsonify({'error': 'Нет доступа к этому багу'}), 403

    current_status = bug.status if isinstance(bug.status, BugStatus) else _parse_bug_status(bug.status)
    status_order = list(BugStatus)
    if current_status not in status_order:
        return jsonify({'error': 'Текущий статус бага не поддерживается'}), 400

    current_idx = status_order.index(current_status)
    target_idx = status_order.index(next_status)

    if target_idx != current_idx + 1:
        allowed_next = status_order[current_idx + 1].value if current_idx + 1 < len(status_order) else None
        return jsonify({
            'error': 'Статус можно менять только по порядку на следующую стадию',
            'current_status': current_status.value,
            'allowed_next_status': allowed_next,
        }), 400

    bug.status = next_status

    try:
        db.session.commit()
    except SQLAlchemyError as e:
        db.session.rollback()
        err_msg = str(getattr(e, 'orig', e))
        return jsonify({
            'error': 'Ошибка перехода статуса на уровне базы данных',
            'details': err_msg,
        }), 400

    return jsonify({'bug': bug.to_dict()}), 200