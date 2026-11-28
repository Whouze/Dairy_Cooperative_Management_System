import requests
import threading

from config.settings import settings
from config.supabase_client import supabase_service
from utils.logger import logger


class EmailService:
    def __init__(self):
        self.resend_api_key = settings.RESEND_API_KEY
        self.from_email = settings.RESEND_FROM_EMAIL

    def _do_send(self, recipient_email: str, subject: str, body: str, content_type: str = 'plain'):
        """Send email via Resend API (runs in background thread)."""
        try:
            payload = {
                'from': self.from_email,
                'to': [recipient_email],
                'subject': subject,
            }
            if content_type == 'html':
                payload['html'] = body
            else:
                payload['text'] = body

            resp = requests.post(
                'https://api.resend.com/emails',
                headers={
                    'Authorization': f'Bearer {self.resend_api_key}',
                    'Content-Type': 'application/json',
                },
                json=payload,
                timeout=10,
            )

            if resp.status_code == 200:
                logger.info(f"Email sent to {recipient_email}")
            else:
                logger.error(f"Resend API error ({resp.status_code}): {resp.text}")
        except Exception as e:
            logger.error(f"Failed to send email to {recipient_email}: {e}")

    def send_email(self, recipient_email: str, subject: str, body: str, content_type: str = 'plain') -> bool:
        """Send email in background thread to prevent blocking the request."""
        try:
            thread = threading.Thread(
                target=self._do_send,
                args=(recipient_email, subject, body, content_type),
                daemon=True,
            )
            thread.start()
            return True
        except Exception as e:
            logger.error(f"Failed to start email thread: {e}")
            return False
    
    def get_recipient_email(self) -> list[str] | None:
        # Fetch all pengurus emails from Supabase
        try:
            response = supabase_service.table('Users')\
                    .select("users_email") \
                    .eq("users_roles_id", 2) \
                    .execute()
            if response.data and len(response.data) > 0:
                email_list = [row['users_email'] for row in response.data]
        
                logger.info(f"Berhasil mengambil {len(email_list)} email pengurus: {email_list}")
                return email_list
            else:
                logger.warning("Recipient email not found in database.")
                return None
        except Exception as e:
            logger.error(f"Failed to fetch recipient email: {e}")
            return None
    
    def body_gdrive_alert_email(self, context: dict) -> str:
        return f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: #c0392b;">&#9888; GDrive Upload Gagal</h2>
            <hr style="border: 1px solid #ddd;">
            <p>Upload laporan ke Google Drive <strong>gagal setelah {context['max_retries']} kali percobaan</strong>.</p>
            <table style="border-collapse: collapse; width: 100%; margin-top: 10px;">
                <tr>
                    <td style="padding: 8px; font-weight: bold;">Laporan</td>
                    <td style="padding: 8px;">{context['judul_laporan']}</td>
                </tr>
                <tr style="background-color: #f9f9f9;">
                    <td style="padding: 8px; font-weight: bold;">File</td>
                    <td style="padding: 8px;">{context['file_path']}</td>
                </tr>
                <tr>
                    <td style="padding: 8px; font-weight: bold;">Error Terakhir</td>
                    <td style="padding: 8px; color: #c0392b;">{context['last_error']}</td>
                </tr>
                <tr style="background-color: #f9f9f9;">
                    <td style="padding: 8px; font-weight: bold;">Waktu</td>
                    <td style="padding: 8px;">{context['timestamp']}</td>
                </tr>
            </table>
            <p style="margin-top: 20px;">File Excel tetap tersimpan di server. Silakan upload manual atau hubungi administrator.</p>
            <p style="color: #7f8c8d; font-size: 12px;">
                Email ini dikirim otomatis oleh sistem Koperasi Susu Nusantara.
            </p>
        </body>
        </html>
        """

    def body_laporan_email(self, laporan_data):
        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: #2c3e50;">{laporan_data['judul_laporan']}</h2>
            <hr style="border: 1px solid #ddd;">
            <table style="border-collapse: collapse; width: 100%; margin-top: 10px;">
                <tr>
                    <td style="padding: 8px; font-weight: bold;">Jenis Laporan</td>
                    <td style="padding: 8px;">{laporan_data['jenis_laporan']}</td>
                </tr>
                <tr style="background-color: #f9f9f9;">
                    <td style="padding: 8px; font-weight: bold;">Periode</td>
                    <td style="padding: 8px;">{laporan_data['start_date']} s/d {laporan_data['end_date']}</td>
                </tr>
                <tr>
                    <td style="padding: 8px; font-weight: bold;">Catatan</td>
                    <td style="padding: 8px;">{laporan_data['catatan_laporan']}</td>
                </tr>
            </table>
            <p style="margin-top: 20px; color: #7f8c8d; font-size: 12px;">
                Email ini dikirim otomatis oleh sistem Koperasi Susu Nusantara.
            </p>
        </body>
        </html>
        """
        return body