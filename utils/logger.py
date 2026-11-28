import logging
import sys
import os
from logging.handlers import RotatingFileHandler

LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
AUDIT_LOG_FORMAT = '%(asctime)s - %(message)s'


def setup_logger():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    log_dir = os.path.join(base_dir, 'logs')
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    root_logger = logging.getLogger()

    # Guard: skip if already configured
    if root_logger.handlers:
        return root_logger

    root_logger.setLevel(logging.INFO)

    log_formatter = logging.Formatter(LOG_FORMAT)

    # Console Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(log_formatter)
    root_logger.addHandler(console_handler)

    # App log — 10MB, 10 backups (retention ~100MB)
    file_handler = RotatingFileHandler(
        os.path.join(log_dir, 'app.log'),
        maxBytes=10 * 1024 * 1024,
        backupCount=10,
    )
    file_handler.setFormatter(log_formatter)
    root_logger.addHandler(file_handler)

    # Dedicated audit log file — separate from app logs for easy querying
    audit_handler = RotatingFileHandler(
        os.path.join(log_dir, 'audit.log'),
        maxBytes=10 * 1024 * 1024,
        backupCount=20,
    )
    audit_formatter = logging.Formatter(AUDIT_LOG_FORMAT)
    audit_handler.setFormatter(audit_formatter)
    audit_handler.addFilter(lambda record: 'AUDIT' in record.getMessage())
    root_logger.addHandler(audit_handler)

    return root_logger


# Initialize once when imported
logger = setup_logger()
