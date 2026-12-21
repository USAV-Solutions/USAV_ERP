import pandas as pd
from googleapiclient.errors import HttpError

from app.modules.orders.order_list.api.google_sheets import read_sheet_data, update_sheet_data, get_sheet_name_by_id
from app.modules.orders.order_list.config import FULFILLED_SHEET_ID, FULFILLED_GID

def process_and_transfer_fulfilled_orders(service, source_spreadsheet_id, daily_sheet_name):
    """
    Reads the daily order list, finds orders with tracking, and WRITES them
    to the fulfilled orders sheet by finding the next empty row and UPDATING an explicit range.
    """
    try:
        print(f"Starting transfer process from sheet: '{daily_sheet_name}'...")
        # 1. Read ONLY the necessary columns (A through J) from the source daily sheet.
        # This is the key fix to avoid the 'Note' column and the column count mismatch.
        source_range = f"'{daily_sheet_name}'!A:J"
        source_data = read_sheet_data(service, source_spreadsheet_id, source_range)
        if not source_data or len(source_data) < 2:
            return "Source sheet was empty or contains no data. Nothing to transfer.", "warning"

        # The header will now have exactly 10 columns.
        header = source_data[0]
        # Every data row returned by the API for this range will also have at most 10 columns.
        source_df = pd.DataFrame(source_data[1:], columns=header)

        # 2. Filter for rows that have a tracking number (Column I is 'Tracking') (Required Attention)
        tracked_df = source_df[source_df['Tracking'].astype(str).str.strip() != ''].copy()
        if tracked_df.empty:
            return "No new orders with tracking numbers found in today's sheet.", "success"

        # 3. Read the destination sheet to find the next empty row and check for duplicates
        dest_sheet_name = get_sheet_name_by_id(service, FULFILLED_SHEET_ID, FULFILLED_GID)
        if not dest_sheet_name:
            return f"Could not find destination sheet name for GID {FULFILLED_GID}. Aborting transfer.", "error"

        dest_tracking_col_range = f"'{dest_sheet_name}'!K:K" # Tracking is column K in destination
        dest_tracking_data = read_sheet_data(service, FULFILLED_SHEET_ID, dest_tracking_col_range)
        
        next_empty_row = len(dest_tracking_data) + 1 if dest_tracking_data else 2
        print(f"Next empty row in destination sheet is: {next_empty_row}")

        existing_tracking_numbers = {row[0].strip() for row in dest_tracking_data if row and row[0]} if dest_tracking_data else set()
        
        # 4. Filter out orders that have already been transferred
        new_orders_df = tracked_df[~tracked_df['Tracking'].str.strip().isin(existing_tracking_numbers)].copy()

        if new_orders_df.empty:
            return "All tracked orders from today's sheet were already in the archive.", "success"

        print(f"Found {len(new_orders_df)} new tracked orders to transfer.")

        # 5. Prepare the 10 columns of data in the correct destination order.
        source_columns_in_dest_order = [
            'Platform',      # For Dest B
            'Order Number',  # For Dest C
            'Buyer Name',    # For Dest D
            'Item title',    # For Dest E
            'Quantity',      # For Dest F
            'Ship by date',  # For Dest G
            'USAV SKU',      # For Dest H
            'Item Number',   # For Dest I
            'Condition',     # For Dest J
            'Tracking'       # For Dest K
        ]
        
        data_to_update_df = new_orders_df[source_columns_in_dest_order]
        final_rows_to_update = data_to_update_df.fillna('').values.tolist()

        # 6. Build an EXPLICIT range string for columns B to K
        num_rows = len(final_rows_to_update)
        start_row = next_empty_row
        end_row = start_row + num_rows - 1
        
        dest_range_for_update = f"'{dest_sheet_name}'!B{start_row}:K{end_row}"
        print(f"Preparing to update explicit range: {dest_range_for_update}")

        # 7. Use the UPDATE method. This will work because the data and range are both 10 columns wide.
        success = update_sheet_data(service, FULFILLED_SHEET_ID, dest_range_for_update, final_rows_to_update)

        if success:
            message = f"Successfully transferred {len(final_rows_to_update)} fulfilled orders."
            return message, "success"
        else:
            message = "Failed to update data in the fulfilled orders sheet. Check console."
            return message, "error"

    except Exception as e:
        error_msg = f"An unexpected error occurred during the transfer process: {e}"
        print(error_msg)
        return error_msg, "error"