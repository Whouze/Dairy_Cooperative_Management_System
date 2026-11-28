from flask import Blueprint, request, jsonify

from utils.logger import logger

client_error_bp = Blueprint('client_error', __name__, url_prefix='/client-errors')


@client_error_bp.route('/', methods=['POST'])
def log_client_error():
    data = request.get_json(silent=True) or {}

    message = str(data.get('message', ''))[:500]
    context = data.get('context', {})
    url = str(data.get('url', ''))[:200]
    timestamp = str(data.get('timestamp', ''))[:50]

    if not message:
        return jsonify({'ok': False}), 400

    logger.warning(
        f'CLIENT_ERROR url={url!r} ts={timestamp!r} '
        f'msg={message!r} ctx={context}'
    )
    return jsonify({'ok': True}), 200
