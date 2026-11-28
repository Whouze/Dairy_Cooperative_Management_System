from flask import Blueprint, jsonify, request

from middleware.middleware import require_auth, require_role
from route.response import handle_route_error
from service.grade_service import GradeService
from utils.audit import audit_log

grade_bp = Blueprint('grade', __name__, url_prefix='/grade')


@grade_bp.route('/', methods=['GET'])
@require_auth
def get_all_grades():
    try:
        return jsonify(GradeService.get_all()), 200
    except Exception as exc:
        return handle_route_error(exc)


@grade_bp.route('/', methods=['POST'])
@require_auth
@require_role('admin')
def create_grade():
    try:
        result = GradeService.create(request.get_json(force=True, silent=True) or {})
        audit_log('grade_created', target_id=result.get('data', {}).get('id_grade'))
        return jsonify(result), 201
    except Exception as exc:
        return handle_route_error(exc)


@grade_bp.route('/chart/', methods=['GET'])
@require_auth
@require_role('admin')
def chart_grade_bulan_ini():
    try:
        return jsonify(GradeService.chart_grade_bulan_ini()), 200
    except Exception as exc:
        return handle_route_error(exc)


@grade_bp.route('/<id_grade>', methods=['GET'])
@require_auth
def get_grade(id_grade):
    try:
        return jsonify(GradeService.get_by_id(id_grade)), 200
    except Exception as exc:
        return handle_route_error(exc)


@grade_bp.route('/<id_grade>', methods=['PUT'])
@require_auth
@require_role('admin')
def update_grade(id_grade):
    try:
        result = GradeService.update(id_grade, request.get_json(force=True, silent=True) or {})
        audit_log('grade_updated', target_id=id_grade)
        return jsonify(result), 200
    except Exception as exc:
        return handle_route_error(exc)


@grade_bp.route('/<id_grade>', methods=['DELETE'])
@require_auth
@require_role('admin')
def delete_grade(id_grade):
    try:
        result = GradeService.delete(id_grade)
        audit_log('grade_deleted', target_id=id_grade)
        return jsonify(result), 200
    except Exception as exc:
        return handle_route_error(exc)
