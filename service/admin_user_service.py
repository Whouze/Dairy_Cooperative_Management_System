import re
from concurrent.futures import ThreadPoolExecutor
from config.supabase_client import create_admin_client, supabase_admin
from service.auth_service import AuthService
from service.service_error import ServiceError


class AdminUserService:
    ROLE_ANGGOTA = 1
    ROLE_PENGURUS = 2
    SYSTEM_EMAIL = 'system@otomasi.so'

    @staticmethod
    def get_all_users():
        users = supabase_admin.table('Users') \
            .select('users_id, users_email, users_roles_id, created_at') \
            .in_('users_roles_id', [AdminUserService.ROLE_ANGGOTA, AdminUserService.ROLE_PENGURUS]) \
            .order('created_at', desc=True) \
            .execute()

        if not users.data:
            return []

        anggota_ids = [u['users_id'] for u in users.data if u['users_roles_id'] == AdminUserService.ROLE_ANGGOTA]
        pengurus_ids = [u['users_id'] for u in users.data if u['users_roles_id'] == AdminUserService.ROLE_PENGURUS]

        def fetch_anggota():
            if not anggota_ids:
                return {}
            res = supabase_admin.table('Anggota') \
                .select('id_anggota, nama, no_kartu, username_anggota, desa_anggota, kelompok_pos, tgl_bergabung') \
                .in_('id_anggota', anggota_ids) \
                .execute()
            return {a['id_anggota']: {k: v for k, v in a.items() if k != 'id_anggota'} for a in (res.data or [])}

        def fetch_pengurus():
            if not pengurus_ids:
                return {}
            res = supabase_admin.table('Pengurus') \
                .select('id_pengurus, nama, username_pengurus') \
                .in_('id_pengurus', pengurus_ids) \
                .execute()
            return {p['id_pengurus']: {k: v for k, v in p.items() if k != 'id_pengurus'} for p in (res.data or [])}

        with ThreadPoolExecutor(max_workers=2) as executor:
            anggota_future = executor.submit(fetch_anggota)
            pengurus_future = executor.submit(fetch_pengurus)
            anggota_map = anggota_future.result()
            pengurus_map = pengurus_future.result()

        result = []
        for user in users.data:
            user_id = user['users_id']
            role_id = user['users_roles_id']
            is_anggota = role_id == AdminUserService.ROLE_ANGGOTA
            profile = anggota_map.get(user_id) if is_anggota else pengurus_map.get(user_id)

            result.append({
                **user,
                'role': 'Anggota' if is_anggota else 'Pengurus',
                'profile': profile,
                'is_system': user.get('users_email') == AdminUserService.SYSTEM_EMAIL
            })

        return result

    @staticmethod
    def get_user_detail(user_id):
        user = supabase_admin.table('Users') \
            .select('users_id, users_email, users_roles_id, created_at') \
            .eq('users_id', user_id) \
            .limit(1) \
            .execute()

        if not user.data:
            raise ServiceError('User tidak ditemukan', 404)

        user_data = user.data[0]
        role_id = user_data['users_roles_id']

        if role_id == AdminUserService.ROLE_ANGGOTA:
            profile = supabase_admin.table('Anggota') \
                .select('nama, no_kartu, username_anggota, desa_anggota, kelompok_pos, tgl_bergabung, id_hak_akses') \
                .eq('id_anggota', user_id) \
                .limit(1) \
                .execute()
        elif role_id == AdminUserService.ROLE_PENGURUS:
            profile = supabase_admin.table('Pengurus') \
                .select('nama, username_pengurus, id_hak_akses') \
                .eq('id_pengurus', user_id) \
                .limit(1) \
                .execute()
        else:
            raise ServiceError('Role tidak dikenali', 400)

        return {
            **user_data,
            'role': 'Anggota' if role_id == AdminUserService.ROLE_ANGGOTA else 'Pengurus',
            'profile': profile.data[0] if profile.data else None
        }

    @staticmethod
    def _is_system_user(user_id):
        check = supabase_admin.table('Users') \
            .select('users_email') \
            .eq('users_id', user_id) \
            .limit(1) \
            .execute()
        return check.data and check.data[0].get('users_email') == AdminUserService.SYSTEM_EMAIL

    @staticmethod
    def update_user(user_id, data):
        if not data:
            raise ServiceError('Invalid input')

        if AdminUserService._is_system_user(user_id):
            raise ServiceError('User sistem tidak bisa diedit', 403)

        user = supabase_admin.table('Users') \
            .select('users_id, users_roles_id') \
            .eq('users_id', user_id) \
            .limit(1) \
            .execute()

        if not user.data:
            raise ServiceError('User tidak ditemukan', 404)

        role_id = user.data[0]['users_roles_id']

        new_email = (data.get('email') or '').strip().lower()
        if new_email:
            new_email = AuthService.normalize_email(new_email, 'Format email tidak valid')

            existing = supabase_admin.table('Users') \
                .select('users_id') \
                .eq('users_email', new_email) \
                .neq('users_id', user_id) \
                .limit(1) \
                .execute()

            if existing.data:
                raise ServiceError(f"Email '{new_email}' sudah dipakai user lain", 409)

            try:
                create_admin_client().auth.admin.update_user_by_id(
                    user_id,
                    {
                        'email': new_email,
                        'email_confirm': True
                    }
                )
            except Exception as e:
                raise ServiceError(f'Gagal update email Auth: {str(e)}', 500)

            supabase_admin.table('Users') \
                .update({'users_email': new_email}) \
                .eq('users_id', user_id) \
                .execute()

            if role_id == AdminUserService.ROLE_ANGGOTA:
                supabase_admin.table('Anggota') \
                    .update({'username_anggota': new_email}) \
                    .eq('id_anggota', user_id) \
                    .execute()
            elif role_id == AdminUserService.ROLE_PENGURUS:
                supabase_admin.table('Pengurus') \
                    .update({'username_pengurus': new_email}) \
                    .eq('id_pengurus', user_id) \
                    .execute()

        new_password = (data.get('password') or '').strip()
        if new_password:
            AuthService.validate_password(new_password)
            try:
                create_admin_client().auth.admin.update_user_by_id(user_id, {'password': new_password})
            except Exception as e:
                raise ServiceError(f'Gagal update password: {str(e)}', 500)

        if role_id == AdminUserService.ROLE_ANGGOTA:
            AdminUserService._update_anggota(user_id, data)
        elif role_id == AdminUserService.ROLE_PENGURUS:
            AdminUserService._update_pengurus(user_id, data)
        else:
            raise ServiceError('Role tidak dikenali', 400)

        return {'message': 'Update berhasil'}

    @staticmethod
    def _update_anggota(user_id, data):
        anggota_patch = {}

        if 'nama' in data:
            nama = (data['nama'] or '').strip()
            if re.search(r'\d', nama):
                raise ServiceError('Nama tidak boleh mengandung angka')
            anggota_patch['nama'] = nama

        if 'no_kartu' in data:
            no_kartu = (data['no_kartu'] or '').strip()
            existing = supabase_admin.table('Anggota') \
                .select('id_anggota') \
                .eq('no_kartu', no_kartu) \
                .neq('id_anggota', user_id) \
                .limit(1) \
                .execute()

            if existing.data:
                raise ServiceError(f"No kartu '{no_kartu}' sudah dipakai", 409)

            anggota_patch['no_kartu'] = no_kartu

        if 'desa_anggota' in data:
            desa = (data['desa_anggota'] or '').strip()
            if re.search(r'\d', desa):
                raise ServiceError('Nama desa tidak boleh mengandung angka')
            anggota_patch['desa_anggota'] = desa

        if 'kelompok_pos' in data:
            anggota_patch['kelompok_pos'] = (data['kelompok_pos'] or '').strip()

        if 'tgl_bergabung' in data:
            anggota_patch['tgl_bergabung'] = data['tgl_bergabung']

        if 'id_hak_akses' in data:
            anggota_patch['id_hak_akses'] = data['id_hak_akses']

        if anggota_patch:
            supabase_admin.table('Anggota') \
                .update(anggota_patch) \
                .eq('id_anggota', user_id) \
                .execute()

    @staticmethod
    def _update_pengurus(user_id, data):
        pengurus_patch = {}

        if 'nama' in data:
            nama = (data['nama'] or '').strip()
            if re.search(r'\d', nama):
                raise ServiceError('Nama tidak boleh mengandung angka')
            pengurus_patch['nama'] = nama

        if 'id_hak_akses' in data:
            pengurus_patch['id_hak_akses'] = data['id_hak_akses']

        if pengurus_patch:
            supabase_admin.table('Pengurus') \
                .update(pengurus_patch) \
                .eq('id_pengurus', user_id) \
                .execute()

    @staticmethod
    def delete_user(user_id):
        if AdminUserService._is_system_user(user_id):
            raise ServiceError('User sistem tidak bisa dihapus', 403)

        user = supabase_admin.table('Users') \
            .select('users_id, users_roles_id') \
            .eq('users_id', user_id) \
            .limit(1) \
            .execute()

        if not user.data:
            raise ServiceError('User tidak ditemukan', 404)

        role_id = user.data[0]['users_roles_id']

        try:
            if role_id == AdminUserService.ROLE_ANGGOTA:
                supabase_admin.table('Anggota') \
                    .delete() \
                    .eq('id_anggota', user_id) \
                    .execute()
            elif role_id == AdminUserService.ROLE_PENGURUS:
                supabase_admin.table('Pengurus') \
                    .delete() \
                    .eq('id_pengurus', user_id) \
                    .execute()

            supabase_admin.table('Users') \
                .delete() \
                .eq('users_id', user_id) \
                .execute()

            create_admin_client().auth.admin.delete_user(user_id)
        except Exception as e:
            raise ServiceError(f'Gagal hapus user: {str(e)}', 500)

        return {'message': 'User berhasil dihapus'}
