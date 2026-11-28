from concurrent.futures import ThreadPoolExecutor

from flask import Blueprint, jsonify, g, Response
from middleware.middleware import require_auth, require_role
from route.response import internal_error_response
from service.master_service import MasterService

data_bp = Blueprint('data', __name__, url_prefix='/data')

@data_bp.route('/', methods=['GET'])
@require_auth
@require_role('pengurus')
def get_pembelian_init_data():
    try:
        with ThreadPoolExecutor(max_workers=3) as executor:
            f_anggota = executor.submit(MasterService.get_all_anggota)
            f_non_reg = executor.submit(MasterService.get_all_anggota_non_registrasi)
            f_grades = executor.submit(MasterService.get_all_grades)

        return jsonify({
            "anggota": f_anggota.result(),
            "anggota_non_registrasi": f_non_reg.result(),
            "grades": f_grades.result()
        }), 200
    except Exception as e:
        return internal_error_response(e)
