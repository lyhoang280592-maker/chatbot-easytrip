"""
google_sheet_sync.py
Tự động đồng bộ đơn hàng (sau khi PAID) vào 4 Google Sheet của đối tác.
Hardened:
- Chạy blocking gspread qua asyncio.to_thread (không chặn event loop).
- Dùng value_input_option="RAW" + sanitize chống formula injection.
- Kiểm tra idempotency theo Order ID trước khi append.
- Cho phép override 4 Sheet ID qua biến môi trường.
"""
import asyncio
import json
import os
from datetime import datetime, timedelta, timezone

import gspread
from google.oauth2.service_account import Credentials

VN_TZ = timezone(timedelta(hours=7))

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SERVICE_ACCOUNT_FILE = os.path.join(os.path.dirname(__file__), "gcp_service_account.json")

# Google Sheet IDs (có thể override qua biến môi trường)
SERGEI_SHEET_ID = os.getenv("SERGEI_SHEET_ID", "1qRAqNkMqS9VQRrys8jc-4MhUHebumblmIYArdwSbRNo")
BOLOT_SHEET_ID = os.getenv("BOLOT_SHEET_ID", "1mDweOPSDeoO93cL8WxAv6nUtS9kw6MXFWK42j5gPyvs")
LUAN_SHEET_ID = os.getenv("LUAN_SHEET_ID", "1vOnA7Zqn3T4XughsDUP0dJsBjUoWCFrt6ibVGLzGWjU")
TUNG_SHEET_ID = os.getenv("TUNG_SHEET_ID", "1-Extaar3qtMhAKIwVScBYtteqfHHtfJEskKEFo9x9wM")

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_cell(value):
    """Chống Google Sheets formula injection khi ghi dữ liệu từ khách hàng."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def _sanitize_row(row: list) -> list:
    return [_sanitize_cell(v) for v in row]


def _get_client():
    """Khởi tạo Google Sheets client từ biến môi trường hoặc file local."""
    json_str = os.getenv("GCP_SERVICE_ACCOUNT_JSON")
    if json_str:
        try:
            creds_info = json.loads(json_str)
            creds = Credentials.from_service_account_info(creds_info, scopes=SCOPES)
            return gspread.authorize(creds)
        except Exception as e:
            print("Lỗi đọc GCP_SERVICE_ACCOUNT_JSON từ env:", e)

    if os.path.exists(SERVICE_ACCOUNT_FILE):
        try:
            creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
            return gspread.authorize(creds)
        except Exception as e:
            print("Lỗi đọc file service account local:", e)

    print("⚠️  Không tìm thấy credentials cho Google Sheets. Sync bị tắt.")
    return None


def _row_has_order_id(ws, order_id: str) -> bool:
    if not order_id:
        return False
    try:
        existing_values = ws.get_all_values()
        marker = f"[OID:{order_id}]"
        for row in existing_values:
            for cell in row:
                if cell == order_id or marker in cell:
                    return True
    except Exception as e:
        print(f"⚠️  Không kiểm tra được idempotency trên tab {ws.title}: {e}")
    return False


def _append_row_safe(sheet_id: str, tab_name: str, row: list, client, order_id: str = "") -> bool:
    """Ghi 1 dòng an toàn (RAW + sanitized + idempotent theo order_id)."""
    try:
        wb = client.open_by_key(sheet_id)
        try:
            ws = wb.worksheet(tab_name)
        except gspread.exceptions.WorksheetNotFound:
            ws = wb.add_worksheet(title=tab_name, rows=1000, cols=20)
        if order_id and _row_has_order_id(ws, order_id):
            print(f"ℹ️  Bỏ qua ghi trùng Order ID {order_id} trong tab {tab_name}")
            return True
        ws.append_row(_sanitize_row(row), value_input_option="RAW")
        return True
    except Exception as e:
        print(f"Lỗi ghi Google Sheet ({sheet_id} / {tab_name}):", e)
        return False


def _format_weekly_tab() -> str:
    """Trả về tên tab theo tuần hiện tại (giờ VN): 'dd/mm-dd/mm' (Thứ 2 - Chủ nhật)."""
    now = datetime.now(VN_TZ)
    monday = now - timedelta(days=now.weekday())
    sunday = monday + timedelta(days=6)
    return f"{monday.strftime('%d/%m')}-{sunday.strftime('%d/%m')}"


def _sync_sergei_bolot_sync(order: dict, sheet_id: str, partner_name: str) -> bool:
    client = _get_client()
    if not client:
        return False
    tab = _format_weekly_tab()
    order_id = str(order.get("Order ID", "") or "").strip()
    note = str(order.get("Payment Note", "") or "")
    if order_id and f"[OID:{order_id}]" not in note:
        note = f"{note} [OID:{order_id}]".strip()

    row = [
        datetime.now(VN_TZ).strftime("%d/%m/%Y"),  # A
        order.get("Departure Date", ""),            # B
        order.get("Full Name", ""),                 # C
        "YES" if order.get("Status") == "PAID" else "NO",  # D
        "YES",                                      # E
        order.get("Pickup Point", ""),              # F
        order.get("Seat", ""),                      # G
        "Lào (Bo Y)" if "lao" in (order.get("Route") or "").lower() else "Campuchia",  # H
        "NO",                                       # I
        "YES" if "visa" in (order.get("Route") or "").lower() else "NO",  # J
        "", "", "", "",                             # K, L, M, N
        note,                                       # O
    ]
    ok = _append_row_safe(sheet_id, tab, row, client, order_id=order_id)
    if ok:
        print(f"✅ Synced order {order_id} → {partner_name} Sheet ({tab})")
    return ok


def _sync_luan_sync(order: dict) -> bool:
    client = _get_client()
    if not client:
        return False
    tab = _format_weekly_tab()
    order_id = str(order.get("Order ID", "") or "").strip()
    note = f"Auto-synced from Bot [OID:{order_id}]" if order_id else "Auto-synced from Bot"
    row = [
        datetime.now(VN_TZ).strftime("%d/%m/%Y"),  # A
        order.get("Full Name", ""),                 # B
        1,                                          # C
        order.get("Nationality", ""),               # D
        order.get("Source Channel", ""),            # E
        order.get("Route", ""),                     # F
        "",                                         # G
        f"{int(order.get('Price (VND)', 0) or 0):,}",  # H
        note,                                       # I
        "FALSE",                                    # J
    ]
    ok = _append_row_safe(LUAN_SHEET_ID, tab, row, client, order_id=order_id)
    if ok:
        print(f"✅ Synced order {order_id} → Luân Sheet ({tab})")
    return ok


def _sync_tung_sync(order: dict) -> bool:
    client = _get_client()
    if not client:
        return False
    tab = _format_weekly_tab()
    order_id = str(order.get("Order ID", "") or "").strip()
    row = [
        datetime.now(VN_TZ).strftime("%d/%m/%Y"),  # A
        order.get("Full Name", ""),                 # B
        1,                                          # C
        order.get("Nationality", ""),               # D
        f"[OID:{order_id}]" if order_id else "",    # E
        "YES" if "track" in (order.get("Route") or "").lower() else "NO",  # F
        "YES" if "visa" in (order.get("Route") or "").lower() else "NO",   # G
        "", "", "", "", "",                         # H, I, J, K, L
        f"{int(order.get('Price (VND)', 0) or 0):,}",  # M
    ]
    ok = _append_row_safe(TUNG_SHEET_ID, tab, row, client, order_id=order_id)
    if ok:
        print(f"✅ Synced order {order_id} → Tùng Sheet ({tab})")
    return ok


async def sync_to_sergei_bolot(order: dict, sheet_id: str, partner_name: str):
    return await asyncio.to_thread(_sync_sergei_bolot_sync, order, sheet_id, partner_name)


async def sync_to_luan(order: dict):
    return await asyncio.to_thread(_sync_luan_sync, order)


async def sync_to_tung(order: dict):
    return await asyncio.to_thread(_sync_tung_sync, order)


async def sync_order_to_sheet(order: dict):
    agent = (order.get("Agent") or "Direct").lower()
    if "sergei" in agent:
        await sync_to_sergei_bolot(order, SERGEI_SHEET_ID, "Sergei")
    elif "bolot" in agent:
        await sync_to_sergei_bolot(order, BOLOT_SHEET_ID, "Bolot")
    elif "lu" in agent or "luan" in agent:
        await sync_to_luan(order)
    elif "t" in agent and "ng" in agent:
        await sync_to_tung(order)
    else:
        print(f"ℹ️  Order {order.get('Order ID')} là Direct — không sync sheet đối tác.")
