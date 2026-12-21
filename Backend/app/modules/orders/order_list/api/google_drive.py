import io
import os
from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials as UserCredentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload

from app.modules.orders.order_list.config import (
    CREDENTIALS_FILE,
    DRIVE_TOKEN_FILE,
    ORDER_DRIVE_FOLDER_ID,
    UNMATCHED_FOLDER_NAME,
)

DRIVE_SCOPES = ['https://www.googleapis.com/auth/drive']

FOLDER_MIME_TYPE = 'application/vnd.google-apps.folder'
PDF_MIME_TYPE = 'application/pdf'

_google_drive_service = None


def get_google_drive_service():
    """
    Initializes and returns the Google Drive v3 service.
    Prefers OAuth 2.0 user credentials (DRIVE_TOKEN_FILE) so uploads use the user's own
    Google Drive storage quota (required for personal @gmail.com My Drive folders).
    Falls back to Service Account credentials (CREDENTIALS_FILE) for Shared Drives.
    """
    global _google_drive_service

    if os.path.exists(DRIVE_TOKEN_FILE):
        try:
            creds = UserCredentials.from_authorized_user_file(DRIVE_TOKEN_FILE, DRIVE_SCOPES)
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
                try:
                    with open(DRIVE_TOKEN_FILE, 'w', encoding='utf-8') as token_f:
                        token_f.write(creds.to_json())
                except OSError:
                    pass  # Read-only mount is fine; access token refreshes in memory
            if creds and creds.valid:
                _google_drive_service = build('drive', 'v3', credentials=creds)
                return _google_drive_service
        except Exception as e:
            print(f"ERROR: Failed to initialize Google Drive service with OAuth token '{DRIVE_TOKEN_FILE}': {e}")
            return None

    if _google_drive_service is None:
        try:
            print("Initializing Google Drive service with Service Account...")
            credentials = service_account.Credentials.from_service_account_file(
                CREDENTIALS_FILE,
                scopes=DRIVE_SCOPES,
            )
            _google_drive_service = build('drive', 'v3', credentials=credentials)
            print("Google Drive service initialized successfully.")
        except FileNotFoundError:
            print(f"ERROR: Credentials file not found at '{CREDENTIALS_FILE}'.")
            _google_drive_service = None
        except Exception as e:
            print(f"ERROR: Failed to initialize Google Drive service: {e}")
            _google_drive_service = None
    return _google_drive_service


def _escape_drive_query_value(value):
    """Escapes single quotes and backslashes for Google Drive API q-strings."""
    return str(value).replace("\\", "\\\\").replace("'", "\\'")


def sanitize_folder_name(name):
    """Cleans folder names to avoid invalid path characters."""
    cleaned = str(name).strip().replace('/', '-').replace('\\', '-')
    return cleaned or 'Unknown'


def get_or_create_folder(service, name, parent_id, cache=None):
    """
    Finds an existing folder by exact name under parent_id, or creates it if missing.
    Uses an optional dict cache keyed by (parent_id, name) to minimize API calls.
    """
    safe_name = sanitize_folder_name(name)
    cache_key = (parent_id, safe_name)
    if cache is not None and cache_key in cache:
        return cache[cache_key]

    escaped_name = _escape_drive_query_value(safe_name)
    query = (
        f"name = '{escaped_name}' and "
        f"'{parent_id}' in parents and "
        f"mimeType = '{FOLDER_MIME_TYPE}' and "
        f"trashed = false"
    )

    try:
        response = service.files().list(
            q=query,
            spaces='drive',
            fields='files(id, name)',
            pageSize=1,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute()
        files = response.get('files', [])
        if files:
            folder_id = files[0]['id']
            if cache is not None:
                cache[cache_key] = folder_id
            return folder_id

        metadata = {
            'name': safe_name,
            'mimeType': FOLDER_MIME_TYPE,
            'parents': [parent_id],
        }
        created = service.files().create(
            body=metadata,
            fields='id',
            supportsAllDrives=True,
        ).execute()
        folder_id = created['id']
        if cache is not None:
            cache[cache_key] = folder_id
        return folder_id
    except HttpError as error:
        print(f"Drive API error while getting/creating folder '{safe_name}': {error}")
        raise


def ensure_order_folders(service, date_folder_name, platform, order_number, root_folder_id=ORDER_DRIVE_FOLDER_ID, cache=None):
    """
    Ensures the folder tree exists:
      <root>/<date_folder_name>/<platform>/<order_number>
    Both packing slips and shipping labels are stored directly inside <order_number>.
    Returns a dict with folder IDs for date, platform, and order.
    """
    date_id = get_or_create_folder(service, date_folder_name, root_folder_id, cache=cache)
    platform_id = get_or_create_folder(service, platform, date_id, cache=cache)
    order_id = get_or_create_folder(service, order_number, platform_id, cache=cache)
    return {
        'date_id': date_id,
        'platform_id': platform_id,
        'order_id': order_id,
    }


def ensure_unmatched_folder(service, date_folder_name, root_folder_id=ORDER_DRIVE_FOLDER_ID, cache=None):
    """Ensures <root>/<date_folder_name>/_Unmatched exists and returns its folder ID."""
    date_id = get_or_create_folder(service, date_folder_name, root_folder_id, cache=cache)
    return get_or_create_folder(service, UNMATCHED_FOLDER_NAME, date_id, cache=cache)


def create_order_folders_for_dataframe(service, dataframe, date_folder_name, root_folder_id=ORDER_DRIVE_FOLDER_ID):
    """
    Creates the Drive folder tree for every unique (Platform, Order Number) in the Order List DataFrame.
    Returns a summary dict with created/ensured count and any errors.
    """
    summary = {'orders_processed': 0, 'errors': []}
    if dataframe is None or dataframe.empty:
        return summary

    cache = {}
    seen = set()
    for _, row in dataframe.iterrows():
        platform = str(row.get('Platform', '')).strip() or 'Other'
        order_number = str(row.get('Order Number', '')).strip().lstrip('#')
        if not order_number:
            continue
        key = (platform, order_number)
        if key in seen:
            continue
        seen.add(key)

        try:
            ensure_order_folders(
                service,
                date_folder_name=date_folder_name,
                platform=platform,
                order_number=order_number,
                root_folder_id=root_folder_id,
                cache=cache,
            )
            summary['orders_processed'] += 1
        except Exception as e:
            err = f"Failed to create Drive folder for {platform} / {order_number}: {e}"
            print(err)
            summary['errors'].append(err)

    return summary


def upload_pdf_bytes(service, pdf_bytes, filename, parent_folder_id):
    """
    Uploads a PDF (as bytes) to parent_folder_id. If a file with the same name already exists
    in that folder, updates its contents in-place so the Drive file ID & link stay stable.
    Returns dict: {'file_id': str, 'name': str, 'web_view_link': str}.
    """
    safe_filename = sanitize_folder_name(filename)
    escaped_name = _escape_drive_query_value(safe_filename)
    query = (
        f"name = '{escaped_name}' and "
        f"'{parent_folder_id}' in parents and "
        f"trashed = false"
    )

    media = MediaIoBaseUpload(io.BytesIO(pdf_bytes), mimetype=PDF_MIME_TYPE, resumable=False)

    try:
        existing = service.files().list(
            q=query,
            spaces='drive',
            fields='files(id, name, webViewLink)',
            pageSize=1,
            supportsAllDrives=True,
            includeItemsFromAllDrives=True,
        ).execute().get('files', [])

        if existing:
            file_id = existing[0]['id']
            updated = service.files().update(
                fileId=file_id,
                media_body=media,
                fields='id, name, webViewLink',
                supportsAllDrives=True,
            ).execute()
            return {
                'file_id': updated['id'],
                'name': updated.get('name', safe_filename),
                'web_view_link': updated.get('webViewLink') or f"https://drive.google.com/file/d/{updated['id']}/view",
            }

        metadata = {
            'name': safe_filename,
            'parents': [parent_folder_id],
        }
        created = service.files().create(
            body=metadata,
            media_body=media,
            fields='id, name, webViewLink',
            supportsAllDrives=True,
        ).execute()
        return {
            'file_id': created['id'],
            'name': created.get('name', safe_filename),
            'web_view_link': created.get('webViewLink') or f"https://drive.google.com/file/d/{created['id']}/view",
        }
    except HttpError as error:
        print(f"Drive API error uploading '{safe_filename}': {error}")
        raise
