import json
import os
import re
from datetime import datetime

import requests
import urllib3

from app.modules.orders.order_list.config import SYNOLOGY_CONFIG_FILE

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def detect_synology_marketplace_folder(filename):
    """
    Maps an uploaded bulk PDF filename (e.g. 'amazon_renew_12-11.pdf', 'label-ebay-mekong-....pdf',
    'Label-ECWID-....pdf') to the exact Synology folder under:
      /Shipping/<YYYY>/<Mon YYYY>/Printed and Unshipped by Ajax/<Marketplace>
    """
    low = (filename or '').lower()
    norm = re.sub(r'[\s_\-\[\]()]+', ' ', low)

    if 'amazon' in norm or 'amz' in norm:
        if 'renew' in norm:
            return 'Amazon Renew'
        return 'Amazon'
    if 'ebay' in norm or 'mekong' in norm or 'dragon' in norm:
        if 'dragon' in norm:
            return 'Ebay Dragon'
        if 'mekong' in norm:
            return 'Ebay Mekong'
        return 'Ebay USAV'
    if 'ecwid' in norm:
        return 'ECWID'
    if 'shopify' in norm:
        return 'Shopify'
    if 'walmart' in norm or 'wallmart' in norm:
        return 'Walmart'
    return 'Other'


def build_synology_target_dir(date_str, marketplace_folder, base_root='/Shipping', subfolder='Printed and Unshipped by Ajax'):
    """
    Builds the Synology File Station path:
      /Shipping/<YYYY>/<Mon YYYY>/Printed and Unshipped by Ajax/<Marketplace>
    Example for date_str='12_11_2026', marketplace='Amazon Renew':
      /Shipping/2026/Dec 2026/Printed and Unshipped by Ajax/Amazon Renew
    """
    try:
        dt = datetime.strptime(date_str, '%m_%d_%Y')
    except Exception:
        dt = datetime.now()
    year_str = dt.strftime('%Y')
    month_year_str = dt.strftime('%b %Y')  # e.g. 'Dec 2026'
    return f"{base_root.rstrip('/')}/{year_str}/{month_year_str}/{subfolder}/{marketplace_folder}"


def load_synology_config(config_path=SYNOLOGY_CONFIG_FILE):
    if not os.path.exists(config_path):
        return None
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            cfg = json.load(f)
        if cfg.get('url') and cfg.get('username') and cfg.get('password'):
            return cfg
    except Exception as e:
        print(f"Warning: Could not read Synology config '{config_path}': {e}")
    return None


def _resolve_base_url(session, configured_url):
    """Follows redirects (e.g. QuickConnect -> direct/relay DSM URL) to obtain the working base URL."""
    url = configured_url.rstrip('/')
    try:
        resp = session.get(url, allow_redirects=True, timeout=20, verify=False)
        # Extract scheme://host[:port] from final redirected URL
        m = re.match(r'^(https?://[^/]+)', resp.url)
        if m:
            return m.group(1)
    except Exception as e:
        print(f"Warning: QuickConnect redirect check failed for '{url}': {e}")
    return url


def _synology_login(session, base_url, username, password):
    resp = session.get(
        f"{base_url}/webapi/auth.cgi",
        params={
            'api': 'SYNO.API.Auth',
            'version': '6',
            'method': 'login',
            'account': username,
            'passwd': password,
            'session': 'FileStation',
            'format': 'sid',
        },
        timeout=20,
        verify=False,
    )
    data = resp.json()
    if not data.get('success'):
        raise RuntimeError(f"Synology login failed: {data.get('error')}")
    return data['data']['sid']


def _synology_logout(session, base_url, sid):
    try:
        session.get(
            f"{base_url}/webapi/auth.cgi",
            params={
                'api': 'SYNO.API.Auth',
                'version': '6',
                'method': 'logout',
                'session': 'FileStation',
                '_sid': sid,
            },
            timeout=10,
            verify=False,
        )
    except Exception:
        pass


def _ensure_synology_folder(session, base_url, sid, full_path):
    """Creates the directory hierarchy on Synology if it does not already exist."""
    parent_path, folder_name = full_path.rsplit('/', 1)
    resp = session.get(
        f"{base_url}/webapi/entry.cgi",
        params={
            'api': 'SYNO.FileStation.CreateFolder',
            'version': '2',
            'method': 'create',
            'folder_path': json.dumps([parent_path]),
            'name': json.dumps([folder_name]),
            'force_parent': 'true',
            '_sid': sid,
        },
        timeout=20,
        verify=False,
    )
    data = resp.json()
    if not data.get('success'):
        # Error 1100/1101 can mean folder already exists; upload will confirm
        print(f"Note: Synology CreateFolder response for '{full_path}': {data}")


def upload_uncut_pdfs_to_synology(files_list, date_str, config_path=SYNOLOGY_CONFIG_FILE):
    """
    Uploads original uncut/unsplit packing slip & label PDFs to the configured Synology NAS
    under /Shipping/<YYYY>/<Mon YYYY>/Printed and Unshipped by Ajax/<Marketplace>/.

    files_list: list of (filename, pdf_bytes)
    Returns dict: {'enabled': bool, 'uploaded': list[dict], 'errors': list[str]}
    """
    result = {'enabled': False, 'uploaded': [], 'errors': []}
    if not files_list:
        return result

    cfg = load_synology_config(config_path)
    if not cfg:
        return result

    result['enabled'] = True
    base_root = cfg.get('base_root', '/Shipping')
    subfolder = cfg.get('subfolder', 'Printed and Unshipped by Ajax')

    session = requests.Session()
    sid = None
    try:
        base_url = _resolve_base_url(session, cfg['url'])
        sid = _synology_login(session, base_url, cfg['username'], cfg['password'])

        ensured_dirs = set()
        for filename, pdf_bytes in files_list:
            marketplace = detect_synology_marketplace_folder(filename)
            dest_dir = build_synology_target_dir(date_str, marketplace, base_root=base_root, subfolder=subfolder)

            if dest_dir not in ensured_dirs:
                _ensure_synology_folder(session, base_url, sid, dest_dir)
                ensured_dirs.add(dest_dir)

            try:
                resp = session.post(
                    f"{base_url}/webapi/entry.cgi",
                    params={
                        'api': 'SYNO.FileStation.Upload',
                        'version': '2',
                        'method': 'upload',
                        '_sid': sid,
                    },
                    data={
                        'path': dest_dir,
                        'create_parents': 'true',
                        'overwrite': 'true',
                    },
                    files={
                        'file': (os.path.basename(filename), pdf_bytes, 'application/pdf'),
                    },
                    timeout=60,
                    verify=False,
                )
                data = resp.json()
                if not data.get('success'):
                    result['errors'].append(f"Synology upload failed for '{filename}' -> {dest_dir}: {data.get('error')}")
                else:
                    result['uploaded'].append({
                        'filename': os.path.basename(filename),
                        'marketplace': marketplace,
                        'path': f"{dest_dir}/{os.path.basename(filename)}",
                    })
            except Exception as e:
                result['errors'].append(f"Synology upload error for '{filename}': {e}")
    except Exception as e:
        result['errors'].append(f"Synology NAS connection error: {e}")
    finally:
        if sid:
            _synology_logout(session, base_url, sid)
        session.close()

    return result
