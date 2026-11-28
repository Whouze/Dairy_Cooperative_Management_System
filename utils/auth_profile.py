import threading

from cachetools import TTLCache
from flask import request

from config.supabase_client import supabase_admin

_auth_cache: TTLCache = TTLCache(maxsize=500, ttl=300)
_cache_lock = threading.Lock()


def invalidate_auth_cache(token: str) -> None:
    with _cache_lock:
        _auth_cache.pop(token, None)


def _extract_access_token():
    token = request.cookies.get('access_token')
    if token:
        return token, None

    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None, {'error': 'Valid Authorization Bearer header is required'}

    return auth_header[7:], None


def auth_users():
    token, token_error = _extract_access_token()
    if token_error:
        return None, token_error, 401

    with _cache_lock:
        cached = _auth_cache.get(token)
    if cached:
        return cached, None, 200

    try:
        user_response = supabase_admin.auth.get_user(token)
        user_id = user_response.user.id

        user_data = supabase_admin.table('Users') \
            .select('users_id, users_email, users_roles_id, Hak_akses(nama_peran), Anggota(id_anggota, nama, no_kartu, desa_anggota, kelompok_pos, tgl_bergabung, id_hak_akses), Pengurus(id_pengurus, nama, id_hak_akses)') \
            .eq('users_id', user_id) \
            .single() \
            .execute()

        if not user_data.data:
            return None, {'error': 'User not found'}, 404

        record = user_data.data
        anggota_data = record.get('Anggota')
        pengurus_data = record.get('Pengurus')
        role_id = record.get('users_roles_id')
        user_hak_akses = record.get('Hak_akses') or {}
        role_name = (user_hak_akses.get('nama_peran') or '').lower()

        if role_id == 0 or role_name == 'admin':
            role = 'admin'
            profile = pengurus_data or anggota_data or record
        elif anggota_data:
            role = 'anggota'
            profile = anggota_data
        elif pengurus_data:
            role = 'pengurus'
            profile = pengurus_data
        else:
            return None, {'error': 'User has no role assigned'}, 400

        # Inject nama_peran from top-level Hak_akses into profile
        if isinstance(profile, dict) and user_hak_akses:
            profile['Hak_akses'] = user_hak_akses

        user_info = {
            'users_id': record['users_id'],
            'users_email': record['users_email'],
            'role': role,
            'profile': profile,
            'access_token': token,
        }

        with _cache_lock:
            _auth_cache[token] = user_info

        return user_info, None, 200
    except Exception as exc:
        from utils.logger import logger
        logger.warning(f'Auth verification failed: {exc}')
        return None, {'error': 'Token tidak valid atau kadaluarsa'}, 401
