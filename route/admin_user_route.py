from flask import Blueprint, jsonify, request

from middleware.middleware import require_auth, require_role
from route.response import internal_error_response, service_error_response
from service.admin_register_service import AdminRegisterService
from service.admin_user_service import AdminUserService
from service.master_service import MasterService
from service.service_error import ServiceError
from utils.audit import audit_log

admin_user_bp = Blueprint('admin_user', __name__, url_prefix='/admin')


@admin_user_bp.route('/register', methods=['POST'])
@require_auth
@require_role('admin')
def register_user():
    try:
        response = AdminRegisterService.register_user(request.get_json(force=True, silent=True) or {})
        audit_log('admin_user_created', target_id=response.get('user', {}).get('id'))
        return jsonify(response), 201
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@admin_user_bp.route('/', methods=['GET'])
@require_auth
@require_role('admin')
def get_all_users():
    try:
        return jsonify(AdminUserService.get_all_users()), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@admin_user_bp.route('/anggota-non-registrasi', methods=['GET'])
@require_auth
@require_role('admin')
def get_anggota_non_registrasi():
    try:
        data = MasterService.get_all_anggota_non_registrasi()
        return jsonify(data), 200
    except Exception as e:
        return internal_error_response(e)


@admin_user_bp.route('/users/<string:user_id>', methods=['GET'])
@require_auth
@require_role('admin')
def get_user_detail(user_id):
    try:
        return jsonify(AdminUserService.get_user_detail(user_id)), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@admin_user_bp.route('/users/<string:user_id>', methods=['PATCH'])
@require_auth
@require_role('admin')
def update_user(user_id):
    try:
        response = AdminUserService.update_user(
            user_id,
            request.get_json(force=True, silent=True) or {}
        )
        audit_log('admin_user_updated', target_id=user_id)
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@admin_user_bp.route('/users/<string:user_id>', methods=['DELETE'])
@require_auth
@require_role('admin')
def delete_user(user_id):
    try:
        response = AdminUserService.delete_user(user_id)
        audit_log('admin_user_deleted', target_id=user_id)
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)
