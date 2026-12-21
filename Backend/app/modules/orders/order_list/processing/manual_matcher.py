import io
import json
import math
import os
import re
import time
from collections import Counter

import pymupdf
import qrcode
from PIL import Image, ImageDraw, ImageFont

from app.modules.orders.order_list.config import (
    LOOKUP_SPREADSHEET_ID,
    MANUALS_DRIVE_FOLDER_ID,
    MANUAL_OVERRIDES_SHEET_NAME,
)
from app.modules.orders.order_list.api.google_sheets import (
    create_sheet,
    get_sheet_id_by_name,
    read_sheet_data,
)

_CATALOG_CACHE = {'entries': [], 'loaded_at': 0.0, 'idf_word': {}, 'idf_char': {}}
_CATALOG_TTL_SECONDS = 86400  # 24 hours (shared via disk cache across Gunicorn workers)
_CATALOG_DISK_PATH = '/tmp/manual_catalog_cache.json'
_PUBLIC_IDS_CACHE = set()

_STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static')
QR_LOGO_PATH = os.path.join(_STATIC_DIR, 'qr_logo.png')

# Folders/files to ignore as internal-only when indexing customer manuals
_INTERNAL_FOLDER_KEYWORDS = (
    '1 templates',
    'stock labels',
    'set-up screen shots',
    'iso update',
    'iso cd update',
)
_INTERNAL_FILE_KEYWORDS = (
    'label 3x10',
    'sku -',
    'not brand new',
    'motherboard',
    'circuit board',
    'drop ship',
    'comparison chart',
    'comparision chart',
    'packing list',
)

# Marketplace noise & generic words stripped before TF-IDF vectorization
_BOILERPLATE_PHRASES = (
    r'\bcertified\s+refurbished\b',
    r'\brefurbished\b',
    r'\brenewed\b',
    r'\bpre-?owned\b',
    r'\blimited[- ]edition\b',
    r'\bamazon\s+exclusive\b',
    r'\bcompatible\s+with\s+alexa.*$',
    r'\bfor\s+holiday\s+family\s+entertainment\b',
    r'\busav\s+bundle.*$',
    r'\btested\s+works\s+great\b',
    r'\bused\s*-\s*very\s+good\b',
    r'\bcondition\s*note\s*:.*$',
)

_STOP_WORDS = {
    'bose', 'manual', 'manuals', 'pdf', 'qr', 'code', 'all', 'other', 'the',
    'for', 'and', 'with', 'en', 'og', 'owg', 'owners', 'owner', 'guide',
    'english', 'new', 'used', 'black', 'white', 'silver', 'gray', 'grey',
    'blue', 'red', 'espresso', 'platinum', 'graphite', 'titanium', 'burgundy',
    'midnight', 'usav', 'bundle', 'refurbished', 'renewed', 'certified',
    'tested', 'works', 'great', 'oem', 'original', 'genuine', 'special',
    'note', 'connecting', 'model', 'edition', 'limited', 'ebay', 'amazon',
    'player', 'alarm', 'only',
}

# Bose brand / product-family markers (rejects non-Bose items like Guitar Hero / Rock Band)
_BOSE_MARKERS = (
    'bose', 'wave', 'soundlink', 'sounddock', 'soundtouch', 'cinemate',
    'acoustimass', 'lifestyle', 'solo', 'companion', 'awr', 'vcs', 'quietcomfort',
    'freespace', 'panaray', 'omnibose', 'omnijewel', 'videowave', 'sl2', 'sm-2',
    'hkts', 'harman',
)

# Canonical Bose alphanumeric model codes -> family token (bridges AWR1W1 <-> AWR1-1W, etc.)
_CANONICAL_MODEL_PATTERNS = [
    (re.compile(r'\bawr1[\s-]*(?:1w|1g|w1|g1)\b', re.IGNORECASE), 'code_awr1_clock'),
    (re.compile(r'\bawr1[\s-]*b2\b', re.IGNORECASE), 'code_awr1b2'),
    (re.compile(r'\bawrc[\s-]*1[pg]\b', re.IGNORECASE), 'code_awrc1_cd'),
    (re.compile(r'\bawrcc[\s-]*[12]\b', re.IGNORECASE), 'code_awrcc_wms2'),
    (re.compile(r'\bcd[\s-]*3000\b', re.IGNORECASE), 'code_cd3000'),
    (re.compile(r'\b(?:av)?3[\s.\-·]*2[\s.\-·]*1\b', re.IGNORECASE), 'code_321'),
    (re.compile(r'\bvcs[\s-]*10\b', re.IGNORECASE), 'code_vcs10'),
    (re.compile(r'\bvcs[\s-]*30\b', re.IGNORECASE), 'code_vcs30'),
    (re.compile(r'\bsm[\s-]*2\b', re.IGNORECASE), 'code_sm2'),
    (re.compile(r'\bsl[\s-]*2\b', re.IGNORECASE), 'code_sl2'),
    (re.compile(r'\bsd[\s-]*10\b', re.IGNORECASE), 'code_sounddock10'),
]

_WORD_SYNONYMS = {
    'wms': 'wave music system',
    'awms': 'acoustic wave music system',
    'sd10': 'sounddock 10',
    'bt': 'bluetooth',
    'st': 'soundtouch',
    'wrcd': 'wave radio cd',
    'wr': 'wave radio',
    'ms': 'music system',
    'soundbars': 'soundbar',
    'speakers': 'speaker',
    'remotes': 'remote',
    'adapters': 'adapter',
    'stands': 'stand',
    'mounts': 'mount',
    'subwoofers': 'subwoofer',
    'changers': 'changer',
}


def _normalize_sku_base(sku):
    """Extracts 5-digit zero-padded base USAV SKU (e.g. '04915-BL' -> '04915', '799' -> '00799')."""
    if sku is None:
        return ''
    s = str(sku).strip()
    m = re.match(r'^(\d{3,6})(?:-[A-Za-z0-9]+)?$', s)
    if not m:
        return ''
    return m.group(1).zfill(5)


def _extract_skus_from_text(text):
    """Finds 5-digit USAV SKUs in folder names (e.g. 'TV Speaker 00799', '130 00867-SB')."""
    return list({m.group(1) for m in re.finditer(r'\b(0\d{4})\b', text or '')})


def _clean_text_for_ir(text):
    """Strips trademark symbols, marketplace boilerplate, and normalizes punctuation."""
    if not text:
        return ''
    s = str(text).lower()
    s = s.replace('®', ' ').replace('™', ' ').replace('·', '-').replace('–', '-').replace('—', '-')
    for pat in _BOILERPLATE_PHRASES:
        s = re.sub(pat, ' ', s, flags=re.IGNORECASE)
    return s


def _extract_canonical_codes(text):
    """Extracts canonical Bose model-family codes from text."""
    codes = set()
    for pat, code_tok in _CANONICAL_MODEL_PATTERNS:
        if pat.search(text or ''):
            codes.add(code_tok)
    return codes


def _extract_series_tags(text):
    """
    Extracts normalized series tags ('series_1'..'series_4') from phrases like:
      - 'Series I', 'Series II', 'Series III', 'Series IV'
      - 'Wave Music System III', 'Wave Radio III', 'SoundLink Color II', 'Wave Music System IV'
    """
    s = _clean_text_for_ir(text)
    tags = set()
    roman_map = {'i': '1', 'ii': '2', 'iii': '3', 'iv': '4', '1': '1', '2': '2', '3': '3', '4': '4'}

    for m in re.finditer(r'\bseries\s+(iv|iii|ii|i|[1-4])\b', s):
        tags.add(f"series_{roman_map[m.group(1)]}")
    for m in re.finditer(r'\b(?:wave\s+(?:music\s+system|radio)|soundlink\s+\w+|sounddock|cinemate|lifestyle|solo|wms|wr)\s+(iv|iii|ii)\b', s):
        tags.add(f"series_{roman_map[m.group(1)]}")
    # Also catch 'wr_3', 'wms_iii', 'series2', 'series3' in PDF filenames
    for m in re.finditer(r'\b(?:series|wms|wr|sounddock)[_\s-]*(iv|iii|ii|[234])\b', s):
        tags.add(f"series_{roman_map[m.group(1)]}")
    # Catch standalone Roman numeral II/III/IV after product tokens (e.g. 'Bluetooth Speaker II')
    for m in re.finditer(r'\b(iv|iii|ii)\b', s):
        tags.add(f"series_{roman_map[m.group(1)]}")

    return tags


def _tokenize_words(text):
    """Produces normalized word tokens (including canonical model codes & series tags)."""
    s = _clean_text_for_ir(text)
    codes = _extract_canonical_codes(s)
    series_tags = _extract_series_tags(s)

    cleaned = re.sub(r'[^a-z0-9\s]', ' ', s)
    expanded = []
    for tok in cleaned.split():
        if tok in _WORD_SYNONYMS:
            expanded.extend(_WORD_SYNONYMS[tok].split())
        else:
            expanded.append(tok)

    tokens = []
    for tok in expanded:
        if tok in _STOP_WORDS:
            continue
        if tok in ('i', 'ii', 'iii', 'iv', 'series'):
            continue  # Captured cleanly via series_1..series_4
        if len(tok) == 1 and not tok.isdigit():
            continue
        if re.match(r'^0\d{4}$', tok):
            continue  # 5-digit USAV SKUs handled by exact SKU layer
        tokens.append(tok)

    tokens.extend(sorted(codes))
    tokens.extend(sorted(series_tags))
    return tokens


def _char_ngrams(tokens, n_values=(3, 4)):
    """Generates character n-grams over meaningful tokens (bridges AWR1W1 <-> AWR1-1W, SoundDock <-> Sound Dock)."""
    # Exclude synthetic code_/series_ tags from char n-grams
    raw_words = [t for t in tokens if not t.startswith(('code_', 'series_')) and len(t) >= 3]
    joined = ' '.join(raw_words)
    compact = ''.join(raw_words)
    grams = []
    for src in (joined, compact):
        for n in n_values:
            if len(src) >= n:
                grams.extend(src[i:i + n] for i in range(len(src) - n + 1))
    return grams


def _build_tfidf_index(entries):
    """Computes smooth IDF tables and pre-normalized TF-IDF vectors for all catalog entries."""
    n_docs = len(entries)
    if n_docs == 0:
        return {}, {}

    df_word = Counter()
    df_char = Counter()

    for e in entries:
        text_for_ir = e.get('ir_text') or e.get('path', '')
        w_toks = _tokenize_words(text_for_ir)
        c_toks = _char_ngrams(w_toks)
        e['_w_tf'] = Counter(w_toks)
        e['_c_tf'] = Counter(c_toks)
        e['_codes'] = _extract_canonical_codes(text_for_ir)
        e['_series'] = _extract_series_tags(text_for_ir)
        for t in e['_w_tf']:
            df_word[t] += 1
        for g in e['_c_tf']:
            df_char[g] += 1

    idf_word = {t: math.log((n_docs + 1) / (df + 1)) + 1.0 for t, df in df_word.items()}
    idf_char = {g: math.log((n_docs + 1) / (df + 1)) + 1.0 for g, df in df_char.items()}

    for e in entries:
        e['_w_vec'], e['_w_norm'] = _to_tfidf_vec(e['_w_tf'], idf_word)
        e['_c_vec'], e['_c_norm'] = _to_tfidf_vec(e['_c_tf'], idf_char)

    return idf_word, idf_char


def _to_tfidf_vec(tf_counter, idf_map):
    vec = {}
    norm_sq = 0.0
    for term, count in tf_counter.items():
        idf = idf_map.get(term)
        if idf is None:
            continue
        weight = (1.0 + math.log(count)) * idf
        vec[term] = weight
        norm_sq += weight * weight
    return vec, math.sqrt(norm_sq)


def _cosine_sim(vec_a, norm_a, vec_b, norm_b):
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    # Iterate over smaller dict for speed
    if len(vec_a) > len(vec_b):
        vec_a, vec_b = vec_b, vec_a
    dot = sum(w * vec_b.get(t, 0.0) for t, w in vec_a.items())
    return dot / (norm_a * norm_b)


def _is_internal_folder(name):
    low = (name or '').lower()
    return any(k in low for k in _INTERNAL_FOLDER_KEYWORDS)


def _is_internal_file(name):
    low = (name or '').lower()
    if name.startswith('~$') or low in ('.ds_store', 'thumbs.db', 'desktop.ini'):
        return True
    return any(k in low for k in _INTERNAL_FILE_KEYWORDS)


def _load_catalog_from_disk(now):
    if not os.path.exists(_CATALOG_DISK_PATH):
        return None
    try:
        with open(_CATALOG_DISK_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        loaded_at = float(data.get('loaded_at', 0.0))
        if (now - loaded_at) >= _CATALOG_TTL_SECONDS:
            return None
        entries = data.get('entries', [])
        if entries:
            return entries, loaded_at
    except Exception as e:
        print(f"Warning: Failed reading disk manual catalog cache: {e}")
    return None


def _save_catalog_to_disk(entries, loaded_at):
    try:
        serializable = []
        for item in entries:
            serializable.append({
                'display_name': item['display_name'],
                'path': item['path'],
                'ir_text': item.get('ir_text', item['path']),
                'skus': item.get('skus', []),
                'target_type': item['target_type'],
                'target_id': item['target_id'],
                'target_url': item['target_url'],
                'pdf_count': item.get('pdf_count', 1),
            })
        tmp_path = f"{_CATALOG_DISK_PATH}.tmp"
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump({'loaded_at': loaded_at, 'entries': serializable}, f)
        os.replace(tmp_path, _CATALOG_DISK_PATH)
    except Exception as e:
        print(f"Warning: Failed writing disk manual catalog cache: {e}")


def load_manual_catalog(drive_service, folder_id=MANUALS_DRIVE_FOLDER_ID, force_refresh=False):
    """
    Scans the 1 Bose Manual Drive folder and builds a TF-IDF indexed catalog of customer PDF manuals.
    Uses a shared disk cache (/tmp/manual_catalog_cache.json, 24h TTL) across Gunicorn workers.
    """
    now = time.time()
    if not force_refresh:
        if _CATALOG_CACHE['entries'] and (now - _CATALOG_CACHE['loaded_at']) < _CATALOG_TTL_SECONDS:
            return _CATALOG_CACHE['entries']
        disk_cached = _load_catalog_from_disk(now)
        if disk_cached is not None:
            entries, loaded_at = disk_cached
            idf_w, idf_c = _build_tfidf_index(entries)
            _CATALOG_CACHE.update({'entries': entries, 'loaded_at': loaded_at, 'idf_word': idf_w, 'idf_char': idf_c})
            print(f"Loaded & indexed {len(entries)} customer manual entries from disk cache.")
            return entries

    entries = []

    def walk(parent_id, path_parts):
        page_token = None
        pdfs_here = []
        subfolders = []

        while True:
            resp = drive_service.files().list(
                q=f"'{parent_id}' in parents and trashed = false",
                fields="nextPageToken, files(id, name, mimeType)",
                pageSize=200,
                pageToken=page_token,
                orderBy="folder,name",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            ).execute()
            for it in resp.get('files', []):
                name = it['name']
                if it['mimeType'] == 'application/vnd.google-apps.folder':
                    if not _is_internal_folder(name):
                        subfolders.append((it['id'], name))
                elif name.lower().endswith('.pdf') and not _is_internal_file(name):
                    pdfs_here.append(it)
            page_token = resp.get('nextPageToken')
            if not page_token:
                break

        if pdfs_here and path_parts:
            full_path = ' / '.join(path_parts)
            is_shared_pdf_dir = path_parts[-1].strip().lower() == 'manual pdf'
            if is_shared_pdf_dir and len(pdfs_here) > 1:
                for pdf in pdfs_here:
                    stem = os.path.splitext(pdf['name'])[0]
                    display_name = f"{path_parts[-2]} - {stem}" if len(path_parts) >= 2 else stem
                    entries.append({
                        'display_name': display_name,
                        'path': f"{full_path} / {pdf['name']}",
                        'ir_text': f"{full_path} {stem}",
                        'skus': _extract_skus_from_text(full_path + ' ' + pdf['name']),
                        'target_type': 'file',
                        'target_id': pdf['id'],
                        'target_url': f"https://drive.google.com/file/d/{pdf['id']}/view",
                        'pdf_count': 1,
                    })
            else:
                display_name = ' - '.join(path_parts[-2:]) if len(path_parts) >= 2 else path_parts[-1]
                display_clean = re.sub(r'\s*\b0\d{4}(?:-[A-Za-z0-9]+)?\b', '', display_name).strip(' -')
                if len(pdfs_here) >= 2:
                    target_type = 'folder'
                    target_id = parent_id
                    target_url = f"https://drive.google.com/drive/folders/{parent_id}"
                else:
                    target_type = 'file'
                    target_id = pdfs_here[0]['id']
                    target_url = f"https://drive.google.com/file/d/{pdfs_here[0]['id']}/view"

                pdf_names = ' '.join(os.path.splitext(p['name'])[0] for p in pdfs_here)
                entries.append({
                    'display_name': display_clean or display_name,
                    'path': full_path,
                    'ir_text': f"{full_path} {pdf_names}",
                    'skus': _extract_skus_from_text(full_path),
                    'target_type': target_type,
                    'target_id': target_id,
                    'target_url': target_url,
                    'pdf_count': len(pdfs_here),
                })

        for sub_id, sub_name in subfolders:
            walk(sub_id, path_parts + [sub_name])

    walk(folder_id, [])
    idf_w, idf_c = _build_tfidf_index(entries)
    _CATALOG_CACHE.update({'entries': entries, 'loaded_at': now, 'idf_word': idf_w, 'idf_char': idf_c})
    _save_catalog_to_disk(entries, now)
    print(f"Loaded & indexed {len(entries)} customer manual entries from Drive folder '{folder_id}'.")
    return entries


def ensure_public_reader(drive_service, file_or_folder_id):
    """Ensures 'Anyone with the link' has Viewer access so customers can scan and open the QR link."""
    if not file_or_folder_id or file_or_folder_id in _PUBLIC_IDS_CACHE:
        return True
    try:
        perms = drive_service.permissions().list(
            fileId=file_or_folder_id,
            fields='permissions(type,role)',
            supportsAllDrives=True,
        ).execute().get('permissions', [])
        if any(p.get('type') == 'anyone' and p.get('role') in ('reader', 'commenter', 'writer') for p in perms):
            _PUBLIC_IDS_CACHE.add(file_or_folder_id)
            return True

        drive_service.permissions().create(
            fileId=file_or_folder_id,
            body={'type': 'anyone', 'role': 'reader'},
            supportsAllDrives=True,
        ).execute()
        _PUBLIC_IDS_CACHE.add(file_or_folder_id)
        return True
    except Exception as e:
        print(f"Warning: Could not set public viewer permission on '{file_or_folder_id}': {e}")
        return False


def _parse_drive_url(url):
    """Extracts (target_type, target_id, clean_url) from a Google Drive file or folder URL."""
    s = (url or '').strip()
    if not s:
        return None, None, ''
    m_folder = re.search(r'drive\.google\.com/drive/(?:u/\d+/)?folders/([A-Za-z0-9_-]+)', s)
    if m_folder:
        fid = m_folder.group(1)
        return 'folder', fid, f"https://drive.google.com/drive/folders/{fid}"
    m_file = re.search(r'drive\.google\.com/file/d/([A-Za-z0-9_-]+)', s)
    if m_file:
        fid = m_file.group(1)
        return 'file', fid, f"https://drive.google.com/file/d/{fid}/view"
    m_id = re.search(r'[?&]id=([A-Za-z0-9_-]+)', s)
    if m_id:
        fid = m_id.group(1)
        return 'file', fid, f"https://drive.google.com/file/d/{fid}/view"
    # Allow arbitrary external manual URLs too (no Drive permission call needed)
    if s.startswith(('http://', 'https://')):
        return 'link', None, s
    return None, None, ''


def load_manual_overrides(sheets_service, spreadsheet_id=LOOKUP_SPREADSHEET_ID, sheet_name=MANUAL_OVERRIDES_SHEET_NAME):
    """
    Loads human-curated manual override rules from the 'Manual_Overrides' tab in the Lookup Spreadsheet.
    Auto-creates the tab with headers if it does not exist yet.
    Columns: [ASIN / Item Number, USAV SKU, Item Title / Keyword, Manual Drive URL, Display Label]
    """
    if not sheets_service:
        return []

    try:
        sheet_id = get_sheet_id_by_name(sheets_service, spreadsheet_id, sheet_name)
        if sheet_id is None:
            sheet_id = create_sheet(sheets_service, spreadsheet_id, sheet_name)
            if sheet_id is not None:
                headers = [['ASIN / Item Number', 'USAV SKU', 'Item Title / Keyword', 'Manual Drive URL', 'Display Label (Optional)']]
                sheets_service.spreadsheets().values().update(
                    spreadsheetId=spreadsheet_id,
                    range=f"'{sheet_name}'!A1:E1",
                    valueInputOption='USER_ENTERED',
                    body={'values': headers},
                ).execute()
                sheets_service.spreadsheets().batchUpdate(
                    spreadsheetId=spreadsheet_id,
                    body={'requests': [{
                        'repeatCell': {
                            'range': {'sheetId': sheet_id, 'startRowIndex': 0, 'endRowIndex': 1, 'startColumnIndex': 0, 'endColumnIndex': 5},
                            'cell': {'userEnteredFormat': {'backgroundColor': {'red': 0.12, 'green': 0.23, 'blue': 0.54}, 'textFormat': {'foregroundColor': {'red': 1.0, 'green': 1.0, 'blue': 1.0}, 'bold': True}}},
                            'fields': 'userEnteredFormat(backgroundColor,textFormat)',
                        }
                    }]},
                ).execute()
            return []

        rows = read_sheet_data(sheets_service, spreadsheet_id, f"'{sheet_name}'!A:E")
        if not rows or len(rows) < 2:
            return []

        overrides = []
        for row in rows[1:]:
            item_num = str(row[0]).strip().lstrip("'").upper() if len(row) > 0 and row[0] is not None else ''
            sku_raw = str(row[1]).strip() if len(row) > 1 and row[1] is not None else ''
            keyword = str(row[2]).strip() if len(row) > 2 and row[2] is not None else ''
            url_raw = str(row[3]).strip() if len(row) > 3 and row[3] is not None else ''
            label = str(row[4]).strip() if len(row) > 4 and row[4] is not None else ''

            target_type, target_id, clean_url = _parse_drive_url(url_raw)
            if not clean_url or not (item_num or sku_raw or keyword):
                continue

            overrides.append({
                'item_number': item_num,
                'sku_base': _normalize_sku_base(sku_raw),
                'keyword_clean': _clean_text_for_ir(keyword).strip(),
                'display_name': label or keyword or item_num or sku_raw or 'Product Manual',
                'target_type': target_type,
                'target_id': target_id,
                'target_url': clean_url,
            })
        return overrides
    except Exception as e:
        print(f"Warning: Could not load Manual_Overrides tab: {e}")
        return []


def match_manual_for_order(item_title, usav_sku, catalog, item_number='', overrides=None):
    """
    Matches an order to a customer manual entry using a 4-layer IR pipeline:
      0. Human-in-the-loop Manual_Overrides sheet (ASIN/Item #, USAV SKU, or Title/Keyword)
      1. Exact 5-digit base USAV SKU match from Drive folders
      2. Non-Bose guard (prevents false positives on non-Bose products)
      3. Composite TF-IDF Word Cosine + Character N-Gram Cosine + Canonical Model Code
         + Series/Device-Type contradiction penalties
    Returns (entry_dict, match_reason) or (None, '').
    """
    # 0. Human-in-the-loop Override Sheet (highest priority, always live)
    if overrides:
        norm_item_num = str(item_number or '').strip().lstrip("'").upper()
        base_sku_ovr = _normalize_sku_base(usav_sku)
        clean_title_ovr = _clean_text_for_ir(item_title or '').strip()

        if norm_item_num:
            for ovr in overrides:
                if ovr['item_number'] and ovr['item_number'] == norm_item_num:
                    return ovr, f"Override ASIN/ID ({norm_item_num})"
        if base_sku_ovr:
            for ovr in overrides:
                if ovr['sku_base'] and ovr['sku_base'] == base_sku_ovr:
                    return ovr, f"Override SKU ({base_sku_ovr})"
        if clean_title_ovr:
            for ovr in overrides:
                kw = ovr['keyword_clean']
                if kw and (kw == clean_title_ovr or (len(kw) >= 5 and kw in clean_title_ovr)):
                    return ovr, "Override Keyword"

    if not catalog:
        return None, ''

    # Ensure TF-IDF index is built if catalog was passed in raw
    if '_w_vec' not in catalog[0]:
        idf_w, idf_c = _build_tfidf_index(catalog)
        _CATALOG_CACHE['idf_word'] = idf_w
        _CATALOG_CACHE['idf_char'] = idf_c
    else:
        idf_w = _CATALOG_CACHE['idf_word']
        idf_c = _CATALOG_CACHE['idf_char']

    # 1. Exact USAV SKU match
    base_sku = _normalize_sku_base(usav_sku)
    if base_sku:
        for entry in catalog:
            if base_sku in entry.get('skus', []):
                return entry, f"USAV SKU {base_sku}"

    if not item_title or not isinstance(item_title, str):
        return None, ''

    clean_q = _clean_text_for_ir(item_title)
    # 2. Brand/family guard: reject unrelated non-Bose items (e.g. Guitar Hero, Rock Band)
    if not any(marker in clean_q for marker in _BOSE_MARKERS):
        return None, ''

    q_words = _tokenize_words(clean_q)
    if not q_words:
        return None, ''

    q_chars = _char_ngrams(q_words)
    q_codes = _extract_canonical_codes(clean_q)
    q_series = _extract_series_tags(clean_q)

    q_w_vec, q_w_norm = _to_tfidf_vec(Counter(q_words), idf_w)
    q_c_vec, q_c_norm = _to_tfidf_vec(Counter(q_chars), idf_c)

    # Query structural flags for contradiction checks
    q_is_remote = 'remote' in clean_q and not any(k in clean_q for k in ('including remote', 'with remote', 'w/ remote', 'universal remote'))
    q_is_wave_radio_only = (
        'wave' in clean_q
        and 'radio' in clean_q
        and 'music system' not in clean_q
        and not re.search(r'\bcd\b|radio/cd|radio:cd|cd player', clean_q)
    )
    q_is_wave_ms = 'wave' in clean_q and 'music system' in clean_q and 'acoustic' not in clean_q
    q_is_changer_only = 'changer' in clean_q and 'music system' not in clean_q and 'acoustic' not in clean_q
    q_is_subwoofer_only = ('subwoofer' in clean_q or 'bass module' in clean_q or 'acoustimass module' in clean_q) and 'system' not in clean_q

    # Default unnumbered "Bose Wave Music System" (not Acoustic, not Radio Only) -> Series II (AWRCC1/2)
    if q_is_wave_ms and not q_series and not q_codes:
        q_series = {'series_2'}

    best_entry = None
    best_score = 0.0
    best_label = ''

    for entry in catalog:
        e_path_low = entry['path'].lower()
        w_sim = _cosine_sim(q_w_vec, q_w_norm, entry['_w_vec'], entry['_w_norm'])
        c_sim = _cosine_sim(q_c_vec, q_c_norm, entry['_c_vec'], entry['_c_norm'])

        code_overlap = q_codes & entry['_codes']
        code_bonus = 0.38 if code_overlap else 0.0

        score = 0.50 * w_sim + 0.35 * c_sim + code_bonus

        # Series contradiction penalty (e.g. Series III must NOT match Series II or IV)
        e_series = entry['_series']
        if q_series and e_series:
            if q_series & e_series:
                score += 0.08
            else:
                score -= 0.40

        # Structural device-type guards
        e_is_remote_dir = e_path_low.startswith('remotes')
        if q_is_remote and not e_is_remote_dir:
            score -= 0.35
        elif not q_is_remote and e_is_remote_dir:
            score -= 0.35

        if q_is_wave_radio_only:
            if 'radio only' in e_path_low or 'clock radio' in e_path_low:
                score += 0.14
            elif 'music system' in entry['display_name'].lower() or 'radio:cd' in e_path_low or 'wrcd' in e_path_low:
                score -= 0.30

        if q_is_wave_ms:
            if 'radio only' in e_path_low or 'clock radio' in e_path_low:
                score -= 0.25
            if 'bluetooth audio adapter' in e_path_low or 'soundlink adapter' in e_path_low:
                score -= 0.25

        # Prevent regular Wave Music System from matching Acoustic Wave Music System (AWMS)
        if 'acoustic' in e_path_low and 'acoustic' not in clean_q and 'code_cd3000' not in q_codes:
            score -= 0.25

        if q_is_changer_only and 'changer' not in e_path_low:
            score -= 0.30
        if not q_is_changer_only and 'multi cd changer' in e_path_low:
            score -= 0.25

        if q_is_subwoofer_only and not any(k in e_path_low for k in ('subwoofer', 'bass', 'acoustimass', '321', '3-2-1')):
            score -= 0.20

        # Prefer canonical SKU product folders over loose 'Manual PDF' / 'Other' folders
        if entry.get('skus'):
            score += 0.06
        if '/ other' in e_path_low or '/ manual pdf' in e_path_low:
            score -= 0.05

        if score > best_score:
            best_score = score
            best_entry = entry
            best_label = 'Model code' if code_overlap else 'TF-IDF'

    if best_entry and best_score >= 0.42:
        pct = min(99, int(best_score * 100))
        return best_entry, f"{best_label} ({pct}%)"

    return None, ''


def generate_branded_qr_card_png(url, caption="Scan for Product Manual", subtitle="", logo_path=QR_LOGO_PATH):
    """
    Generates a crisp QR code PNG (bytes) with the USAV Solutions logo centered inside,
    framed in a clean printable card with a caption below.
    """
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=2,
    )
    qr.add_data(url)
    qr.make(fit=True)
    qr_img = qr.make_image(fill_color="#111827", back_color="white").convert("RGBA")

    # Overlay centered USAV logo (~24% of QR width) with crisp white border
    if logo_path and os.path.exists(logo_path):
        logo = Image.open(logo_path).convert("RGBA")
        qr_w, qr_h = qr_img.size
        logo_target = int(qr_w * 0.24)
        logo.thumbnail((logo_target, logo_target), Image.Resampling.LANCZOS)

        pad = max(6, int(logo_target * 0.12))
        bg_w = logo.width + pad * 2
        bg_h = logo.height + pad * 2
        logo_bg = Image.new("RGBA", (bg_w, bg_h), (255, 255, 255, 255))
        logo_bg.paste(logo, (pad, pad), logo)

        pos = ((qr_w - bg_w) // 2, (qr_h - bg_h) // 2)
        qr_img.paste(logo_bg, pos, logo_bg)

    # Compose printable card with border and caption
    qr_w, qr_h = qr_img.size
    margin = 18
    text_area_h = 68 if subtitle else 44
    card_w = qr_w + margin * 2
    card_h = qr_h + margin * 2 + text_area_h

    card = Image.new("RGB", (card_w, card_h), "white")
    draw = ImageDraw.Draw(card)
    draw.rectangle([2, 2, card_w - 3, card_h - 3], outline="#1e3a8a", width=3)
    card.paste(qr_img.convert("RGB"), (margin, margin))

    try:
        font_bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
    except OSError:
        font_bold = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    text_y = margin + qr_h + 6
    bbox = draw.textbbox((0, 0), caption, font=font_bold)
    text_w = bbox[2] - bbox[0]
    draw.text(((card_w - text_w) // 2, text_y), caption, fill="#1e3a8a", font=font_bold)

    if subtitle:
        short_sub = subtitle if len(subtitle) <= 32 else subtitle[:29].rstrip() + "..."
        bbox2 = draw.textbbox((0, 0), short_sub, font=font_sub)
        sub_w = bbox2[2] - bbox2[0]
        draw.text(((card_w - sub_w) // 2, text_y + 26), short_sub, fill="#374151", font=font_sub)

    out = io.BytesIO()
    card.save(out, format="PNG")
    return out.getvalue()


def stamp_qr_on_packing_slip(pdf_bytes, url, product_label=""):
    """
    Stamps the USAV-branded QR code card onto open bottom whitespace of page 1 of a packing slip PDF.
    Checks existing text blocks to choose bottom-right or bottom-left without overlapping content.
    """
    qr_png = generate_branded_qr_card_png(
        url=url,
        caption="Scan for Manual",
        subtitle=product_label,
    )
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        page = doc[0]
        rect = page.rect
        card_w = 108  # ~1.5 inches
        card_h = 128  # ~1.78 inches
        margin_x = 34
        margin_y = 38  # Stay above browser print footer URLs

        candidates = [
            pymupdf.Rect(rect.width - card_w - margin_x, rect.height - card_h - margin_y, rect.width - margin_x, rect.height - margin_y),
            pymupdf.Rect(margin_x, rect.height - card_h - margin_y, margin_x + card_w, rect.height - margin_y),
            pymupdf.Rect((rect.width - card_w) / 2, rect.height - card_h - margin_y, (rect.width + card_w) / 2, rect.height - margin_y),
        ]

        text_rects = [pymupdf.Rect(b[:4]) for b in page.get_text("blocks") if len(b) >= 5 and str(b[4]).strip()]
        chosen_rect = candidates[0]
        for cand in candidates:
            if not any(cand.intersects(tr) for tr in text_rects):
                chosen_rect = cand
                break

        page.insert_image(chosen_rect, stream=qr_png, keep_proportion=True)
        return doc.tobytes()
    finally:
        doc.close()
