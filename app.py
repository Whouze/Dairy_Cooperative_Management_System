import sentry_sdk
from sentry_sdk.integrations.flask import FlaskIntegration

from config.settings import settings

if settings.SENTRY_DSN:
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        integrations=[FlaskIntegration()],
        traces_sample_rate=0.2,
        send_default_pii=False,
    )

from flask import Flask, jsonify, request
from flask_apscheduler import APScheduler
from flask_cors import CORS
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from config.limiter import limiter

app = Flask(__name__)
limiter.init_app(app)
app.config['MAX_CONTENT_LENGTH'] = settings.MAX_CONTENT_LENGTH
cors_origins = [
    origin.strip()
    for origin in settings.CORS_ORIGINS.split(',')
    if origin.strip()
]
CORS(app,
    resources={r"/*": {"origins": cors_origins}},
    supports_credentials=True,
    expose_headers=["Content-Disposition"]
)

from auth.auth import auth_bp
from route.client_error_route import client_error_bp
from config.time import ConfigTime
from route.admin_user_route import admin_user_bp
from route.dashboard_route import dashboard_bp
from route.data_route import data_bp
from route.export_route import export_bp
from route.grade_route import grade_bp
from route.laporan_route import laporan_bp
from route.pembelian_route import pembelian_bp
from route.profile_route import profile_bp

# Register blueprints
app.register_blueprint(auth_bp)
app.register_blueprint(client_error_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(laporan_bp)
app.register_blueprint(pembelian_bp)
app.register_blueprint(export_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(data_bp)
app.register_blueprint(admin_user_bp)
app.register_blueprint(grade_bp)

# Config Scheduler
app.config.from_object(ConfigTime)
scheduler = APScheduler()
scheduler.init_app(app)


def _acquire_scheduler_lock():
    """Pastikan scheduler hanya start di SATU proses worker.

    Saat dijalankan via gunicorn dengan banyak worker, tiap worker meng-import
    modul ini dan akan memanggil scheduler.start(), sehingga job (mis. laporan
    bulanan) bisa jalan berkali-kali. File lock eksklusif memastikan hanya
    worker pertama yang berhasil mengunci yang menjalankan scheduler; worker
    lain melewatinya. Lock dilepas otomatis saat proses pemegang lock mati,
    jadi worker lain bisa mengambil alih.
    """
    import fcntl
    import os
    import tempfile

    lock_path = os.path.join(tempfile.gettempdir(), 'koperasi_scheduler.lock')
    lock_file = open(lock_path, 'w')
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock_file.close()
        return None
    return lock_file  # tahan referensi supaya lock tidak terlepas oleh GC


# Simpan di module-level agar file (dan lock-nya) tetap hidup selama proses jalan.
_scheduler_lock = _acquire_scheduler_lock()
if _scheduler_lock is not None:
    scheduler.start()
    from utils.logger import logger
    logger.info("Scheduler started (lock acquired di proses ini)")

@app.errorhandler(RequestEntityTooLarge)
def file_too_large(e):
    max_mb = settings.MAX_CONTENT_LENGTH // (1024 * 1024)
    return jsonify({'error': f'Ukuran file terlalu besar, maksimal {max_mb} MB'}), 413


@app.errorhandler(429)
def rate_limit_exceeded(e):
    return jsonify({'error': 'Terlalu banyak permintaan. Silakan coba lagi nanti.'}), 429


@app.errorhandler(404)
def not_found(e):
    return jsonify({'error': 'Endpoint tidak ditemukan'}), 404


@app.errorhandler(405)
def method_not_allowed(e):
    return jsonify({'error': 'Method tidak diizinkan'}), 405


@app.errorhandler(HTTPException)
def handle_http_exception(e):
    return jsonify({'error': e.description or 'Terjadi kesalahan'}), e.code


@app.errorhandler(Exception)
def handle_unhandled_exception(e):
    from utils.logger import logger
    logger.exception('Unhandled exception', exc_info=e)
    return jsonify({'error': 'Terjadi kesalahan pada server. Silakan coba lagi nanti.'}), 500

CSRF_SAFE_METHODS = frozenset(['GET', 'HEAD', 'OPTIONS'])
CSRF_EXEMPT_PREFIXES = ('/ping', '/client-errors')


@app.before_request
def csrf_check():
    if request.method in CSRF_SAFE_METHODS:
        return None
    if any(request.path.startswith(p) for p in CSRF_EXEMPT_PREFIXES):
        return None
    if request.headers.get('X-Requested-With') != 'XMLHttpRequest':
        return jsonify({'error': 'CSRF validation failed'}), 403
    return None


@app.after_request
def set_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Content-Security-Policy'] = "default-src 'none'; frame-ancestors 'none'"
    if settings.COOKIE_SECURE:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response


@app.route('/ping', methods=['GET'])
def ping():
    return jsonify('Pong!'), 200


if __name__ == '__main__':
    app.run(debug=settings.DEBUG, host=settings.HOST, port=settings.PORT, use_reloader=settings.DEBUG)
