import os
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.modules.orders.order_list.config import CREDENTIALS_FILE

# --- Google Sheets Service Setup ---
_google_sheets_service = None # Use a private variable

def get_google_sheets_service():
    """Initializes and returns the googleapiclient Sheets service using Service Account credentials."""
    global _google_sheets_service
    if _google_sheets_service is None:
        try:
            print("Initializing Google Sheets service with Service Account...")
            credentials = service_account.Credentials.from_service_account_file(
                CREDENTIALS_FILE,
                # Need scopes for reading (lookup) and writing (daily sheets)
                scopes=['https://www.googleapis.com/auth/spreadsheets.readonly', 'https://www.googleapis.com/auth/spreadsheets']
            )
            _google_sheets_service = build('sheets', 'v4', credentials=credentials)
            print("Google Sheets service initialized successfully.")
        except FileNotFoundError:
            print(f"ERROR: Credentials file not found at '{CREDENTIALS_FILE}'.")
            _google_sheets_service = None
        except Exception as e:
            print(f"ERROR: Failed to initialize Google Sheets service: {e}")
            print("Please ensure you have a valid 'credentials.json' Service Account key file and have enabled the Google Sheets API.")
            _google_sheets_service = None
    return _google_sheets_service

def get_sheet_id_by_name(service, spreadsheet_id, sheet_name):
    """Gets the sheet ID for a given sheet name."""
    try:
        spreadsheet_metadata = service.spreadsheets().get(
            spreadsheetId=spreadsheet_id,
            fields='sheets.properties'
        ).execute()
        for sheet in spreadsheet_metadata.get('sheets', []):
            if sheet['properties'].get('title') == sheet_name:
                return sheet['properties'].get('sheetId')
        print(f"Sheet '{sheet_name}' not found.")
        return None
    except HttpError as error:
        print(f"An API error occurred while checking for sheet '{sheet_name}': {error}")
        return None
    except Exception as e:
        print(f"An unexpected error occurred while checking for sheet '{sheet_name}': {e}")
        return None

def get_sheet_name_by_id(service, spreadsheet_id, sheet_id):
    try:
        spreadsheet_metadata = service.spreadsheets().get(spreadsheetId=spreadsheet_id, fields='sheets.properties').execute()
        target_sheet_id_int = int(sheet_id)
        for sheet in spreadsheet_metadata.get('sheets', []):
            if sheet['properties'].get('sheetId') == target_sheet_id_int: return sheet['properties'].get('title')
        print(f"Sheet with ID '{sheet_id}' not found.")
        return None
    except (ValueError, HttpError) as e: print(f"API/value error checking for sheet ID '{sheet_id}': {e}"); return None
    except Exception as e: print(f"Unexpected error checking for sheet ID '{sheet_id}': {e}"); return None


def create_sheet(service, spreadsheet_id, sheet_name):
    """Creates a new sheet with the given name and returns its ID."""
    try:
        print(f"Creating new sheet: '{sheet_name}'...")
        request_body = {
            'requests': [{
                'addSheet': {
                    'properties': {
                        'title': sheet_name
                    }
                }
            }]
        }
        response = service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body=request_body
        ).execute()

        added_sheet = response.get('replies', [])[0].get('addSheet', {})
        if added_sheet:
            new_sheet_id = added_sheet['properties']['sheetId']
            print(f"Successfully created sheet '{sheet_name}' with ID: {new_sheet_id}")
            return new_sheet_id
        else:
            print(f"Error: addSheet request did not return sheet properties.")
            return None

    except HttpError as error:
        print(f"An API error occurred while creating sheet '{sheet_name}': {error}")
        if error.resp.status == 400 and 'already exists' in str(error):
             print("Sheet creation failed because a sheet with that name already exists.")
        return None
    except Exception as e:
        print(f"An unexpected error occurred while creating sheet '{sheet_name}': {e}")
        return None

def read_sheet_data(service, spreadsheet_id, range_name):
    """Reads data from a specified range in a Google Sheet."""
    try:
        print(f"Reading data from spreadsheet '{spreadsheet_id}' range '{range_name}'...")
        result = service.spreadsheets().values().get(
            spreadsheetId=spreadsheet_id,
            range=range_name,
            valueRenderOption='UNFORMATTED_VALUE'
        ).execute()
        values = result.get('values', [])
        print(f"Read {len(values)} rows from '{range_name}'.")
        return values # Returns a list of lists
    except HttpError as error:
        print(f"An API error occurred while reading sheet data from range '{range_name}': {error}")
        return None
    except Exception as e:
        print(f"An unexpected error occurred while reading sheet data from range '{range_name}': {e}")
        return None

# --- ADD THIS NEW FUNCTION TO google_sheets_api.py ---
def update_sheet_data(service, spreadsheet_id, range_name, data_rows):
    """Updates a specific range of cells. Expects data_rows to be a list of lists."""
    try:
        # --- START OF DEBUG PRINTS ---
        print("\n--- DEBUGGING inside update_sheet_data function ---")
        print(f"DEBUG: Received spreadsheet_id: {spreadsheet_id}")
        print(f"DEBUG: Received range_name: '{range_name}'")
        if data_rows:
            print(f"DEBUG: Received {len(data_rows)} rows of data.")
            print(f"DEBUG: The first data row has {len(data_rows[0])} columns.")
        else:
            print("DEBUG: Received NO data rows.")
        print("--- END OF DEBUG PRINTS ---\n")
        # --- END OF DEBUG PRINTS ---
        
        body = {'values': data_rows}
        result = service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=range_name,
            valueInputOption='USER_ENTERED',
            body=body
        ).execute()
        print(f"Updated {result.get('updatedCells')} cells at range {range_name}.")
        return True
    except HttpError as error:
        print(f"An API error occurred while updating data: {error}")
        return False
    except Exception as e:
        print(f"An unexpected error occurred while updating data: {e}")
        return False
    
# --- Helper Functions for A1 Notation (Needed for formatting requests) ---

def col_index_to_letter(col_index):
    """Converts a 0-based column index to a column letter (e.g., 0 -> 'A', 25 -> 'Z', 26 -> 'AA')."""
    letter = ''
    while col_index >= 0:
        letter = chr(col_index % 26 + ord('A')) + letter
        col_index = col_index // 26 - 1
    return letter

def colrow_to_a1(col_index, row_index):
    """Converts 0-based column and row indices to A1 notation (e.g., (0, 0) -> 'A1', (3, 1) -> 'D2')."""
    return f"{col_index_to_letter(col_index)}{row_index + 1}"