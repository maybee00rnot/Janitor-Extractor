# -*- coding: utf-8 -*-
"""
Добытчик токена JanitorAI из браузера пользователя.
Приоритет: Gecko-браузеры (Zen, Firefox и родня — куки открытым текстом)
        -> Chromium-куки (Chrome/Edge/Brave — DPAPI + AES-GCM)
        -> Chromium-localStorage (leveldb, запасной путь).
Читает ТОЛЬКО данные janitorai.com. Ничего не отправляет наружу.
"""
import os, re, json, time, glob, base64, shutil, sqlite3, tempfile
import ctypes
from ctypes import wintypes

JWT_RE = re.compile(r'eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}')
B64_RE = re.compile(r'[A-Za-z0-9+/]{60,}={0,2}')

CHROMIUM_BROWSERS = [
    ("Chrome",  os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data")),
    ("Edge",    os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Edge\User Data")),
    ("Brave",   os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data")),
    ("Vivaldi", os.path.expandvars(r"%LOCALAPPDATA%\Vivaldi\User Data")),
    ("Opera",   os.path.expandvars(r"%APPDATA%\Opera Software\Opera Stable")),
    ("Yandex",  os.path.expandvars(r"%LOCALAPPDATA%\Yandex\YandexBrowser\User Data")),
]

NEEDLES = [b'janitorai', 'janitorai'.encode('utf-16-le')]


# ---------- JWT утилиты ----------

def _jwt_payload(jwt):
    try:
        pl = jwt.split('.')[1]
        pl += '=' * ((4 - len(pl) % 4) % 4)
        return json.loads(base64.urlsafe_b64decode(pl))
    except Exception:
        return {}


def _is_janitor_jwt(jwt):
    p = _jwt_payload(jwt)
    try:
        hay = json.dumps(p, ensure_ascii=False).lower()
    except Exception:
        return False
    return ('supabase' in hay or 'janitor' in hay) and 'exp' in p


def _jwt_valid(jwt):
    exp = _jwt_payload(jwt).get('exp')
    return isinstance(exp, (int, float)) and exp > time.time()


def _pick_best(pairs):
    """pairs: [(browser, token)] -> самый свежий живой"""
    valid = [x for x in pairs if _jwt_valid(x[1])]
    pool = valid or list(pairs)
    if not pool:
        return None, None
    return max(pool, key=lambda x: _jwt_payload(x[1]).get('exp') or 0)


def parse_glued(text):
    """Склейка чанков localStorage/куков -> чистый access_token."""
    text = text.strip()
    if text.startswith('base64-'):
        try:
            dec = base64.b64decode(text[7:]).decode('utf-8', errors='ignore')
            m = re.search(r'"access_token"\s*:\s*"(eyJ[^"\s]+)"', dec)
            if m: return m.group(1)
        except Exception:
            pass
    m = re.search(r'"access_token"\s*:\s*"(eyJ[^"\s]+)"', text)
    if m: return m.group(1)
    if re.fullmatch(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', text):
        return text
    return None


def _copy_db_safe(src):
    """Копирует sqlite-базу (+wal/shm) во временную папку, чтобы не трогать живую."""
    if not os.path.isfile(src):
        return None
    tag = next(tempfile._get_candidate_names())
    tmp = os.path.join(tempfile.gettempdir(), 'lucian_db_%s.sqlite' % tag)
    try:
        shutil.copyfile(src, tmp)
    except Exception:
        return None
    for ext in ('-wal', '-shm'):
        s = src + ext
        if os.path.isfile(s):
            try:
                shutil.copyfile(s, tmp + ext)
            except Exception:
                pass
    return tmp


def _rm_tmp(tmp):
    for ext in ('', '-wal', '-shm'):
        try:
            if os.path.exists(tmp + ext):
                os.remove(tmp + ext)
        except Exception:
            pass


# ---------- Gecko (Zen / Firefox / LibreWolf / Waterfox...) ----------

def _gecko_profile_dirs():
    """Ищет профили Gecko-браузеров: root/Profiles/* у любого кандидата
    и root/* у известных Gecko-корней (стиль LibreWolf)."""
    found, seen = [], set()

    def add_dir(d):
        key = os.path.normcase(os.path.normpath(d))
        if key in seen:
            return
        if os.path.isdir(d) and (os.path.isfile(os.path.join(d, 'cookies.sqlite'))
                                 or os.path.isfile(os.path.join(d, 'webappsstore.sqlite'))):
            seen.add(key)
            found.append(d)

    for env in ('APPDATA', 'LOCALAPPDATA'):
        base = os.environ.get(env, '')
        if not base or not os.path.isdir(base):
            continue
        try:
            entries = os.listdir(base)
        except Exception:
            continue
        for entry in entries:
            root = os.path.join(base, entry)
            if not os.path.isdir(root):
                continue
            pdir = os.path.join(root, 'Profiles')
            if os.path.isdir(pdir):
                try:
                    for sub in os.listdir(pdir):
                        add_dir(os.path.join(pdir, sub))
                except Exception:
                    pass
            if entry.lower() in ('librewolf', 'zen', 'waterfox', 'floorp', 'firefox', 'pale moon'):
                try:
                    for sub in os.listdir(root):
                        add_dir(os.path.join(root, sub))
                except Exception:
                    pass
    return found


def scan_gecko():
    """Zen/Firefox и родня: куки и localStorage открытым текстом."""
    found = []
    for prof in _gecko_profile_dirs():
        label = 'Zen' if 'zen' in prof.lower() else 'Firefox'
        # --- куки ---
        ck = os.path.join(prof, 'cookies.sqlite')
        if os.path.isfile(ck):
            tmp = _copy_db_safe(ck)
            if tmp:
                try:
                    con = sqlite3.connect(tmp)
                    try:
                        rows = con.execute(
                            "SELECT name, value FROM moz_cookies "
                            "WHERE host LIKE '%janitor%' AND name LIKE 'sb-auth-auth-token%'"
                        ).fetchall()
                    except Exception:
                        rows = []
                    finally:
                        con.close()
                    chunks = {}
                    for k, v in rows:
                        m = re.match(r'sb-auth-auth-token\.(\d+)$', str(k))
                        if m and v:
                            chunks[int(m.group(1))] = v
                    if chunks:
                        full = ''.join(chunks[i] for i in sorted(chunks))
                        tok = parse_glued(full)
                        if tok and _is_janitor_jwt(tok):
                            found.append((label, tok))
                except Exception:
                    pass
                finally:
                    _rm_tmp(tmp)
        # --- localStorage ---
        ws = os.path.join(prof, 'webappsstore.sqlite')
        if os.path.isfile(ws):
            tmp = _copy_db_safe(ws)
            if tmp:
                try:
                    con = sqlite3.connect(tmp)
                    try:
                        rows = con.execute(
                            "SELECT key, value FROM webappsstore2 WHERE key LIKE 'sb-auth-auth-token%'"
                        ).fetchall()
                    except Exception:
                        rows = []
                    finally:
                        con.close()
                    chunks = {}
                    for k, v in rows:
                        m = re.match(r'sb-auth-auth-token\.(\d+)$', str(k))
                        if m and isinstance(v, str):
                            chunks[int(m.group(1))] = v
                    if chunks:
                        full = ''.join(chunks[i] for i in sorted(chunks))
                        tok = parse_glued(full)
                        if tok and _is_janitor_jwt(tok):
                            found.append((label, tok))
                except Exception:
                    pass
                finally:
                    _rm_tmp(tmp)
    if not found:
        return None, None
    return _pick_best(found)


# ---------- DPAPI + AES-GCM (куки Chromium) ----------

class _DATA_BLOB(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _dpapi_unprotect(data):
    bin_ = _DATA_BLOB()
    raw = (ctypes.c_char * len(data)).from_buffer_copy(data)
    bin_.cbData = len(data)
    bin_.pbData = ctypes.cast(raw, ctypes.POINTER(ctypes.c_char))
    bout = _DATA_BLOB()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(bout))
    if not ok:
        raise OSError('CryptUnprotectData failed')
    out = ctypes.string_at(bout.pbData, bout.cbData)
    ctypes.windll.kernel32.LocalFree(bout.pbData)
    return out


def _aesgcm_decrypt(encrypted, key):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = encrypted[3:15]
    return AESGCM(key).decrypt(nonce, encrypted[15:], None)


def _get_os_crypt_key(user_data_dir):
    ls = os.path.join(user_data_dir, 'Local State')
    with open(ls, 'r', encoding='utf-8') as f:
        state = json.load(f)
    ek = state.get('os_crypt', {}).get('encrypted_key', '')
    if not ek:
        return None
    raw = base64.b64decode(ek)
    if raw[:5] == b'DPAPI':
        raw = raw[5:]
    return _dpapi_unprotect(raw)


def _decrypt_cookie_value(encrypted, key):
    if not encrypted:
        return None, False
    if encrypted[:3] in (b'v10', b'v11'):
        try:
            return _aesgcm_decrypt(encrypted, key).decode('utf-8', errors='ignore'), True
        except Exception:
            return None, False
    try:
        return _dpapi_unprotect(encrypted).decode('utf-8', errors='ignore'), True
    except Exception:
        return None, False


def scan_chromium_cookies():
    """Куки sb-auth-auth-token.* домена janitorai.com в Chromium-браузерах."""
    found = []
    for bname, ud in CHROMIUM_BROWSERS:
        if not os.path.isdir(ud):
            continue
        try:
            key = _get_os_crypt_key(ud)
        except Exception:
            key = None
        cookie_dbs = glob.glob(os.path.join(ud, '*', 'Network', 'Cookies'))
        cookie_dbs += glob.glob(os.path.join(ud, '*', 'Cookies'))
        seen = set()
        for db in cookie_dbs:
            if db in seen:
                continue
            seen.add(db)
            tmp = _copy_db_safe(db)
            if not tmp:
                continue
            try:
                con = sqlite3.connect(tmp)
                try:
                    rows = con.execute(
                        "SELECT name, value, encrypted_value FROM cookies "
                        "WHERE host_key LIKE '%janitor%' AND name LIKE 'sb-auth-auth-token%'"
                    ).fetchall()
                finally:
                    con.close()
            except Exception:
                rows = []
            finally:
                _rm_tmp(tmp)
            chunks = {}
            for name, plain, enc in rows:
                val = None
                if plain:
                    val = plain
                elif enc and key:
                    val, ok = _decrypt_cookie_value(bytes(enc), key)
                    if not ok:
                        continue
                m = re.match(r'sb-auth-auth-token\.(\d+)$', str(name))
                if m and val:
                    chunks[int(m.group(1))] = val
            if chunks:
                full = ''.join(chunks[i] for i in sorted(chunks))
                tok = parse_glued(full)
                if tok and _is_janitor_jwt(tok):
                    found.append((bname, tok))
    if found:
        return _pick_best(found)
    return None, None


# ---------- localStorage (Chromium leveldb) ----------

def _read_bytes(path):
    try:
        with open(path, 'rb') as f:
            return f.read()
    except Exception:
        pass
    tmp = os.path.join(tempfile.gettempdir(), 'lucian_ldb.tmp')
    try:
        shutil.copyfile(path, tmp)
        with open(tmp, 'rb') as f:
            return f.read()
    except Exception:
        return None
    finally:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass


def _b64_access_token(raw):
    s = raw.strip()
    s += '=' * ((4 - len(s) % 4) % 4)
    try:
        dec = base64.b64decode(s).decode('utf-8', errors='ignore')
    except Exception:
        return None
    m = re.search(r'"access_token"\s*:\s*"(eyJ[^"\s]+)"', dec)
    return m.group(1) if m else None


def _harvest(text, tokens):
    for m in JWT_RE.finditer(text):
        tokens.append(m.group(0))
    runs = B64_RE.findall(text)
    for r in runs:
        t = _b64_access_token(r)
        if t: tokens.append(t)
    for i in range(len(runs) - 1):
        t = _b64_access_token(runs[i] + runs[i + 1])
        if t: tokens.append(t)


def _windows(data, needle):
    marks = [m.start() for m in re.finditer(re.escape(needle), data)]
    windows = []
    last_end = -1
    for pos in marks:
        s, e = max(0, pos - 4000), min(len(data), pos + 4000)
        if windows and s <= last_end:
            windows[-1] = (windows[-1][0], e)
        else:
            windows.append((s, e))
        last_end = e
    return windows


def scan_leveldb_dir(ld_dir):
    tokens = []
    try:
        names = os.listdir(ld_dir)
    except Exception:
        return tokens
    files = [os.path.join(ld_dir, f) for f in names if f.endswith('.log') or f.endswith('.ldb')]

    def _mtime(p):
        try: return os.path.getmtime(p)
        except Exception: return 0

    files.sort(key=_mtime, reverse=True)
    for fp in files:
        data = _read_bytes(fp)
        if not data:
            continue
        hit = False
        for needle in NEEDLES:
            for s, e in _windows(data, needle):
                hit = True
                w = data[s:e]
                _harvest(w.decode('latin-1', errors='ignore'), tokens)
                _harvest(w.decode('utf-16-le', errors='ignore'), tokens)
                if len(w) > 1:
                    _harvest(w[1:].decode('utf-16-le', errors='ignore'), tokens)
        if hit and any(_jwt_valid(t) for t in tokens):
            break
    return tokens


def scan_chromium_localstorage():
    found = []
    for bname, ud in CHROMIUM_BROWSERS:
        if not os.path.isdir(ud):
            continue
        lds = glob.glob(os.path.join(ud, '*', 'Local Storage', 'leveldb'))
        lds += glob.glob(os.path.join(ud, 'Local Storage', 'leveldb'))
        seen = set()
        for ld in lds:
            if ld in seen or not os.path.isdir(ld):
                continue
            seen.add(ld)
            for t in scan_leveldb_dir(ld):
                found.append((bname, t))
    if not found:
        return None, None
    marked = [(b, t) for b, t in found if _is_janitor_jwt(t)]
    return _pick_best(marked or found)


# ---------- точка входа ----------

def grab_token():
    """Ищет токен JanitorAI. Возвращает (браузер, токен) или (None, None)."""
    b, t = scan_gecko()
    if t:
        return b, t
    b, t = scan_chromium_cookies()
    if t:
        return b, t
    return scan_chromium_localstorage()


def grab_cf_cookies():
    """Ищет куки Cloudflare и User-Agent браузера пользователя."""
    # 1. Проверяем Gecko (Firefox, Zen, etc.)
    for prof in _gecko_profile_dirs():
        ck = os.path.join(prof, 'cookies.sqlite')
        if not os.path.isfile(ck):
            continue
        tmp = _copy_db_safe(ck)
        if not tmp:
            continue
        try:
            con = sqlite3.connect(tmp)
            rows = con.execute(
                "SELECT name, value FROM moz_cookies WHERE host LIKE '%janitorai.com%'"
            ).fetchall()
            con.close()
        except Exception:
            rows = []
        finally:
            _rm_tmp(tmp)

        cookies = {name: value for name, value in rows if name in ('cf_clearance', '__cf_bm', '__cfwaitingroom_caldogxx')}
        
        if 'cf_clearance' in cookies:
            ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0"
            comp_ini = os.path.join(prof, 'compatibility.ini')
            if os.path.exists(comp_ini):
                try:
                    with open(comp_ini, 'r', encoding='utf-8', errors='ignore') as f:
                        for line in f:
                            if line.startswith('LastVersion='):
                                v = line.strip().split('=')[1]
                                ua = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:{v}) Gecko/20100101 Firefox/{v}"
                                break
                except: pass
            
            prefs = os.path.join(prof, 'prefs.js')
            if os.path.exists(prefs):
                try:
                    with open(prefs, 'r', encoding='utf-8', errors='ignore') as f:
                        for line in f:
                            if 'general.useragent.override' in line:
                                ua = line.split('"')[1]
                                break
                except: pass
                
            return cookies, ua

    # 2. Проверяем Chromium (Chrome, Edge) - на случай, если юзер сидит в них
    for bname, ud in CHROMIUM_BROWSERS:
        if not os.path.isdir(ud): continue
        try: key = _get_os_crypt_key(ud)
        except: key = None
        cookie_dbs = glob.glob(os.path.join(ud, '*', 'Network', 'Cookies'))
        cookie_dbs += glob.glob(os.path.join(ud, '*', 'Cookies'))
        for db in cookie_dbs:
            tmp = _copy_db_safe(db)
            if not tmp: continue
            try:
                con = sqlite3.connect(tmp)
                rows = con.execute("SELECT name, value, encrypted_value FROM cookies WHERE host_key LIKE '%janitorai.com%'").fetchall()
                con.close()
            except: rows = []
            finally: _rm_tmp(tmp)
            
            cookies = {}
            for name, plain, enc in rows:
                if name not in ('cf_clearance', '__cf_bm', '__cfwaitingroom_caldogxx'):
                    continue
                val = plain
                if not val and enc and key:
                    val, ok = _decrypt_cookie_value(bytes(enc), key)
                    if not ok: continue
                if val:
                    cookies[name] = val
                    
            if 'cf_clearance' in cookies:
                ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                return cookies, ua

    return None, None


if __name__ == '__main__':
    browser, tok = grab_token()
    if tok:
        p = _jwt_payload(tok)
        print('FOUND in', browser, '| login:', p.get('email', '?'),
              '| exp:', time.strftime('%Y-%m-%d %H:%M', time.localtime(p.get('exp', 0))))
        print('STATUS:', 'OK' if _jwt_valid(tok) else 'EXPIRED')
    else:
        print('NOT FOUND')