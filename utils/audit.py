import json
import re

from flask import g, request

from utils.logger import logger

_EMAIL_RE = re.compile(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}')
_SENSITIVE_KEYS = frozenset({'password', 'token', 'secret', 'otp', 'otp_code', 'otp_hash'})


def _mask_email(email):
    if not email or not isinstance(email, str):
        return email
    parts = email.split('@')
    if len(parts) != 2:
        return email
    local = parts[0]
    masked_local = local[0] + '***' + (local[-1] if len(local) > 1 else '')
    return f'{masked_local}@{parts[1]}'


def _mask_ip(ip):
    if not ip or not isinstance(ip, str):
        return ip
    parts = ip.split('.')
    if len(parts) == 4:
        return f'{parts[0]}.{parts[1]}.***.***.***'
    return ip[:8] + '***'


def _mask_value(key, value):
    if key in _SENSITIVE_KEYS:
        return '***REDACTED***'
    if isinstance(value, str) and _EMAIL_RE.fullmatch(value):
        return _mask_email(value)
    return value


def _sanitize_details(details):
    return {k: _mask_value(k, v) for k, v in details.items()}


def audit_log(event, actor_id=None, target_id=None, status='success', **details):
    raw_actor = actor_id or getattr(g, 'users_id', None) or 'anonymous'
    actor = _mask_email(raw_actor) if isinstance(raw_actor, str) and '@' in raw_actor else raw_actor

    raw_ip = request.headers.get('X-Forwarded-For', request.remote_addr) if request else None

    payload = {
        'event': event,
        'actor_id': actor,
        'target_id': target_id,
        'status': status,
        'ip': _mask_ip(raw_ip),
        'user_agent': (request.headers.get('User-Agent', '')[:80] + '...') if request else None,
        **_sanitize_details(details),
    }
    logger.info(f"AUDIT {json.dumps(payload, default=str)}")
