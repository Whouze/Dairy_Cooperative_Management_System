import re
from config.supabase_client import supabase_admin
from service.service_error import ServiceError

class ProfileService:
    @staticmethod
    def get_profile_response(users_id, users_email, role, profile):
        hak_akses = profile.get('Hak_akses', {})

        if role == 'anggota':
            return {
                'users_id': users_id,
                'users_email': users_email,
                'nama': profile.get('nama'),
                'no_kartu': profile.get('no_kartu'),
                'desa_anggota': profile.get('desa_anggota'),
                'kelompok_pos': profile.get('kelompok_pos'),
                'tgl_bergabung': profile.get('tgl_bergabung'),
                'nama_peran': hak_akses.get('nama_peran')
            }

        if role in {'pengurus', 'admin'}:
            return {
                'users_id': users_id,
                'users_email': users_email,
                'nama': profile.get('nama'),
                'nama_peran': hak_akses.get('nama_peran')
            }

        raise ValueError('Unknown role')

    @staticmethod
    def update_profile(users_id, role, data):
        if not data:
            raise ServiceError('Invalid input')

        if role == 'anggota':
            allowed_fields = {'no_kartu', 'nama', 'desa_anggota', 'kelompok_pos'}
            update_data = {k: v for k, v in data.items() if k in allowed_fields}

            if not update_data:
                raise ServiceError('No valid fields provided for update')

            if 'nama' in update_data and re.search(r'\d', update_data['nama']):
                raise ServiceError('Nama tidak boleh mengandung angka')
            if 'desa_anggota' in update_data and re.search(r'\d', update_data['desa_anggota']):
                raise ServiceError('Nama desa tidak boleh mengandung angka')

            try:
                supabase_admin.table('Anggota') \
                    .update(update_data) \
                    .eq('id_anggota', users_id) \
                    .execute()
            except Exception as e:
                raise ServiceError(f'Gagal update data: {str(e)}', 500)

            return True, None

        if role in {'pengurus', 'admin'}:
            allowed_fields = {'nama'}
            update_data = {k: v for k, v in data.items() if k in allowed_fields}

            if not update_data:
                raise ServiceError('No valid fields provided for update')

            if 'nama' in update_data and re.search(r'\d', update_data['nama']):
                raise ServiceError('Nama tidak boleh mengandung angka')

            try:
                supabase_admin.table('Pengurus') \
                    .update(update_data) \
                    .eq('id_pengurus', users_id) \
                    .execute()
            except Exception as e:
                raise ServiceError(f'Gagal update data: {str(e)}', 500)

            return True, None

        raise ServiceError('Unknown role')
