from service.laporan_service import LaporanService
from datetime import datetime, timezone, timedelta
from utils.logger import logger
from config.settings import settings
import os
import time


class Scheduler:
    @staticmethod
    def keep_supabase_alive():
        """Query super ringan secara berkala supaya Supabase free-tier tidak
        di-pause otomatis karena idle (Supabase pause project setelah ~7 hari
        tanpa aktivitas database)."""
        from app import app

        with app.app_context():
            try:
                from config.supabase_client import supabase_admin
                supabase_admin.table(settings.SCHEDULER_KEEPALIVE_TABLE)\
                    .select('*')\
                    .limit(1)\
                    .execute()
                logger.info("Supabase keep-alive ping OK")
            except Exception as e:
                logger.error(f"Supabase keep-alive gagal: {e}")

    @staticmethod
    def create_laporan_bulanan():
        # Import here to avoid circular import; get app for context
        from app import app

        with app.app_context():
            today = datetime.now(timezone.utc)

            first_day_of_this_month = today.replace(day=1)
            last_day_last_month = first_day_of_this_month - timedelta(days=1)
            first_day_last_month = last_day_last_month.replace(day=1)

            nama_bulan = first_day_last_month.strftime('%B %Y')
            judul = f"Laporan Otomatis Bulan {nama_bulan}"
            catatan = f"Ini laporan otomatis yang dibuat pada tanggal {today.strftime('%Y-%m-%d %H:%M:%S')}"

            try:
                result = LaporanService.create_laporan(
                    first_day_last_month.strftime('%Y-%m-%d'),
                    last_day_last_month.strftime('%Y-%m-%d'),
                    judul_laporan=judul,
                    catatan_laporan=catatan,
                    jenis_laporan='Bulanan'
                )
                logger.info(f"Laporan berhasil dibuat: {result}")

                # Send email notification
                try:
                    from service.email_service import EmailService
                    email_svc = EmailService()
                    laporan_data = {
                        'judul_laporan': judul,
                        'catatan_laporan': catatan,
                        'jenis_laporan': 'Bulanan',
                        'start_date': first_day_last_month.strftime('%Y-%m-%d'),
                        'end_date': last_day_last_month.strftime('%Y-%m-%d'),
                    }
                    body = email_svc.body_laporan_email(laporan_data)
                    recipients = email_svc.get_recipient_email()
                    if recipients:
                        for recipient in recipients:
                            email_svc.send_email(recipient, f"Laporan Koperasi - {nama_bulan}", body, content_type='html')
                            logger.info(f"Email sent to {recipient}")
                except Exception as email_err:
                    logger.error(f"Email gagal dikirim: {email_err}")

                # Export Excel and upload to GDrive
                if isinstance(result, dict) and 'id_laporan' in result:
                    export_result = LaporanService.export_existing(result['id_laporan'])
                    if isinstance(export_result, dict) and 'file_path' in export_result:
                        file_path = export_result['file_path']
                        logger.info(f"Excel exported: {file_path}")

                        # Upload to Google Drive with retry
                        if settings.GDRIVE_FOLDER_ID:
                            MAX_RETRIES = settings.GDRIVE_UPLOAD_MAX_RETRIES
                            last_error = None
                            uploaded = False

                            for attempt in range(1, MAX_RETRIES + 1):
                                try:
                                    from jobs.gdrive import GDriveService
                                    drive = GDriveService()
                                    file_id = drive.upload_file(
                                        file_path,
                                        folder_id=settings.GDRIVE_FOLDER_ID
                                    )
                                    logger.info(f"Uploaded to GDrive (attempt {attempt}): {file_id}")
                                    uploaded = True
                                    try:
                                        os.remove(file_path)
                                        logger.info(f"File lokal dihapus setelah upload: {file_path}")
                                    except Exception as rm_err:
                                        logger.warning(f"Gagal hapus file lokal: {rm_err}")
                                    break
                                except Exception as upload_err:
                                    last_error = upload_err
                                    logger.warning(f"GDrive upload attempt {attempt}/{MAX_RETRIES} gagal: {upload_err}")
                                    if attempt < MAX_RETRIES:
                                        wait = 2 ** attempt
                                        logger.info(f"Retry dalam {wait} detik...")
                                        time.sleep(wait)

                            if not uploaded:
                                logger.error(f"GDrive upload gagal setelah {MAX_RETRIES} percobaan: {last_error}")
                                try:
                                    from service.email_service import EmailService
                                    email_svc = EmailService()
                                    alert_context = {
                                        'max_retries': MAX_RETRIES,
                                        'judul_laporan': judul,
                                        'file_path': file_path,
                                        'last_error': str(last_error),
                                        'timestamp': today.strftime('%Y-%m-%d %H:%M:%S UTC'),
                                    }
                                    body = email_svc.body_gdrive_alert_email(alert_context)
                                    recipients = email_svc.get_recipient_email()
                                    if recipients:
                                        for recipient in recipients:
                                            email_svc.send_email(recipient, f"[ALERT] GDrive Upload Gagal - {nama_bulan}", body, content_type='html')
                                            logger.info(f"Alert email sent to {recipient}")
                                except Exception as alert_err:
                                    logger.error(f"Gagal mengirim alert email: {alert_err}")
                    else:
                        logger.warning(f"Export gagal: {export_result}")
            except Exception as e:
                logger.error(f"Error creating laporan: {e}")
