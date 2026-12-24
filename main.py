import os
import sys
import re
import json
import hmac
import hashlib
import html as html_lib
from types import SimpleNamespace
from collections import defaultdict
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from pydantic import BaseModel, Field
import httpx
from fastapi import FastAPI, Request, BackgroundTasks, Response, UploadFile, File, Depends, Header, HTTPException
import shutil
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import uvicorn
from contextlib import asynccontextmanager

from ai_agent import process_chat
from lark_api import create_order, update_order_status, get_all_orders
from google_sheet_sync import sync_order_to_sheet
from telegram_router import (
    router as telegram_router,
    tg_app,
    send_to_bus_group,
    send_to_admin_group,
    get_scheme_command,
    normalize_date,
    calculate_smart_departure,
    validate_and_adjust_departure,
    latest_seat_maps,
    scheme_history,
    get_customer_service_type,
    get_or_create_seat_map,
    notify_admin_incoming_message,
    format_bus_booking_notification,
)
from memory_store import memory_store, log_message, get_recent_logs, load_session_history
import customer_memory
from i18n import get_lang_code, get_msg

import time
import asyncio

# === BẢO MẬT: RATE LIMITER & WEBHOOK HMAC HELPERS ===
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)
_RATE_LIMIT_MAX = 5
_RATE_LIMIT_WINDOW_SEC = 300.0
_PUBLIC_LEAD_MAX = 8
_PUBLIC_LEAD_WINDOW_SEC = 600.0
_WEB_WIDGET_ID_RE = re.compile(
    r"^(?:(?:web|guest|vis)_[A-Za-z0-9_-]{12,}|[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$"
)


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _is_rate_limited(bucket_key: str, max_hits: int = _RATE_LIMIT_MAX, window_sec: float = _RATE_LIMIT_WINDOW_SEC) -> bool:
    now = time.time()
    cutoff = now - window_sec
    hits = [t for t in _RATE_BUCKETS[bucket_key] if t > cutoff]
    _RATE_BUCKETS[bucket_key] = hits
    return len(hits) >= max_hits


def _record_rate_hit(bucket_key: str) -> None:
    _RATE_BUCKETS[bucket_key].append(time.time())


def _clear_rate_hits(bucket_key: str) -> None:
    _RATE_BUCKETS.pop(bucket_key, None)


def _verify_meta_hmac(raw_body: bytes, signature_header: str) -> bool:
    secret = (os.getenv("META_APP_SECRET") or os.getenv("FB_APP_SECRET") or "").strip()
    if not secret:
        return True
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())


def _verify_zalo_mac(raw_body: bytes, mac_header: str) -> bool:
    secret = os.getenv("ZALO_OA_SECRET_KEY", "").strip()
    if not secret:
        return True
    if not mac_header:
        return False
    try:
        payload = json.loads(raw_body.decode("utf-8", errors="ignore"))
        app_id = str(payload.get("app_id", ""))
        ts = str(payload.get("timestamp", ""))
        raw_str = f"{app_id}{raw_body.decode('utf-8')}{ts}{secret}"
        calc_sha = hashlib.sha256(raw_str.encode("utf-8")).hexdigest()
        if hmac.compare_digest(calc_sha, mac_header.replace("mac=", "").strip()):
            return True
    except Exception:
        pass
    calc_hmac = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(calc_hmac, mac_header.replace("mac=", "").strip())


def _get_allowed_origins() -> list[str]:
    env_origins = os.getenv("ALLOWED_ORIGINS", "").strip()
    if env_origins:
        return [o.strip().rstrip("/") for o in env_origins.split(",") if o.strip() and o.strip() != "*"]
    return [
        "https://www.babysittervietnam.com",
        "https://babysittervietnam.com",
        "https://www.easytripvisa.com",
        "https://easytripvisa.com",
        "https://easytrip-p-l-dashboard.onrender.com",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]


class PublicVisaLeadRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    contact: str = Field(..., min_length=4, max_length=120)
    channel: str = Field(default="whatsapp", max_length=32)
    service_type: str = Field(..., min_length=2, max_length=80)
    route_or_speed: str = Field(default="", max_length=160)
    nationality: str = Field(default="", max_length=80)
    adults: int = Field(default=1, ge=1, le=30)
    children_under_9: int = Field(default=0, ge=0, le=20)
    travel_date: str = Field(default="", max_length=40)
    estimated_price_vnd: Optional[int] = Field(default=None, ge=0, le=500000000)
    estimated_price_usd: Optional[float] = Field(default=None, ge=0, le=50000)
    language: str = Field(default="en", max_length=10)
    notes: str = Field(default="", max_length=4000)
    consent_data_processing: bool = Field(...)
    consent_service_contract: bool = Field(...)
    consent_version: str = Field(default="v1.0-2026-12", max_length=40)
    consent_timestamp_client: str = Field(default="", max_length=64)


class AdminContractGenerateRequest(BaseModel):
    order_id: str = Field(default="", max_length=60)
    consent_id: str = Field(default="", max_length=60)
    contract_no: str = Field(default="", max_length=40)
    customer_name: str = Field(..., min_length=2, max_length=160)
    passport_no: str = Field(..., min_length=3, max_length=40)
    date_of_issue: str = Field(default="", max_length=40)
    nationality: str = Field(..., min_length=2, max_length=100)
    email: str = Field(default="", max_length=160)
    total_amount: int = Field(..., ge=0, le=500000000)
    state_fee: int = Field(default=662500, ge=0, le=100000000)
    transport_fee: int = Field(default=0, ge=0, le=100000000)
    service_fee: Optional[int] = Field(default=None, ge=0, le=500000000)


_session_locks: dict[str, asyncio.Lock] = {}

def get_session_lock(session_id: str) -> asyncio.Lock:
    """Lấy hoặc khởi tạo async lock cho session_id để tránh race condition khi khách gửi nhiều tin/ảnh cùng lúc"""
    if session_id not in _session_locks:
        _session_locks[session_id] = asyncio.Lock()
    return _session_locks[session_id]

def update_env_file(key: str, value: str):
    import re
    env_path = ".env"
    if not os.path.exists(env_path):
        with open(env_path, "w", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")
        return
        
    with open(env_path, "r", encoding="utf-8") as f:
        content = f.read()
        
    lines = content.splitlines(keepends=True)
    replaced = False
    new_lines = []
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=.*")
    for line in lines:
        if pattern.match(line):
            new_lines.append(f"{key}={value}\n")
            replaced = True
        else:
            new_lines.append(line)
            
    if not replaced:
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] = new_lines[-1] + "\n"
        new_lines.append(f"{key}={value}\n")
        
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)


async def webhook_guardian():
    import asyncio
    render_url = os.getenv("RENDER_EXTERNAL_URL")
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not render_url or not token:
        return
    render_url = render_url.rstrip("/")
    webhook_url = f"{render_url}/telegram/webhook"
    print(f"🛡️ Webhook Guardian started checking: {webhook_url}")
    
    while True:
        try:
            async with httpx.AsyncClient() as client:
                res = await client.get(f"https://api.telegram.org/bot{token}/getWebhookInfo")
                info = res.json()
                if info.get("ok"):
                    current_url = info.get("result", {}).get("url", "")
                    if current_url != webhook_url:
                        print(f"🛡️ Webhook mismatch! Current: '{current_url}', Expected: '{webhook_url}'. Restoring...")
                        wh_data = {"url": webhook_url}
                        tg_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
                        if tg_secret:
                            wh_data["secret_token"] = tg_secret
                        set_res = await client.post(
                            f"https://api.telegram.org/bot{token}/setWebhook",
                            data=wh_data
                        )
                        print(f"🛡️ Webhook restored: {set_res.json()}")
        except Exception as e:
            print(f"🛡️ Webhook Guardian check failed: {e}")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    from visa_reminder import start_daily_reminder_loop
    from pnl_suite.ai_brand_audit import start_daily_ai_brand_audit_loop
    
    await tg_app.initialize()
    await tg_app.start()
    
    # Khởi động tiến trình nhắc nhở hết hạn visa tự động hàng ngày
    reminder_task = asyncio.create_task(start_daily_reminder_loop(tg_app.bot, run_hour_utc=2))
    ai_brand_task = asyncio.create_task(start_daily_ai_brand_audit_loop(run_hour_utc=3, run_minute=0))
    
    # Thiết lập webhook Telegram tự động khi chạy trên Render
    render_url = os.getenv("RENDER_EXTERNAL_URL")
    guardian_task = None
    if render_url:
        render_url = render_url.rstrip("/")
        webhook_url = f"{render_url}/telegram/webhook"
        token = os.getenv("TELEGRAM_BOT_TOKEN")
        if token:
            print(f"Setting Telegram Webhook to: {webhook_url}")
            async with httpx.AsyncClient() as client:
                try:
                    wh_data = {"url": webhook_url}
                    tg_secret = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
                    if tg_secret:
                        wh_data["secret_token"] = tg_secret
                    else:
                        print("⚠️ [SECURITY] TELEGRAM_WEBHOOK_SECRET is not set; Telegram webhook signature check disabled.")
                    res = await client.post(
                        f"https://api.telegram.org/bot{token}/setWebhook",
                        data=wh_data
                    )
                    print(f"Set webhook result: {res.json()}")
                except Exception as e:
                    print(f"Failed to set Telegram webhook: {e}")
            
            # Start the Webhook Guardian background task
            guardian_task = asyncio.create_task(webhook_guardian())
    else:
        print("Running locally. Skipping Telegram Webhook registration (polling will be handled by telegram_poller.py).")
        
    yield
    if guardian_task:
        guardian_task.cancel()
        try:
            await guardian_task
        except asyncio.CancelledError:
            pass
            
    if reminder_task:
        reminder_task.cancel()
        try:
            await reminder_task
        except asyncio.CancelledError:
            pass
    if ai_brand_task:
        ai_brand_task.cancel()
        try:
            await ai_brand_task
        except asyncio.CancelledError:
            pass
            
    await tg_app.stop()
    await tg_app.shutdown()


app = FastAPI(title="Easy Trip & Visa Omnichannel", lifespan=lifespan)

# Tự động tạo thư mục static nếu thiếu
if not os.path.exists("static"):
    os.makedirs("static")

# Mount thư mục static để truy cập ảnh sơ đồ ghế từ URL
app.mount("/static", StaticFiles(directory="static"), name="static")

# Đường dẫn nhanh tới từng phiên bản ngôn ngữ của Co-Pilot Studio (đặt trước mount StaticFiles)
@app.get("/copilot")
@app.get("/copilot/")
async def copilot_root_redirect():
    return RedirectResponse(url="/copilot/index.html")


@app.get("/copilot/ko")
@app.get("/copilot/korean")
async def copilot_ko_redirect():
    return RedirectResponse(url="/copilot/index_ko.html")


@app.get("/copilot/en")
@app.get("/copilot/english")
async def copilot_en_redirect():
    return RedirectResponse(url="/copilot/index_en.html")


@app.get("/copilot/sw.js")
async def copilot_service_worker():
    return FileResponse(
        os.path.join(os.path.dirname(__file__), "copilot", "sw.js"),
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/copilot/",
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )


# Mount thư mục copilot để truy cập dashboard quản lý live chat
if not os.path.exists("copilot"):
    os.makedirs("copilot")
app.mount("/copilot", StaticFiles(directory="copilot"), name="copilot")


if not os.getenv("ADMIN_ACCESS_PASSWORD", "").strip():
    print("🚨 [SECURITY] ADMIN_ACCESS_PASSWORD env var is not set; admin routes will fail closed (503).")
if not os.getenv("INTERNAL_SYNC_KEY", "").strip():
    print("🚨 [SECURITY] INTERNAL_SYNC_KEY env var is not set; internal CRM analytics route will fail closed (503).")
if not (os.getenv("META_APP_SECRET") or os.getenv("FB_APP_SECRET") or "").strip():
    print("⚠️ [SECURITY] META_APP_SECRET/FB_APP_SECRET not set; Meta webhook HMAC verification disabled.")
if not os.getenv("ZALO_OA_SECRET_KEY", "").strip():
    print("⚠️ [SECURITY] ZALO_OA_SECRET_KEY not set; Zalo webhook MAC verification disabled.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Internal-Key", "X-Telegram-Bot-Api-Secret-Token"],
)


def verify_admin_access(authorization: str = Header(None)):
    expected_password = os.getenv("ADMIN_ACCESS_PASSWORD", "").strip()
    if not expected_password:
        raise HTTPException(status_code=503, detail="Admin authentication is not configured.")
    if not authorization:
        raise HTTPException(status_code=401, detail="Mã truy cập bị thiếu.")
    token = authorization.split(" ")[-1].strip() if " " in authorization else authorization.strip()
    if not hmac.compare_digest(token, expected_password):
        raise HTTPException(status_code=403, detail="Mã truy cập không hợp lệ.")


# === TRANG QUẢN TRỊ LOGS ===
@app.get("/admin/logs", response_class=HTMLResponse, dependencies=[Depends(verify_admin_access)])
async def view_logs():
    logs = get_recent_logs(200)
    html = """<html><head><title>Admin Logs</title>
    <style>
        body { font-family: 'Segoe UI', sans-serif; background: #f0f2f5; padding: 30px; }
        .container { max-width: 1000px; margin: 0 auto; }
        .item { background: white; padding: 20px; margin-bottom: 15px; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); border-left: 8px solid #ddd; }
        .User { border-left-color: #0084ff; }
        .Bot { border-left-color: #44bec7; }
        .meta { font-size: 0.85em; color: #999; margin-bottom: 8px; }
        .platform { background: #e4e6eb; padding: 2px 6px; border-radius: 4px; font-weight: bold; }
        .content { line-height: 1.5; color: #1c1e21; white-space: pre-wrap; }
    </style></head>
    <body><div class="container">
    <h1>📋 Lịch sử hội thoại Omnichannel</h1>
    """
    for log in logs:
        raw_role = str(log.get("role", "User") or "User")
        css_role = "Bot" if raw_role.lower() in ("bot", "assistant") else "User"
        safe_role = html_lib.escape(raw_role)
        safe_ts = html_lib.escape(str(log.get("timestamp", "")))
        safe_plat = html_lib.escape(str(log.get("platform", "")))
        safe_uid = html_lib.escape(str(log.get("user_id", "")))
        safe_content = html_lib.escape(str(log.get("content", "")))
        html += f"""
        <div class="item {css_role}">
            <div class="meta">{safe_ts} | <span class="platform">{safe_plat}</span> | ID: {safe_uid}</div>
            <div class="content"><b>{safe_role}:</b> {safe_content}</div>
        </div>
        """
    return html + "</div></body></html>"


# === GIAO TIẾP VỚI CÁC KÊNH (ZALO, FB) ===
_zalo_access_token = None
_zalo_token_expiry = 0

async def get_zalo_access_token():
    global _zalo_access_token, _zalo_token_expiry
    now = time.time()
    if _zalo_access_token and now < _zalo_token_expiry:
        return _zalo_access_token

    app_id = os.getenv("ZALO_APP_ID")
    secret_key = os.getenv("ZALO_APP_SECRET")
    refresh_token = os.getenv("ZALO_REFRESH_TOKEN")

    if not app_id or not secret_key or not refresh_token:
        print("Thiếu cấu hình Zalo trong .env")
        return None

    url = "https://oauth.zaloapp.com/v4/oa/access_token"
    headers = {
        "secret_key": secret_key,
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "app_id": app_id,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token
    }
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(url, headers=headers, data=data)
            res_data = resp.json()
            if "access_token" in res_data:
                _zalo_access_token = res_data["access_token"]
                expires_in = int(res_data.get("expires_in", 90000))
                _zalo_token_expiry = now + expires_in - 300
                new_refresh = res_data.get("refresh_token")
                if new_refresh and new_refresh != refresh_token:
                    os.environ["ZALO_REFRESH_TOKEN"] = new_refresh
                    update_env_file("ZALO_REFRESH_TOKEN", new_refresh)
                return _zalo_access_token
            else:
                print("Lỗi làm mới token Zalo:", res_data)
        except Exception as e:
            print("Exception khi refresh Zalo token:", e)
    return None

async def send_zalo_message(user_id: str, text: str) -> tuple[bool, str]:
    token = await get_zalo_access_token()
    if not token:
        msg = "Không lấy được access token Zalo (Refresh Token đã hết hạn / không hợp lệ - Error -14014)"
        print(f"❌ send_zalo_message: {msg}")
        return False, msg
    url = "https://openapi.zalo.me/v3.0/oa/message/cs"
    headers = {"access_token": token, "Content-Type": "application/json"}
    payload = {"recipient": {"user_id": user_id}, "message": {"text": text}}
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(url, headers=headers, json=payload)
            print(f"Zalo send message response: {resp.status_code} - {resp.text}")
            res_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            if res_data.get("error") == 0:
                return True, resp.text
            else:
                return False, f"Zalo Error {res_data.get('error')}: {res_data.get('message', resp.text)}"
        except Exception as e:
            print(f"Zalo send message failed: {e}")
            return False, str(e)

async def send_zalo_image(user_id: str, image_url: str) -> tuple[bool, str]:
    token = await get_zalo_access_token()
    if not token:
        msg = "Không lấy được access token Zalo (Refresh Token đã hết hạn / không hợp lệ - Error -14014)"
        print(f"❌ send_zalo_image: {msg}")
        return False, msg
    url = "https://openapi.zalo.me/v3.0/oa/message/cs"
    headers = {"access_token": token, "Content-Type": "application/json"}
    payload = {
        "recipient": {"user_id": user_id},
        "message": {
            "attachment": {
                "type": "template",
                "payload": {
                    "template_type": "media",
                    "elements": [{"media_type": "image", "url": image_url}]
                }
            }
        }
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(url, headers=headers, json=payload)
            print(f"Zalo send image response: {resp.status_code} - {resp.text}")
            res_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            if res_data.get("error") == 0:
                return True, resp.text
            else:
                return False, f"Zalo Error {res_data.get('error')}: {res_data.get('message', resp.text)}"
        except Exception as e:
            print(f"Zalo send image failed: {e}")
            return False, str(e)

def get_fb_page_token(page_id: str = None) -> str | None:
    """Lấy Page Access Token theo page_id.
    Ưu tiên: FB_PAGE_TOKEN_{PAGE_ID} → FB_PAGE_ACCESS_TOKEN (fallback)
    """
    if page_id:
        token = os.getenv(f"FB_PAGE_TOKEN_{page_id}")
        if token:
            return token
    return os.getenv("FB_PAGE_ACCESS_TOKEN")


async def send_facebook_message(user_id: str, text: str, page_id: str = None) -> tuple[bool, str]:
    token = get_fb_page_token(page_id)
    if not token:
        msg = f"Không cấu hình token cho page {page_id or 'default'}"
        print(f"❌ send_facebook_message: {msg}")
        return False, msg
    url = f"https://graph.facebook.com/v19.0/me/messages?access_token={token}"
    payload = {"recipient": {"id": user_id}, "message": {"text": text}}
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(url, json=payload)
            print(f"Facebook send message response (page={page_id}): {resp.status_code} - {resp.text}")
            if resp.status_code in [200, 201]:
                return True, resp.text
            else:
                err_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = err_data.get("error", {}).get("message", resp.text)
                return False, f"FB Error {resp.status_code}: {err_msg}"
        except Exception as e:
            print(f"Facebook send message failed: {e}")
            return False, str(e)

async def send_facebook_image(user_id: str, image_url: str, page_id: str = None, local_file_path: str = None) -> tuple[bool, str]:
    token = get_fb_page_token(page_id)
    if not token:
        msg = f"Không cấu hình token cho page {page_id or 'default'}"
        print(f"❌ send_facebook_image: {msg}")
        return False, msg
    url = f"https://graph.facebook.com/v19.0/me/messages?access_token={token}"
    
    # 1. Thử gửi trực tiếp qua filedata nếu có file local trên đĩa
    if local_file_path and os.path.exists(local_file_path):
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                data = {
                    "recipient": json.dumps({"id": str(user_id)}),
                    "message": json.dumps({
                        "attachment": {
                            "type": "image",
                            "payload": {"is_reusable": True}
                        }
                    })
                }
                with open(local_file_path, "rb") as f:
                    files = {"filedata": (os.path.basename(local_file_path), f, "image/jpeg")}
                    resp = await client.post(url, data=data, files=files)
                print(f"Facebook send local image response (page={page_id}): {resp.status_code} - {resp.text}")
                if resp.status_code in [200, 201]:
                    return True, resp.text
        except Exception as e_file:
            print(f"Facebook send local image failed, fallback to URL: {e_file}")

    # 2. Gửi qua URL công khai
    payload = {
        "recipient": {"id": str(user_id)},
        "message": {
            "attachment": {
                "type": "image",
                "payload": {"url": image_url, "is_reusable": True}
            }
        }
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            resp = await client.post(url, json=payload)
            print(f"Facebook send image response (page={page_id}): {resp.status_code} - {resp.text}")
            if resp.status_code in [200, 201]:
                return True, resp.text
            else:
                err_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = err_data.get("error", {}).get("message", resp.text)
                return False, f"FB Error {resp.status_code}: {err_msg}"
        except Exception as e:
            print(f"Facebook send image failed: {e}")
            return False, str(e)

def get_whatsapp_credentials(phone_number_id: str = None) -> tuple[Optional[str], Optional[str]]:
    """Lấy Access Token và Phone Number ID của WhatsApp Cloud API"""
    token = os.getenv("WHATSAPP_ACCESS_TOKEN") or os.getenv("WHATSAPP_TOKEN")
    p_id = phone_number_id or os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    return token, p_id


async def send_whatsapp_message(to_number: str, text: str, phone_number_id: str = None) -> tuple[bool, str]:
    """Gửi tin nhắn văn bản qua WhatsApp Business Cloud API và trả về (is_success, error_or_id)"""
    token, p_id = get_whatsapp_credentials(phone_number_id)
    if not token or not p_id:
        msg = "Chưa cấu hình WHATSAPP_ACCESS_TOKEN hoặc WHATSAPP_PHONE_NUMBER_ID"
        print(f"❌ send_whatsapp_message: {msg}")
        return False, msg
    clean_to = re.sub(r"[^\d]", "", str(to_number))
    url = f"https://graph.facebook.com/v19.0/{p_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_to,
        "type": "text",
        "text": {"preview_url": False, "body": text}
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(url, json=payload, headers=headers)
            print(f"WhatsApp send message response ({clean_to}): {resp.status_code} - {resp.text}")
            if resp.status_code in [200, 201]:
                return True, resp.text
            else:
                err_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = err_data.get("error", {}).get("message", resp.text)
                return False, f"HTTP {resp.status_code}: {err_msg}"
        except Exception as e:
            print(f"WhatsApp send message failed: {e}")
            return False, str(e)


async def send_whatsapp_image(to_number: str, image_url: str, phone_number_id: str = None) -> tuple[bool, str]:
    """Gửi hình ảnh qua WhatsApp Business Cloud API và trả về (is_success, error_or_id)"""
    token, p_id = get_whatsapp_credentials(phone_number_id)
    if not token or not p_id:
        msg = "Chưa cấu hình WHATSAPP_ACCESS_TOKEN hoặc WHATSAPP_PHONE_NUMBER_ID"
        print(f"❌ send_whatsapp_image: {msg}")
        return False, msg
    clean_to = re.sub(r"[^\d]", "", str(to_number))
    url = f"https://graph.facebook.com/v19.0/{p_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": clean_to,
        "type": "image",
        "image": {"link": image_url}
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(url, json=payload, headers=headers)
            print(f"WhatsApp send image response ({clean_to}): {resp.status_code} - {resp.text}")
            if resp.status_code in [200, 201]:
                return True, resp.text
            else:
                err_data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = err_data.get("error", {}).get("message", resp.text)
                return False, f"HTTP {resp.status_code}: {err_msg}"
        except Exception as e:
            print(f"WhatsApp send image failed: {e}")
            return False, str(e)


async def get_facebook_user_profile(user_id: str, page_id: str = None) -> Optional[str]:
    """Lấy tên khách hàng từ Facebook: Thử endpoint Conversations của Page trước, sau đó fallback sang PSID direct"""
    candidate_pages = [page_id] if page_id else ["1244422022092408", "944798045391211"]
    
    for pid in candidate_pages:
        token = get_fb_page_token(pid)
        if not token:
            continue
            
        # Cách 1: Truy vấn qua endpoint Conversations của Page (chính xác 100% và không bị chặn bởi User Profile API)
        url_conv = f"https://graph.facebook.com/v19.0/{pid}/conversations"
        params = {
            "user_id": str(user_id),
            "fields": "participants,senders",
            "access_token": token
        }
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(url_conv, params=params)
                if resp.status_code == 200:
                    data = resp.json().get("data", [])
                    for conv in data:
                        for p in conv.get("participants", {}).get("data", []):
                            if str(p.get("id")) == str(user_id) and p.get("name"):
                                name = p["name"].strip()
                                print(f"👤 Facebook Conversations API lấy được tên khách {user_id}: {name}")
                                return name
                        for s in conv.get("senders", {}).get("data", []):
                            if str(s.get("id")) == str(user_id) and s.get("name"):
                                name = s["name"].strip()
                                print(f"👤 Facebook Conversations API lấy được tên khách {user_id}: {name}")
                                return name
        except Exception as e:
            print(f"⚠️ Lỗi Facebook Conversations API {user_id}: {e}")

    # Cách 2: Fallback trực tiếp qua PSID nếu Cách 1 không có kết quả
    token = get_fb_page_token(page_id)
    if token:
        url_direct = f"https://graph.facebook.com/v19.0/{user_id}?fields=first_name,last_name,name&access_token={token}"
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(url_direct)
                if resp.status_code == 200:
                    data = resp.json()
                    name = data.get("name")
                    if not name:
                        first = data.get("first_name", "").strip()
                        last = data.get("last_name", "").strip()
                        if first or last:
                            name = f"{first} {last}".strip()
                    if name:
                        print(f"👤 Facebook PSID API lấy được tên khách {user_id}: {name}")
                        return name
        except Exception as e:
            print(f"⚠️ Lỗi Facebook PSID API {user_id}: {e}")

    return None


async def get_zalo_user_profile(user_id: str) -> Optional[str]:
    """Lấy tên hiển thị của khách hàng từ Zalo OA API"""
    token = await get_zalo_access_token()
    if not token:
        return None
    url = "https://openapi.zalo.me/v3.0/oa/user/detail"
    headers = {"access_token": token}
    params = {"data": json.dumps({"user_id": str(user_id)})}
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(url, headers=headers, params=params)
            if resp.status_code == 200:
                res_data = resp.json()
                if res_data.get("error") == 0:
                    display_name = res_data.get("data", {}).get("display_name")
                    if display_name:
                        print(f"👤 Zalo API lấy được tên khách {user_id}: {display_name}")
                        return display_name
            else:
                print(f"ℹ️ Zalo API profile ({user_id}) trả về {resp.status_code}: {resp.text[:120]}")
    except Exception as e:
        print(f"⚠️ Lỗi Zalo API get profile {user_id}: {e}")
    return None


# === LUỒNG XỬ LÝ CHUNG CHO MỌI KÊNH ===
# ─── SESSION TTL ─────────────────────────────────────────────────
# Nếu khách im lặng quá thời gian này thì reset context hội thoại
# (giữ nguyên hồ sơ khách: tên, sơ điện thoại, tier trong SQLite)
SESSION_TTL_HOURS = 8


def reset_session_if_expired(session_id: str) -> bool:
    """
    Kiểm tra xẻ phiên đã hết hiệu lực chưa (im lặng > SESSION_TTL_HOURS).
    Nếu hết TTL:
      - Xóa messages + draft + data + phase + completed khỏi RAM
      - Xóa messages trong SQLite (giữ nguyên bảng customers)
    Trả về True nếu đã reset.
    """
    last_update_str = memory_store.get(f"{session_id}_last_update")
    if not last_update_str:
        return False  # Chưa có tương tác nào, không cần reset

    try:
        last_update = datetime.strptime(last_update_str, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return False

    elapsed = datetime.now() - last_update
    if elapsed < timedelta(hours=SESSION_TTL_HOURS):
        return False  # Chưa hết TTL

    # ─── Đã hết TTL → xóa context cũ ───
    # 1. Xóa messages trong RAM
    if session_id in memory_store:
        del memory_store[session_id]

    # 2. Xóa các keys phụ của session (data, phase, draft, completed, order...)
    keys_to_clear = [k for k in list(memory_store.keys())
                     if k.startswith(session_id + "_") and k not in (
                         f"{session_id}_mode",      # giữ chế độ bot
                         f"{session_id}_name",      # giữ tên hiển thị
                     )]
    for k in keys_to_clear:
        del memory_store[k]

    # 3. Xóa messages phên này trong SQLite (để không nạp lại context cũ)
    try:
        customer_memory.clear_session_messages(session_id)
    except Exception as e:
        print(f"⚠️ Không thể xóa session messages SQLite ({session_id}): {e}")

    hours = round(elapsed.total_seconds() / 3600, 1)
    print(f"🔄 [SESSION RESET] {session_id} — Đã im lặng {hours}h (> {SESSION_TTL_HOURS}h). Bắt đầu phiên mới.")
    return True


SHADOW_CAPTURE_ALWAYS_ON = True


def record_omnichannel_staff_reply(platform: str, user_id: str, text: str, session_id: str):
    """
    Ghi nhận tin nhắn chiều nhân viên trả lời thủ công (Meta is_echo / Zalo oa_send_*)
    vào SQLite CRM (easytrip_chat.db) với role='staff' để tra cứu, đối soát & đo SLA < 5 phút.
    """
    clean_text = (text or "").strip()
    if not user_id or not clean_text:
        return
    # Chống ghi trùng nếu bot vừa gửi đúng nội dung này ngay trước đó
    hist = memory_store.get(session_id)
    if isinstance(hist, list) and hist:
        last_m = hist[-1]
        if isinstance(last_m, dict) and last_m.get("role") == "assistant" and (last_m.get("content") or "").strip() == clean_text:
            return
    cust_id = None
    try:
        cust = customer_memory.get_or_create_customer(platform.lower(), str(user_id))
        cust_id = cust.get("customer_id") if isinstance(cust, dict) else None
    except Exception as e_cust:
        print(f"⚠️ [ShadowMode/{platform}] Không tìm/tạo được customer {user_id}: {e_cust}")
    log_message(str(user_id), platform, "staff", clean_text, customer_id=cust_id, session_id=session_id)
    if session_id not in memory_store or not isinstance(memory_store.get(session_id), list):
        memory_store[session_id] = []
    memory_store[session_id].append({"role": "assistant", "content": clean_text})
    if len(memory_store[session_id]) > 40:
        memory_store[session_id] = memory_store[session_id][-40:]
    print(f"📝 [ShadowMode/{platform}] Đã ghi nhận tin nhắn NHÂN VIÊN gửi cho {user_id}")


async def process_omnichannel_logic(user_id, platform, user_text, session_id, agent="Direct", customer_name: Optional[str] = None):
    # 1. Truy xuất hoặc tạo mới hồ sơ khách hàng từ SQLite
    cust_profile = customer_memory.get_or_create_customer(platform.lower(), str(user_id), full_name=customer_name)
    cust_id = cust_profile.get("customer_id") if cust_profile else None

    log_message(user_id, platform, "User", user_text, customer_id=cust_id, session_id=session_id)

    # 2. Kiểm tra và reset phiên nếu khách im lặng quá SESSION_TTL_HOURS
    was_reset = reset_session_if_expired(session_id)

    load_session_history(session_id)
        
    # Lấy trạng thái trước đó để so sánh thay đổi
    prev_data = memory_store.get(f"{session_id}_data")
    prev_seat = getattr(prev_data, "ghe_chon", None) if prev_data else None

    memory_store[session_id].append({"role": "user", "content": user_text})
    memory_store[f"{session_id}_last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # Ghi nhận tên hiển thị nếu chưa có hoặc cập nhật tên thật
    existing_name = memory_store.get(f"{session_id}_name")
    cust_name_db = cust_profile.get("full_name") if cust_profile else None
    
    if customer_name and customer_name.strip() and not customer_name.startswith("Khách "):
        memory_store[f"{session_id}_name"] = customer_name.strip()
    elif cust_name_db and cust_name_db.strip() and not cust_name_db.startswith("Khách "):
        memory_store[f"{session_id}_name"] = cust_name_db.strip()
    elif not existing_name:
        memory_store[f"{session_id}_name"] = f"Khách {platform} ({str(user_id)[:6]})"

    # Luồng SHADOW_CAPTURE luôn đã ghi nhận tin nhắn khách ở dòng log_message phía trên.
    # Luồng điều khiển Bot (auto | copilot | off | manual) chạy độc lập theo GLOBAL_BOT_MODE / session_mode.
    global_mode = memory_store.get("GLOBAL_BOT_MODE", os.getenv("DEFAULT_BOT_MODE", "off"))
    session_mode = memory_store.get(f"{session_id}_mode")
    mode = session_mode if session_mode is not None else global_mode
    if mode in ["manual", "off", "shadow"]:
        # Chế độ thủ công hoàn toàn / tắt bot, không tự động trả lời
        print(f"⏸️ [Bot Paused/Manual] Bỏ qua tự động trả lời cho {session_id} (Mode: {mode})")
        await notify_admin_incoming_message(
            platform=platform,
            user_id=str(user_id),
            user_text=user_text,
            session_id=session_id,
            user_name=memory_store.get(f"{session_id}_name"),
            agent=agent,
            mode=mode
        )
        return None, None
        
    if mode == "copilot":
        # Chế độ Co-pilot: Bot tạo tin nhắn nháp nhưng không tự động gửi
        try:
            ai_response = await process_chat(memory_store[session_id], customer_profile=cust_profile)
            reply = ai_response.reply_message
            memory_store[f"{session_id}_draft"] = reply
            memory_store[f"{session_id}_draft_data"] = ai_response.extracted_data
            memory_store[f"{session_id}_draft_phase"] = ai_response.current_phase
            
            # Cập nhật hồ sơ khách hàng nếu AI trích xuất được thông tin
            extracted_data = ai_response.extracted_data
            if extracted_data and cust_id:
                profile_updates = {}
                if getattr(extracted_data, "ho_ten", None):
                    profile_updates["full_name"] = extracted_data.ho_ten
                    memory_store[f"{session_id}_name"] = extracted_data.ho_ten
                if getattr(extracted_data, "quoc_tich", None):
                    profile_updates["nationality"] = extracted_data.quoc_tich
                if getattr(extracted_data, "so_dien_thoai", None):
                    profile_updates["phone_number"] = str(extracted_data.so_dien_thoai)
                    customer_memory.link_platform_by_phone(str(extracted_data.so_dien_thoai), platform.lower(), str(user_id))
                if profile_updates:
                    customer_memory.update_customer_profile(cust_id, **profile_updates)

            # Gửi thông báo tức thì cho Admin kèm dự thảo AI
            await notify_admin_incoming_message(
                platform=platform,
                user_id=str(user_id),
                user_text=user_text,
                session_id=session_id,
                user_name=memory_store.get(f"{session_id}_name"),
                agent=agent,
                bot_reply=reply,
                mode=mode
            )
        except Exception as e:
            print(f"Lỗi tạo tin nhắn nháp Co-Pilot ({platform}):", e)
            await notify_admin_incoming_message(
                platform=platform,
                user_id=str(user_id),
                user_text=user_text,
                session_id=session_id,
                user_name=memory_store.get(f"{session_id}_name"),
                agent=agent,
                mode=mode
            )
        return None, None

    try:
        # Gọi AI Agent kèm hồ sơ khách cũ để cá nhân hóa ngữ điệu
        ai_response = await process_chat(memory_store[session_id], customer_profile=cust_profile)
        reply = ai_response.reply_message
        memory_store[session_id].append({"role": "assistant", "content": reply})
        log_message(user_id, platform, "Bot", reply, customer_id=cust_id, session_id=session_id)

        # Gửi thông báo cho Admin nếu là Website hoặc Telegram
        if platform.lower() in ["website", "telegram"]:
            await notify_admin_incoming_message(
                platform=platform,
                user_id=str(user_id),
                user_text=user_text,
                session_id=session_id,
                user_name=memory_store.get(f"{session_id}_name"),
                agent=agent,
                bot_reply=reply,
                mode=mode
            )

        data = ai_response.extracted_data
        # Inject agent from URL param if not set by AI
        if agent and agent != "Direct" and not getattr(data, "agent", None):
            data.agent = agent
        memory_store[f"{session_id}_data"] = data

        # Tự động cập nhật hồ sơ khách hàng vào Database SQLite
        if cust_id:
            try:
                profile_updates = {}
                if getattr(data, "ho_ten", None):
                    profile_updates["full_name"] = data.ho_ten
                    memory_store[f"{session_id}_name"] = data.ho_ten
                if getattr(data, "quoc_tich", None): profile_updates["nationality"] = data.quoc_tich
                if getattr(data, "so_dien_thoai", None):
                    profile_updates["phone_number"] = str(data.so_dien_thoai)
                    customer_memory.link_platform_by_phone(str(data.so_dien_thoai), platform.lower(), str(user_id))
                if getattr(data, "ghe_chon", None): profile_updates["preferred_seat"] = data.ghe_chon
                if getattr(data, "diem_don", None): profile_updates["preferred_pickup"] = data.diem_don
                if getattr(data, "ngay_het_han_visa", None): profile_updates["visa_expiry_date"] = data.ngay_het_han_visa
                if profile_updates:
                    customer_memory.update_customer_profile(cust_id, **profile_updates)
            except Exception as e_prof:
                print(f"⚠️ Cập nhật customer profile thất bại ({platform}): {e_prof}")

        # Xác định ngày đi và loại dịch vụ của khách
        user_only_text = " ".join([m.get("content", "") for m in memory_store.get(session_id, []) if isinstance(m, dict) and m.get("role") == "user"])
        service_type = get_customer_service_type(data, user_only_text=user_only_text)
        
        dest = "cambodia" if service_type == "Cambodia" else "laos"
        ngay_di = validate_and_adjust_departure(data.ngay_khoi_hanh or "", data.ngay_het_han_visa or "", data.loai_visa or "", dest)
        if ngay_di:
            data.ngay_khoi_hanh = ngay_di

        # 1. GỬI SCHEME VÀO NHÓM BUS (CHỈ GỬI KHI KHÁCH ĐÃ CHỐT TUYẾN XE VÀ ĐẾN BƯỚC CHỌN GHẾ)
        if ai_response.current_phase == "SEAT_SELECTION" and ngay_di and service_type in ["45D", "90D", "Cambodia"]:
            now = time.time()
            last_sent = scheme_history.get(f"{ngay_di}_{service_type}", 0)
            if (now - last_sent) > (15 * 60):
                cmd = get_scheme_command(ngay_di, service_type)
                if cmd:
                    try:
                        await send_to_bus_group(None, cmd, date=ngay_di, service=service_type)
                        scheme_history[f"{ngay_di}_{service_type}"] = now
                        print(f"🚀 Omnichannel Scheme sent: {cmd} (phase=SEAT_SELECTION, service={service_type})")
                    except Exception as e_bus:
                        print(f"⚠️ Gửi Scheme vào nhóm bus thất bại: {e_bus}")
            else:
                print(f"⏳ Omnichannel: Bỏ qua Scheme cho {ngay_di}_{service_type} (vừa gửi).")

        # 2. Kiểm tra/Tạo Sơ đồ tự động hoặc Gửi Mã QR Thanh Toán
        image_to_send = None
        domain = os.getenv("RENDER_EXTERNAL_URL", "https://chatbot-easytrip.onrender.com").rstrip("/")
        user_text_lower = user_text.lower()
        reply_lower = reply.lower()
        
        # A. Kiểm tra gửi Mã QR Thanh toán Vietcombank OneQR
        pay_keywords = [
            "qr", "qr code", "qr-код", "куар", "кьюар", "thanh toán", "chuyển khoản", "stk", "tài khoản",
            "payment", "how to pay", "pay", "как оплатить", "оплата", "реквизиты", "перевод", "счет",
            "vietcombank", "vcb", "momo", "zalopay", "bank", "send qr", "oneqr", "vietqr"
        ]
        is_pay_query = any(kw in user_text_lower or kw in reply_lower for kw in pay_keywords)
        is_seat_map_query = any(kw in user_text_lower for kw in ["sơ đồ", "seat map", "chọn ghế", "карта мест", "выбор места", "схема мест"])
        
        should_send_qr = (
            ai_response.current_phase in ["PAYMENT", "PAYMENT_PENDING", "CONFIRMATION"]
            or (getattr(data, "ghe_chon", None) and not is_seat_map_query)
            or (is_pay_query and not is_seat_map_query)
        )
        
        if should_send_qr:
            if os.path.exists("static/qr_code.jpg") or os.path.exists("qr_code.jpg"):
                image_to_send = f"{domain}/static/qr_code.jpg?v=2"
                print(f"💳 ({platform}) Tự động đính kèm Mã QR thanh toán Vietcombank OneQR cho khách!")
        elif ngay_di:
            # B. Kiểm tra gửi Sơ đồ ghế
            should_send_map = False
            if ai_response.current_phase == "SEAT_SELECTION" and not getattr(data, "ghe_chon", None):
                should_send_map = True
            
            map_keywords = [
                "sơ đồ", "seat map", "chờ", "ghế trống", "vị trí", "chỗ", "sơ đồ ghế", "chọn ghế",
                "map", "seat selection", "select seat", "available seats",
                "карта мест", "выбор места", "схема мест", "свободные места", "карта",
                "좌석", "좌석 배치도", "배치도"
            ]
            if any(kw in user_text_lower or kw in reply_lower for kw in map_keywords):
                should_send_map = True

            if should_send_map:
                map_data = await get_or_create_seat_map(ngay_di, service_type)
                if map_data:
                    image_to_send = f"{domain}{map_data['url']}"

        # 3. Gửi lệnh đặt ghế cho đối tác nếu khách vừa chọn ghế
        curr_seat = getattr(data, "ghe_chon", None)
        if curr_seat and curr_seat != prev_seat:
            notif_key = f"{session_id}_bus_notified_{curr_seat}"
            if not memory_store.get(notif_key):
                if not getattr(data, "diem_don", None):
                    data.diem_don = "Oceanus"
                
                bus_msg = format_bus_booking_notification(data, ngay_di=ngay_di or "", service_type=service_type or "")
                await send_to_bus_group(None, bus_msg, date=ngay_di or "", service=service_type)
                memory_store[notif_key] = True
                print(f"📢 ({platform}) Đã gửi tin nhắn đặt chỗ {curr_seat} vào topic đối tác!")

        # 4. Chốt đơn & tạo Order trong Lark + thông báo Admin
        if ai_response.is_complete or ai_response.current_phase == "COMPLETED":
            completed_key = f"{session_id}_completed"
            if not memory_store.get(completed_key):
                order_info = await create_order(data, channel=platform, agent=agent)
                if order_info.get("ok") and order_info.get("record_id"):
                    memory_store[completed_key] = True
                record_id = order_info["record_id"]
                order_id = order_info["order_id"]
                price = order_info["price"]
                memory_store[f"{session_id}_record_id"] = record_id
                memory_store[f"{session_id}_order"] = {
                    **order_info,
                    "user_id": user_id,
                    "platform": platform,
                }

                # Lưu chuyến đi vào SQLite trip_history
                if cust_id:
                    try:
                        customer_memory.record_completed_trip(
                            customer_id=cust_id,
                            departure_date=ngay_di or data.ngay_khoi_hanh or datetime.now().strftime("%d/%m"),
                            route=service_type,
                            visa_type=data.loai_visa,
                            seat_number=data.ghe_chon,
                            pickup_location=data.diem_don,
                            price_paid=price,
                            order_id=record_id or order_id,
                            order_status="PENDING",
                        )
                    except Exception as e_trip:
                        print(f"⚠️ Lỗi lưu trip_history vào SQLite ({platform}): {e_trip}")

                # Gửi thông báo Admin với Inline Keyboard
                from telegram import InlineKeyboardButton, InlineKeyboardMarkup
                keyboard = InlineKeyboardMarkup([
                    [
                        InlineKeyboardButton(
                            "✅ Đã nhận tiền",
                            callback_data=f"paid|{record_id}|{session_id}"
                        ),
                        InlineKeyboardButton(
                            "❌ Huỷ đơn",
                            callback_data=f"cancel|{record_id}|{session_id}"
                        ),
                    ]
                ])
                import html as _html, random
                ORDER_GREETINGS = [
                    "🎉 <b>NỔ ĐƠN KÌA BẠN ƠI! TING TING!</b> 💸",
                    "🚀 <b>BÙM! LẠI NỔ ĐƠN MỚI RỒI BẠN ÊI!</b> 🔥",
                    "🔥 <b>LÚA VỀ LÚA VỀ! CÓ ĐƠN MỚI TOANH NÈ!</b> 💰"
                ]
                order_head = random.choice(ORDER_GREETINGS)
                msg = (
                    f"{order_head}\n\n"
                    f"📦 <b>Mã đơn:</b> <code>[{_html.escape(str(order_id))}]</code>\n"
                    f"👤 <b>Khách iu:</b> {_html.escape(str(data.ho_ten or 'Khách hàng'))} / {_html.escape(str(data.nam_sinh or ''))}\n"
                    f"🌏 <b>Quốc tịch:</b> {_html.escape(str(data.quoc_tich or 'Chưa rõ'))} | <b>Kênh:</b> {_html.escape(str(platform))}\n"
                    f"🚌 <b>Chuyến đi:</b> {_html.escape(str(data.loai_visa or ''))} — {_html.escape(str(ngay_di or ''))}\n"
                    f"💺 <b>Ghế & Đón:</b> Ghế {_html.escape(str(data.ghe_chon or ''))} | Điểm đón: {_html.escape(str(data.diem_don or 'Oceanus'))}\n"
                    f"📞 <b>SĐT:</b> {_html.escape(str(data.so_dien_thoai or 'Chưa có SĐT'))}\n"
                    f"💰 <b>Tổng lúa:</b> <b>{price:,} VND</b>\n"
                    f"🏷️ <b>Đại lý / Nguồn:</b> {_html.escape(str(agent or 'Trực tiếp'))}\n"
                    f"📋 <b>Đã đưa thông tin cơ bản vào bảng KHÁCH NGOÀI SỔ</b>\n\n"
                    f"👉 <i>Mau check tài khoản xem lúa về chưa rồi bấm xác nhận bên dưới nhé bạn iu!</i>"
                )
                admin_id = os.getenv("ADMIN_TELEGRAM_ID") or os.getenv("ID_TELEGRAM_QUAN_TRI")
                bot = tg_app.bot
                if admin_id:
                    try:
                        await bot.send_message(
                            chat_id=int(admin_id),
                            text=msg,
                            parse_mode="HTML",
                            reply_markup=keyboard
                        )
                    except Exception as e_adm:
                        print(f"⚠️ Gửi thông báo đơn mới tới Admin cá nhân lỗi:", e_adm)

        return reply, image_to_send
    except Exception as e:
        print(f"Lỗi Omnichannel ({platform}):", e)
        # Try to get lang from user text or existing data
        data = memory_store.get(f"{session_id}_data")
        u_text = str(user_text or "").lower()
        if re.search(r'[а-яё]', u_text):
            lang = "ru"
        elif any(v in u_text for v in ["chào", "giá", "vé", "lào", "visa", "bạn ơi"]):
            lang = "vi"
        else:
            lang = get_lang_code(getattr(data, "quoc_tich", "")) if data else "en"
        return (
            get_msg("system_busy", lang),
            None,
        )


# === ENDPOINTS ===
# === ENDPOINTS ===

@app.post("/api/verify_code")
async def verify_code(request: Request):
    ip_key = f"verify_code:{_client_ip(request)}"
    if _is_rate_limited(ip_key):
        raise HTTPException(status_code=429, detail="Quá nhiều lần thử sai. Vui lòng thử lại sau 5 phút.")
    expected = os.getenv("ADMIN_ACCESS_PASSWORD", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="Admin authentication is not configured.")
    body = await request.json()
    code = str(body.get("code", "") or "").strip()
    if hmac.compare_digest(code, expected):
        _clear_rate_hits(ip_key)
        return {"success": True}
    _record_rate_hit(ip_key)
    return {"success": False, "message": "Mã truy cập không chính xác!"}


@app.post("/api/public/track-visit")
async def public_track_visit(request: Request):
    """Nhận telemetry truy cập web (/ và /visa/) để tổng hợp biểu đồ nguồn & thiết bị."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        from pnl_suite.ga4_traffic_engine import record_visit
        res = record_visit(
            site=str(body.get("site") or ""),
            host=str(body.get("host") or ""),
            path=str(body.get("path") or ""),
            referrer=str(body.get("referrer") or ""),
            utm_source=str(body.get("utm_source") or ""),
            utm_medium=str(body.get("utm_medium") or ""),
            user_agent=request.headers.get("user-agent", ""),
            device_hint=str(body.get("device") or ""),
            lang=str(body.get("lang") or ""),
        )
        return res
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/public/visa-lead")
async def public_visa_lead(payload: PublicVisaLeadRequest, request: Request):
    """Nhận lead đặt dịch vụ từ babysittervietnam.com/visa/, lưu Consent Audit Trail & ghi vào Lark Base."""
    client_ip = _client_ip(request)
    ip_key = f"visa_lead:{client_ip}"
    if _is_rate_limited(ip_key, max_hits=_PUBLIC_LEAD_MAX, window_sec=_PUBLIC_LEAD_WINDOW_SEC):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again shortly.")
    _record_rate_hit(ip_key)

    if not (payload.consent_data_processing and payload.consent_service_contract):
        raise HTTPException(
            status_code=400,
            detail="Both personal data processing consent and electronic service contract acceptance are required.",
        )

    route_label = payload.service_type
    if payload.route_or_speed:
        route_label = f"{payload.service_type} — {payload.route_or_speed}"

    audit = customer_memory.record_consent_audit(
        order_id="",
        full_name=payload.full_name.strip(),
        contact=payload.contact.strip(),
        service_type=payload.service_type.strip(),
        route_or_speed=payload.route_or_speed.strip(),
        nationality=payload.nationality.strip(),
        travel_date=payload.travel_date.strip(),
        estimated_price_vnd=payload.estimated_price_vnd,
        language=payload.language.strip().lower(),
        consent_data_processing=payload.consent_data_processing,
        consent_service_contract=payload.consent_service_contract,
        consent_version=payload.consent_version.strip() or "v1.0-2026-12",
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    notes_parts = [
        f"Channel: {payload.channel}",
        f"Adults: {payload.adults}",
        f"Kids<9: {payload.children_under_9}",
        f"Lang: {payload.language}",
        f"Consent: {audit['consent_id']}",
        f"Ver: {audit['consent_version']}",
        f"At: {audit['accepted_at_vn']}",
        f"IP: {client_ip}",
        f"SHA256: {audit['sha256_digest'][:16]}",
    ]
    if payload.estimated_price_usd is not None:
        notes_parts.append(f"Est USD: ${payload.estimated_price_usd:.0f}")
    if payload.notes:
        notes_parts.append(payload.notes)

    order_obj = SimpleNamespace(
        ho_ten=payload.full_name.strip(),
        nam_sinh="",
        quoc_tich=payload.nationality.strip(),
        loai_visa=route_label,
        ngay_khoi_hanh=payload.travel_date.strip(),
        diem_don="",
        ghe_chon="",
        so_dien_thoai=payload.contact.strip(),
        ngon_ngu=payload.language.strip().lower(),
        gia_vnd=payload.estimated_price_vnd,
        ghi_chu=" | ".join(notes_parts),
    )

    result = await create_order(
        order_obj,
        channel=f"Web /visa/ ({payload.language})",
        agent="Direct",
        table_id="tblSj1LvcRzyUn0d",
    )
    order_id = result.get("order_id") or ""
    if order_id:
        customer_memory.update_consent_order_id(audit["consent_id"], order_id)

    if result.get("ok"):
        if not (os.getenv("UNIT_TEST_MODE") == "1" or "unittest" in sys.modules or "pytest" in sys.modules):
            try:
                admin_id = os.getenv("ADMIN_TELEGRAM_ID") or os.getenv("ID_TELEGRAM_QUAN_TRI")
                if admin_id and tg_app and getattr(tg_app, "bot", None):
                    import html as _html
                    price_disp = result.get("price") or payload.estimated_price_vnd or 0
                    web_notif = (
                        "🎉 <b>NỔ ĐƠN TỪ WEB /visa/!</b> 💸\n\n"
                        f"📦 <b>Mã đơn:</b> <code>[{_html.escape(order_id)}]</code>\n"
                        f"👤 <b>Khách:</b> {_html.escape(payload.full_name.strip())}\n"
                        f"📞 <b>Liên hệ:</b> {_html.escape(payload.contact.strip())} ({_html.escape(payload.channel)})\n"
                        f"🚌 <b>Dịch vụ:</b> {_html.escape(route_label)} — {_html.escape(payload.travel_date.strip() or 'Chưa chọn ngày')}\n"
                        f"💰 <b>Tổng ước tính:</b> <b>{int(price_disp):,} VND</b>\n"
                        f"📋 <b>Đã đưa thông tin cơ bản vào bảng KHÁCH NGOÀI SỔ</b>"
                    )
                    await tg_app.bot.send_message(
                        chat_id=int(admin_id),
                        text=web_notif,
                        parse_mode="HTML",
                    )
            except Exception as e_adm:
                print("⚠️ Gửi thông báo nổ đơn Web /visa/ tới Admin lỗi:", e_adm)
        return {
            "ok": True,
            "order_id": order_id,
            "price_vnd": result.get("price"),
            "consent_id": audit["consent_id"],
            "consent_version": audit["consent_version"],
            "accepted_at_vn": audit["accepted_at_vn"],
            "consent_sha256": audit["sha256_digest"],
        }
    err_msg = result.get("error") or "Could not save order to Lark Base right now."
    try:
        customer_memory.enqueue_lark_outbox(
            "/api/public/visa-lead",
            {
                "ho_ten": order_obj.ho_ten,
                "nam_sinh": order_obj.nam_sinh,
                "quoc_tich": order_obj.quoc_tich,
                "loai_visa": order_obj.loai_visa,
                "ngay_khoi_hanh": order_obj.ngay_khoi_hanh,
                "diem_don": order_obj.diem_don,
                "ghe_chon": order_obj.ghe_chon,
                "so_dien_thoai": order_obj.so_dien_thoai,
                "ngon_ngu": order_obj.ngon_ngu,
                "gia_vnd": order_obj.gia_vnd,
                "ghi_chu": order_obj.ghi_chu,
                "channel": f"Web /visa/ ({payload.language})",
            },
            last_error=err_msg,
        )
    except Exception as e_ob:
        print("⚠️ Enqueue lark_outbox (/visa-lead) lỗi:", e_ob)
    return {
        "ok": False,
        "order_id": order_id,
        "consent_id": audit["consent_id"],
        "consent_version": audit["consent_version"],
        "accepted_at_vn": audit["accepted_at_vn"],
        "consent_sha256": audit["sha256_digest"],
        "error": err_msg,
    }


@app.post("/api/public/babysitter-lead")
async def public_babysitter_lead(request: Request):
    """Nhận booking từ babysittervietnam.com (chạy song song với GAS dự phòng), ghi vào Lark Base & báo Admin."""
    client_ip = _client_ip(request)
    ip_key = f"bsv_lead:{client_ip}"
    if _is_rate_limited(ip_key, max_hits=_PUBLIC_LEAD_MAX, window_sec=_PUBLIC_LEAD_WINDOW_SEC):
        raise HTTPException(status_code=429, detail="Too many requests. Please try again shortly.")
    _record_rate_hit(ip_key)

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid payload")

    # Honeypot chống bot spam
    if str(payload.get("website") or "").strip():
        return {"ok": True, "ignored": True}

    req_id = str(payload.get("requestId") or "").strip()[:40]
    lang = str(payload.get("lang") or "en").strip().lower()[:10]
    parent_name = str(payload.get("parentName") or "").strip()[:120] or "Babysitter Guest"
    hotel = str(payload.get("hotel") or "").strip()[:200]
    start_time = str(payload.get("startTime") or "09:00").strip()[:20]
    want_visa_perk = bool(payload.get("wantVisaPerk"))
    notes = str(payload.get("notes") or "").strip()[:1000]
    quote = payload.get("quote") if isinstance(payload.get("quote"), dict) else {}

    tier = str(quote.get("tier") or "std").upper()
    zone = str(quote.get("zone") or "city")
    days = quote.get("days") or 1
    total_usd = float(quote.get("totalUsd") or 0)
    deposit_usd = float(quote.get("depositUsd") or 0)
    est_vnd = int(round(total_usd * 26500)) if total_usd > 0 else 0
    loc_names = ", ".join(str(x) for x in (quote.get("locNames") or [])[:5])
    dates_list = [str(x) for x in (quote.get("sortedDates") or [])[:10]]
    first_date = dates_list[0] if dates_list else ""

    route_label = f"Babysitter {tier} ({zone}, {days}d)"
    note_parts = [
        f"BSV Ref: {req_id}" if req_id else "BSV Web",
        f"Hotel: {hotel}" if hotel else "",
        f"Time: {start_time}",
        f"Locations: {loc_names}" if loc_names else "",
        f"Dates: {','.join(dates_list)}" if dates_list else "",
        f"Total USD: ${total_usd:.2f} (Deposit: ${deposit_usd:.2f})" if total_usd else "",
        "VisaPerk: YES" if want_visa_perk else "",
        f"Notes: {notes}" if notes else "",
    ]
    order_obj = SimpleNamespace(
        ho_ten=parent_name,
        nam_sinh="",
        quoc_tich=lang.upper(),
        loai_visa=route_label,
        ngay_khoi_hanh=first_date,
        diem_don=hotel or loc_names,
        ghe_chon="",
        so_dien_thoai="",
        ngon_ngu=lang,
        gia_vnd=est_vnd,
        ghi_chu=" | ".join(p for p in note_parts if p),
    )

    result = await create_order(
        order_obj,
        channel=f"Web Babysitter ({lang})",
        agent="Direct",
        table_id="tblSj1LvcRzyUn0d",
    )
    order_id = result.get("order_id") or ""

    if result.get("ok"):
        if not (os.getenv("UNIT_TEST_MODE") == "1" or "unittest" in sys.modules or "pytest" in sys.modules):
            try:
                bsv_chat_id = (os.getenv("BABYSITTER_TELEGRAM_CHAT_ID") or "-1003829668562").strip()
                bsv_thread_raw = (os.getenv("BABYSITTER_TELEGRAM_THREAD_ID") or "6").strip()
                bsv_thread_id = int(bsv_thread_raw) if bsv_thread_raw.isdigit() else None
                if bsv_chat_id and tg_app and getattr(tg_app, "bot", None):
                    import html as _html
                    bsv_notif = (
                        "🍼 <b>NỔ ĐƠN BABYSITTER TỪ WEB!</b> 💸\n\n"
                        f"📦 <b>Mã đơn:</b> <code>[{_html.escape(order_id)}]</code> (Ticket: <code>{_html.escape(req_id or 'N/A')}</code>)\n"
                        f"👤 <b>Phụ huynh:</b> {_html.escape(parent_name)} ({_html.escape(lang.upper())})\n"
                        f"🏨 <b>Khách sạn / Khu vực:</b> {_html.escape(hotel or loc_names or 'Chưa ghi')}\n"
                        f"📅 <b>Ngày & Giờ:</b> {_html.escape(', '.join(dates_list[:3]) or 'Chưa rõ')} · {_html.escape(start_time)}\n"
                        f"💰 <b>Báo giá:</b> <b>${total_usd:.2f}</b> (~{est_vnd:,} VND) · Cọc: ${deposit_usd:.2f}\n"
                        f"📋 <b>Đã đưa thông tin cơ bản vào bảng KHÁCH NGOÀI SỔ</b>"
                    )
                    send_kwargs = {
                        "chat_id": int(bsv_chat_id),
                        "text": bsv_notif,
                        "parse_mode": "HTML",
                    }
                    if bsv_thread_id:
                        send_kwargs["message_thread_id"] = bsv_thread_id
                    await tg_app.bot.send_message(**send_kwargs)
            except Exception as e_bsv:
                print("⚠️ Gửi thông báo nổ đơn Babysitter tới topic Booking lỗi:", e_bsv)
        return {"ok": True, "order_id": order_id, "request_id": req_id}

    err_msg = result.get("error") or "Failed to log Babysitter lead"
    try:
        customer_memory.enqueue_lark_outbox(
            "/api/public/babysitter-lead",
            {
                "ho_ten": order_obj.ho_ten,
                "nam_sinh": order_obj.nam_sinh,
                "quoc_tich": order_obj.quoc_tich,
                "loai_visa": order_obj.loai_visa,
                "ngay_khoi_hanh": order_obj.ngay_khoi_hanh,
                "diem_don": order_obj.diem_don,
                "ghe_chon": order_obj.ghe_chon,
                "so_dien_thoai": order_obj.so_dien_thoai,
                "ngon_ngu": order_obj.ngon_ngu,
                "gia_vnd": order_obj.gia_vnd,
                "ghi_chu": order_obj.ghi_chu,
                "channel": f"Web Babysitter ({lang})",
            },
            last_error=err_msg,
        )
    except Exception as e_ob:
        print("⚠️ Enqueue lark_outbox (/babysitter-lead) lỗi:", e_ob)
    return {"ok": False, "order_id": order_id, "error": err_msg}


@app.post("/admin/contracts/generate", dependencies=[Depends(verify_admin_access)])
async def admin_generate_contract(payload: AdminContractGenerateRequest):
    """Xuất Hợp đồng dịch vụ PDF 7 trang song ngữ kèm Chứng nhận Xác nhận Điện tử (nếu có Consent Audit)."""
    from pathlib import Path
    from datetime import timezone
    import sys as _sys

    scripts_dir = str(Path(__file__).resolve().parent / "scripts" / "contracts")
    if scripts_dir not in _sys.path:
        _sys.path.insert(0, scripts_dir)
    from generate_contracts import build_contract_pdf

    consent_audit = customer_memory.get_consent_audit(
        order_id=payload.order_id.strip(),
        consent_id=payload.consent_id.strip(),
    )

    vn_now = datetime.now(timezone(timedelta(hours=7)))
    raw_no = payload.contract_no.strip() or payload.order_id.strip() or vn_now.strftime("%y%m%d%H%M")
    safe_no = re.sub(r"[^A-Za-z0-9_-]+", "", raw_no)[:32] or vn_now.strftime("%y%m%d%H%M")
    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", payload.customer_name.strip().upper()).strip("_")[:48] or "CUSTOMER"

    out_dir = Path(__file__).resolve().parent / "output_contracts"
    out_dir.mkdir(parents=True, exist_ok=True)
    filename = f"HopDong_{safe_no}_{safe_name}.pdf"
    pdf_path = str(out_dir / filename)

    combined_fee = max(0, int(payload.total_amount) - int(payload.state_fee))
    pure_fee = int(payload.service_fee) if payload.service_fee is not None else max(0, combined_fee - int(payload.transport_fee))

    contract_data = {
        "contract_no": safe_no,
        "date_vi": f"ngày {vn_now.day:02d} tháng {vn_now.month:02d} năm {vn_now.year}",
        "date_en": vn_now.strftime("%B %d, %Y"),
        "customer_name": payload.customer_name.strip().upper(),
        "passport_no": payload.passport_no.strip().upper(),
        "date_of_issue": payload.date_of_issue.strip(),
        "nationality": payload.nationality.strip(),
        "email": payload.email.strip() or "................................................",
        "total_amount": int(payload.total_amount),
        "state_fee": int(payload.state_fee),
        "transport_fee": int(payload.transport_fee),
        "service_fee": pure_fee,
        "consent_audit": consent_audit,
    }

    await asyncio.to_thread(build_contract_pdf, pdf_path, contract_data)
    return {
        "ok": True,
        "contract_no": safe_no,
        "filename": filename,
        "pdf_path": pdf_path,
        "has_electronic_consent": bool(consent_audit),
        "consent_id": consent_audit["consent_id"] if consent_audit else None,
        "consent_sha256": consent_audit["sha256_digest"] if consent_audit else None,
    }


@app.post("/chat")  # Website Chatbox
async def web_chat(request: Request):
    data = await request.json()
    user_id = data.get("user_id", "web_user")
    agent = data.get("agent", "Direct")
    messages = data.get("messages", [])
    user_text = messages[-1].get("content", "") if messages else ""
    session_id = f"web_{user_id}"

    reply, img = await process_omnichannel_logic(
        user_id, "Website", user_text, f"web_{user_id}", agent=agent
    )

    # Kiểm tra seat map đến từ nhà xe (được ghi vào memory khi Bus Topic nhận ảnh)
    pending_map = memory_store.pop(f"{session_id}_pending_seat_map", None)
    if pending_map and not img:
        img = pending_map

    if reply is None:
        reply = "Cảm ơn bạn đã nhắn tin. Nhân viên tư vấn đang kiểm tra thông tin và sẽ phản hồi trực tiếp cho bạn ngay ạ! 🧑‍💻"
        if session_id in memory_store:
            memory_store[session_id].append({"role": "assistant", "content": reply})
            log_message(user_id, "Website", "Bot", reply)
    elif img:
        if session_id in memory_store and memory_store[session_id]:
            if memory_store[session_id][-1]["role"] == "assistant":
                memory_store[session_id][-1]["content"] += f"\n\n![Sơ đồ ghế]({img})"
    return {"reply": reply, "image": img}


@app.get("/chat/{user_id}/history")
async def get_web_chat_history(user_id: str, authorization: str = Header(None)):
    if not _WEB_WIDGET_ID_RE.match(user_id):
        verify_admin_access(authorization)
    session_id = f"web_{user_id}"
    history = memory_store.get(session_id, [])
    is_complete = memory_store.get(f"{session_id}_completed", False)
    return {
        "success": True,
        "history": history,
        "is_complete": is_complete
    }


@app.get("/zalo/login")
async def zalo_login_redirect():
    """Tự động chuyển hướng đến link cấp quyền Zalo OA"""
    app_id = os.getenv("ZALO_APP_ID", "4566290251866781404")
    render_url = os.getenv("RENDER_EXTERNAL_URL", "https://chatbot-easytrip.onrender.com").rstrip("/")
    redirect_uri = f"{render_url}/zalo/callback"
    import urllib.parse
    encoded_redirect = urllib.parse.quote(redirect_uri, safe="")
    auth_url = f"https://oauth.zaloapp.com/v4/oa/permission?app_id={app_id}&redirect_uri={encoded_redirect}"
    return RedirectResponse(auth_url)


@app.get("/zalo/callback")
async def zalo_oauth_callback(request: Request):
    """Tiếp nhận OAuth callback từ Zalo khi cấp quyền OA"""
    code = request.query_params.get("code") or request.query_params.get("oa_code")
    oa_id = request.query_params.get("oa_id")
    error = request.query_params.get("error")
    error_desc = request.query_params.get("error_description")
    
    if error:
        return HTMLResponse(content=f"""
        <html><body style="font-family: Arial; text-align: center; padding: 50px; background: #0f172a; color: white;">
            <h1 style="color: #ef4444;">❌ Xác thực Zalo OA Thất Bại</h1>
            <p>Lỗi: {error} - {error_desc}</p>
        </body></html>
        """, status_code=400)
        
    if not code:
        return HTMLResponse(content="""
        <html><body style="font-family: Arial; text-align: center; padding: 50px; background: #0f172a; color: white;">
            <h1 style="color: #f59e0b;">⚠️ Thiếu mã Authorization Code</h1>
            <p>Không tìm thấy tham số code trong URL callback.</p>
        </body></html>
        """, status_code=400)
        
    app_id = os.getenv("ZALO_APP_ID")
    secret_key = os.getenv("ZALO_APP_SECRET")
    
    url = "https://oauth.zaloapp.com/v4/oa/access_token"
    headers = {
        "secret_key": secret_key,
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "app_id": app_id,
        "grant_type": "authorization_code",
        "code": code
    }
    
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            resp = await client.post(url, headers=headers, data=data)
            res_data = resp.json()
            if "access_token" in res_data and "refresh_token" in res_data:
                global _zalo_access_token, _zalo_token_expiry
                _zalo_access_token = res_data["access_token"]
                expires_in = int(res_data.get("expires_in", 90000))
                _zalo_token_expiry = time.time() + expires_in - 300
                new_refresh = res_data["refresh_token"]
                
                os.environ["ZALO_REFRESH_TOKEN"] = new_refresh
                update_env_file("ZALO_REFRESH_TOKEN", new_refresh)
                
                # Báo Telegram Admin
                try:
                    await send_to_admin_group(None, f"🎉 **XÁC THỰC ZALO OA THÀNH CÔNG!**\nĐã nạp và kích hoạt Access Token & Refresh Token mới cho OA (ID: {oa_id or 'Easy Trip'}).")
                except:
                    pass
                    
                return HTMLResponse(content="""
                <html>
                <head>
                    <title>Zalo OA Connected</title>
                    <meta charset="utf-8">
                    <style>
                        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #060913; color: white; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
                        .card { background: rgba(30, 41, 59, 0.7); border: 1px solid rgba(255,255,255,0.1); padding: 40px 50px; border-radius: 20px; text-align: center; box-shadow: 0 20px 40px rgba(0,0,0,0.5); backdrop-filter: blur(10px); max-width: 500px; }
                        .icon { font-size: 60px; margin-bottom: 20px; }
                        h1 { color: #10b981; margin: 0 0 10px 0; font-size: 24px; }
                        p { color: #94a3b8; font-size: 16px; line-height: 1.6; margin-bottom: 25px; }
                        .btn { display: inline-block; background: #2563eb; color: white; text-decoration: none; padding: 12px 28px; border-radius: 12px; font-weight: 600; transition: 0.2s; }
                        .btn:hover { background: #1d4ed8; }
                    </style>
                </head>
                <body>
                    <div class="card">
                        <div class="icon">🎉</div>
                        <h1>XÁC THỰC ZALO OA THÀNH CÔNG!</h1>
                        <p>Hệ thống AI Chatbot đã tự động nạp Token mới và kết nối hoàn tất với Zalo OA của <b>Easy Trip & Visa</b>. Bạn có thể đóng tab này và bắt đầu nhận tin nhắn từ khách hàng.</p>
                        <a href="/copilot/index.html" class="btn">Mở Co-Pilot Studio</a>
                    </div>
                </body>
                </html>
                """)
            else:
                return HTMLResponse(content=f"""
                <html><body style="font-family: Arial; text-align: center; padding: 50px; background: #0f172a; color: white;">
                    <h1 style="color: #ef4444;">❌ Lỗi Đổi Token Zalo</h1>
                    <p>{res_data}</p>
                </body></html>
                """, status_code=400)
        except Exception as e:
            return HTMLResponse(content=f"""
            <html><body style="font-family: Arial; text-align: center; padding: 50px; background: #0f172a; color: white;">
                <h1 style="color: #ef4444;">❌ Lỗi Kết Nối Máy Chủ Zalo</h1>
                <p>{str(e)}</p>
            </body></html>
            """, status_code=500)


@app.post("/zalo/webhook")
async def zalo_webhook(request: Request, background_tasks: BackgroundTasks):
    try:
        raw_body = await request.body()
        mac_header = request.headers.get("X-ZEvent-Signature") or request.headers.get("mac") or ""
        if not _verify_zalo_mac(raw_body, mac_header):
            print("⛔ Rejected Zalo webhook: invalid MAC signature.")
            return Response(status_code=403)
        data = json.loads(raw_body.decode("utf-8"))
        event_name = data.get("event_name", "")
        if event_name.startswith("user_send_"):
            u_id = data.get("sender", {}).get("id")
            msg_obj = data.get("message", {})
            text = msg_obj.get("text", "")
            if not text:
                if event_name == "user_send_image":
                    text = "[Khách gửi hình ảnh]"
                elif event_name == "user_send_sticker":
                    text = "[Khách gửi sticker]"
                elif event_name == "user_send_file":
                    text = "[Khách gửi tệp đính kèm]"
                else:
                    text = f"[{event_name}]"
            background_tasks.add_task(handle_zalo_flow, u_id, text)
        elif event_name.startswith("oa_send_"):
            # Nhân viên trả lời thủ công trên Zalo OA -> ghi log chiều 'staff' để đối soát & đo SLA < 5 phút
            u_id = data.get("recipient", {}).get("id")
            msg_obj = data.get("message", {})
            text = msg_obj.get("text", "")
            if not text:
                if event_name == "oa_send_image":
                    text = "[Nhân viên gửi hình ảnh]"
                elif event_name == "oa_send_file":
                    text = "[Nhân viên gửi tệp đính kèm]"
                elif event_name == "oa_send_sticker":
                    text = "[Nhân viên gửi sticker]"
                else:
                    text = f"[{event_name}]"
            if u_id:
                background_tasks.add_task(record_omnichannel_staff_reply, "Zalo", str(u_id), text, f"zalo_{u_id}")
    except Exception as e:
        print(f"❌ Zalo Webhook Error: {e}")
    return Response(status_code=200)


async def handle_zalo_flow(u_id, text):
    session_id = f"zalo_{u_id}"
    lock = get_session_lock(session_id)
    async with lock:
        cust_name = memory_store.get(f"{session_id}_name")
        if not cust_name or cust_name.startswith("Khách "):
            real_zalo_name = await get_zalo_user_profile(u_id)
            if real_zalo_name:
                cust_name = real_zalo_name
                memory_store[f"{session_id}_name"] = cust_name

        reply, img = await process_omnichannel_logic(u_id, "Zalo", text, session_id, customer_name=cust_name)
        if reply:
            ok, err_msg = await send_zalo_message(u_id, reply)
            if img and ok:
                await send_zalo_image(u_id, img)
            
            # Gửi thông báo cho Admin kèm trạng thái gửi thực tế
            await notify_admin_incoming_message(
                platform="Zalo",
                user_id=str(u_id),
                user_text=text,
                session_id=session_id,
                user_name=memory_store.get(f"{session_id}_name"),
                bot_reply=reply,
                mode=memory_store.get(f"{session_id}_mode"),
                extra_info={"send_error": err_msg} if not ok else None
            )


async def handle_fb_flow(u_id, text, page_id: str = None):
    # Xác định Fanpage chi tiết
    if str(page_id) == "1244422022092408":
        fb_platform = "Facebook (Fanpage Tích Xanh)"
    elif str(page_id) == "944798045391211":
        fb_platform = "Facebook (Fanpage Phụ)"
    elif page_id:
        fb_platform = f"Facebook (Page {page_id})"
    else:
        fb_platform = "Facebook"

    session_id = f"fb_{u_id}"
    lock = get_session_lock(session_id)
    async with lock:
        if page_id:
            memory_store[f"{session_id}_fb_page_id"] = str(page_id)
        # Lấy tên khách từ Graph API nếu chưa có
        cust_name = memory_store.get(f"{session_id}_name")
        if not cust_name or cust_name.startswith("Khách "):
            real_fb_name = await get_facebook_user_profile(u_id, page_id=page_id)
            if real_fb_name:
                cust_name = real_fb_name
                memory_store[f"{session_id}_name"] = cust_name

        enable_meta = os.getenv("ENABLE_META_BOT", "true").lower() in ["true", "1", "yes"]
        if not enable_meta:
            # Nếu bot Meta bị tắt, đặt phiên sang chế độ thủ công để lưu tin nhắn vào Studio nhưng không tự động gửi trả lời
            memory_store[f"{session_id}_mode"] = "manual"
            print(f"⏸️ [{fb_platform}] Chatbot AI đang tạm dừng (Chế độ thủ công). Tin nhắn từ {cust_name or u_id}: {text[:60]}")
        else:
            print(f"📨 [{fb_platform}] Tin nhắn từ {cust_name or u_id}: {text[:60]}")

        reply, img = await process_omnichannel_logic(u_id, fb_platform, text, session_id, customer_name=cust_name)
        if reply:
            ok, err_msg = await send_facebook_message(u_id, reply, page_id=page_id)
            if img and ok:
                local_f = None
                if "qr_code" in img:
                    local_f = "static/qr_code.jpg" if os.path.exists("static/qr_code.jpg") else "qr_code.jpg"
                elif "/static/" in img:
                    extracted_path = img.split("/static/")[-1].split("?")[0]
                    cand = f"static/{extracted_path}"
                    if os.path.exists(cand):
                        local_f = cand
                await send_facebook_image(u_id, img, page_id=page_id, local_file_path=local_f)
            
            # Gửi thông báo cho Admin kèm trạng thái gửi thực tế
            await notify_admin_incoming_message(
                platform=fb_platform,
                user_id=str(u_id),
                user_text=text,
                session_id=session_id,
                user_name=memory_store.get(f"{session_id}_name"),
                bot_reply=reply,
                mode=memory_store.get(f"{session_id}_mode"),
                extra_info={"send_error": err_msg, "page_id": page_id} if not ok else {"page_id": page_id}
            )


async def handle_ig_flow(u_id, text):
    session_id = f"ig_{u_id}"
    lock = get_session_lock(session_id)
    async with lock:
        reply, img = await process_omnichannel_logic(u_id, "Instagram", text, session_id)
        if reply:
            ok, err_msg = await send_facebook_message(u_id, reply)
            if img and ok:
                await send_facebook_image(u_id, img)
            
            # Gửi thông báo cho Admin kèm trạng thái gửi thực tế
            await notify_admin_incoming_message(
                platform="Instagram",
                user_id=str(u_id),
                user_text=text,
                session_id=session_id,
                user_name=memory_store.get(f"{session_id}_name"),
                bot_reply=reply,
                mode=memory_store.get(f"{session_id}_mode"),
                extra_info={"send_error": err_msg} if not ok else None
            )


# === ADMIN PAYMENT CONFIRMATION (Telegram callback) ===
@app.post("/admin/order/{record_id}/paid", dependencies=[Depends(verify_admin_access)])
async def admin_confirm_paid(record_id: str, request: Request):
    """HTTP fallback nếu cần confirm qua API thay vì Telegram button"""
    body = await request.json()
    note = body.get("note", "")
    ok = await update_order_status(record_id, "PAID", note)
    if ok:
        try:
            customer_memory.confirm_trip_paid(record_id)
        except Exception as e_tp:
            print("⚠️ Lỗi confirm_trip_paid:", e_tp)
    return {"success": ok}


@app.get("/admin/orders", dependencies=[Depends(verify_admin_access)])
async def list_orders(status: str | None = None):
    """Xem toàn bộ đơn hàng, có thể lọc: ?status=PENDING"""
    orders = await get_all_orders(status_filter=status)
    return {"orders": orders, "total": len(orders)}


@app.get("/facebook/webhook")
async def verify_facebook_webhook(request: Request):
    expected_token = os.getenv("FB_VERIFY_TOKEN", "").strip()
    if expected_token and request.query_params.get("hub.mode") == "subscribe" and hmac.compare_digest(
        request.query_params.get("hub.verify_token", ""), expected_token
    ):
        return Response(content=request.query_params.get("hub.challenge"), status_code=200)
    return Response(status_code=403)


@app.post("/facebook/webhook")
async def facebook_webhook(request: Request, background_tasks: BackgroundTasks):
    try:
        raw_body = await request.body()
        sig = request.headers.get("X-Hub-Signature-256", "")
        if not _verify_meta_hmac(raw_body, sig):
            print("⛔ Rejected Meta webhook: invalid X-Hub-Signature-256.")
            return Response(status_code=403)
        data = json.loads(raw_body.decode("utf-8"))
        obj = data.get("object")
        if obj in ("page", "instagram"):
            for entry in data.get("entry", []):
                page_id = entry.get("id")  # ID của Page nhận tin nhắn
                for event in entry.get("messaging", []):
                    if "message" in event:
                        if event["message"].get("is_echo"):
                            # Nhân viên trả lời thủ công từ Meta Business Suite / Page Inbox -> ghi log chiều 'staff'
                            cust_uid = event.get("recipient", {}).get("id")
                            echo_text = event["message"].get("text")
                            if not echo_text:
                                attachments = event["message"].get("attachments", [])
                                att_type = attachments[0].get("type", "tệp") if attachments else "tệp/hình ảnh"
                                echo_text = f"[Nhân viên gửi {att_type}]"
                            if cust_uid:
                                plat_name = "Instagram" if obj == "instagram" else "Facebook"
                                background_tasks.add_task(
                                    record_omnichannel_staff_reply,
                                    plat_name,
                                    str(cust_uid),
                                    echo_text,
                                    f"fb_{cust_uid}",
                                )
                            continue
                        u_id = event["sender"]["id"]
                        text = event["message"].get("text")
                        if not text:
                            attachments = event["message"].get("attachments", [])
                            if attachments:
                                att_type = attachments[0].get("type", "tệp")
                                text = f"[Khách gửi {att_type}]"
                            else:
                                text = "[Khách gửi tệp/hình ảnh]"
                        background_tasks.add_task(handle_fb_flow, u_id, text, page_id)
    except Exception as e:
        print(f"❌ Facebook/Instagram Webhook Error: {e}")
    return Response(status_code=200)


@app.get("/instagram/webhook")
async def verify_instagram_webhook(request: Request):
    expected_token = os.getenv("FB_VERIFY_TOKEN", "").strip()
    if expected_token and request.query_params.get("hub.mode") == "subscribe" and hmac.compare_digest(
        request.query_params.get("hub.verify_token", ""), expected_token
    ):
        return Response(content=request.query_params.get("hub.challenge"), status_code=200)
    return Response(status_code=403)


@app.post("/instagram/webhook")
async def instagram_webhook(request: Request, background_tasks: BackgroundTasks):
    return await facebook_webhook(request, background_tasks)


async def handle_whatsapp_flow(wa_id: str, text: str, contact_name: Optional[str] = None, phone_number_id: Optional[str] = None):
    session_id = f"whatsapp_{wa_id}"
    lock = get_session_lock(session_id)
    async with lock:
        # Lấy tên khách từ profile WhatsApp
        cust_name = memory_store.get(f"{session_id}_name")
        if not cust_name or cust_name.startswith("Khách "):
            if contact_name:
                cust_name = contact_name
                memory_store[f"{session_id}_name"] = cust_name

        # Lưu phone_number_id vào session để khi trả lời thủ công hoặc duyệt nháp sẽ gọi đúng phone_number_id
        if phone_number_id:
            memory_store[f"{session_id}_phone_number_id"] = phone_number_id

        # WhatsApp ID chính là số điện thoại quốc tế (ví dụ: 84868462071)
        clean_digits = re.sub(r"[^\d]", "", str(wa_id))
        phone_formatted = f"+{clean_digits}" if clean_digits else None

        # Tự động cập nhật / tạo hồ sơ khách hàng vào SQLite
        try:
            customer_memory.get_or_create_customer(
                platform="whatsapp",
                user_id=str(wa_id),
                full_name=cust_name,
                phone_number=phone_formatted
            )
        except Exception as e_cust:
            print(f"⚠️ Lưu customer memory cho WhatsApp thất bại: {e_cust}")

        enable_meta = os.getenv("ENABLE_META_BOT", "true").lower() in ["true", "1", "yes"]
        if not enable_meta:
            memory_store[f"{session_id}_mode"] = "manual"
            print(f"⏸️ [WhatsApp] Chatbot AI đang tạm dừng (Chế độ thủ công). Tin nhắn từ {cust_name or wa_id}: {text[:60]}")
        else:
            print(f"📨 [WhatsApp] Tin nhắn từ {cust_name or wa_id} ({phone_formatted}): {text[:60]}")

        reply, img = await process_omnichannel_logic(wa_id, "WhatsApp", text, session_id, customer_name=cust_name)
        if reply:
            ok, err_msg = await send_whatsapp_message(wa_id, reply, phone_number_id=phone_number_id)
            if img and ok:
                await send_whatsapp_image(wa_id, img, phone_number_id=phone_number_id)

            # Gửi thông báo cho Admin kèm trạng thái gửi thực tế
            await notify_admin_incoming_message(
                platform="WhatsApp",
                user_id=str(wa_id),
                user_text=text,
                session_id=session_id,
                user_name=memory_store.get(f"{session_id}_name"),
                bot_reply=reply,
                mode=memory_store.get(f"{session_id}_mode"),
                extra_info={"send_error": err_msg} if not ok else None
            )


@app.get("/whatsapp/webhook")
async def verify_whatsapp_webhook(request: Request):
    """Xác thực Webhook với Meta Developer Portal"""
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")
    expected_tokens = {
        (os.getenv("WHATSAPP_VERIFY_TOKEN") or "").strip(),
        (os.getenv("FB_VERIFY_TOKEN") or "").strip(),
    }
    expected_tokens.discard("")
    if mode == "subscribe" and token and any(hmac.compare_digest(token, t) for t in expected_tokens):
        print("✅ WhatsApp Webhook verified successfully.")
        return Response(content=challenge, status_code=200)
    print("⚠️ WhatsApp Webhook verification failed.")
    return Response(status_code=403)


@app.post("/whatsapp/webhook")
async def whatsapp_webhook(request: Request, background_tasks: BackgroundTasks):
    """Tiếp nhận tin nhắn mới từ khách hàng qua WhatsApp Cloud API"""
    try:
        raw_body = await request.body()
        sig = request.headers.get("X-Hub-Signature-256", "")
        if not _verify_meta_hmac(raw_body, sig):
            print("⛔ Rejected WhatsApp webhook: invalid X-Hub-Signature-256.")
            return Response(status_code=403)
        data = json.loads(raw_body.decode("utf-8"))
        if data.get("object") == "whatsapp_business_account":
            for entry in data.get("entry", []):
                for change in entry.get("changes", []):
                    value = change.get("value", {})
                    metadata = value.get("metadata", {})
                    phone_number_id = metadata.get("phone_number_id")

                    # Lấy danh bạ (contacts) có sẵn tên hiển thị profile WhatsApp
                    contacts = value.get("contacts", [])
                    contact_map = {}
                    for c in contacts:
                        c_wa_id = c.get("wa_id")
                        c_name = c.get("profile", {}).get("name")
                        if c_wa_id and c_name:
                            contact_map[c_wa_id] = c_name

                    for msg in value.get("messages", []):
                        sender_wa_id = msg.get("from")
                        msg_type = msg.get("type")
                        text = ""
                        if msg_type == "text":
                            text = msg.get("text", {}).get("body", "")
                        elif msg_type == "image":
                            caption = msg.get("image", {}).get("caption", "")
                            text = f"[Khách gửi hình ảnh WhatsApp]{(': ' + caption) if caption else ''}"
                        elif msg_type == "document":
                            caption = msg.get("document", {}).get("caption", "")
                            text = f"[Khách gửi tài liệu WhatsApp]{(': ' + caption) if caption else ''}"
                        elif msg_type in ["audio", "voice"]:
                            text = "[Khách gửi tin nhắn thoại WhatsApp]"
                        elif msg_type == "location":
                            loc = msg.get("location", {})
                            text = f"[Khách chia sẻ vị trí: Lat {loc.get('latitude')}, Long {loc.get('longitude')}]"
                        else:
                            text = f"[Khách gửi tin nhắn {msg_type}]"

                        contact_name = contact_map.get(sender_wa_id)
                        background_tasks.add_task(
                            handle_whatsapp_flow,
                            sender_wa_id,
                            text,
                            contact_name,
                            phone_number_id
                        )
    except Exception as e:
        print(f"❌ WhatsApp Webhook Error: {e}")
    return Response(status_code=200)


# === API CHO CO-PILOT CHAT STUDIO ===

def get_active_sessions():
    sessions = []
    seen_ids = set()

    # 1. Quét các session hiện có trong RAM memory_store
    for key in list(memory_store.keys()):
        if "_" in key and not any(key.endswith(suffix) for suffix in [
            "_data", "_completed", "_mode", "_draft", "_name", "_last_update", 
            "_draft_data", "_draft_phase", "_bus_notified", "_record_id", "_order",
            "_awaiting_old_booking", "_business_connection_id"
        ]):
            if isinstance(memory_store[key], list):
                session_id = key
                seen_ids.add(session_id)
                parts = session_id.split("_", 1)
                platform = parts[0].capitalize()
                user_id = parts[1]
                
                history = memory_store[session_id]
                last_msg = history[-1]["content"] if history else ""
                
                name = memory_store.get(f"{session_id}_name")
                if not name:
                    data = memory_store.get(f"{session_id}_data")
                    name = getattr(data, "ho_ten", None) if data else None
                if not name:
                    name = f"Khách {platform} ({user_id[:6]})"
                    
                sessions.append({
                    "session_id": session_id,
                    "platform": platform,
                    "user_id": user_id,
                    "mode": memory_store.get(f"{session_id}_mode", "auto"),
                    "last_message": last_msg,
                    "last_update": memory_store.get(f"{session_id}_last_update", ""),
                    "customer_name": name,
                    "pending_draft": memory_store.get(f"{session_id}_draft", "")
                })

    # 2. Quét thêm các session gần nhất từ SQLite database để không bỏ sót sau khi restart server
    try:
        db_sessions = customer_memory.get_recent_sessions_from_db(limit=50)
        for ds in db_sessions:
            sid = ds["session_id"]
            if sid not in seen_ids:
                seen_ids.add(sid)
                # Prime memory_store nếu chưa có
                if sid not in memory_store:
                    load_session_history(sid)
                if f"{sid}_name" not in memory_store and ds.get("customer_name"):
                    memory_store[f"{sid}_name"] = ds["customer_name"]
                if f"{sid}_last_update" not in memory_store and ds.get("last_update"):
                    memory_store[f"{sid}_last_update"] = ds["last_update"]

                sessions.append({
                    "session_id": sid,
                    "platform": ds["platform"],
                    "user_id": ds["user_id"],
                    "mode": memory_store.get(f"{sid}_mode", "auto"),
                    "last_message": ds["last_message"],
                    "last_update": ds["last_update"],
                    "customer_name": ds["customer_name"],
                    "pending_draft": memory_store.get(f"{sid}_draft", "")
                })
    except Exception as e:
        print("⚠️ Lỗi truy vấn db_sessions:", e)

    sessions.sort(key=lambda s: str(s.get("last_update") or ""), reverse=True)
    return sessions


async def save_teach_knowledge(question: str, answer: str):
    import json
    question = question.strip()
    answer = answer.strip()
    if not question or not answer:
        return False
    base_dir = os.path.dirname(__file__)
    kb_dir = os.path.join(base_dir, "data", "training_knowledge")
    os.makedirs(kb_dir, exist_ok=True)
    filepath = os.path.join(kb_dir, "manual_qa.json")
    if not os.path.exists(filepath) and os.path.exists(os.path.join(base_dir, "manual_qa.json")):
        filepath = os.path.join(base_dir, "manual_qa.json")
        
    data = []
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = []
    data.append({"question": question, "answer": answer})
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    # Rebuild RAG index
    try:
        import knowledge_rag
        knowledge_rag.rebuild()
    except Exception as e:
        print("Lỗi rebuild RAG:", e)
    return True


@app.get("/api/sessions", dependencies=[Depends(verify_admin_access)])
async def list_active_sessions():
    """Lấy danh sách các phiên chat thực tế đang hoạt động"""
    return get_active_sessions()


@app.post("/api/sessions/reload", dependencies=[Depends(verify_admin_access)])
async def reload_sessions_endpoint():
    """Ép làm mới toàn bộ danh sách phiên và nạp lại lịch sử mới nhất từ Database"""
    try:
        db_sessions = customer_memory.get_recent_sessions_from_db(limit=50)
        for ds in db_sessions:
            sid = ds["session_id"]
            load_session_history(sid, limit=50, force_reload=True)
            if ds.get("customer_name"):
                memory_store[f"{sid}_name"] = ds["customer_name"]
            if ds.get("last_update"):
                memory_store[f"{sid}_last_update"] = ds["last_update"]
    except Exception as e:
        print("⚠️ Lỗi reload_sessions_endpoint:", e)
    return {"success": True, "sessions": get_active_sessions()}


@app.get("/api/session/{session_id}", dependencies=[Depends(verify_admin_access)])
async def get_session_detail(session_id: str, refresh: bool = False):
    """Lấy chi tiết lịch sử và thông tin trích xuất của phiên chat, tự động nạp từ SQLite nếu thiếu hoặc khi refresh"""
    history = load_session_history(session_id, limit=50, force_reload=refresh)
    
    data = memory_store.get(f"{session_id}_data")
    data_dict = {}
    if data:
        if hasattr(data, "model_dump"):
            data_dict = data.model_dump()
        else:
            data_dict = vars(data)
            
    name = memory_store.get(f"{session_id}_name")
    if not name or name.startswith("Khách "):
        parts = session_id.split("_", 1)
        if len(parts) > 1:
            try:
                prof = customer_memory.get_customer_profile(parts[1], platform=parts[0].lower())
                if prof and prof.get("full_name"):
                    name = prof["full_name"]
                    memory_store[f"{session_id}_name"] = name
            except Exception:
                pass
    if not name:
        name = "Khách hàng"
            
    return {
        "success": True,
        "session_id": session_id,
        "history": history,
        "extracted_data": data_dict,
        "mode": memory_store.get(f"{session_id}_mode", "auto"),
        "pending_draft": memory_store.get(f"{session_id}_draft", ""),
        "customer_name": name
    }


@app.post("/api/session/{session_id}/mode", dependencies=[Depends(verify_admin_access)])
async def set_session_mode(session_id: str, request: Request):
    """Thay đổi chế độ của phiên chat: auto | copilot | manual"""
    body = await request.json()
    mode = body.get("mode", "auto")
    if mode not in ["auto", "copilot", "manual"]:
        return {"success": False, "message": "Chế độ không hợp lệ."}
    
    memory_store[f"{session_id}_mode"] = mode
    # Reset nháp nếu quay lại auto hoặc chuyển sang manual
    if mode != "copilot":
        memory_store[f"{session_id}_draft"] = ""
    return {"success": True, "mode": mode}


@app.get("/")
async def root_index_redirect():
    """Chuyển hướng trang chủ sang giao diện Live Chat Studio"""
    return RedirectResponse(url="/copilot/index.html")


try:
    from pnl_bridge import register_pnl_routes as _register_pnl_routes
    _register_pnl_routes(app)
except Exception as _e_pnl:
    print(f"⚠️ Không thể gắn pnl_bridge: {_e_pnl}")


@app.get("/hq", response_class=HTMLResponse)
async def hq_control_tower(request: Request):
    """Cổng Quản Trị Tổng Hợp (1 nguồn duy nhất) dùng chung phiên đăng nhập DASHBOARD_PIN (/pnl)."""
    from pnl_suite.hq_dashboard import _is_hq_admin, render_hq_html
    if not _is_hq_admin(request):
        return RedirectResponse(url="/pnl", status_code=303)
    return HTMLResponse(content=render_hq_html(customer_memory.DB_PATH))


@app.post("/api/hq/retry-outbox")
async def hq_retry_outbox(request: Request):
    """Thử đẩy lại các đơn đang kẹt trong lark_outbox lên Lark Base."""
    from pnl_suite.hq_dashboard import _is_hq_admin
    if not _is_hq_admin(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    pending = customer_memory.list_pending_outbox(limit=30)
    sent_cnt = 0
    fail_cnt = 0
    for item in pending:
        try:
            p = json.loads(item["payload_json"])
            obj = SimpleNamespace(
                ho_ten=p.get("ho_ten", ""),
                nam_sinh=p.get("nam_sinh", ""),
                quoc_tich=p.get("quoc_tich", ""),
                loai_visa=p.get("loai_visa", ""),
                ngay_khoi_hanh=p.get("ngay_khoi_hanh", ""),
                diem_don=p.get("diem_don", ""),
                ghe_chon=p.get("ghe_chon", ""),
                so_dien_thoai=p.get("so_dien_thoai", ""),
                ngon_ngu=p.get("ngon_ngu", "en"),
                gia_vnd=p.get("gia_vnd", 0),
                ghi_chu=p.get("ghi_chu", ""),
            )
            res = await create_order(obj, channel=p.get("channel", "Outbox Retry"), agent="Direct", table_id="tblSj1LvcRzyUn0d")
            ok = bool(res.get("ok"))
            customer_memory.mark_outbox_result(item["outbox_id"], ok, res.get("error") or "")
            if ok:
                sent_cnt += 1
            else:
                fail_cnt += 1
        except Exception as e_item:
            customer_memory.mark_outbox_result(item["outbox_id"], False, str(e_item))
            fail_cnt += 1
    return {"ok": True, "sent": sent_cnt, "failed": fail_cnt}


@app.post("/api/hq/reconcile")
async def hq_reconcile_endpoint(request: Request):
    """Chạy kiểm tra toàn diện & đối soát hệ thống cho Tổng Quản Lý (/hq)."""
    from pnl_suite.hq_dashboard import _is_hq_admin
    from pnl_suite.reconcile_engine import run_hq_reconcile
    if not _is_hq_admin(request):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return run_hq_reconcile(customer_memory.DB_PATH)


@app.get("/api/system/bot-mode")
async def get_system_bot_mode():
    """Lấy trạng thái hoạt động của Bot toàn hệ thống"""
    global_mode = memory_store.get("GLOBAL_BOT_MODE", os.getenv("DEFAULT_BOT_MODE", "off"))
    enable_meta = os.getenv("ENABLE_META_BOT", "true").lower() in ["true", "1", "yes"]
    return {
        "success": True,
        "global_mode": global_mode,
        "shadow_capture_always_on": SHADOW_CAPTURE_ALWAYS_ON,
        "enable_meta": enable_meta,
    }


@app.post("/api/system/bot-mode", dependencies=[Depends(verify_admin_access)])
async def set_system_bot_mode(request: Request):
    """Thay đổi chế độ của Bot toàn hệ thống: auto | copilot | off"""
    body = await request.json()
    mode = body.get("mode", "auto")
    if mode not in ["auto", "copilot", "off", "manual"]:
        return {"success": False, "message": "Chế độ không hợp lệ."}
    
    normalized_mode = "off" if mode == "manual" else mode
    memory_store["GLOBAL_BOT_MODE"] = normalized_mode
    print(f"🔄 Đã cập nhật chế độ Bot toàn hệ thống sang: {normalized_mode.upper()}")
    return {"success": True, "global_mode": normalized_mode}


@app.post("/api/session/{session_id}/message", dependencies=[Depends(verify_admin_access)])
async def send_manual_message(session_id: str, request: Request):
    """Admin gửi tin nhắn tay trực tiếp cho khách hàng (Agent Takeover)"""
    body = await request.json()
    content = body.get("message", "").strip()
    if not content:
        return {"success": False, "message": "Nội dung tin nhắn trống."}
        
    parts = session_id.split("_", 1)
    platform = parts[0]
    user_id = parts[1]
    
    success = False
    error_msg = ""
    try:
        if platform == "telegram":
            conn_id = memory_store.get(f"{session_id}_business_connection_id")
            await tg_app.bot.send_message(chat_id=int(user_id), text=content, business_connection_id=conn_id)
            success = True
        elif platform == "zalo":
            await send_zalo_message(user_id, content)
            success = True
        elif platform == "facebook":
            await send_facebook_message(user_id, content)
            success = True
        elif platform == "whatsapp":
            p_id = memory_store.get(f"{session_id}_phone_number_id")
            await send_whatsapp_message(user_id, content, phone_number_id=p_id)
            success = True
        elif platform == "web":
            # Webchat kéo tin nhắn từ history nên chỉ cần append vào là thành công
            success = True
        else:
            error_msg = f"Nền tảng {platform} chưa hỗ trợ gửi trực tiếp."
    except Exception as e:
        error_msg = str(e)
        
    if success:
        if session_id not in memory_store:
            memory_store[session_id] = []
        memory_store[session_id].append({"role": "agent", "content": content})
        log_message(user_id, platform.capitalize(), "Agent", content)
        memory_store[f"{session_id}_last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # Tiếp quản trực tiếp thì chuyển chế độ sang manual để Bot không tự động chen ngang
        memory_store[f"{session_id}_mode"] = "manual"
        return {"success": True}
    else:
        return {"success": False, "message": f"Không gửi được tin nhắn: {error_msg}"}


@app.post("/api/session/{session_id}/media", dependencies=[Depends(verify_admin_access)])
async def send_manual_media(session_id: str, file: UploadFile = File(...)):
    """Admin gửi ảnh hoặc file trực tiếp cho khách hàng (Agent Takeover)"""
    if session_id not in memory_store:
        return {"success": False, "message": "Không tìm thấy session."}

    parts = session_id.split("_", 1)
    platform = parts[0]
    user_id = parts[1]
    
    # Tạo thư mục static/uploads nếu chưa có
    upload_dir = "static/uploads"
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)
        
    filename = file.filename or "upload_file"
    # Clean filename
    filename_clean = re.sub(r"[^a-zA-Z0-9_.-]", "_", filename)
    file_path = f"{upload_dir}/{int(time.time())}_{filename_clean}"
    
    # Lưu file cục bộ
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        return {"success": False, "message": f"Không thể lưu file: {str(e)}"}
        
    is_image = bool(file.content_type and file.content_type.startswith("image/"))
    
    domain = os.getenv("RENDER_EXTERNAL_URL", "https://chatbot-easytrip.onrender.com").rstrip("/")
    file_url = f"{domain}/static/uploads/{os.path.basename(file_path)}"
    
    success = False
    error_msg = ""
    
    try:
        if platform == "telegram":
            bot = tg_app.bot
            chat_id = int(user_id)
            conn_id = memory_store.get(f"{session_id}_business_connection_id")
            if is_image:
                with open(file_path, "rb") as f:
                    await bot.send_photo(chat_id=chat_id, photo=f, business_connection_id=conn_id)
                success = True
            else:
                with open(file_path, "rb") as f:
                    await bot.send_document(chat_id=chat_id, document=f, filename=filename, business_connection_id=conn_id)
                success = True
                
        elif platform == "zalo":
            if is_image:
                await send_zalo_image(user_id, file_url)
                success = True
            else:
                zalo_text = f"Gửi bạn file đính kèm: {filename}\nTải tại đây: {file_url}"
                await send_zalo_message(user_id, zalo_text)
                success = True
                
        elif platform == "facebook":
            if is_image:
                await send_facebook_image(user_id, file_url)
                success = True
            else:
                fb_text = f"Gửi bạn file đính kèm: {filename}\nTải tại đây: {file_url}"
                await send_facebook_message(user_id, fb_text)
                success = True
                
        elif platform == "whatsapp":
            p_id = memory_store.get(f"{session_id}_phone_number_id")
            if is_image:
                await send_whatsapp_image(user_id, file_url, phone_number_id=p_id)
                success = True
            else:
                wa_text = f"Gửi bạn tài liệu đính kèm: {filename}\nTải tại đây: {file_url}"
                await send_whatsapp_message(user_id, wa_text, phone_number_id=p_id)
                success = True

        elif platform == "web":
            success = True
        else:
            error_msg = f"Nền tảng {platform} chưa hỗ trợ gửi file trực tiếp."
            
    except Exception as e:
        error_msg = str(e)
        
    if success:
        if is_image:
            msg_content = f"![{filename}]({file_url})"
        else:
            msg_content = f"[{filename}]({file_url})"
            
        memory_store[session_id].append({"role": "agent", "content": msg_content})
        log_message(user_id, platform.capitalize(), "Agent (File)", msg_content)
        memory_store[f"{session_id}_last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        memory_store[f"{session_id}_mode"] = "manual"
        return {"success": True, "url": file_url}
    else:
        return {"success": False, "message": f"Không gửi được file: {error_msg}"}


@app.post("/api/session/{session_id}/approve", dependencies=[Depends(verify_admin_access)])
async def approve_session_draft(session_id: str):
    """Duyệt tin nhắn nháp của Bot và gửi đi cho khách hàng"""
    draft = memory_store.get(f"{session_id}_draft")
    if not draft:
        return {"success": False, "message": "Không có tin nhắn nháp để duyệt."}
        
    parts = session_id.split("_", 1)
    platform = parts[0]
    user_id = parts[1]
    
    success = False
    error_msg = ""
    try:
        if platform == "telegram":
            conn_id = memory_store.get(f"{session_id}_business_connection_id")
            await tg_app.bot.send_message(chat_id=int(user_id), text=draft, business_connection_id=conn_id)
            success = True
        elif platform == "zalo":
            await send_zalo_message(user_id, draft)
            success = True
        elif platform == "facebook":
            await send_facebook_message(user_id, draft)
            success = True
        elif platform == "whatsapp":
            p_id = memory_store.get(f"{session_id}_phone_number_id")
            await send_whatsapp_message(user_id, draft, phone_number_id=p_id)
            success = True
        elif platform == "web":
            success = True
    except Exception as e:
        error_msg = str(e)
        
    if success:
        memory_store[session_id].append({"role": "assistant", "content": draft})
        log_message(user_id, platform.capitalize(), "Bot", draft)
        memory_store[f"{session_id}_last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Áp dụng dữ liệu trích xuất từ bản nháp
        draft_data = memory_store.get(f"{session_id}_draft_data")
        if draft_data:
            memory_store[f"{session_id}_data"] = draft_data
            
        # Xóa nháp
        memory_store[f"{session_id}_draft"] = ""
        memory_store[f"{session_id}_draft_data"] = None
        return {"success": True}
    else:
        return {"success": False, "message": f"Không gửi được tin nhắn: {error_msg}"}


@app.post("/api/session/{session_id}/edit_send", dependencies=[Depends(verify_admin_access)])
async def edit_send_session_draft(session_id: str, request: Request):
    """Sửa tin nhắn nháp của Bot, gửi cho khách hàng và dạy Bot bài học đó"""
    body = await request.json()
    edited_reply = body.get("message", "").strip()
    if not edited_reply:
        return {"success": False, "message": "Nội dung chỉnh sửa trống."}
        
    parts = session_id.split("_", 1)
    platform = parts[0]
    user_id = parts[1]
    
    success = False
    error_msg = ""
    try:
        if platform == "telegram":
            conn_id = memory_store.get(f"{session_id}_business_connection_id")
            await tg_app.bot.send_message(chat_id=int(user_id), text=edited_reply, business_connection_id=conn_id)
            success = True
        elif platform == "zalo":
            await send_zalo_message(user_id, edited_reply)
            success = True
        elif platform == "facebook":
            await send_facebook_message(user_id, edited_reply)
            success = True
        elif platform == "whatsapp":
            p_id = memory_store.get(f"{session_id}_phone_number_id")
            await send_whatsapp_message(user_id, edited_reply, phone_number_id=p_id)
            success = True
        elif platform == "web":
            success = True
    except Exception as e:
        error_msg = str(e)
        
    if success:
        memory_store[session_id].append({"role": "assistant", "content": edited_reply})
        log_message(user_id, platform.capitalize(), "Bot (Edited)", edited_reply)
        memory_store[f"{session_id}_last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Tìm tin nhắn khách hàng cuối cùng để lưu cặp Q&A học tập
        last_customer_msg = ""
        for msg in reversed(memory_store[session_id][:-1]):
            if msg["role"] == "user":
                last_customer_msg = msg["content"]
                break
                
        if last_customer_msg:
            await save_teach_knowledge(last_customer_msg, edited_reply)
            
        # Xóa nháp
        memory_store[f"{session_id}_draft"] = ""
        memory_store[f"{session_id}_draft_data"] = None
        return {"success": True}
    else:
        return {"success": False, "message": f"Không gửi được tin nhắn: {error_msg}"}


@app.get("/api/knowledge", dependencies=[Depends(verify_admin_access)])
async def get_knowledge():
    """Lấy danh sách tri thức gốc và thủ công đã được dạy"""
    import json
    manual_data = []
    filepath = os.path.join(os.path.dirname(__file__), "manual_qa.json")
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                manual_data = json.load(f)
        except Exception:
            pass
            
    return {
        "success": True,
        "manual": manual_data,
        "original": [
            {"question": "Đi visarun theo quốc tịch (Nga/Hàn/ASEAN)", "answer": "Người Nga/Hàn/ASEAN đi visarun Lào (Bờ Y) để được miễn visa. Các nước khác đi Campuchia (Mộc Bài)."},
            {"question": "Giá làm E-visa Việt Nam chuẩn 3-5 ngày", "answer": "Quốc tế/Hàn: 1.810.000đ | Nga/CIS: 1.610.000đ | Ả Rập (/arabic): 3.310.000đ (Khách loyalty ưu đãi 1.110.000đ)."},
            {"question": "Thuê xe máy Nha Trang", "answer": "Dịch vụ thuê xe máy 24/7 giao tận nơi đầy đủ mũ bảo hiểm xe ga/số."}
        ]
    }


@app.delete("/api/knowledge", dependencies=[Depends(verify_admin_access)])
async def delete_knowledge(request: Request):
    """Xoá tri thức thủ công theo index"""
    body = await request.json()
    index = body.get("index")
    if index is None:
        return {"success": False, "message": "Thiếu index tri thức cần xoá."}
        
    filepath = os.path.join(os.path.dirname(__file__), "manual_qa.json")
    if os.path.exists(filepath):
        try:
            import json
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if 0 <= index < len(data):
                del data[index]
                with open(filepath, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                
                # Rebuild RAG index
                try:
                    import knowledge_rag
                    knowledge_rag.rebuild()
                except:
                    pass
                return {"success": True}
            else:
                return {"success": False, "message": "Index ngoài phạm vi."}
        except Exception as e:
            return {"success": False, "message": str(e)}
    return {"success": False, "message": "Không tìm thấy dữ liệu tri thức thủ công."}


@app.post("/api/teach", dependencies=[Depends(verify_admin_access)])
async def api_teach_bot(request: Request):
    """API thủ công giúp Agent dạy Bot qua câu hỏi trực tiếp"""
    body = await request.json()
    question = body.get("question", "").strip()
    answer = body.get("answer", "").strip()
    
    if not question or not answer:
        return {"success": False, "message": "Câu hỏi và câu trả lời không được để trống!"}
    
    success = await save_teach_knowledge(question, answer)
    if success:
        return {"success": True, "message": "Đã đồng bộ trực tiếp vào Tri thức thực tế!"}
    else:
        return {"success": False, "message": "Lỗi lưu tri thức."}


@app.post("/api/sync-excel", dependencies=[Depends(verify_admin_access)])
async def api_sync_excel():
    """API kích hoạt đồng bộ hóa dữ liệu Hỏi-Đáp từ file Excel Master vào RAG"""
    import subprocess
    import sys
    try:
        base_dir = os.path.dirname(__file__)
        script_path = os.path.join(base_dir, "scripts", "training", "sync_excel_kb.py")
        if not os.path.exists(script_path):
            script_path = os.path.join(base_dir, "sync_excel_kb.py")
            
        if not os.path.exists(script_path):
            return {"success": False, "message": f"Không tìm thấy file kịch bản đồng bộ tại {script_path}."}
            
        result = subprocess.run(
            [sys.executable, script_path],
            capture_output=True,
            text=True,
            encoding="utf-8"
        )
        if result.returncode == 0:
            return {"success": True, "message": "Đã đồng bộ thành công từ Excel Master vào RAG!", "log": result.stdout}
        else:
            return {"success": False, "message": f"Đồng bộ thất bại: {result.stderr}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.post("/api/staff/media", dependencies=[Depends(verify_admin_access)])
async def upload_staff_media(file: UploadFile = File(...)):
    """API upload tệp và ảnh dành riêng cho trợ lý nghiệp vụ nhân viên"""
    upload_dir = "static/uploads/staff"
    if not os.path.exists(upload_dir):
        os.makedirs(upload_dir)
        
    filename = file.filename or "upload_file"
    # Clean filename
    filename_clean = re.sub(r"[^a-zA-Z0-9_.-]", "_", filename)
    file_path = f"{upload_dir}/{int(time.time())}_{filename_clean}"
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        return {"success": False, "message": f"Không thể lưu file: {str(e)}"}
        
    domain = os.getenv("RENDER_EXTERNAL_URL", "https://chatbot-easytrip.onrender.com").rstrip("/")
    file_url = f"{domain}/static/uploads/staff/{os.path.basename(file_path)}"
    
    return {
        "success": True, 
        "url": file_url, 
        "filename": filename,
        "content_type": file.content_type
    }


@app.post("/api/staff/chat", dependencies=[Depends(verify_admin_access)])
async def api_staff_chat(request: Request):
    """API trợ lý AI nghiệp vụ nội bộ dành cho nhân viên (Staff AI Chatbot)"""
    body = await request.json()
    question = body.get("question", "").strip()
    history = body.get("history", [])
    mode = body.get("mode", "training")
    staff_lang = body.get("staff_lang", "")
    attachments = body.get("attachments", [])  # Danh sách tệp đính kèm: {"url": "...", "filename": "...", "content_type": "..."}
    
    if not question and not attachments:
        return {"success": False, "message": "Câu hỏi hoặc tệp đính kèm không được để trống."}
        
    if attachments:
        attachment_notes = []
        for att in attachments:
            name = att.get("filename", "file")
            url = att.get("url", "")
            c_type = att.get("content_type", "")
            if c_type and c_type.startswith("image/"):
                attachment_notes.append(f"[Nhân viên đã đính kèm ảnh: {name} (Link: {url})]")
            else:
                attachment_notes.append(f"[Nhân viên đã đính kèm tệp: {name} (Link: {url})]")
        
        notes_str = "\n".join(attachment_notes)
        if question:
            question = f"{question}\n\n{notes_str}"
        else:
            lang_l = (staff_lang or "").strip().lower()
            if lang_l in {"ko", "kr", "kor", "korean"}:
                question = f"다음 첨부 파일/이미지를 확인하고 SOP 기준에 따라 안내해 주세요:\n{notes_str}"
            elif lang_l in {"en", "eng", "english"}:
                question = f"Please inspect and analyze the following attached file(s)/image(s):\n{notes_str}"
            else:
                question = f"Vui lòng kiểm tra và xử lý thông tin tệp/ảnh sau đây:\n{notes_str}"
            
    try:
        from ai_agent import process_staff_chat
        answer = await process_staff_chat(question, history=history, mode=mode, staff_lang=staff_lang)
        return {"success": True, "answer": answer, "mode": mode}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.post("/admin/trigger-visa-reminders", dependencies=[Depends(verify_admin_access)])
async def trigger_visa_reminders_api():
    """API kích hoạt quét và gửi nhắc nhở hết hạn visa trước 10 ngày"""
    try:
        from visa_reminder import check_and_send_daily_reminders
        report = await check_and_send_daily_reminders(bot=tg_app.bot)
        return {"success": True, "report": report}
    except Exception as e:
        return {"success": False, "message": str(e)}


@app.get("/admin/visa-reminders-preview", dependencies=[Depends(verify_admin_access)])
async def preview_visa_reminders_api():
    """API xem trước danh sách khách hàng sắp hết hạn visa trong 10 ngày tới"""
    from customer_memory import get_customers_needing_visa_reminder
    from visa_reminder import generate_reminder_message, format_display_date
    
    customers = get_customers_needing_visa_reminder(days_before=10, window_days=2)
    preview_list = []
    for c in customers:
        preview_list.append({
            "customer_id": c["customer_id"],
            "full_name": c["full_name"],
            "nationality": c["nationality"],
            "preferred_lang": c["preferred_lang"],
            "visa_expiry_date": format_display_date(c["visa_expiry_date"]),
            "telegram_id": c["telegram_id"],
            "phone_number": c["phone_number"],
            "sample_message": generate_reminder_message(c, days_left=10)
        })
    return {"total": len(preview_list), "customers": preview_list}


@app.get("/api/internal/crm-analytics")
async def internal_crm_analytics(request: Request):
    """
    API nội bộ cho pnl-dashboard (Render) đọc dữ liệu SLA (< 5 phút) & Tín hiệu chat 2 chiều
    trực tiếp từ easytrip_chat.db trên máy chủ chatbot-easytrip.
    """
    expected_key = os.getenv("INTERNAL_SYNC_KEY", "").strip()
    if not expected_key:
        raise HTTPException(status_code=503, detail="Internal sync key is not configured.")
    provided_key = (request.headers.get("X-Internal-Key") or "").strip()
    if not provided_key and os.getenv("ALLOW_LEGACY_QUERY_KEY", "").lower() in ("1", "true", "yes"):
        provided_key = (request.query_params.get("key") or "").strip()
    if not provided_key or not hmac.compare_digest(provided_key, expected_key):
        raise HTTPException(status_code=403, detail="Invalid internal sync key")

    import sqlite3
    import statistics
    from collections import Counter, defaultdict

    db_path = customer_memory.DB_PATH
    if not os.path.exists(db_path):
        return {"ok": False, "available": False, "message": "easytrip_chat.db not found on chatbot server"}

    target_sec = int(os.getenv("CRM_SLA_TARGET_SECONDS", "300"))
    cust_roles = {"user", "customer", "client"}
    reply_roles = {"assistant", "bot", "staff", "admin", "agent", "sale", "cskh"}
    topic_rules = [
        ("price_compare", "Giá & So sánh gói", ("giá", "price", "cost", "сколько", "цена", "얼마", "가격", "bao nhiêu", "discount")),
        ("urgent_evisa", "E-Visa khẩn (1h–4h)", ("urgent", "khẩn", "gấp", "4h", "1h", "same day", "срочно", "긴급", "fast")),
        ("border_route", "Tuyến cửa khẩu (Bờ Y / Mộc Bài / Lao Bảo)", ("bờ y", "bo y", "mộc bài", "moc bai", "lao bảo", "lao bao", "cambodia", "laos", "камбодж", "лаос")),
        ("overstay_policy", "Hạn Visa / Overstay / Hộ chiếu", ("overstay", "hết hạn", "expire", "passport", "hộ chiếu", "паспорт", "만료", "45d", "90d")),
        ("bus_seat_family", "Xe buýt / Ghế / Trẻ em", ("ghế", "seat", "bus", "xe", "место", "автобус", "trẻ em", "baby", "kid", "child")),
        ("fast_track", "VIP Airport Fast Track", ("fast track", "fasttrack", "airport", "sân bay", "аэропорт", "공항")),
    ]

    def _parse_ts(ts_s):
        s = str(ts_s or "").strip().replace("T", " ").split(".")[0].rstrip("Z")
        try:
            return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
        except Exception:
            return None

    def _norm_plat(p):
        pl = (p or "").strip().lower()
        if "tele" in pl: return "Telegram"
        if "face" in pl or pl == "fb": return "Facebook"
        if "zalo" in pl: return "Zalo"
        if "web" in pl: return "Website"
        if "whats" in pl or pl == "wa": return "WhatsApp"
        return (p or "Khác").strip().title()

    def _fmt_dur(sec):
        if sec is None: return "-"
        s_int = max(0, int(round(sec)))
        if s_int < 60: return f"{s_int}s"
        m, r = divmod(s_int, 60)
        if m < 60: return f"{m}p {r}s" if r else f"{m}p"
        h, rm = divmod(m, 60)
        return f"{h}g {rm}p"

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
    try:
        cur = con.cursor()
        total_customers = cur.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        cust_map = {
            cid: {"full_name": fn or "", "nationality": nat or "", "lang": lg or "en"}
            for cid, fn, nat, lg in cur.execute("SELECT customer_id, full_name, nationality, preferred_lang FROM customers").fetchall()
        }
        lang_rows = cur.execute(
            "SELECT COALESCE(NULLIF(LOWER(preferred_lang), ''), 'en') AS lg, COUNT(*) "
            "FROM customers GROUP BY lg ORDER BY COUNT(*) DESC LIMIT 6"
        ).fetchall()
        rows = cur.execute(
            "SELECT message_id, customer_id, session_id, platform, role, content, created_at "
            "FROM chat_messages ORDER BY session_id ASC, created_at ASC, message_id ASC"
        ).fetchall()
        recent_rows = cur.execute(
            "SELECT session_id, platform, role, content, created_at "
            "FROM chat_messages ORDER BY message_id DESC LIMIT 400"
        ).fetchall()
    finally:
        con.close()

    # 1. Tính SLA
    sessions = defaultdict(list)
    total_messages = 0
    for mid, cid, sid, plat, role, content, cat in rows:
        if sid and ("test_user" in sid.lower() or sid.endswith("_999999")):
            continue
        total_messages += 1
        sessions[sid].append({
            "customer_id": cid, "platform": _norm_plat(plat),
            "role": (role or "").strip().lower(), "content": (content or "").strip(),
            "ts": _parse_ts(cat), "ts_str": str(cat or ""),
        })

    all_secs, slow_responses, unanswered_recent = [], [], []
    sla_pass_count = 0
    plat_stats = defaultdict(lambda: {"sessions": 0, "messages": 0, "measured_replies": 0, "sla_pass": 0, "response_secs": [], "unanswered": 0})

    for sid, msgs in sessions.items():
        if not msgs: continue
        plat = msgs[-1]["platform"]
        ps = plat_stats[plat]
        ps["sessions"] += 1
        ps["messages"] += len(msgs)
        pending_u, last_r = None, None
        for m in msgs:
            if m["role"] in cust_roles:
                if pending_u is None: pending_u = m
                last_r = "user"
            elif m["role"] in reply_roles:
                if pending_u is not None and pending_u["ts"] and m["ts"]:
                    diff = (m["ts"] - pending_u["ts"]).total_seconds()
                    if 0 <= diff <= 86400:
                        all_secs.append(diff)
                        ps["measured_replies"] += 1
                        ps["response_secs"].append(diff)
                        if diff <= target_sec:
                            sla_pass_count += 1
                            ps["sla_pass"] += 1
                        else:
                            ci = cust_map.get(pending_u["customer_id"], {})
                            slow_responses.append({
                                "session_id": sid, "customer_name": ci.get("full_name") or sid,
                                "nationality": ci.get("nationality") or "", "platform": plat,
                                "asked_at": pending_u["ts_str"][:19], "replied_at": m["ts_str"][:19],
                                "response_sec": int(round(diff)), "response_str": _fmt_dur(diff),
                                "preview": pending_u["content"][:80],
                            })
                pending_u = None
                last_r = "reply"
        if last_r == "user" and pending_u is not None:
            ps["unanswered"] += 1
            ci = cust_map.get(pending_u["customer_id"], {})
            unanswered_recent.append({
                "session_id": sid, "customer_name": ci.get("full_name") or sid,
                "nationality": ci.get("nationality") or "", "platform": plat,
                "last_message_at": pending_u["ts_str"][:19], "preview": pending_u["content"][:80],
            })

    measured = len(all_secs)
    sla_pct = round((sla_pass_count / measured) * 100, 1) if measured > 0 else None
    med_sec = round(statistics.median(all_secs), 1) if measured > 0 else None
    avg_sec = round(sum(all_secs) / measured, 1) if measured > 0 else None

    by_platform = []
    for pn, st in sorted(plat_stats.items(), key=lambda kv: (-kv[1]["sessions"], kv[0])):
        cnt = st["measured_replies"]
        by_platform.append({
            "platform": pn, "sessions": st["sessions"], "messages": st["messages"],
            "measured_replies": cnt, "sla_pass_count": st["sla_pass"],
            "sla_pass_pct": round((st["sla_pass"] / cnt) * 100, 1) if cnt > 0 else None,
            "median_response_sec": round(statistics.median(st["response_secs"]), 1) if cnt > 0 else None,
            "median_response_str": _fmt_dur(statistics.median(st["response_secs"]) if cnt > 0 else None),
            "unanswered_sessions": st["unanswered"],
        })

    slow_responses.sort(key=lambda x: (-x["response_sec"], x["asked_at"]))
    unanswered_recent.sort(key=lambda x: x["last_message_at"], reverse=True)

    sla_obj = {
        "available": True, "source": "remote_chatbot_api",
        "sla_target_minutes": round(target_sec / 60, 1),
        "summary": {
            "total_customers": total_customers, "total_messages": total_messages,
            "total_sessions": len(sessions), "measured_replies": measured,
            "sla_pass_count": sla_pass_count, "sla_pass_pct": sla_pct,
            "median_response_sec": med_sec, "median_response_str": _fmt_dur(med_sec),
            "avg_response_sec": avg_sec, "avg_response_str": _fmt_dur(avg_sec),
            "unanswered_sessions": len(unanswered_recent),
        },
        "by_platform": by_platform,
        "slow_responses": slow_responses[:15],
        "unanswered_recent": unanswered_recent[:15],
    }

    # 2. Tín hiệu hội thoại 2 chiều cho Marketing Radar
    topic_counts = Counter()
    topic_labels = {c: l for c, l, _ in topic_rules}
    u_msgs, s_msgs, recent_qs = 0, 0, []
    for sid, plat, role, content, cat in recent_rows:
        if sid and ("test_user" in sid.lower() or sid.endswith("_999999")):
            continue
        rl, txt = (role or "").strip().lower(), (content or "").strip()
        if not txt: continue
        if rl in cust_roles:
            u_msgs += 1
            tl = txt.lower()
            matched = []
            for c, _, kws in topic_rules:
                if any(k in tl for k in kws):
                    topic_counts[c] += 1
                    matched.append(topic_labels[c])
            if len(recent_qs) < 12 and len(txt) >= 8:
                recent_qs.append({"platform": _norm_plat(plat), "created_at": str(cat or "")[:16], "text": txt[:140], "topics": matched[:2]})
        elif rl in reply_roles:
            s_msgs += 1

    chat_signals = {
        "available": True, "source": "remote_chatbot_api",
        "sla_summary": sla_obj["summary"],
        "by_platform": by_platform,
        "topics": [{"code": c, "label": topic_labels[c], "count": n} for c, n in topic_counts.most_common()],
        "languages": [{"lang": lg.upper(), "customers": n} for lg, n in lang_rows],
        "recent_customer_questions": recent_qs,
        "two_way_stats": {"user_msgs": u_msgs, "staff_msgs": s_msgs},
    }
    return {"ok": True, "available": True, "sla": sla_obj, "chat_signals": chat_signals}


app.include_router(telegram_router)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
