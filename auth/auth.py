from flask import Blueprint, jsonify, request

from config.limiter import limiter
from config.settings import settings
from route.response import internal_error_response, service_error_response
from service.auth_service import AuthService
from service.password_reset_service import PasswordResetService
from service.registration_verification_service import RegistrationVerificationService
from service.service_error import ServiceError
from utils.audit import audit_log

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


def _set_auth_cookies(response, access_token, refresh_token):
    response.set_cookie(
        'access_token',
        access_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=3600,
    )
    response.set_cookie(
        'refresh_token',
        refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,
        max_age=60 * 60 * 24 * 7,
    )
    return response


def _clear_auth_cookies(response):
    response.delete_cookie('access_token', samesite=settings.COOKIE_SAMESITE, secure=settings.COOKIE_SECURE)
    response.delete_cookie('refresh_token', samesite=settings.COOKIE_SAMESITE, secure=settings.COOKIE_SECURE)
    return response


def _bearer_token():
    auth_header = request.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        return auth_header[7:]

    return None


@auth_bp.route('/login', methods=['POST'])
@limiter.limit("5 per minute")
def login():
    try:
        payload = request.get_json()
        response = AuthService.login(payload)
        data = response['data']

        res = jsonify({'message': 'Login successful', 'user': data['user']})
        _set_auth_cookies(res, data['access_token'], data['refresh_token'])
        return res, 200
    except ServiceError as e:
        email = (request.get_json(silent=True) or {}).get('email')
        audit_log('login_failed', actor_id=email, status='failed', reason=e.message)
        return service_error_response(e)
    except Exception as e:
        email = (request.get_json(silent=True) or {}).get('email')
        audit_log('login_failed', actor_id=email, status='failed', reason='server_error')
        return internal_error_response(e)


@auth_bp.route('/refresh', methods=['POST'])
@limiter.limit("10 per minute")
def refresh():
    try:
        refresh_token = request.cookies.get('refresh_token')
        response = AuthService.refresh(refresh_token)

        res = jsonify(response)
        _set_auth_cookies(res, response['access_token'], response['refresh_token'])
        return res, 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception:
        return jsonify({'message': 'Refresh token tidak valid atau kadaluarsa'}), 401


@auth_bp.route('/register', methods=['POST'])
@limiter.limit("3 per minute")
def register():
    try:
        response = RegistrationVerificationService.send_registration_otp(request.get_json())
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@auth_bp.route('/register/verify-otp', methods=['POST'])
@limiter.limit("5 per minute")
def register_verify_otp():
    try:
        response = RegistrationVerificationService.verify_registration_otp(request.get_json())
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@auth_bp.route('/register/complete', methods=['POST'])
@limiter.limit("5 per minute")
def register_complete():
    try:
        response = RegistrationVerificationService.complete_registration(request.get_json())
        return jsonify(response), 201
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@auth_bp.route('/logout', methods=['POST'])
def logout():
    try:
        token = _bearer_token() or request.cookies.get('access_token')
        auth_header = f'Bearer {token}' if token else ''

        response = AuthService.logout(auth_header)
        res = jsonify(response)
        _clear_auth_cookies(res)
        return res, 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@auth_bp.route('/forgot-password', methods=['POST'])
@limiter.limit("3 per minute")
def forgot_password():
    try:
        response = PasswordResetService.forgot_password(request.get_json())
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@auth_bp.route('/verify-otp', methods=['POST'])
@limiter.limit("5 per minute")
def verify_otp():
    try:
        response = PasswordResetService.verify_otp(request.get_json())
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)


@auth_bp.route('/reset-password', methods=['POST'])
@limiter.limit("3 per minute")
def reset_password():
    try:
        response = PasswordResetService.reset_password(request.get_json())
        return jsonify(response), 200
    except ServiceError as e:
        return service_error_response(e)
    except Exception as e:
        return internal_error_response(e)
