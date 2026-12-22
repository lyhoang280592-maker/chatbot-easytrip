import asyncio
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

VN_TZ = timezone(timedelta(hours=7))

LARK_APP_ID = os.getenv("LARK_APP_ID")
LARK_APP_SECRET = os.getenv("LARK_APP_SECRET")
LARK_APP_TOKEN = os.getenv("LARK_APP_TOKEN")
KNOWLEDGE_TABLE_ID = os.getenv("LARK_KNOWLEDGE_TABLE_ID", "tbl6cnBVolclQp9v")
CUSTOMER_TABLE_ID = os.getenv("LARK_CUSTOMER_TABLE_ID", "").strip()
ORDERS_TABLE_ID = os.getenv("LARK_ORDERS_TABLE_ID", "tblr83gYCyGnYybF")

_MASTER_PRICING_PATH = Path(__file__).resolve().parent / "config" / "master_pricing.json"
_PRICING_CACHE: Optional[dict] = None

# Token cache (tránh gọi auth API trên mọi request)
_token_cache = {"value": None, "expires_at": 0.0}
_token_lock = asyncio.Lock()


def _now_vn() -> datetime:
    return datetime.now(VN_TZ)


def _load_master_pricing() -> dict:
    global _PRICING_CACHE
    if _PRICING_CACHE is not None:
        return _PRICING_CACHE
    try:
        if _MASTER_PRICING_PATH.exists():
            _PRICING_CACHE = json.loads(_MASTER_PRICING_PATH.read_text(encoding="utf-8"))
            return _PRICING_CACHE
    except Exception as e:
        print(f"⚠️ [lark_api] Không đọc được master_pricing.json: {e}")
    _PRICING_CACHE = {}
    return _PRICING_CACHE


def _market_from_nationality(nationality: str, lang: str = "") -> str:
    nat = (nationality or "").lower()
    lg = (lang or "").lower()
    if lg in ("ru", "ko", "ar", "en", "vi"):
        return "en" if lg == "vi" else lg
    if any(k in nat for k in ("russia", "russian", "nga", "belarus", "kazakh", "ukrain", "uzbek", "kyrgyz")):
        return "ru"
    if any(k in nat for k in ("korea", "korean", "hàn", "han quoc", "south korea", "kr")):
        return "ko"
    if any(k in nat for k in (
        "arab", "saudi", "uae", "emirat", "qatar", "kuwait", "oman", "bahrain",
        "egypt", "jordan", "iraq", "morocc", "alger", "tunis", "libya", "yemen",
        "syria", "lebanon", "palestin", "sudan",
    )):
        return "ar"
    return "en"


async def get_tenant_access_token(force_refresh: bool = False) -> Optional[str]:
    now = time.time()
    if not force_refresh and _token_cache["value"] and now < _token_cache["expires_at"]:
        return _token_cache["value"]

    async with _token_lock:
        now = time.time()
        if not force_refresh and _token_cache["value"] and now < _token_cache["expires_at"]:
            return _token_cache["value"]

        if not LARK_APP_ID or not LARK_APP_SECRET:
            print("⚠️ [lark_api] Thiếu LARK_APP_ID hoặc LARK_APP_SECRET.")
            return None

        url = "https://open.larksuite.com/open-apis/auth/v3/tenant_access_token/internal"
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                url, json={"app_id": LARK_APP_ID, "app_secret": LARK_APP_SECRET}
            )
            data = r.json()
            if data.get("code") != 0:
                print(f"❌ [lark_api] Auth error code={data.get('code')} msg={data.get('msg')}")
                return None
            token = data.get("tenant_access_token")
            expire_sec = int(data.get("expire", 7200) or 7200)
            ttl = max(60, expire_sec - 300)
            _token_cache["value"] = token
            _token_cache["expires_at"] = now + ttl
            return token


async def _fetch_all_table_records(table_id: str, page_size: int = 500) -> list:
    """Đọc toàn bộ bản ghi từ bảng Lark Base có phân trang cursor (has_more / page_token)."""
    if not table_id or not LARK_APP_TOKEN:
        return []
    token = await get_tenant_access_token()
    if not token:
        return []

    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{LARK_APP_TOKEN}/tables/{table_id}/records"
    headers = {"Authorization": f"Bearer {token}"}
    all_items: list = []
    page_token: Optional[str] = None

    async with httpx.AsyncClient(timeout=20) as client:
        while True:
            params = {"page_size": str(page_size)}
            if page_token:
                params["page_token"] = page_token
            r = await client.get(url, headers=headers, params=params)
            body = r.json()
            if body.get("code") != 0:
                print(f"❌ [lark_api] List records error ({table_id}): code={body.get('code')} msg={body.get('msg')}")
                break
            data = body.get("data") or {}
            items = data.get("items") or []
            all_items.extend(items)
            if not data.get("has_more"):
                break
            page_token = data.get("page_token")
            if not page_token:
                break

    return all_items


# ============================================================
# HÀM CŨ - Dùng cho /chat (Web) và Zalo/Facebook
# ============================================================
async def add_record(data: dict):
    """Thêm bản ghi vào bảng chính của Lark Base (dùng cho Web/Zalo/Facebook)"""
    token = await get_tenant_access_token()
    if not token:
        return {"code": -1, "msg": "Missing Lark tenant access token"}
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{LARK_APP_TOKEN}/tables/{KNOWLEDGE_TABLE_ID}/records"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(url, json={"fields": data}, headers=headers)
        res = r.json()
        if res.get("code") != 0:
            print(f"❌ [lark_api] add_record error: code={res.get('code')} msg={res.get('msg')}")
        return res


# ============================================================
# HÀM MỚI - Dùng cho Telegram (Tạo hồ sơ khách hàng đầy đủ)
# ============================================================
async def create_customer_record(data) -> str | None:
    """
    Tạo bản ghi khách hàng mới trên Lark và trả về record_id
    để bot có thể cập nhật ảnh (Passport/Face/Exit stamp) vào đúng dòng sau này
    """
    if not CUSTOMER_TABLE_ID:
        print("⚠️ [lark_api] LARK_CUSTOMER_TABLE_ID chưa được cấu hình — bỏ qua tạo hồ sơ bảng khách hàng.")
        return None
    token = await get_tenant_access_token()
    if not token:
        return None
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{LARK_APP_TOKEN}/tables/{CUSTOMER_TABLE_ID}/records"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    fields = {}
    if hasattr(data, "ho_ten") and data.ho_ten:
        fields["Full Name"] = data.ho_ten
    if hasattr(data, "nam_sinh") and data.nam_sinh:
        fields["YOB"] = data.nam_sinh
    if hasattr(data, "quoc_tich") and data.quoc_tich:
        fields["Nationality"] = data.quoc_tich
    if hasattr(data, "loai_visa") and data.loai_visa:
        route = data.loai_visa
        if hasattr(data, "ngay_khoi_hanh") and data.ngay_khoi_hanh:
            route = f"{data.ngay_khoi_hanh} - {data.loai_visa}"
        fields["Route"] = route
    if hasattr(data, "diem_don") and data.diem_don:
        fields["Pickup"] = data.diem_don
    if hasattr(data, "ghe_chon") and data.ghe_chon:
        fields["Seat"] = data.ghe_chon

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(url, json={"fields": fields}, headers=headers)
            res = r.json()
            if res.get("code") != 0:
                print(f"❌ [lark_api] create_customer_record error: code={res.get('code')} msg={res.get('msg')}")
                return None
            return res.get("data", {}).get("record", {}).get("record_id")
    except Exception as e:
        print("Lỗi tạo Lark record:", e)
        return None


async def upload_image_to_lark(file_path: str) -> str | None:
    """Upload file ảnh lên Lark và trả về file_token để gán vào cột ảnh"""
    token = await get_tenant_access_token()
    if not token:
        return None
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{LARK_APP_TOKEN}/media/upload"
    headers = {"Authorization": f"Bearer {token}"}

    try:
        with open(file_path, "rb") as f:
            files = {"file": (os.path.basename(file_path), f, "image/jpeg")}
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.post(url, files=files, headers=headers)
                res = r.json()
                if res.get("code") != 0:
                    print(f"❌ [lark_api] upload_image_to_lark error: code={res.get('code')} msg={res.get('msg')}")
                    return None
                return res.get("data", {}).get("file_token")
    except Exception as e:
        print("Lỗi upload ảnh Lark:", e)
        return None


async def update_customer_image(record_id: str, field_name: str, file_token: str):
    """Cập nhật ảnh vào đúng cột (Passport / Face / Exit stamp) của bản ghi"""
    if not CUSTOMER_TABLE_ID:
        print("⚠️ [lark_api] LARK_CUSTOMER_TABLE_ID chưa được cấu hình — bỏ qua cập nhật ảnh.")
        return False
    token = await get_tenant_access_token()
    if not token:
        return False
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{LARK_APP_TOKEN}/tables/{CUSTOMER_TABLE_ID}/records/{record_id}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload = {"fields": {field_name: [{"file_token": file_token}]}}
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.put(url, json=payload, headers=headers)
            res = r.json()
            ok = r.status_code == 200 and res.get("code") == 0
            if not ok:
                print(f"❌ [lark_api] update_customer_image error ({field_name}): code={res.get('code')} msg={res.get('msg')}")
            else:
                print(f"✅ Cập nhật ảnh [{field_name}] lên Lark thành công.")
            return ok
    except Exception as e:
        print("Lỗi cập nhật ảnh Lark:", e)
        return False


async def get_knowledge_records():
    """Lấy toàn bộ tri thức từ Lark Base (có phân trang đầy đủ) để bot học hỏi"""
    try:
        items = await _fetch_all_table_records(KNOWLEDGE_TABLE_ID, page_size=500)
        return [
            {
                "cau_hoi": i.get("fields", {}).get("Question"),
                "cau_tra_loi": i.get("fields", {}).get("Answer"),
            }
            for i in items
            if i.get("fields", {}).get("Question") and i.get("fields", {}).get("Answer")
        ]
    except Exception as e:
        print("Lỗi lấy tri thức Lark:", e)
        return []


# ============================================================
# ORDER MANAGEMENT
# ============================================================
def _generate_order_id() -> str:
    """Sinh Order ID theo ngày giờ VN, chống trùng khi restart bằng SQLite sequence (+ suffix fallback)."""
    today = _now_vn().strftime("%d%m%y")
    try:
        from customer_memory import next_order_sequence
        seq = next_order_sequence(today)
        return f"{today}-{seq:04d}"
    except Exception as e:
        suffix = secrets.token_hex(2).upper()
        print(f"⚠️ [lark_api] Sequence fallback ({e}) -> {today}-{suffix}")
        return f"{today}-{suffix}"


# Auto-pricing table (fallback khi thiếu master_pricing.json)
PRICE_TABLE = {
    ("laos", "45"): 1_400_000,
    ("laos", "90"): 3_400_000,
    ("cambodia", "45"): 1_400_000,
    ("cambodia", "90"): 4_000_000,
}

VISAFREE_NATIONALITIES = [
    "russia", "russian", "nga",
    "korea", "korean", "han quoc", "south korea",
    "belarus", "belarusian",
    "thailand", "thai", "singapore", "malaysia", "indonesia",
    "philippines", "vietnam", "cambodia", "laos", "myanmar",
    "brunei",
]


def auto_price(nationality: str, route: str, lang: str = "") -> int:
    """Tính giá chuẩn 4 thị trường (en, ru, ko, ar) từ config/master_pricing.json."""
    market = _market_from_nationality(nationality, lang=lang)
    route_lower = (route or "").lower()
    pricing = _load_master_pricing()
    services = pricing.get("services") or {}

    def _pick(key: str, default_val: int) -> int:
        svc = services.get(key) or {}
        prices = svc.get("prices_vnd") or {}
        val = prices.get(market)
        if val is None:
            val = prices.get("en")
        return int(val) if val is not None else default_val

    if "fast track" in route_lower or "fasttrack" in route_lower or "airport" in route_lower:
        if "sgn" in route_lower or "han" in route_lower or "hcm" in route_lower or "hanoi" in route_lower:
            return _pick("fasttrack_sgn_han", 1_200_000)
        return _pick("fasttrack_vip_regional", 1_855_000)

    if "border assist" in route_lower or "rider" in route_lower:
        return _pick("border_assist_laos", 300_000)

    if "e-visa" in route_lower or "evisa" in route_lower:
        if "bus" not in route_lower and "visarun" not in route_lower and "visa run" not in route_lower:
            if "1h" in route_lower or "1 hour" in route_lower:
                return _pick("evisa_1h", 4_600_000)
            if "2h" in route_lower or "2 hour" in route_lower:
                return _pick("evisa_2h", 3_400_000)
            if "4h" in route_lower or "4 hour" in route_lower:
                return _pick("evisa_4h", 2_600_000)
            if "1d" in route_lower or "1 day" in route_lower:
                return _pick("evisa_1d", 2_200_000)
            if "2d" in route_lower or "2 day" in route_lower:
                return _pick("evisa_2d", 2_150_000)
            return _pick("evisa_3_5d", 1_810_000)

    is_danang = "da nang" in route_lower or "danang" in route_lower or "đà nẵng" in route_lower or "lao bao" in route_lower
    is_laos = is_danang or any(k in route_lower for k in ("laos", "lào", "bo y", "bo-y", "bờ y"))
    is_cambodia = any(k in route_lower for k in ("cambodia", "campuchia", "moc bai", "mộc bài"))
    is_90 = "90" in route_lower
    is_multi = "multi" in route_lower

    if is_danang:
        return _pick("visarun_dn_laobao_single" if is_90 else "visarun_dn_laobao_bus_only", 3_800_000 if is_90 else 950_000)

    if is_cambodia or not is_laos:
        if is_90 and is_multi:
            return _pick("visarun_nt_mocbai_multi", 6_000_000)
        if is_90 and ("+ cam" in route_lower or "cb visa" in route_lower or "cambodia visa" in route_lower):
            return _pick("visarun_nt_mocbai_single_cb", 5_000_000)
        if is_90:
            return _pick("visarun_nt_mocbai_single", 4_000_000)
        return _pick("visarun_nt_mocbai_bus_only", 1_400_000)

    if is_90:
        return _pick("visarun_nt_boy_single", 3_400_000 if market == "ru" else 4_000_000)
    return _pick("visarun_nt_boy_bus_only", 1_400_000)


async def create_order(data, channel: str = "Website", agent: str = "Direct") -> dict:
    """Tạo đơn hàng mới trong bảng Orders, trả về {order_id, record_id, price, ok, error}"""
    token = await get_tenant_access_token()
    order_id = _generate_order_id()
    route = getattr(data, "loai_visa", "") or ""
    dep_date = getattr(data, "ngay_khoi_hanh", "") or ""
    explicit_price = getattr(data, "gia_vnd", None)
    price = int(explicit_price) if explicit_price else auto_price(
        getattr(data, "quoc_tich", "") or "",
        route,
        lang=getattr(data, "ngon_ngu", "") or "",
    )

    if not token:
        return {"order_id": order_id, "record_id": None, "price": price, "ok": False, "error": "Missing Lark access token", "data": data}

    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{LARK_APP_TOKEN}/tables/{ORDERS_TABLE_ID}/records"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    name_parts = []
    if getattr(data, "ho_ten", None):
        name_parts.append(str(data.ho_ten))
    if getattr(data, "nam_sinh", None):
        name_parts.append(str(data.nam_sinh))
    full_name = " / ".join(name_parts) if name_parts else ""

    fields = {
        "Order ID": order_id,
        "Full Name": full_name,
        "Nationality": getattr(data, "quoc_tich", "") or "",
        "Route": route,
        "Departure Date": dep_date,
        "Pickup Point": getattr(data, "diem_don", "") or "",
        "Seat": getattr(data, "ghe_chon", "") or "",
        "Phone": getattr(data, "so_dien_thoai", "") or "",
        "Price (VND)": price,
        "Status": "PENDING",
        "Source Channel": channel,
        "Agent": agent or "Direct",
        "Created At": _now_vn().strftime("%Y-%m-%d %H:%M"),
    }
    note = getattr(data, "ghi_chu", "") or ""
    if note:
        fields["Payment Note"] = note

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(url, json={"fields": fields}, headers=headers)
            res = r.json()
            if r.status_code != 200 or res.get("code") != 0:
                err = f"Lark create_order failed: http={r.status_code} code={res.get('code')} msg={res.get('msg')}"
                print(f"❌ {err}")
                return {"order_id": order_id, "record_id": None, "price": price, "ok": False, "error": err, "data": data}
            record_id = res.get("data", {}).get("record", {}).get("record_id", "")
            return {"order_id": order_id, "record_id": record_id, "price": price, "ok": bool(record_id), "data": data}
    except Exception as e:
        print("Lỗi tạo Order Lark:", e)
        return {"order_id": order_id, "record_id": None, "price": price, "ok": False, "error": str(e), "data": data}


async def update_order_status(
    record_id: str,
    status: str,
    payment_note: str = ""
) -> bool:
    """Cập nhật trạng thái đơn hàng (PAID / CONFIRMED / CANCELLED)"""
    token = await get_tenant_access_token()
    if not token:
        return False
    url = (
        f"https://open.larksuite.com/open-apis/bitable/v1/apps/{LARK_APP_TOKEN}"
        f"/tables/{ORDERS_TABLE_ID}/records/{record_id}"
    )
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    fields = {"Status": status}
    if payment_note:
        fields["Payment Note"] = payment_note
    if status in ("PAID", "CONFIRMED"):
        fields["Confirmed At"] = _now_vn().strftime("%Y-%m-%d %H:%M")
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.put(url, json={"fields": fields}, headers=headers)
            res = r.json()
            ok = r.status_code == 200 and res.get("code") == 0
            if not ok:
                print(f"❌ [lark_api] update_order_status failed: http={r.status_code} code={res.get('code')} msg={res.get('msg')}")
            return ok
    except Exception as e:
        print("Lỗi update Order status:", e)
        return False


async def get_all_orders(status_filter: str | None = None) -> list:
    """Lấy toàn bộ danh sách đơn hàng từ Lark (có phân trang đầy đủ), lọc theo status nếu có."""
    try:
        items = await _fetch_all_table_records(ORDERS_TABLE_ID, page_size=500)
        orders = []
        for item in items:
            f = dict(item.get("fields") or {})
            f["_record_id"] = item.get("record_id", "")
            if status_filter and f.get("Status") != status_filter:
                continue
            orders.append(f)
        return orders
    except Exception as e:
        print("Lỗi get_all_orders:", e)
        return []


def _normalize_match_date(target_date: str | None) -> tuple[str, str, str]:
    """Chuẩn hóa target_date (DD/MM/YYYY, DD/MM, YYYY-MM-DD) -> (iso_ymd, dm_slash, dmy_slash)."""
    now_vn = _now_vn()
    if not target_date:
        return now_vn.strftime("%Y-%m-%d"), now_vn.strftime("%d/%m"), now_vn.strftime("%d/%m/%Y")

    s = str(target_date).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime("%Y-%m-%d"), dt.strftime("%d/%m"), dt.strftime("%d/%m/%Y")
        except ValueError:
            pass
    try:
        dt = datetime.strptime(s, "%d/%m").replace(year=now_vn.year)
        return dt.strftime("%Y-%m-%d"), dt.strftime("%d/%m"), dt.strftime("%d/%m/%Y")
    except ValueError:
        return s, s, s


async def get_daily_harvest_report(target_date: str | None = None) -> dict:
    """
    Tổng hợp báo cáo thu hoạch trong ngày từ bảng Orders của Lark Base.
    Hỗ trợ cả định dạng Created At kiểu 'YYYY-MM-DD HH:MM' và legacy 'DD/MM/YYYY'.
    """
    iso_ymd, dm_slash, dmy_slash = _normalize_match_date(target_date)
    orders = await get_all_orders()

    day_orders = []
    for o in orders:
        created_at = str(o.get("Created At", "") or "").strip()
        if (
            created_at.startswith(iso_ymd)
            or iso_ymd in created_at
            or dmy_slash in created_at
            or dm_slash in created_at
        ):
            day_orders.append(o)

    total = len(day_orders)
    paid = [o for o in day_orders if o.get("Status") == "PAID"]
    pending = [o for o in day_orders if o.get("Status") == "PENDING"]
    cancelled = [o for o in day_orders if o.get("Status") == "CANCELLED"]
    total_revenue = sum(int(o.get("Price (VND)", 0) or 0) for o in paid)

    lines = [
        f"📊 **BÁO CÁO THU HOẠCH NGÀY {dmy_slash}**",
        "─" * 30,
        f"📝 Tổng đơn trong ngày: **{total}**",
        f"✅ Đã thu tiền: **{len(paid)}** đơn",
        f"⏳ Chưa xác nhận: **{len(pending)}** đơn",
        f"❌ Đã huỷ: **{len(cancelled)}** đơn",
        f"💰 Doanh thu đã thu: **{total_revenue:,} VND**",
        "─" * 30,
    ]

    if day_orders:
        lines.append("📄 **CHI TIẾT TỪNG ĐƠN:**")
        for i, o in enumerate(day_orders, 1):
            status_icon = "✅" if o.get("Status") == "PAID" else ("❌" if o.get("Status") == "CANCELLED" else "⏳")
            name = o.get("Full Name", "?") or "?"
            route = o.get("Route", "?") or "?"
            seat = o.get("Seat", "?") or "?"
            pickup = o.get("Pickup Point", "?") or "?"
            channel = o.get("Source Channel", "?") or "?"
            price = int(o.get("Price (VND)", 0) or 0)
            lines.append(
                f"{i}. {status_icon} [{o.get('Order ID', '')}] {name}\n"
                f"   🚌 {route} | 💺 Ghế: {seat} | 📍 {pickup}\n"
                f"   📲 {channel} | 💰 {price:,} VND"
            )
    else:
        lines.append("👋 Chưa có đơn nào trong ngày hôm nay.")

    return {
        "total_orders": total,
        "paid_orders": len(paid),
        "pending_orders": len(pending),
        "cancelled_orders": len(cancelled),
        "total_revenue": total_revenue,
        "breakdown": day_orders,
        "report_text": "\n".join(lines),
    }
