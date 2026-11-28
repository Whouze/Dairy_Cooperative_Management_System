from flask import Blueprint, json, request, jsonify, g, Response
from datetime import datetime, timezone
import calendar
from pydantic import ValidationError
from config.supabase_client import supabase_service
from middleware.middleware import require_auth, require_role
from route.response import internal_error_response
from schema.pembelian_schema import CreatePembelianSchema, UpdatePembelianSchema
from service.pembelian_service import PembelianService
from utils.audit import audit_log

pembelian_bp = Blueprint('pembelian', __name__, url_prefix='/pembelian')

@pembelian_bp.route('/', methods=['GET'])
@require_auth
@require_role('pengurus')
def get_all_pembelian():
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 50, type=int), 100)

        if not start_date or not end_date:
            today = datetime.now(timezone.utc)
            start_date = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
            _, last_day = calendar.monthrange(today.year, today.month)
            end_date = today.replace(day=last_day, hour=23, minute=59, second=59, microsecond=0).isoformat()

        pembelian_list, total = PembelianService.read_pembelian(
            start_date=start_date, end_date=end_date, page=page, per_page=per_page)

        if isinstance(pembelian_list, (Response, tuple)):
            return pembelian_list

        return jsonify({
            'data': pembelian_list,
            'total': total,
            'page': page,
            'per_page': per_page,
        }), 200
    except Exception as e:
        return internal_error_response(e)


@pembelian_bp.route('/history', methods=['GET'])
@require_auth
@require_role('anggota')
def get_history_pembelian():
    try:
        id_anggota = g.users_id

        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 50, type=int), 100)

        if not start_date or not end_date:
            today = datetime.now(timezone.utc)
            start_date = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
            _, last_day = calendar.monthrange(today.year, today.month)
            end_date = today.replace(day=last_day, hour=23, minute=59, second=59, microsecond=0).isoformat()

        pembelian_list, total = PembelianService.read_pembelian(
            id_anggota=id_anggota, start_date=start_date, end_date=end_date, page=page, per_page=per_page)

        if isinstance(pembelian_list, (Response, tuple)):
            return pembelian_list

        return jsonify({
            'data': pembelian_list,
            'total': total,
            'page': page,
            'per_page': per_page,
        }), 200
    except Exception as e:
        return internal_error_response(e)


@pembelian_bp.route('/create', methods=['POST'])
@require_auth
@require_role('pengurus')
def create_pembelian():
    try:
        id_pengurus = g.users_id

        raw_data = request.form.get('data')
        if not raw_data:
            return jsonify({'error': 'Empty request'}), 400

        try:
            data = json.loads(raw_data)
        except (json.JSONDecodeError, ValueError):
            return jsonify({'error': 'Format data tidak valid'}), 400

        try:
            CreatePembelianSchema(**data)
        except ValidationError as e:
            msg = e.errors()[0]['msg']
            if msg.startswith('Value error, '):
                msg = msg[len('Value error, '):]
            return jsonify({'error': msg}), 400

        id_anggota = data.get('id_anggota')
        nama_manual = data.get('nama_manual')
        id_anggota_manual_existing = data.get('id_anggota_manual_existing')
        id_anggota_manual = None

        if not id_anggota and not nama_manual and not id_anggota_manual_existing:
            return jsonify({'error': 'Pilih anggota atau isi data anggota baru'}), 400

        if id_anggota:
            anggota_check = supabase_service.table('Anggota')\
                            .select('id_anggota')\
                            .eq('id_anggota', id_anggota)\
                            .execute()
            if not anggota_check.data:
                return jsonify({'error': 'Anggota not found'}), 404
        elif id_anggota_manual_existing:
            # Reuse existing non-registered anggota
            from config.supabase_client import supabase_admin
            check = supabase_admin.table('Anggota_non_registrasi')\
                        .select('id').eq('id', id_anggota_manual_existing).limit(1).execute()
            if not check.data:
                return jsonify({'error': 'Anggota non-registrasi tidak ditemukan'}), 404
            id_anggota_manual = id_anggota_manual_existing
            id_anggota = None
        else:
            if not nama_manual or not nama_manual.strip():
                return jsonify({'error': 'Nama anggota wajib diisi'}), 400

            from config.supabase_client import supabase_admin
            new_record = supabase_admin.table('Anggota_non_registrasi').insert({
                'nama': nama_manual.strip(),
                'no_kartu': data.get('no_kartu_manual', ''),
                'desa_anggota': data.get('desa_manual', ''),
                'kelompok_pos': data.get('kelompok_pos_manual', ''),
            }).execute()

            if not new_record.data:
                return jsonify({'error': 'Gagal membuat data anggota baru'}), 500

            id_anggota_manual = new_record.data[0]['id']
            id_anggota = None

        # Ambil file foto (opsional)
        foto = request.files.get('foto')  # key 'foto' dari FE

        result = PembelianService.create_pembelian(data, id_anggota, id_pengurus, foto=foto, id_anggota_manual=id_anggota_manual)
        if isinstance(result, (Response, tuple)):
            return result

        audit_log('pembelian_created', target_id=id_anggota, id_anggota=id_anggota)
        return jsonify({'message': 'Pembelian created successfully'}), 200
    except Exception as e:
        return internal_error_response(e)


@pembelian_bp.route('/<id_pembelian>', methods=['GET'])
@require_auth
@require_role('anggota', 'pengurus')
def get_detail_pembelian(id_pembelian):
    try:
        # result can be the data list or a jsonify error response
        result = PembelianService.detail_pembelian(id_pembelian)
        
        # If it's a Response object (an error from jsonify), return it
        if isinstance(result, (Response, tuple)):
            return result

        # result is a list of data, let's take the first item
        if not result or len(result) == 0:
             return jsonify({'error': 'Pembelian not found'}), 404
             
        data = result[0]

        if g.role == 'anggota' and data.get('id_anggota_L') != g.users_id:
            audit_log(
                'pembelian_access_denied',
                target_id=id_pembelian,
                status='failed',
                owner_id=data.get('id_anggota_L')
            )
            return jsonify({'error': 'Access denied'}), 403
        
        response = {
            'id_pembelian': data.get('id_pembelian'),
            'id_anggota_L': data.get('id_anggota_L'),
            'id_pengurus_L': data.get('id_pengurus_L'),
            'tanggal_pembelian': data.get('tanggal_pembelian'),
            'id_grade': data.get('id_grade'),
            'Grade': data.get('Grade'),
            'jumlah_susu': data.get('jumlah_susu'),
            'total_harga_kotor': data.get('total_harga_kotor'),
            'total_bayar': data.get('total_bayar'),
            'Potongan': data.get('Potongan'),
            'Anggota': data.get('Anggota'),
            'Pengurus': data.get('Pengurus'),
            'foto_gdrive_id': data.get('foto_gdrive_id'),
            'url_foto': data.get('url_foto')
        }
        
        return jsonify(response), 200
    except Exception as e:
        return internal_error_response(e)


@pembelian_bp.route('/<id_pembelian>', methods=['PATCH'])
@require_auth
@require_role('pengurus')
def update_pembelian(id_pembelian):
    try:
        # Cek apakah request menggunakan form-data atau JSON
        if request.content_type and request.content_type.startswith('multipart/form-data'):
            raw_data = request.form.get('data')
            if not raw_data:
                return jsonify({'error': 'Empty request data'}), 400
            try:
                data = json.loads(raw_data)
            except (json.JSONDecodeError, ValueError):
                return jsonify({'error': 'Format data tidak valid'}), 400

            try:
                UpdatePembelianSchema(**data)
            except ValidationError as e:
                msg = e.errors()[0]['msg']
                if msg.startswith('Value error, '):
                    msg = msg[len('Value error, '):]
                return jsonify({'error': msg}), 400

            foto = request.files.get('foto')
        else:
            data = request.get_json()
            foto = None

        if not data and not foto:
            return jsonify({'error': 'Empty request'}), 400
        
        if data is None:
            data = {}
        
        result = PembelianService.update_pembelian(id_pembelian, data, foto=foto)
        if isinstance(result, (Response, tuple)):
            return result

        audit_log('pembelian_updated', target_id=id_pembelian)
        return jsonify({'message': 'Pembelian updated successfully'}), 200
    except Exception as e:
        return internal_error_response(e)
    

@pembelian_bp.route('/<id_pembelian>', methods=['DELETE'])
@require_auth
@require_role('pengurus')
def delete_pembelian(id_pembelian):
    try:
        result = PembelianService.delete_pembelian(id_pembelian)
        if isinstance(result, (Response, tuple)):
            return result
        
        audit_log('pembelian_deleted', target_id=id_pembelian)
        return jsonify({'message': 'Pembelian deleted successfully'}), 200
    except Exception as e:
        return internal_error_response(e)

