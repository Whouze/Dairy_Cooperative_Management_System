import re
from datetime import datetime, timezone

from email_validator import EmailNotValidError, validate_email
from pydantic import ValidationError

from config.supabase_client import create_admin_client, create_anon_client, supabase_admin
from schema.auth_schema import LoginSchema, RegisterSchema
from service.service_error import ServiceError


class AuthService:
    ROLE_ANGGOTA = 1

    @staticmethod
    def is_duplicate(table, column, value):
        response = supabase_admin.table(table) \
            .select(column) \
            .eq(column, value) \
            .limit(1) \
            .execute()
        return len(response.data or []) > 0

    @staticmethod
    def normalize_email(email, invalid_message=None):
        if not email:
            raise ServiceError('Email is required')

        try:
            return validate_email(email.lower().strip(), check_deliverability=False).normalized
        except EmailNotValidError as e:
            raise ServiceError(invalid_message or str(e))

    @staticmethod
    def validate_password(password):
        if not password:
            raise ServiceError('Password is required')

        if len(password) < 8:
            raise ServiceError('Password minimal harus 8 karakter.')

        if not re.search(r"[A-Za-z]", password):
            raise ServiceError('Password harus mengandung setidaknya satu huruf.')

        if not re.search(r"[0-9]", password):
            raise ServiceError('Password harus mengandung setidaknya satu angka.')

    @staticmethod
    def login(data):
        if not data:
            raise ServiceError('Invalid input')

        try:
            validated = LoginSchema(**data)
        except ValidationError as e:
            raise ServiceError(e.errors()[0]['msg'])

        email = AuthService.normalize_email(validated.email)
        password = validated.password

        try:
            supabase_auth = create_anon_client()
            auth_response = supabase_auth.auth.sign_in_with_password({
                'email': email,
                'password': password
            })
        except Exception as e:
            if 'Invalid login credentials' in str(e):
                raise ServiceError('Email atau password kamu salah')
            raise

        user_id = auth_response.user.id
        user_data = supabase_admin.table('Users') \
            .select('users_id, users_email, users_roles_id') \
            .eq('users_id', user_id) \
            .limit(1) \
            .execute()

        if not user_data.data:
            raise ServiceError('User not found', 404)

        user = user_data.data[0]

        return {
            'data': {
                'access_token': auth_response.session.access_token,
                'refresh_token': auth_response.session.refresh_token,
                'expires_in': 3600,
                'user': {
                    'id': user['users_id'],
                    'role': user['users_roles_id'],
                    'email': user['users_email']
                }
            },
            'message': 'Login successful'
        }

    @staticmethod
    def refresh(refresh_token):
        if not refresh_token:
            raise ServiceError('Refresh token is required', 401)

        try:
            supabase_auth = create_anon_client()
            new_session = supabase_auth.auth.refresh_session(refresh_token)
        except Exception:
            raise ServiceError('Refresh token tidak valid atau kadaluarsa', 401)

        return {
            'status': 'success',
            'access_token': new_session.session.access_token,
            'refresh_token': new_session.session.refresh_token,
            'expires_in': 3600
        }

    @staticmethod
    def register(data):
        if not data:
            raise ServiceError('Invalid input')

        try:
            validated = RegisterSchema(**data)
        except ValidationError as e:
            raise ServiceError(e.errors()[0]['msg'])

        email = AuthService.normalize_email(validated.email, 'Format email tidak valid')
        password = validated.password
        nama = validated.nama_lengkap
        tipe = validated.tipe

        AuthService.validate_password(password)

        if tipe != 'anggota':
            raise ServiceError('Registrasi mandiri hanya untuk anggota', 403)

        if AuthService.is_duplicate('Users', 'users_email', email):
            raise ServiceError('Email sudah terdaftar. Silakan login atau gunakan email lain.', 409)

        auth_response = create_admin_client().auth.admin.create_user({
            'email': email,
            'password': password,
            'email_confirm': True
        })

        if not auth_response.user:
            raise ServiceError('Registrasi gagal, coba beberapa saat lagi')

        user_id = auth_response.user.id
        created_at = datetime.now(timezone.utc).isoformat()

        try:
            supabase_admin.table('Users').insert({
                'users_id': user_id,
                'users_email': email,
                'users_roles_id': AuthService.ROLE_ANGGOTA,
                'created_at': created_at
            }).execute()

            supabase_admin.table('Anggota').insert({
                'id_anggota': user_id,
                'no_kartu': data.get('nomor_kartu', ''),
                'username_anggota': email,
                'nama': nama,
                'id_hak_akses': AuthService.ROLE_ANGGOTA,
                'desa_anggota': data.get('desa_anggota', ''),
                'kelompok_pos': data.get('kelompok_pos', ''),
                'tgl_bergabung': data.get('tanggal_bergabung', None),
                'created_at': created_at
            }).execute()
        except Exception:
            try:
                create_admin_client().auth.admin.delete_user(user_id)
            except Exception as cleanup_err:
                from utils.logger import logger
                logger.error(
                    f'Failed to cleanup auth user {user_id} after registration failure: {cleanup_err}'
                )
            raise

        return {
            'message': 'Registrasi berhasil.',
            'user': {
                'id': user_id,
                'email': email,
                'role_id': AuthService.ROLE_ANGGOTA
            }
        }

    @staticmethod
    def logout(auth_header):
        if auth_header and auth_header.startswith('Bearer '):
            try:
                token = auth_header[7:]
                from utils.auth_profile import invalidate_auth_cache
                invalidate_auth_cache(token)
                supabase_auth = create_anon_client()
                supabase_auth.auth.sign_out(token)
            except Exception as e:
                from utils.logger import logger
                logger.warning(f'Failed to invalidate token on logout: {e}')

        return {'message': 'Logout successful'}
