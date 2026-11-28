from flask import Blueprint, request, jsonify, g, Response
from datetime import datetime, timezone
import calendar
from middleware.middleware import require_auth, require_role
from route.response import internal_error_response
from service.laporan_service import LaporanService
from utils.audit import audit_log

laporan_bp = Blueprint('laporan', __name__, url_prefix='/laporan')


def _default_month_range():
    """Return (start_date, end_date) ISO strings for the current month."""
    today = datetime.now(timezone.utc)
    start_date = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    _, last_day = calendar.monthrange(today.year, today.month)
    end_date = today.replace(day=last_day, hour=23, minute=59, second=59, microsecond=0).isoformat()
    return start_date, end_date


@laporan_bp.route('/', methods=['GET'])
@require_auth
@require_role('pengurus')
def get_all_laporan():
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')

        if not start_date or not end_date:
            start_date, end_date = _default_month_range()
        else:
            # Normalize date-only strings to full day range
            # so that records created during end_date are included
            if 'T' not in start_date:
                start_date = f"{start_date}T00:00:00+00:00"
            if 'T' not in end_date:
                end_date = f"{end_date}T23:59:59+00:00"

        laporan_list = LaporanService.read_laporan(start_date, end_date)
        if isinstance(laporan_list, (Response, tuple)):
            return laporan_list

        return jsonify(laporan_list), 200
    except Exception as e:
        return internal_error_response(e)


@laporan_bp.route('/<id_laporan>', methods=['GET'])
@require_auth
@require_role('pengurus')
def get_laporan(id_laporan):
    try:
        laporan = LaporanService.get_detail_laporan(id_laporan)
        if isinstance(laporan, (Response, tuple)):
            return laporan

        if not laporan.get('header'):
            return jsonify({'error': 'Laporan not found'}), 404

        return jsonify(laporan), 200
    except Exception as e:
        return internal_error_response(e)


@laporan_bp.route('/create', methods=['POST'])
@require_auth
@require_role('pengurus')
def create_laporan():
    try:
        data = request.get_json(force=True, silent=True) or {}

        start_date = data.get('start_date')
        end_date = data.get('end_date')

        if not start_date or not end_date:
            start_date, end_date = _default_month_range()

        id_anggota = data.get('id_anggota')
        judul_laporan = data.get('judul_laporan')
        catatan_laporan = data.get('catatan_laporan')
        jenis_laporan = data.get('jenis_laporan')

        laporan = LaporanService.create_laporan(
            start_date, end_date, id_anggota,
            judul_laporan, catatan_laporan, jenis_laporan
        )
        if isinstance(laporan, (Response, tuple)):
            return laporan

        audit_log('laporan_created', target_id=laporan.get('id_laporan') if isinstance(laporan, dict) else None)
        return jsonify({
            'message': 'Laporan berhasil dibuat',
            'data': laporan
        }), 201
    except Exception as e:
        return internal_error_response(e)


@laporan_bp.route('/update/<id_laporan>', methods=['PUT'])
@require_auth
@require_role('pengurus')
def update_laporan(id_laporan):
    try:
        data = request.get_json(force=True, silent=True) or {}

        jenis_laporan = data.get('jenis_laporan')
        catatan_laporan = data.get('catatan_laporan')
        judul_laporan = data.get('judul_laporan')

        laporan = LaporanService.update_laporan(id_laporan, jenis_laporan, catatan_laporan, judul_laporan)
        if isinstance(laporan, (Response, tuple)):
            return laporan

        audit_log('laporan_updated', target_id=id_laporan)
        return jsonify({
            'message': 'Laporan berhasil diupdate'
        }), 200
    except Exception as e:
        return internal_error_response(e)


@laporan_bp.route('/delete/<id_laporan>', methods=['DELETE'])
@require_auth
@require_role('pengurus')
def delete_laporan(id_laporan):
    try:
        laporan = LaporanService.delete_laporan(id_laporan)
        if isinstance(laporan, (Response, tuple)):
            return laporan

        audit_log('laporan_deleted', target_id=id_laporan)
        return jsonify({
            'message': 'Laporan berhasil dihapus'
        }), 200
    except Exception as e:
        return internal_error_response(e)
