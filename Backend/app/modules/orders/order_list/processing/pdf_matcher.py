import io
import os
import re
from difflib import SequenceMatcher

import pymupdf

try:
    import pytesseract
    from PIL import Image
    OCR_AVAILABLE = True
except ImportError:
    pytesseract = None
    Image = None
    OCR_AVAILABLE = False

from app.modules.orders.order_list.api.google_drive import (
    ensure_order_folders,
    ensure_unmatched_folder,
    upload_pdf_bytes,
)
from app.modules.orders.order_list.api.synology_nas import upload_uncut_pdfs_to_synology
from app.modules.orders.order_list.processing.order_list import (
    read_daily_sheet_orders,
    update_tracking_links_in_sheet,
)
from app.modules.orders.order_list.processing.manual_matcher import (
    load_manual_catalog,
    load_manual_overrides,
    match_manual_for_order,
    ensure_public_reader,
    stamp_qr_on_packing_slip,
)
from app.modules.orders.order_list.config import LOOKUP_SPREADSHEET_ID

# Return address tokens belonging to USAV Solutions (excluded when extracting recipient info)
_RETURN_ZIP = '92647'
_RETURN_ADDRESS_MARKERS = (
    'usav solutions',
    '16161 gothard',
    'huntington beach',
    'huntingtn',
    'mekong ebay',
    'ebay mk',
    'return department',
    '92647',
)

_LABEL_NOISE_MARKERS = (
    'usps',
    'postage',
    'pitney bowes',
    'stamps.com',
    'commprice',
    'no surcharge',
    'ground advantage',
    'priority mail',
    'first class',
    'parcel select',
    'commercial',
    'zone ',
    'from 92647',
    'mailed from',
    'tracking',
    'signature',
    'fedex',
    'ups ground',
    'billing:',
    'reference no',
    'cubic',
    'lbs',
    'ozs',
    'dwt:',
    'wt:',
    'ship to',
    'deliver to',
    'e-vs',
    'e-postage',
    'united states',
    'bill sender',
)


def normalize_name(name):
    """Uppercases and strips all non-alphanumeric chars except single spaces (e.g. O'Connell -> OCONNELL)."""
    if not name:
        return ''
    cleaned = re.sub(r"['’`]", '', str(name))
    cleaned = re.sub(r'[^A-Za-z0-9\s]', ' ', cleaned)
    return re.sub(r'\s+', ' ', cleaned).strip().upper()


def normalize_order_key(order_number):
    return str(order_number or '').strip().lstrip('#').upper()


def detect_platform_from_filename(filename):
    lower = (filename or '').lower()
    if 'amazon' in lower or 'amz' in lower:
        if 'renew' in lower:
            return 'Amazon-renew'
        return 'Amazon'
    if 'ebay' in lower or 'mekong' in lower or 'dragon' in lower:
        if 'mekong' in lower:
            return 'eBay-Mekong'
        if 'dragon' in lower:
            return 'eBay-Dragon'
        return 'eBay-USAV'
    if 'ecwid' in lower:
        return 'ECWID'
    if 'shopify' in lower:
        return 'Shopify'
    if 'walmart' in lower or 'wallmart' in lower:
        return 'Walmart'
    return None


def detect_platform_from_text(text, filename_hint=None):
    lower = (text or '').lower()
    fn_platform = detect_platform_from_filename(filename_hint)
    if 'sellercentral.amazon.com' in lower or 'amazon marketplace' in lower or re.search(r'order\s*id\s*:\s*\d{3}-\d{7}-\d{7}', lower):
        if fn_platform == 'Amazon-renew':
            return 'Amazon-renew'
        return 'Amazon'
    if 'members.ebay.com' in lower or 'ebay.com' in lower or 'sales record #:' in lower or re.search(r'order\s*:\s*\d{2}-\d{5}-\d{5}', lower):
        if 'ebay mk' in lower or 'mekong' in lower or fn_platform == 'eBay-Mekong':
            return 'eBay-Mekong'
        if 'dragon' in lower or fn_platform == 'eBay-Dragon':
            return 'eBay-Dragon'
        return 'eBay-USAV'
    if 'my.ecwid.com' in lower or 'usavshop.com' in lower:
        return 'ECWID'
    if 'walmart.com' in lower or ('walmart' in lower and 'marketplace' in lower):
        return 'Walmart'
    if 'usavsolutions.com' in lower or ('usav solutions' in lower and 'ship to' in lower and 'bill to' in lower):
        return 'Shopify'
    return fn_platform or 'Other'


_WATERMARK_NOISE_PATTERNS = (
    re.compile(r'powered\s+by\s+tcpdf\s*\([^)]*\)', re.IGNORECASE),
)


def extract_page_text(page, allow_ocr=True):
    """Extracts text from a PyMuPDF page, falling back to Tesseract OCR if the page is image-only."""
    text = page.get_text('text') or ''
    # Strip generator watermarks (e.g. 'Powered by TCPDF (www.tcpdf.org)') before checking if page is image-only
    meaningful_text = text
    for pat in _WATERMARK_NOISE_PATTERNS:
        meaningful_text = pat.sub('', meaningful_text)

    if len(re.sub(r'\s+', '', meaningful_text)) >= 40 or not allow_ocr:
        return text, False

    if not OCR_AVAILABLE:
        return text, False

    try:
        pix = page.get_pixmap(dpi=300)
        img = Image.open(io.BytesIO(pix.tobytes('png')))
        ocr_text = pytesseract.image_to_string(img) or ''
        return ocr_text, True
    except Exception as e:
        print(f"Warning: OCR failed on page {page.number + 1}: {e}")
        return text, False


def detect_carrier(text):
    """Identifies carrier (USPS, UPS, FedEx) from label text."""
    low = (text or '').lower()
    if '1z' in low or 'ups ground' in low or 'ups next day' in low or 'ups 2nd day' in low:
        return 'UPS'
    if any(k in low for k in ('fedex', 'trk#', '** 2day **', 'home delivery', 'bill sender', 'smartpost')):
        return 'FedEx'
    if any(k in low for k in ('usps', 'ground advantage', 'priority mail', 'first class', 'stamps.com', 'pitney bowes', 'postage paid', 'parcel select')):
        return 'USPS'
    return 'Unknown'


def _ocr_tracking_from_label_crops(page, carrier='Unknown'):
    """
    Runs carrier-specific targeted cropped OCR (--psm 6) on the exact tracking zone
    to avoid barcode interference and guarantee accurate tracking extraction.
    """
    if not OCR_AVAILABLE:
        return ''
    try:
        pix = page.get_pixmap(dpi=300)
        img = Image.open(io.BytesIO(pix.tobytes('png')))
        w, h = img.size

        if carrier == 'USPS':
            # USPS tracking sits cleanly below the bottom barcode; digits+spaces whitelist prevents OCR noise
            crops = [
                ((0, int(h * 0.72), w, h), '--psm 6 -c tessedit_char_whitelist=0123456789 '),
                ((0, int(h * 0.82), w, h), '--psm 6 -c tessedit_char_whitelist=0123456789 '),
                ((0, int(h * 0.72), w, h), '--psm 6'),
            ]
        elif carrier == 'UPS':
            # UPS 1Z tracking sits in the middle band above the main barcode
            crops = [
                ((0, int(h * 0.45), w, int(h * 0.72)), '--psm 6'),
                ((0, int(h * 0.50), w, int(h * 0.80)), '--psm 6'),
            ]
        elif carrier == 'FedEx':
            # FedEx Express TRK# sits at 55-80%; FedEx Ground SmartPost Tracking ID# sits at 30-55%
            crops = [
                ((0, int(h * 0.55), w, int(h * 0.82)), '--psm 6'),
                ((0, int(h * 0.30), w, int(h * 0.58)), '--psm 6'),
                ((0, int(h * 0.72), w, h), '--psm 6 -c tessedit_char_whitelist=0123456789 '),
            ]
        else:
            crops = [
                ((0, int(h * 0.72), w, h), '--psm 6 -c tessedit_char_whitelist=0123456789 '),
                ((0, int(h * 0.50), w, int(h * 0.85)), '--psm 6'),
                ((0, int(h * 0.30), w, int(h * 0.58)), '--psm 6'),
            ]

        for box, cfg in crops:
            crop = img.crop(box)
            crop_text = pytesseract.image_to_string(crop, config=cfg) or ''
            trk = extract_tracking_number(crop_text, carrier_hint=carrier)
            if trk:
                return trk
    except Exception as e:
        print(f"Warning: Cropped tracking OCR failed on page {page.number + 1}: {e}")
    return ''


def export_pages_to_pdf_bytes(doc, page_indices):
    """Creates an in-memory PDF containing only the given 0-based page indices."""
    out_doc = pymupdf.open()
    try:
        for idx in page_indices:
            out_doc.insert_pdf(doc, from_page=idx, to_page=idx)
        return out_doc.tobytes()
    finally:
        out_doc.close()


def _is_return_address_line(line):
    lower = line.lower()
    return any(marker in lower for marker in _RETURN_ADDRESS_MARKERS)


def _extract_zip5_candidates(text):
    """Finds 5-digit US ZIP codes in text, excluding USAV's return ZIP (92647) and street numbers."""
    zips = []
    # Match ZIPs that are either ZIP+4, at end of line, or preceded by a state / comma / newline
    for match in re.finditer(r'(?:^|[\s,])(\d{5})(?:-\d{4})?(?=\s*$|\s*\n)', text or '', re.MULTILINE):
        z = match.group(1)
        if z != _RETURN_ZIP and z not in zips:
            zips.append(z)
    if zips:
        return zips
    for match in re.finditer(r'\b(\d{5})(?:-\d{4})?\b', text or ''):
        z = match.group(1)
        if z != _RETURN_ZIP and z not in zips:
            zips.append(z)
    return zips


def _extract_order_number_from_packing_slip(text, platform):
    if platform.startswith('Amazon'):
        m = re.search(r'Order\s*ID\s*:\s*(\d{3}-\d{7}-\d{7})', text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    elif platform.startswith('eBay'):
        m = re.search(r'Order\s*:\s*(\d{2}-\d{5}-\d{5})', text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    elif platform == 'Walmart':
        # Walmart PDFs can place the order number either after "Order #:" or on the line right before it
        m = re.search(r'Order\s*#\s*:\s*(\d{8,20})', text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
        m_before = re.search(r'\b(\d{10,20})\s*\n\s*Order\s*#\s*:', text, re.IGNORECASE)
        if m_before:
            return m_before.group(1).strip()
    elif platform in ('ECWID', 'Shopify'):
        m = re.search(r'Order\s*#\s*(\d{3,12})', text, re.IGNORECASE)
        if m:
            return m.group(1).strip()

    # Generic fallbacks across platforms (require at least one digit)
    for pattern in (
        r'Order\s*ID\s*:\s*([A-Z0-9-]*\d[A-Z0-9-]*)',
        r'Order\s*#\s*:?\s*([A-Z0-9-]*\d[A-Z0-9-]*)',
        r'Order\s*:\s*(\d{2}-\d{5}-\d{5})',
    ):
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return None


def _extract_recipient_from_packing_slip(text, platform):
    """
    Extracts recipient_name, street_number, and zip5 from a packing slip page's text.
    """
    lines = [ln.strip() for ln in (text or '').splitlines() if ln.strip()]
    recipient_name = ''
    street_number = ''
    zip5 = ''

    # 1. Try finding explicit "Ship To" / "Shipping Address" block
    ship_to_idx = None
    for idx, line in enumerate(lines):
        if re.match(r'^(ship\s*to|shipping\s*address)\s*:?$', line, re.IGNORECASE):
            ship_to_idx = idx
            break

    block_lines = []
    if ship_to_idx is not None:
        for line in lines[ship_to_idx + 1:ship_to_idx + 10]:
            low = line.lower()
            if any(stop in low for stop in ('order id', 'order:', 'order #', 'bill to', 'ship from', 'order date', 'items', 'qty', 'quantity', 'seller name')):
                break
            if _is_return_address_line(line):
                continue
            block_lines.append(line)
    elif platform == 'ECWID':
        # ECWID invoice places buyer block right after date line (e.g. "Aug 24, 2026, 01:57 PM")
        date_idx = None
        for idx, line in enumerate(lines):
            if re.search(r'[A-Z][a-z]{2}\s+\d{1,2},\s+\d{4}', line):
                date_idx = idx
                break
        if date_idx is not None:
            for line in lines[date_idx + 1:date_idx + 9]:
                low = line.lower()
                if low.startswith('order #') or 'shipped via' in low or 'payment method' in low:
                    break
                if _is_return_address_line(line):
                    continue
                block_lines.append(line)

    if block_lines:
        # Filter out phone numbers, emails, country lines (keep standalone ZIP / ZIP+4 lines!)
        addr_lines = [
            ln for ln in block_lines
            if (
                re.match(r'^\d{5}(?:-\d{4})?$', ln)
                or (
                    not re.match(r'^(\+?\d[\d\s().-]{7,}|united states|usa)$', ln, re.IGNORECASE)
                    and '@' not in ln
                )
            )
        ]
        if addr_lines:
            recipient_name = addr_lines[0]
        for ln in addr_lines[1:]:
            if not street_number:
                m_st = re.match(r'^(\d+[A-Za-z]?)\s+[A-Za-z]', ln)
                if m_st:
                    street_number = m_st.group(1).upper()
                    continue
            zips = _extract_zip5_candidates(ln)
            if zips:
                zip5 = zips[-1]

    if not zip5:
        # Fallback: search ZIP in block or entire page (excluding return ZIP)
        block_zips = _extract_zip5_candidates('\n'.join(block_lines))
        if block_zips:
            zip5 = block_zips[-1]
        else:
            page_zips = _extract_zip5_candidates(text)
            if page_zips:
                zip5 = page_zips[0]

    return {
        'recipient_name': recipient_name,
        'norm_name': normalize_name(recipient_name),
        'street_number': street_number,
        'zip5': zip5,
    }


def _extract_item_details_from_packing_slip(text, platform):
    """Best-effort extraction of item_title, quantity, item_number (ASIN/SKU/Item ID), and condition from a packing slip."""
    item_title = ''
    quantity = 1
    item_number = ''
    condition = 'USED'

    if re.search(r'Condition\s*:\s*New\b', text, re.IGNORECASE) or (re.search(r'\bNEW\b', text) and (platform.startswith('eBay') or platform in ('Shopify', 'Walmart'))):
        condition = 'NEW'

    if platform.startswith('Amazon'):
        m_asin = re.search(r'ASIN\s*:\s*([A-Z0-9]{10})', text)
        if m_asin:
            item_number = m_asin.group(1).strip()
        m_prod = re.search(r'Order\s+Totals\s*\n\s*(\d+)\s+(.+?)(?:\n\s*SKU\s*:|\n\s*ASIN\s*:)', text, re.DOTALL | re.IGNORECASE)
        if m_prod:
            quantity = int(m_prod.group(1))
            item_title = re.sub(r'\s+', ' ', m_prod.group(2)).strip()
    elif platform.startswith('eBay'):
        m_id = re.search(r'\(Item\s+ID\s*:\s*(\d+)\)', text, re.IGNORECASE)
        if m_id:
            item_number = m_id.group(1).strip()
        m_item = re.search(r'Item\s+total\s*\n(.+?)\(Item\s+ID', text, re.DOTALL | re.IGNORECASE)
        if m_item:
            item_title = re.sub(r'\s+', ' ', m_item.group(1)).strip()
    elif platform == 'Walmart':
        m_w = re.search(r'Description\s*\n\s*(\d+)\s+(\d+)\s+(.+?)(?:\nThanks|\n\n)', text, re.DOTALL | re.IGNORECASE)
        if m_w:
            quantity = int(m_w.group(1))
            item_number = m_w.group(2).strip()
            item_title = re.sub(r'\s+', ' ', m_w.group(3)).strip()
    elif platform in ('ECWID', 'Shopify'):
        m_sku = re.search(r'SKU\s*:\s*([A-Z0-9-]+)', text, re.IGNORECASE)
        if m_sku:
            item_number = m_sku.group(1).strip()

    return {
        'item_title': item_title,
        'quantity': quantity,
        'item_number': item_number,
        'condition': condition,
    }


def parse_packing_slip_pdf(pdf_bytes, filename=''):
    """
    Parses a multi-order packing slip PDF into a list of order records, each containing:
      - platform, order_number, order_key, recipient_name, norm_name, street_number, zip5
      - page_indices, pdf_bytes, source_filename
    """
    doc = pymupdf.open(stream=pdf_bytes, filetype='pdf')
    records = []
    unmatched_pages = []
    try:
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            text, _ = extract_page_text(page, allow_ocr=True)
            platform = detect_platform_from_text(text, filename_hint=filename)
            order_number = _extract_order_number_from_packing_slip(text, platform)

            if not order_number:
                # If a continuation page follows an existing order, group it with the previous order
                if records and len(re.sub(r'\s+', '', text)) > 20:
                    records[-1]['page_indices'].append(page_idx)
                else:
                    unmatched_pages.append({
                        'source_filename': filename,
                        'page_number': page_idx + 1,
                        'pdf_bytes': export_pages_to_pdf_bytes(doc, [page_idx]),
                        'reason': 'No order number found on packing slip page',
                    })
                continue

            recipient = _extract_recipient_from_packing_slip(text, platform)
            item_details = _extract_item_details_from_packing_slip(text, platform)
            records.append({
                'platform': platform,
                'order_number': order_number,
                'order_key': normalize_order_key(order_number),
                'recipient_name': recipient['recipient_name'],
                'norm_name': recipient['norm_name'],
                'street_number': recipient['street_number'],
                'zip5': recipient['zip5'],
                'item_title': item_details['item_title'],
                'quantity': item_details['quantity'],
                'item_number': item_details['item_number'],
                'condition': item_details['condition'],
                'page_text': text,
                'page_indices': [page_idx],
                'source_filename': filename,
            })

        for rec in records:
            rec['pdf_bytes'] = export_pages_to_pdf_bytes(doc, rec['page_indices'])
    finally:
        doc.close()

    return records, unmatched_pages


def extract_tracking_number(text, carrier_hint='Unknown'):
    """Extracts USPS, UPS, or FedEx tracking number from label text using carrier-aware rules."""
    if not text:
        return ''

    carrier = carrier_hint if carrier_hint != 'Unknown' else detect_carrier(text)

    # 1. UPS: 1Z + 16 alphanumeric chars (18 chars total)
    m_ups = re.search(r'\b(1Z(?:\s*[0-9A-Z]){16})\b', text, re.IGNORECASE)
    if m_ups:
        return re.sub(r'\s+', '', m_ups.group(1)).upper()

    # 2. FedEx Ground SmartPost: "FedEx Tracking ID# 3833 3101 6273" (12-15 digits)
    m_fedex = re.search(r'FedEx\s+Tracking\s+ID#?\s*([0-9][0-9\s]{10,18}[0-9])', text, re.IGNORECASE)
    if m_fedex:
        digits = re.sub(r'\s+', '', m_fedex.group(1))
        if 12 <= len(digits) <= 15:
            return digits

    # 2b. FedEx Express / Ground standard label: "TRK# [0201] 3864 2831 4642" (12-15 digits)
    m_fedex_trk = re.search(r'TRK\s*#?[\s\S]{0,30}?\b(\d{4}\s+\d{4}\s+\d{4}(?:\s+\d{3})?)\b', text, re.IGNORECASE)
    if m_fedex_trk:
        return re.sub(r'\s+', '', m_fedex_trk.group(1))

    # 2c. FedEx fallback: 12-15 digit grouped number on a FedEx label
    if carrier == 'FedEx' or re.search(r'fedex|trk#|\*\*\s*2day\s*\*\*|standard\s+overnight|priority\s+overnight|home\s+delivery', text, re.IGNORECASE):
        m_fedex_grp = re.search(r'\b(\d{4}\s+\d{4}\s+\d{4}(?:\s+\d{3})?)\b', text)
        if m_fedex_grp:
            return re.sub(r'\s+', '', m_fedex_grp.group(1))

    # 3. USPS Tracking (20-26 digits starting with 92, 93, 94, or 95)
    m_usps = re.search(r'\b(9[2345]\d{2}(?:\s*\d{4}){4,5}(?:\s*\d{2})?)\b', text)
    if m_usps:
        digits = re.sub(r'\s+', '', m_usps.group(1))
        if 20 <= len(digits) <= 26:
            return digits

    m_usps_cont = re.search(r'\b(9[2345]\d{18,24})\b', text)
    if m_usps_cont:
        return m_usps_cont.group(1)

    return ''


def _is_street_address_line(line):
    """Returns True if line looks like a street address (including hyphenated numbers like '75-664 LALII PL')."""
    return bool(re.match(r'^(\d+(?:-\d+)?[A-Za-z]?)\s+[A-Za-z]', (line or '').strip()))


def _is_carrier_code_line(line):
    """Returns True for FedEx/USPS vertical barcode IDs and routing codes (e.g. 'J26202610151326-261377523')."""
    s = (line or '').strip()
    if re.match(r'^[A-Z]\d{10,}-\d{6,}$', s):
        return True
    if re.match(r'^[0-9A-Z]{4,6}/[0-9A-Z]{3,5}/[0-9A-Z]{3,5}$', s):
        return True
    if re.match(r'^[CR]\d{3}$', s):
        return True
    if re.match(r'^[\d\s().-]+$', s):
        return True
    return False


def _extract_recipient_from_label(text):
    """
    Extracts recipient_name, street_number, zip5, and all non-return ZIPs from a shipping label.
    Handles hyphenated street numbers (e.g. '75-664 LALII PL'), FedEx 'TO <NAME>' lines,
    and filters out vertical FedEx barcode IDs.
    """
    lines = [ln.strip() for ln in (text or '').splitlines() if ln.strip()]
    recipient_name = ''
    street_number = ''
    zip5 = ''
    all_zips = _extract_zip5_candidates(text)

    # First check explicit "TO <NAME>" or "TO<Name>" (e.g. FedEx "TO KIMBERLY A JENNINGS" or TCPDF "TOAndrew M Kowalyk")
    explicit_to_name = ''
    for idx, line in enumerate(lines):
        if _is_return_address_line(line):
            continue
        m_to = re.match(r'^(?:ship\s*to|to)\s*:?\s+([A-Za-z][A-Za-z.\'\-\s]{2,50})$', line, re.IGNORECASE)
        if not m_to:
            m_to = re.match(r'^TO([A-Z][a-z]+(?:\s+[A-Za-z.\'\-]+){1,4})$', line)
        if m_to:
            cand = m_to.group(1).strip()
            if not _is_return_address_line(cand) and not _is_street_address_line(cand) and not _is_carrier_code_line(cand):
                explicit_to_name = cand
                break

    # Locate the first City State ZIP line that is NOT USAV's return address (92647)
    city_state_zip_pattern = re.compile(r'^[A-Za-z][A-Za-z\s.\'-]+,?\s+[A-Z]{2}\s+(\d{5})(?:-\d{4})?$')
    csz_idx = None
    for idx, line in enumerate(lines):
        if _is_return_address_line(line):
            continue
        m = city_state_zip_pattern.match(line)
        if m and m.group(1) != _RETURN_ZIP:
            csz_idx = idx
            zip5 = m.group(1)
            break

    if csz_idx is not None:
        # Walk upwards to collect street line and recipient name
        candidate_lines = []
        for back_idx in range(csz_idx - 1, max(-1, csz_idx - 7), -1):
            ln = lines[back_idx]
            low = ln.lower()
            if _is_return_address_line(ln):
                break
            if any(noise in low for noise in _LABEL_NOISE_MARKERS):
                if candidate_lines:
                    break
                continue
            # Strip leading "SHIP TO:" / "SHIP" / "TO:" / glued "TO<Name>" prefix
            ln_clean = re.sub(r'^(?:ship\s*to|ship|to)\s*:?\s+', '', ln, flags=re.IGNORECASE).strip()
            ln_clean = re.sub(r'^TO(?=[A-Z][a-z])', '', ln_clean).strip()
            if not ln_clean or _is_carrier_code_line(ln_clean):
                continue
            candidate_lines.insert(0, ln_clean)

        # Separate street lines from name lines
        for ln in reversed(candidate_lines):
            if _is_street_address_line(ln):
                m_st = re.match(r'^(\d+(?:-\d+)?[A-Za-z]?)\s+', ln)
                if m_st and not street_number:
                    street_number = m_st.group(1).upper()
            elif not recipient_name:
                recipient_name = ln

    if explicit_to_name and (not recipient_name or _is_street_address_line(recipient_name) or _is_carrier_code_line(recipient_name)):
        recipient_name = explicit_to_name

    # Never allow a street address or carrier code to be reported as recipient_name
    if _is_street_address_line(recipient_name) or _is_carrier_code_line(recipient_name):
        recipient_name = ''

    if not zip5 and all_zips:
        zip5 = all_zips[0]

    return {
        'recipient_name': recipient_name,
        'norm_name': normalize_name(recipient_name),
        'street_number': street_number,
        'zip5': zip5,
        'all_zips': all_zips,
        'norm_full_text': normalize_name(text),
    }


def _extract_amazon_summary_order_ids(text):
    """Detects Amazon's trailing summary page and returns the ordered list of Amazon Order IDs."""
    if 'list of orders with successful label purchase' not in (text or '').lower():
        return None
    return re.findall(r'\b(\d{3}-\d{7}-\d{7})\b', text)


def parse_label_pdf(pdf_bytes, filename=''):
    """
    Parses a shipping label PDF into individual label page records.
    Detects and skips Amazon summary pages while capturing their ordered Order IDs.
    """
    doc = pymupdf.open(stream=pdf_bytes, filetype='pdf')
    platform_hint = detect_platform_from_filename(filename)
    labels = []
    summary_order_ids = None

    try:
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            text, used_ocr = extract_page_text(page, allow_ocr=True)

            # Check for Amazon trailing summary page
            amazon_ids = _extract_amazon_summary_order_ids(text)
            if amazon_ids is not None:
                summary_order_ids = amazon_ids
                continue

            carrier = detect_carrier(text)
            recipient = _extract_recipient_from_label(text)
            tracking_number = extract_tracking_number(text, carrier_hint=carrier)
            if not tracking_number and used_ocr:
                tracking_number = _ocr_tracking_from_label_crops(page, carrier=carrier)
            # Check if label itself prints an explicit Amazon Order ID (e.g. TCPDF FedEx INV: 112-xxxxxxx-xxxxxxx)
            m_inline_amz = re.search(r'\b(\d{3}-\d{7}-\d{7})\b', text)
            inline_order_id = m_inline_amz.group(1) if m_inline_amz else None
            page_pdf = export_pages_to_pdf_bytes(doc, [page_idx])

            labels.append({
                'page_number': page_idx + 1,
                'source_filename': filename,
                'platform_hint': platform_hint,
                'tracking_number': tracking_number,
                'recipient_name': recipient['recipient_name'],
                'norm_name': recipient['norm_name'],
                'street_number': recipient['street_number'],
                'zip5': recipient['zip5'],
                'all_zips': recipient['all_zips'],
                'norm_full_text': recipient['norm_full_text'],
                'used_ocr': used_ocr,
                'amazon_summary_order_id': inline_order_id,
                'pdf_bytes': page_pdf,
            })

        # If Amazon summary page count matches label page count 1-to-1, attach exact order IDs
        if summary_order_ids and len(summary_order_ids) == len(labels):
            for idx, order_id in enumerate(summary_order_ids):
                labels[idx]['amazon_summary_order_id'] = order_id
                if not labels[idx]['platform_hint']:
                    labels[idx]['platform_hint'] = 'Amazon'
    finally:
        doc.close()

    return labels


def _name_similarity(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def match_label_to_order(label, order_candidates):
    """
    Matches a single parsed label to the best candidate order dict.
    Each candidate has: order_number, order_key, platform, norm_name, street_number, zip5.
    Returns (candidate, match_reason) or (None, reason).
    """
    # 1. Amazon summary-page exact fast path
    if label.get('amazon_summary_order_id'):
        target_key = normalize_order_key(label['amazon_summary_order_id'])
        for cand in order_candidates:
            if cand['order_key'] == target_key:
                return cand, 'Amazon summary page'
        # Even if packing slip wasn't uploaded, we still know the exact Amazon Order ID
        return {
            'order_number': label['amazon_summary_order_id'],
            'order_key': target_key,
            'platform': 'Amazon',
            'recipient_name': label.get('recipient_name', ''),
        }, 'Amazon summary page'

    label_norm_name = label.get('norm_name', '')
    label_full_text = label.get('norm_full_text', '')
    label_zip5 = label.get('zip5', '')
    label_all_zips = set(label.get('all_zips') or ([] if not label_zip5 else [label_zip5]))
    label_street_num = label.get('street_number', '')
    platform_hint = label.get('platform_hint')

    scored = []
    for cand in order_candidates:
        cand_name = cand.get('norm_name', '')
        cand_zip5 = cand.get('zip5', '')
        cand_street_num = cand.get('street_number', '')

        score = 0
        reason = ''

        zip_match = bool(cand_zip5 and cand_zip5 in label_all_zips)
        street_match = bool(cand_street_num and label_street_num and cand_street_num == label_street_num)
        exact_name_in_label = bool(cand_name and (cand_name == label_norm_name or (len(cand_name) >= 5 and cand_name in label_full_text)))
        sim = _name_similarity(cand_name, label_norm_name)

        if exact_name_in_label and zip_match:
            score = 100
            reason = 'Exact name + ZIP'
        elif street_match and zip_match and sim >= 0.65:
            score = 92
            reason = 'Street # + ZIP + name'
        elif zip_match and sim >= 0.80:
            score = 86
            reason = 'ZIP + fuzzy name'
        elif exact_name_in_label and not cand_zip5:
            # Candidate came from Google Sheet (no ZIP stored)
            score = 78
            reason = 'Exact buyer name (sheet)'
        elif exact_name_in_label:
            score = 76
            reason = 'Exact name'
        elif sim >= 0.88 and not cand_zip5:
            score = 72
            reason = 'Fuzzy buyer name (sheet)'

        if score > 0:
            cand_plat = cand.get('platform') or ''
            if platform_hint and (cand_plat == platform_hint or cand_plat.split('-')[0] == platform_hint.split('-')[0]):
                score += 5
            # Prefer packing slip candidate (which has ZIP/street) over sheet-only candidate
            if cand.get('source') == 'packing_slip':
                score += 2
            scored.append((score, cand, reason))

    if not scored:
        return None, 'No matching order found'

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_cand, best_reason = scored[0]

    # Safety guard: refuse to guess if two DIFFERENT orders are nearly tied (e.g. same address/ZIP for two household members)
    if len(scored) >= 2:
        second_score, second_cand, _ = scored[1]
        if second_cand['order_key'] != best_cand['order_key'] and (best_score - second_score) <= 5:
            return None, (
                f"Ambiguous match between {best_cand['order_number']} ({best_cand.get('recipient_name', '')}) "
                f"and {second_cand['order_number']} ({second_cand.get('recipient_name', '')})"
            )

    return best_cand, best_reason


def process_and_upload_documents(
    sheets_service,
    drive_service,
    spreadsheet_id,
    daily_sheet_name,
    date_folder_name,
    packing_slip_files,
    label_files,
):
    """
    End-to-end splitter, matcher, Drive uploader, and Google Sheet tracking hyperlink updater.

    packing_slip_files: list of (filename, bytes)
    label_files: list of (filename, bytes)
    Returns a structured report dict for UI rendering.
    """
    folder_cache = {}
    report = {
        'date_folder': date_folder_name,
        'daily_sheet_name': daily_sheet_name,
        'packing_slips_uploaded': [],
        'labels_uploaded': [],
        'unmatched': [],
        'tracking_updated_rows': 0,
        'inserted_missing_orders': [],
        'tracking_not_found_in_sheet': [],
        'synology_uploaded': [],
        'manual_overrides_url': f"https://docs.google.com/spreadsheets/d/{LOOKUP_SPREADSHEET_ID}/edit",
        'errors': [],
    }

    # 0. Archive original uncut Packing Slip & Label PDFs to USAVSolutions Synology NAS (if configured)
    uncut_files = list(packing_slip_files) + list(label_files)
    if uncut_files:
        syno_res = upload_uncut_pdfs_to_synology(uncut_files, date_folder_name)
        report['synology_uploaded'] = syno_res.get('uploaded', [])
        report['errors'].extend(syno_res.get('errors', []))

    # 1. Load today's Google Sheet orders as fallback candidates & SKU/Title lookup
    sheet_orders = []
    sheet_by_order_key = {}
    if sheets_service:
        try:
            raw_sheet_orders = read_daily_sheet_orders(sheets_service, spreadsheet_id, daily_sheet_name)
            seen_sheet_keys = set()
            for o in raw_sheet_orders:
                if o['order_key'] in seen_sheet_keys:
                    continue
                seen_sheet_keys.add(o['order_key'])
                sheet_by_order_key[o['order_key']] = o
                sheet_orders.append({
                    'order_number': o['order_number'].lstrip('#'),
                    'order_key': o['order_key'],
                    'platform': o['platform'],
                    'recipient_name': o['buyer_name'],
                    'norm_name': normalize_name(o['buyer_name']),
                    'street_number': '',
                    'zip5': '',
                    'source': 'sheet',
                })
        except Exception as e:
            print(f"Warning: Could not read daily sheet '{daily_sheet_name}' for fallback matching: {e}")

    # 1b. Load customer manual catalog & human override sheet for QR code stamping
    manual_catalog = []
    manual_overrides = []
    if packing_slip_files and drive_service:
        try:
            manual_catalog = load_manual_catalog(drive_service)
        except Exception as e:
            print(f"Warning: Could not load customer manual catalog: {e}")
        if sheets_service:
            manual_overrides = load_manual_overrides(sheets_service)

    # 2. Parse and upload all Packing Slip PDFs
    packing_slip_candidates = []
    slip_keys = set()

    for filename, pdf_bytes in packing_slip_files:
        try:
            records, unmatched_pages = parse_packing_slip_pdf(pdf_bytes, filename=filename)
        except Exception as e:
            report['errors'].append(f"Error parsing packing slip '{filename}': {e}")
            continue

        for rec in records:
            rec['source'] = 'packing_slip'
            # Prefer the exact store-split platform from today's Order List sheet if this order exists there
            sheet_info = sheet_by_order_key.get(rec['order_key'], {})
            if sheet_info.get('platform') and sheet_info['platform'] != 'Other':
                rec['platform'] = sheet_info['platform']
            packing_slip_candidates.append(rec)
            slip_keys.add(rec['order_key'])

            # Match product manual and stamp USAV-logo QR code onto the packing slip PDF
            item_title = sheet_info.get('item_title') or rec.get('item_title') or rec.get('page_text', '')
            usav_sku = sheet_info.get('usav_sku', '')
            item_number = rec.get('item_number', '')
            if not usav_sku:
                m_sku = re.search(r'\b(0\d{4})(?:-[A-Za-z0-9]+)?\b', rec.get('page_text', ''))
                if m_sku:
                    usav_sku = m_sku.group(1)

            pdf_to_upload = rec['pdf_bytes']
            manual_entry, manual_reason = match_manual_for_order(
                item_title,
                usav_sku,
                manual_catalog,
                item_number=item_number,
                overrides=manual_overrides,
            )
            if manual_entry:
                try:
                    if manual_entry.get('target_id'):
                        ensure_public_reader(drive_service, manual_entry['target_id'])
                    pdf_to_upload = stamp_qr_on_packing_slip(
                        pdf_to_upload,
                        url=manual_entry['target_url'],
                        product_label=manual_entry['display_name'],
                    )
                except Exception as e:
                    print(f"Warning: Failed to stamp QR code on packing slip {rec['order_number']}: {e}")

            try:
                folders = ensure_order_folders(
                    drive_service,
                    date_folder_name=date_folder_name,
                    platform=rec['platform'],
                    order_number=rec['order_number'],
                    cache=folder_cache,
                )
                out_name = f"{rec['order_number']}_packing_slip.pdf"
                uploaded = upload_pdf_bytes(drive_service, pdf_to_upload, out_name, folders['order_id'])
                report['packing_slips_uploaded'].append({
                    'platform': rec['platform'],
                    'order_number': rec['order_number'],
                    'recipient_name': rec['recipient_name'],
                    'filename': uploaded['name'],
                    'url': uploaded['web_view_link'],
                    'manual_name': manual_entry['display_name'] if manual_entry else '',
                    'manual_url': manual_entry['target_url'] if manual_entry else '',
                    'manual_type': manual_entry['target_type'] if manual_entry else '',
                    'manual_reason': manual_reason,
                    'source_file': filename,
                })
            except Exception as e:
                report['errors'].append(f"Drive upload failed for packing slip {rec['order_number']}: {e}")

        for um in unmatched_pages:
            _upload_unmatched_page(drive_service, date_folder_name, 'packing_slip', um, folder_cache, report)

    # Combine candidates: packing slips first, then sheet orders not already covered by packing slips
    all_candidates = list(packing_slip_candidates)
    for so in sheet_orders:
        if so['order_key'] not in slip_keys:
            all_candidates.append(so)

    # 3. Parse, match, and upload all Shipping Label PDFs
    tracking_updates = {}
    label_counts_per_order = {}

    for filename, pdf_bytes in label_files:
        try:
            labels = parse_label_pdf(pdf_bytes, filename=filename)
        except Exception as e:
            report['errors'].append(f"Error parsing label PDF '{filename}': {e}")
            continue

        for lbl in labels:
            matched_cand, match_reason = match_label_to_order(lbl, all_candidates)
            if not matched_cand:
                _upload_unmatched_page(
                    drive_service,
                    date_folder_name,
                    'label',
                    {
                        'source_filename': filename,
                        'page_number': lbl['page_number'],
                        'pdf_bytes': lbl['pdf_bytes'],
                        'reason': f"{match_reason} (extracted: {lbl['recipient_name'] or 'unknown'}, ZIP: {lbl['zip5'] or 'none'})",
                    },
                    folder_cache,
                    report,
                )
                continue

            order_num = matched_cand['order_number']
            platform = matched_cand.get('platform') or lbl.get('platform_hint') or 'Other'
            label_counts_per_order[order_num] = label_counts_per_order.get(order_num, 0) + 1
            count = label_counts_per_order[order_num]
            out_name = f"{order_num}_label.pdf" if count == 1 else f"{order_num}_label_{count}.pdf"

            try:
                folders = ensure_order_folders(
                    drive_service,
                    date_folder_name=date_folder_name,
                    platform=platform,
                    order_number=order_num,
                    cache=folder_cache,
                )
                uploaded = upload_pdf_bytes(drive_service, lbl['pdf_bytes'], out_name, folders['order_id'])
                # Prefer the clean packing-slip recipient name when available (avoids OCR artifacts)
                display_recipient = matched_cand.get('recipient_name') or lbl['recipient_name']
                report['labels_uploaded'].append({
                    'platform': platform,
                    'order_number': order_num,
                    'recipient_name': display_recipient,
                    'tracking_number': lbl['tracking_number'],
                    'match_reason': match_reason,
                    'filename': uploaded['name'],
                    'url': uploaded['web_view_link'],
                    'source_file': filename,
                })

                # Record tracking hyperlink + full order metadata (for auto-inserting if missing from sheet)
                if order_num not in tracking_updates:
                    tracking_updates[order_num] = {
                        'tracking_number': lbl['tracking_number'],
                        'label_url': uploaded['web_view_link'],
                        'label_filename': uploaded['name'],
                        'platform': platform,
                        'buyer_name': display_recipient,
                        'item_title': matched_cand.get('item_title', ''),
                        'quantity': matched_cand.get('quantity', 1),
                        'item_number': matched_cand.get('item_number', ''),
                        'condition': matched_cand.get('condition', 'USED'),
                    }
            except Exception as e:
                report['errors'].append(f"Drive upload failed for label {order_num}: {e}")

    # 4. Auto-fill clickable Tracking hyperlinks (and auto-insert any missing orders) in today's Google Sheet
    if sheets_service and tracking_updates:
        try:
            sheet_update = update_tracking_links_in_sheet(
                sheets_service,
                spreadsheet_id,
                daily_sheet_name,
                tracking_updates,
                date_str=date_folder_name,
            )
            report['tracking_updated_rows'] = sheet_update['updated_rows']
            report['inserted_missing_orders'] = sheet_update.get('inserted_orders', [])
            report['tracking_not_found_in_sheet'] = sheet_update['not_found_orders']
        except Exception as e:
            report['errors'].append(f"Failed to update tracking links in sheet '{daily_sheet_name}': {e}")

    return report


def _upload_unmatched_page(drive_service, date_folder_name, doc_type, item, folder_cache, report):
    base = os.path.splitext(os.path.basename(item['source_filename'] or 'file'))[0]
    out_name = f"unmatched_{doc_type}_{base}_p{item['page_number']}.pdf"
    url = ''
    try:
        unmatched_folder_id = ensure_unmatched_folder(drive_service, date_folder_name, cache=folder_cache)
        uploaded = upload_pdf_bytes(drive_service, item['pdf_bytes'], out_name, unmatched_folder_id)
        url = uploaded['web_view_link']
    except Exception as e:
        report['errors'].append(f"Failed to upload unmatched page '{out_name}': {e}")

    report['unmatched'].append({
        'doc_type': doc_type,
        'source_file': item['source_filename'],
        'page_number': item['page_number'],
        'reason': item.get('reason', 'Unmatched'),
        'filename': out_name,
        'url': url,
    })
