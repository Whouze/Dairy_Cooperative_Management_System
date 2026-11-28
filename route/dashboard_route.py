from flask import Blueprint, jsonify, g, Response
from middleware.middleware import require_auth, require_role
from route.response import internal_error_response
from service.pembelian_service import PembelianService

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='/dashboard')

@dashboard_bp.route('/', methods=['GET'])
@require_auth
@require_role('pengurus', 'anggota')
def get_dashboard_summary():
    try:
        id_filter = g.users_id if g.role == 'anggota' else None

        pembelian_data = PembelianService.read_pembelian_summary(id_anggota=id_filter)

        if isinstance(pembelian_data, (Response, tuple)):
            return pembelian_data

        total_liter = sum(item.get('jumlah_susu', 0) for item in pembelian_data)
        total_transaksi = len(pembelian_data)
        total_pendapatan = sum(item.get('total_bayar', 0) for item in pembelian_data)

        return jsonify({
            'summary': {
                'total_liter': total_liter,
                'total_transaksi': total_transaksi,
                'total_estimasi_pendapatan': total_pendapatan
            },
            'recent_data': pembelian_data[:5]
        }), 200

    except Exception as e:
        return internal_error_response(e)
