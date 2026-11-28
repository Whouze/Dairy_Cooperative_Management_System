import re
from datetime import datetime, timezone

from config.supabase_client import create_admin_client, supabase_admin
from service.auth_service import AuthService
from service.service_error import ServiceError


class AdminRegisterService:
    ROLE_ADMIN = 0
    ROLE_ANGGOTA = 1
    ROLE_PENGURUS = 2

    @staticmethod
    def _is_duplicate(table, column, value):
        response = supabase_admin.table(table) \
            .select(column) \
            .eq(column, value) \
            .limit(1) \
            .execute()
        return len(response.data or []) > 0

    @staticmethod
    def _required_string(data, field):
        value = (data.get(field) or '').strip()
        if not value:
            raise ServiceError(f'{field} wajib diisi')
        return value

    @staticmethod
    def _validate_no_digits(value, field_name):
        if re.search(r'\d', value):
            raise ServiceError(f'{field_name} tidak boleh mengandung angka')
        return value

    @staticmethod
    def register_user(data):
        if not data:
            raise ServiceError('Invalid input')

        email = AuthService.normalize_email(data.get('email'), 'Format email tidak valid')
        password = (data.get('password') or '').strip()
        nama = (data.get('nama') or data.get('nama_lengkap') or '').strip()
        role_id = data.get('role_id')
        id_hak_akses = data.get('id_hak_akses')

        if not all([email, password, nama, role_id is not None, id_hak_akses is not None]):
            raise ServiceError('Field email, password, nama, role_id, id_hak_akses wajib diisi')

        AdminRegisterService._validate_no_digits(nama, 'Nama')

        if role_id not in (AdminRegisterService.ROLE_ANGGOTA, AdminRegisterService.ROLE_PENGURUS):
            raise ServiceError('role_id harus 1 (Anggota) atau 2 (Pengurus)')

        AuthService.validate_password(password)

        if AdminRegisterService._is_duplicate('Users', 'users_email', email):
            raise ServiceError(f"Email '{email}' sudah terdaftar", 409)

        anggota_payload = None
        pengurus_payload = None

        if role_id == AdminRegisterService.ROLE_ANGGOTA:
            no_kartu = AdminRegisterService._required_string(data, 'no_kartu')
            username_anggota = email
            desa_anggota = AdminRegisterService._required_string(data, 'desa_anggota')
            AdminRegisterService._validate_no_digits(desa_anggota, 'Nama desa')
            kelompok_pos = AdminRegisterService._required_string(data, 'kelompok_pos')
            tgl_bergabung = data.get('tgl_bergabung') or data.get('tanggal_bergabung')

            if not tgl_bergabung:
                raise ServiceError('tgl_bergabung wajib diisi')

            if AdminRegisterService._is_duplicate('Anggota', 'no_kartu', no_kartu):
                raise ServiceError(f"No kartu '{no_kartu}' sudah dipakai", 409)

            if AdminRegisterService._is_duplicate('Anggota', 'username_anggota', username_anggota):
                raise ServiceError(f"Username '{username_anggota}' sudah dipakai", 409)

            anggota_payload = {
                'no_kartu': no_kartu,
                'username_anggota': username_anggota,
                'nama': nama,
                'desa_anggota': desa_anggota,
                'kelompok_pos': kelompok_pos,
                'tgl_bergabung': tgl_bergabung,
                'id_hak_akses': id_hak_akses
            }
        else:
            username_pengurus = email

            if AdminRegisterService._is_duplicate('Pengurus', 'username_pengurus', username_pengurus):
                raise ServiceError(f"Username '{username_pengurus}' sudah dipakai", 409)

            pengurus_payload = {
                'username_pengurus': username_pengurus,
                'nama': nama,
                'id_hak_akses': id_hak_akses
            }

        try:
            auth_admin = create_admin_client()
            auth_response = auth_admin.auth.admin.create_user({
                'email': email,
                'password': password,
                'email_confirm': True
            })
            new_uuid = auth_response.user.id
        except Exception as e:
            raise ServiceError(f'Gagal buat user Auth: {str(e)}', 500)

        created_at = datetime.now(timezone.utc).isoformat()

        try:
            supabase_admin.table('Users').insert({
                'users_id': new_uuid,
                'users_email': email,
                'users_roles_id': role_id,
                'created_at': created_at
            }).execute()

            if role_id == AdminRegisterService.ROLE_ANGGOTA:
                anggota_payload['id_anggota'] = new_uuid
                anggota_payload['created_at'] = created_at
                supabase_admin.table('Anggota').insert(anggota_payload).execute()
                role_name = 'Anggota'
            else:
                pengurus_payload['id_pengurus'] = new_uuid
                pengurus_payload['created_at'] = created_at
                supabase_admin.table('Pengurus').insert(pengurus_payload).execute()
                role_name = 'Pengurus'
        except Exception as e:
            try:
                create_admin_client().auth.admin.delete_user(new_uuid)
            except Exception:
                pass
            raise ServiceError(f'Gagal insert data: {str(e)}', 500)

        # Migrasi dari Anggota_non_registrasi jika ada
        id_non_reg = data.get('id_anggota_non_reg')
        if id_non_reg and role_id == AdminRegisterService.ROLE_ANGGOTA:
            try:
                # Update semua Pembelian yang referensi ke anggota non-reg
                supabase_admin.table('Pembelian').update({
                    'id_anggota_L': new_uuid,
                    'id_anggota_manual': None
                }).eq('id_anggota_manual', id_non_reg).execute()

                # Hapus record dari tabel Anggota_non_registrasi
                supabase_admin.table('Anggota_non_registrasi') \
                    .delete().eq('id', id_non_reg).execute()
            except Exception as mig_err:
                from utils.logger import logger
                logger.error(f'Migrasi anggota non-reg {id_non_reg} gagal: {mig_err}')

        return {
            'message': 'Registrasi berhasil',
            'uuid': new_uuid,
            'role': role_name
        }
