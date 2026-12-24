import base64
import datetime
import json
import logging
import os
import pathlib
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid

import generate_pnl_report as engine
import shared_nav_ui as nav_ui

BASE_DIR = pathlib.Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "output"
UPLOAD_DIR = OUT_DIR / "uploads"
VOUCHERS_FILE = OUT_DIR / "vouchers_log.json"
OUT_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))
FIN_01_TABLE_ID = "tbl2n7fUDK9dH6DO"

OPEX_ONLY_CATEGORIES = {
    "Thuê văn phòng", "Điện nước", "Nước uống", "Hoa",
    "Văn phòng phẩm", "Ăn ca nhân viên", "Marketing / Ads", "Chi phí khác",
}
COGS_CATEGORIES = {
    "Thanh toán Lệ phí EV VN thực tế", "Thanh toán Lệ phí Visa Cam thực tế", "Thanh toán tiền xe Bus", "Xe Bus/Taxi có HĐ", "Phí đẩy E-visa",
}
BUS_CATEGORIES = {
    "Thanh toán tiền xe Bus", "Xe Bus/Taxi có HĐ",
}
INCOME_CATEGORIES = {
    "Thu tiền khách",
    "Thu đặt cọc Bảo mẫu",
    "Thu thanh toán đủ Bảo mẫu",
    "Thu tiền dịch vụ Bảo mẫu (Standard / VIP)",
    "Thu tiền đặt cọc Bảo mẫu (30%)",
    "Thu phụ phí Bảo mẫu (Đêm / Resort / >2 bé)",
    "Thu khác",
}
BSV_INCOME_CATEGORIES = {
    "Thu đặt cọc Bảo mẫu",
    "Thu thanh toán đủ Bảo mẫu",
    "Thu tiền dịch vụ Bảo mẫu (Standard / VIP)",
    "Thu tiền đặt cọc Bảo mẫu (30%)",
    "Thu phụ phí Bảo mẫu (Đêm / Resort / >2 bé)",
}
BSV_EXPENSE_CATEGORIES = {
    "Lương bảo mẫu",
    "Tiền đi lại bảo mẫu",
    "Ăn ca bảo mẫu",
    "Thưởng thêm bảo mẫu",
    "Chi bảo mẫu khác",
}
BSV_ALL_CATEGORIES = BSV_INCOME_CATEGORIES | BSV_EXPENSE_CATEGORIES
BSV_LEDGER_TABLE_NAME = "FIN_06_Thu_Chi_Bao_Mau"
BSV_LEDGER_TABLE_ID = "tblpi2Qol68ZhAWM"
BSV_LEDGER_APP_TOKEN = "JIUZwOYhjicckYknQ2ajuCFUpsb"
_BSV_TBL_CACHE = {"table_id": BSV_LEDGER_TABLE_ID}
BALANCE_CATEGORY = "Cập nhật số dư tài khoản"
BALANCE_TABLE_NAME = "FIN_03_So_Du_Thuc_Te"
WALLET_OPTIONS = [
    "VCB Babysitter (1056275448)",
    "BIDV Cá nhân (8836142054)",
    "Quỹ Tiền mặt VP 21 Phan Vinh",
]

_LOG = logging.getLogger("voucher_portal")
_VOUCHER_LOCK = threading.Lock()
# Set when the on-disk ledger failed to parse; save_vouchers() refuses to write while set.
_VOUCHER_CORRUPT_SIG = None      # (size, mtime_ns) of the corrupt file version
_VOUCHER_CORRUPT_BACKUP = None   # path of the timestamped backup copy

_CUST_CACHE = {"ts": 0.0, "items": []}
_BAL_CACHE = {"ts": 0.0, "table_id": None, "entries": []}


def _file_signature(path):
    try:
        st = path.stat()
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _backup_corrupt_ledger_locked(reason):
    """Must be called with _VOUCHER_LOCK held. Backs up the corrupt ledger once per file version."""
    global _VOUCHER_CORRUPT_BACKUP, _VOUCHER_CORRUPT_SIG
    sig = _file_signature(VOUCHERS_FILE)
    if sig is not None and sig == _VOUCHER_CORRUPT_SIG and _VOUCHER_CORRUPT_BACKUP:
        return _VOUCHER_CORRUPT_BACKUP
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = VOUCHERS_FILE.with_name(f"{VOUCHERS_FILE.name}.corrupt.{stamp}")
    n = 1
    while backup.exists():
        backup = VOUCHERS_FILE.with_name(f"{VOUCHERS_FILE.name}.corrupt.{stamp}_{n}")
        n += 1
    try:
        shutil.copy2(str(VOUCHERS_FILE), str(backup))
        _VOUCHER_CORRUPT_BACKUP = str(backup)
    except Exception as e:
        _LOG.critical("Could not back up corrupt vouchers ledger %s: %s", VOUCHERS_FILE, e)
        _VOUCHER_CORRUPT_BACKUP = _VOUCHER_CORRUPT_BACKUP or "(backup failed)"
    _VOUCHER_CORRUPT_SIG = sig
    _LOG.critical(
        "Vouchers ledger %s is CORRUPT (%s). Backup: %s. Writes are BLOCKED until the file is restored.",
        VOUCHERS_FILE, reason, _VOUCHER_CORRUPT_BACKUP,
    )
    return _VOUCHER_CORRUPT_BACKUP


def is_vouchers_ledger_corrupt():
    return _VOUCHER_CORRUPT_SIG is not None


def load_vouchers():
    """Read the vouchers ledger.

    On a corrupt file this does NOT raise (read paths keep working and see an empty
    list), but it backs the file up as `<name>.corrupt.<YYYYMMDD_HHMMSS>`, logs CRITICAL and
    flags the ledger so save_vouchers() refuses to overwrite it.
    """
    global _VOUCHER_CORRUPT_SIG, _VOUCHER_CORRUPT_BACKUP
    if not VOUCHERS_FILE.exists():
        with _VOUCHER_LOCK:
            _VOUCHER_CORRUPT_SIG = None
            _VOUCHER_CORRUPT_BACKUP = None
        return []
    reason = ""
    try:
        data = json.loads(VOUCHERS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            if _VOUCHER_CORRUPT_SIG is not None:
                with _VOUCHER_LOCK:
                    _LOG.warning("Vouchers ledger %s parses again; write block lifted.", VOUCHERS_FILE)
                    _VOUCHER_CORRUPT_SIG = None
                    _VOUCHER_CORRUPT_BACKUP = None
            return data
        reason = f"top-level JSON is {type(data).__name__}, expected list"
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        reason = f"{type(e).__name__}: {e}"
    except OSError as e:
        # Transient read error: do not mark corrupt, but don't pretend it's empty-and-safe either.
        _LOG.error("Could not read vouchers ledger %s: %s", VOUCHERS_FILE, e)
        raise
    with _VOUCHER_LOCK:
        _backup_corrupt_ledger_locked(reason)
    return []


def save_vouchers(items):
    if _VOUCHER_CORRUPT_SIG is not None:
        raise RuntimeError("Refusing to overwrite corrupted vouchers ledger; restore from backup first.")
    payload = json.dumps(items, ensure_ascii=False, indent=2)
    with _VOUCHER_LOCK:
        # Defence in depth: never clobber an on-disk ledger that fails to parse,
        # even if load_vouchers() was not called first in this process.
        if VOUCHERS_FILE.exists():
            try:
                existing = json.loads(VOUCHERS_FILE.read_text(encoding="utf-8"))
                bad = None if isinstance(existing, list) else f"top-level JSON is {type(existing).__name__}"
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                bad = f"{type(e).__name__}: {e}"
            if bad:
                _backup_corrupt_ledger_locked(bad)
                raise RuntimeError("Refusing to overwrite corrupted vouchers ledger; restore from backup first.")
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=str(VOUCHERS_FILE.parent), delete=False, suffix=".tmp",
                prefix=VOUCHERS_FILE.name + ".",
            ) as f:
                tmp_path = f.name
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, VOUCHERS_FILE)
            tmp_path = None
        finally:
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass


def _safe_filename(name):
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", name or "chung_tu.jpg")
    return cleaned[-60:]


def _normalize_tx_type(tx_type, category):
    """Khóa chặt logic kế toán: tự động xác định Thu / Chi / Số dư trực tiếp từ Hạng mục."""
    if category == BALANCE_CATEGORY:
        return "SoDu"
    if category in INCOME_CATEGORIES:
        return "Thu"
    if category in COGS_CATEGORIES or category in OPEX_ONLY_CATEGORIES or category in BSV_EXPENSE_CATEGORIES:
        return "Chi"
    if str(tx_type) == "SoDu":
        return "SoDu"
    return "Thu" if str(tx_type) == "Thu" else "Chi"


def _parse_optional_balance(val):
    if val is None:
        return None
    s = str(val).strip().replace(",", "").replace(" ", "")
    if s == "":
        return None
    try:
        return float(s)
    except Exception:
        return None


def _resolve_or_create_balance_table(token):
    """Tìm hoặc tự tạo bảng FIN_03_So_Du_Thuc_Te trên Lark Base HR_Va_Tai_Chinh để lưu lịch sử số dư bền vững."""
    if _BAL_CACHE.get("table_id"):
        return _BAL_CACHE["table_id"]
    tmap = engine.list_lark_tables(token, engine.HR_FIN_APP_TOKEN)
    if BALANCE_TABLE_NAME in tmap:
        _BAL_CACHE["table_id"] = tmap[BALANCE_TABLE_NAME][1]
        return _BAL_CACHE["table_id"]

    payload = {
        "table": {
            "name": BALANCE_TABLE_NAME,
            "default_view_name": "Lịch sử Số dư Thực tế",
            "fields": [
                {"field_name": "Ngày (YYYY-MM-DD)", "type": 1},
                {"field_name": "Thời điểm", "type": 1},
                {"field_name": "Tài khoản / Quỹ", "type": 1},
                {"field_name": "Số dư hiện tại (VNĐ)", "type": 2},
                {"field_name": "Người nhập", "type": 1},
                {"field_name": "Hạng mục", "type": 1},
                {"field_name": "Loại", "type": 1},
                {"field_name": "Số tiền GD (VNĐ)", "type": 2},
                {"field_name": "Voucher ID", "type": 1},
                {"field_name": "Ghi chú", "type": 1},
            ],
        }
    }
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{BSV_LEDGER_APP_TOKEN}/tables"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.loads(r.read().decode("utf-8"))
    if res.get("code") == 0:
        tid = (res.get("data") or {}).get("table_id")
        if tid:
            _BAL_CACHE["table_id"] = tid
            return tid
    return None


def _try_push_balance_lark(v):
    """Đẩy snapshot số dư thực tế lên bảng FIN_03_So_Du_Thuc_Te trên Lark Base (không mất dữ liệu khi Render khởi động lại)."""
    bal = v.get("current_balance")
    if bal is None:
        return ""
    try:
        token = engine.get_lark_token()
        tbl_id = _resolve_or_create_balance_table(token)
        if not tbl_id:
            return "Đã lưu số dư nội bộ"
        payload = {
            "fields": {
                "Ngày (YYYY-MM-DD)": str(v.get("date") or "")[:10],
                "Thời điểm": str(v.get("created_at") or ""),
                "Tài khoản / Quỹ": str(v.get("wallet") or ""),
                "Số dư hiện tại (VNĐ)": float(bal),
                "Người nhập": str(v.get("staff") or ""),
                "Hạng mục": str(v.get("category") or ""),
                "Loại": str(v.get("tx_type") or ""),
                "Số tiền GD (VNĐ)": float(v.get("amount") or 0),
                "Voucher ID": str(v.get("id") or ""),
                "Ghi chú": str(v.get("note") or ""),
            }
        }
        url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.HR_FIN_APP_TOKEN}/tables/{tbl_id}/records"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.loads(r.read().decode("utf-8"))
        if res.get("code") == 0:
            rid = ((res.get("data") or {}).get("record") or {}).get("record_id", "")
            if rid:
                v["balance_lark_ref"] = {
                    "app_token": engine.HR_FIN_APP_TOKEN,
                    "table_id": tbl_id,
                    "record_id": rid,
                }
            _BAL_CACHE["ts"] = 0.0
            return "Đã đẩy số dư lên Lark FIN_03"
        return "Đã lưu số dư nội bộ"
    except Exception:
        return "Đã lưu số dư nội bộ"


def _rollback_balance_lark_ref(v):
    ref = v.get("balance_lark_ref") or {}
    rid = ref.get("record_id")
    if not rid:
        return
    try:
        token = engine.get_lark_token()
        app_tok = ref.get("app_token") or engine.HR_FIN_APP_TOKEN
        tbl_id = ref.get("table_id") or _BAL_CACHE.get("table_id")
        if not tbl_id:
            return
        url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{app_tok}/tables/{tbl_id}/records/{rid}"
        req = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="DELETE",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            r.read()
        _BAL_CACHE["ts"] = 0.0
    except Exception:
        pass


def get_all_balance_entries(force_refresh=False):
    """Hợp nhất lịch sử Số dư hiện tại từ Lark Base (FIN_03_So_Du_Thuc_Te) và kho nội bộ (vouchers_log.json)."""
    now = time.time()
    lark_entries = []
    if not force_refresh and _BAL_CACHE["entries"] and (now - _BAL_CACHE["ts"] < 30):
        lark_entries = list(_BAL_CACHE["entries"])
    else:
        try:
            token = engine.get_lark_token()
            tmap = engine.list_lark_tables(token, engine.HR_FIN_APP_TOKEN)
            if BALANCE_TABLE_NAME in tmap:
                tid = tmap[BALANCE_TABLE_NAME][1]
                _BAL_CACHE["table_id"] = tid
                recs = engine.fetch_all_records(token, tid, engine.HR_FIN_APP_TOKEN)
                for rec in recs:
                    f = rec.get("fields", {})
                    dt = engine.to_str(f.get("Ngày (YYYY-MM-DD)"))[:10]
                    wallet = engine.to_str(f.get("Tài khoản / Quỹ")).strip()
                    raw_bal = f.get("Số dư hiện tại (VNĐ)")
                    if not dt or not wallet or raw_bal is None or raw_bal == "":
                        continue
                    bal = engine.to_num(raw_bal)
                    vid = engine.to_str(f.get("Voucher ID")).strip() or rec.get("record_id", "")
                    created_at = engine.to_str(f.get("Thời điểm")).strip() or f"{dt} 00:00:00"
                    lark_entries.append({
                        "id": vid,
                        "date": dt,
                        "ym": dt[:7],
                        "created_at": created_at,
                        "wallet": wallet,
                        "balance": bal,
                        "staff": engine.to_str(f.get("Người nhập")).strip(),
                        "category": engine.to_str(f.get("Hạng mục")).strip(),
                        "tx_type": engine.to_str(f.get("Loại")).strip(),
                        "amount": engine.to_num(f.get("Số tiền GD (VNĐ)")),
                        "note": engine.to_str(f.get("Ghi chú")).strip(),
                    })
                _BAL_CACHE["entries"] = lark_entries
                _BAL_CACHE["ts"] = now
        except Exception:
            lark_entries = list(_BAL_CACHE.get("entries") or [])

    merged_by_key = {}
    for e in lark_entries:
        key = e.get("id") or f"{e['date']}|{e['created_at']}|{e['wallet']}"
        merged_by_key[key] = e

    for v in load_vouchers():
        bal = v.get("current_balance")
        if bal is None:
            continue
        dt = str(v.get("date") or "")[:10]
        wallet = str(v.get("wallet") or "").strip()
        if not dt or not wallet:
            continue
        vid = str(v.get("id") or "")
        key = vid or f"{dt}|{v.get('created_at', '')}|{wallet}"
        merged_by_key[key] = {
            "id": vid,
            "date": dt,
            "ym": dt[:7],
            "created_at": str(v.get("created_at") or f"{dt} 00:00:00"),
            "wallet": wallet,
            "balance": float(bal),
            "staff": str(v.get("staff") or "").strip(),
            "category": str(v.get("category") or "").strip(),
            "tx_type": str(v.get("tx_type") or "").strip(),
            "amount": float(v.get("amount") or 0),
            "note": str(v.get("note") or "").strip(),
        }

    entries = list(merged_by_key.values())
    entries.sort(key=lambda x: (x.get("date") or "", x.get("created_at") or "", x.get("id") or ""))
    return entries


def get_latest_balances_by_wallet(entries=None):
    if entries is None:
        entries = get_all_balance_entries()
    latest = {}
    for e in entries:
        latest[e["wallet"]] = e
    return latest


def get_quick_customers(force_refresh=False):
    """Lấy danh sách 60 khách gần nhất trên 'Khách ngoài sổ' (xếp ngày mới nhất trên cùng) để chọn nhanh không cần gõ tay."""
    now = time.time()
    if not force_refresh and _CUST_CACHE["items"] and (now - _CUST_CACHE["ts"] < 60):
        return _CUST_CACHE["items"]
    try:
        token = engine.get_lark_token()
        recs = engine.fetch_all_records(token, engine.TABLE_OFFBOOK_ID, engine.APP_TOKEN)
        rows = []
        for idx, rec in enumerate(recs):
            f = rec.get("fields", {})
            name = engine.to_str(f.get("Họ và tên") or f.get("Tên khách (Name)")).strip()
            if not name:
                continue
            ts_ev = f.get("Event date") or f.get("Event Date") or 0
            ts_acc = f.get("Accounting date") or f.get("Accounting Date") or 0
            ts_ev = float(ts_ev) if isinstance(ts_ev, (int, float)) else 0.0
            ts_acc = float(ts_acc) if isinstance(ts_acc, (int, float)) else 0.0
            latest_ts = max(ts_ev, ts_acc)
            dt_str = engine.to_date_str(latest_ts) if latest_ts else ""
            rev = engine.to_num(f.get("Sales revenue"))
            ev_fee = engine.to_num(f.get("Lệ phí EV VN thực tế"))
            cam_fee = engine.to_num(f.get("Lệ phí Visa Cam thực tế"))
            status = engine.to_str(f.get("Transaction status")).strip()
            has_thu = bool(f.get("Xác nhận THU"))
            has_ev = bool(f.get("Xác nhận thanh toán EV"))
            has_cam = bool(f.get("Xác nhận thanh toán Visa Cam"))
            rows.append({
                "record_id": rec.get("record_id", ""),
                "name": name,
                "date": dt_str,
                "ts": latest_ts,
                "idx": idx,
                "rev": rev,
                "ev_fee": ev_fee,
                "cam_fee": cam_fee,
                "status": status,
                "has_thu": has_thu,
                "has_ev": has_ev,
                "has_cam": has_cam,
            })
        rows.sort(key=lambda x: (x["ts"], x["idx"]), reverse=True)
        out = [{k: v for k, v in r.items() if k not in ("ts", "idx")} for r in rows[:80]]
        _CUST_CACHE["ts"] = now
        _CUST_CACHE["items"] = out
        return out
    except Exception:
        return _CUST_CACHE["items"] or []


_REAL_APP_TOKEN_CACHE = {}


def _resolve_bitable_app_token(token, app_or_wiki_token):
    """Giải mã Wiki token (VD: JIUZwOYh...) sang Bitable app_token thực (QIdAbCje...) để upload_all không bị lỗi 1061044."""
    key = str(app_or_wiki_token or "").strip()
    if not key:
        return key
    if key in _REAL_APP_TOKEN_CACHE:
        return _REAL_APP_TOKEN_CACHE[key]
    try:
        u = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{key}"
        req = urllib.request.Request(u, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=12) as r:
            res = json.loads(r.read().decode("utf-8"))
        real_tok = ((res.get("data") or {}).get("app") or {}).get("app_token")
        if real_tok:
            _REAL_APP_TOKEN_CACHE[key] = real_tok
            return real_tok
    except Exception:
        pass
    return key


def _upload_lark_bitable_media(token, app_token, filename, raw_bytes):
    """Upload file/ảnh lên Lark Drive để gắn vào cột Attachment (Type 17) của Bitable."""
    real_app_token = _resolve_bitable_app_token(token, app_token)
    boundary = "----EasyTripBoundary" + uuid.uuid4().hex[:12]
    parts = []

    def add_field(name, val):
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n".encode("utf-8"))

    add_field("file_name", filename)
    add_field("parent_type", "bitable_image")
    add_field("parent_node", real_app_token)
    add_field("size", str(len(raw_bytes)))
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8") + raw_bytes + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    url = "https://open.larksuite.com/open-apis/drive/v1/medias/upload_all"
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Content-Length": str(len(body)),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as r:
        res = json.loads(r.read().decode("utf-8"))
    if res.get("code") == 0:
        return res["data"]["file_token"]
    raise RuntimeError(f"Upload media err: {res}")


def _find_all_latest_matching_records(recs, note_text, amount, amt_field="Sales revenue", preferred_record_ids=None):
    """
    Hỗ trợ 1 bill thanh toán cho NHÓM nhiều khách (2, 3, 4... người):
    - Nếu nhân viên chọn sẵn nhiều khách trong ô Chọn nhanh (preferred_record_ids) -> trả về đúng tất cả các dòng đó.
    - Nếu nhân viên dán nội dung booking (VD: Arsenii Krasheninnikov + Anna Sachik) vào Ghi chú ->
      tự động quét TẤT CẢ các khách có tên trong Ghi chú, mỗi khách lấy đúng dòng Event date MỚI NHẤT!
    """
    preferred_ids = [x for x in (preferred_record_ids or []) if x]
    if preferred_ids:
        id_set = set(preferred_ids)
        picked = [rec for rec in recs if rec.get("record_id") in id_set]
        if picked:
            return picked

    note_l = (note_text or "").lower()
    # Gom theo từng tên khách riêng biệt -> mỗi tên khách chỉ giữ dòng Event date MỚI NHẤT
    best_by_name = {}
    fallback_candidates = []
    for idx, rec in enumerate(recs):
        f = rec.get("fields", {})
        cname_raw = engine.to_str(f.get("Họ và tên") or f.get("Tên khách (Name)")).strip()
        cname = cname_raw.lower()
        if not cname or len(cname) < 3:
            continue
        crev = engine.to_num(f.get(amt_field))
        ts_ev = f.get("Event date") or f.get("Event Date") or 0
        ts_acc = f.get("Accounting date") or f.get("Accounting Date") or 0
        ts_ev = float(ts_ev) if isinstance(ts_ev, (int, float)) else 0.0
        ts_acc = float(ts_acc) if isinstance(ts_acc, (int, float)) else 0.0
        latest_ts = max(ts_ev, ts_acc)

        # Khớp chính xác cả họ tên (hoặc đủ >= 2 từ dài >= 4 ký tự trong cùng tên khách)
        words = [w for w in re.split(r"[\s/,-]+", cname) if len(w) >= 4]
        full_match = cname in note_l
        multi_word_match = len(words) >= 2 and all(w in note_l for w in words)

        if full_match or multi_word_match:
            prev = best_by_name.get(cname)
            if prev is None or (latest_ts, idx) > (prev[0], prev[1]):
                best_by_name[cname] = (latest_ts, idx, rec)
        else:
            score = 0
            if any(w in note_l for w in words):
                score += 5
            if amount > 0 and crev > 0 and abs(crev - amount) < 1000:
                score += 3
            if score >= 5:
                fallback_candidates.append((score, latest_ts, idx, rec))

    if best_by_name:
        matched = sorted(best_by_name.values(), key=lambda x: (x[0], x[1]), reverse=True)
        return [m[2] for m in matched]

    if fallback_candidates:
        fallback_candidates.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
        return [fallback_candidates[0][3]]
    return []


def _load_disk_files_from_voucher(v):
    """Đọc lại file đã lưu trên ổ đĩa của phiếu để phục vụ Sửa hoặc Đẩy lại Lark."""
    disk_files = []
    for fobj in v.get("files") or []:
        url = fobj.get("url") or ""
        fname = pathlib.Path(url).name
        fpath = UPLOAD_DIR / fname
        if fpath.exists() and fpath.is_file():
            disk_files.append((fobj.get("name") or fname, fpath.read_bytes()))
    return disk_files


def _resolve_or_create_offbook_att_col(token, col_name):
    """Tìm hoặc tự tạo cột Attachment (Type 17) trên bảng 'Khách ngoài sổ' nếu chưa tồn tại."""
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.APP_TOKEN}/tables/{engine.TABLE_OFFBOOK_ID}/fields?page_size=100"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        res = json.loads(r.read().decode("utf-8"))
    items = (res.get("data") or {}).get("items") or []
    for f in items:
        fname = f.get("field_name", "")
        if f.get("type") == 17 and fname.strip().lower() == col_name.strip().lower():
            return fname
    create_url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.APP_TOKEN}/tables/{engine.TABLE_OFFBOOK_ID}/fields"
    creq = urllib.request.Request(
        create_url,
        data=json.dumps({"field_name": col_name, "type": 17}, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(creq, timeout=15) as r:
        cres = json.loads(r.read().decode("utf-8"))
    if cres.get("code") == 0:
        return col_name
    return col_name


def _try_attach_to_offbook_column(v, saved_disk_files, target_col, amt_field="Sales revenue", write_amount_field=None, auto_create_att_col=False, replace_existing_att=False):
    """Tìm đúng dòng MỚI NHẤT của 1 hoặc NHÓM nhiều khách trên 'Khách ngoài sổ', gắn (hoặc ghi đè) ảnh vào target_col và (nếu yêu cầu) tự ghi số tiền thực tế vào cột số."""
    if not saved_disk_files and not write_amount_field:
        return f"Lưu kho nội bộ (chưa có ảnh đính kèm để đẩy vào '{target_col}')"
    try:
        token = engine.get_lark_token()
        recs = engine.fetch_all_records(token, engine.TABLE_OFFBOOK_ID, engine.APP_TOKEN)
        pref_ids = v.get("lark_record_ids") or ([v["lark_record_id"]] if v.get("lark_record_id") else [])
        matched_recs = _find_all_latest_matching_records(
            recs,
            v.get("note"),
            float(v.get("amount") or 0),
            amt_field=amt_field,
            preferred_record_ids=pref_ids,
        )

        if not matched_recs:
            return "Lưu kho nội bộ (không tìm thấy tên khách khớp trên Khách ngoài sổ — hãy chọn khách ở ô Chọn nhanh)"

        if auto_create_att_col and saved_disk_files:
            target_col = _resolve_or_create_offbook_att_col(token, target_col)

        # Upload mỗi ảnh 1 lần lên Lark Drive rồi gắn chung file_token cho tất cả các khách trong nhóm
        file_tokens = []
        for fname, raw_bytes in (saved_disk_files or []):
            ftok = _upload_lark_bitable_media(token, engine.APP_TOKEN, fname, raw_bytes)
            file_tokens.append({"file_token": ftok})

        total_amt = float(v.get("amount") or 0)
        per_pax_amt = round(total_amt / len(matched_recs)) if (write_amount_field and total_amt > 0 and matched_recs) else None

        attached_labels = []
        attached_rec_ids = []
        for rec in matched_recs:
            update_fields = {}
            if file_tokens:
                if replace_existing_att:
                    merged = list(file_tokens)
                else:
                    existing_att = rec.get("fields", {}).get(target_col)
                    merged = [{"file_token": x["file_token"]} for x in existing_att if isinstance(x, dict) and x.get("file_token")] if isinstance(existing_att, list) else []
                    merged.extend(file_tokens)
                update_fields[target_col] = merged
            if write_amount_field and per_pax_amt is not None:
                update_fields[write_amount_field] = per_pax_amt
            if not update_fields:
                continue

            rec_id = rec["record_id"]
            matched_name = engine.to_str(rec.get("fields", {}).get("Họ và tên"))
            matched_dt = engine.to_date_str(rec.get("fields", {}).get("Event date") or rec.get("fields", {}).get("Accounting date"))
            url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.APP_TOKEN}/tables/{engine.TABLE_OFFBOOK_ID}/records/{rec_id}"
            req = urllib.request.Request(
                url,
                data=json.dumps({"fields": update_fields}, ensure_ascii=False).encode("utf-8"),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                method="PUT",
            )
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.loads(r.read().decode("utf-8"))
            if res.get("code") == 0:
                attached_labels.append(f"{matched_name} ({matched_dt})")
                attached_rec_ids.append(rec_id)

        if attached_labels:
            _CUST_CACHE["ts"] = 0.0
            v["lark_refs"] = {
                "mode": "offbook_attach",
                "app_token": engine.APP_TOKEN,
                "table_id": engine.TABLE_OFFBOOK_ID,
                "target_col": target_col,
                "record_ids": attached_rec_ids,
                "file_tokens": [x["file_token"] for x in file_tokens],
                "write_amount_field": write_amount_field or "",
            }
            amt_note = f" & ghi {per_pax_amt:,}đ vào '{write_amount_field}'".replace(",", ".") if (write_amount_field and per_pax_amt is not None) else ""
            img_verb = "ghi đè ảnh" if replace_existing_att else "gắn ảnh"
            img_note = f"{img_verb} vào '{target_col}'" if file_tokens else "cập nhật"
            return f"Đã {img_note}{amt_note} cho {len(attached_labels)} khách: {', '.join(attached_labels)}"
        return f"Lưu kho nội bộ (Lark không cập nhật được cột '{target_col}')"
    except urllib.error.HTTPError as e:
        return f"Lưu kho nội bộ (Lark HTTP {e.code} — kiểm tra cột '{target_col}' & quyền Edit trên Base Data)"
    except Exception as e:
        return f"Lưu kho nội bộ ({str(e)[:70]})"


def _extract_dates_from_text(text, default_year=None):
    """Trích xuất tất cả các ngày (VD: '26/11 và 28/11', '26.11 va 28.11', '2026-11-26') thành danh sách 'YYYY-MM-DD'."""
    if not text:
        return []
    year_fallback = int(default_year or datetime.datetime.now(VN_TZ).year)
    found = set()
    # Dạng YYYY-MM-DD hoặc YYYY/MM/DD
    for y, m, d in re.findall(r"\b(20\d{2})[-/.](\d{1,2})[-/.](\d{1,2})\b", text):
        try:
            found.add(datetime.date(int(y), int(m), int(d)).strftime("%Y-%m-%d"))
        except ValueError:
            pass
    # Dạng DD/MM/YYYY hoặc DD.MM.YYYY
    for d, m, y in re.findall(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](20\d{2})\b", text):
        try:
            found.add(datetime.date(int(y), int(m), int(d)).strftime("%Y-%m-%d"))
        except ValueError:
            pass
    # Dạng DD/MM hoặc DD.MM (không đứng trước /YYYY)
    for d, m in re.findall(r"(?<!\d)(\d{1,2})[/.](\d{1,2})(?![/.\d])", text):
        di, mi = int(d), int(m)
        if 1 <= di <= 31 and 1 <= mi <= 12:
            try:
                found.add(datetime.date(year_fallback, mi, di).strftime("%Y-%m-%d"))
            except ValueError:
                pass
    return sorted(found)


def _find_bus_records_by_dates(recs, target_dates):
    """Lọc toàn bộ khách có sử dụng xe buýt + cột 'Ghế (Seat)' có dữ liệu + Event date thuộc danh sách ngày."""
    date_set = set(target_dates or [])
    if not date_set:
        return []
    matched = []
    for rec in recs:
        f = rec.get("fields", {})
        ev_dt = engine.to_date_str(f.get("Event date") or f.get("Event Date"))
        if ev_dt not in date_set:
            continue
        seat = engine.to_str(f.get("Ghế (Seat)")).strip()
        if not seat:
            continue
        lien_hung = engine.to_num(f.get("Liên Hưng Bus") or f.get("Liên Hưng / Hải Tuấn"))
        bus_taxi = engine.to_num(f.get("Bus / Taxi"))
        svc = engine.to_str(f.get("Loại dịch vụ (type)")).lower()
        # Có ghế ngồi + không phải miễn phí baby (trừ khi có tính tiền xe)
        if lien_hung > 0 or bus_taxi > 0 or "baby free" not in svc:
            matched.append(rec)
    return matched


def _resolve_or_create_bus_att_col(token):
    """Tìm cột Attachment cho tiền xe trên 'Khách ngoài sổ' (hoặc tự tạo cột 'Xác nhận thanh toán Bus' nếu có quyền)."""
    preferred_names = (
        "Xác nhận thanh toán Bus",
        "Xác nhận thanh toán xe",
        "Xác nhận xe Bus",
        "Xác nhận Bus",
    )
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.APP_TOKEN}/tables/{engine.TABLE_OFFBOOK_ID}/fields?page_size=100"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        res = json.loads(r.read().decode("utf-8"))
    items = (res.get("data") or {}).get("items") or []
    for f in items:
        fname = f.get("field_name", "")
        if f.get("type") == 17 and fname.lower() in {n.lower() for n in preferred_names}:
            return fname
    # Thử tự tạo cột 'Xác nhận thanh toán Bus' (Type 17 = Attachment)
    create_url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.APP_TOKEN}/tables/{engine.TABLE_OFFBOOK_ID}/fields"
    creq = urllib.request.Request(
        create_url,
        data=json.dumps({"field_name": "Xác nhận thanh toán Bus", "type": 17}, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(creq, timeout=15) as r:
        cres = json.loads(r.read().decode("utf-8"))
    if cres.get("code") == 0:
        return "Xác nhận thanh toán Bus"
    return None


def _try_attach_bus_payment_by_dates(v, saved_disk_files):
    """Gắn cùng 1 ảnh chuyển khoản tiền xe vào TẤT CẢ khách đi xe (có Ghế Seat) của các ngày Event date tương ứng."""
    if not saved_disk_files:
        return "Lưu kho nội bộ (chưa có ảnh đính kèm để đẩy vào cột tiền xe Bus)"
    year_hint = int((v.get("date") or datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d"))[:4])
    bus_dates = _extract_dates_from_text(
        f"{v.get('bus_dates', '')} {v.get('note', '')}",
        default_year=year_hint,
    )
    if not bus_dates:
        return "Lưu kho nội bộ (chưa ghi ngày chuyến xe — VD: 26/11 và 28/11 trong ô Ngày chuyến xe / Ghi chú)"
    try:
        token = engine.get_lark_token()
        recs = engine.fetch_all_records(token, engine.TABLE_OFFBOOK_ID, engine.APP_TOKEN)
        matched_recs = _find_bus_records_by_dates(recs, bus_dates)
        if not matched_recs:
            return f"Lưu kho nội bộ (không tìm thấy khách có Ghế Seat ngày {', '.join(bus_dates)} trên Khách ngoài sổ)"

        target_col = _resolve_or_create_bus_att_col(token)
        if not target_col:
            return f"Lưu kho nội bộ (cần thêm cột Tệp đính kèm tên 'Xác nhận thanh toán Bus' trên Khách ngoài sổ; đã khớp {len(matched_recs)} khách ngày {', '.join(bus_dates)})"

        file_tokens = []
        for fname, raw_bytes in saved_disk_files:
            ftok = _upload_lark_bitable_media(token, engine.APP_TOKEN, fname, raw_bytes)
            file_tokens.append({"file_token": ftok})

        attached_rec_ids = []
        for rec in matched_recs:
            existing_att = rec.get("fields", {}).get(target_col)
            merged = [{"file_token": x["file_token"]} for x in existing_att if isinstance(x, dict) and x.get("file_token")] if isinstance(existing_att, list) else []
            merged.extend(file_tokens)
            rec_id = rec["record_id"]
            url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.APP_TOKEN}/tables/{engine.TABLE_OFFBOOK_ID}/records/{rec_id}"
            req = urllib.request.Request(
                url,
                data=json.dumps({"fields": {target_col: merged}}, ensure_ascii=False).encode("utf-8"),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                method="PUT",
            )
            with urllib.request.urlopen(req, timeout=20) as r:
                res = json.loads(r.read().decode("utf-8"))
            if res.get("code") == 0:
                attached_rec_ids.append(rec_id)

        if attached_rec_ids:
            _CUST_CACHE["ts"] = 0.0
            v["lark_refs"] = {
                "mode": "offbook_attach",
                "app_token": engine.APP_TOKEN,
                "table_id": engine.TABLE_OFFBOOK_ID,
                "target_col": target_col,
                "record_ids": attached_rec_ids,
                "file_tokens": [x["file_token"] for x in file_tokens],
            }
            return f"Đã gắn ảnh tiền xe vào '{target_col}' cho {len(attached_rec_ids)} khách có Ghế (Seat) ngày {', '.join(bus_dates)}"
        return f"Lưu kho nội bộ (Lark chưa cập nhật được '{target_col}')"
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="replace")[:140]
        except Exception:
            pass
        return f"Lưu kho nội bộ (Lark HTTP {e.code}: {err_body})"
    except Exception as e:
        return f"Lưu kho nội bộ ({str(e)[:75]})"


def _resolve_or_create_bsv_ledger_table(token):
    """Tìm hoặc tự tạo bảng FIN_06_Thu_Chi_Bao_Mau trên Lark Base chính (JIUZwOYhjicckYknQ2ajuCFUpsb)."""
    if _BSV_TBL_CACHE.get("table_id"):
        return _BSV_TBL_CACHE["table_id"]
    tmap = engine.list_lark_tables(token, BSV_LEDGER_APP_TOKEN)
    if BSV_LEDGER_TABLE_NAME in tmap:
        _BSV_TBL_CACHE["table_id"] = tmap[BSV_LEDGER_TABLE_NAME][1]
        return _BSV_TBL_CACHE["table_id"]

    payload = {
        "table": {
            "name": BSV_LEDGER_TABLE_NAME,
            "default_view_name": "Sổ Thu Chi Bảo Mẫu",
            "fields": [
                {"field_name": "Mã phiếu", "type": 1},
                {"field_name": "Ngày giao dịch", "type": 1},
                {"field_name": "Tháng (YYYY-MM)", "type": 1},
                {"field_name": "Loại", "type": 3, "property": {"options": [{"name": "Thu"}, {"name": "Chi"}]}},
                {"field_name": "Hạng mục Bảo mẫu", "type": 1},
                {"field_name": "Số tiền (VNĐ)", "type": 2},
                {"field_name": "Tài khoản / Quỹ", "type": 1},
                {"field_name": "Nhân viên nộp", "type": 1},
                {"field_name": "Khách hàng / Ca làm", "type": 1},
                {"field_name": "Ghi chú", "type": 1},
                {"field_name": "Chứng từ", "type": 17},
            ],
        }
    }
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{BSV_LEDGER_APP_TOKEN}/tables"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.loads(r.read().decode("utf-8"))
    if res.get("code") == 0:
        tid = (res.get("data") or {}).get("table_id")
        if tid:
            _BSV_TBL_CACHE["table_id"] = tid
            return tid
    return None


def _try_push_bsv_ledger_lark(v, saved_disk_files=None):
    """Đẩy phiếu Thu/Chi của hoạt động Bảo mẫu vào bảng riêng FIN_06_Thu_Chi_Bao_Mau trên Lark Base."""
    cat = v.get("category", "")
    tx_type = _normalize_tx_type(v.get("tx_type"), cat)
    try:
        token = engine.get_lark_token()
        tbl_id = _resolve_or_create_bsv_ledger_table(token)
        if not tbl_id:
            return "Đã lưu kho nội bộ (Chưa tạo được bảng FIN_06_Thu_Chi_Bao_Mau)"

        att_tokens = []
        for fpath in (saved_disk_files or []):
            try:
                p = pathlib.Path(fpath)
                if p.exists():
                    ftok = _upload_lark_bitable_media(token, BSV_LEDGER_APP_TOKEN, p.name, p.read_bytes())
                    if ftok:
                        att_tokens.append({"file_token": ftok})
            except Exception:
                pass

        dt_str = str(v.get("date") or datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d"))[:10]
        cust_names = ", ".join(str(c.get("name") or "") for c in (v.get("customers") or []) if c.get("name"))
        fields = {
            "Mã phiếu": str(v.get("id") or ""),
            "Ngày giao dịch": dt_str,
            "Tháng (YYYY-MM)": dt_str[:7],
            "Loại": tx_type,
            "Hạng mục Bảo mẫu": str(cat),
            "Số tiền (VNĐ)": float(v.get("amount") or 0),
            "Tài khoản / Quỹ": str(v.get("wallet") or ""),
            "Nhân viên nộp": str(v.get("staff") or ""),
            "Khách hàng / Ca làm": cust_names,
            "Ghi chú": str(v.get("note") or ""),
        }
        if att_tokens:
            fields["Chứng từ"] = att_tokens

        url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{BSV_LEDGER_APP_TOKEN}/tables/{tbl_id}/records"
        req = urllib.request.Request(
            url,
            data=json.dumps({"fields": fields}, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            res = json.loads(r.read().decode("utf-8"))
        if res.get("code") == 0:
            rid = ((res.get("data") or {}).get("record") or {}).get("record_id", "")
            if rid:
                v["lark_refs"] = {
                    "mode": "bsv_ledger_row",
                    "app_token": BSV_LEDGER_APP_TOKEN,
                    "table_id": tbl_id,
                    "record_id": rid,
                }
            return f"Đã đẩy bảng riêng Bảo mẫu ({BSV_LEDGER_TABLE_NAME})"
        return f"Lưu kho nội bộ (Lark {res.get('code')})"
    except Exception as e:
        return f"Lưu kho nội bộ ({str(e)[:70]})"


def _try_push_fin01_lark(v, saved_disk_files=None, overwrite_lark=False):
    """
    Phân luồng chuẩn xác:
    - Khoản Thu ('Thu tiền khách') -> gắn ảnh vào cột 'Xác nhận THU' (Khách ngoài sổ); nếu overwrite_lark=True sẽ ghi đè ảnh & cập nhật luôn 'Sales revenue'
    - Khoản Chi ('Thanh toán Lệ phí EV VN thực tế') -> gắn ảnh vào 'Xác nhận thanh toán EV' & ghi số tiền vào 'Lệ phí EV VN thực tế'
    - Khoản Chi ('Thanh toán Lệ phí Visa Cam thực tế') -> gắn ảnh vào 'Xác nhận thanh toán Visa Cam' & ghi số tiền vào 'Lệ phí Visa Cam thực tế'
    - Khoản Chi ('Thanh toán tiền xe Bus' / 'Xe Bus/Taxi có HĐ') -> gắn 1 ảnh vào TẤT CẢ khách có Ghế (Seat) theo các ngày Event date
    - Giá vốn hàng bán khác (Phí đẩy E-visa) -> CHỈ lưu kho chứng từ (KHÔNG đẩy trùng vào FIN_01_Chi_Phi_OPEX)
    - Chi phí vận hành (OPEX_ONLY_CATEGORIES) -> đẩy vào bảng FIN_01_Chi_Phi_OPEX
    """
    cat = v.get("category", "")
    tx_type = _normalize_tx_type(v.get("tx_type"), cat)
    if tx_type == "SoDu":
        return "Cập nhật số dư tài khoản"
    if cat in BSV_ALL_CATEGORIES:
        return _try_push_bsv_ledger_lark(v, saved_disk_files=saved_disk_files)
    if tx_type == "Thu":
        if cat == "Thu tiền khách":
            return _try_attach_to_offbook_column(
                v,
                saved_disk_files or [],
                "Xác nhận THU",
                amt_field="Sales revenue",
                write_amount_field="Sales revenue" if overwrite_lark else None,
                replace_existing_att=overwrite_lark,
            )
        return "Lưu kho nội bộ (Khoản thu khác)"
    if cat == "Thanh toán Lệ phí EV VN thực tế":
        return _try_attach_to_offbook_column(
            v,
            saved_disk_files or [],
            "Xác nhận thanh toán EV",
            amt_field="Lệ phí EV VN thực tế",
            write_amount_field="Lệ phí EV VN thực tế",
            replace_existing_att=overwrite_lark,
        )
    if cat == "Thanh toán Lệ phí Visa Cam thực tế":
        return _try_attach_to_offbook_column(
            v,
            saved_disk_files or [],
            "Xác nhận thanh toán Visa Cam",
            amt_field="Lệ phí Visa Cam thực tế",
            write_amount_field="Lệ phí Visa Cam thực tế",
            auto_create_att_col=True,
            replace_existing_att=overwrite_lark,
        )
    if cat in BUS_CATEGORIES:
        return _try_attach_bus_payment_by_dates(v, saved_disk_files or [])
    if cat not in OPEX_ONLY_CATEGORIES:
        return f"Lưu kho đối soát COGS ({cat} — không cộng trùng vào bảng OPEX)"
    try:
        token = engine.get_lark_token()
        hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        ym = (v.get("date") or datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d"))[:7]
        tk = "TK 641 - Chi phí bán hàng" if cat in ("Hoa", "Marketing / Ads") else "TK 642 - Chi phí QLDN"
        note_parts = [
            f"[{v.get('staff', 'NV')}]",
            v.get("category", ""),
            v.get("wallet", ""),
            v.get("note", ""),
            f"({len(v.get('files', []))} tệp đính kèm)" if v.get("files") else "",
        ]
        payload = {
            "fields": {
                "Tháng (YYYY-MM)": ym,
                "Nguồn chi": v.get("book", "Ngoài sổ - Khách ngoài sổ"),
                "Nhóm chi phí": cat,
                "Tài khoản kế toán": tk,
                "Số tiền (VNĐ)": float(v.get("amount", 0)),
                "VAT đầu vào khấu trừ": float(v.get("vat_in", 0)),
                "Trạng thái chi": "Đã thanh toán",
                "Ghi chú": " · ".join(p for p in note_parts if p),
            }
        }
        url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.HR_FIN_APP_TOKEN}/tables/{FIN_01_TABLE_ID}/records"
        req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=hdr, method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.loads(r.read().decode("utf-8"))
        if res.get("code") == 0:
            created_rid = ((res.get("data") or {}).get("record") or {}).get("record_id", "")
            if created_rid:
                v["lark_refs"] = {
                    "mode": "fin01_row",
                    "app_token": engine.HR_FIN_APP_TOKEN,
                    "table_id": FIN_01_TABLE_ID,
                    "record_id": created_rid,
                }
            return "Đã đẩy Lark FIN_01"
        return f"Lưu kho nội bộ (Lark: {res.get('msg', 'read-only')})"
    except urllib.error.HTTPError as e:
        return f"Lưu kho nội bộ (Lark HTTP {e.code})"
    except Exception as e:
        return f"Lưu kho nội bộ ({str(e)[:40]})"


def _save_uploaded_files(vid, file_objs, start_idx=0):
    saved_files = []
    saved_disk_files = []
    for offset, fobj in enumerate(file_objs or []):
        fname = _safe_filename(fobj.get("name", f"file_{start_idx + offset}.jpg"))
        b64_data = fobj.get("data_url", "")
        if "," in b64_data:
            b64_data = b64_data.split(",", 1)[1]
        if not b64_data:
            continue
        raw_bytes = base64.b64decode(b64_data)
        disk_name = f"{vid}_{start_idx + offset}_{fname}"
        (UPLOAD_DIR / disk_name).write_bytes(raw_bytes)
        saved_disk_files.append((fname, raw_bytes))
        saved_files.append({
            "name": fname,
            "url": f"/uploads/{disk_name}",
            "size": len(raw_bytes),
        })
    return saved_files, saved_disk_files


def check_duplicate_voucher(payload):
    """
    Kiểm tra xem dữ liệu thu/chi nhân viên chuẩn bị gửi đã tồn tại trước đó chưa:
    1. Kiểm tra trong kho phiếu đã nộp (vouchers_log.json)
    2. Kiểm tra trực tiếp trên bảng 'Khách ngoài sổ' (Lark Base) xem dòng khách đã có ảnh chứng từ tương ứng chưa
    Trả về dict mô tả trùng lặp nếu có, ngược lại trả về None.
    """
    cat = str(payload.get("category") or "Chi phí khác").strip()
    tx_type = _normalize_tx_type(payload.get("tx_type"), cat)
    if tx_type == "SoDu":
        return None
    dt = str(payload.get("date") or "")[:10]
    amt = float(payload.get("amount") or 0)
    note = str(payload.get("note") or "").strip()
    note_l = note.lower()
    bus_dates = str(payload.get("bus_dates") or "").strip().lower()
    raw_rids = payload.get("lark_record_ids")
    if isinstance(raw_rids, list):
        rec_ids = {str(x).strip() for x in raw_rids if str(x).strip()}
    else:
        single = str(payload.get("lark_record_id") or "").strip()
        rec_ids = {single} if single else set()

    # 1. Kiểm tra trong vouchers_log.json
    for it in load_vouchers():
        if it.get("category") != cat:
            continue
        it_rids = set(it.get("lark_record_ids") or [])
        if it.get("lark_record_id"):
            it_rids.add(it["lark_record_id"])
        it_refs = (it.get("lark_refs") or {}).get("record_ids") or []
        it_rids.update(it_refs)

        same_cust = bool(rec_ids and it_rids and (rec_ids & it_rids))
        same_bus = bool(cat in BUS_CATEGORIES and bus_dates and bus_dates == str(it.get("bus_dates") or "").strip().lower())
        same_tx = (
            str(it.get("date") or "")[:10] == dt
            and amt > 0
            and abs(float(it.get("amount") or 0) - amt) < 1000
            and (not note_l or note_l == str(it.get("note") or "").strip().lower())
        )
        if same_cust or same_bus or same_tx:
            old_amt = float(it.get("amount") or 0)
            diff_txt = f" (số tiền mới {round(amt):,}đ khác số cũ {round(old_amt):,}đ)".replace(",", ".") if abs(old_amt - amt) >= 1000 else ""
            return {
                "existing_voucher_id": it.get("id", ""),
                "source": "vouchers_log",
                "message": (
                    f"Phiếu '{cat}' đã được nộp trước đó ngày {it.get('date')} bởi {it.get('staff')} "
                    f"({round(old_amt):,}đ — {it.get('note') or 'không ghi chú'}).{diff_txt}"
                ).replace(",", "."),
            }

    # 2. Kiểm tra trực tiếp trên bảng 'Khách ngoài sổ' của Lark Base
    col_map = {
        "Thu tiền khách": ("Xác nhận THU", "Sales revenue"),
        "Thanh toán Lệ phí EV VN thực tế": ("Xác nhận thanh toán EV", "Lệ phí EV VN thực tế"),
        "Thanh toán Lệ phí Visa Cam thực tế": ("Xác nhận thanh toán Visa Cam", "Lệ phí Visa Cam thực tế"),
    }
    if cat in col_map and (rec_ids or note_l):
        att_col, amt_col = col_map[cat]
        try:
            token = engine.get_lark_token()
            recs = engine.fetch_all_records(token, engine.TABLE_OFFBOOK_ID, engine.APP_TOKEN)
            matched_recs = _find_all_latest_matching_records(recs, note, amt, amt_field=amt_col, preferred_record_ids=list(rec_ids))
            existing_names = []
            existing_sum = 0.0
            for rec in matched_recs:
                f = rec.get("fields", {})
                att = f.get(att_col)
                if isinstance(att, list) and len(att) > 0:
                    existing_names.append(engine.to_str(f.get("Họ và tên")))
                    existing_sum += engine.to_num(f.get(amt_col))
            if existing_names:
                diff_txt = f" (giá/số tiền mới {round(amt):,}đ khác số cũ {round(existing_sum):,}đ)".replace(",", ".") if (existing_sum > 0 and abs(existing_sum - amt) >= 1000) else ""
                return {
                    "existing_voucher_id": "",
                    "source": "lark_offbook",
                    "message": (
                        f"Khách {', '.join(existing_names)} đã có ảnh chứng từ trong cột '{att_col}' trên Lark "
                        f"(số tiền hiện tại: {round(existing_sum):,}đ).{diff_txt}"
                    ).replace(",", "."),
                }
        except Exception:
            pass
    return None


def create_voucher(payload, overwrite_lark=False):
    vid = datetime.datetime.now(VN_TZ).strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:5]
    saved_files, saved_disk_files = _save_uploaded_files(vid, payload.get("files") or [])
    cat = str(payload.get("category") or "Chi phí khác").strip()
    tx_type = _normalize_tx_type(payload.get("tx_type"), cat)
    vat_in = 0.0 if tx_type in ("Thu", "SoDu") else float(payload.get("vat_in") or 0)
    current_balance = _parse_optional_balance(payload.get("current_balance"))
    amount = 0.0 if tx_type == "SoDu" else float(payload.get("amount") or 0)

    raw_rids = payload.get("lark_record_ids")
    if isinstance(raw_rids, list):
        rec_ids = [str(x).strip() for x in raw_rids if str(x).strip()]
    else:
        single = str(payload.get("lark_record_id") or "").strip()
        rec_ids = [single] if single else []

    voucher = {
        "id": vid,
        "created_at": datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S"),
        "date": str(payload.get("date") or datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d"))[:10],
        "staff": str(payload.get("staff") or "Nhân viên").strip(),
        "tx_type": tx_type,
        "book": str(payload.get("book") or "Ngoài sổ - Khách ngoài sổ"),
        "wallet": str(payload.get("wallet") or "Quỹ Tiền mặt VP 21 Phan Vinh"),
        "category": cat,
        "amount": amount,
        "current_balance": current_balance,
        "vat_in": vat_in,
        "note": str(payload.get("note") or "").strip(),
        "bus_dates": str(payload.get("bus_dates") or "").strip(),
        "lark_record_id": rec_ids[0] if rec_ids else "",
        "lark_record_ids": rec_ids,
        "files": saved_files,
        "verified": False,
    }
    bal_sync = _try_push_balance_lark(voucher) if current_balance is not None else ""
    if tx_type == "SoDu":
        voucher["lark_sync"] = bal_sync or "Đã lưu số dư nội bộ"
    else:
        pre_ocr_res = None
        pre_ocr_note = ""
        # Nếu nhân viên không nhập số tiền (<= 0) nhưng có đính kèm ảnh chứng từ -> AI Gemini tự đọc 1 lần duy nhất!
        if amount <= 0 and saved_disk_files:
            try:
                import qa_audit_engine as _qa
                for _fname, _raw_bytes in saved_disk_files[:2]:
                    _r = _qa.ocr_bill_image_with_gemini(_raw_bytes, _fname)
                    if _r and float(_r.get("amount") or 0) > 0:
                        pre_ocr_res = _r
                        voucher["amount"] = float(_r["amount"])
                        voucher["bill_ocr"] = _r
                        pre_ocr_note = f"🤖 AI tự đọc số tiền từ bill: {round(voucher['amount']):,}đ".replace(",", ".")
                        break
            except Exception:
                pass

        main_sync = _try_push_fin01_lark(voucher, saved_disk_files, overwrite_lark=overwrite_lark)
        parts = [p for p in (pre_ocr_note, main_sync, bal_sync) if p]
        if saved_disk_files:
            try:
                import qa_audit_engine as _qa
                ocr_res, ocr_msg = _qa.audit_voucher_bill_ocr(voucher, saved_disk_files, pre_ocr_res=pre_ocr_res)
                if ocr_res:
                    voucher["bill_ocr"] = ocr_res
                if ocr_msg:
                    parts.append(ocr_msg)
            except Exception:
                pass
        voucher["lark_sync"] = " · ".join(p for p in parts if p)

    items = load_vouchers()
    items.insert(0, voucher)
    save_vouchers(items)
    return voucher


def _rollback_lark_refs(v):
    """Gỡ ảnh đính kèm khỏi Lark CRM (Khách ngoài sổ) hoặc xóa dòng OPEX trên FIN_01 khi nhân viên Xóa / Sửa phiếu."""
    refs = v.get("lark_refs") or {}
    mode = refs.get("mode")
    if not mode:
        return "Không có dữ liệu cũ cần gỡ trên CRM"
    try:
        token = engine.get_lark_token()
        hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        if mode == "fin01_row":
            app_tok = refs.get("app_token") or engine.HR_FIN_APP_TOKEN
            tbl_id = refs.get("table_id") or FIN_01_TABLE_ID
            rid = refs.get("record_id")
            if rid:
                url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{app_tok}/tables/{tbl_id}/records/{rid}"
                req = urllib.request.Request(url, headers=hdr, method="DELETE")
                with urllib.request.urlopen(req, timeout=15) as r:
                    res = json.loads(r.read().decode("utf-8"))
                if res.get("code") == 0:
                    return "Đã xóa dòng chi phí trên Lark FIN_01"
            return "Không xóa được dòng cũ trên FIN_01"

        if mode == "offbook_attach":
            app_tok = refs.get("app_token") or engine.APP_TOKEN
            tbl_id = refs.get("table_id") or engine.TABLE_OFFBOOK_ID
            target_col = refs.get("target_col")
            remove_tokens = set(refs.get("file_tokens") or [])
            rec_ids = refs.get("record_ids") or []
            cleaned = 0
            for rid in rec_ids:
                get_url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{app_tok}/tables/{tbl_id}/records/{rid}"
                greq = urllib.request.Request(get_url, headers={"Authorization": f"Bearer {token}"})
                with urllib.request.urlopen(greq, timeout=15) as r:
                    gres = json.loads(r.read().decode("utf-8"))
                cur_fields = ((gres.get("data") or {}).get("record") or {}).get("fields") or {}
                cur_att = cur_fields.get(target_col)
                if not isinstance(cur_att, list):
                    continue
                remaining = [
                    {"file_token": x["file_token"]}
                    for x in cur_att
                    if isinstance(x, dict) and x.get("file_token") and x["file_token"] not in remove_tokens
                ]
                preq = urllib.request.Request(
                    get_url,
                    data=json.dumps({"fields": {target_col: remaining}}, ensure_ascii=False).encode("utf-8"),
                    headers=hdr,
                    method="PUT",
                )
                with urllib.request.urlopen(preq, timeout=15) as r:
                    pres = json.loads(r.read().decode("utf-8"))
                if pres.get("code") == 0:
                    cleaned += 1
            _CUST_CACHE["ts"] = 0.0
            return f"Đã gỡ ảnh khỏi cột '{target_col}' trên {cleaned}/{len(rec_ids)} dòng khách CRM"
        return ""
    except Exception as e:
        return f"Cảnh báo gỡ CRM: {str(e)[:65]}"


def update_voucher(vid, payload, is_admin=False, overwrite_lark=False):
    """Cho phép nhân viên sửa lại phiếu đã nộp: tự gỡ ảnh/dòng cũ trên Lark CRM rồi đẩy lại dữ liệu mới."""
    items = load_vouchers()
    for it in items:
        if it.get("id") != vid:
            continue
        if it.get("verified") and not is_admin:
            raise PermissionError("Phiếu đã được Chủ tịch duyệt — không thể tự sửa.")

        # Gỡ ảnh/dòng cũ trên Lark CRM trước để không bị trùng lặp
        _rollback_lark_refs(it)
        _rollback_balance_lark_ref(it)
        it.pop("lark_refs", None)
        it.pop("balance_lark_ref", None)

        cat = str(payload.get("category") or it.get("category") or "Chi phí khác").strip()
        tx_type = _normalize_tx_type(payload.get("tx_type") or it.get("tx_type"), cat)
        vat_in = 0.0 if tx_type in ("Thu", "SoDu") else float(payload.get("vat_in") if payload.get("vat_in") is not None else it.get("vat_in", 0))
        if "current_balance" in payload:
            current_balance = _parse_optional_balance(payload.get("current_balance"))
        else:
            current_balance = it.get("current_balance")

        # Xử lý giữ/xóa file cũ và thêm file mới nếu có
        keep_urls = set(payload.get("keep_file_urls")) if isinstance(payload.get("keep_file_urls"), list) else None
        old_files = it.get("files") or []
        if keep_urls is not None:
            kept_files = []
            for fobj in old_files:
                if fobj.get("url") in keep_urls:
                    kept_files.append(fobj)
                else:
                    fpath = UPLOAD_DIR / pathlib.Path(fobj.get("url") or "").name
                    if fpath.exists():
                        try:
                            fpath.unlink()
                        except Exception:
                            pass
        else:
            kept_files = list(old_files)

        new_files, _ = _save_uploaded_files(vid, payload.get("files") or [], start_idx=len(kept_files) + int(time.time()) % 1000)

        it["date"] = str(payload.get("date") or it.get("date"))[:10]
        it["staff"] = str(payload.get("staff") or it.get("staff")).strip()
        it["tx_type"] = tx_type
        it["book"] = str(payload.get("book") or it.get("book"))
        it["wallet"] = str(payload.get("wallet") or it.get("wallet"))
        it["category"] = cat
        it["amount"] = 0.0 if tx_type == "SoDu" else float(payload.get("amount") if payload.get("amount") is not None else it.get("amount", 0))
        it["current_balance"] = current_balance
        it["vat_in"] = vat_in
        it["note"] = str(payload.get("note") if payload.get("note") is not None else it.get("note", "")).strip()
        if payload.get("bus_dates") is not None:
            it["bus_dates"] = str(payload.get("bus_dates") or "").strip()
        it["files"] = kept_files + new_files
        it["updated_at"] = datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")

        disk_files = _load_disk_files_from_voucher(it)
        bal_sync = _try_push_balance_lark(it) if current_balance is not None else ""
        if tx_type == "SoDu":
            it["lark_sync"] = bal_sync or "Đã lưu số dư nội bộ"
        else:
            main_sync = _try_push_fin01_lark(it, disk_files, overwrite_lark=overwrite_lark)
            parts = [main_sync]
            if bal_sync:
                parts.append(bal_sync)
            if disk_files:
                try:
                    import qa_audit_engine as _qa
                    ocr_res, ocr_msg = _qa.audit_voucher_bill_ocr(it, disk_files)
                    if ocr_res:
                        it["bill_ocr"] = ocr_res
                    if ocr_msg:
                        parts.append(ocr_msg)
                except Exception:
                    pass
            it["lark_sync"] = " · ".join(p for p in parts if p)
        save_vouchers(items)
        return it
    return None


def delete_voucher(vid, is_admin=False):
    """Xóa phiếu nộp nhầm: đồng thời GỠ SẠCH ảnh đính kèm trên Khách ngoài sổ / xóa dòng OPEX trên Lark CRM."""
    items = load_vouchers()
    target = None
    kept = []
    for it in items:
        if it.get("id") == vid:
            if it.get("verified") and not is_admin:
                raise PermissionError("Phiếu đã được Chủ tịch duyệt — không thể xóa.")
            target = it
        else:
            kept.append(it)
    if not target:
        return False, "Không tìm thấy phiếu"
    crm_msg = _rollback_lark_refs(target)
    _rollback_balance_lark_ref(target)
    for fobj in target.get("files") or []:
        fpath = UPLOAD_DIR / pathlib.Path(fobj.get("url") or "").name
        if fpath.exists():
            try:
                fpath.unlink()
            except Exception:
                pass
    save_vouchers(kept)
    return True, crm_msg


def retry_sync_voucher(vid):
    """Đẩy lại 1 phiếu lên Lark Base (tiện dụng ngay sau khi cấp quyền Edit hoặc sửa cột)."""
    items = load_vouchers()
    for it in items:
        if it.get("id") == vid:
            disk_files = _load_disk_files_from_voucher(it)
            bal_sync = ""
            if it.get("current_balance") is not None and not it.get("balance_lark_ref"):
                bal_sync = _try_push_balance_lark(it)
            if it.get("tx_type") == "SoDu":
                it["lark_sync"] = bal_sync or "Đã đẩy số dư lên Lark FIN_03"
            else:
                main_sync = _try_push_fin01_lark(it, disk_files)
                it["lark_sync"] = f"{main_sync} · {bal_sync}" if bal_sync else main_sync
            save_vouchers(items)
            return it
    return None


def toggle_verify_voucher(vid):
    items = load_vouchers()
    for it in items:
        if it.get("id") == vid:
            it["verified"] = not bool(it.get("verified"))
            save_vouchers(items)
            return it
    return None


def render_staff_login_html(error_msg=""):
    err_block = f'<div class="err">{error_msg}</div>' if error_msg else ""
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#070b14">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Finance">
<link rel="manifest" href="/manifest-staff.json?v=easytrip2">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=easytrip2">
<link rel="icon" type="image/png" href="/apple-touch-icon.png?v=easytrip2">
<title>Finance — Đăng nhập Thu - Chi</title>
<style>
  * {{ box-sizing:border-box; }}
  body {{ margin:0; min-height:100dvh; display:flex; align-items:center; justify-content:center; padding:20px; background:radial-gradient(circle at top,#134e4a 0%,#070b14 60%); font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif; color:#f8fafc; }}
  .box {{ width:100%; max-width:380px; background:#0f172a; border:1px solid #1e293b; border-radius:18px; padding:26px 22px; text-align:center; box-shadow:0 20px 50px rgba(0,0,0,0.55); }}
  h1 {{ margin:8px 0 6px; font-size:18px; }}
  p {{ margin:0 0 18px; font-size:13px; color:#94a3b8; }}
  input {{ width:100%; padding:14px; border-radius:11px; border:1.5px solid #334155; background:#070b14; color:#fff; font-size:18px; text-align:center; font-weight:700; letter-spacing:2px; margin-bottom:14px; -webkit-appearance:none; }}
  input:focus {{ outline:none; border-color:#22c55e; }}
  button {{ width:100%; padding:14px; border:none; border-radius:11px; background:linear-gradient(135deg,#16a34a,#0284c7); color:#fff; font-size:15px; font-weight:800; cursor:pointer; }}
  .err {{ color:#f87171; font-size:13px; margin-top:10px; font-weight:600; }}
  .logo-full {{ height:46px; width:auto; max-width:220px; object-fit:contain; background:#fff; padding:5px 12px; border-radius:12px; display:block; margin:0 auto 12px; }}
  .logo-round {{ display:none; width:64px; height:64px; border-radius:50%; object-fit:contain; background:#fff; padding:4px; border:2px solid #38bdf8; margin:0 auto 12px; }}
  @media (max-width:639px) {{ .logo-full {{ display:none; }} .logo-round {{ display:block; }} }}
</style>
</head>
<body>
  <div class="box">
    <img class="logo-full" src="/logo.png?v=bsv2026b" alt="Babysitter Vietnam">
    <img class="logo-round" src="/logo-round.png?v=bsv2026b" alt="Babysitter Vietnam">
    <h1>Finance — Cổng Thu Chi</h1>
    <p>Chụp ảnh hóa đơn &amp; gửi chứng từ đối soát<br>(Không hiển thị báo cáo lợi nhuận nội bộ)</p>
    <form method="POST" action="/staff-login">
      <input type="password" name="pin" placeholder="Nhập mã PIN nhân viên" autocomplete="current-password" enterkeyhint="go" required>
      <button type="submit">Vào Cổng Thu - Chi</button>
      {err_block}
    </form>
  </div>
</body>
</html>"""


def render_staff_portal_html(is_admin=False):
    today = datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d")
    top_action = '<a href="/logout" class="top-link">Đăng xuất</a>'
    admin_js = "true" if is_admin else "false"
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#070b14">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Finance">
<link rel="manifest" href="/manifest-staff.json?v=easytrip2">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=easytrip2">
<link rel="icon" type="image/png" href="/apple-touch-icon.png?v=easytrip2">
<title>Finance — Cổng Thu - Chi</title>
<style>
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:#070b14; color:#f1f5f9; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif; padding:18px 16px 84px; font-size:15px; line-height:1.5; }}
  .wrap {{ max-width:1120px; margin:0 auto; }}
  .head {{ display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:12px; background:linear-gradient(135deg,#0f172a,#1e3a8a); border:1px solid #1e3a8a; border-radius:16px; padding:16px 20px; margin-bottom:16px; }}
  .head h1 {{ margin:0; font-size:18px; }}
  .head .sub {{ font-size:12.5px; color:#cbd5e1; margin-top:3px; }}
  .portal-logo-full {{ height:44px; width:auto; max-width:210px; object-fit:contain; background:#fff; padding:4px 10px; border-radius:10px; border:1px solid #cbd5e1; flex:0 0 auto; }}
  .portal-logo-round {{ display:none; width:44px; height:44px; border-radius:50%; object-fit:contain; background:#fff; padding:3px; border:2px solid #38bdf8; flex:0 0 auto; }}
  @media (max-width:639px) {{ .portal-logo-full {{ display:none; }} .portal-logo-round {{ display:block; }} }}
  .bank-card {{ background:linear-gradient(135deg,rgba(15,23,42,0.96),rgba(17,24,39,0.96)); border:1px solid #38bdf8; border-radius:14px; padding:14px 16px; margin-bottom:16px; }}
  .bank-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:8px 14px; font-size:12.5px; margin-top:8px; }}
  .bank-warn {{ margin-top:10px; padding:8px 10px; border-radius:8px; background:rgba(245,158,11,0.14); border:1px solid rgba(245,158,11,0.45); color:#fde68a; font-size:12px; font-weight:700; }}
  .top-link {{ color:#7dd3fc; text-decoration:none; font-size:12px; font-weight:700; padding:7px 11px; border-radius:8px; background:rgba(56,189,248,0.14); white-space:nowrap; }}
  .card {{ background:#0f172a; border:1px solid #1e293b; border-radius:14px; padding:16px; margin-bottom:14px; }}
  .card h2 {{ margin:0 0 12px; font-size:14.5px; color:#f8fafc; display:flex; justify-content:space-between; align-items:center; }}
  .edit-banner {{ display:none; background:rgba(245,158,11,0.16); border:1px solid #f59e0b; color:#fbbf24; border-radius:10px; padding:9px 12px; font-size:12.5px; font-weight:700; margin-bottom:12px; justify-content:space-between; align-items:center; gap:8px; }}
  .edit-banner.show {{ display:flex; }}
  .bal-hint {{ font-size:11px; color:#7dd3fc; margin-top:4px; min-height:15px; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
  @media (max-width:520px) {{ .grid2 {{ grid-template-columns:1fr; }} }}
  .field {{ margin-bottom:11px; }}
  label {{ display:block; font-size:11.5px; font-weight:700; color:#94a3b8; margin-bottom:4px; }}
  input, select, textarea {{ width:100%; padding:11px 12px; border-radius:9px; border:1px solid #334155; background:#070b14; color:#fff; font-size:14.5px; -webkit-appearance:none; }}
  input:focus, select:focus, textarea:focus {{ outline:none; border-color:#38bdf8; }}
  .cust-box {{ background:rgba(56,189,248,0.08); border:1px solid rgba(56,189,248,0.35); border-radius:11px; padding:11px 12px; margin-bottom:12px; }}
  .cust-box label {{ color:#7dd3fc; }}
  .cust-tip {{ font-size:11px; color:#94a3b8; margin-top:4px; }}
  .cust-chips {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }}
  .cust-chip {{ display:inline-flex; align-items:center; gap:6px; background:rgba(34,197,94,0.18); border:1px solid #22c55e; color:#bbf7d0; border-radius:999px; padding:4px 10px; font-size:12px; font-weight:700; }}
  .cust-chip button {{ border:none; background:transparent; color:#fca5a5; cursor:pointer; font-size:13px; padding:0; line-height:1; }}
  .upload-box {{ border:2px dashed #38bdf8; border-radius:12px; padding:16px; text-align:center; background:rgba(56,189,248,0.06); cursor:pointer; margin-bottom:12px; display:block; }}
  .upload-box input {{ display:none; }}
  .previews {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; justify-content:center; }}
  .prev-item {{ background:#131c31; border:1px solid #334155; border-radius:8px; padding:6px; font-size:11px; color:#cbd5e1; max-width:110px; text-align:center; position:relative; }}
  .prev-item img {{ width:90px; height:72px; object-fit:cover; border-radius:5px; display:block; margin:0 auto 4px; }}
  .submit-btn {{ width:100%; padding:14px; border:none; border-radius:11px; background:linear-gradient(135deg,#16a34a,#0284c7); color:#fff; font-size:15px; font-weight:800; cursor:pointer; }}
  .submit-btn.editing {{ background:linear-gradient(135deg,#d97706,#ea580c); }}
  .submit-btn:disabled {{ opacity:0.6; }}
  .msg {{ margin-top:10px; padding:10px 12px; border-radius:9px; font-size:13px; font-weight:700; display:none; }}
  .msg.ok {{ display:block; background:rgba(34,197,94,0.16); border:1px solid #22c55e; color:#4ade80; }}
  .msg.err {{ display:block; background:rgba(239,68,68,0.16); border:1px solid #ef4444; color:#f87171; }}
  .v-item {{ background:#131c31; border:1px solid #1e293b; border-radius:11px; padding:12px; margin-bottom:9px; }}
  .v-top {{ display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:5px; }}
  .badge {{ padding:2px 8px; border-radius:999px; font-size:11px; font-weight:800; display:inline-block; }}
  .b-chi {{ background:rgba(239,68,68,0.2); color:#f87171; }}
  .b-thu {{ background:rgba(34,197,94,0.2); color:#4ade80; }}
  .b-ok {{ background:rgba(56,189,248,0.2); color:#38bdf8; }}
  .b-warn {{ background:rgba(245,158,11,0.2); color:#fbbf24; }}
  .file-link {{ display:inline-block; margin:4px 6px 0 0; padding:4px 9px; border-radius:7px; background:#1e293b; color:#7dd3fc; font-size:11.5px; text-decoration:none; font-weight:700; }}
  .v-actions {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; padding-top:8px; border-top:1px dashed #1e293b; }}
  .act-btn {{ border:none; border-radius:7px; padding:5px 10px; font-size:11.5px; font-weight:700; cursor:pointer; }}
  .act-edit {{ background:rgba(245,158,11,0.18); color:#fbbf24; }}
  .act-del {{ background:rgba(239,68,68,0.18); color:#f87171; }}
  .act-sync {{ background:rgba(56,189,248,0.18); color:#38bdf8; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="head">
    <div style="display:flex;align-items:center;gap:12px;">
      <img class="portal-logo-full" src="/logo.png?v=bsv2026b" alt="Babysitter Vietnam">
      <img class="portal-logo-round" src="/logo-round.png?v=bsv2026b" alt="Babysitter Vietnam">
      <div>
        <h1>Babysitter Vietnam — Cổng Thu - Chi &amp; Chứng Từ</h1>
        <div class="sub">Quản lý thu chi Bảo mẫu &amp; Visa · Chụp hóa đơn / dán bill (Ctrl+V) · Tự động đối soát</div>
      </div>
    </div>
    {top_action}
  </div>

  <div class="bank-card" style="border-color:#22c55e;">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
      <strong style="color:#4ade80;font-size:13.5px;">🍼 Hoạt động Bảo mẫu (Sổ riêng <code>FIN_06_Thu_Chi_Bao_Mau</code> · VCB 1056275448)</strong>
      <div style="display:flex;gap:6px;flex-wrap:wrap;">
        <a href="https://ejpiqmzrvkf1.jp.larksuite.com/wiki/JIUZwOYhjicckYknQ2ajuCFUpsb?table=tblpi2Qol68ZhAWM" target="_blank" rel="noopener" class="act-btn act-sync" style="text-decoration:none;">📊 Bảng Thu/Chi Bảo mẫu (Lark)</a>
        <a href="https://docs.google.com/spreadsheets/d/1BsFsFmU3SNxt73LNKeeNSbX-OCRpROgP2Se66fiZlZo/edit" target="_blank" rel="noopener" class="act-btn act-sync" style="text-decoration:none;">📒 CRM Bảo mẫu</a>
      </div>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:18px;margin-top:8px;font-size:13px;">
      <div>Tổng Thu Bảo mẫu: <strong id="bsv-rev-total" style="color:#4ade80;font-size:15px;">0 ₫</strong></div>
      <div>Tổng Chi Bảo mẫu: <strong id="bsv-exp-total" style="color:#f87171;font-size:15px;">0 ₫</strong></div>
      <div>Lãi ròng Bảo mẫu: <strong id="bsv-net-total" style="color:#38bdf8;font-size:15px;">0 ₫</strong></div>
      <div>Số phiếu: <strong id="bsv-rev-cnt" style="color:#cbd5e1;font-size:15px;">0</strong></div>
    </div>
  </div>

  <div class="bank-card">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
      <strong style="color:#38bdf8;font-size:13.5px;">🏦 Thông tin Chuyển khoản Công ty (Vietcombank — Babysitter Vietnam)</strong>
      <button type="button" class="act-btn act-sync" onclick="copyBankInfo(this)">📋 Copy thông tin NH</button>
    </div>
    <div class="bank-grid">
      <div><span style="color:#94a3b8;">Bank Account Name:</span><br><strong>BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED</strong></div>
      <div><span style="color:#94a3b8;">Bank Name:</span><br><strong>Bank for Foreign Trade of Vietnam (Vietcombank)</strong></div>
      <div><span style="color:#94a3b8;">Account Number / SWIFT:</span><br><strong>1056275448</strong> · SWIFT: <strong>BFTVVNVX</strong></div>
      <div><span style="color:#94a3b8;">Recipient Address &amp; Postal Code:</span><br><strong>12 Duong Quang Ham Street, Nam Nha Trang Ward, Khanh Hoa Province · 57136</strong></div>
    </div>
    <div class="bank-warn">⚠️ Please write the full bank account name clearly. If the name is incomplete, our bank will reject the transfer.</div>
  </div>

  <div class="card" id="qa-staff-card" style="display:none;border-color:#ef4444;background:rgba(127,29,29,0.22);">
    <h2 style="color:#fca5a5;">
      <span>⚠️ Quản Lý Yêu Cầu Kiểm Tra Lại Tin Nhắn Khách (<span id="qa-staff-cnt">0</span>)</span>
      <button type="button" class="act-btn act-sync" onclick="loadStaffQaTasks()">🔄 Tải lại</button>
    </h2>
    <div id="qa-staff-list"></div>
  </div>

  <div class="card">
    <h2><span id="form-title">📤 Lập Phiếu Thu / Chi Mới</span></h2>

    <div class="edit-banner" id="edit-banner">
      <span>✏️ Đang chỉnh sửa phiếu đã nộp — bấm "Cập nhật phiếu" để lưu lại.</span>
      <button type="button" class="act-btn act-del" onclick="cancelEdit()">Hủy sửa</button>
    </div>

    <div class="grid2">
      <div class="field">
        <label>Người lập báo cáo</label>
        <input type="text" id="v-staff" list="staff-list" placeholder="Chọn hoặc gõ tên..." required>
        <datalist id="staff-list">
          <option value="Nhi"><option value="Ánh"><option value="Vy"><option value="Noura"><option value="Phương Anh"><option value="My">
        </datalist>
      </div>
      <div class="field">
        <label>Ngày chứng từ</label>
        <input type="date" id="v-date" value="{today}">
      </div>
    </div>

    <div class="grid2">
      <div class="field">
        <label style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
          <span>Hạng mục (Khoản Thu / Chi)</span>
          <span id="cat-type-badge" class="badge b-chi">🔴 Khoản Chi</span>
        </label>
        <select id="v-cat" onchange="onCategoryChange()"></select>
      </div>
      <div class="field">
        <label>Nguồn sổ</label>
        <select id="v-book">
          <option value="Ngoài sổ - Khách ngoài sổ">🏢 Babysitter Vietnam (Khách ngoài sổ · MST 4202015912)</option>
        </select>
      </div>
    </div>

    <div class="cust-box" id="bus-dates-box" style="display:none;border-color:rgba(245,158,11,0.45);background:rgba(245,158,11,0.08);">
      <label style="color:#fbbf24;">🚌 Các ngày chuyến xe Bus (tự gắn 1 ảnh cho TOÀN BỘ khách có Ghế Seat của các ngày này)</label>
      <input type="text" id="v-bus-dates" placeholder="Ví dụ: 26/11 và 28/11 (hoặc 26.11, 28.11)">
      <div class="cust-tip">Hệ thống tự lọc toàn bộ khách có <b>Ghế (Seat)</b> + <b>Event date</b> khớp các ngày đã nhập và gắn chung ảnh chuyển khoản này vào cột <b>Xác nhận thanh toán Bus</b>.</div>
    </div>

    <div class="grid2">
      <div class="field">
        <label>Tài khoản / Quỹ</label>
        <select id="v-wallet" onchange="onWalletChange()">
          <option value="VCB Babysitter (1056275448)">VCB Babysitter (1056275448)</option>
          <option value="BIDV Cá nhân (8836142054)">BIDV Cá nhân (8836142054)</option>
          <option value="Quỹ Tiền mặt VP 21 Phan Vinh">Quỹ Tiền mặt VP 21 Phan Vinh</option>
        </select>
      </div>
      <div class="field" id="amount-field">
        <label>Số tiền (VNĐ) <span style="font-weight:500;color:#38bdf8;font-size:11px;">(Không bắt buộc nếu có ảnh bill — AI tự đọc)</span></label>
        <input type="number" id="v-amount" step="10000" placeholder="Để trống nếu đã chụp/dán ảnh bill (AI tự đọc)">
      </div>
    </div>

    <div class="grid2">
      <div class="field" id="balance-field">
        <label style="color:#7dd3fc;">🏦 Số dư hiện tại tài khoản (VNĐ)</label>
        <input type="number" id="v-balance" step="10000" placeholder="Nhập số dư thực tế sau giao dịch..." style="border-color:rgba(56,189,248,0.5);">
        <div class="bal-hint" id="bal-hint">Nhập số dư thực tế trên app ngân hàng / quỹ tiền mặt để Dashboard tính PnL theo ngày.</div>
      </div>
      <div class="field" id="vat-field">
        <label>VAT đầu vào trên hóa đơn (nếu có)</label>
        <input type="number" id="v-vat" step="1000" value="0">
      </div>
    </div>

    <div class="field" id="note-field">
      <label>Ghi chú / Nội dung / Dán tin nhắn Booking (hỗ trợ nhiều tên khách)</label>
      <textarea id="v-note" rows="2" placeholder="Ví dụ: Dán thẳng tin nhắn booking 2 người từ Telegram/Zalo..."></textarea>
    </div>

    <label class="upload-box" id="upload-box" for="v-files">
      <div style="font-size:26px;">📸 📎 📋</div>
      <div style="font-weight:800;color:#38bdf8;margin-top:4px;">Chạm để Chụp ảnh / Chọn file (JPG, PNG, PDF) hoặc nhấn <b>Ctrl + V</b> để Dán ảnh</div>
      <div style="font-size:11.5px;color:#94a3b8;margin-top:2px;">Hỗ trợ chụp từ điện thoại, kéo thả file, hoặc copy ảnh bill từ Zalo/Telegram rồi dán (Ctrl+V)</div>
      <input type="file" id="v-files" accept="image/*,application/pdf" multiple onchange="handleFiles(this.files)">
      <div class="previews" id="previews"></div>
    </label>

    <button type="button" class="submit-btn" id="btn-submit" onclick="submitVoucher()">📤 Gửi Báo Cáo &amp; Lưu Chứng Từ</button>
    <div class="msg" id="msg"></div>
  </div>

  <div class="card">
    <h2><span>📋 Chứng Từ Vừa Gửi Gần Đây (<span id="v-cnt">0</span>)</span></h2>
    <div id="v-list"></div>
  </div>
</div>

<script>
const IS_ADMIN = {admin_js};
const CATS_CHI = [
  ['Lương bảo mẫu', '👩‍🍼 [CHI BẢO MẪU] Lương bảo mẫu'],
  ['Tiền đi lại bảo mẫu', '🚕 [CHI BẢO MẪU] Tiền đi lại'],
  ['Ăn ca bảo mẫu', '🍱 [CHI BẢO MẪU] Ăn ca bảo mẫu'],
  ['Thưởng thêm bảo mẫu', '🎁 [CHI BẢO MẪU] Thưởng thêm'],
  ['Chi bảo mẫu khác', '📦 [CHI BẢO MẪU] Chi bảo mẫu khác'],
  ['Thanh toán Lệ phí EV VN thực tế', '💳 [CHI VISA] Thanh toán Lệ phí EV VN thực tế (Gắn ảnh EV)'],
  ['Thanh toán Lệ phí Visa Cam thực tế', '🇰🇭 [CHI VISA] Thanh toán Lệ phí Visa Cam thực tế (Gắn ảnh Visa Cam)'],
  ['Thanh toán tiền xe Bus', '🚌 [CHI VISA] Thanh toán tiền xe Bus theo ngày xe'],
  ['Phí đẩy E-visa', '🛂 [CHI VISA] Phí đẩy E-visa'],
  ['Ăn ca nhân viên', '🍱 [CHI VP] Ăn ca nhân viên'],
  ['Thuê văn phòng', '🏢 [CHI VP] Thuê văn phòng'],
  ['Điện nước', '⚡ [CHI VP] Điện nước'],
  ['Nước uống', '💧 [CHI VP] Nước uống'],
  ['Hoa', '💐 [CHI VP] Hoa lễ tân / văn phòng'],
  ['Văn phòng phẩm', '📎 [CHI VP] Văn phòng phẩm'],
  ['Marketing / Ads', '📢 [CHI VP] Marketing / Ads'],
  ['Xe Bus/Taxi có HĐ', '🚕 [CHI VISA] Xe Bus/Taxi có HĐ (Đẩy theo ngày xe)'],
  ['Chi phí khác', '📦 [CHI VP] Chi phí khác']
];
const CATS_THU = [
  ['Thu đặt cọc Bảo mẫu', '👶 [THU BẢO MẪU] Thu tiền khách: Đặt cọc'],
  ['Thu thanh toán đủ Bảo mẫu', '🍼 [THU BẢO MẪU] Thu tiền khách: Thanh toán đủ'],
  ['Thu tiền khách', '💰 [THU VISA] Thu tiền khách Visa / Bus (Đẩy vào Xác nhận THU)'],
  ['Thu khác', '💵 [THU] Thu khác (Lưu kho đối soát)']
];
function copyBankInfo(btn) {{
  const txt = [
    'Bank Account name: BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED',
    'Bank name: Bank for Foreign Trade of Vietnam (Vietcombank)',
    'Account number: 1056275448',
    'SWIFT Code: BFTVVNVX',
    'Recipient address: 12 Duong Quang Ham Street, Nam Nha Trang Ward, Khanh Hoa Province',
    'Postal Code: 57136',
    'Note: Please write the full bank account name clearly. If the name is incomplete, our bank will reject the transfer'
  ].join('\\n');
  navigator.clipboard?.writeText(txt).then(() => {{
    const old = btn.textContent;
    btn.textContent = '✅ Đã copy';
    setTimeout(() => btn.textContent = old, 1800);
  }});
}}
const CATS_SODU = [
  ['Cập nhật số dư tài khoản', '🏦 [SỐ DƯ] Cập nhật số dư tài khoản (Không phát sinh thu/chi)']
];
const THU_SET = new Set(CATS_THU.map(x => x[0]));
const SODU_SET = new Set(CATS_SODU.map(x => x[0]));

let txType = 'Chi';
let editingId = null;
let existingFiles = []; // {{name, url}} đang giữ khi sửa
let preparedFiles = []; // file mới chọn/dán
let allVouchers = [];
let latestByWallet = {{}};
let quickCustomers = [];
let selectedRecordIds = [];

const fmt = n => Math.round(n || 0).toLocaleString('vi-VN') + ' ₫';

// Tự nhớ tên nhân viên trên trình duyệt/điện thoại để lần sau không phải gõ lại
const savedStaff = localStorage.getItem('et_staff_name');
if (savedStaff) document.getElementById('v-staff').value = savedStaff;

function getTxTypeForCategory(cat) {{
  if (SODU_SET.has(cat)) return 'SoDu';
  if (THU_SET.has(cat)) return 'Thu';
  return 'Chi';
}}

function populateAllCategories(preferredCat) {{
  const sel = document.getElementById('v-cat');
  const mkOpts = list => list.map(([val, lbl]) => `<option value="${{val}}">${{lbl}}</option>`).join('');
  sel.innerHTML =
    `<optgroup label="🔴 KHOẢN CHI">${{mkOpts(CATS_CHI)}}</optgroup>` +
    `<optgroup label="🟢 KHOẢN THU">${{mkOpts(CATS_THU)}}</optgroup>` +
    `<optgroup label="🏦 CẬP NHẬT SỐ DƯ">${{mkOpts(CATS_SODU)}}</optgroup>`;
  if (preferredCat && [...CATS_CHI, ...CATS_THU, ...CATS_SODU].some(([val]) => val === preferredCat)) {{
    sel.value = preferredCat;
  }}
  onCategoryChange();
}}

function onCategoryChange() {{
  const cat = document.getElementById('v-cat').value;
  txType = getTxTypeForCategory(cat);
  const badge = document.getElementById('cat-type-badge');
  if (txType === 'Thu') {{
    badge.className = 'badge b-thu';
    badge.textContent = '🟢 Khoản Thu';
  }} else if (txType === 'SoDu') {{
    badge.className = 'badge b-ok';
    badge.textContent = '🏦 Số Dư';
  }} else {{
    badge.className = 'badge b-chi';
    badge.textContent = '🔴 Khoản Chi';
  }}
  document.getElementById('vat-field').style.display = txType === 'Chi' ? 'block' : 'none';
  if (txType !== 'Chi') document.getElementById('v-vat').value = '0';

  const amtField = document.getElementById('amount-field');
  if (amtField) {{
    amtField.style.display = txType === 'SoDu' ? 'none' : 'block';
    if (txType === 'SoDu') document.getElementById('v-amount').value = '0';
  }}

  const isCustLink = (cat === 'Thu tiền khách' || cat === 'Thanh toán Lệ phí EV VN thực tế' || cat === 'Thanh toán Lệ phí Visa Cam thực tế');
  const isBusLink = (cat === 'Thanh toán tiền xe Bus' || cat === 'Xe Bus/Taxi có HĐ');
  document.getElementById('bus-dates-box').style.display = isBusLink ? 'block' : 'none';
  if (isCustLink || isBusLink) {{
    document.getElementById('v-book').value = 'Ngoài sổ - Khách ngoài sổ';
  }}
}}

function onWalletChange() {{
  const w = document.getElementById('v-wallet').value;
  const hint = document.getElementById('bal-hint');
  if (!hint) return;
  const info = latestByWallet[w];
  if (info) {{
    hint.innerHTML = `Số dư gần nhất của <b>${{w}}</b>: <b style="color:#4ade80;">${{fmt(info.balance)}}</b> (ngày ${{info.date}}${{info.staff ? ' · ' + info.staff : ''}})`;
  }} else {{
    hint.textContent = 'Chưa có số dư gần nhất cho tài khoản này — hãy nhập số dư thực tế hiện tại.';
  }}
}}

async function loadLatestBalances() {{
  try {{
    const res = await fetch('/api/balances');
    const data = await res.json();
    latestByWallet = data.latest_by_wallet || {{}};
    onWalletChange();
  }} catch (e) {{}}
}}

async function loadQuickCustomers() {{
  try {{
    const res = await fetch('/api/customers-quick');
    const data = await res.json();
    quickCustomers = data.customers || [];
    renderCustomerOptions();
    renderSelectedCustomerChips();
  }} catch (e) {{}}
}}

function renderCustomerOptions() {{
  const sel = document.getElementById('v-cust-pick');
  const cat = document.getElementById('v-cat').value;
  const isEv = (cat === 'Thanh toán Lệ phí EV VN thực tế');
  const isCam = (cat === 'Thanh toán Lệ phí Visa Cam thực tế');
  const opts = ['<option value="">+ Thêm khách vào bill này (chọn nhiều người cho nhóm)...</option>'];
  for (const c of quickCustomers) {{
    const amt = isEv ? c.ev_fee : (isCam ? c.cam_fee : c.rev);
    const tag = isEv
      ? (c.has_ev ? '✅ Đã có ảnh EV' : '⚠️ Chưa có ảnh EV')
      : (isCam
        ? (c.has_cam ? '✅ Đã có ảnh Visa Cam' : '⚠️ Chưa có ảnh Visa Cam')
        : (c.has_thu ? '✅ Đã có ảnh THU' : '⚠️ Chưa có ảnh THU'));
    const pickedMark = selectedRecordIds.includes(c.record_id) ? '✔ ' : '';
    const label = `${{pickedMark}}${{c.date || 'N/A'}} · ${{c.name}} · ${{fmt(amt)}} · ${{tag}}`;
    opts.push(`<option value="${{c.record_id}}">${{label}}</option>`);
  }}
  sel.innerHTML = opts.join('');
}}

function renderSelectedCustomerChips() {{
  const box = document.getElementById('cust-chips');
  if (!box) return;
  const cat = document.getElementById('v-cat').value;
  const isEv = (cat === 'Thanh toán Lệ phí EV VN thực tế');
  const isCam = (cat === 'Thanh toán Lệ phí Visa Cam thực tế');
  box.innerHTML = selectedRecordIds.map(rid => {{
    const c = quickCustomers.find(x => x.record_id === rid);
    const val = c ? (isEv ? c.ev_fee : (isCam ? c.cam_fee : c.rev)) : 0;
    const label = c ? `${{c.name}} (${{c.date}} · ${{fmt(val)}})` : rid;
    return `<span class="cust-chip">${{label}} <button type="button" onclick="removePickedCustomer('${{rid}}')">✕</button></span>`;
  }}).join('');
}}

function syncFieldsFromPickedCustomers() {{
  if (!selectedRecordIds.length) return;
  const cat = document.getElementById('v-cat').value;
  const isEv = (cat === 'Thanh toán Lệ phí EV VN thực tế');
  const isCam = (cat === 'Thanh toán Lệ phí Visa Cam thực tế');
  let total = 0;
  const names = [];
  for (const rid of selectedRecordIds) {{
    const c = quickCustomers.find(x => x.record_id === rid);
    if (!c) continue;
    total += Number(isEv ? c.ev_fee : (isCam ? c.cam_fee : c.rev)) || 0;
    names.push(`${{c.date}} - ${{c.name}}`);
  }}
  if (total > 0) document.getElementById('v-amount').value = total;
  document.getElementById('v-book').value = 'Ngoài sổ - Khách ngoài sổ';
  const suffix = isEv ? ' (Lệ phí EV VN)' : (isCam ? ' (Lệ phí Visa Cam)' : (names.length > 1 ? ` (Nhóm ${{names.length}} người)` : ''));
  document.getElementById('v-note').value = names.join(' + ') + suffix;
}}

function onPickCustomer() {{
  const sel = document.getElementById('v-cust-pick');
  const rid = sel.value;
  sel.value = '';
  if (!rid) return;
  if (!selectedRecordIds.includes(rid)) {{
    selectedRecordIds.push(rid);
  }}
  renderCustomerOptions();
  renderSelectedCustomerChips();
  syncFieldsFromPickedCustomers();
}}

function removePickedCustomer(rid) {{
  selectedRecordIds = selectedRecordIds.filter(x => x !== rid);
  renderCustomerOptions();
  renderSelectedCustomerChips();
  if (selectedRecordIds.length) syncFieldsFromPickedCustomers();
}}

function compressImage(file) {{
  return new Promise(resolve => {{
    const reader = new FileReader();
    reader.onload = ev => {{
      if (!file.type.startsWith('image/')) {{
        resolve({{ name: file.name, data_url: ev.target.result, isImg: false }});
        return;
      }}
      const img = new Image();
      img.onload = () => {{
        const maxDim = 1500;
        let w = img.width, h = img.height;
        if (w > maxDim || h > maxDim) {{
          if (w >= h) {{ h = Math.round(h * maxDim / w); w = maxDim; }}
          else {{ w = Math.round(w * maxDim / h); h = maxDim; }}
        }}
        const cv = document.createElement('canvas');
        cv.width = w; cv.height = h;
        cv.getContext('2d').drawImage(img, 0, 0, w, h);
        resolve({{ name: file.name.replace(/\\.[^.]+$/, '.jpg'), data_url: cv.toDataURL('image/jpeg', 0.82), isImg: true }});
      }};
      img.src = ev.target.result;
    }};
    reader.readAsDataURL(file);
  }});
}}

function renderPreviews() {{
  const box = document.getElementById('previews');
  const oldHtml = existingFiles.map((f, idx) => `<div class="prev-item" onclick="event.preventDefault();event.stopPropagation();">
    <button type="button" onclick="removeExistingFile(${{idx}})" style="position:absolute;top:2px;right:2px;border:none;background:rgba(239,68,68,0.9);color:#fff;border-radius:50%;width:18px;height:18px;font-size:11px;line-height:18px;cursor:pointer;padding:0;">✕</button>
    ${{/\\.(jpg|jpeg|png|webp|gif)$/i.test(f.name) ? '<img src="'+f.url+'">' : '<div style="font-size:28px;padding:14px 0;">📄</div>'}}
    <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${{f.name}}</div>
  </div>`).join('');
  const newHtml = preparedFiles.map((f, idx) => `<div class="prev-item" onclick="event.preventDefault();event.stopPropagation();">
    <button type="button" onclick="removePreparedFile(${{idx}})" style="position:absolute;top:2px;right:2px;border:none;background:rgba(239,68,68,0.9);color:#fff;border-radius:50%;width:18px;height:18px;font-size:11px;line-height:18px;cursor:pointer;padding:0;">✕</button>
    ${{f.isImg ? '<img src="'+f.data_url+'">' : '<div style="font-size:28px;padding:14px 0;">📄</div>'}}
    <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${{f.name}}</div>
  </div>`).join('');
  box.innerHTML = oldHtml + newHtml;
}}

function removeExistingFile(idx) {{
  existingFiles.splice(idx, 1);
  renderPreviews();
}}

function removePreparedFile(idx) {{
  preparedFiles.splice(idx, 1);
  renderPreviews();
}}

async function handleFiles(fileList) {{
  if (!fileList || !fileList.length) return;
  for (const f of Array.from(fileList)) {{
    preparedFiles.push(await compressImage(f));
  }}
  renderPreviews();
}}

window.addEventListener('paste', async (e) => {{
  const items = e.clipboardData && e.clipboardData.items;
  if (!items) return;
  const pastedFiles = [];
  for (const it of items) {{
    if (it.kind === 'file') {{
      const f = it.getAsFile();
      if (f) {{
        const ext = (f.type && f.type.includes('pdf')) ? 'pdf' : 'png';
        const named = new File([f], f.name && f.name !== 'image.png' ? f.name : ('bill_paste_' + Date.now() + '.' + ext), {{ type: f.type }});
        pastedFiles.push(named);
      }}
    }}
  }}
  if (pastedFiles.length) {{
    e.preventDefault();
    await handleFiles(pastedFiles);
    const box = document.getElementById('upload-box');
    box.style.borderColor = '#22c55e';
    setTimeout(() => box.style.borderColor = '#38bdf8', 700);
  }}
}});

const uBox = document.getElementById('upload-box');
uBox.addEventListener('dragover', e => {{ e.preventDefault(); uBox.style.borderColor = '#22c55e'; }});
uBox.addEventListener('dragleave', () => {{ uBox.style.borderColor = '#38bdf8'; }});
uBox.addEventListener('drop', async e => {{
  e.preventDefault();
  uBox.style.borderColor = '#38bdf8';
  if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {{
    await handleFiles(e.dataTransfer.files);
  }}
}});

function startEdit(vid) {{
  const v = allVouchers.find(x => x.id === vid);
  if (!v) return;
  editingId = vid;
  populateAllCategories(v.category);
  document.getElementById('v-staff').value = v.staff || '';
  document.getElementById('v-date').value = v.date || '{today}';
  document.getElementById('v-book').value = v.book || 'Ngoài sổ - Khách ngoài sổ';
  document.getElementById('v-wallet').value = v.wallet || 'BIDV Cá nhân (8836142054)';
  onWalletChange();
  document.getElementById('v-amount').value = v.amount || '';
  document.getElementById('v-balance').value = (v.current_balance !== null && v.current_balance !== undefined) ? v.current_balance : '';
  document.getElementById('v-vat').value = v.vat_in || 0;
  document.getElementById('v-note').value = v.note || '';
  document.getElementById('v-bus-dates').value = v.bus_dates || '';
  existingFiles = (v.files || []).map(f => ({{ name: f.name, url: f.url }}));
  preparedFiles = [];
  renderPreviews();

  document.getElementById('edit-banner').classList.add('show');
  document.getElementById('form-title').textContent = '✏️ Chỉnh Sửa Phiếu Đã Nộp';
  const btn = document.getElementById('btn-submit');
  btn.classList.add('editing');
  btn.textContent = '💾 Cập Nhật Phiếu & Đồng Bộ Lại';
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
}}

function cancelEdit() {{
  editingId = null;
  existingFiles = [];
  preparedFiles = [];
  document.getElementById('v-amount').value = '';
  document.getElementById('v-balance').value = '';
  document.getElementById('v-vat').value = '0';
  document.getElementById('v-note').value = '';
  document.getElementById('v-bus-dates').value = '';
  document.getElementById('v-files').value = '';
  renderPreviews();
  document.getElementById('edit-banner').classList.remove('show');
  document.getElementById('form-title').textContent = '📤 Lập Phiếu Thu / Chi Mới';
  const btn = document.getElementById('btn-submit');
  btn.classList.remove('editing');
  btn.textContent = '📤 Gửi Báo Cáo & Lưu Chứng Từ';
}}

async function submitVoucher() {{
  const staff = document.getElementById('v-staff').value.trim();
  const cat = document.getElementById('v-cat').value;
  txType = getTxTypeForCategory(cat);
  const amount = txType === 'SoDu' ? 0 : (parseFloat(document.getElementById('v-amount').value) || 0);
  const rawBal = document.getElementById('v-balance').value.trim();
  const currentBalance = rawBal === '' ? null : parseFloat(rawBal);
  const msg = document.getElementById('msg');
  if (!staff) {{
    msg.className = 'msg err'; msg.textContent = 'Vui lòng nhập tên người lập báo cáo.'; return;
  }}
  if (txType === 'SoDu') {{
    if (currentBalance === null || isNaN(currentBalance)) {{
      msg.className = 'msg err'; msg.textContent = 'Vui lòng nhập Số dư hiện tại hợp lệ cho tài khoản.'; return;
    }}
  }} else if (amount <= 0 && preparedFiles.length === 0 && existingFiles.length === 0) {{
    msg.className = 'msg err'; msg.textContent = 'Vui lòng nhập số tiền (> 0) HOẶC chụp/dán ảnh chứng từ để AI Gemini tự đọc số tiền.'; return;
  }}
  localStorage.setItem('et_staff_name', staff);

  const btn = document.getElementById('btn-submit');
  const isEdit = Boolean(editingId);
  btn.disabled = true; btn.textContent = isEdit ? '⏳ Đang cập nhật phiếu...' : '⏳ Đang gửi chứng từ...';
  try {{
    const bodyObj = {{
      id: editingId,
      staff,
      date: document.getElementById('v-date').value,
      tx_type: txType,
      book: document.getElementById('v-book').value,
      wallet: document.getElementById('v-wallet').value,
      category: cat,
      amount,
      current_balance: currentBalance,
      vat_in: txType === 'Chi' ? (parseFloat(document.getElementById('v-vat').value) || 0) : 0,
      note: document.getElementById('v-note').value.trim(),
      bus_dates: document.getElementById('v-bus-dates').value.trim(),
      lark_record_ids: selectedRecordIds.slice(),
      keep_file_urls: existingFiles.map(f => f.url),
      files: preparedFiles.map(f => ({{ name: f.name, data_url: f.data_url }})),
    }};
    let res = await fetch(isEdit ? '/api/vouchers/update' : '/api/vouchers', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify(bodyObj)
    }});
    let data = await res.json();
    if (!isEdit && data.duplicate) {{
      const okOverwrite = confirm(
        '⚠️ DỮ LIỆU NÀY ĐÃ TỒN TẠI TRƯỚC ĐÓ!\\n\\n' +
        (data.message || 'Phát hiện chứng từ trùng lặp.') + '\\n\\n' +
        '• Bấm [OK] để GHI ĐÈ lên dữ liệu cũ (và cập nhật giá bán / số tiền mới nếu có thay đổi).\\n' +
        '• Bấm [Hủy] để dừng lại, tránh nhập trùng.'
      );
      if (!okOverwrite) {{
        msg.className = 'msg err';
        msg.textContent = 'ℹ️ Đã hủy gửi để tránh nhập trùng dữ liệu đã tồn tại.';
        return;
      }}
      bodyObj.overwrite_confirmed = true;
      if (data.existing_voucher_id) bodyObj.overwrite_voucher_id = data.existing_voucher_id;
      btn.textContent = '⏳ Đang ghi đè dữ liệu cũ...';
      res = await fetch('/api/vouchers', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify(bodyObj)
      }});
      data = await res.json();
    }}
    if (data.ok) {{
      msg.className = 'msg ok';
      msg.textContent = (isEdit ? '✅ Đã cập nhật phiếu thành công! (' : (bodyObj.overwrite_confirmed ? '✅ Đã GHI ĐÈ dữ liệu thành công! (' : '✅ Đã lưu chứng từ thành công! (')) + (data.voucher.lark_sync || 'Đã lưu kho') + ')';
      cancelEdit();
      loadList();
      loadLatestBalances();
      loadQuickCustomers();
    }} else {{
      msg.className = 'msg err'; msg.textContent = 'Lỗi: ' + data.error;
    }}
  }} catch (e) {{
    msg.className = 'msg err'; msg.textContent = 'Lỗi kết nối: ' + e;
  }} finally {{
    btn.disabled = false;
    btn.textContent = editingId ? '💾 Cập Nhật Phiếu & Đồng Bộ Lại' : '📤 Gửi Báo Cáo & Lưu Chứng Từ';
  }}
}}

async function deleteVoucher(vid) {{
  if (!confirm('Bạn chắc chắn muốn xóa phiếu này? Ảnh đính kèm / dữ liệu liên quan trên Lark CRM cũng sẽ được gỡ sạch!')) return;
  const msg = document.getElementById('msg');
  msg.className = 'msg ok'; msg.textContent = '⏳ Đang xóa phiếu & gỡ dữ liệu trên Lark CRM...';
  try {{
    const res = await fetch('/api/vouchers/delete', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ id: vid }})
    }});
    const data = await res.json();
    if (data.ok) {{
      if (editingId === vid) cancelEdit();
      msg.className = 'msg ok';
      msg.textContent = '🗑️ Đã xóa phiếu thành công!' + (data.crm_msg ? ' (' + data.crm_msg + ')' : '');
      loadList();
      loadLatestBalances();
    }} else {{
      msg.className = 'msg err'; msg.textContent = 'Không thể xóa: ' + data.error;
    }}
  }} catch (e) {{
    msg.className = 'msg err'; msg.textContent = 'Lỗi kết nối: ' + e;
  }}
}}

async function retrySync(vid) {{
  const msg = document.getElementById('msg');
  msg.className = 'msg ok'; msg.textContent = '⏳ Đang đẩy lại chứng từ lên Lark Base...';
  try {{
    const res = await fetch('/api/vouchers/retry-sync', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ id: vid }})
    }});
    const data = await res.json();
    if (data.ok) {{
      msg.className = 'msg ok';
      msg.textContent = '🔄 Kết quả đồng bộ CRM: ' + (data.voucher.lark_sync || 'Hoàn tất');
      loadList();
    }} else {{
      msg.className = 'msg err'; msg.textContent = 'Lỗi đẩy lại: ' + data.error;
    }}
  }} catch (e) {{
    msg.className = 'msg err'; msg.textContent = 'Lỗi kết nối: ' + e;
  }}
}}

async function loadList() {{
  try {{
    const res = await fetch('/api/vouchers');
    const data = await res.json();
    allVouchers = data.vouchers || [];
    document.getElementById('v-cnt').textContent = allVouchers.length;
    const isBsvItem = v => (
      String(v.wallet || '').includes('1056275448') ||
      String(v.wallet || '').toLowerCase().includes('babysitter') ||
      String(v.category || '').toLowerCase().includes('bảo mẫu')
    );
    const bsvThu = allVouchers.filter(v => v.tx_type === 'Thu' && isBsvItem(v));
    const bsvChi = allVouchers.filter(v => v.tx_type === 'Chi' && isBsvItem(v));
    const bsvThuSum = bsvThu.reduce((acc, v) => acc + (Number(v.amount) || 0), 0);
    const bsvChiSum = bsvChi.reduce((acc, v) => acc + (Number(v.amount) || 0), 0);
    const bsvTotEl = document.getElementById('bsv-rev-total');
    const bsvExpEl = document.getElementById('bsv-exp-total');
    const bsvNetEl = document.getElementById('bsv-net-total');
    const bsvCntEl = document.getElementById('bsv-rev-cnt');
    if (bsvTotEl) bsvTotEl.textContent = fmt(bsvThuSum);
    if (bsvExpEl) bsvExpEl.textContent = fmt(bsvChiSum);
    if (bsvNetEl) bsvNetEl.textContent = fmt(bsvThuSum - bsvChiSum);
    if (bsvCntEl) bsvCntEl.textContent = bsvThu.length + bsvChi.length;
    document.getElementById('v-list').innerHTML = allVouchers.slice(0, 20).map(v => {{
      const canModify = !v.verified || IS_ADMIN;
      const syncTxt = v.lark_sync || '';
      const syncedOk = syncTxt.includes('Đã gắn ảnh') || syncTxt.includes('Đã đẩy Lark') || syncTxt.includes('Đã đẩy số dư');
      const isSoDu = v.tx_type === 'SoDu';
      const badgeCls = v.tx_type === 'Thu' ? 'b-thu' : (isSoDu ? 'b-ok' : 'b-chi');
      const badgeLbl = v.tx_type === 'Thu' ? 'Thu' : (isSoDu ? 'Số dư' : 'Chi');
      const amtColor = v.tx_type === 'Thu' ? '#4ade80' : (isSoDu ? '#38bdf8' : '#f87171');
      const hasBal = v.current_balance !== null && v.current_balance !== undefined;
      const rightVal = isSoDu ? (hasBal ? fmt(v.current_balance) : '0 ₫') : fmt(v.amount);
      return `
      <div class="v-item">
        <div class="v-top">
          <span><span class="badge ${{badgeCls}}">${{badgeLbl}}</span> <strong>${{v.category}}</strong></span>
          <strong style="color:${{amtColor}};">${{rightVal}}</strong>
        </div>
        <div style="font-size:12px;color:#94a3b8;">${{v.date}} · ${{v.staff}} · ${{v.wallet}}</div>
        ${{hasBal ? `<div style="font-size:12px;color:#7dd3fc;margin-top:3px;">🏦 Số dư hiện tại sau GD: <strong>${{fmt(v.current_balance)}}</strong></div>` : ''}}
        ${{v.note ? `<div style="font-size:12.5px;color:#e2e8f0;margin-top:3px;">${{v.note}}</div>` : ''}}
        ${{syncTxt ? `<div style="font-size:11.5px;color:${{syncedOk?'#4ade80':'#fbbf24'}};margin-top:4px;">${{syncedOk?'✅':'ℹ️'}} ${{syncTxt}}</div>` : ''}}
        <div style="margin-top:5px;">
          <span class="badge ${{syncedOk?'b-thu':'b-warn'}}">${{syncedOk ? '✅ Đã đẩy vào CRM' : '⚠️ Chưa đẩy vào CRM'}}</span>
          ${{(v.files||[]).map(f => `<a class="file-link" href="${{f.url}}" target="_blank">📎 ${{f.name}}</a>`).join('')}}
        </div>
        ${{canModify ? `<div class="v-actions">
          <button type="button" class="act-btn act-edit" onclick="startEdit('${{v.id}}')">✏️ Sửa phiếu</button>
          <button type="button" class="act-btn act-del" onclick="deleteVoucher('${{v.id}}')">🗑️ Xóa</button>
          ${{!syncedOk ? `<button type="button" class="act-btn act-sync" onclick="retrySync('${{v.id}}')">🔄 Đẩy lại CRM</button>` : ''}}
        </div>` : ''}}
      </div>`;
    }}).join('') || '<div style="color:#64748b;font-size:13px;">Chưa có chứng từ nào được gửi lên.</div>';
  }} catch (e) {{}}
}}

async function loadStaffQaTasks() {{
  try {{
    const res = await fetch('/api/qa-tasks');
    const data = await res.json();
    const tasks = data.tasks || [];
    window._staffQaMap = {{}};
    tasks.forEach(t => {{ window._staffQaMap[t.qa_key] = t; }});
    const card = document.getElementById('qa-staff-card');
    const cnt = document.getElementById('qa-staff-cnt');
    const list = document.getElementById('qa-staff-list');
    if (!tasks.length) {{
      if (card) card.style.display = 'none';
      return;
    }}
    if (card) card.style.display = 'block';
    const pendingCnt = IS_ADMIN ? tasks.length : tasks.filter(t => t.qa_status === 'REQUESTED').length;
    if (cnt) cnt.textContent = pendingCnt;
    if (list) {{
      list.innerHTML = tasks.map(t => {{
        const replied = t.qa_status === 'STAFF_REPLIED';
        const adminBtns = IS_ADMIN ? `
          <div class="v-actions">
            <button type="button" class="act-btn" style="background:#16a34a;color:#fff;" onclick="adminApproveQaTask('${{t.qa_key}}','resolve')">✔️ QL Duyệt &amp; Đóng</button>
            <button type="button" class="act-btn act-edit" onclick="adminApproveQaTask('${{t.qa_key}}','request_check')">↩️ Yêu cầu sửa lại</button>
          </div>` : '';
        return `
        <div class="v-item" style="border-color:${{replied ? '#38bdf8' : '#ef4444'}};">
          <div class="v-top">
            <strong>${{t.name || '(Chưa rõ)'}} <span style="font-size:11px;color:#94a3b8;">(${{t.source}})</span></strong>
            <span class="badge ${{replied ? 'b-ok' : 'b-chi'}}">${{replied ? '💬 Đã phản hồi — Chờ QL duyệt' : '🔴 Cần tra tin nhắn'}}</span>
          </div>
          <div style="font-size:12px;color:#7dd3fc;">Ngày: ${{t.date || '-'}} · Kênh: ${{t.channel || 'Khác'}}</div>
          <div style="font-size:12px;color:#fca5a5;margin-top:4px;"><strong>${{t.rule_label}}:</strong> ${{t.detail}}</div>
          <div style="font-size:12px;color:#fbbf24;margin-top:4px;">📌 <strong>Yêu cầu QL:</strong> ${{t.manager_note || 'Tra lại lịch sử tin nhắn khách hàng'}}</div>
          ${{replied ? `<div style="font-size:12px;color:#4ade80;margin-top:4px;">✅ Phản hồi của ${{t.staff_name}}: [${{t.staff_result==='FIXED'?'Đã sửa':'Đúng - Ngoại lệ'}}] ${{t.staff_reply}}</div>${{adminBtns}}` : `
          <div class="v-actions">
            <button type="button" class="act-btn" style="background:rgba(34,197,94,0.22);color:#4ade80;" onclick="replyQaTask('${{t.qa_key}}','FIXED')">✅ Đã sửa trên Lark theo tin nhắn</button>
            <button type="button" class="act-btn act-sync" onclick="replyQaTask('${{t.qa_key}}','VALID_EXCEPTION')">ℹ️ Dữ liệu ĐÚNG (Giải trình)</button>
          </div>${{adminBtns}}`}}
        </div>`;
      }}).join('');
    }}
  }} catch (e) {{}}
}}

async function adminApproveQaTask(qaKey, action) {{
  const item = (window._staffQaMap || {{}})[qaKey] || {{}};
  let note = '';
  if (action === 'request_check') {{
    note = prompt('Nhập ghi chú yêu cầu nhân viên kiểm tra/sửa lại (sẽ gửi Telegram):', item.manager_note || 'Vui lòng kiểm tra lại và cập nhật đủ thông tin trên Lark');
    if (note === null) return;
  }} else {{
    note = 'Quản lý đã duyệt hoàn tất';
  }}
  try {{
    const res = await fetch('/api/qa-action', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ qa_key: qaKey, action, manager_note: note, notify_telegram: action === 'request_check', item }})
    }});
    const data = await res.json();
    if (data.ok) {{
      loadStaffQaTasks();
    }} else {{
      alert('❌ Lỗi: ' + (data.error || 'Không thực hiện được'));
    }}
  }} catch (e) {{
    alert('❌ Lỗi kết nối: ' + e);
  }}
}}

async function replyQaTask(qaKey, resultType) {{
  const staff = (document.getElementById('v-staff') || {{}}).value || prompt('Nhập tên của bạn:', 'Nhân viên');
  if (!staff) return;
  const promptTxt = resultType === 'FIXED'
    ? 'Ghi ngắn gọn bạn đã sửa thông tin gì trên Lark (theo tin nhắn khách hàng):'
    : 'Giải trình lý do dữ liệu này là ĐÚNG (theo tin nhắn báo giá/thỏa thuận với khách):';
  const reply = prompt(promptTxt, '');
  if (reply === null || !reply.trim()) return;
  try {{
    const res = await fetch('/api/qa-action', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ qa_key: qaKey, action: 'staff_reply', staff_result: resultType, staff_reply: reply.trim(), staff_name: staff.trim() }})
    }});
    const data = await res.json();
    if (data.ok) {{
      alert('✅ Đã gửi phản hồi cho Quản lý duyệt!');
      loadStaffQaTasks();
    }} else {{
      alert('❌ Lỗi: ' + (data.error || 'Không gửi được'));
    }}
  }} catch (e) {{
    alert('❌ Lỗi kết nối: ' + e);
  }}
}}

populateAllCategories();
loadList();
loadLatestBalances();
loadStaffQaTasks();
</script>
{nav_ui.render_app_nav_bar('/thu-chi', is_admin=is_admin)}
</body>
</html>"""
