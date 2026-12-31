"""
Bridge gắn toàn bộ PnL & Thu-Chi Dashboard (pnl_suite) vào chung FastAPI backend (chatbot-easytrip).
- Chạy PnLHandler nội bộ trên loopback (127.0.0.1:0) và chuyển tiếp các route /pnl, /thu-chi, /ops, /marketing, /api/vouchers*, ...
- Tự động trỏ thư mục output/uploads/vouchers_log.json về cùng Persistent Disk với DATABASE_PATH (nếu có).
"""
import os
import pathlib
import sys
import threading
from http.server import ThreadingHTTPServer

import httpx
from fastapi import FastAPI, Request, Response

_PNL_DIR = pathlib.Path(__file__).resolve().parent / "pnl_suite"
_LOCK = threading.Lock()
_PORT: int | None = None
_SERVER: ThreadingHTTPServer | None = None


def _ensure_pnl_server() -> int:
    global _PORT, _SERVER
    if _PORT is not None:
        return _PORT
    with _LOCK:
        if _PORT is not None:
            return _PORT
        pnl_dir_str = str(_PNL_DIR)
        if pnl_dir_str not in sys.path:
            sys.path.insert(0, pnl_dir_str)

        import generate_pnl_report as engine  # type: ignore
        import pnl_server  # type: ignore
        import voucher_portal  # type: ignore
        import marketing_intel_engine as mkt_intel  # type: ignore
        import marketing_content_studio as mkt_studio  # type: ignore

        raw_db = os.getenv("DATABASE_PATH", "").strip()
        if raw_db and os.path.isabs(raw_db):
            import shutil
            disk_out = pathlib.Path(raw_db).parent / "pnl_output"
            disk_out.mkdir(parents=True, exist_ok=True)
            (disk_out / "uploads").mkdir(parents=True, exist_ok=True)
            seed_dir = _PNL_DIR / "output"
            if seed_dir.exists():
                for fname in (
                    "PnL_Dashboard.html",
                    "pnl_snapshot.json",
                    "marketing_intel_snapshot.json",
                    "marketing_watchlist.json",
                    "marketing_tasks.json",
                    "marketing_alert_state.json",
                    "marketing_posts_studio.json",
                ):
                    src_f = seed_dir / fname
                    dst_f = disk_out / fname
                    if src_f.exists() and (not dst_f.exists() or (fname == "PnL_Dashboard.html" and "FINANCE — EASY TRIP" in dst_f.read_text(encoding="utf-8", errors="ignore"))):
                        shutil.copy2(str(src_f), str(dst_f))
            engine.OUT_DIR = disk_out
            pnl_server.OUT_DIR = disk_out
            voucher_portal.OUT_DIR = disk_out
            voucher_portal.UPLOAD_DIR = disk_out / "uploads"
            voucher_portal.VOUCHERS_FILE = disk_out / "vouchers_log.json"
            mkt_intel.OUT_DIR = disk_out
            mkt_intel.MKT_SNAPSHOT_FILE = disk_out / "marketing_intel_snapshot.json"
            mkt_intel.MKT_WATCHLIST_FILE = disk_out / "marketing_watchlist.json"
            mkt_intel.MKT_TASKS_FILE = disk_out / "marketing_tasks.json"
            mkt_intel.MKT_ALERT_STATE_FILE = disk_out / "marketing_alert_state.json"
            mkt_intel.MKT_COMMENTS_FILE = disk_out / "marketing_comment_copilot.json"
            mkt_intel.MKT_HEALTH_FILE = disk_out / "marketing_health.json"
            mkt_studio.OUT_DIR = disk_out
            mkt_studio.UPLOAD_DIR = disk_out / "uploads"
            mkt_studio.STUDIO_FILE = disk_out / "marketing_posts_studio.json"

        srv = ThreadingHTTPServer(("127.0.0.1", 0), pnl_server.PnLHandler)
        _SERVER = srv
        _PORT = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True, name="pnl-bridge-http")
        t.start()
        return _PORT


async def _proxy_to_pnl(request: Request, target_path: str | None = None) -> Response:
    port = _ensure_pnl_server()
    path = target_path if target_path is not None else request.url.path
    qs = request.url.query
    url = f"http://127.0.0.1:{port}{path}" + (f"?{qs}" if qs else "")
    body = await request.body()

    fwd_headers = {}
    for k, v in request.headers.items():
        lk = k.lower()
        if lk in ("host", "content-length", "connection"):
            continue
        fwd_headers[k] = v

    if "x-forwarded-for" not in fwd_headers and request.client:
        fwd_headers["x-forwarded-for"] = request.client.host

    async with httpx.AsyncClient(timeout=60.0, follow_redirects=False) as client:
        upstream = await client.request(
            method=request.method,
            url=url,
            headers=fwd_headers,
            content=body,
        )

    resp = Response(content=upstream.content, status_code=upstream.status_code)
    for k, v in upstream.headers.multi_items():
        lk = k.lower()
        if lk in ("transfer-encoding", "connection", "content-length", "server", "date"):
            continue
        resp.headers.append(k, v)
    return resp


def register_pnl_routes(app: FastAPI) -> None:
    @app.api_route("/pnl", methods=["GET", "POST"])
    async def pnl_root(request: Request):
        return await _proxy_to_pnl(request, target_path="/")

    exact_paths = [
        "/thu-chi",
        "/staff",
        "/ops",
        "/marketing",
        "/login",
        "/staff-login",
        "/logout",
        "/healthz",
        "/manifest.json",
        "/manifest-staff.json",
        "/logo.png",
        "/logo-round.png",
        "/apple-touch-icon.png",
        "/apple-touch-icon-precomposed.png",
        "/favicon.ico",
        "/hq-manifest.json",
        "/manifest.json",
        "/manifest-staff.json",
        "/sw.js",
        "/pwa-icon-192.png",
        "/pwa-icon-512.png",
        "/api/vouchers",
        "/api/balances",
        "/api/customers-quick",
        "/api/qa-tasks",
        "/api/qa-decisions",
        "/api/qa-action",
        "/api/qa-test-telegram",
        "/api/evisa-alerts",
        "/api/service-alerts",
        "/api/evisa-alerts/send-telegram",
        "/api/service-alerts/send-telegram",
        "/api/crm-sla",
        "/api/marketing-intel",
        "/api/marketing-studio",
        "/api/bidv-statements",
        "/api/bidv-webhook",
        "/api/bidv-import-excel",
        "/api/login",
        "/api/sync",
        "/api/save-opex",
        "/api/download-excel",
    ]
    for p in exact_paths:
        app.add_api_route(p, _proxy_to_pnl, methods=["GET", "POST"])

    prefix_paths = [
        "/api/vouchers/{rest:path}",
        "/api/marketing-intel/{rest:path}",
        "/api/marketing-studio/{rest:path}",
        "/uploads/{rest:path}",
        "/marketing-assets/{rest:path}",
    ]
    for p in prefix_paths:
        app.add_api_route(p, _proxy_to_pnl, methods=["GET", "POST"])
