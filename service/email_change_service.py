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
from utils.logger import logger


class EmailChangeService:
    @staticmethod
    def generate_otp(length=6):
        return ''.join(secrets.choice(string.digits) for _ in range(length))

    @staticmethod
    def hash_otp(email, otp_code):
        message = f'{email}:{otp_code}'.encode('utf-8')
        secret = settings.SECRET_KEY.encode('utf-8')
        return hmac.new(secret, message, hashlib.sha256).hexdigest()

    @staticmethod
    def request_email_change(users_id, current_email, data):
        if not data:
            raise ServiceError('Invalid input')

        new_email = AuthService.normalize_email(
            data.get('new_email'),
            'Format email baru tidak valid'
        )

        if new_email == current_email:
            raise ServiceError('Email baru sama dengan email saat ini')

        # Check duplicate
        dup = supabase_admin.table('Users') \
            .select('users_email') \
            .eq('users_email', new_email) \
            .neq('users_id', users_id) \
            .limit(1) \
            .execute()

        if dup.data:
            raise ServiceError('Email sudah dipakai oleh akun lain', 409)

        now = datetime.now(timezone.utc)

        # Cooldown check
        recent = supabase_admin.table('Pending_email_change') \
            .select('created_at') \
            .eq('users_id', users_id) \
            .order('created_at', desc=True) \
            .limit(1) \
            .execute()

        if recent.data:
            last_time = datetime.fromisoformat(recent.data[0]['created_at'])
            if now - last_time < timedelta(minutes=settings.OTP_REQUEST_COOLDOWN_MINUTES):
                raise ServiceError('Tunggu 2 menit sebelum meminta kode baru.', 429)

        # Delete old pending requests
        supabase_admin.table('Pending_email_change') \
            .delete() \
            .eq('users_id', users_id) \
            .execute()

        otp_code = EmailChangeService.generate_otp()

        supabase_admin.table('Pending_email_change').insert({
            'users_id': users_id,
            'current_email': current_email,
            'new_email': new_email,
            'otp_hash': EmailChangeService.hash_otp(new_email, otp_code),
            'failed_attempts': 0,
            'expired_at': (now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)).isoformat(),
            'created_at': now.isoformat()
        }).execute()

        email_svc = EmailService()
        email_svc.send_email(
            new_email,
            'Kode OTP - Verifikasi Email Baru',
            f'Kode OTP untuk verifikasi email baru Anda adalah: {otp_code}'
        )

        return {'message': 'Kode OTP telah dikirim ke email baru Anda.'}

    @staticmethod
    def verify_email_change(users_id, role, data):
        if not data:
            raise ServiceError('Invalid input')

        otp_input = str(data.get('otp', '')).strip().replace(' ', '')
        password = data.get('password')

        if not otp_input:
            raise ServiceError('OTP harus diisi')
        if not password:
            raise ServiceError('Password harus diisi')

        otp_input = otp_input.zfill(6)

        # Find pending email change
        check = supabase_admin.table('Pending_email_change') \
            .select('*') \
            .eq('users_id', users_id) \
            .gt('expired_at', datetime.now(timezone.utc).isoformat()) \
            .order('created_at', desc=True) \
            .limit(1) \
            .execute()

        if not check.data:
            raise ServiceError('Kode OTP salah atau sudah kedaluwarsa')

        record = check.data[0]
        record_id = record['id']
        new_email = record['new_email']
        current_email = record['current_email']
        failed_attempts = record.get('failed_attempts') or 0

        if failed_attempts >= settings.OTP_MAX_FAILED_ATTEMPTS:
            raise ServiceError('Batas percobaan OTP tercapai. Silakan minta kode baru.', 429)

        # Verify OTP
        expected_hash = EmailChangeService.hash_otp(new_email, otp_input)
        if not hmac.compare_digest(record['otp_hash'], expected_hash):
            failed_attempts += 1
            supabase_admin.table('Pending_email_change').update({
                'failed_attempts': failed_attempts
            }).eq('id', record_id).execute()

            if failed_attempts >= settings.OTP_MAX_FAILED_ATTEMPTS:
                raise ServiceError('Batas percobaan OTP tercapai. Silakan minta kode baru.', 429)
            raise ServiceError('Kode OTP salah atau sudah kedaluwarsa')

        # Verify password by attempting login
        try:
            from config.supabase_client import create_anon_client
            supabase_auth = create_anon_client()
            supabase_auth.auth.sign_in_with_password({
                'email': current_email,
                'password': password
            })
        except Exception:
            raise ServiceError('Password salah', 401)

        # Re-check duplicate (race condition guard)
        dup = supabase_admin.table('Users') \
            .select('users_email') \
            .eq('users_email', new_email) \
            .neq('users_id', users_id) \
            .limit(1) \
            .execute()

        if dup.data:
            supabase_admin.table('Pending_email_change').delete().eq('id', record_id).execute()
            raise ServiceError('Email sudah dipakai oleh akun lain', 409)

        # Update email in auth
        try:
            auth_response = create_admin_client().auth.admin.update_user_by_id(
                users_id,
                {"email": new_email, "email_confirm": True}
            )
            if not auth_response.user:
                raise ServiceError('Gagal update email di auth', 500)
        except ServiceError:
            raise
        except Exception as e:
            logger.error(f'Failed to update auth email for {users_id}: {e}')
            raise ServiceError('Gagal update email', 500)

        # Update email in Users table
        supabase_admin.table('Users') \
            .update({'users_email': new_email}) \
            .eq('users_id', users_id) \
            .execute()

        # Update username in role table
        if role == 'anggota':
            supabase_admin.table('Anggota') \
                .update({'username_anggota': new_email}) \
                .eq('id_anggota', users_id) \
                .execute()
        elif role in {'pengurus', 'admin'}:
            supabase_admin.table('Pengurus') \
                .update({'username_pengurus': new_email}) \
                .eq('id_pengurus', users_id) \
                .execute()

        # Cleanup
        supabase_admin.table('Pending_email_change').delete().eq('users_id', users_id).execute()

        return {'message': 'Email berhasil diubah.', 'new_email': new_email}
