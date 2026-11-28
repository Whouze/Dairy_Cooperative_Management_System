import io
import os
from pathlib import Path
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseUpload
from config.settings import settings
from utils.logger import logger

SCOPES = [settings.SCOPE_UPLOAD]
TOKEN_FILE = settings.GDRIVE_TOKEN_FILE
CLIENT_SECRET_FILE = settings.SERVICE_ACCOUNT_FILE


class GDriveService:
    def __init__(self):
        creds = self._resolve_credentials()
        self.service = build('drive', 'v3', credentials=creds)

    @staticmethod
    def _save_credentials(creds):
        token_path = Path(TOKEN_FILE)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding='utf-8')

    @staticmethod
    def _load_credentials():
        if not os.path.exists(TOKEN_FILE):
            return None

        return Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    @staticmethod
    def _refresh_credentials(creds):
        if not (creds and creds.refresh_token):
            return None

        try:
            creds.refresh(Request())
            GDriveService._save_credentials(creds)
            return creds
        except RefreshError as e:
            logger.error(f"Failed to refresh Google Drive OAuth token: {e}")
            return None

    @staticmethod
    def _run_local_oauth_flow():
        if not settings.GDRIVE_ALLOW_LOCAL_OAUTH_FLOW:
            raise RuntimeError(
                "Google Drive OAuth token is missing or cannot be refreshed. "
                "Generate a valid token.json before running in production, "
                "or set GDRIVE_ALLOW_LOCAL_OAUTH_FLOW=True only for local setup."
            )

        flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRET_FILE, SCOPES)
        creds = flow.run_local_server(port=0, open_browser=False)
        GDriveService._save_credentials(creds)
        return creds

    @staticmethod
    def _resolve_credentials():
        creds = GDriveService._load_credentials()
        if creds and creds.valid:
            return creds

        refreshed_creds = GDriveService._refresh_credentials(creds)
        if refreshed_creds and refreshed_creds.valid:
            return refreshed_creds

        return GDriveService._run_local_oauth_flow()

    def upload_file(self, file_path, file_name=None, folder_id=None):
        if not file_name:
            file_name = os.path.basename(file_path)

        file_metadata = {'name': file_name}
        if folder_id:
            file_metadata['parents'] = [folder_id]

        media = MediaFileUpload(
            file_path,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            resumable=False # Ubah ke False untuk file kecil agar lebih stabil
        )

        file = self.service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id'
        ).execute()

        return file.get('id')

    def create_folder(self, folder_name, parent_id=None):
        folder_metadata = {
            'name': folder_name,
            'mimeType': 'application/vnd.google-apps.folder'
        }
        if parent_id:
            folder_metadata['parents'] = [parent_id]

        folder = self.service.files().create(
            body=folder_metadata,
            fields='id'
        ).execute()

        return folder.get('id')

    def upload_from_memory(self, file_bytes: bytes, file_name: str, mimetype: str, folder_id=None):
        """Upload file langsung dari bytes (tanpa simpan ke disk)."""
        file_metadata = {'name': file_name}
        if folder_id:
            file_metadata['parents'] = [folder_id]

        buffer = io.BytesIO(file_bytes)
        media = MediaIoBaseUpload(buffer, mimetype=mimetype, resumable=False)

        file = self.service.files().create(
            body=file_metadata,
            media_body=media,
            fields='id, webViewLink'
        ).execute()

        file_id = file.get('id')

        # Set file jadi public (anyone with link can view)
        self.service.permissions().create(
            fileId=file_id,
            body={
                'type': 'anyone',
                'role': 'reader'
            }
        ).execute()

        # Gunakan link langsung (bisa ditampilkan di <img src="...">)
        direct_url = f"https://lh3.googleusercontent.com/d/{file_id}"

        return file_id, direct_url

    def delete_file(self, file_id: str):
        """Hapus file dari Google Drive berdasarkan ID."""
        try:
            self.service.files().delete(fileId=file_id).execute()
            return True
        except Exception as e:
            logger.error(f"Error deleting file {file_id}: {e}")
            return False
