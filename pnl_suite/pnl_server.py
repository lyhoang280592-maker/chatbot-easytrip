import hashlib
import hmac
import http.cookies
import http.server
import json
import logging
import os
import pathlib
import secrets
import socketserver
import struct
import threading
import time
import urllib.parse
import webbrowser
import zlib

import base64
import mimetypes
import generate_pnl_report as engine
import qa_audit_engine as qa
import voucher_portal as vp
import evisa_deadline_monitor as evisa_mon
import ops_dashboard_ui as ops_ui
import crm_sla_monitor as crm_sla_mon
import marketing_intel_engine as mkt_intel
import marketing_dashboard_ui as mkt_ui
import marketing_content_studio as mkt_studio
import marketing_self_heal as mkt_heal
import ai_brand_audit as ai_audit
import ga4_traffic_engine as ga4_engine
import shared_nav_ui as nav_ui

PORT = int(os.environ.get("PORT", "8787"))
HOST = "0.0.0.0" if os.environ.get("RENDER") or os.environ.get("PORT") else "127.0.0.1"
_LOG = logging.getLogger("pnl_server")

# PINs come ONLY from the environment. No baked-in defaults: if unset, the login route returns 503.
DASHBOARD_PIN = os.environ.get("DASHBOARD_PIN", "").strip()
STAFF_PIN = os.environ.get("STAFF_PIN", "").strip()
if not DASHBOARD_PIN:
    _LOG.critical("DASHBOARD_PIN is not set: admin login is DISABLED (HTTP 503) until it is configured.")
if not STAFF_PIN:
    _LOG.warning("STAFF_PIN is not set: staff PIN login is disabled (admin PIN still works on /staff-login if set).")

# HMAC key for session cookies. Per-process random fallback means sessions reset on restart.
SESSION_SECRET = os.environ.get("SESSION_SECRET", "").strip()
if not SESSION_SECRET:
    SESSION_SECRET = secrets.token_hex(32)
    _LOG.warning("SESSION_SECRET is not set: using a per-process random key (sessions reset on restart).")

AUTH_COOKIE_NAME = "et_pnl_auth"
STAFF_COOKIE_NAME = "et_staff_auth"
SESSION_MAX_AGE = 2592000  # 30 days

LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 300
_LOGIN_FAILS = {}  # ip -> list[timestamp]
_LOGIN_FAILS_LOCK = threading.Lock()


def _truthy_env(name):
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes")


def _secure_cookies_enabled():
    return bool(os.environ.get("RENDER")) or _truthy_env("FORCE_SECURE_COOKIE")


def _pin_matches(supplied, expected):
    """Constant-time PIN compare; an unset (empty) expected PIN never matches."""
    if not expected:
        return False
    return hmac.compare_digest(str(supplied or "").encode("utf-8"), expected.encode("utf-8"))


def _sign_session(role, issued_at=None):
    """Token format: <role>.<issued_unix>.<nonce>.<hex hmac-sha256>."""
    issued = int(issued_at if issued_at is not None else time.time())
    nonce = secrets.token_hex(8)
    msg = f"{role}.{issued}.{nonce}"
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{msg}.{sig}"


def _verify_session(token, role):
    if not token or not isinstance(token, str):
        return False
    parts = token.split(".")
    if len(parts) != 4:
        return False
    t_role, t_issued, t_nonce, t_sig = parts
    msg = f"{t_role}.{t_issued}.{t_nonce}"
    expected = hmac.new(SESSION_SECRET.encode("utf-8"), msg.encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(t_sig.encode("utf-8"), expected.encode("utf-8")):
        return False
    if not hmac.compare_digest(t_role.encode("utf-8"), role.encode("utf-8")):
        return False
    try:
        issued = int(t_issued)
    except ValueError:
        return False
    now = time.time()
    return issued <= now + 60 and (now - issued) <= SESSION_MAX_AGE


def _login_is_blocked(ip):
    now = time.time()
    with _LOGIN_FAILS_LOCK:
        fails = [t for t in _LOGIN_FAILS.get(ip, []) if now - t < LOGIN_WINDOW_SECONDS]
        if fails:
            _LOGIN_FAILS[ip] = fails
        else:
            _LOGIN_FAILS.pop(ip, None)
        return len(fails) >= LOGIN_MAX_FAILURES


def _login_record_failure(ip):
    now = time.time()
    with _LOGIN_FAILS_LOCK:
        fails = [t for t in _LOGIN_FAILS.get(ip, []) if now - t < LOGIN_WINDOW_SECONDS]
        fails.append(now)
        _LOGIN_FAILS[ip] = fails
        # Bound memory: drop stale IPs opportunistically.
        if len(_LOGIN_FAILS) > 10000:
            for k in [k for k, v in _LOGIN_FAILS.items() if not v or now - v[-1] >= LOGIN_WINDOW_SECONDS]:
                _LOGIN_FAILS.pop(k, None)


def _login_clear(ip):
    with _LOGIN_FAILS_LOCK:
        _LOGIN_FAILS.pop(ip, None)

OUT_DIR = pathlib.Path(__file__).resolve().parent / "output"
OPEX_FILE = pathlib.Path(__file__).resolve().parent / "opex_config.json"


def _make_icon_png(size=180):
    """Generate a crisp 180x180 dark-navy/emerald PNG icon for iOS Home Screen (no external libs)."""
    rows = []
    cx, cy = size / 2.0, size / 2.0
    for y in range(size):
        row = bytearray([0])  # filter type 0
        for x in range(size):
            # Rounded square background (#0b1329 -> #172554 gradient) + emerald accent bar
            t = y / size
            r = int(11 + t * 12)
            g = int(19 + t * 18)
            b = int(41 + t * 43)
            # Draw 3 stylized candlestick bars in center
            if 44 <= x <= 68 and 86 <= y <= 142:
                r, g, b = 239, 68, 68      # Red candle
            elif 78 <= x <= 102 and 54 <= y <= 136:
                r, g, b = 34, 197, 94      # Green candle
            elif 112 <= x <= 136 and 36 <= y <= 122:
                r, g, b = 56, 189, 248     # Cyan-blue candle
            elif (x in (55, 56) and 70 <= y <= 150) or (x in (89, 90) and 40 <= y <= 148) or (x in (123, 124) and 24 <= y <= 136):
                r, g, b = 226, 232, 240    # Candle wicks
            row.extend((r, g, b))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag, data):
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")


ICON_VER = "bsv2026c"
LOGO_FILE = pathlib.Path(__file__).resolve().parent / "assets" / "babysitter-logo.png"
ROUND_LOGO_FILE = pathlib.Path(__file__).resolve().parent / "assets" / "babysitter-icon.png"
PWA_192_FILE = pathlib.Path(__file__).resolve().parent / "assets" / "pwa-icon-192.png"
PWA_512_FILE = pathlib.Path(__file__).resolve().parent / "assets" / "pwa-icon-512.png"
ICON_PNG_BYTES = LOGO_FILE.read_bytes() if LOGO_FILE.exists() else _make_icon_png(180)
ROUND_ICON_PNG_BYTES = ROUND_LOGO_FILE.read_bytes() if ROUND_LOGO_FILE.exists() else ICON_PNG_BYTES
PWA_192_BYTES = PWA_192_FILE.read_bytes() if PWA_192_FILE.exists() else ROUND_ICON_PNG_BYTES
PWA_512_BYTES = PWA_512_FILE.read_bytes() if PWA_512_FILE.exists() else ROUND_ICON_PNG_BYTES
PWA_ICONS = [
    {"src": f"/pwa-icon-192.png?v={ICON_VER}", "sizes": "192x192", "type": "image/png", "purpose": "any"},
    {"src": f"/pwa-icon-512.png?v={ICON_VER}", "sizes": "512x512", "type": "image/png", "purpose": "any"},
    {"src": f"/pwa-icon-512.png?v={ICON_VER}", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
]
HQ_MANIFEST_JSON_BYTES = json.dumps({
    "id": "/hq",
    "name": "Babysitter & EasyTrip HQ",
    "short_name": "BSV HQ",
    "start_url": "/hq",
    "scope": "/",
    "display": "standalone",
    "orientation": "portrait-primary",
    "background_color": "#070b14",
    "theme_color": "#0f172a",
    "icons": PWA_ICONS,
}, ensure_ascii=False).encode("utf-8")
ROOT_SW_JS_BYTES = b"""const CACHE_NAME = 'bsv-hq-v1';
self.addEventListener('install', (e) => { self.skipWaiting(); });
self.addEventListener('activate', (e) => { e.waitUntil(self.clients.claim()); });
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
"""
MANIFEST_JSON_BYTES = json.dumps({
    "name": "Babysitter & EasyTrip Finance",
    "short_name": "Finance",
    "start_url": "/pnl",
    "scope": "/",
    "display": "standalone",
    "background_color": "#070b14",
    "theme_color": "#070b14",
    "icons": PWA_ICONS,
}, ensure_ascii=False).encode("utf-8")
STAFF_MANIFEST_JSON_BYTES = json.dumps({
    "name": "Finance",
    "short_name": "Finance",
    "start_url": "/thu-chi",
    "scope": "/",
    "display": "standalone",
    "background_color": "#070b14",
    "theme_color": "#070b14",
    "icons": PWA_ICONS,
}, ensure_ascii=False).encode("utf-8")


def render_login_html(error_msg=""):
    err_block = f'<div class="err">{error_msg}</div>' if error_msg else '<div class="err" id="err"></div>'
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#070b14">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Finance">
<link rel="manifest" href="/manifest.json?v=easytrip2">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=easytrip2">
<link rel="icon" type="image/png" href="/apple-touch-icon.png?v=easytrip2">
<title>Finance — Đăng nhập</title>
<style>
  * {{ box-sizing:border-box; }}
  html, body {{ margin:0; padding:0; min-height:100dvh; background:#070b14; color:#f8fafc; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif; }}
  body {{ display:flex; align-items:center; justify-content:center; padding:20px; background:radial-gradient(circle at top,#172554 0%,#070b14 60%); }}
  .box {{ width:100%; max-width:380px; background:#0f172a; border:1px solid #1e293b; border-radius:18px; padding:28px 22px; box-shadow:0 20px 50px rgba(0,0,0,0.55); text-align:center; }}
  .icon {{ width:58px; height:58px; border-radius:14px; overflow:hidden; display:inline-block; margin-bottom:12px; border:1px solid #334155; }}
  .icon img {{ width:100%; height:100%; display:block; }}
  h1 {{ margin:0 0 6px 0; font-size:18px; }}
  p {{ margin:0 0 20px 0; font-size:13px; color:#94a3b8; line-height:1.45; }}
  .pin-wrap {{ position:relative; margin-bottom:14px; }}
  input[type="password"], input[type="text"] {{
    width:100%; padding:14px 46px 14px 16px; border-radius:11px; border:1.5px solid #334155;
    background:#070b14; color:#ffffff; font-size:18px; letter-spacing:2px; text-align:center; font-weight:700;
    -webkit-appearance:none; appearance:none; -webkit-user-select:text; user-select:text;
  }}
  input:focus {{ outline:none; border-color:#38bdf8; box-shadow:0 0 0 3px rgba(56,189,248,0.22); }}
  .eye {{ position:absolute; right:10px; top:50%; transform:translateY(-50%); background:transparent; border:none; color:#94a3b8; font-size:18px; padding:6px; cursor:pointer; }}
  .submit-btn {{ width:100%; padding:14px; border:none; border-radius:11px; background:linear-gradient(135deg,#0284c7,#2563eb); color:#fff; font-size:15px; font-weight:800; cursor:pointer; -webkit-appearance:none; }}
  .err {{ color:#f87171; font-size:13px; margin-top:12px; min-height:18px; font-weight:600; }}
  .tip {{ margin-top:14px; font-size:11.5px; color:#64748b; }}
  .pnl-login-full {{ height:46px; width:auto; max-width:220px; object-fit:contain; background:#fff; padding:5px 12px; border-radius:12px; display:block; margin:0 auto 12px; }}
  .pnl-login-round {{ display:none; width:64px; height:64px; border-radius:50%; object-fit:contain; background:#fff; padding:4px; border:2px solid #38bdf8; margin:0 auto 12px; }}
  @media (max-width:639px) {{ .pnl-login-full {{ display:none; }} .pnl-login-round {{ display:block; }} }}
</style>
</head>
<body>
  <div class="box">
    <img class="pnl-login-full" src="/logo.png?v=bsv2026b" alt="Babysitter Vietnam">
    <img class="pnl-login-round" src="/logo-round.png?v=bsv2026b" alt="Babysitter Vietnam">
    <h1>Finance — Babysitter Vietnam</h1>
    <p>Pháp nhân MST 4202015912 · Quản Trị Tài Chính &amp; Kiểm Soát Chất Lượng<br>Nhập mã PIN quản trị để mở Dashboard</p>
    <form method="POST" action="/login">
      <div class="pin-wrap">
        <input type="password" id="pin" name="pin" placeholder="Nhập mã PIN" autocomplete="current-password" enterkeyhint="go" required>
        <button type="button" class="eye" onclick="togglePin()" aria-label="Hiện/ẩn PIN">👁️</button>
      </div>
      <button type="submit" class="submit-btn">Mở Dashboard</button>
      {err_block}
    </form>
    <div class="tip">Mẹo iPhone: Mở bằng Safari → Chia sẻ ⬆️ → Thêm vào MH chính</div>
  </div>
<script>
function togglePin() {{
  const el = document.getElementById('pin');
  el.type = el.type === 'password' ? 'text' : 'password';
}}
</script>
</body>
</html>"""


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class PnLHandler(http.server.BaseHTTPRequestHandler):
    def _is_authed(self):
        if os.environ.get("REQUIRE_PORTAL_PIN") != "1":
            return True
        c = self._cookies()
        return AUTH_COOKIE_NAME in c and _verify_session(c[AUTH_COOKIE_NAME].value, "admin")

    def _is_staff_authed(self):
        if self._is_authed():
            return True
        c = self._cookies()
        return STAFF_COOKIE_NAME in c and _verify_session(c[STAFF_COOKIE_NAME].value, "staff")

    def _cookies(self):
        c = http.cookies.SimpleCookie()
        try:
            c.load(self.headers.get("Cookie", "") or "")
        except http.cookies.CookieError:
            return http.cookies.SimpleCookie()
        return c

    def _client_ip(self):
        # X-Forwarded-For is client-controllable; only honour it when behind a known proxy.
        if os.environ.get("RENDER") or _truthy_env("TRUST_PROXY_HEADERS"):
            xff = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            if xff and len(xff) <= 64 and all(ch.isalnum() or ch in ".:[]" for ch in xff):
                return xff
        return self.client_address[0] if self.client_address else "unknown"

    def _cookie_header(self, token_val, max_age=SESSION_MAX_AGE, name=AUTH_COOKIE_NAME):
        secure_flag = "; Secure" if _secure_cookies_enabled() else ""
        return f"{name}={token_val}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax{secure_flag}"

    def _send_too_many(self, html_body=None):
        extra = {"Retry-After": str(LOGIN_WINDOW_SECONDS)}
        if html_body is not None:
            self._send_bytes(html_body.encode("utf-8"), "text/html; charset=utf-8", code=429, extra_headers=extra)
        else:
            self._send_json({"ok": False, "error": "Too many failed attempts. Try again later."}, code=429, extra_headers=extra)

    def _send_bytes(self, body, content_type, code=200, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, obj, code=200, extra_headers=None):
        self._send_bytes(json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", code, extra_headers)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/healthz":
            self._send_json({"ok": True, "version": "2026-12-05-v2"})
            return
        if path == "/hq-manifest.json":
            self._send_bytes(HQ_MANIFEST_JSON_BYTES, "application/manifest+json; charset=utf-8", extra_headers={"Cache-Control": "no-cache"})
            return
        if path == "/sw.js":
            self._send_bytes(ROOT_SW_JS_BYTES, "application/javascript; charset=utf-8", extra_headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})
            return
        if path == "/pwa-icon-192.png":
            self._send_bytes(PWA_192_BYTES, "image/png", extra_headers={"Cache-Control": "no-cache"})
            return
        if path == "/pwa-icon-512.png":
            self._send_bytes(PWA_512_BYTES, "image/png", extra_headers={"Cache-Control": "no-cache"})
            return
        if path == "/manifest.json":
            self._send_bytes(MANIFEST_JSON_BYTES, "application/manifest+json; charset=utf-8", extra_headers={"Cache-Control": "no-cache"})
            return
        if path == "/manifest-staff.json":
            self._send_bytes(STAFF_MANIFEST_JSON_BYTES, "application/manifest+json; charset=utf-8", extra_headers={"Cache-Control": "no-cache"})
            return
        if path == "/logo-round.png":
            self._send_bytes(ROUND_ICON_PNG_BYTES, "image/png", extra_headers={"Cache-Control": "no-cache"})
            return
        if path in ("/apple-touch-icon.png", "/apple-touch-icon-precomposed.png", "/favicon.ico", "/logo.png"):
            self._send_bytes(ICON_PNG_BYTES, "image/png", extra_headers={"Cache-Control": "no-cache"})
            return

        # Dedicated Staff Income/Expense & Receipt Upload Portal (/thu-chi)
        if path in ("/thu-chi", "/staff"):
            no_cache = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
            if not self._is_staff_authed():
                self._send_bytes(vp.render_staff_login_html().encode("utf-8"), "text/html; charset=utf-8", extra_headers=no_cache)
                return
            self._send_bytes(vp.render_staff_portal_html(is_admin=self._is_authed()).encode("utf-8"), "text/html; charset=utf-8", extra_headers=no_cache)
            return

        # Unified Operations Dashboard (Visa Run Bus + E-Visa T-1 + KPI) (/ops)
        if path == "/ops":
            no_cache = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
            if not self._is_staff_authed():
                self._send_bytes(vp.render_staff_login_html().encode("utf-8"), "text/html; charset=utf-8", extra_headers=no_cache)
                return
            self._send_bytes(ops_ui.render_ops_dashboard_html(is_admin=self._is_authed()).encode("utf-8"), "text/html; charset=utf-8", extra_headers=no_cache)
            return

        # Marketing Strategy & Market Radar Dashboard (/marketing)
        if path == "/marketing":
            no_cache = {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
            if not self._is_staff_authed():
                self._send_bytes(vp.render_staff_login_html().encode("utf-8"), "text/html; charset=utf-8", extra_headers=no_cache)
                return
            self._send_bytes(mkt_ui.render_marketing_dashboard_html(is_admin=self._is_authed()).encode("utf-8"), "text/html; charset=utf-8", extra_headers=no_cache)
            return

        if path == "/api/vouchers":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            try:
                items = vp.load_vouchers()
            except Exception as e:
                self._send_json({"ok": False, "error": f"Không đọc được sổ phiếu: {e}"}, code=500)
                return
            resp = {"ok": True, "vouchers": items}
            if vp.is_vouchers_ledger_corrupt():
                resp["ledger_corrupt"] = True
                resp["warning"] = "Sổ phiếu (vouchers ledger) bị lỗi định dạng; đã sao lưu và tạm khóa ghi. Cần khôi phục từ bản backup."
            self._send_json(resp)
            return

        if path == "/api/balances":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            entries = vp.get_all_balance_entries()
            self._send_json({
                "ok": True,
                "wallets": vp.WALLET_OPTIONS,
                "entries": entries,
                "latest_by_wallet": vp.get_latest_balances_by_wallet(entries),
            })
            return

        if path == "/api/customers-quick":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json({"ok": True, "customers": vp.get_quick_customers()})
            return

        if path == "/api/qa-tasks":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json({"ok": True, "tasks": qa.get_staff_pending_qa_tasks()})
            return

        if path in ("/api/evisa-alerts", "/api/service-alerts"):
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            try:
                qs = urllib.parse.parse_qs(parsed.query)
                force_ref = qs.get("force", ["0"])[0] in ("1", "true", "yes")
                report = evisa_mon.fetch_live_evisa_report(force_refresh=force_ref)
                report["crm_sla"] = crm_sla_mon.analyze_crm_sla()
                self._send_json({"ok": True, "report": report})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=500)
            return

        if path == "/api/crm-sla":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json({"ok": True, "crm_sla": crm_sla_mon.analyze_crm_sla()})
            return

        if path == "/api/marketing-intel":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            rep = mkt_intel.get_latest_marketing_report(auto_generate=True)
            self._send_json({"ok": True, "report": rep})
            return

        if path == "/api/marketing-intel/ai-brand-audit":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json(ai_audit.get_latest_ai_brand_audit(auto_run_if_missing=True))
            return

        if path == "/api/marketing-intel/traffic-charts":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json(ga4_engine.get_traffic_charts_summary())
            return

        if path == "/api/marketing-intel/comment-copilot":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json({"ok": True, "items": mkt_intel.get_comment_copilot_list()})
            return

        if path == "/api/marketing-intel/health":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json(mkt_heal.run_self_heal(auto_fix=False))
            return

        if path == "/api/marketing-intel/i18n":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            lang = (qs.get("lang", ["vi"])[0] or "vi").strip().lower()
            self._send_json(mkt_intel.translate_marketing_ui_data(lang))
            return

        if path == "/api/marketing-studio":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            st = mkt_studio.get_studio_data(auto_init=True)
            self._send_json({"ok": True, "studio": st})
            return

        if path == "/api/marketing-studio/assets":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json({"ok": True, "assets": mkt_studio.load_brand_assets()})
            return

        if path == "/api/marketing-studio/competitor-visuals":
            if not self._is_staff_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return
            self._send_json({"ok": True, "visuals": mkt_studio.get_competitor_visuals(limit=24)})
            return

        if path.startswith("/marketing-assets/"):
            if not self._is_staff_authed():
                self.send_error(401)
                return
            fname = pathlib.Path(path).name
            fpath = mkt_studio.MARKETING_DB_DIR / fname
            if not fpath.exists() or not fpath.is_file():
                self.send_error(404)
                return
            ctype, _ = mimetypes.guess_type(str(fpath))
            self._send_bytes(fpath.read_bytes(), ctype or "image/jpeg")
            return

        if path == "/api/qa-decisions":
            if not self._is_authed():
                self._send_json({"ok": False, "error": "Admin only"}, code=403)
                return
            self._send_json({"ok": True, "decisions": qa.load_qa_decisions(force_refresh=True)})
            return

        if path == "/api/bidv-statements":
            if not self._is_authed():
                self._send_json({"ok": False, "error": "Admin only"}, code=403)
                return
            self._send_json({
                "ok": True,
                "items": qa.load_bidv_statements(force_refresh=True),
                "webhook_logs": qa.get_bidv_webhook_debug(),
            })
            return

        if path.startswith("/uploads/"):
            if not self._is_staff_authed():
                self.send_error(401)
                return
            fname = pathlib.Path(path).name
            fpath = vp.UPLOAD_DIR / fname
            if not fpath.exists() or not fpath.is_file():
                self.send_error(404)
                return
            ctype, _ = mimetypes.guess_type(str(fpath))
            self._send_bytes(fpath.read_bytes(), ctype or "application/octet-stream")
            return

        if not self._is_authed():
            self._send_bytes(render_login_html().encode("utf-8"), "text/html; charset=utf-8")
            return

        if path in ("/", "/index.html"):
            html_file = OUT_DIR / "PnL_Dashboard.html"
            if not html_file.exists():
                try:
                    engine.run_sync()
                except Exception as e:
                    err_html = f"""<!DOCTYPE html><html lang="vi"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"><title>Lỗi cấu hình Lark</title></head>
                    <body style="background:#070b14;color:#f8fafc;font-family:Segoe UI,Arial,sans-serif;padding:28px;">
                      <div style="max-width:560px;margin:40px auto;background:#0f172a;border:1px solid #ef4444;border-radius:14px;padding:22px;">
                        <h2 style="margin-top:0;color:#f87171;">⚠️ Chưa kết nối được Lark Base</h2>
                        <p><strong>Chi tiết lỗi:</strong> <code>{e}</code></p>
                        <p><strong>Kiểm tra biến trên Render:</strong><br>
                        • <code>LARK_APP_ID</code> = <code>{engine.APP_ID}</code><br>
                        • <code>LARK_APP_SECRET</code> độ dài hiện tại = <code>{len(engine.APP_SECRET)}</code> ký tự (chuẩn phải là <b>32</b> ký tự)</p>
                      </div>
                    </body></html>""".encode("utf-8")
                    self._send_bytes(err_html, "text/html; charset=utf-8")
                    return
            raw_html = html_file.read_text(encoding="utf-8", errors="ignore")
            nav_bar = nav_ui.render_app_nav_bar("/", is_admin=True)
            if "</body>" in raw_html:
                raw_html = raw_html.replace("</body>", nav_bar + "\n</body>", 1)
            else:
                raw_html += nav_bar
            self._send_bytes(raw_html.encode("utf-8"), "text/html; charset=utf-8", extra_headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"})
        elif path == "/api/download-excel":
            cands = [
                p for p in [
                    OUT_DIR / "Bao_Cao_Tai_Chinh_Noi_Bo_Chuan_2026.xlsx",
                    OUT_DIR / "Bao_Cao_Tai_Chinh_Noi_Bo_Chuan_2026_MoiNhat.xlsx",
                ] if p.exists()
            ]
            xlsx_file = max(cands, key=lambda p: p.stat().st_mtime) if cands else engine.run_sync()[1]
            self._send_bytes(
                xlsx_file.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                extra_headers={"Content-Disposition": 'attachment; filename="Bao_Cao_Tai_Chinh_Noi_Bo_Chuan_2026.xlsx"'},
            )
        elif path == "/logout":
            self.send_response(303)
            self.send_header("Set-Cookie", self._cookie_header("", max_age=0, name=AUTH_COOKIE_NAME))
            self.send_header("Set-Cookie", self._cookie_header("", max_age=0, name=STAFF_COOKIE_NAME))
            self.send_header("Location", "/hq")
            self.end_headers()
        else:
            self.send_error(404)

    def do_POST(self):
        try:
            path = urllib.parse.urlparse(self.path).path
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                self._send_json({"error": "Invalid Content-Length"}, code=400)
                return
            if length < 0 or length > 10 * 1024 * 1024:
                self._send_json({"error": "Payload Too Large (max 10MB)"}, code=413)
                return
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else ""
            ctype = (self.headers.get("Content-Type") or "").lower()

            # Native HTML Form login (100% reliable on iPhone Chrome & Safari)
            if path == "/login":
                if not DASHBOARD_PIN:
                    self._send_bytes(render_login_html("Đăng nhập tạm khóa: máy chủ chưa cấu hình DASHBOARD_PIN.").encode("utf-8"), "text/html; charset=utf-8", code=503)
                    return
                ip = self._client_ip()
                if _login_is_blocked(ip):
                    self._send_too_many(render_login_html("Sai PIN quá nhiều lần. Vui lòng thử lại sau 5 phút."))
                    return
                if "application/json" in ctype:
                    pin = str(json.loads(raw or "{}").get("pin", "")).strip()
                else:
                    form = urllib.parse.parse_qs(raw)
                    pin = str((form.get("pin") or [""])[0]).strip()
                if _pin_matches(pin, DASHBOARD_PIN):
                    _login_clear(ip)
                    self.send_response(303)
                    self.send_header("Set-Cookie", self._cookie_header(_sign_session("admin")))
                    self.send_header("Location", "/hq")
                    self.end_headers()
                else:
                    _login_record_failure(ip)
                    self._send_bytes(render_login_html("Mã PIN chưa đúng. Vui lòng thử lại.").encode("utf-8"), "text/html; charset=utf-8", code=401)
                return

            if path == "/staff-login":
                if not STAFF_PIN and not DASHBOARD_PIN:
                    self._send_bytes(vp.render_staff_login_html("Đăng nhập tạm khóa: máy chủ chưa cấu hình STAFF_PIN.").encode("utf-8"), "text/html; charset=utf-8", code=503)
                    return
                ip = self._client_ip()
                if _login_is_blocked(ip):
                    self._send_too_many(vp.render_staff_login_html("Sai PIN quá nhiều lần. Vui lòng thử lại sau 5 phút."))
                    return
                form = urllib.parse.parse_qs(raw)
                pin = str((form.get("pin") or [""])[0]).strip()
                is_admin_pin = _pin_matches(pin, DASHBOARD_PIN)
                is_staff_pin = _pin_matches(pin, STAFF_PIN)
                if is_admin_pin or is_staff_pin:
                    _login_clear(ip)
                    self.send_response(303)
                    if is_admin_pin:
                        cname, cval = AUTH_COOKIE_NAME, _sign_session("admin")
                    else:
                        cname, cval = STAFF_COOKIE_NAME, _sign_session("staff")
                    self.send_header("Set-Cookie", self._cookie_header(cval, name=cname))
                    self.send_header("Location", "/thu-chi")
                    self.end_headers()
                else:
                    _login_record_failure(ip)
                    self._send_bytes(vp.render_staff_login_html("Mã PIN nhân viên chưa đúng.").encode("utf-8"), "text/html; charset=utf-8", code=401)
                return

            if path == "/api/vouchers":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                overwrite_confirmed = bool(payload.get("overwrite_confirmed"))
                if not overwrite_confirmed:
                    dup = vp.check_duplicate_voucher(payload)
                    if dup:
                        self._send_json({
                            "ok": False,
                            "duplicate": True,
                            "existing_voucher_id": dup.get("existing_voucher_id", ""),
                            "source": dup.get("source", ""),
                            "message": dup.get("message", "Dữ liệu này đã tồn tại trước đó."),
                        })
                        return
                ov_id = str(payload.get("overwrite_voucher_id") or "").strip()
                if overwrite_confirmed and ov_id:
                    try:
                        v = vp.update_voucher(ov_id, payload, is_admin=self._is_authed(), overwrite_lark=True)
                    except PermissionError as pe:
                        self._send_json({"ok": False, "error": str(pe)}, code=403)
                        return
                    if not v:
                        v = vp.create_voucher(payload, overwrite_lark=True)
                else:
                    v = vp.create_voucher(payload, overwrite_lark=overwrite_confirmed)
                self._send_json({"ok": True, "voucher": v, "overwritten": overwrite_confirmed})
                return

            if path == "/api/vouchers/update":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                try:
                    v = vp.update_voucher(payload.get("id"), payload, is_admin=self._is_authed())
                    if not v:
                        self._send_json({"ok": False, "error": "Không tìm thấy phiếu"}, code=404)
                    else:
                        self._send_json({"ok": True, "voucher": v})
                except PermissionError as pe:
                    self._send_json({"ok": False, "error": str(pe)}, code=403)
                return

            if path == "/api/vouchers/delete":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                try:
                    ok, crm_msg = vp.delete_voucher(payload.get("id"), is_admin=self._is_authed())
                    self._send_json({"ok": ok, "crm_msg": crm_msg, "error": "" if ok else crm_msg})
                except PermissionError as pe:
                    self._send_json({"ok": False, "error": str(pe)}, code=403)
                return

            if path == "/api/vouchers/retry-sync":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                v = vp.retry_sync_voucher(payload.get("id"))
                if not v:
                    self._send_json({"ok": False, "error": "Không tìm thấy phiếu"}, code=404)
                else:
                    self._send_json({"ok": True, "voucher": v})
                return

            if path == "/api/bidv-webhook":
                expected_key = os.environ.get("BIDV_WEBHOOK_KEY", "").strip()
                if not expected_key:
                    # Fail closed: never accept unauthenticated bank-statement writes.
                    _LOG.critical("BIDV_WEBHOOK_KEY is not set: rejecting /api/bidv-webhook (503).")
                    self._send_json({"ok": False, "error": "Webhook disabled: BIDV_WEBHOOK_KEY not configured"}, code=503)
                    return
                req_key = (self.headers.get("X-Bidv-Key") or "").strip()
                if not req_key:
                    # Other header forms already used by integrations (SePay: "Authorization: Apikey <key>").
                    auth_h = (self.headers.get("Authorization") or "").strip()
                    for prefix in ("Apikey ", "Bearer "):
                        if auth_h.startswith(prefix):
                            req_key = auth_h[len(prefix):].strip()
                            break
                    req_key = req_key or (self.headers.get("X-Webhook-Key") or "").strip()
                if not req_key and _truthy_env("ALLOW_LEGACY_QUERY_KEY"):
                    qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    req_key = str((qs.get("key") or [""])[0]).strip()
                if not req_key or not hmac.compare_digest(req_key.encode("utf-8"), expected_key.encode("utf-8")):
                    self._send_json({"ok": False, "error": "Invalid webhook key"}, code=403)
                    return
                if "application/json" in ctype:
                    wb_payload = json.loads(raw) if raw.strip() else {}
                elif "application/x-www-form-urlencoded" in ctype:
                    form = urllib.parse.parse_qs(raw)
                    wb_payload = {k: (v[0] if len(v) == 1 else v) for k, v in form.items()}
                else:
                    wb_payload = {"text": raw}
                added, msg = qa.ingest_bidv_webhook(wb_payload)
                self._send_json({"ok": True, "added_count": len(added), "message": msg, "added": added})
                return

            if path == "/api/qa-action":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                try:
                    entry, lark_msg, tg_msg = qa.update_qa_action(payload, is_admin=self._is_authed())
                    self._send_json({"ok": True, "entry": entry, "lark_msg": lark_msg, "telegram_msg": tg_msg})
                except PermissionError as pe:
                    self._send_json({"ok": False, "error": str(pe)}, code=403)
                except ValueError as ve:
                    self._send_json({"ok": False, "error": str(ve)}, code=400)
                return

            if path == "/api/qa-test-telegram":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                ok_tg, tg_msg = qa.send_telegram_message(
                    f"✅ [TEST QA EASY TRIP] Kết nối Telegram Bot thành công!\n"
                    f"Kênh nhận cảnh báo: {qa.get_telegram_config()[2]}\n"
                    f"Cổng nhân viên: {qa.PUBLIC_BASE_URL}/thu-chi"
                )
                self._send_json({"ok": ok_tg, "message": tg_msg})
                return

            if path in ("/api/evisa-alerts/send-telegram", "/api/service-alerts/send-telegram"):
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                dry_run = bool(payload.get("dry_run", False))
                force = bool(payload.get("force", True))
                slot_label = str(payload.get("slot_label") or "MANUAL").strip()
                res = evisa_mon.run_evisa_check_and_alert(dry_run=dry_run, force=force, slot_label=slot_label)
                self._send_json(res)
                return

            if path == "/api/marketing-intel/scan":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                slot_label = str(payload.get("slot_label") or "MANUAL").strip()
                rep = mkt_intel.run_marketing_intelligence(use_ai=True, slot_label=slot_label)
                self._send_json({"ok": True, "report": rep})
                return

            if path == "/api/marketing-intel/ai-brand-audit/scan":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                rep = ai_audit.run_ai_brand_audit(trigger="MANUAL")
                self._send_json(rep)
                return

            if path == "/api/marketing-intel/capture-post":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                res = mkt_intel.capture_community_post(
                    title=payload.get("title", ""),
                    text=payload.get("text", ""),
                    url=payload.get("url", ""),
                    source=payload.get("source", "Facebook Group"),
                    market=payload.get("market", "AUTO"),
                    use_ai=bool(payload.get("use_ai", True)),
                )
                self._send_json(res, code=200 if res.get("ok") else 400)
                return

            if path == "/api/marketing-intel/comment-status":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                cid = str(payload.get("id") or "").strip()
                st = str(payload.get("status") or "COMMENTED").strip()
                if not cid:
                    self._send_json({"ok": False, "error": "Thiếu id"}, code=400)
                    return
                updated = mkt_intel.update_comment_status(cid, st)
                self._send_json({"ok": bool(updated), "item": updated})
                return

            if path == "/api/marketing-intel/self-heal":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                res = mkt_heal.run_self_heal(
                    auto_fix=True,
                    reset_circuit_breakers=bool(payload.get("reset_sources", True)),
                )
                self._send_json(res)
                return

            if path == "/api/marketing-intel/compose":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                res = mkt_intel.compose_marketing_message(
                    prompt_text=payload.get("prompt", ""),
                    market=payload.get("market", "AUTO"),
                    channel=payload.get("channel", "Facebook / Telegram / Zalo"),
                    service=payload.get("service", "AUTO"),
                )
                self._send_json(res, code=200 if res.get("ok") else 400)
                return

            if path == "/api/marketing-intel/task":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                tid = str(payload.get("task_id") or "").strip()
                st = str(payload.get("status") or "DONE").strip()
                if not tid:
                    self._send_json({"ok": False, "error": "Thiếu task_id"}, code=400)
                    return
                saved = mkt_intel.toggle_marketing_task(tid, st)
                self._send_json({"ok": True, "task": saved})
                return

            if path == "/api/marketing-intel/watchlist":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                wl = mkt_intel.update_watchlist(
                    telegram_channels=payload.get("telegram_public_channels"),
                    rss_queries=payload.get("rss_queries"),
                    auto_keywords=payload.get("auto_keywords"),
                    fb_groups=payload.get("fb_groups"),
                    reddit_subreddits=payload.get("reddit_subreddits"),
                )
                self._send_json({"ok": True, "watchlist": wl})
                return

            if path == "/api/marketing-intel/auto-hunt":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                if payload.get("auto_keywords") is not None or payload.get("fb_groups") is not None or payload.get("telegram_public_channels") is not None:
                    mkt_intel.update_watchlist(
                        telegram_channels=payload.get("telegram_public_channels"),
                        auto_keywords=payload.get("auto_keywords"),
                        fb_groups=payload.get("fb_groups"),
                    )
                rep = mkt_intel.run_marketing_intelligence(use_ai=False, slot_label="AUTO_HUNT")
                items = mkt_intel.get_comment_copilot_list()
                self._send_json({"ok": True, "report": rep, "items": items})
                return

            if path == "/api/marketing-intel/send-telegram":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                dry_run = bool(payload.get("dry_run", False))
                force = bool(payload.get("force", True))
                slot_label = str(payload.get("slot_label") or "MANUAL").strip()
                rep = mkt_intel.get_latest_marketing_report(auto_generate=True)
                res = mkt_intel.send_marketing_telegram_brief(report=rep, dry_run=dry_run, force=force, slot_label=slot_label)
                self._send_json(res)
                return

            if path == "/api/marketing-studio/generate":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                st = mkt_studio.generate_studio_campaign(use_ai=bool(payload.get("use_ai", True)), auto_images=True)
                self._send_json({"ok": True, "studio": st})
                return

            if path == "/api/marketing-studio/post/update":
                if not self._is_staff_authed():
                    self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                pid = str(payload.get("post_id") or "").strip()
                if not pid:
                    self._send_json({"ok": False, "error": "Thiếu post_id"}, code=400)
                    return
                p = mkt_studio.update_studio_post(
                    pid,
                    title=payload.get("title"),
                    body=payload.get("body"),
                    image_prompt=payload.get("image_prompt"),
                    status=payload.get("status"),
                )
                self._send_json({"ok": True, "post": p})
                return

            if path == "/api/marketing-studio/post/image":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                pid = str(payload.get("post_id") or "").strip()
                if not pid:
                    self._send_json({"ok": False, "error": "Thiếu post_id"}, code=400)
                    return
                p = mkt_studio.generate_branded_image_for_post(
                    pid,
                    custom_prompt=payload.get("image_prompt"),
                    base_asset_id=payload.get("base_asset_id"),
                    overlay_text=payload.get("overlay_text"),
                    use_ai_bg=bool(payload.get("use_ai_bg", False)),
                )
                self._send_json({"ok": True, "post": p})
                return

            if path == "/api/marketing-studio/post/remix-competitor":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                pid = str(payload.get("post_id") or "").strip()
                if not pid:
                    self._send_json({"ok": False, "error": "Thiếu post_id"}, code=400)
                    return
                p = mkt_studio.remix_competitor_image_for_post(
                    pid,
                    competitor_image_url=payload.get("competitor_image_url"),
                    image_data_url=payload.get("image_data_url"),
                    competitor_source=str(payload.get("competitor_source") or ""),
                    competitor_caption=str(payload.get("competitor_caption") or ""),
                    remix_mode=str(payload.get("remix_mode") or "auto"),
                )
                self._send_json({"ok": True, "post": p})
                return

            if path == "/api/bidv-import-excel":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                b64 = str(payload.get("data_url") or "")
                if "," in b64:
                    b64 = b64.split(",", 1)[1]
                if not b64:
                    self._send_json({"ok": False, "error": "Thiếu dữ liệu file Excel"}, code=400)
                    return
                raw_bytes = base64.b64decode(b64)
                added, msg = qa.import_bidv_excel(raw_bytes)
                self._send_json({"ok": True, "added_count": len(added), "message": msg})
                return

            if path == "/api/vouchers/verify":
                if not self._is_authed():
                    self._send_json({"ok": False, "error": "Admin only"}, code=403)
                    return
                payload = json.loads(raw) if raw.strip() else {}
                v = vp.toggle_verify_voucher(payload.get("id"))
                self._send_json({"ok": bool(v), "voucher": v})
                return

            payload = json.loads(raw) if raw.strip() else {}

            if path == "/api/login":
                if not DASHBOARD_PIN:
                    self._send_json({"ok": False, "error": "Login disabled: DASHBOARD_PIN not configured"}, code=503)
                    return
                ip = self._client_ip()
                if _login_is_blocked(ip):
                    self._send_too_many()
                    return
                if _pin_matches(str(payload.get("pin", "")).strip(), DASHBOARD_PIN):
                    _login_clear(ip)
                    self._send_json({"ok": True}, extra_headers={"Set-Cookie": self._cookie_header(_sign_session("admin"))})
                else:
                    _login_record_failure(ip)
                    self._send_json({"ok": False, "error": "Invalid PIN"}, code=401)
                return

            if not self._is_authed():
                self._send_json({"ok": False, "error": "Unauthorized"}, code=401)
                return

            if path == "/api/sync":
                report, _, _ = engine.run_sync()
                self._send_json({"ok": True, "report": report})
            elif path == "/api/save-opex":
                cfg = engine.load_opex()
                for key in ("main_book_monthly_opex", "offbook_monthly_opex", "payroll_staff", "tax_inputs"):
                    if key in payload:
                        cfg[key] = payload[key]
                OPEX_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
                report, _, _ = engine.run_sync()
                self._send_json({"ok": True, "report": report})
            else:
                self.send_error(404)
        except Exception as e:
            self._send_json({"ok": False, "error": str(e)}, code=500)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    print("Đang đồng bộ dữ liệu ban đầu từ Lark Base...")
    try:
        engine.run_sync()
    except Exception as e:
        print(f"⚠️ Cảnh báo đồng bộ ban đầu: {e}")

    url = f"http://{HOST}:{PORT}/"
    print(f"Dashboard Real-Time đang chạy tại: {url}")
    evisa_mon.start_evisa_scheduler_thread()
    mkt_intel.start_marketing_scheduler_thread()
    if not os.environ.get("RENDER"):
        threading.Timer(0.8, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}/")).start()
    with ThreadingHTTPServer((HOST, PORT), PnLHandler) as httpd:
        httpd.serve_forever()
