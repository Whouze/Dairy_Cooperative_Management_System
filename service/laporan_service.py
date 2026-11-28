from flask import jsonify, g
from config.supabase_client import supabase_service
from config.settings import settings
from datetime import datetime, timezone
import os
import re
from dateutil.relativedelta import relativedelta
from dateutil.parser import isoparse
from jobs.export import Export_Job
from utils.logger import logger


class LaporanService:
    @staticmethod
    def _server_error(error, context):
        logger.exception(context, exc_info=error)
        return jsonify({'error': 'Terjadi kesalahan pada server. Silakan coba lagi nanti.'}), 500

    @staticmethod
    def _merge_relations(pembelian_list):
        """Fetch and merge Anggota, Grade, Potongan into pembelian records."""
        if not pembelian_list:
            return pembelian_list

        anggota_ids = list({p['id_anggota_L'] for p in pembelian_list if p.get('id_anggota_L')})
        grade_ids = list({p['id_grade'] for p in pembelian_list if p.get('id_grade')})
        pembelian_ids = [p['id_pembelian'] for p in pembelian_list]

        anggota_map = {}
        if anggota_ids:
            anggota_res = supabase_service.table("Anggota") \
                .select("id_anggota, no_kartu, nama, kelompok_pos, desa_anggota") \
                .in_("id_anggota", anggota_ids) \
                .execute()
            anggota_map = {a['id_anggota']: a for a in (anggota_res.data or [])}

        grade_map = {}
        if grade_ids:
            grade_res = supabase_service.table("Grade") \
                .select("id_grade, nama_grade, harga_per_liter") \
                .in_("id_grade", grade_ids) \
                .execute()
            grade_map = {gr['id_grade']: gr for gr in (grade_res.data or [])}

        potongan_map = {}
        if pembelian_ids:
            potongan_res = supabase_service.table("Potongan") \
                .select("id_pembelian, simpan_pinjam, kredit_sapi, waserda, transportasi") \
                .in_("id_pembelian", pembelian_ids) \
                .execute()
            for pot in (potongan_res.data or []):
                potongan_map[pot['id_pembelian']] = pot

        for p in pembelian_list:
            p['Anggota'] = anggota_map.get(p.get('id_anggota_L'))
            p['Grade'] = grade_map.get(p.get('id_grade'))
            p['Potongan'] = potongan_map.get(p.get('id_pembelian'))

        return pembelian_list

    @staticmethod
    def _fetch_pembelian_with_relations(start_date, end_date, id_anggota=None):
        """Fetch pembelian data by date range with relations merged in."""
        query = supabase_service.table("Pembelian") \
            .select("id_pembelian, id_anggota_L, id_grade, jumlah_susu, harga_satuan_saat_ini, total_harga_kotor, total_potongan, total_bayar, tanggal_pembelian, status") \
            .gte("tanggal_pembelian", start_date) \
            .lte("tanggal_pembelian", end_date)

        if id_anggota:
            query = query.eq('id_anggota_L', id_anggota)

        pembelian_list = (query.execute()).data or []
        return LaporanService._merge_relations(pembelian_list)

    @staticmethod
    def _fetch_pembelian_by_ids(pembelian_ids):
        """Fetch pembelian data by IDs with relations merged in."""
        if not pembelian_ids:
            return []

        pembelian_res = supabase_service.table("Pembelian") \
            .select("id_pembelian, id_anggota_L, id_grade, jumlah_susu, harga_satuan_saat_ini, total_harga_kotor, total_potongan, total_bayar, tanggal_pembelian, status") \
            .in_("id_pembelian", pembelian_ids) \
            .execute()
        pembelian_list = pembelian_res.data or []
        return LaporanService._merge_relations(pembelian_list)

    @staticmethod
    def safe(text):
        """
        Make a string safe for use in a filename (Windows-friendly).
        """
        s = str(text or "").strip()
        s = re.sub(r"\s+", "-", s)
        # Windows invalid filename chars: <>:"/\\|?*
        s = re.sub(r"[<>:\"/\\\\|?*]+", "-", s)
        s = re.sub(r"-{2,}", "-", s)
        # Windows also dislikes trailing spaces/dots
        return s.strip(" .-")

    @staticmethod
    def fmt(date):
        try:
            # Robust ISO parsing (handles 'Z', offsets, date-only, etc.)
            return isoparse(str(date)).strftime("%d-%m-%Y")
        except Exception:
            s = str(date or "")
            # Last-resort: keep only the date part, and avoid '/' in filenames
            s = s.split("T")[0] if "T" in s else s[:10]
            return s.replace("/", "-")

    @staticmethod
    def _build_export_file(pembelian_list, judul_laporan, start_date, end_date, jenis_laporan="Bulanan"):
        """Build the Excel file and return the file path."""
        
        judul = judul_laporan or "Laporan"
        
        judul_clean = LaporanService.safe(judul) or "Laporan"
        start_fmt = LaporanService.safe(LaporanService.fmt(start_date)) or "Start"
        end_fmt = LaporanService.safe(LaporanService.fmt(end_date)) or "End"
        
        file_name = f"Detail_Laporan_{judul_clean}_{start_fmt}-{end_fmt}.xlsx"

        os.makedirs(settings.EXPORT_DIR, exist_ok=True)
        file_path = os.path.join(settings.EXPORT_DIR, file_name)

        print("🔥 FILE PATH SEBELUM EXPORT:", file_path)
        Export_Job.export_excel(pembelian_list, file_path, judul_laporan, start_date, end_date)

        return file_path

    # ── READ ──

    @staticmethod
    def read_laporan(start_date: str, end_date: str):
        try:
            data = supabase_service.table('Laporan') \
                .select('id_laporan, id_pengurus_L, periode_awal, periode_akhir, tanggal_dibuat, total_nilai, total_transaksi, jenis_laporan, judul, catatan, Pengurus(nama)') \
                .gte('tanggal_dibuat', start_date) \
                .lte('tanggal_dibuat', end_date) \
                .execute()

            return data.data
        except Exception as e:
            return LaporanService._server_error(e, 'Error reading laporan')

    @staticmethod
    def get_detail_laporan(id_laporan: str):
        try:
            # Gunakan satu baris string atau bersihkan spasi berlebih
            query_detail = (
                "*, "
                "Pembelian("
                    "*, "
                    "Anggota!fk_pembelian_anggota(*), "
                    "Potongan!fk_potongan_pembelian(*)"
                ")"
            )

            header = supabase_service.table('Laporan') \
                .select('id_laporan, id_pengurus_L, periode_awal, periode_akhir, tanggal_dibuat, total_nilai, total_transaksi, jenis_laporan, judul, catatan, Pengurus(nama)') \
                .eq('id_laporan', id_laporan) \
                .execute()

            detail_res = supabase_service.table('Detail_laporan') \
                .select(query_detail) \
                .eq('id_laporan', id_laporan) \
                .execute()
                
            detail_data = detail_res.data or []

            return {
                'header': header.data or [],
                'detail': detail_data or []
            }
        except Exception as e:
            logger.exception('Error getting laporan detail', exc_info=e)
            return {'error': 'Terjadi kesalahan pada server. Silakan coba lagi nanti.'}

    # ── CREATE ──

    @staticmethod
    def create_laporan(
        start_date: str,
        end_date: str,
        id_anggota: str = None,
        judul_laporan: str = None,
        catatan_laporan: str = None,
        jenis_laporan: str = "Bulanan",
        id_pengurus: str = None,
    ):
        try:
            if not jenis_laporan:
                jenis_laporan = "Bulanan"

            if not id_pengurus:
                try:
                    id_pengurus = g.users_id
                except (RuntimeError, AttributeError):
                    id_pengurus = settings.DEFAULT_PENGURUS_ID

            pembelian_list = LaporanService._fetch_pembelian_with_relations(
                start_date, end_date, id_anggota
            )

            total_nilai = sum((p.get('total_bayar') or 0) for p in pembelian_list)
            total_transaksi = len(pembelian_list)

            header_res = supabase_service.table('Laporan') \
                .insert({
                    "id_pengurus_L": id_pengurus,
                    "periode_awal": start_date,
                    "periode_akhir": end_date,
                    "tanggal_dibuat": datetime.now(timezone.utc).isoformat(),
                    "total_nilai": total_nilai,
                    "total_transaksi": total_transaksi,
                    "jenis_laporan": jenis_laporan,
                    "judul": judul_laporan,
                    "catatan": catatan_laporan
                }) \
                .execute()

            id_laporan = header_res.data[0]['id_laporan']

            list_id_pembelian = []
            list_detail = []
            for p in pembelian_list:
                list_id_pembelian.append(p['id_pembelian'])
                grade_data = p.get('Grade') or {}
                list_detail.append({
                    "id_laporan": id_laporan,
                    "id_pembelian": p['id_pembelian'],
                    "id_grade": grade_data.get('id_grade'),
                    "harga_per_liter": grade_data.get('harga_per_liter') or 0,
                    "total_harga_kotor": p.get('total_harga_kotor') or 0,
                    "total_bayar": p.get('total_bayar') or 0
                })

            if list_detail:
                supabase_service.table('Detail_laporan').insert(list_detail).execute()

            if jenis_laporan == "Bulanan" and list_id_pembelian:
                supabase_service.table('Pembelian') \
                    .update({'status': 'closed'}) \
                    .in_('id_pembelian', list_id_pembelian) \
                    .execute()

            return {"id_laporan": id_laporan}

        except Exception as e:
            return LaporanService._server_error(e, 'Error creating laporan')

    # ── EXPORT ──

    @staticmethod
    def export_direct(start_date, end_date, id_anggota=None, judul_laporan=None, jenis_laporan="Bulanan"):
        """Export Excel by date range without creating a laporan record."""
        try:
            pembelian_list = LaporanService._fetch_pembelian_with_relations(
                start_date, end_date, id_anggota
            )

            if not pembelian_list:
                return jsonify({'error': 'Tidak ada data pembelian pada periode ini'}), 404

            file_path = LaporanService._build_export_file(
                pembelian_list, judul_laporan, start_date, end_date, jenis_laporan
            )
            return {"file_path": file_path}

        except Exception as e:
            return LaporanService._server_error(e, 'Error exporting direct laporan')

    @staticmethod
    def export_existing(id_laporan):
        """Export Excel from an existing laporan (no new data created)."""
        try:
            laporan_res = supabase_service.table('Laporan') \
                .select('id_laporan, periode_awal, periode_akhir, judul, jenis_laporan') \
                .eq('id_laporan', id_laporan) \
                .single() \
                .execute()

            if not laporan_res.data:
                return jsonify({'error': 'Laporan not found'}), 404

            laporan = laporan_res.data
            start_date = laporan['periode_awal']
            end_date = laporan['periode_akhir']
            judul_laporan = laporan.get('judul')
            print("JUDUL:", laporan.get('judul'))
            jenis_laporan = laporan.get('jenis_laporan', 'Bulanan')

            detail_res = supabase_service.table('Detail_laporan') \
                .select('id_pembelian') \
                .eq('id_laporan', id_laporan) \
                .execute()

            pembelian_ids = [d['id_pembelian'] for d in (detail_res.data or [])]
            if not pembelian_ids:
                return jsonify({'error': 'Laporan tidak memiliki data pembelian'}), 404
            
            # Reuse shared helper instead of duplicating relation merge logic
            pembelian_list = LaporanService._fetch_pembelian_by_ids(pembelian_ids)

            file_path = LaporanService._build_export_file(
                pembelian_list, judul_laporan, start_date, end_date, jenis_laporan
            )
            return {"file_path": file_path}

        except Exception as e:
            return LaporanService._server_error(e, 'Error exporting existing laporan')

    # ── UPDATE / DELETE / UTILS ──

    @staticmethod
    def update_laporan(id_laporan: str, jenis_laporan: str = None, catatan_laporan: str = None, judul_laporan: str = None):
        try:
            id_pengurus = g.users_id

            # 1. Ambil data lama untuk pengecekan perubahan jenis
            old_laporan = supabase_service.table('Laporan') \
                .select('jenis_laporan') \
                .eq('id_laporan', id_laporan) \
                .single() \
                .execute()
            
            old_jenis = old_laporan.data.get('jenis_laporan') if old_laporan.data else None

            # 2. Update data Laporan
            field_mapping = {
                'catatan': catatan_laporan,
                'judul': judul_laporan,
                'id_pengurus_L': id_pengurus,
            }
            laporan_update = {k: v for k, v in field_mapping.items() if v is not None}

            if not laporan_update:
                return jsonify({'error': 'No fields to update'}), 400

            supabase_service.table('Laporan') \
                .update(laporan_update) \
                .eq('id_laporan', id_laporan) \
                .execute()

            # 3. Status Pembelian tidak perlu di-sync lagi karena jenis_laporan tidak bisa berubah.
            # Namun kita tetap kembalikan True untuk menandakan sukses.
            return True
        except Exception as e:
            return LaporanService._server_error(e, 'Error updating laporan')

    @staticmethod
    def delete_laporan(id_laporan: str):
        try:
            # 1. Cek apakah laporan ada
            laporan = supabase_service.table('Laporan') \
                .select('id_laporan') \
                .eq('id_laporan', id_laporan) \
                .execute()

            if not laporan.data:
                return jsonify({'error': 'Laporan tidak ditemukan'}), 404

            # 2. Ambil semua id_pembelian yang terkait dengan laporan ini
            # Kita ambil dari tabel Detail_laporan
            details = supabase_service.table('Detail_laporan') \
                .select('id_pembelian') \
                .eq('id_laporan', id_laporan) \
                .execute()

            if details.data:
                # Ekstrak ID menjadi list: ['id1', 'id2', ...]
                list_id_pembelian = [d['id_pembelian'] for d in details.data if d['id_pembelian']]
                
                if list_id_pembelian:
                    # 3. Update status Pembelian menjadi 'open'
                    # Menggunakan filter .in_ untuk update sekaligus banyak
                    supabase_service.table('Pembelian') \
                        .update({'status': 'open'}) \
                        .in_('id_pembelian', list_id_pembelian) \
                        .execute()

            # 4. Hapus Laporan
            # Jika Detail_laporan punya Foreign Key ke Laporan dengan ON DELETE CASCADE, 
            # maka Detail_laporan akan ikut terhapus otomatis.
            supabase_service.table('Laporan') \
                .delete() \
                .eq('id_laporan', id_laporan) \
                .execute()

            return True
        except Exception as e:
            return LaporanService._server_error(e, 'Error deleting laporan')

    @staticmethod
    def get_id_laporan_terkait(id_pembelian):
        try:
            res = supabase_service.table('Detail_laporan') \
                .select('id_laporan') \
                .eq('id_pembelian', id_pembelian) \
                .execute()

            ids = {item['id_laporan'] for item in res.data}
            return list(ids)
        except Exception as e:
            logger.error(f"Error saat mencari relasi laporan: {e}")
            return []

    @staticmethod
    def recalculate_laporan(id_laporan):
        try:
            res_detail = supabase_service.table('Detail_laporan') \
                .select('total_bayar') \
                .eq('id_laporan', id_laporan) \
                .execute()

            if not res_detail.data:
                total_uang = 0
                total_transaksi = 0
            else:
                total_uang = sum(d['total_bayar'] for d in res_detail.data)
                total_transaksi = len(res_detail.data)

            supabase_service.table('Laporan') \
                .update({
                    "total_nilai": total_uang,
                    "total_transaksi": total_transaksi
                }) \
                .eq('id_laporan', id_laporan) \
                .execute()

            return True

        except Exception as e:
            logger.error(f"Gagal hitung ulang laporan {id_laporan}: {e}")
            return False
