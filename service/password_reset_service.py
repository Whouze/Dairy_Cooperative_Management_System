import hmac
import hashlib
import secrets
import string
from datetime import datetime, timedelta, timezone

from config.settings import settings
from config.supabase_client import create_admin_client, supabase_admin
from service.auth_service import AuthService
from service.email_service import EmailService
from service.service_error import ServiceError
from utils.audit import audit_log
from utils.logger import logger


class PasswordResetService:
    @staticmethod
    def generate_otp(length=6):
        return ''.join(secrets.choice(string.digits) for _ in range(length))

    @staticmethod
    def hash_otp(email, otp_code):
        message = f'{email}:{otp_code}'.encode('utf-8')
        secret = settings.SECRET_KEY.encode('utf-8')
        return hmac.new(secret, message, hashlib.sha256).hexdigest()

    @staticmethod
    def _is_otp_match(email, otp_input, otp_record):
        otp_hash = otp_record.get('otp_hash')
        if otp_hash:
            expected_hash = PasswordResetService.hash_otp(email, otp_input)
            return hmac.compare_digest(otp_hash, expected_hash)

        legacy_otp = otp_record.get('otp_code')
        return bool(legacy_otp and hmac.compare_digest(str(legacy_otp), str(otp_input)))

    @staticmethod
    def forgot_password(data):
        email = AuthService.normalize_email(
            data.get('email') if data else None,
            'Format email salah'
        )

        verified_email = supabase_admin.table('Users') \
            .select('users_id') \
            .eq('users_email', email) \
            .execute()

        if not verified_email.data:
            return {'message': 'Jika email terdaftar, kode OTP akan dikirim ke email tersebut.'}

        user_id = verified_email.data[0]['users_id']
        now = datetime.now(timezone.utc)
        last_24_hours = now - timedelta(days=1)

        recent_requests = supabase_admin.table('Reset_password') \
            .select('created_at', count='exact') \
            .eq('email_users', email) \
            .gt('created_at', last_24_hours.isoformat()) \
            .order('created_at', desc=True) \
            .execute()

        if recent_requests.data:
            last_time = datetime.fromisoformat(recent_requests.data[0]['created_at'])
            if now - last_time < timedelta(minutes=settings.OTP_REQUEST_COOLDOWN_MINUTES):
                raise ServiceError('Tunggu 2 menit sebelum meminta kode baru.', 429)

        if recent_requests.count >= settings.OTP_DAILY_REQUEST_LIMIT:
            raise ServiceError('Batas permintaan kode tercapai. Silakan coba lagi besok.', 429)

        otp_code = PasswordResetService.generate_otp()
        supabase_admin.table('Reset_password').insert({
            'id_users': user_id,
            'email_users': email,
            'otp_hash': PasswordResetService.hash_otp(email, otp_code),
            'failed_attempts': 0,
            'expired_at': (now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)).isoformat(),
            'created_at': now.isoformat(),
            'is_verified': False
        }).execute()

        email_svc = EmailService()
        email_svc.send_email(email, 'Kode OTP - Reset Password', f'Kode OTP anda adalah: {otp_code}')

        return {'message': 'Jika email terdaftar, kode OTP akan dikirim ke email tersebut.'}

    @staticmethod
    def verify_otp(data):
        email = AuthService.normalize_email(
            data.get('email') if data else None,
            'Format email salah'
        )
        otp_input = str(data.get('otp', '')).strip().replace(' ', '') if data else None

        if not otp_input:
            raise ServiceError('OTP harus diisi')

        # Pad leading zeros (frontend may send as number, losing leading 0)
        otp_input = otp_input.zfill(6)

        check = supabase_admin.table('Reset_password') \
            .select('id, otp_hash, otp_code, failed_attempts') \
            .eq('email_users', email) \
            .eq('is_verified', False) \
            .gt('expired_at', datetime.now(timezone.utc).isoformat()) \
            .order('created_at', desc=True) \
            .limit(1) \
            .execute()

        if not check.data:
            # Check if already verified (duplicate request)
            already_verified = supabase_admin.table('Reset_password') \
                .select('session_token') \
                .eq('email_users', email) \
                .eq('is_verified', True) \
                .gt('expired_at', datetime.now(timezone.utc).isoformat()) \
                .order('created_at', desc=True) \
                .limit(1) \
                .execute()

            if already_verified.data and already_verified.data[0].get('session_token'):
                return {
                    'message': 'OTP Valid',
                    'reset_token': already_verified.data[0]['session_token']
                }

            audit_log('otp_verify_failed', actor_id=email, status='failed', reason='not_found_or_expired')
            raise ServiceError('Kode salah atau kadaluarsa')

        otp_record = check.data[0]
        reset_id = otp_record['id']
        failed_attempts = otp_record.get('failed_attempts') or 0
        if failed_attempts >= settings.OTP_MAX_FAILED_ATTEMPTS:
            audit_log('otp_verify_failed', actor_id=email, target_id=reset_id, status='failed', reason='attempt_limit')
            raise ServiceError('Batas percobaan OTP tercapai. Silakan minta kode baru.', 429)

        if not PasswordResetService._is_otp_match(email, otp_input, otp_record):
            failed_attempts += 1
            supabase_admin.table('Reset_password').update({
                'failed_attempts': failed_attempts
            }).eq('id', reset_id).execute()

            audit_log(
                'otp_verify_failed',
                actor_id=email,
                target_id=reset_id,
                status='failed',
                failed_attempts=failed_attempts
            )
            if failed_attempts >= settings.OTP_MAX_FAILED_ATTEMPTS:
                raise ServiceError('Batas percobaan OTP tercapai. Silakan minta kode baru.', 429)

            raise ServiceError('Kode salah atau kadaluarsa')

        session_token = secrets.token_urlsafe(32)

        supabase_admin.table('Reset_password').update({
            'is_verified': True,
            'session_token': session_token,
            'failed_attempts': failed_attempts
        }).eq('id', reset_id).execute()

        return {
            'message': 'OTP Valid',
            'reset_token': session_token
        }

    @staticmethod
    def reset_password(data):
        reset_token = data.get('reset_token') if data else None
        new_password = data.get('new_password') if data else None
        confirm_password = data.get('confirm_password') if data else None

        if not reset_token:
            raise ServiceError('Reset token harus diisi')

        if not new_password or not confirm_password:
            raise ServiceError('Password baru dan konfirmasi harus diisi')

        if new_password != confirm_password:
            raise ServiceError('Password dan konfirmasi tidak cocok!')

        user_session = supabase_admin.table('Reset_password') \
            .select('id, email_users, id_users') \
            .eq('session_token', reset_token) \
            .eq('is_verified', True) \
            .gt('expired_at', datetime.now(timezone.utc).isoformat()) \
            .limit(1) \
            .execute()

        if not user_session.data:
            raise ServiceError('Sesi tidak valid atau sudah kadaluarsa', 401)

        AuthService.validate_password(new_password)

        email = user_session.data[0]['email_users']
        user_id = user_session.data[0]['id_users']

        try:
            create_admin_client().auth.admin.update_user_by_id(
                user_id,
                {
                    'password': new_password,
                    'email_confirm': True
                }
            )
        except Exception as e:
            logger.error(f'Failed to update Supabase Auth password for user {user_id}: {e}')
            raise ServiceError('Gagal memperbarui password di sistem pusat.', 500)

        supabase_admin.table('Reset_password') \
            .delete() \
            .eq('email_users', email) \
            .execute()

        return {'message': 'Password berhasil diganti!'}
