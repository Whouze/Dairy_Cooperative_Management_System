import uuid

from flask import jsonify, g

from config.settings import settings
from config.supabase_client import supabase_service
from datetime import datetime, timezone
from jobs.gdrive import GDriveService
from service.laporan_service import LaporanService
from utils.logger import logger

class PembelianService:
    PHOTO_EXTENSION_BY_MIME_TYPE = {
        'image/jpeg': 'jpg',
        'image/png': 'png',
        'image/webp': 'webp',
    }
    MAGIC_BYTES = {
        'image/jpeg': [b'\xff\xd8\xff'],
        'image/png': [b'\x89PNG\r\n\x1a\n'],
        'image/webp': [b'RIFF'],
    }
    PEMBELIAN_UPDATE_FIELDS = {'id_anggota_L', 'id_grade', 'jumlah_susu'}
    POTONGAN_FIELDS = {'simpan_pinjam', 'kredit_sapi', 'waserda', 'transportasi'}

    @staticmethod
    def _error(message, status_code=400):
        return jsonify({'error': message}), status_code

    @staticmethod
    def _server_error(error, context):
        logger.exception(context, exc_info=error)
        return jsonify({'error': 'Terjadi kesalahan pada server. Silakan coba lagi nanti.'}), 500

    @staticmethod
    def _now_iso():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _to_float(value, default=0):
        if value in (None, ''):
            return float(default)

        return float(value)

    @staticmethod
    def _get_grade(id_grade, select='id_grade, harga_per_liter'):
        grade_res = supabase_service.table('Grade')\
                    .select(select)\
                    .eq('id_grade', id_grade)\
                    .single()\
                    .execute()

        return grade_res.data

    @staticmethod
    def _has_file(foto):
        return bool(foto and foto.filename)

    @staticmethod
    def _get_file_size(file_storage):
        file_storage.seek(0, 2)
        file_size = file_storage.tell()
        file_storage.seek(0)
        return file_size

    @staticmethod
    def _build_photo_name(id_anggota, foto):
        filename = foto.filename or ''
        default_ext = PembelianService.PHOTO_EXTENSION_BY_MIME_TYPE.get(
            foto.mimetype,
            settings.DEFAULT_PHOTO_EXTENSION
        )
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else default_ext
        prefix = settings.PEMBELIAN_PHOTO_FILENAME_PREFIX
        return f"{prefix}_{id_anggota}_{uuid.uuid4().hex}.{ext}"

    @staticmethod
    def _verify_magic_bytes(file_storage, declared_mime):
        """Verify file content matches declared MIME type via magic bytes."""
        signatures = PembelianService.MAGIC_BYTES.get(declared_mime)
        if not signatures:
            return False
        header = file_storage.read(16)
        file_storage.seek(0)
        return any(header.startswith(sig) for sig in signatures)

    @staticmethod
    def _upload_foto(foto, id_anggota):
        if not PembelianService._has_file(foto):
            return {}, None

        allowed_mime_types = {
            mime_type.strip()
            for mime_type in settings.ALLOWED_PHOTO_MIME_TYPES.split(',')
            if mime_type.strip()
        }
        if foto.mimetype not in allowed_mime_types:
            return {}, PembelianService._error(f'Tipe file tidak didukung: {foto.mimetype}')

        if not PembelianService._verify_magic_bytes(foto, foto.mimetype):
            return {}, PembelianService._error('Konten file tidak sesuai dengan tipe yang dideklarasikan')

        file_size = PembelianService._get_file_size(foto)
        max_size = settings.MAX_CONTENT_LENGTH
        if file_size > max_size:
            size_mb = file_size // (1024 * 1024)
            max_mb = max_size // (1024 * 1024)
            return {}, PembelianService._error(f'Ukuran file terlalu besar ({size_mb} MB), maksimal {max_mb} MB')

        gdrive = GDriveService()
        foto_gdrive_id, foto_url = gdrive.upload_from_memory(
            file_bytes=foto.read(),
            file_name=PembelianService._build_photo_name(id_anggota, foto),
            mimetype=foto.mimetype,
            folder_id=settings.GDRIVE_FOTO_FOLDER_ID
        )

        return {
            'foto_gdrive_id': foto_gdrive_id,
            'url_foto': foto_url,
        }, None

    @staticmethod
    def _delete_foto_gdrive(foto_gdrive_id, context=''):
        if not foto_gdrive_id:
            return

        try:
            gdrive = GDriveService()
            gdrive.delete_file(foto_gdrive_id)
        except Exception as e:
            logger.error(f"Failed to delete photo {foto_gdrive_id} from GDrive{context}: {e}")

    @staticmethod
    def _build_potongan_values(data, current=None):
        current = current or {}
        return {
            'simpan_pinjam': PembelianService._to_float(data.get('simpan_pinjam', current.get('simpan_pinjam', 0))),
            'kredit_sapi': PembelianService._to_float(data.get('kredit_sapi', current.get('kredit_sapi', 0))),
            'waserda': PembelianService._to_float(data.get('waserda', current.get('waserda', 0))),
            'transportasi': PembelianService._to_float(data.get('transportasi', current.get('transportasi', 0))),
        }

    @staticmethod
    def read_pembelian_summary(id_anggota=None, start_date=None, end_date=None):
        """Lightweight query for dashboard — minimal columns for aggregation + recent list."""
        try:
            query = supabase_service.table('Pembelian') \
                                .select('jumlah_susu, total_bayar, tanggal_pembelian, status, Anggota!fk_anggota_pembelian(nama), Anggota_non_registrasi(nama), Pengurus!fk_pengurus_pembelian(nama)')
            if id_anggota:
                query = query.eq('id_anggota_L', id_anggota)
            if start_date and end_date:
                query = query.gte('tanggal_pembelian', start_date).lte('tanggal_pembelian', end_date)

            query = query.order('tanggal_pembelian', desc=True)
            return query.execute().data
        except Exception as e:
            return PembelianService._server_error(e, 'Error reading pembelian summary')

    @staticmethod
    def read_pembelian(id_anggota=None, start_date=None, end_date=None, page=None, per_page=None):
        try:
            query = supabase_service.table('Pembelian') \
                                .select('id_pembelian, id_anggota_L, id_anggota_manual, id_pengurus_L, id_grade, tanggal_pembelian, jumlah_susu, total_harga_kotor, total_potongan, total_bayar, status, url_foto, Potongan!fk_potongan_pembelian(simpan_pinjam, kredit_sapi, waserda, transportasi, total_potongan), Anggota!fk_anggota_pembelian(nama, no_kartu, desa_anggota, kelompok_pos), Anggota_non_registrasi(nama, no_kartu, desa_anggota, kelompok_pos), Pengurus!fk_pengurus_pembelian(nama)', count='exact')
            if id_anggota:
                query = query.eq('id_anggota_L', id_anggota)

            if start_date and end_date:
                query = query.gte('tanggal_pembelian', start_date).lte('tanggal_pembelian', end_date)

            query = query.order('tanggal_pembelian', desc=True)

            if page and per_page:
                offset = (page - 1) * per_page
                query = query.range(offset, offset + per_page - 1)

            result = query.execute()
            return result.data, result.count
        except Exception as e:
            return PembelianService._server_error(e, 'Error reading pembelian'), 0
    
    @staticmethod
    def detail_pembelian(id_pembelian):
        try:
            data_pembelian = supabase_service.table('Pembelian')\
                        .select('id_pembelian, id_anggota_L, id_pengurus_L, id_grade, tanggal_pembelian, jumlah_susu, total_harga_kotor, total_bayar, status, foto_gdrive_id, url_foto, Potongan!fk_potongan_pembelian(simpan_pinjam, kredit_sapi, waserda, transportasi, total_potongan), Anggota!fk_anggota_pembelian(nama, no_kartu, desa_anggota, kelompok_pos), Anggota_non_registrasi(nama, no_kartu, desa_anggota, kelompok_pos), Pengurus!fk_pengurus_pembelian(nama), Grade!fk_pembelian_grade(nama_grade, harga_per_liter)')\
                        .eq('id_pembelian', id_pembelian)\
                        .execute()
        
            if not data_pembelian.data:
                return jsonify({'error': 'Pembelian not found'}), 404
            
            return data_pembelian.data
        except Exception as e:
            return PembelianService._server_error(e, 'Error getting pembelian detail')
    
    @staticmethod
    def cek_status(id_pembelian):
        try:
            cek_status = supabase_service.table('Pembelian')\
                            .select('status')\
                            .eq('id_pembelian', id_pembelian)\
                            .single()\
                            .execute()
            
            if not cek_status.data:
                return False
            
            return cek_status.data['status'] == 'open'
        except Exception as e:
            return PembelianService._server_error(e, 'Error checking pembelian status')

    @staticmethod
    def create_pembelian(data, id_anggota, id_pengurus, foto=None, id_anggota_manual=None):
        try:
            jumlah_liter = PembelianService._to_float(data.get('jumlah_susu', 0))
            if not jumlah_liter:
                return jsonify({'error': 'No jumlah_susu provided or value is 0'}), 400

            potongan = PembelianService._build_potongan_values(data)
            grade = PembelianService._get_grade(data.get('id_grade'))
            if not grade:
                return jsonify({'error': 'Grade not found'}), 404

            harga_per_liter = grade['harga_per_liter']
            total_harga_kotor, total_potongan, total_bayar = PembelianService.calculate_total(
                jumlah_liter,
                harga_per_liter,
                potongan['simpan_pinjam'],
                potongan['kredit_sapi'],
                potongan['waserda'],
                potongan['transportasi']
            )

            foto_payload, error_response = PembelianService._upload_foto(foto, id_anggota or id_anggota_manual)
            if error_response:
                return error_response

            pembelian_row = {
                'id_pengurus_L': id_pengurus,
                'tanggal_pembelian': PembelianService._now_iso(),
                'id_grade': data.get('id_grade'),
                'jumlah_susu': jumlah_liter,
                'harga_satuan_saat_ini': harga_per_liter,
                'total_harga_kotor': total_harga_kotor,
                'total_potongan': total_potongan,
                'total_bayar': total_bayar,
                'tanggal_update': PembelianService._now_iso(),
                'status': 'open',
                'foto_gdrive_id': foto_payload.get('foto_gdrive_id'),
                'url_foto': foto_payload.get('url_foto'),
            }

            if id_anggota_manual:
                pembelian_row['id_anggota_manual'] = id_anggota_manual
                pembelian_row['id_anggota_L'] = None
            else:
                pembelian_row['id_anggota_L'] = id_anggota

            pembelian_insert = supabase_service.table('Pembelian')\
                                .insert(pembelian_row)\
                                .execute()

            pembelian_id = pembelian_insert.data[0]['id_pembelian']

            supabase_service.table('Potongan')\
                                .insert({
                                    'id_pembelian': pembelian_id,
                                    'simpan_pinjam': potongan['simpan_pinjam'],
                                    'kredit_sapi': potongan['kredit_sapi'],
                                    'waserda': potongan['waserda'],
                                    'transportasi': potongan['transportasi'],
                                    'total_potongan': total_potongan,
                                    'tanggal_potongan': PembelianService._now_iso(),
                                })\
                                .execute()

            return True
        except Exception as e:
            return PembelianService._server_error(e, 'Error creating pembelian')

    @staticmethod
    def calculate_total(jumlah_liter, harga_per_liter, sp, ks, ws, tr):
        total_harga_kotor = jumlah_liter * harga_per_liter
        total_potongan = sp + ks + ws + tr
        total_bersih = total_harga_kotor - total_potongan

        return total_harga_kotor, total_potongan, total_bersih
    
    @staticmethod
    def update_pembelian(id_pembelian, data, foto=None):
        try:
            # Get existing data (including Potongan join)
            data_lama_exec = supabase_service.table('Pembelian')\
                            .select('id_pembelian, id_anggota_L, id_grade, jumlah_susu, harga_satuan_saat_ini, status, foto_gdrive_id, Potongan!fk_potongan_pembelian(simpan_pinjam, kredit_sapi, waserda, transportasi)')\
                            .eq('id_pembelian', id_pembelian)\
                            .execute()
            
            if not data_lama_exec.data:
                return jsonify({'error': 'Pembelian not found'}), 404
            
            if not PembelianService.cek_status(id_pembelian):
                return jsonify({'error': 'Data sudah tidak bisa diubah'}), 400
            
            pembelian_lama = data_lama_exec.data[0]
            potongan_lama = pembelian_lama['Potongan'][0] if pembelian_lama.get('Potongan') else {}

            has_pembelian_update = any(k in data for k in PembelianService.PEMBELIAN_UPDATE_FIELDS)
            has_potongan_update = any(k in data for k in PembelianService.POTONGAN_FIELDS)
            has_foto_update = PembelianService._has_file(foto)

            if not (has_pembelian_update or has_potongan_update or has_foto_update):
                return jsonify({'error': 'No valid fields provided for update'}), 400

            # 2. Determine final values for calculations
            id_grade = data.get('id_grade', pembelian_lama['id_grade'])
            jumlah_susu = PembelianService._to_float(data.get('jumlah_susu', pembelian_lama['jumlah_susu']))
            
            # Fetch price from Grade table
            grade = PembelianService._get_grade(id_grade, select='harga_per_liter')
            if not grade:
                return jsonify({'error': f'Grade with id {id_grade} not found'}), 404
                
            harga_per_liter = grade['harga_per_liter']

            # Get Potongan values
            potongan = PembelianService._build_potongan_values(data, potongan_lama)
            
            # Fix: Single call to calculate totals
            t_h_kotor, t_pot, t_b = PembelianService.calculate_total(
                jumlah_susu,
                harga_per_liter,
                potongan['simpan_pinjam'],
                potongan['kredit_sapi'],
                potongan['waserda'],
                potongan['transportasi']
            )

            id_anggota_for_foto = data.get('id_anggota_L', pembelian_lama.get('id_anggota_L', 'unknown'))
            foto_payload, error_response = PembelianService._upload_foto(foto, id_anggota_for_foto)
            if error_response:
                return error_response

            if foto_payload:
                PembelianService._delete_foto_gdrive(pembelian_lama.get('foto_gdrive_id'), ' during update')

            # 3. Update Pembelian Table
            pembelian_update_payload = {
                'id_anggota_L': data.get('id_anggota_L', pembelian_lama['id_anggota_L']),
                'id_pengurus_L': g.users_id, # Ensure 'g' is imported from flask
                'jumlah_susu': jumlah_susu,
                'id_grade': id_grade,
                'total_harga_kotor': t_h_kotor,
                'total_potongan': t_pot,
                'total_bayar': t_b,
                'tanggal_update': PembelianService._now_iso(),
                'status': pembelian_lama['status']
            }

            pembelian_update_payload.update(foto_payload)
            
            supabase_service.table('Pembelian')\
                .update(pembelian_update_payload)\
                .eq('id_pembelian', id_pembelian)\
                .execute()

            # 4. Update Potongan Table
            potongan_update_payload = {
                'simpan_pinjam': potongan['simpan_pinjam'],
                'kredit_sapi': potongan['kredit_sapi'],
                'waserda': potongan['waserda'],
                'transportasi': potongan['transportasi'],
                'total_potongan': t_pot
            }
            
            supabase_service.table('Potongan')\
                .update(potongan_update_payload)\
                .eq('id_pembelian', id_pembelian)\
                .execute()
            
            return True
        except Exception as e:
            return PembelianService._server_error(e, 'Error updating pembelian')
        
    @staticmethod
    def delete_pembelian(id_pembelian):
        try:
            data_lama_exec = supabase_service.table('Pembelian')\
                            .select('status, foto_gdrive_id')\
                            .eq('id_pembelian', id_pembelian)\
                            .execute()
            
            if not data_lama_exec.data:
                return jsonify({'error': 'Pembelian not found'}), 404
            
            pembelian_lama = data_lama_exec.data[0]
            if pembelian_lama.get('status') != 'open':
                return jsonify({'error': 'Data sudah tidak bisa dihapus'}), 400
            
            list_laporan = LaporanService.get_id_laporan_terkait(id_pembelian)

            # Jika ada di laporan, hapus dulu dari detail_laporan
            if list_laporan:
                supabase_service.table('Detail_laporan')\
                    .delete()\
                    .eq('id_pembelian', id_pembelian)\
                    .execute()

            PembelianService._delete_foto_gdrive(pembelian_lama.get('foto_gdrive_id'))

            # Delete Potongan first
            supabase_service.table('Potongan')\
                .delete()\
                .eq('id_pembelian', id_pembelian)\
                .execute()
            
            # Delete Pembelian
            supabase_service.table('Pembelian')\
                .delete()\
                .eq('id_pembelian', id_pembelian)\
                .execute()
            
            for id_laporan in list_laporan:
                LaporanService.recalculate_laporan(id_laporan)
            
            return None
        except Exception as e:
            return PembelianService._server_error(e, 'Error deleting pembelian')
