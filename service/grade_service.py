from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from config.supabase_client import supabase_admin
from service.service_error import ServiceError


class GradeService:
    ALLOWED_FIELDS = {'nama_grade', 'harga_per_liter', 'deskripsi'}

    @staticmethod
    def _normalize_price(value):
        if value is None:
            raise ServiceError('harga_per_liter wajib diisi')

        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ServiceError('harga_per_liter wajib diisi')
            try:
                value = float(value)
            except ValueError:
                raise ServiceError('harga_per_liter harus angka positif')

        if not isinstance(value, (int, float)) or value <= 0:
            raise ServiceError('harga_per_liter harus angka positif')

        return value

    @staticmethod
    def _normalize_grade_payload(data, require_all_fields=False):
        if not data:
            raise ServiceError('Invalid input')

        payload = {key: value for key, value in data.items() if key in GradeService.ALLOWED_FIELDS}
        if not payload:
            raise ServiceError('Tidak ada field valid untuk diupdate')

        if require_all_fields or 'nama_grade' in payload:
            nama_grade = (payload.get('nama_grade') or '').strip()
            if not nama_grade:
                raise ServiceError('nama_grade wajib diisi')
            payload['nama_grade'] = nama_grade

        if require_all_fields or 'harga_per_liter' in payload:
            payload['harga_per_liter'] = GradeService._normalize_price(payload.get('harga_per_liter'))

        if 'deskripsi' in payload:
            payload['deskripsi'] = (payload.get('deskripsi') or '').strip() or None

        return payload

    @staticmethod
    def get_all():
        response = supabase_admin.table('Grade') \
            .select('id_grade, nama_grade, harga_per_liter, deskripsi') \
            .order('id_grade') \
            .execute()
        return response.data or []

    @staticmethod
    def get_by_id(id_grade):
        response = supabase_admin.table('Grade') \
            .select('id_grade, nama_grade, harga_per_liter, deskripsi') \
            .eq('id_grade', id_grade) \
            .limit(1) \
            .execute()

        if not response.data:
            raise ServiceError('Grade tidak ditemukan', 404)

        return response.data[0]

    @staticmethod
    def create(data):
        payload = GradeService._normalize_grade_payload(data, require_all_fields=True)
        nama_grade = payload['nama_grade']

        # Cek duplikat nama
        existing = supabase_admin.table('Grade') \
            .select('id_grade') \
            .eq('nama_grade', nama_grade) \
            .limit(1) \
            .execute()

        if existing.data:
            raise ServiceError(f"Grade '{nama_grade}' sudah ada", 409)

        response = supabase_admin.table('Grade').insert(payload).execute()

        return {'message': 'Grade berhasil dibuat', 'data': response.data[0]}

    @staticmethod
    def update(id_grade, data):
        # Pastikan grade ada
        GradeService.get_by_id(id_grade)
        update_data = GradeService._normalize_grade_payload(data)

        if 'nama_grade' in update_data:
            nama_grade = update_data['nama_grade']
            existing = supabase_admin.table('Grade') \
                .select('id_grade') \
                .eq('nama_grade', nama_grade) \
                .neq('id_grade', id_grade) \
                .limit(1) \
                .execute()
            if existing.data:
                raise ServiceError(f"Grade '{nama_grade}' sudah ada", 409)
            update_data['nama_grade'] = nama_grade

        response = supabase_admin.table('Grade') \
            .update(update_data) \
            .eq('id_grade', id_grade) \
            .execute()

        return {'message': 'Grade berhasil diupdate', 'data': response.data[0]}

    @staticmethod
    def delete(id_grade):
        # Pastikan grade ada
        GradeService.get_by_id(id_grade)

        # Cek apakah grade masih dipakai di Pembelian
        used = supabase_admin.table('Pembelian') \
            .select('id_pembelian') \
            .eq('id_grade', id_grade) \
            .limit(1) \
            .execute()

        if used.data:
            raise ServiceError('Grade tidak bisa dihapus karena masih dipakai di data pembelian', 409)

        supabase_admin.table('Grade') \
            .delete() \
            .eq('id_grade', id_grade) \
            .execute()

        return {'message': 'Grade berhasil dihapus'}

    @staticmethod
    def chart_grade_bulan_ini():
        now = datetime.now(timezone.utc)
        bulan_mulai = now.replace(day=1).date().isoformat()
        if now.month == 12:
            bulan_selesai = now.replace(year=now.year + 1, month=1, day=1).date().isoformat()
        else:
            bulan_selesai = now.replace(month=now.month + 1, day=1).date().isoformat()

        def fetch_grades():
            return supabase_admin.table('Grade').select('id_grade, nama_grade').execute()

        def fetch_pembelian():
            return supabase_admin.table('Pembelian') \
                .select('id_grade, jumlah_susu') \
                .gte('tanggal_pembelian', bulan_mulai) \
                .lt('tanggal_pembelian', bulan_selesai) \
                .execute()

        with ThreadPoolExecutor(max_workers=2) as executor:
            grades_future = executor.submit(fetch_grades)
            pembelian_future = executor.submit(fetch_pembelian)
            grades_res = grades_future.result()
            response = pembelian_future.result()

        grades_map = {g['id_grade']: g['nama_grade'] for g in (grades_res.data or [])}

        # Aggregate manual per grade
        aggregated = {}
        for row in (response.data or []):
            id_grade = row['id_grade']
            nama = grades_map.get(id_grade, f'Grade {id_grade}')
            jumlah = row.get('jumlah_susu') or 0

            if id_grade not in aggregated:
                aggregated[id_grade] = {
                    'id_grade': id_grade,
                    'nama_grade': nama,
                    'total_jumlah_susu': 0,
                    'total_transaksi': 0,
                }

            aggregated[id_grade]['total_jumlah_susu'] += jumlah
            aggregated[id_grade]['total_transaksi'] += 1

        result = sorted(aggregated.values(), key=lambda x: x['total_jumlah_susu'], reverse=True)

        return {
            'bulan': now.strftime('%B %Y'),
            'data': result
        }
