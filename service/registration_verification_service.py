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


class RegistrationVerificationService:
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
            expected_hash = RegistrationVerificationService.hash_otp(email, otp_input)
            return hmac.compare_digest(otp_hash, expected_hash)
        return False

    @staticmethod
    def send_registration_otp(data):
        """Step 1: Validate email + nama, store temporarily, send OTP."""
        from pydantic import ValidationError
        from schema.auth_schema import RegisterSchema

        if not data:
            raise ServiceError('Invalid input')

        try:
            validated = RegisterSchema(**data)
        except ValidationError as e:
            msg = e.errors()[0]['msg']
            if msg.startswith('Value error, '):
                msg = msg[len('Value error, '):]
            raise ServiceError(msg)

        email = AuthService.normalize_email(validated.email, 'Format email tidak valid')
        nama = validated.nama_lengkap

        if AuthService.is_duplicate('Users', 'users_email', email):
            raise ServiceError('Email sudah terdaftar. Silakan login atau gunakan email lain.', 409)

        now = datetime.now(timezone.utc)

        # Check cooldown
        recent = supabase_admin.table('Pending_registration') \
            .select('created_at', count='exact') \
            .eq('email', email) \
            .gt('created_at', (now - timedelta(days=1)).isoformat()) \
            .order('created_at', desc=True) \
            .execute()

        if recent.data:
            last_time = datetime.fromisoformat(recent.data[0]['created_at'])
            if now - last_time < timedelta(minutes=settings.OTP_REQUEST_COOLDOWN_MINUTES):
                raise ServiceError('Tunggu 2 menit sebelum meminta kode baru.', 429)

        if recent.count and recent.count >= settings.OTP_DAILY_REQUEST_LIMIT:
            raise ServiceError('Batas permintaan kode tercapai. Silakan coba lagi besok.', 429)

        # Delete old pending records for this email
        supabase_admin.table('Pending_registration') \
            .delete() \
            .eq('email', email) \
            .eq('is_verified', False) \
            .execute()

        otp_code = RegistrationVerificationService.generate_otp()

        supabase_admin.table('Pending_registration').insert({
            'email': email,
            'password_hash': '',
            'nama_lengkap': nama,
            'otp_hash': RegistrationVerificationService.hash_otp(email, otp_code),
            'failed_attempts': 0,
            'expired_at': (now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)).isoformat(),
            'created_at': now.isoformat(),
            'is_verified': False
        }).execute()

        email_svc = EmailService()
        email_svc.send_email(
            email,
            'Kode OTP - Verifikasi Email Registrasi',
            f'Kode OTP anda adalah: {otp_code}'
        )

        return {'message': 'Kode OTP telah dikirim ke email Anda.'}

    @staticmethod
    def verify_registration_otp(data):
        """Step 2: Verify OTP only, return session_token for completing registration."""
        if not data:
            raise ServiceError('Invalid input')

        email = AuthService.normalize_email(
            data.get('email'),
            'Format email salah'
        )
        otp_input = str(data.get('otp', '')).strip().replace(' ', '')

        if not otp_input:
            raise ServiceError('OTP harus diisi')

        otp_input = otp_input.zfill(6)

        # Find pending registration
        check = supabase_admin.table('Pending_registration') \
            .select('*') \
            .eq('email', email) \
            .eq('is_verified', False) \
            .gt('expired_at', datetime.now(timezone.utc).isoformat()) \
            .order('created_at', desc=True) \
            .limit(1) \
            .execute()

        if not check.data:
            raise ServiceError('Kode OTP salah atau sudah kedaluwarsa')

        record = check.data[0]
        record_id = record['id']
        failed_attempts = record.get('failed_attempts') or 0

        if failed_attempts >= settings.OTP_MAX_FAILED_ATTEMPTS:
            raise ServiceError('Batas percobaan OTP tercapai. Silakan daftar ulang.', 429)

        if not RegistrationVerificationService._is_otp_match(email, otp_input, record):
            failed_attempts += 1
            supabase_admin.table('Pending_registration').update({
                'failed_attempts': failed_attempts
            }).eq('id', record_id).execute()

            if failed_attempts >= settings.OTP_MAX_FAILED_ATTEMPTS:
                raise ServiceError('Batas percobaan OTP tercapai. Silakan daftar ulang.', 429)

            raise ServiceError('Kode OTP salah atau sudah kedaluwarsa')

        # OTP valid — generate session token and mark as verified
        session_token = secrets.token_urlsafe(32)

        supabase_admin.table('Pending_registration').update({
            'is_verified': True,
            'session_token': session_token
        }).eq('id', record_id).execute()

        return {
            'message': 'Email berhasil diverifikasi.',
            'session_token': session_token
        }

    @staticmethod
    def complete_registration(data):
        """Step 3: Use session_token to complete registration with password and profile data."""
        from pydantic import ValidationError
        from schema.auth_schema import RegisterCompleteSchema

        if not data:
            raise ServiceError('Invalid input')

        try:
            validated = RegisterCompleteSchema(**data)
        except ValidationError as e:
            msg = e.errors()[0]['msg']
            if msg.startswith('Value error, '):
                msg = msg[len('Value error, '):]
            raise ServiceError(msg)

        email = AuthService.normalize_email(validated.email, 'Format email tidak valid')
        password = validated.password
        session_token = validated.session_token

        AuthService.validate_password(password)

        if validated.tipe != 'anggota':
            raise ServiceError('Registrasi mandiri hanya untuk anggota', 403)

        # Find verified pending registration with matching session_token
        check = supabase_admin.table('Pending_registration') \
            .select('*') \
            .eq('email', email) \
            .eq('is_verified', True) \
            .eq('session_token', session_token) \
            .gt('expired_at', datetime.now(timezone.utc).isoformat()) \
            .limit(1) \
            .execute()

        if not check.data:
            raise ServiceError('Sesi registrasi tidak valid atau sudah kedaluwarsa. Silakan daftar ulang.')

        record = check.data[0]

        # Check email not taken (race condition guard)
        if AuthService.is_duplicate('Users', 'users_email', email):
            supabase_admin.table('Pending_registration').delete().eq('id', record['id']).execute()
            raise ServiceError('Email sudah terdaftar. Silakan login atau gunakan email lain.', 409)

        # Create actual account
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
                'no_kartu': validated.nomor_kartu or '',
                'username_anggota': email,
                'nama': record['nama_lengkap'],
                'id_hak_akses': AuthService.ROLE_ANGGOTA,
                'desa_anggota': validated.desa_anggota or '',
                'kelompok_pos': validated.kelompok_pos or '',
                'tgl_bergabung': validated.tanggal_bergabung,
                'created_at': created_at
            }).execute()
        except Exception:
            try:
                create_admin_client().auth.admin.delete_user(user_id)
            except Exception as cleanup_err:
                logger.error(
                    f'Failed to cleanup auth user {user_id} after registration failure: {cleanup_err}'
                )
            raise

        # Auto-match: migrasi data dari Anggota_non_registrasi jika cocok (nama + no_kartu)
        try:
            nama = record['nama_lengkap']
            no_kartu = validated.nomor_kartu or ''
            match_query = supabase_admin.table('Anggota_non_registrasi') \
                .select('id') \
                .ilike('nama', nama)

            if no_kartu:
                match_query = match_query.eq('no_kartu', no_kartu)

            match_result = match_query.limit(1).execute()

            if match_result.data:
                non_reg_id = match_result.data[0]['id']
                # Pindahkan pembelian: id_anggota_manual → id_anggota_L
                supabase_admin.table('Pembelian').update({
                    'id_anggota_L': user_id,
                    'id_anggota_manual': None
                }).eq('id_anggota_manual', non_reg_id).execute()
                # Hapus record non-registrasi
                supabase_admin.table('Anggota_non_registrasi').delete().eq('id', non_reg_id).execute()
                logger.info(f'Auto-migrated non-reg anggota {non_reg_id} to user {user_id}')
        except Exception as migration_err:
            # Tidak gagalkan registrasi jika migrasi gagal
            logger.warning(f'Auto-migration failed for user {user_id}: {migration_err}')

        # Cleanup pending registration
        supabase_admin.table('Pending_registration').delete().eq('email', email).execute()

        return {
            'message': 'Registrasi berhasil.',
            'user': {
                'id': user_id,
                'email': email,
                'role_id': AuthService.ROLE_ANGGOTA
            }
        }
