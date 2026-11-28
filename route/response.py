from flask import jsonify

from service.service_error import ServiceError
from utils.logger import logger


GENERIC_ERROR_MESSAGE = 'Terjadi kesalahan pada server. Silakan coba lagi nanti.'


def error_response(message, status_code=500):
    return jsonify({'error': message}), status_code


def service_error_response(error):
    if error.status_code >= 500:
        logger.error(f'Service error: {error.message}')
        return error_response(GENERIC_ERROR_MESSAGE, error.status_code)

    return error_response(error.message, error.status_code)


def handle_route_error(error):
    if isinstance(error, ServiceError):
        return service_error_response(error)

    logger.exception('Unhandled route error', exc_info=error)
    return error_response(GENERIC_ERROR_MESSAGE, 500)


def internal_error_response(error, message=GENERIC_ERROR_MESSAGE):
    logger.exception(message, exc_info=error)
    return error_response(message, 500)
