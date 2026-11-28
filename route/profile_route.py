from flask import Blueprint, request, jsonify, g
from config.limiter import limiter
from middleware.middleware import require_auth
from route.response import internal_error_response, service_error_response
from service.email_change_service import EmailChangeService
from service.profile_service import ProfileService
from service.service_error import ServiceError
from utils.audit import audit_log

profile_bp = Blueprint('profile', __name__, url_prefix='/profile')

@profile_bp.route('/', methods=['GET'])
@require_auth
def get_profile():
    try:
        response = ProfileService.get_profile_response(
            g.users_id,
            g.users_email,
            g.role,
            g.profile
        )
        
        return jsonify({
            'data': response,
            'message': 'Load Profile Successfully'
        }), 200
    except Exception as e:
        return internal_error_response(e)

@profile_bp.route('/', methods=['PATCH'])
@require_auth
def update_profile():
    try:
        data = request.get_json()

        if not data:
            return jsonify({'error': 'Empty request'}), 400

        success, error = ProfileService.update_profile(
            g.users_id,
            g.role,
            data
        )

        if not success:
            return jsonify({'error': error}), 400

        audit_log('profile_updated', target_id=g.users_id)
        return jsonify({
            'message': 'Profile updated successfully'
        }), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@profile_bp.route('/request-email-change', methods=['POST'])
@require_auth
@limiter.limit("3 per minute")
def request_email_change():
    try:
        response = EmailChangeService.request_email_change(
            g.users_id, g.users_email, request.get_json()
        )
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@profile_bp.route('/verify-email-change', methods=['POST'])
@require_auth
@limiter.limit("5 per minute")
def verify_email_change():
    try:
        response = EmailChangeService.verify_email_change(
            g.users_id, g.role, request.get_json()
        )
        audit_log('email_changed', target_id=g.users_id)
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)

