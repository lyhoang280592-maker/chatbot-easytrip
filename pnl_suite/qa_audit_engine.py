import base64
import datetime
import hashlib
import io
import json
import os
import pathlib
import re
import statistics
import time
import urllib.error
import urllib.request
from collections import defaultdict

import openpyxl

import generate_pnl_report as engine

BASE_DIR = pathlib.Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)

QA_DECISIONS_FILE = OUT_DIR / "qa_decisions.json"
BIDV_STATEMENTS_FILE = OUT_DIR / "bidv_statements.json"
BIDV_WEBHOOK_DEBUG_FILE = OUT_DIR / "bidv_webhook_debug.json"
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))

QA_TABLE_NAME = "FIN_04_QA_Kiem_Soat_Loi"
BIDV_TABLE_NAME = "FIN_05_Sao_Ke_BIDV"

PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "https://easytrip-p-l-dashboard.onrender.com").rstrip("/")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_TOPIC_ID = os.environ.get("TELEGRAM_TOPIC_ID", "").strip()
TELEGRAM_STAFF_HANDLE = os.environ.get("TELEGRAM_STAFF_HANDLE", "@easytripvisa_co_ltd").strip()
BIDV_WEBHOOK_KEY = os.environ.get("BIDV_WEBHOOK_KEY", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

_QA_CACHE = {"ts": 0.0, "table_id": None, "decisions": {}}
_BIDV_CACHE = {"ts": 0.0, "table_id": None, "items": []}


def _now_str():
    return datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _fmt_vnd(n):
    try:
        return f"{round(float(n)):,}đ".replace(",", ".")
    except Exception:
        return "0đ"


def _load_json_file(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def _save_json_file(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ==============================================================================
# 1. TELEGRAM BOT NOTIFICATION
# ==============================================================================

def get_telegram_config():
    tok = os.environ.get("TELEGRAM_BOT_TOKEN", TELEGRAM_BOT_TOKEN).strip()
    cid = os.environ.get("TELEGRAM_CHAT_ID", TELEGRAM_CHAT_ID).strip()
    handle = os.environ.get("TELEGRAM_STAFF_HANDLE", TELEGRAM_STAFF_HANDLE).strip()
    return tok, cid, handle


def send_telegram_message(text, chat_id=None, topic_id=None):
    tok, default_cid, _ = get_telegram_config()
    cid = str(chat_id).strip() if chat_id is not None else default_cid
    tid = str(topic_id).strip() if topic_id is not None else os.environ.get("TELEGRAM_TOPIC_ID", TELEGRAM_TOPIC_ID).strip()
    if not tok or not cid:
        return False, "Chưa cấu hình TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID trên Render/.env"
    url = f"https://api.telegram.org/bot{tok}/sendMessage"
    payload = {
        "chat_id": cid,
        "text": text,
        "disable_web_page_preview": True,
    }
    if tid and tid.isdigit():
        payload["message_thread_id"] = int(tid)
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.loads(r.read().decode("utf-8"))
        if res.get("ok"):
            return True, "Đã gửi Telegram thành công"
        return False, f"Telegram lỗi: {res.get('description', 'unknown')}"
    except urllib.error.HTTPError as e:
        try:
            err_body = e.read().decode("utf-8")
        except Exception:
            err_body = str(e)
        return False, f"Telegram HTTP {e.code}: {err_body[:120]}"
    except Exception as e:
        return False, f"Telegram lỗi kết nối: {str(e)[:120]}"


def send_qa_request_telegram(item, manager_note):
    _, _, handle = get_telegram_config()
    tag = f"{handle} " if handle else ""
    msg = (
        f"⚠️ [QA TÀI CHÍNH EASY TRIP] {tag}vui lòng kiểm tra lại tin nhắn khách hàng:\n"
        f"• Khách: {item.get('name') or '(Chưa có tên)'} ({item.get('source')})\n"
        f"• Ngày: {item.get('date') or 'Chưa có ngày'} | Kênh: {item.get('channel') or 'Khác'}\n"
        f"• Lỗi phát hiện: {item.get('rule_label')} — {item.get('detail')}\n"
        f"• Yêu cầu Quản lý: {manager_note or 'Tra lại lịch sử tin nhắn báo giá/thanh toán để sửa hoặc giải trình'}\n"
        f"👉 Sửa trên Lark & phản hồi tại: {PUBLIC_BASE_URL}/thu-chi"
    )
    return send_telegram_message(msg)


# ==============================================================================
# 1B. AI VISION OCR ĐỌC ẢNH BILL CHUYỂN KHOẢN (SỐ TIỀN + NGÀY + CHIỀU THU/CHI)
# ==============================================================================

def _guess_mime_from_filename(filename):
    fn = (filename or "").lower()
    if fn.endswith(".png"):
        return "image/png"
    if fn.endswith(".webp"):
        return "image/webp"
    return "image/jpeg"


def ocr_bill_image_with_gemini(raw_bytes, filename="bill.jpg"):
    """Đọc ảnh bill chuyển khoản / thông báo ngân hàng bằng Gemini Vision REST API (không cần SDK ngoài)."""
    api_key = os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY).strip()
    if not api_key or not raw_bytes:
        return None
    mime = _guess_mime_from_filename(filename)
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    prompt = (
        "Bạn là chuyên gia kiểm toán tài chính. Hãy đọc ảnh chứng từ/bill chuyển khoản ngân hàng Việt Nam này "
        "và trả về DUY NHẤT 1 JSON hợp lệ (không markdown, không giải thích) với cấu trúc:\n"
        "{\n"
        '  "is_bank_bill": true hoặc false,\n'
        '  "direction": "VAO" nếu là thông báo NHẬN tiền/tiền cộng (+) vào tài khoản, "RA" nếu là bill chuyển đi/thanh toán/trừ tiền (-), hoặc "UNKNOWN",\n'
        '  "is_evisa_payment": true nếu nội dung thanh toán cho EVISA VIETNAM / E-visa, ngược lại false,\n'
        '  "amount": số nguyên VNĐ chính xác đến từng đồng (VD: 649935, không có dấu phẩy/chấm; nếu không đọc được để 0),\n'
        '  "date": ngày giao dịch định dạng YYYY-MM-DD (chú ý ngày kiểu VN DD/MM/YYYY phải đổi đúng thành YYYY-MM-DD; nếu không thấy để ""),\n'
        '  "time": giờ giao dịch HH:MM:SS nếu có,\n'
        '  "reference": mã tham chiếu/mã giao dịch nếu có,\n'
        '  "summary": tóm tắt cực ngắn 1 dòng (tối đa 80 ký tự)\n'
        "}"
    )
    body = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime, "data": b64}},
            ]
        }],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    raw_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for model_name in ("gemini-2.5-flash", "gemini-3.6-flash"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            req = urllib.request.Request(url, data=raw_body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=25) as r:
                res = json.loads(r.read().decode("utf-8"))
            cands = res.get("candidates") or []
            if not cands:
                continue
            parts = ((cands[0].get("content") or {}).get("parts") or [])
            txt = "".join(p.get("text", "") for p in parts).strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE | re.DOTALL).strip()
            data = json.loads(txt)
            amt = _parse_money_str(data.get("amount"))
            dt = str(data.get("date") or "").strip()[:10]
            if dt and not re.match(r"^20\d{2}-\d{2}-\d{2}$", dt):
                dt = ""
            return {
                "is_bank_bill": bool(data.get("is_bank_bill")),
                "direction": str(data.get("direction") or "UNKNOWN").upper(),
                "is_evisa_payment": bool(data.get("is_evisa_payment")),
                "amount": round(amt) if amt > 0 else 0,
                "date": dt,
                "time": str(data.get("time") or "").strip(),
                "reference": str(data.get("reference") or "").strip(),
                "summary": str(data.get("summary") or "").strip()[:100],
                "model": model_name,
            }
        except Exception:
            continue
    return None


def audit_voucher_bill_ocr(voucher, saved_disk_files, pre_ocr_res=None):
    """
    Chạy ngay khi nhân viên gửi/sửa phiếu có ảnh trên /thu-chi:
    - Tái sử dụng `pre_ocr_res` nếu đã đọc OCR trước đó (tránh gọi trùng Gemini Vision 2 lần!).
    - Đọc số tiền + ngày giao dịch + chiều Thu/Chi trên ảnh bill.
    - Đối chiếu với: (1) số tiền nhân viên nhập, (2) ngày trên phiếu, (3) cột Accounting date & số liệu trên Lark Base.
    - Tự động ghi các lỗi phát hiện vào FIN_04_QA_Kiem_Soat_Loi để hiển thị trên bảng QA Audit.
    """
    if not saved_disk_files and not pre_ocr_res:
        return None, ""

    ocr_res = pre_ocr_res
    if not ocr_res:
        for fname, raw_bytes in saved_disk_files[:2]:
            r = ocr_bill_image_with_gemini(raw_bytes, fname)
            if r and (r.get("amount", 0) > 0 or r.get("date")):
                ocr_res = r
                break
    if not ocr_res:
        return None, ""

    bill_amt = float(ocr_res.get("amount") or 0)
    bill_dt = str(ocr_res.get("date") or "").strip()
    bill_dir = str(ocr_res.get("direction") or "UNKNOWN").upper()
    v_amt = float(voucher.get("amount") or 0)
    v_dt = str(voucher.get("date") or "")[:10]
    v_type = str(voucher.get("tx_type") or "")
    v_cat = str(voucher.get("category") or "")
    v_staff = str(voucher.get("staff") or "Nhân viên")
    vid = str(voucher.get("id") or "")

    refs = voucher.get("lark_refs") or {}
    rids = refs.get("record_ids") or voucher.get("lark_record_ids") or ([voucher["lark_record_id"]] if voucher.get("lark_record_id") else [])
    matched_names = []
    acc_dates = []
    channels = []
    lark_amt_sum = 0.0
    amt_col = "Sales revenue" if v_cat == "Thu tiền khách" else (
        "Lệ phí EV VN thực tế" if v_cat == "Thanh toán Lệ phí EV VN thực tế" else (
            "Lệ phí Visa Cam thực tế" if v_cat == "Thanh toán Lệ phí Visa Cam thực tế" else ""
        )
    )
    if rids:
        try:
            tok = engine.get_lark_token()
            recs = engine.fetch_all_records(tok, engine.TABLE_OFFBOOK_ID, engine.APP_TOKEN)
            id_set = set(rids)
            for rec in recs:
                if rec.get("record_id") in id_set:
                    f = rec.get("fields", {})
                    nm = engine.to_str(f.get("Họ và tên") or f.get("Tên khách (Name)"))
                    if nm:
                        matched_names.append(nm)
                    ad = engine.to_date_str(f.get("Accounting date") or f.get("Accounting Date"))
                    if ad:
                        acc_dates.append(ad)
                    ch = engine.to_str(f.get("Nguồn( Channel)"))
                    if ch:
                        channels.append(ch)
                    if amt_col:
                        lark_amt_sum += engine.to_num(f.get(amt_col))
        except Exception:
            pass

    cust_label = ", ".join(matched_names) or voucher.get("note") or v_cat
    channel_label = ", ".join(sorted(set(channels))) or voucher.get("wallet") or "Khác"
    issues = []

    if v_type == "Chi" and bill_dir == "VAO":
        issues.append((
            "BILL_TYPE_MISMATCH",
            "Up nhầm ảnh THU vào mục CHI",
            "CAO",
            f"NV {v_staff} chọn '{v_cat}' (CHI) nhưng AI đọc ảnh bill là TIỀN VÀO (+{_fmt_vnd(bill_amt)}, {ocr_res.get('summary','')}). Cần gỡ ảnh & up đúng bill chi.",
        ))
    elif v_type == "Thu" and (bill_dir == "RA" or ocr_res.get("is_evisa_payment")):
        issues.append((
            "BILL_TYPE_MISMATCH",
            "Up nhầm ảnh CHI vào mục THU",
            "CAO",
            f"NV {v_staff} chọn '{v_cat}' (THU) nhưng AI đọc ảnh bill là giao dịch CHI ({_fmt_vnd(bill_amt)}, {ocr_res.get('summary','')}).",
        ))

    if bill_amt > 0 and v_amt > 0 and abs(bill_amt - v_amt) > 1000:
        issues.append((
            "BILL_AMOUNT_MISMATCH",
            "Lệch số tiền trên ảnh bill vs NV nhập",
            "CAO",
            f"Ảnh bill ghi {_fmt_vnd(bill_amt)} nhưng NV {v_staff} nhập {_fmt_vnd(v_amt)} (lệch {_fmt_vnd(abs(bill_amt - v_amt))}). Kiểm tra lại bill & sửa số liệu.",
        ))
    elif bill_amt > 0 and amt_col and lark_amt_sum > 0 and abs(bill_amt - lark_amt_sum) > 1000:
        issues.append((
            "BILL_AMOUNT_MISMATCH",
            "Lệch số tiền ảnh bill vs cột trên Lark",
            "CAO",
            f"Ảnh bill ghi {_fmt_vnd(bill_amt)} ≠ tổng cột '{amt_col}' trên Lark ({_fmt_vnd(lark_amt_sum)}).",
        ))

    if bill_dt:
        if acc_dates:
            wrong_acc = [d for d in acc_dates if d != bill_dt]
            if wrong_acc:
                issues.append((
                    "BILL_DATE_MISMATCH",
                    "Lệch ngày bill vs cột Accounting date",
                    "CAO",
                    f"Ngày chuyển khoản trên ảnh bill là {bill_dt} ≠ Accounting date trên Lark ({', '.join(sorted(set(wrong_acc)))}). NV {v_staff} cần sửa lại Accounting date cho khớp ngày bill.",
                ))
        elif rids:
            issues.append((
                "BILL_DATE_MISMATCH",
                "Thiếu Accounting date (có ngày trên bill)",
                "CANH_BAO",
                f"Ảnh bill ghi ngày {bill_dt} nhưng cột Accounting date trên Lark đang trống. NV {v_staff} cần bổ sung Accounting date = {bill_dt}.",
            ))
        if v_dt and v_dt != bill_dt:
            issues.append((
                "BILL_VOUCHER_DATE_MISMATCH",
                "Lệch ngày bill vs ngày chứng từ /thu-chi",
                "CANH_BAO",
                f"Ảnh bill ghi ngày {bill_dt} nhưng NV {v_staff} chọn ngày chứng từ là {v_dt}.",
            ))

    local_map = _load_json_file(QA_DECISIONS_FILE, {})
    for code, label, sev, detail in issues:
        qkey = f"bill_ocr|{vid}|{code}"
        entry = {
            "qa_key": qkey,
            "source": f"AI Đọc Bill ({v_cat})",
            "record_id": vid,
            "date": bill_dt or v_dt,
            "name": cust_label,
            "channel": channel_label,
            "rule_label": label,
            "severity": sev,
            "detail": detail,
            "qa_status": "OPEN",
            "manager_note": "",
            "staff_reply": "",
            "staff_result": "",
            "staff_name": v_staff,
            "updated_at": _now_str(),
        }
        _upsert_qa_decision_lark(entry)
        local_map[qkey] = entry
    if issues:
        _save_json_file(QA_DECISIONS_FILE, local_map)

    ocr_res["issues_count"] = len(issues)
    ocr_res["issues"] = [{"code": c, "label": l, "severity": s, "detail": d} for c, l, s, d in issues]
    ocr_res["acc_dates"] = acc_dates
    if issues:
        status_line = f"⚠️ AI đọc bill ({_fmt_vnd(bill_amt)} · {bill_dt or '?'}): phát hiện {len(issues)} lỗi ({', '.join(l for _, l, _, _ in issues)}) — đã đẩy lên bảng QA Audit"
    else:
        status_line = f"🤖 AI đọc bill: {_fmt_vnd(bill_amt)} · ngày {bill_dt or '?'} — ✅ Khớp số tiền & Accounting date"
    return ocr_res, status_line


# ==============================================================================
# 2. LARK BASE PERSISTENCE: FIN_04_QA_Kiem_Soat_Loi
# ==============================================================================

def _resolve_or_create_qa_table(token):
    if _QA_CACHE.get("table_id"):
        return _QA_CACHE["table_id"]
    tmap = engine.list_lark_tables(token, engine.HR_FIN_APP_TOKEN)
    if QA_TABLE_NAME in tmap:
        _QA_CACHE["table_id"] = tmap[QA_TABLE_NAME][1]
        return _QA_CACHE["table_id"]
    payload = {
        "table": {
            "name": QA_TABLE_NAME,
            "default_view_name": "Nhật ký Kiểm soát QA",
            "fields": [
                {"field_name": "QA Key", "type": 1},
                {"field_name": "Bảng nguồn", "type": 1},
                {"field_name": "Record ID", "type": 1},
                {"field_name": "Ngày", "type": 1},
                {"field_name": "Tên khách", "type": 1},
                {"field_name": "Kênh", "type": 1},
                {"field_name": "Loại lỗi", "type": 1},
                {"field_name": "Mức độ", "type": 1},
                {"field_name": "Chi tiết phát hiện", "type": 1},
                {"field_name": "Trạng thái QA", "type": 1},
                {"field_name": "Yêu cầu Quản lý", "type": 1},
                {"field_name": "Giải trình Nhân viên", "type": 1},
                {"field_name": "Kết quả NV", "type": 1},
                {"field_name": "Người phản hồi", "type": 1},
                {"field_name": "Cập nhật lúc", "type": 1},
            ],
        }
    }
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.HR_FIN_APP_TOKEN}/tables"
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
            _QA_CACHE["table_id"] = tid
            return tid
    return None


def load_qa_decisions(force_refresh=False):
    """Hợp nhất trạng thái QA từ Lark Base FIN_04_QA_Kiem_Soat_Loi và file cục bộ."""
    now = time.time()
    local_map = _load_json_file(QA_DECISIONS_FILE, {})
    lark_map = {}

    if not force_refresh and _QA_CACHE["decisions"] and (now - _QA_CACHE["ts"] < 25):
        lark_map = dict(_QA_CACHE["decisions"])
    else:
        try:
            token = engine.get_lark_token()
            tmap = engine.list_lark_tables(token, engine.HR_FIN_APP_TOKEN)
            if QA_TABLE_NAME in tmap:
                tid = tmap[QA_TABLE_NAME][1]
                _QA_CACHE["table_id"] = tid
                recs = engine.fetch_all_records(token, tid, engine.HR_FIN_APP_TOKEN)
                for rec in recs:
                    f = rec.get("fields", {})
                    qkey = engine.to_str(f.get("QA Key")).strip()
                    if not qkey:
                        continue
                    lark_map[qkey] = {
                        "qa_key": qkey,
                        "lark_record_id": rec.get("record_id", ""),
                        "source": engine.to_str(f.get("Bảng nguồn")),
                        "record_id": engine.to_str(f.get("Record ID")),
                        "date": engine.to_str(f.get("Ngày")),
                        "name": engine.to_str(f.get("Tên khách")),
                        "channel": engine.to_str(f.get("Kênh")),
                        "rule_label": engine.to_str(f.get("Loại lỗi")),
                        "severity": engine.to_str(f.get("Mức độ")),
                        "detail": engine.to_str(f.get("Chi tiết phát hiện")),
                        "qa_status": engine.to_str(f.get("Trạng thái QA")) or "OPEN",
                        "manager_note": engine.to_str(f.get("Yêu cầu Quản lý")),
                        "staff_reply": engine.to_str(f.get("Giải trình Nhân viên")),
                        "staff_result": engine.to_str(f.get("Kết quả NV")),
                        "staff_name": engine.to_str(f.get("Người phản hồi")),
                        "updated_at": engine.to_str(f.get("Cập nhật lúc")),
                    }
                _QA_CACHE["decisions"] = lark_map
                _QA_CACHE["ts"] = now
        except Exception:
            lark_map = dict(_QA_CACHE.get("decisions") or {})

    merged = dict(local_map)
    for k, v in lark_map.items():
        prev = merged.get(k)
        if not prev or (v.get("updated_at") or "") >= (prev.get("updated_at") or ""):
            merged[k] = v
    return merged


def _upsert_qa_decision_lark(entry):
    try:
        token = engine.get_lark_token()
        tid = _resolve_or_create_qa_table(token)
        if not tid:
            return "Đã lưu nội bộ (chưa tạo được bảng FIN_04)"
        fields = {
            "QA Key": str(entry.get("qa_key") or ""),
            "Bảng nguồn": str(entry.get("source") or ""),
            "Record ID": str(entry.get("record_id") or ""),
            "Ngày": str(entry.get("date") or ""),
            "Tên khách": str(entry.get("name") or ""),
            "Kênh": str(entry.get("channel") or ""),
            "Loại lỗi": str(entry.get("rule_label") or ""),
            "Mức độ": str(entry.get("severity") or ""),
            "Chi tiết phát hiện": str(entry.get("detail") or ""),
            "Trạng thái QA": str(entry.get("qa_status") or "OPEN"),
            "Yêu cầu Quản lý": str(entry.get("manager_note") or ""),
            "Giải trình Nhân viên": str(entry.get("staff_reply") or ""),
            "Kết quả NV": str(entry.get("staff_result") or ""),
            "Người phản hồi": str(entry.get("staff_name") or ""),
            "Cập nhật lúc": str(entry.get("updated_at") or _now_str()),
        }
        hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        lark_rid = entry.get("lark_record_id") or ""
        if lark_rid:
            url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.HR_FIN_APP_TOKEN}/tables/{tid}/records/{lark_rid}"
            req = urllib.request.Request(url, data=json.dumps({"fields": fields}, ensure_ascii=False).encode("utf-8"), headers=hdr, method="PUT")
            with urllib.request.urlopen(req, timeout=15) as r:
                res = json.loads(r.read().decode("utf-8"))
            if res.get("code") == 0:
                _QA_CACHE["ts"] = 0.0
                return "Đã cập nhật Lark FIN_04"

        url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.HR_FIN_APP_TOKEN}/tables/{tid}/records"
        req = urllib.request.Request(url, data=json.dumps({"fields": fields}, ensure_ascii=False).encode("utf-8"), headers=hdr, method="POST")
        with urllib.request.urlopen(req, timeout=15) as r:
            res = json.loads(r.read().decode("utf-8"))
        if res.get("code") == 0:
            rid = ((res.get("data") or {}).get("record") or {}).get("record_id", "")
            if rid:
                entry["lark_record_id"] = rid
            _QA_CACHE["ts"] = 0.0
            return "Đã lưu lên Lark FIN_04"
        return f"Đã lưu nội bộ (Lark: {res.get('msg', 'err')})"
    except Exception as e:
        return f"Đã lưu nội bộ ({str(e)[:60]})"


def update_qa_action(payload, is_admin=False):
    """
    action:
      - Admin: 'request_check', 'ignore_valid', 'resolve', 'reopen'
      - Staff: 'staff_reply' (staff_result = 'FIXED' | 'VALID_EXCEPTION')
    """
    action = str(payload.get("action") or "").strip()
    qkey = str(payload.get("qa_key") or "").strip()
    if not qkey:
        raise ValueError("Thiếu qa_key")

    if action in ("request_check", "ignore_valid", "resolve", "reopen") and not is_admin:
        raise PermissionError("Chỉ Quản lý mới có quyền thực hiện thao tác này")

    decisions = load_qa_decisions(force_refresh=False)
    cur = dict(decisions.get(qkey) or {})
    item_meta = payload.get("item") or {}
    for k in ("source", "record_id", "date", "name", "channel", "rule_label", "severity", "detail"):
        if item_meta.get(k):
            cur[k] = item_meta.get(k)
    cur["qa_key"] = qkey
    cur["updated_at"] = _now_str()

    tg_msg = ""
    if action == "request_check":
        cur["qa_status"] = "REQUESTED"
        cur["manager_note"] = str(payload.get("manager_note") or cur.get("manager_note") or "Kiểm tra lại tin nhắn khách hàng để sửa hoặc giải trình").strip()
        if payload.get("notify_telegram", True):
            ok_tg, tg_msg = send_qa_request_telegram(cur, cur["manager_note"])
            cur["telegram_sent"] = ok_tg
    elif action == "ignore_valid":
        cur["qa_status"] = "IGNORED_VALID"
        note = str(payload.get("manager_note") or "").strip()
        if note:
            cur["manager_note"] = note
    elif action == "resolve":
        cur["qa_status"] = "RESOLVED"
        note = str(payload.get("manager_note") or "").strip()
        if note:
            cur["manager_note"] = note
    elif action == "reopen":
        cur["qa_status"] = "OPEN"
    elif action == "staff_reply":
        cur["qa_status"] = "STAFF_REPLIED"
        cur["staff_result"] = str(payload.get("staff_result") or "FIXED").strip()
        cur["staff_reply"] = str(payload.get("staff_reply") or "").strip()
        cur["staff_name"] = str(payload.get("staff_name") or "Nhân viên").strip()
    else:
        raise ValueError(f"Action không hợp lệ: {action}")

    lark_msg = _upsert_qa_decision_lark(cur)
    local_map = _load_json_file(QA_DECISIONS_FILE, {})
    local_map[qkey] = cur
    _save_json_file(QA_DECISIONS_FILE, local_map)
    return cur, lark_msg, tg_msg


# ==============================================================================
# 3. SAO KÊ BIDV REALTIME (WEBHOOK MACRODROID / SEPAY / CASSO) + EXCEL IMPORT
# ==============================================================================

def _resolve_or_create_bidv_table(token):
    if _BIDV_CACHE.get("table_id"):
        return _BIDV_CACHE["table_id"]
    tmap = engine.list_lark_tables(token, engine.HR_FIN_APP_TOKEN)
    if BIDV_TABLE_NAME in tmap:
        _BIDV_CACHE["table_id"] = tmap[BIDV_TABLE_NAME][1]
        return _BIDV_CACHE["table_id"]
    payload = {
        "table": {
            "name": BIDV_TABLE_NAME,
            "default_view_name": "Sao kê BIDV 8836142054",
            "fields": [
                {"field_name": "Tx Hash", "type": 1},
                {"field_name": "Ngày (YYYY-MM-DD)", "type": 1},
                {"field_name": "Thời gian", "type": 1},
                {"field_name": "Chiều GD", "type": 1},
                {"field_name": "Số tiền (VNĐ)", "type": 2},
                {"field_name": "Số dư sau GD (VNĐ)", "type": 2},
                {"field_name": "Nội dung CK", "type": 1},
                {"field_name": "Nguồn đồng bộ", "type": 1},
            ],
        }
    }
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.HR_FIN_APP_TOKEN}/tables"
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
            _BIDV_CACHE["table_id"] = tid
            return tid
    return None


def _make_tx_hash(dt, tx_time, direction, amount, content):
    raw = f"{dt}|{tx_time[:16]}|{direction}|{round(float(amount))}|{(content or '').strip().lower()[:80]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _make_stable_tx_hash(date_str, direction, amount, content, reference="", balance=None):
    """Hash for webhook payloads WITHOUT a transaction timestamp.

    Uses only fields present in the payload (never the current clock), so retrying the
    same webhook always yields the same hash and never duplicates a statement line.
    """
    norm_content = re.sub(r"\s+", " ", str(content or "")).strip().lower()[:120]
    try:
        bal_part = str(round(float(balance))) if balance not in (None, "") else ""
    except (TypeError, ValueError):
        bal_part = str(balance).strip()
    raw = "|".join([
        "nots",
        str(date_str or "").strip()[:10],
        str(direction or ""),
        str(round(float(amount or 0))),
        norm_content,
        str(reference or "").strip(),
        bal_part,
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _parse_money_str(s):
    if s is None:
        return 0.0
    if isinstance(s, (int, float)):
        return float(s)
    cleaned = re.sub(r"[^0-9.-]", "", str(s).replace(",", ""))
    try:
        return float(cleaned)
    except Exception:
        return 0.0


def _log_bidv_webhook_debug(raw_preview, ok, message):
    logs = _load_json_file(BIDV_WEBHOOK_DEBUG_FILE, [])
    logs.insert(0, {
        "time": _now_str(),
        "ok": bool(ok),
        "message": str(message or "")[:180],
        "raw": str(raw_preview or "")[:300],
    })
    _save_json_file(BIDV_WEBHOOK_DEBUG_FILE, logs[:15])


def get_bidv_webhook_debug():
    return _load_json_file(BIDV_WEBHOOK_DEBUG_FILE, [])


def parse_bidv_notification(text):
    """
    Bóc tách thông báo OTT / SMS của BIDV SmartBanking:
    VD1: 'TK 8836142054 tai BIDV +2,500,000 VND luc 06/12/2026 14:20. So du: 45,200,000 VND. ND: NGUYEN VAN A'
    VD2: 'Tai khoan 8836142054: -1,250,000 VND vao luc 06/12/2026 15:05:12. So du hien tai: 43,950,000 VND. Noi dung: ...'
    VD3: 'TK 8836142054 +10.000VND ...' hoặc 'Quý khách vừa nhận 10,000 VND ...'
    """
    raw = (text or "").strip()
    if not raw:
        return None

    # Tìm số tiền kèm dấu + hoặc - (VD: +10,000 VND, +10.000VND, -1.250.000đ)
    m_amt = re.search(r"([+-])\s*([0-9][0-9.,]{2,})\s*(?:VND|VNĐ|đ|d)?", raw, flags=re.IGNORECASE)
    direction = ""
    amount = 0.0
    if m_amt:
        sign = m_amt.group(1)
        direction = "VAO" if sign == "+" else "RA"
        amt_str = m_amt.group(2).replace(".", "").replace(",", "")
        amount = float(amt_str) if amt_str.isdigit() else 0.0
    else:
        # Fallback: 'tăng / nhận / ghi có / vừa nhận / biến động' hoặc 'giảm / ghi nợ / trừ / thanh toán'
        m_tg = re.search(
            r"(tăng|tang|ghi có|ghi co|vừa nhận|vua nhan|nhận được|nhan duoc|nhận|nhan|giảm|giam|ghi nợ|ghi no|trừ|tru|chuyển|chuyen)\s*[:.]?\s*([0-9][0-9.,]{2,})\s*(?:VND|VNĐ|đ|d)?",
            raw,
            flags=re.IGNORECASE,
        )
        if m_tg:
            kw = m_tg.group(1).lower()
            direction = "VAO" if any(k in kw for k in ("tăng", "tang", "có", "co", "nhận", "nhan")) else "RA"
            amt_str = m_tg.group(2).replace(".", "").replace(",", "")
            amount = float(amt_str) if amt_str.isdigit() else 0.0

    if amount <= 0:
        return None

    # Tìm số dư sau GD
    balance = None
    m_bal = re.search(r"(?:so du|số dư|sd|số dư hiện tại|so du hien tai)\s*[:.]?\s*([0-9][0-9.,]{2,})", raw, flags=re.IGNORECASE)
    if m_bal:
        b_str = m_bal.group(1).replace(".", "").replace(",", "")
        if b_str.isdigit():
            balance = float(b_str)

    # Tìm ngày giờ
    now = datetime.datetime.now(VN_TZ)
    dt_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%Y-%m-%d %H:%M:%S")
    parsed_date = ""
    has_time = False
    m_dt = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](20\d{2})(?:\s+(\d{1,2}:\d{2}(?::\d{2})?))?", raw)
    if m_dt:
        d, m, y = int(m_dt.group(1)), int(m_dt.group(2)), int(m_dt.group(3))
        try:
            dt_str = datetime.date(y, m, d).strftime("%Y-%m-%d")
            parsed_date = dt_str
            has_time = bool(m_dt.group(4))
            tpart = m_dt.group(4) or now.strftime("%H:%M:%S")
            if len(tpart) == 5:
                tpart += ":00"
            time_str = f"{dt_str} {tpart}"
        except ValueError:
            pass

    # Tìm nội dung chuyển khoản
    content = raw
    m_nd = re.search(r"(?:ND|Noi dung|Nội dung|N\.D)\s*[:.-]\s*(.+)$", raw, flags=re.IGNORECASE)
    if m_nd:
        content = m_nd.group(1).strip()

    if has_time:
        txh = _make_tx_hash(dt_str, time_str, direction, amount, content)
    else:
        # No timestamp in the notification: never hash the wall clock (retries would duplicate).
        txh = _make_stable_tx_hash(parsed_date, direction, amount, content, balance=balance)

    return {
        "tx_hash": txh,
        "date": dt_str,
        "ym": dt_str[:7],
        "tx_time": time_str,
        "direction": direction,
        "amount": amount,
        "balance": balance,
        "content": content[:250],
        "source": "Realtime OTT/SMS",
    }


def load_bidv_statements(force_refresh=False):
    now = time.time()
    local_items = _load_json_file(BIDV_STATEMENTS_FILE, [])
    lark_items = []

    if not force_refresh and _BIDV_CACHE["items"] and (now - _BIDV_CACHE["ts"] < 30):
        lark_items = list(_BIDV_CACHE["items"])
    else:
        try:
            token = engine.get_lark_token()
            tmap = engine.list_lark_tables(token, engine.HR_FIN_APP_TOKEN)
            if BIDV_TABLE_NAME in tmap:
                tid = tmap[BIDV_TABLE_NAME][1]
                _BIDV_CACHE["table_id"] = tid
                recs = engine.fetch_all_records(token, tid, engine.HR_FIN_APP_TOKEN)
                for rec in recs:
                    f = rec.get("fields", {})
                    txh = engine.to_str(f.get("Tx Hash")).strip()
                    dt = engine.to_str(f.get("Ngày (YYYY-MM-DD)"))[:10]
                    if not dt:
                        continue
                    amt = engine.to_num(f.get("Số tiền (VNĐ)"))
                    bal_raw = f.get("Số dư sau GD (VNĐ)")
                    bal = engine.to_num(bal_raw) if bal_raw not in (None, "") else None
                    lark_items.append({
                        "tx_hash": txh or rec.get("record_id", ""),
                        "date": dt,
                        "ym": dt[:7],
                        "tx_time": engine.to_str(f.get("Thời gian")) or f"{dt} 00:00:00",
                        "direction": engine.to_str(f.get("Chiều GD")) or "VAO",
                        "amount": amt,
                        "balance": bal,
                        "content": engine.to_str(f.get("Nội dung CK")),
                        "source": engine.to_str(f.get("Nguồn đồng bộ")) or "Lark FIN_05",
                    })
                _BIDV_CACHE["items"] = lark_items
                _BIDV_CACHE["ts"] = now
        except Exception:
            lark_items = list(_BIDV_CACHE.get("items") or [])

    by_hash = {}
    for it in lark_items:
        by_hash[it["tx_hash"]] = it
    for it in local_items:
        by_hash.setdefault(it["tx_hash"], it)
    merged = list(by_hash.values())
    merged.sort(key=lambda x: (x.get("tx_time") or x.get("date") or ""), reverse=True)
    return merged


def _save_bidv_txs(new_txs):
    existing = load_bidv_statements(force_refresh=False)
    seen = {x["tx_hash"] for x in existing}
    added = [tx for tx in new_txs if tx and tx["tx_hash"] not in seen]
    if not added:
        return [], "Không có giao dịch mới (đã tồn tại)"

    # Lưu local ngay
    local_items = _load_json_file(BIDV_STATEMENTS_FILE, [])
    local_seen = {x["tx_hash"] for x in local_items}
    for tx in added:
        if tx["tx_hash"] not in local_seen:
            local_items.insert(0, tx)
    _save_json_file(BIDV_STATEMENTS_FILE, local_items[:1500])

    # Đẩy lên Lark FIN_05_Sao_Ke_BIDV
    pushed = 0
    try:
        token = engine.get_lark_token()
        tid = _resolve_or_create_bidv_table(token)
        if tid:
            hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
            url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{engine.HR_FIN_APP_TOKEN}/tables/{tid}/records"
            for tx in added:
                fields = {
                    "Tx Hash": tx["tx_hash"],
                    "Ngày (YYYY-MM-DD)": tx["date"],
                    "Thời gian": tx["tx_time"],
                    "Chiều GD": tx["direction"],
                    "Số tiền (VNĐ)": float(tx["amount"]),
                    "Nội dung CK": tx["content"],
                    "Nguồn đồng bộ": tx["source"],
                }
                if tx.get("balance") is not None:
                    fields["Số dư sau GD (VNĐ)"] = float(tx["balance"])
                req = urllib.request.Request(url, data=json.dumps({"fields": fields}, ensure_ascii=False).encode("utf-8"), headers=hdr, method="POST")
                with urllib.request.urlopen(req, timeout=15) as r:
                    res = json.loads(r.read().decode("utf-8"))
                if res.get("code") == 0:
                    pushed += 1
            _BIDV_CACHE["ts"] = 0.0
    except Exception:
        pass

    # Nếu giao dịch mới nhất có số dư -> tự động đẩy snapshot vào FIN_03_So_Du_Thuc_Te
    latest_with_bal = next((tx for tx in added if tx.get("balance") is not None), None)
    if latest_with_bal:
        try:
            import voucher_portal as vp
            vp._try_push_balance_lark({
                "id": f"bidv_{latest_with_bal['tx_hash']}",
                "date": latest_with_bal["date"],
                "created_at": latest_with_bal["tx_time"],
                "wallet": "BIDV Cá nhân (8836142054)",
                "current_balance": latest_with_bal["balance"],
                "staff": "BIDV Auto",
                "category": "Cập nhật số dư tài khoản",
                "tx_type": "SoDu",
                "amount": latest_with_bal["amount"],
                "note": f"Auto BIDV ({latest_with_bal['direction']}): {latest_with_bal['content'][:80]}",
            })
        except Exception:
            pass

    return added, f"Đã ghi nhận {len(added)} giao dịch BIDV mới (Lark FIN_05: {pushed}/{len(added)})"


def ingest_bidv_webhook(payload):
    """Hỗ trợ MacroDroid / iOS Shortcuts (text/message), SePay JSON, và Casso JSON."""
    parsed = []
    if isinstance(payload, dict):
        # 1. Casso format: {"data": [...]}
        if isinstance(payload.get("data"), list):
            for it in payload["data"]:
                amt = float(it.get("amount") or 0)
                if amt == 0:
                    continue
                direction = "VAO" if amt > 0 else "RA"
                raw_when = str(it.get("when") or "").strip()
                content = str(it.get("description") or "")
                bal = it.get("cusum_balance")
                if raw_when:
                    when = raw_when
                    txh = _make_tx_hash(when[:10], when, direction, abs(amt), content)
                else:
                    when = _now_str()  # display only; NOT part of the hash
                    txh = _make_stable_tx_hash(
                        "", direction, abs(amt), content,
                        reference=it.get("tid") or it.get("id") or "", balance=bal,
                    )
                dt = when[:10]
                parsed.append({
                    "tx_hash": txh,
                    "date": dt,
                    "ym": dt[:7],
                    "tx_time": when,
                    "direction": direction,
                    "amount": abs(amt),
                    "balance": float(bal) if bal is not None else None,
                    "content": content[:250],
                    "source": "Casso Webhook",
                })
        # 2. SePay format: {"transferType": "in"/"out", "transferAmount": ...}
        elif payload.get("transferAmount") is not None:
            amt = abs(float(payload.get("transferAmount") or 0))
            if amt > 0:
                direction = "VAO" if str(payload.get("transferType") or "").lower() == "in" else "RA"
                raw_when = str(payload.get("transactionDate") or "").strip()
                content = str(payload.get("content") or payload.get("description") or "")
                bal = payload.get("accumulated")
                if raw_when:
                    when = raw_when
                    txh = _make_tx_hash(when[:10], when, direction, amt, content)
                else:
                    # Timestamp missing: deterministic hash from stable payload fields only,
                    # so a retried webhook never creates a duplicate statement entry.
                    when = _now_str()  # display only; NOT part of the hash
                    txh = _make_stable_tx_hash(
                        payload.get("date") or "", direction, amt, content,
                        reference=payload.get("referenceCode") or payload.get("id") or "",
                        balance=bal,
                    )
                dt = when[:10]
                parsed.append({
                    "tx_hash": txh,
                    "date": dt,
                    "ym": dt[:7],
                    "tx_time": when,
                    "direction": direction,
                    "amount": amt,
                    "balance": float(bal) if bal is not None else None,
                    "content": content[:250],
                    "source": "SePay Webhook",
                })
        # 3. MacroDroid / Android / iOS raw notification text
        else:
            raw_text = (
                payload.get("text")
                or payload.get("message")
                or payload.get("not_text")
                or payload.get("body")
                or payload.get("content")
                or ""
            )
            title = str(payload.get("title") or "").strip()
            combined = f"{title} {raw_text}".strip()
            tx = parse_bidv_notification(combined)
            if tx:
                parsed.append(tx)
    elif isinstance(payload, str):
        tx = parse_bidv_notification(payload)
        if tx:
            parsed.append(tx)

    if not parsed:
        msg = "Không nhận diện được số tiền giao dịch BIDV trong dữ liệu gửi lên"
        _log_bidv_webhook_debug(payload, False, msg)
        return [], msg
    added, msg = _save_bidv_txs(parsed)
    _log_bidv_webhook_debug(payload, True, msg)
    return added, msg


def import_bidv_excel(raw_bytes):
    """Đọc file Excel (.xlsx) sao kê tải từ BIDV SmartBanking và lưu vào FIN_05_Sao_Ke_BIDV."""
    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return [], "File Excel trống"

    # Tìm dòng header
    header_idx = -1
    col_map = {}
    for idx, row in enumerate(rows[:30]):
        cells = [str(c or "").strip().lower() for c in row]
        joined = " | ".join(cells)
        if ("ngày" in joined or "date" in joined) and ("nội dung" in joined or "diễn giải" in joined or "description" in joined or "phát sinh" in joined or "số tiền" in joined):
            header_idx = idx
            for ci, c in enumerate(cells):
                if "ngày" in c or "date" in c or "thời gian" in c:
                    col_map.setdefault("date", ci)
                elif "ghi có" in c or "phát sinh có" in c or "credit" in c or "tiền vào" in c:
                    col_map["credit"] = ci
                elif "ghi nợ" in c or "phát sinh nợ" in c or "debit" in c or "tiền ra" in c:
                    col_map["debit"] = ci
                elif "số tiền" in c or "amount" in c:
                    col_map.setdefault("amount", ci)
                elif "số dư" in c or "balance" in c:
                    col_map["balance"] = ci
                elif "nội dung" in c or "diễn giải" in c or "description" in c or "mô tả" in c:
                    col_map["content"] = ci
            break

    if header_idx < 0:
        return [], "Không tìm thấy dòng tiêu đề chuẩn (Ngày / Ghi có / Ghi nợ / Nội dung) trong file Excel BIDV"

    parsed = []
    for row in rows[header_idx + 1:]:
        if not row or all(c is None or str(c).strip() == "" for c in row):
            continue
        raw_dt = row[col_map["date"]] if "date" in col_map and col_map["date"] < len(row) else None
        if raw_dt is None:
            continue
        dt_str = ""
        time_str = ""
        if isinstance(raw_dt, (datetime.datetime, datetime.date)):
            dt_str = raw_dt.strftime("%Y-%m-%d")
            time_str = raw_dt.strftime("%Y-%m-%d %H:%M:%S") if isinstance(raw_dt, datetime.datetime) else f"{dt_str} 00:00:00"
        else:
            s_dt = str(raw_dt).strip()
            m1 = re.search(r"(\d{1,2})[/-](\d{1,2})[/-](20\d{2})(?:\s+(\d{1,2}:\d{2}(?::\d{2})?))?", s_dt)
            m2 = re.search(r"(20\d{2})[/-](\d{1,2})[/-](\d{1,2})", s_dt)
            if m1:
                try:
                    dt_str = datetime.date(int(m1.group(3)), int(m1.group(2)), int(m1.group(1))).strftime("%Y-%m-%d")
                    tpart = m1.group(4) or "00:00:00"
                    time_str = f"{dt_str} {tpart}"
                except ValueError:
                    continue
            elif m2:
                dt_str = f"{m2.group(1)}-{int(m2.group(2)):02d}-{int(m2.group(3)):02d}"
                time_str = f"{dt_str} 00:00:00"
            else:
                continue

        credit = _parse_money_str(row[col_map["credit"]]) if "credit" in col_map and col_map["credit"] < len(row) else 0.0
        debit = _parse_money_str(row[col_map["debit"]]) if "debit" in col_map and col_map["debit"] < len(row) else 0.0
        single_amt = _parse_money_str(row[col_map["amount"]]) if "amount" in col_map and col_map["amount"] < len(row) else 0.0

        direction = ""
        amount = 0.0
        if credit > 0:
            direction, amount = "VAO", abs(credit)
        elif debit != 0:
            direction, amount = "RA", abs(debit)
        elif single_amt != 0:
            direction = "VAO" if single_amt > 0 else "RA"
            amount = abs(single_amt)
        else:
            continue

        bal = _parse_money_str(row[col_map["balance"]]) if "balance" in col_map and col_map["balance"] < len(row) else None
        content = str(row[col_map["content"]] or "").strip() if "content" in col_map and col_map["content"] < len(row) else ""
        parsed.append({
            "tx_hash": _make_tx_hash(dt_str, time_str, direction, amount, content),
            "date": dt_str,
            "ym": dt_str[:7],
            "tx_time": time_str,
            "direction": direction,
            "amount": amount,
            "balance": bal if bal else None,
            "content": content[:250],
            "source": "Excel BIDV",
        })

    if not parsed:
        return [], "Không đọc được dòng giao dịch nào trong file Excel"
    return _save_bidv_txs(parsed)


# ==============================================================================
# 4. BỘ MÁY QUÉT LỖI QA TỰ ĐỘNG (4 NHÓM QUY TẮC) & ĐỐI SOÁT BIDV
# ==============================================================================

def _days_between(d1, d2):
    try:
        dt1 = datetime.date.fromisoformat(d1[:10])
        dt2 = datetime.date.fromisoformat(d2[:10])
        return abs((dt1 - dt2).days)
    except Exception:
        return 999


def run_qa_audit(main_recs, off_recs, vouchers=None, bidv_txs=None, balance_entries=None):
    vouchers = list(vouchers or [])
    bidv_txs = list(bidv_txs if bidv_txs is not None else load_bidv_statements(force_refresh=False))
    decisions = load_qa_decisions(force_refresh=False)

    # 1. Tính trung vị Sales revenue theo từng Loại dịch vụ để bắt bất thường tăng/giảm đột biến
    rev_by_service = defaultdict(list)
    rec_by_id = {}
    all_items = []
    for src_key, recs in (("main", main_recs), ("offbook", off_recs)):
        for rec in recs:
            f = rec.get("fields", {})
            rec_id = rec.get("record_id", "")
            rec_by_id[rec_id] = (src_key, rec)
            svc = engine.to_str(f.get("Loại dịch vụ (type)")) or "Khác"
            rev = engine.to_num(f.get("Sales revenue"))
            if rev > 0 and svc != "Khác":
                rev_by_service[svc.lower()].append(rev)
            all_items.append((src_key, rec))

    median_by_service = {
        svc: statistics.median(vals)
        for svc, vals in rev_by_service.items()
        if len(vals) >= 3 and statistics.median(vals) > 0
    }

    findings = []
    dup_tracker = defaultdict(list)
    total_records_by_ym = defaultdict(int)
    error_records_by_ym = defaultdict(set)

    def add_finding(src_key, rec_id, ym, dt, name, channel, service, rev, cost, profit, rule_code, rule_label, severity, detail):
        source_lbl = "Data KH 2026" if src_key == "main" else ("Khách ngoài sổ" if src_key == "offbook" else "Phiếu /thu-chi")
        qkey = f"{src_key}|{rec_id}|{rule_code}"
        dec = decisions.get(qkey) or {}
        qa_status = dec.get("qa_status") or "OPEN"
        findings.append({
            "qa_key": qkey,
            "source_key": src_key,
            "source": source_lbl,
            "record_id": rec_id,
            "ym": ym,
            "date": dt,
            "name": name,
            "channel": channel or "Khác",
            "service": service or "Khác",
            "rev": rev,
            "cost": cost,
            "profit": profit,
            "rule_code": rule_code,
            "rule_label": rule_label,
            "severity": severity,
            "detail": detail,
            "qa_status": qa_status,
            "manager_note": dec.get("manager_note") or "",
            "staff_reply": dec.get("staff_reply") or "",
            "staff_result": dec.get("staff_result") or "",
            "staff_name": dec.get("staff_name") or "",
            "updated_at": dec.get("updated_at") or "",
        })
        if qa_status not in ("IGNORED_VALID", "RESOLVED") and src_key in ("main", "offbook"):
            error_records_by_ym[ym].add(f"{src_key}:{rec_id}")

    # 2. Quét từng dòng của Data KH 2026 & Khách ngoài sổ
    for src_key, rec in all_items:
        f = rec.get("fields", {})
        rec_id = rec.get("record_id", "")
        if src_key == "main":
            name = engine.to_str(f.get("Tên khách (Name)"))
            acc_date = engine.to_date_str(f.get("Accounting Date"))
            ev_date = engine.to_date_str(f.get("Event Date"))
            status = engine.to_str(f.get("Transaction Status")) or "Chưa gắn trạng thái"
        else:
            name = engine.to_str(f.get("Họ và tên"))
            acc_date = engine.to_date_str(f.get("Accounting date"))
            ev_date = engine.to_date_str(f.get("Event date"))
            status = engine.to_str(f.get("Transaction status")) or "Chưa gắn trạng thái"

        eff_date = acc_date or ev_date
        ym = eff_date[:7] if len(eff_date) >= 7 else "Chưa có ngày"
        service = engine.to_str(f.get("Loại dịch vụ (type)"))
        channel = engine.to_str(f.get("Nguồn( Channel)"))

        rev = engine.to_num(f.get("Sales revenue"))
        bus_lh = engine.to_num(f.get("Liên Hưng Bus"))
        bus_tx = engine.to_num(f.get("Bus / Taxi"))
        ev_vn_real = engine.to_num(f.get("Lệ phí EV VN thực tế"))
        ev_vn_ai = engine.to_num(f.get("Lệ phí EV VN for AI"))
        ev_vn = ev_vn_real if ev_vn_real > 0 else ev_vn_ai
        p_luan = engine.to_num(f.get("Mr. Luân"))
        p_tung = engine.to_num(f.get("Mr. Tùng"))
        v_laos = engine.to_num(f.get("Visa Laos"))
        v_cam_real = engine.to_num(f.get("Lệ phí Visa Cam thực tế"))
        v_cam_ai = engine.to_num(f.get("Lệ phí visa Cam for AI"))
        v_cam = v_cam_real if v_cam_real > 0 else v_cam_ai
        extra = engine.to_num(f.get("Extra"))

        total_cost_f = engine.to_num(f.get("Total cost"))
        calc_cost = bus_lh + bus_tx + ev_vn + p_luan + p_tung + v_laos + v_cam + extra
        cost = total_cost_f if total_cost_f > 0 else calc_cost
        profit_f = engine.to_num(f.get("Lợi nhuận trước thuế"))
        profit = profit_f if profit_f != 0 else (rev - cost)

        # Bỏ qua các dòng trắng hoàn toàn trên Lark
        if not name and rev == 0 and cost == 0:
            continue
        total_records_by_ym[ym] += 1

        st_l = status.lower()
        svc_l = (service or "").lower()
        is_free = any(k in svc_l for k in ("baby free", "free", "miễn phí", "mien phi")) or ("sponsor" in st_l)
        has_thu_proof = isinstance(f.get("Xác nhận THU"), list) and len(f.get("Xác nhận THU")) > 0
        has_paid_inv = isinstance(f.get("Paid Invoice"), list) and len(f.get("Paid Invoice")) > 0
        ev_file_cnt = len(f.get("EV")) if isinstance(f.get("EV"), list) else 0
        has_paid_tag = has_thu_proof or any(k in st_l for k in ("đã thanh toán", "qr vcb", "qr bidv", "qr vrb", "qr mr", "paid"))
        is_pending_or_cash = any(k in st_l for k in ("đợi thanh toán", "chưa thanh toán", "unpaid", "cash", "skimming"))

        # --- NHÓM 1: THIẾU DỮ LIỆU & CHỨNG TỪ ---
        if not eff_date:
            add_finding(src_key, rec_id, ym, "", name, channel, service, rev, cost, profit,
                        "MISSING_DATE", "Thiếu ngày hạch toán/đi", "CANH_BAO",
                        "Cả Accounting Date và Event Date đều trống → bị rơi ra ngoài báo cáo tháng.")

        if not service or not channel:
            miss = [x for x, v in (("Loại dịch vụ", service), ("Nguồn/Kênh", channel)) if not v]
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "MISSING_META", "Thiếu phân loại/kênh KH", "CANH_BAO",
                        f"Đang trống: {', '.join(miss)}. Cần bổ sung để truy vết nguồn tin nhắn.")

        if cost > 0 and rev == 0 and not is_free and not is_pending_or_cash:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "MISSING_REV", "Có chi phí nhưng chưa có Doanh thu", "CAO",
                        f"Đã phát sinh chi phí {_fmt_vnd(cost)} nhưng Sales revenue = 0đ. Kiểm tra lại tin nhắn xem khách đã thanh toán chưa hoặc quên nhập.")

        if rev > 0 and cost == 0 and not is_free:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "MISSING_COST", "Có doanh thu nhưng chưa có Chi phí", "CANH_BAO",
                        f"Sales revenue = {_fmt_vnd(rev)} nhưng Total cost = 0đ (nguy cơ lãi ảo do quên nhập Bus/EV).")

        if src_key == "offbook" and has_paid_tag and (not is_pending_or_cash) and rev > 0 and not has_thu_proof:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "MISSING_THU_PROOF", "Thiếu ảnh Xác nhận THU", "CAO",
                        f"Trạng thái '{status}' ({_fmt_vnd(rev)}) nhưng cột 'Xác nhận THU' chưa có ảnh bill chuyển khoản.")

        if src_key == "main" and ev_file_cnt >= 1 and not has_paid_inv:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "MISSING_PAID_INV", "Thiếu Paid Invoice (Sổ chính)", "CANH_BAO",
                        f"Đã có {ev_file_cnt} file EV nhưng chưa đính kèm Paid Invoice để hoàn thiện hồ sơ thuế.")

        # --- NHÓM 2: LỆCH SỐ LIỆU & CÔNG THỨC ---
        if src_key == "offbook" and ev_vn_real == 0 and ev_vn_ai > 0:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "USING_AI_EV_FEE", "Chưa nhập Lệ phí EV thực tế", "CANH_BAO",
                        f"Đang phải lấy số ước tính 'for AI' ({_fmt_vnd(ev_vn_ai)}) do cột 'Lệ phí EV VN thực tế' đang trống.")

        if total_cost_f > 0 and calc_cost > 0 and abs(total_cost_f - calc_cost) > 1000:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "COST_MISMATCH", "Lệch công thức Total cost", "CAO",
                        f"Cột Total cost ({_fmt_vnd(total_cost_f)}) ≠ tổng các cột chi phí thành phần ({_fmt_vnd(calc_cost)}).")

        if profit_f != 0 and abs(profit_f - (rev - cost)) > 1000:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "PROFIT_MISMATCH", "Lệch Lợi nhuận trước thuế", "CAO",
                        f"Cột Lợi nhuận ({_fmt_vnd(profit_f)}) ≠ Doanh thu - Chi phí ({_fmt_vnd(rev - cost)}).")

        # --- NHÓM 3: BẤT THƯỜNG TĂNG/GIẢM ĐỘT BIẾN ---
        if profit < 0 and not is_free:
            add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                        "NEGATIVE_PROFIT", "Đơn bị LỖ bất thường", "CAO",
                        f"Doanh thu {_fmt_vnd(rev)} < Chi phí {_fmt_vnd(cost)} → Lỗ {_fmt_vnd(abs(profit))}. Tra lại tin nhắn báo giá & chi phí ngay.")

        if rev > 0 and svc_l in median_by_service and not is_free:
            med = median_by_service[svc_l]
            ratio = rev / med
            if ratio < 0.55 or ratio > 1.65:
                trend = "TĂNG đột biến" if ratio > 1.65 else "GIẢM đột biến"
                add_finding(src_key, rec_id, ym, eff_date, name, channel, service, rev, cost, profit,
                            "ANOMALY_REVENUE", f"Số tiền {trend}", "CAO",
                            f"Sales revenue {_fmt_vnd(rev)} lệch mạnh so với mức phổ biến của '{service}' ({_fmt_vnd(med)}, gấp {ratio:.2f}x). Kiểm tra lỗi gõ thừa/thiếu số 0 hoặc báo giá trong tin nhắn.")

        if name and ev_date and rev > 0:
            dup_key = (src_key, name.strip().lower(), ev_date, round(rev))
            dup_tracker[dup_key].append((rec_id, ym, channel, service, rev, cost, profit))

    # Kiểm tra trùng lặp
    for (src_key, cname, ev_date, r_amt), grp in dup_tracker.items():
        if len(grp) >= 2:
            for rec_id, ym, channel, service, rev, cost, profit in grp[1:]:
                add_finding(src_key, rec_id, ym, ev_date, cname.title(), channel, service, rev, cost, profit,
                            "DUPLICATE_SUSPECT", "Nghi ngờ nhập trùng dòng", "CANH_BAO",
                            f"Có {len(grp)} dòng giống hệt Tên + Ngày đi ({ev_date}) + Doanh thu ({_fmt_vnd(r_amt)}). Xác nhận khách mua 2 suất hay nhập đúp.")

    # 3. Đối chiếu Phiếu /thu-chi vs Lark Base (Khách ngoài sổ)
    for v in vouchers:
        cat = v.get("category") or ""
        v_amt = float(v.get("amount") or 0)
        if v_amt <= 0:
            continue
        refs = v.get("lark_refs") or {}
        rids = refs.get("record_ids") or v.get("lark_record_ids") or ([v["lark_record_id"]] if v.get("lark_record_id") else [])
        if not rids:
            continue
        dt = (v.get("date") or "")[:10]
        ym = dt[:7] if len(dt) >= 7 else "Chưa có ngày"

        if cat == "Thu tiền khách":
            lark_sum = 0.0
            names = []
            for rid in rids:
                pair = rec_by_id.get(rid)
                if pair:
                    f = pair[1].get("fields", {})
                    lark_sum += engine.to_num(f.get("Sales revenue"))
                    names.append(engine.to_str(f.get("Họ và tên") or f.get("Tên khách (Name)")))
            if lark_sum > 0 and abs(lark_sum - v_amt) > 5000:
                add_finding("voucher", v.get("id", ""), ym, dt, ", ".join(names) or v.get("note", "")[:40],
                            v.get("wallet", ""), cat, v_amt, 0, 0,
                            "VOUCHER_THU_MISMATCH", "Lệch tiền THU (Phiếu vs Lark)", "CAO",
                            f"Phiếu /thu-chi ({v.get('staff')}): {_fmt_vnd(v_amt)} ≠ Tổng Sales revenue trên Lark ({_fmt_vnd(lark_sum)}). Tra lại tin nhắn báo giá & bill chuyển khoản.")

        elif cat == "Thanh toán Lệ phí EV VN thực tế":
            lark_sum = 0.0
            names = []
            for rid in rids:
                pair = rec_by_id.get(rid)
                if pair:
                    f = pair[1].get("fields", {})
                    lark_sum += engine.to_num(f.get("Lệ phí EV VN thực tế"))
                    names.append(engine.to_str(f.get("Họ và tên") or f.get("Tên khách (Name)")))
            if lark_sum > 0 and abs(lark_sum - v_amt) > 5000:
                add_finding("voucher", v.get("id", ""), ym, dt, ", ".join(names) or v.get("note", "")[:40],
                            v.get("wallet", ""), cat, 0, v_amt, 0,
                            "VOUCHER_EV_MISMATCH", "Lệch tiền chi EV (Phiếu vs Lark)", "CAO",
                            f"Phiếu chi EV ({v.get('staff')}): {_fmt_vnd(v_amt)} ≠ Tổng Lệ phí EV thực tế trên Lark ({_fmt_vnd(lark_sum)}).")

        elif cat == "Thanh toán Lệ phí Visa Cam thực tế":
            lark_sum = 0.0
            names = []
            for rid in rids:
                pair = rec_by_id.get(rid)
                if pair:
                    f = pair[1].get("fields", {})
                    lark_sum += engine.to_num(f.get("Lệ phí Visa Cam thực tế"))
                    names.append(engine.to_str(f.get("Họ và tên") or f.get("Tên khách (Name)")))
            if lark_sum > 0 and abs(lark_sum - v_amt) > 5000:
                add_finding("voucher", v.get("id", ""), ym, dt, ", ".join(names) or v.get("note", "")[:40],
                            v.get("wallet", ""), cat, 0, v_amt, 0,
                            "VOUCHER_CAM_MISMATCH", "Lệch tiền chi Visa Cam (Phiếu vs Lark)", "CAO",
                            f"Phiếu chi Visa Cam ({v.get('staff')}): {_fmt_vnd(v_amt)} ≠ Tổng Lệ phí Visa Cam thực tế trên Lark ({_fmt_vnd(lark_sum)}).")

    # 3B. Nạp các lỗi AI Đọc Bill (bill_ocr|*) đã lưu bền vững trên FIN_04_QA_Kiem_Soat_Loi
    existing_keys = {f["qa_key"] for f in findings}
    for qkey, dec in decisions.items():
        if not qkey.startswith("bill_ocr|") or qkey in existing_keys:
            continue
        dt = dec.get("date") or ""
        ym = dt[:7] if len(dt) >= 7 else "Chưa có ngày"
        parts = qkey.split("|")
        rule_code = parts[2] if len(parts) >= 3 else "BILL_OCR"
        findings.append({
            "qa_key": qkey,
            "source_key": "voucher",
            "source": dec.get("source") or "AI Đọc Bill (/thu-chi)",
            "record_id": dec.get("record_id") or "",
            "ym": ym,
            "date": dt,
            "name": dec.get("name") or "(Chưa rõ)",
            "channel": dec.get("channel") or "Khác",
            "service": f"NV: {dec.get('staff_name') or 'Nhân viên'}",
            "rev": 0.0,
            "cost": 0.0,
            "profit": 0.0,
            "rule_code": rule_code,
            "rule_label": dec.get("rule_label") or "Lỗi đối chiếu ảnh bill",
            "severity": dec.get("severity") or "CAO",
            "detail": dec.get("detail") or "",
            "qa_status": dec.get("qa_status") or "OPEN",
            "manager_note": dec.get("manager_note") or "",
            "staff_reply": dec.get("staff_reply") or "",
            "staff_result": dec.get("staff_result") or "",
            "staff_name": dec.get("staff_name") or "",
            "updated_at": dec.get("updated_at") or "",
        })

    # Sắp xếp: REQUESTED & STAFF_REPLIED & CAO lên đầu
    status_order = {"STAFF_REPLIED": 0, "REQUESTED": 1, "OPEN": 2, "IGNORED_VALID": 3, "RESOLVED": 4}
    sev_order = {"CAO": 0, "CANH_BAO": 1}
    findings.sort(key=lambda x: (status_order.get(x["qa_status"], 9), sev_order.get(x["severity"], 9), -(x["rev"] or 0), x["date"] or ""))

    # 4. Đối soát Sao kê BIDV 2 chiều
    bidv_recon = reconcile_bidv_statements(bidv_txs, all_items, vouchers)

    # 5. Tính thống kê tổng hợp theo tháng
    summary_by_ym = {}
    all_yms = sorted(set(total_records_by_ym.keys()) | {f["ym"] for f in findings})
    for ym in all_yms:
        tot = total_records_by_ym.get(ym, 0)
        err_cnt = len(error_records_by_ym.get(ym, set()))
        acc = round(max(0.0, (tot - err_cnt) / tot * 100.0), 1) if tot > 0 else 100.0
        ym_f = [f for f in findings if f["ym"] == ym]
        summary_by_ym[ym] = {
            "total_records": tot,
            "error_records": err_cnt,
            "accuracy_pct": acc,
            "open_high": sum(1 for f in ym_f if f["qa_status"] == "OPEN" and f["severity"] == "CAO"),
            "open_warn": sum(1 for f in ym_f if f["qa_status"] == "OPEN" and f["severity"] == "CANH_BAO"),
            "requested": sum(1 for f in ym_f if f["qa_status"] == "REQUESTED"),
            "staff_replied": sum(1 for f in ym_f if f["qa_status"] == "STAFF_REPLIED"),
            "ignored_valid": sum(1 for f in ym_f if f["qa_status"] == "IGNORED_VALID"),
            "resolved": sum(1 for f in ym_f if f["qa_status"] == "RESOLVED"),
        }

    tot_all = sum(total_records_by_ym.values())
    err_all = sum(len(s) for s in error_records_by_ym.values())
    summary_all = {
        "total_records": tot_all,
        "error_records": err_all,
        "accuracy_pct": round(max(0.0, (tot_all - err_all) / tot_all * 100.0), 1) if tot_all > 0 else 100.0,
        "open_high": sum(1 for f in findings if f["qa_status"] == "OPEN" and f["severity"] == "CAO"),
        "open_warn": sum(1 for f in findings if f["qa_status"] == "OPEN" and f["severity"] == "CANH_BAO"),
        "requested": sum(1 for f in findings if f["qa_status"] == "REQUESTED"),
        "staff_replied": sum(1 for f in findings if f["qa_status"] == "STAFF_REPLIED"),
        "ignored_valid": sum(1 for f in findings if f["qa_status"] == "IGNORED_VALID"),
        "resolved": sum(1 for f in findings if f["qa_status"] == "RESOLVED"),
    }

    tok, cid, handle = get_telegram_config()
    return {
        "generated_at": _now_str(),
        "summary_all": summary_all,
        "summary_by_ym": summary_by_ym,
        "findings": findings,
        "bidv_recon": bidv_recon,
        "config": {
            "telegram_ready": bool(tok and cid),
            "telegram_handle": handle,
            # Never embed the webhook secret in a URL shown on the dashboard; send it as header X-Bidv-Key.
            "bidv_webhook_url": f"{PUBLIC_BASE_URL}/api/bidv-webhook  (header X-Bidv-Key: <BIDV_WEBHOOK_KEY>)",
        },
    }


def reconcile_bidv_statements(bidv_txs, all_items, vouchers):
    """Đối soát 2 chiều giữa FIN_05_Sao_Ke_BIDV và dữ liệu Thu/Chi trên Lark + /thu-chi."""
    # Xây danh sách nguồn đối chiếu THU và CHI
    thu_pool = []
    for src_key, rec in all_items:
        f = rec.get("fields", {})
        name = engine.to_str(f.get("Tên khách (Name)") if src_key == "main" else f.get("Họ và tên"))
        dt = engine.to_date_str(f.get("Accounting Date") or f.get("Accounting date") or f.get("Event Date") or f.get("Event date"))
        rev = engine.to_num(f.get("Sales revenue"))
        if rev > 0:
            thu_pool.append({"label": f"{name} ({'Sổ chính' if src_key == 'main' else 'Ngoài sổ'})", "date": dt, "amount": rev, "name_l": name.lower()})
    for v in vouchers:
        if v.get("tx_type") == "Thu" and float(v.get("amount") or 0) > 0:
            thu_pool.append({"label": f"Phiếu THU: {v.get('note', '')[:30]}", "date": (v.get("date") or "")[:10], "amount": float(v["amount"]), "name_l": (v.get("note") or "").lower()})

    chi_pool = []
    for v in vouchers:
        if v.get("tx_type") == "Chi" and float(v.get("amount") or 0) > 0:
            chi_pool.append({"label": f"Phiếu CHI ({v.get('category')}): {v.get('note', '')[:30]}", "date": (v.get("date") or "")[:10], "amount": float(v["amount"])})

    rows = []
    matched_cnt = 0
    unmatched_cnt = 0
    total_in = 0.0
    total_out = 0.0

    for tx in bidv_txs[:200]:
        amt = float(tx.get("amount") or 0)
        direction = tx.get("direction") or "VAO"
        dt = tx.get("date") or ""
        content_l = (tx.get("content") or "").lower()
        if direction == "VAO":
            total_in += amt
            pool = thu_pool
        else:
            total_out += amt
            pool = chi_pool

        best_match = None
        for cand in pool:
            if abs(cand["amount"] - amt) <= 2000 and _days_between(dt, cand["date"]) <= 3:
                best_match = cand["label"]
                break
        if not best_match and direction == "VAO":
            for cand in pool:
                words = [w for w in re.split(r"\s+", cand.get("name_l", "")) if len(w) >= 4]
                if len(words) >= 2 and all(w in content_l for w in words) and _days_between(dt, cand["date"]) <= 5:
                    best_match = f"{cand['label']} (lệch tiền: {_fmt_vnd(cand['amount'])})"
                    break

        is_matched = bool(best_match and "lệch tiền" not in best_match)
        if is_matched:
            matched_cnt += 1
        else:
            unmatched_cnt += 1

        rows.append({
            "tx_hash": tx.get("tx_hash", ""),
            "date": dt,
            "ym": dt[:7],
            "tx_time": tx.get("tx_time", ""),
            "direction": direction,
            "amount": amt,
            "balance": tx.get("balance"),
            "content": tx.get("content", ""),
            "source": tx.get("source", ""),
            "matched": is_matched,
            "match_label": best_match or "Chưa tìm thấy khớp trên Lark / Thu-Chi",
        })

    return {
        "total_cnt": len(rows),
        "matched_cnt": matched_cnt,
        "unmatched_cnt": unmatched_cnt,
        "total_in": total_in,
        "total_out": total_out,
        "rows": rows,
    }


def get_staff_pending_qa_tasks():
    """Trả về danh sách các ca Quản lý đang yêu cầu nhân viên kiểm tra lại tin nhắn khách hàng."""
    decisions = load_qa_decisions(force_refresh=False)
    tasks = [
        v for v in decisions.values()
        if v.get("qa_status") in ("REQUESTED", "STAFF_REPLIED")
    ]
    tasks.sort(key=lambda x: (0 if x.get("qa_status") == "REQUESTED" else 1, x.get("updated_at") or ""), reverse=False)
    return tasks
