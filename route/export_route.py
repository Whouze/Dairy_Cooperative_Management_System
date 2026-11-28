import os

from flask import Blueprint, request, send_file, jsonify, after_this_request
from service.laporan_service import LaporanService
from middleware.middleware import require_auth, require_role
from utils.logger import logger

export_bp = Blueprint('export', __name__, url_prefix='/export')

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


@export_bp.route('/direct', methods=['POST'])
@require_auth
@require_role('pengurus')
def export_direct():
    """Export Excel by date range — no laporan record created."""
    data = request.get_json() or {}

    start_date = data.get('start')
    end_date = data.get('end')
    id_anggota = data.get('id_anggota')
    judul_laporan = data.get('judul_laporan')

    if not start_date or not end_date:
        return jsonify({"error": "start and end dates are required"}), 400

    result = LaporanService.export_direct(
        start_date=start_date,
        end_date=end_date,
        id_anggota=id_anggota,
        judul_laporan=judul_laporan,
    )

    if isinstance(result, dict) and 'file_path' in result:
        file_path = result['file_path']

        @after_this_request
        def cleanup(response):
            try:
                os.remove(file_path)
            except Exception as e:
                logger.warning(f"Gagal hapus file export: {e}")
            return response

        return send_file(
            file_path,
            mimetype=XLSX_MIME,
            as_attachment=True,
            download_name=os.path.basename(file_path),
        )

    return result


@export_bp.route('/laporan/<id_laporan>', methods=['GET'])
@require_auth
@require_role('pengurus')
def export_existing(id_laporan):
    """Export Excel from an existing laporan — no duplicate data created."""
    result = LaporanService.export_existing(id_laporan)

    if isinstance(result, dict) and 'file_path' in result:
        file_path = result['file_path']

        @after_this_request
        def cleanup(response):
            try:
                os.remove(file_path)
            except Exception as e:
                logger.warning(f"Gagal hapus file export: {e}")
            return response

        return send_file(
            file_path,
            mimetype=XLSX_MIME,
            as_attachment=True,
            download_name=os.path.basename(file_path),
        )

    return result