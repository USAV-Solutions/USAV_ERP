
# order_list.py
import pandas as pd
import re
from datetime import datetime
from googleapiclient.errors import HttpError

from app.modules.orders.order_list.api.google_sheets import read_sheet_data, get_sheet_name_by_id, colrow_to_a1, get_sheet_id_by_name
from app.modules.orders.order_list.config import LOOKUP_SPREADSHEET_ID, LOOKUP_GID

# Define Platform colors for row highlighting
PLATFORM_CELL_COLORS = {
    'Amazon': {'red': 1.0, 'green': 0.6, 'blue': 0.0},        # Orange
    'Amazon-renew': {'red': 1.0, 'green': 0.78, 'blue': 0.4}, # Light Orange
    'eBay-Mekong': {'red': 1.0, 'green': 1.0, 'blue': 0.0},   # Yellow
    'eBay-Dragon': {'red': 1.0, 'green': 0.90, 'blue': 0.4},  # Gold
    'eBay-USAV': {'red': 0.95, 'green': 0.98, 'blue': 0.65},  # Pale Yellow
    'eBay': {'red': 1.0, 'green': 1.0, 'blue': 0.0},          # Yellow (fallback)
    'ECWID': {'red': 0.0, 'green': 1.0, 'blue': 0.0},         # Green
    'Walmart': {'red': 0.6, 'green': 0.4, 'blue': 0.2},       # Brown
    'Shopify': {'red': 0.58, 'green': 0.78, 'blue': 0.95},    # Light Blue
    # 'Other' will not be colored
}


def _resolve_platform(marketplace_name, store_name):
    """
    Resolves Platform from 'Market - Markeplace Name' and 'Market - Store Name' (Col AJ):
      - Amazon, Amazon-renew
      - eBay-Mekong, eBay-Dragon, eBay-USAV
      - ECWID, Walmart, Shopify, Other
    """
    mkt = str(marketplace_name).strip().lower() if pd.notna(marketplace_name) else ''
    store = str(store_name).strip().lower() if pd.notna(store_name) else ''

    if 'amazon' in store or 'amazon' in mkt:
        if 'renew' in store:
            return 'Amazon-renew'
        return 'Amazon'

    if 'ebay' in store or 'ebay' in mkt or 'mekong' in store or 'dragon' in store:
        if 'mekong' in store:
            return 'eBay-Mekong'
        if 'dragon' in store:
            return 'eBay-Dragon'
        return 'eBay-USAV'

    if 'ecwid' in store or 'ecwid' in mkt:
        return 'ECWID'
    if 'walmart' in store or 'walmart' in mkt:
        return 'Walmart'
    if 'shopify' in store or 'shopify' in mkt:
        return 'Shopify'

    return 'Other'

def _prepend_apostrophe_if_needed(value):
    """Prepends an apostrophe if the value is not empty, to ensure text formatting."""
    s_value = str(value).strip()
    if s_value:
        return f"\'{s_value}"
    return ''

def _normalize_lookup_text(text):
    """Normalizes item title/alias for resilient case-insensitive matching."""
    if not isinstance(text, str):
        return ''
    text = text.lower()
    text = re.sub(r'[^\w\s-]', '', text)
    return re.sub(r'\s+', ' ', text).strip()


def _find_usav_sku(item_name, lookup_data):
    """
    Searches for an item name in the lookup data (range B:R) and returns the corresponding USAV SKU.
    Range B:R is 0-indexed as:
      - index 0: Column B (Item Title)
      - index 3: Column E (USAV SKU)
      - index 16: Column R (Aliases, optionally delimited by newline, comma, or semicolon)
    """
    if not isinstance(item_name, str) or not item_name.strip():
        return ''

    search_exact = item_name.strip()
    search_norm = _normalize_lookup_text(search_exact)

    for row in lookup_data:
        item_title = str(row[0]).strip() if len(row) > 0 and row[0] is not None else ''
        usav_sku = str(row[3]).strip() if len(row) > 3 and row[3] is not None else ''
        item_aliases_raw = str(row[16]).strip() if len(row) > 16 and row[16] is not None else ''

        if not usav_sku:
            continue

        if search_exact == item_title or (search_norm and search_norm == _normalize_lookup_text(item_title)):
            return usav_sku

        if item_aliases_raw:
            aliases = [a.strip() for a in re.split(r'[\n,;]+', item_aliases_raw) if a.strip()]
            for alias in aliases:
                if search_exact == alias or (search_norm and search_norm == _normalize_lookup_text(alias)):
                    return usav_sku

    return ''

# --- Data Transformation Logic ---
def transform_order_list_data(df, service):
    """Transforms the input DataFrame for the daily Order List sheet."""
    # --- Load Lookup Data ---
    try:
        print(f"Attempting to read USAV SKU lookup data from spreadsheet '{LOOKUP_SPREADSHEET_ID}', GID '{LOOKUP_GID}'...")
        lookup_sheet_name = get_sheet_name_by_id(service, LOOKUP_SPREADSHEET_ID, LOOKUP_GID)
        if not lookup_sheet_name:
            print(f"ERROR: Could not find sheet name for GID {LOOKUP_GID}. Cannot perform SKU lookup.")
            lookup_data = []
        else:
            # Read the entire sheet B:R
            range_name = f"'{lookup_sheet_name}'!B:R"
            lookup_data = read_sheet_data(service, LOOKUP_SPREADSHEET_ID, range_name)
            if not lookup_data:
                print("Warning: No data found in the lookup sheet range. USAV SKU lookup will not work.")
                lookup_data = []
            else:
                # remove header row
                lookup_data = lookup_data[1:]

    except Exception as e:
        print(f"An error occurred reading the USAV SKU lookup sheet: {e}")
        lookup_data = []


    required_input_cols = {
        'Market - Markeplace Name': '', 'Market - Store Name': '', 'Order - Number': '', 'Bill To - Name': '',
        'Item - Name': '', 'Item - Qty': 0, 'Date - Ship By Date': '', 'Item - SKU': ''
    }
    cleaned_df = pd.DataFrame()
    for required_col, default_value in required_input_cols.items():
        matching_col = next((c for c in df.columns if isinstance(c, str) and c.strip().lower() == required_col.strip().lower()), None)
        if matching_col is None:
            cleaned_df[required_col] = default_value
        else:
             cleaned_df[required_col] = df[matching_col]

    cleaned_df['Item - Qty'] = pd.to_numeric(cleaned_df['Item - Qty'], errors='coerce')
    cleaned_df = cleaned_df[cleaned_df['Item - Qty'] > 0]
    if cleaned_df.empty: # Check after first filter
        final_cols = ['Platform', 'Order Number', 'Buyer Name', 'Item title', 'USAV SKU', 'Quantity', 'Ship by date', 'Item Number', 'Tracking', 'Condition', 'Note']
        print("No data left after 0 Quantity filter. Returning empty Order List DataFrame.")
        return pd.DataFrame(columns=final_cols)

    cleaned_df['Item - Qty'] = cleaned_df['Item - Qty'].astype(int)

    cleaned_df['Item - Name'] = cleaned_df['Item - Name'].fillna('').astype(str)
    cleaned_df = cleaned_df[~cleaned_df['Item - Name'].str.contains("Repair Service", case=False, na=False)]

    if cleaned_df.empty:
        final_cols = ['Platform', 'Order Number', 'Buyer Name', 'Item title', 'USAV SKU', 'Quantity', 'Ship by date', 'Item Number', 'Tracking', 'Condition', 'Note']
        print("No data left after Repair Service filter. Returning empty Order List DataFrame.")
        return pd.DataFrame(columns=final_cols)

    cleaned_df = cleaned_df.reset_index(drop=True)

    transformed_df = pd.DataFrame()
    transformed_df['Platform'] = [
        _resolve_platform(mkt, store)
        for mkt, store in zip(cleaned_df['Market - Markeplace Name'], cleaned_df['Market - Store Name'])
    ]
    transformed_df['Order Number'] = cleaned_df['Order - Number'].astype(str).str.strip()
    transformed_df['Buyer Name'] = cleaned_df['Bill To - Name'].fillna('').astype(str).str.strip()
    
    # --- CORRECTED LOGIC ---
    # 1. Set the plain text item title first.
    transformed_df['Item title'] = cleaned_df['Item - Name'].fillna('').astype(str).str.strip()

    # 2. Perform the SKU lookup using the direct search function
    print("Performing SKU lookup...")
    transformed_df['USAV SKU'] = transformed_df['Item title'].apply(lambda x: _find_usav_sku(x, lookup_data))
    print("SKU lookup results:", transformed_df['USAV SKU'].tolist())
    transformed_df['USAV SKU'] = pd.to_numeric(transformed_df['USAV SKU'], errors='coerce')


    # 3. Create the other columns.
    item_number_series = cleaned_df['Item - SKU'].fillna('').astype(str).str.strip()
    transformed_df['Item Number'] = item_number_series.apply(_prepend_apostrophe_if_needed)
    transformed_df['Quantity'] = cleaned_df['Item - Qty'].astype(int)
    transformed_df['Ship by date'] = cleaned_df['Date - Ship By Date'].fillna('').astype(str).str.split(' ').str[0].str[:10]
    transformed_df['Tracking'] = ''
    transformed_df['Condition'] = 'USED'
    transformed_df['Note'] = ''

    # 4. Now that the lookup is done, create the hyperlink for Amazon items.
    print("DEBUG: Preparing to create hyperlinks for Amazon items.")
    def create_amazon_link(row):
        item_title = str(row["Item title"]).replace('"', '""').replace('\r', ' ').replace('\n', ' ').strip()
        item_number = str(row["Item Number"]).lstrip("'").strip()
        if item_number:
            link = f'=HYPERLINK("https://www.amazon.com/gp/product/{item_number}"; "{item_title}")'
            return link
        return row["Item title"]

    amazon_mask = transformed_df['Platform'].isin(['Amazon', 'Amazon-renew'])
    transformed_df.loc[amazon_mask, 'Item title'] = transformed_df[amazon_mask].apply(create_amazon_link, axis=1)
    # --- END OF CORRECTION ---

    final_output_columns_order = [
        'Platform', 'Order Number', 'Buyer Name', 'Item title',
        'USAV SKU', 'Quantity', 'Ship by date', 'Item Number', 'Tracking',
        'Condition', 'Note'
    ]
    transformed_df = transformed_df.reindex(columns=final_output_columns_order)
    print(f"Transformation complete for Order List. Resulting DataFrame shape: {transformed_df.shape}")
    return transformed_df

# --- Google Sheets Writing Logic (Updated for platform row colors) ---
def write_order_list_data_to_sheet(service, spreadsheet_id, sheet_name, sheet_id, dataframe):
    try:
        if sheet_id is None:
            sheet_id = get_sheet_id_by_name(service, spreadsheet_id, sheet_name)
            if sheet_id is None:
                 print(f"Error: Cannot write Order List data. Sheet ID for '{sheet_name}' is None and could not be retrieved.")
                 return False

        if dataframe.empty:
            print(f"No data rows to write to '{sheet_name}' after filtering. Writing headers only.")
            values_to_write = [dataframe.columns.tolist()]
        else:
            # Important: Must convert DataFrame to list of lists for writing
            values_to_write = [dataframe.columns.tolist()] + dataframe.fillna('').values.tolist()

        clear_requests = [{'updateCells': {'range': {'sheetId': sheet_id, 'startRowIndex': 0, 'endRowIndex': 10000}, 'fields': '*'}}]
        service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={'requests': clear_requests}).execute()
        print(f"Cleared sheet '{sheet_name}' (ID: {sheet_id}).")

        body = {'values': values_to_write}
        range_to_write = f"\'{sheet_name}'!A1"
        result = service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id, range=range_to_write,
            valueInputOption='USER_ENTERED', body=body
        ).execute()
        print(f"Wrote {result.get('updatedCells')} cells starting at {result.get('updatedRange')} to '{sheet_name}'.")

        requests = []
        total_rows_written = len(values_to_write)
        start_data_row_index_0based = 1

        # Always apply header formatting if headers are written
        if total_rows_written > 0 and (not dataframe.empty or dataframe.columns.any()):
             num_cols_to_format = len(dataframe.columns) if not dataframe.empty else len(values_to_write[0])
             header_range = {
                 'sheetId': sheet_id, 'startRowIndex': 0, 'endRowIndex': 1,
                 'startColumnIndex': 0, 'endColumnIndex': num_cols_to_format
             }
             requests.append({'repeatCell': {'range': header_range, 'cell': {'userEnteredFormat': {'backgroundColor': {'red': 0.2, 'green': 0.2, 'blue': 0.2}, 'textFormat': {'foregroundColor': {'red': 1.0, 'green': 1.0, 'blue': 1.0}, 'bold': True}}}, 'fields': 'userEnteredFormat(backgroundColor,textFormat)'}})

        if not dataframe.empty and total_rows_written > 1:
             full_data_plus_header_range = {'sheetId': sheet_id, 'startRowIndex': 0, 'endRowIndex': total_rows_written, 'startColumnIndex': 0, 'endColumnIndex': len(dataframe.columns)}
             data_only_range = {'sheetId': sheet_id, 'startRowIndex': start_data_row_index_0based, 'endRowIndex': total_rows_written, 'startColumnIndex': 0, 'endColumnIndex': len(dataframe.columns)}
             platform_col_idx = dataframe.columns.get_loc('Platform') # Find Platform column index

             col_widths = {
                'Platform': 100, 'Order Number': 120, 'Buyer Name': 150, 'Item title': 300,
                'USAV SKU': 120, 'Quantity': 60, 'Ship by date': 100, 'Item Number': 120,
                'Tracking': 150, 'Condition': 80, 'Note': 150
             }
             for col_name, width in col_widths.items():
                 try:
                     col_idx = dataframe.columns.get_loc(col_name)
                     requests.append({'updateDimensionProperties': {'range': {'sheetId': sheet_id, 'dimension': 'COLUMNS', 'startIndex': col_idx, 'endIndex': col_idx + 1}, 'properties': {'pixelSize': width}, 'fields': 'pixelSize'}})
                 except KeyError: print(f"Column '{col_name}' not found for width. Skipping.")

             requests.append({'updateBorders': {'range': full_data_plus_header_range, 'top': {'style': 'SOLID'}, 'bottom': {'style': 'SOLID'}, 'left': {'style': 'SOLID'}, 'right': {'style': 'SOLID'}, 'innerHorizontal': {'style': 'SOLID'}, 'innerVertical': {'style': 'SOLID'}}})

             platform_options = ['Amazon', 'Amazon-renew', 'eBay-Mekong', 'eBay-Dragon', 'eBay-USAV', 'ECWID', 'Walmart', 'Shopify', 'Other']
             condition_options = ['NEW', 'USED', 'PARTS']
             try:
                requests.append({"setDataValidation": {"range": {"sheetId": sheet_id, "startRowIndex": start_data_row_index_0based, "endRowIndex": total_rows_written, "startColumnIndex": platform_col_idx, "endColumnIndex": platform_col_idx + 1}, "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": val} for val in platform_options]}, "strict": True, "showCustomUi": True,}}})
             except KeyError: print("Platform column not found for validation. Skipping.")
             try:
                condition_col_idx = dataframe.columns.get_loc('Condition')
                requests.append({"setDataValidation": {"range": {"sheetId": sheet_id, "startRowIndex": start_data_row_index_0based, "endRowIndex": total_rows_written, "startColumnIndex": condition_col_idx, "endColumnIndex": condition_col_idx + 1}, "rule": {"condition": {"type": "ONE_OF_LIST", "values": [{"userEnteredValue": val} for val in condition_options]}, "strict": True, "showCustomUi": True,}}})
             except KeyError: print("Condition column not found for validation. Skipping.")

             try: # Quantity > 1 highlight
                qty_col_idx = dataframe.columns.get_loc('Quantity')
                formula_a1_qty = colrow_to_a1(qty_col_idx, start_data_row_index_0based)
                requests.append({"addConditionalFormatRule": {"rule": {"ranges": [data_only_range], "booleanRule": {"condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": f'=${formula_a1_qty} > 1'}]}, "format": {'backgroundColor': {'red': 1, 'green': 1, 'blue': 0.8}}}}, "index": 0}})
             except KeyError: print("Quantity column not for conditional formatting. Skipping.")

             # Condition column coloring
             condition_colors_map = {'USED': {'red': 0.8, 'green': 1, 'blue': 0.8}, 'NEW': {'red': 1, 'green': 0.8, 'blue': 0.8}, 'PARTS': {'red': 0.8, 'green': 0.8, 'blue': 1}}
             try:
                condition_col_idx = dataframe.columns.get_loc('Condition')
                # Define the range for ONLY the condition column data cells
                condition_cell_range = {"sheetId": sheet_id, "startRowIndex": start_data_row_index_0based, "endRowIndex": total_rows_written, "startColumnIndex": condition_col_idx, "endColumnIndex": condition_col_idx + 1}
                for condition_val, color in condition_colors_map.items():
                    formula_a1_cond = colrow_to_a1(condition_col_idx, start_data_row_index_0based)
                    requests.append({"addConditionalFormatRule": {"rule": {"ranges": [condition_cell_range], "booleanRule": {"condition": {"type": "CUSTOM_FORMULA", "values": [{"userEnteredValue": f'=${formula_a1_cond}="{condition_val}"'}]}, "format": {"backgroundColor": color}}}}})
             except KeyError: print("Condition column not found for color conditional formatting. Skipping.")

            # --- Platform CELL Coloring (Column A only) ---
             try:
                # platform_col_idx is already defined
                # Define the range for ONLY the platform column data cells
                platform_cell_range = {"sheetId": sheet_id, "startRowIndex": start_data_row_index_0based, "endRowIndex": total_rows_written, "startColumnIndex": platform_col_idx, "endColumnIndex": platform_col_idx + 1}
                for platform_name, color in PLATFORM_CELL_COLORS.items():
                    formula_a1_platform = colrow_to_a1(platform_col_idx, start_data_row_index_0based)
                    requests.append({
                        "addConditionalFormatRule": {
                            "rule": {
                                "ranges": [platform_cell_range], # Apply to Platform column cells only
                                "booleanRule": {
                                    "condition": {
                                        "type": "CUSTOM_FORMULA",
                                        "values": [{"userEnteredValue": f'=${formula_a1_platform}="{platform_name}"'}]
                                    },
                                    "format": {"backgroundColor": color}
                                }
                            }
                        }
                    })
             except KeyError: print("Platform column not found for cell coloring. Skipping.")


        if requests:
            service.spreadsheets().batchUpdate(spreadsheetId=spreadsheet_id, body={'requests': requests}).execute()
            print(f"Applied {len(requests)} formatting requests to Order List sheet.")
        return True
    except HttpError as error:
        print(f"An API error occurred while writing or formatting Order List sheet: {error}")
        return False
    except Exception as e:
        print(f"An unexpected error occurred during Order List write or format: {e}")
        return False


def _normalize_order_number_key(order_number):
    """Normalizes order numbers for matching across CSV, Google Sheet, and PDFs (e.g. '#1107' -> '1107')."""
    return str(order_number or '').strip().lstrip('#').upper()


def read_daily_sheet_orders(service, spreadsheet_id, sheet_name):
    """
    Reads Platform, Order Number, Buyer Name, and Tracking from a daily Order List sheet.
    Returns a list of dicts with 1-based sheet row numbers.
    """
    rows = read_sheet_data(service, spreadsheet_id, f"'{sheet_name}'!A:K")
    if not rows or len(rows) < 2:
        return []

    header = [str(col).strip() for col in rows[0]]
    col_idx = {name: idx for idx, name in enumerate(header)}

    platform_i = col_idx.get('Platform', 0)
    order_i = col_idx.get('Order Number', 1)
    buyer_i = col_idx.get('Buyer Name', 2)
    title_i = col_idx.get('Item title', 3)
    sku_i = col_idx.get('USAV SKU', 4)
    tracking_i = col_idx.get('Tracking', 8)

    orders = []
    for row_num, row in enumerate(rows[1:], start=2):
        order_number = str(row[order_i]).strip() if len(row) > order_i and row[order_i] is not None else ''
        if not order_number:
            continue
        orders.append({
            'row_number': row_num,
            'platform': str(row[platform_i]).strip() if len(row) > platform_i and row[platform_i] is not None else 'Other',
            'order_number': order_number,
            'order_key': _normalize_order_number_key(order_number),
            'buyer_name': str(row[buyer_i]).strip() if len(row) > buyer_i and row[buyer_i] is not None else '',
            'item_title': str(row[title_i]).strip() if len(row) > title_i and row[title_i] is not None else '',
            'usav_sku': str(row[sku_i]).strip() if len(row) > sku_i and row[sku_i] is not None else '',
            'tracking': str(row[tracking_i]).strip() if len(row) > tracking_i and row[tracking_i] is not None else '',
        })
    return orders


def update_tracking_links_in_sheet(service, spreadsheet_id, sheet_name, tracking_updates, date_str=None):
    """
    Updates the Tracking column in the daily Order List sheet with clickable HYPERLINK formulas
    pointing to each uploaded label PDF in Google Drive.
    Any order in tracking_updates that is missing from the sheet is automatically appended in the
    exact Order List format (Platform, Order Number, Buyer Name, Item title, USAV SKU, Quantity,
    Ship by date, Item Number, Tracking HYPERLINK, Condition, Note).

    Returns dict: {'updated_rows': int, 'inserted_orders': list[str], 'not_found_orders': list[str]}.
    """
    result = {'updated_rows': 0, 'inserted_orders': [], 'not_found_orders': []}
    if not tracking_updates:
        return result

    sheet_id = get_sheet_id_by_name(service, spreadsheet_id, sheet_name)
    if sheet_id is None:
        print(f"Warning: Daily sheet '{sheet_name}' not found; skipping tracking hyperlink update.")
        result['not_found_orders'] = list(tracking_updates.keys())
        return result

    rows = read_sheet_data(service, spreadsheet_id, f"'{sheet_name}'!A:K")
    if not rows:
        result['not_found_orders'] = list(tracking_updates.keys())
        return result

    header = [str(col).strip() for col in rows[0]]
    col_idx = {name: idx for idx, name in enumerate(header)}
    order_i = col_idx.get('Order Number', 1)
    tracking_i = col_idx.get('Tracking', 8)

    normalized_updates = {
        _normalize_order_number_key(order_num): (order_num, info)
        for order_num, info in tracking_updates.items()
    }

    def _build_tracking_cell(info):
        tracking_num = str(info.get('tracking_number') or '').strip()
        if not tracking_num:
            return ''
        label_url = str(info.get('label_url') or '').strip()
        safe_display = tracking_num.replace('"', '""')
        safe_url = label_url.replace('"', '""')
        if safe_url:
            return f'=HYPERLINK("{safe_url}"; "{safe_display}")'
        return f"'{tracking_num}"

    matched_keys = set()
    value_updates = []

    for row_idx_0based, row in enumerate(rows[1:], start=1):
        sheet_order_num = str(row[order_i]).strip() if len(row) > order_i and row[order_i] is not None else ''
        key = _normalize_order_number_key(sheet_order_num)
        if key not in normalized_updates:
            continue

        matched_keys.add(key)
        _, info = normalized_updates[key]
        tracking_cell = _build_tracking_cell(info)
        if not tracking_cell:
            continue
        cell_a1 = colrow_to_a1(tracking_i, row_idx_0based)
        value_updates.append({
            'range': f"'{sheet_name}'!{cell_a1}",
            'values': [[tracking_cell]],
        })

    if value_updates:
        try:
            service.spreadsheets().values().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={
                    'valueInputOption': 'USER_ENTERED',
                    'data': value_updates,
                }
            ).execute()
            result['updated_rows'] = len(value_updates)
            print(f"Updated {len(value_updates)} tracking hyperlink cell(s) in '{sheet_name}'.")
        except HttpError as error:
            print(f"API error updating tracking hyperlinks in '{sheet_name}': {error}")
            raise

    # Auto-insert any missing orders at the bottom of the daily sheet in exact Order List format
    missing_items = [
        (orig_order_num, info)
        for key, (orig_order_num, info) in normalized_updates.items()
        if key not in matched_keys
    ]
    if missing_items:
        # Load USAV SKU lookup once if any missing order has an item title
        lookup_data = []
        if any(info.get('item_title') for _, info in missing_items):
            try:
                lookup_sheet_name = get_sheet_name_by_id(service, LOOKUP_SPREADSHEET_ID, LOOKUP_GID)
                if lookup_sheet_name:
                    raw_lkp = read_sheet_data(service, LOOKUP_SPREADSHEET_ID, f"'{lookup_sheet_name}'!B:R")
                    if raw_lkp and len(raw_lkp) > 1:
                        lookup_data = raw_lkp[1:]
            except Exception as e:
                print(f"Warning: Could not load SKU lookup for auto-inserted orders: {e}")

        ship_date_formatted = (date_str or datetime.now().strftime('%m_%d_%Y')).replace('_', '/')
        rows_to_append = []
        for orig_order_num, info in missing_items:
            platform = str(info.get('platform') or 'Amazon').strip()
            buyer_name = str(info.get('buyer_name') or '').strip()
            plain_title = str(info.get('item_title') or '').strip()
            item_num_raw = str(info.get('item_number') or '').strip()
            qty = int(info.get('quantity') or 1)
            condition = str(info.get('condition') or 'USED').strip().upper()
            if condition not in ('NEW', 'USED', 'PARTS'):
                condition = 'USED'

            usav_sku = _find_usav_sku(plain_title, lookup_data) if plain_title and lookup_data else ''
            if usav_sku:
                try:
                    usav_sku = int(float(usav_sku))
                except ValueError:
                    pass

            if platform in ('Amazon', 'Amazon-renew') and item_num_raw and plain_title:
                safe_title = plain_title.replace('"', '""').replace('\r', ' ').replace('\n', ' ').strip()
                item_title_cell = f'=HYPERLINK("https://www.amazon.com/gp/product/{item_num_raw}"; "{safe_title}")'
            else:
                item_title_cell = plain_title

            item_num_cell = _prepend_apostrophe_if_needed(item_num_raw)
            tracking_cell = _build_tracking_cell(info)

            rows_to_append.append([
                platform,
                orig_order_num,
                buyer_name,
                item_title_cell,
                usav_sku,
                qty,
                ship_date_formatted,
                item_num_cell,
                tracking_cell,
                condition,
                'Auto-added from PDF',
            ])
            result['inserted_orders'].append(orig_order_num)

        start_row_1based = len(rows) + 1
        end_row_1based = start_row_1based + len(rows_to_append) - 1
        append_range = f"'{sheet_name}'!A{start_row_1based}:K{end_row_1based}"
        try:
            service.spreadsheets().values().update(
                spreadsheetId=spreadsheet_id,
                range=append_range,
                valueInputOption='USER_ENTERED',
                body={'values': rows_to_append},
            ).execute()
            # Apply borders + platform/condition dropdown validation to newly inserted rows
            new_range_grid = {
                'sheetId': sheet_id,
                'startRowIndex': start_row_1based - 1,
                'endRowIndex': end_row_1based,
                'startColumnIndex': 0,
                'endColumnIndex': 11,
            }
            fmt_requests = [
                {
                    'updateBorders': {
                        'range': new_range_grid,
                        'top': {'style': 'SOLID'},
                        'bottom': {'style': 'SOLID'},
                        'left': {'style': 'SOLID'},
                        'right': {'style': 'SOLID'},
                        'innerHorizontal': {'style': 'SOLID'},
                        'innerVertical': {'style': 'SOLID'},
                    }
                }
            ]
            service.spreadsheets().batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={'requests': fmt_requests},
            ).execute()
            print(f"Auto-inserted {len(rows_to_append)} missing order(s) into '{sheet_name}' at {append_range}.")
        except Exception as e:
            print(f"Warning: Failed to auto-insert missing orders into '{sheet_name}': {e}")
            result['not_found_orders'].extend(result['inserted_orders'])
            result['inserted_orders'] = []

    return result
