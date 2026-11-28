from flask import g, jsonify, request
from functools import wraps
from utils.auth_profile import auth_users
from utils.audit import audit_log

CSRF_SAFE_METHODS = frozenset(['GET', 'HEAD', 'OPTIONS'])


def require_csrf(f):
    """
    Middleware decorator for CSRF protection via custom header.
    Requires X-Requested-With: XMLHttpRequest on state-changing requests.
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if request.method not in CSRF_SAFE_METHODS:
            if request.headers.get('X-Requested-With') != 'XMLHttpRequest':
                return jsonify({'error': 'CSRF validation failed'}), 403
        return f(*args, **kwargs)
    return decorated_function

def require_auth(f):
    """
    Middleware decorator for authentication
    
    Usage:
        @app.route('/api/profile/me')
        @require_auth
        def get_profile():
            # Data user otomatis ada di g
            return jsonify({'users_id': g.users_id})
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Call helper function
        user_info, error, status = auth_users()
        
        if error:
            audit_log('authentication_failed', status='failed', reason=error.get('error') or error)
            return jsonify(error), status
        
        # Simpan user info ke Flask global context (g)
        g.users_id = user_info['users_id']
        g.users_email = user_info['users_email']
        g.role = user_info['role']
        g.profile = user_info['profile']
        g.access_token = user_info['access_token']
        
        # Jalankan endpoint function
        return f(*args, **kwargs)
    
    return decorated_function


def require_role(*allowed_roles):
    """
    Middleware decorator for role checking
    
    Usage:
        @require_role('pengurus')
        @require_role('anggota', 'pengurus')
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not hasattr(g, 'role'):
                return jsonify({'error': 'Authentication required'}), 401

            has_access = g.role in allowed_roles
            if g.role == 'admin' and 'pengurus' in allowed_roles:
                has_access = True

            if not has_access:
                audit_log(
                    'access_denied',
                    status='failed',
                    required_roles=list(allowed_roles),
                    actual_role=getattr(g, 'role', None)
                )
                return jsonify({
                    'error': f'Access denied. Required role: {", ".join(allowed_roles)}'
                }), 403
            
            return f(*args, **kwargs)
        
        return decorated_function
    return decorator
