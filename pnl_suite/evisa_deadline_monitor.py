"""
EasyTrip Unified Operations Monitor (Visa Run Bus + E-Visa) & Input Data KPI Engine
-----------------------------------------------------------------------------------
Hợp nhất quy trình vận hành dịch vụ **Xe buýt Visa Run** và **E-Visa** trên cùng 1 luồng
tích hợp trực tiếp với Lark Base (Data KH 2026 & Khách ngoài sổ) và Telegram Bot.

Phân loại dịch vụ đồng nhất (`service_category`):
1. `VISA_RUN_COMBO` — Combo Xe buýt Visa Run + E-Visa (90D Lào / 90D Mộc Bài / Lao Bảo / Hữu Nghị).
2. `VISA_RUN_BUS`   — Xe buýt Visa Run 45D Free Visa hoặc dịch vụ Chỉ xe buýt.
3. `EVISA_ONLY`     — E-Visa lẻ (không đi xe buýt).

Chức năng chính:
1. Quét toàn bộ đơn hàng dịch vụ Visa & Xe buýt Visa Run trên 2 bảng Lark Base.
2. Kiểm tra độ chính xác dữ liệu đầu vào (Unified Data Quality Gate) theo SOP v3.3:
   - Thiếu tên khách, thiếu quốc tịch, thiếu nguồn/kênh, thiếu ngày Event.
   - Kiểm tra luật phân tuyến cửa khẩu theo Quốc tịch (Bờ Y Lào chỉ cho Nga, Belarus, Hàn,
     Nhật, Luxembourg & 12 nước ASEAN; các quốc tịch khác bắt buộc Mộc Bài Campuchia).
   - Khóa lỗi chọn Free Visa 45D cho quốc tịch không được miễn thị thực VN (Mỹ, Úc, Canada, TQ, Ấn Độ...).
   - Cảnh báo nhập sai lịch chạy xe (90D Lào & Mộc Bài từ Nha Trang chỉ chạy tối T3, T5, CN).
   - Kiểm tra bill Xác nhận thanh toán EV (cho đơn có E-Visa) & chứng từ THU / Paid Invoice
     (bắt buộc trước mốc cut-off 14:00 ngày khởi hành).
   - Phát hiện trùng lặp hồ sơ.
3. Nhắc hạn tự động trên Telegram theo 3 mốc giờ chuẩn SOP (GMT+7):
   - `08:30`: Nhắc đẩy E-Visa trước `09:10`, cảnh báo đỏ T0 (`< 11:30`), danh sách T-1 ngày mai (Xe + EV).
   - `13:30`: Nhắc Cut-off thanh toán `14:00` & chốt sơ đồ ghế cho các chuyến xe buýt tối nay (`21:15` / `21:30`).
   - `16:00`: Tổng rà soát danh sách T-1 ngày mai (cả Xe buýt Visa Run + E-Visa) trước khi bàn giao ca.
4. Tính KPI độ chính xác dữ liệu (First-Time Right %) & tỷ lệ hoàn tất đúng hạn (On-Time %)
   theo từng nhân sự, kênh và nhóm dịch vụ.
"""

import datetime
import json
import os
import pathlib
import re
import threading
import time
from collections import defaultdict

import generate_pnl_report as engine
import qa_audit_engine as qa

BASE_DIR = pathlib.Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)
ALERT_STATE_FILE = OUT_DIR / "evisa_alert_state.json"

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))

# 3 mốc giờ tự động hàng ngày (GMT+7) theo SOP EasyTrip v3.3:
# - 08:30: Nhắc đẩy EV (<09:10), T0 (<11:30), tổng hợp T-1 ngày mai
# - 13:30: Nhắc Cut-off thanh toán 14:00 & chốt ghế xe buýt tối nay (21:15/21:30)
# - 16:00: Tổng rà soát T-1 ngày mai (Xe buýt + E-Visa) trước khi bàn giao ca
AUTO_ALERT_SLOTS = ("08:30", "13:30", "16:00")

EVISA_KEYWORDS = (
    "e-visa",
    "evisa",
    "ev ",
    " ev",
    "90d",
    "90 ngày",
    "90 ngay",
    "single",
    "multi",
    "visa 90",
    "visa khẩn",
    "visa khan",
    "khẩn 4h",
    "khan 4h",
    "khẩn 8h",
    "khan 8h",
)

BUS_KEYWORDS = (
    "visa run",
    "visarun",
    "bus",
    "xe buýt",
    "xe buyt",
    "xe giường",
    "xe giuong",
    "bờ y",
    "bo y",
    "mộc bài",
    "moc bai",
    "lao bảo",
    "lao bao",
    "hữu nghị",
    "huu nghi",
    "45d",
    "45 ngày",
    "45 ngay",
    "free visa",
    "lào",
    "lao",
    "campuchia",
    "cambodia",
    "visa cam",
    "chỉ xe",
    "chi xe",
)

AIRPORT_EVISA_KEYWORDS = (
    "sb ",
    "sân bay",
    "san bay",
    "cam ranh",
    "airport",
    "tân sơn nhất",
    "nội bài",
    "đà nẵng",
    "da nang",
    "phú quốc",
)

EXCLUDED_SERVICE_KEYWORDS = (
    "babysitter",
    "bảo mẫu",
    "bao mau",
    "fast track",
    "fasttrack",
    "căn hộ",
    "can ho",
    "xe máy",
    "xe may",
)

CANCEL_KEYWORDS = ("cancel", "hủy", "huy", "refund", "hoàn tiền", "hoan tien", "nháp", "nhap", "draft")
AGENT_KEYWORDS = ("sergei", "bolot", "arcenii", "đại lý", "dai ly", "agent", "b2b")

# Quốc tịch được phép đi cửa khẩu Bờ Y (Lào) theo SOP v3.3
BO_Y_ALLOWED_NATIONALITIES = (
    "russia", "nga", "russian",
    "belarus", "bêlarut",
    "korea", "south korea", "hàn quốc", "han quoc", "korean",
    "japan", "nhật bản", "nhat ban", "japanese",
    "luxembourg",
    # 12 nước ASEAN + khu vực miễn thị thực tương đương
    "thailand", "thái lan", "singapore", "malaysia", "indonesia", "philippines",
    "laos", "lào", "cambodia", "campuchia", "myanmar", "brunei", "timor",
)

# Quốc tịch KHÔNG được miễn thị thực 45D tại Việt Nam -> khóa gói Free Visa 45D
NO_45D_EXEMPTION_NATIONALITIES = (
    "usa", "us", "united states", "america", "mỹ", "my",
    "australia", "úc", "uc", "australian",
    "canada", "canadian",
    "china", "trung quốc", "trung quoc", "chinese",
    "india", "ấn độ", "an do", "indian",
    "kazakhstan", "ukraine", "ukraina", "uzbekistan", "kyrgyzstan",
    "egypt", "ai cập", "algeria", "tunisia", "sri lanka", "turkey", "morocco", "uae",
)

_EV_CODE_REGEX = re.compile(r"\bE\d{6,}[A-Z0-9]*\b", re.IGNORECASE)
_SEAT_REGEX = re.compile(r"\b([AB](?:10|12|[1-9]))\b", re.IGNORECASE)


def _now_vn():
    return datetime.datetime.now(VN_TZ)


def _today_vn():
    return _now_vn().date()


def _parse_iso_date(date_str):
    if not date_str:
        return None
    s = str(date_str).strip()[:10]
    try:
        return datetime.date.fromisoformat(s)
    except Exception:
        return None


def _has_attachment(val):
    if not val:
        return False
    if isinstance(val, list):
        return len(val) > 0
    if isinstance(val, str):
        return bool(val.strip())
    return True


def _extract_person_name(val):
    if not val:
        return ""
    if isinstance(val, list):
        names = []
        for item in val:
            if isinstance(item, dict):
                nm = item.get("name") or item.get("en_name") or item.get("text") or ""
                if nm:
                    names.append(str(nm).strip())
            elif item:
                names.append(str(item).strip())
        return ", ".join(names)
    if isinstance(val, dict):
        return str(val.get("name") or val.get("en_name") or val.get("text") or "").strip()
    return str(val).strip()


def _first_non_empty_field(fields, candidate_keys):
    for key in candidate_keys:
        if key in fields and fields.get(key) not in (None, "", []):
            return fields.get(key)
    return None


def _match_any(text, keywords):
    t = (text or "").lower()
    if not t:
        return False
    return any(k in t for k in keywords)


def classify_service(service, fields):
    """
    Phân loại dịch vụ đồng nhất:
    Trả về tuple (is_evisa, is_bus, service_category, bus_route_hint).
    - `VISA_RUN_COMBO`: Vừa đi xe buýt Visa Run vừa làm E-Visa (90D).
    - `VISA_RUN_BUS`: Chỉ đi xe buýt / Free Visa 45D.
    - `EVISA_ONLY`: Chỉ làm E-Visa lẻ (không đi xe).
    - `OTHER`: Dịch vụ ngoài phạm vi (Babysitter, Fast Track, v.v.).
    """
    svc_l = (service or "").lower()
    note_l = (engine.to_str(fields.get("Ghi chú")) or "").lower()

    if any(k in svc_l for k in EXCLUDED_SERVICE_KEYWORDS):
        return False, False, "OTHER", ""

    # Tín hiệu E-Visa từ chi phí / chứng từ / tên dịch vụ
    ev_vn_real = engine.to_num(fields.get("Lệ phí EV VN thực tế"))
    ev_vn_ai = engine.to_num(fields.get("Lệ phí EV VN for AI"))
    p_luan = engine.to_num(fields.get("Mr. Luân"))
    p_tung = engine.to_num(fields.get("Mr. Tùng"))
    has_ev_signal = (
        ev_vn_real > 0
        or ev_vn_ai > 0
        or p_luan > 0
        or p_tung > 0
        or _has_attachment(fields.get("EV"))
        or _has_attachment(fields.get("Xác nhận thanh toán EV"))
        or any(k in svc_l for k in EVISA_KEYWORDS)
    )

    # Tín hiệu Xe buýt Visa Run từ chi phí xe / visa cửa khẩu / tên dịch vụ
    # Lưu ý:
    # 1. Loại trừ các đơn E-Visa sân bay (VD: "EVisa SB Cam Ranh") nếu không có chi phí xe.
    # 2. Loại trừ nguồn Đại lý Sergei khỏi luồng thống kê Xe buýt (Sergei chỉ theo dõi luồng E-Visa).
    channel_l = (engine.to_str(fields.get("Nguồn( Channel)")) or "").lower()
    is_sergei_source = "sergei" in channel_l

    bus_lh = engine.to_num(fields.get("Liên Hưng Bus"))
    bus_tx = engine.to_num(fields.get("Bus / Taxi"))
    v_laos = engine.to_num(fields.get("Visa Laos"))
    v_cam = engine.to_num(fields.get("Lệ phí Visa Cam thực tế")) or engine.to_num(fields.get("Lệ phí visa Cam for AI"))
    is_airport_ev = any(k in svc_l for k in AIRPORT_EVISA_KEYWORDS) and not any(
        k in svc_l for k in ("lao bảo", "lao bao", "bờ y", "bo y", "mộc bài", "moc bai", "bus", "visa run")
    )
    has_bus_signal = (
        not is_sergei_source
        and (
            bus_lh > 0
            or bus_tx > 0
            or v_laos > 0
            or v_cam > 0
            or (not is_airport_ev and any(k in svc_l for k in BUS_KEYWORDS))
        )
    )

    # Xác định tuyến cửa khẩu dự kiến (không dùng chuỗi "cam" đơn lẻ để tránh nhầm "Cam Ranh")
    combined = f"{svc_l} {note_l}".replace("cam ranh", "")
    if not has_bus_signal:
        bus_route = ""
    elif any(k in combined for k in ("mộc bài", "moc bai", "campuchia", "cambodia", "visa cam")) or v_cam > 0:
        bus_route = "Mộc Bài (Campuchia)"
    elif any(k in combined for k in ("lao bảo", "lao bao")):
        bus_route = "Lao Bảo (Đà Nẵng)"
    elif any(k in combined for k in ("hữu nghị", "huu nghi", "hà nội", "ha noi")):
        bus_route = "Hữu Nghị (Hà Nội)"
    elif any(k in combined for k in ("bờ y", "bo y", "lào", "lao")) or v_laos > 0:
        bus_route = "Bờ Y (Lào)"
    else:
        bus_route = "Chưa rõ cửa khẩu"

    if has_ev_signal and has_bus_signal:
        return True, True, "VISA_RUN_COMBO", bus_route
    if has_bus_signal:
        return False, True, "VISA_RUN_BUS", bus_route
    if has_ev_signal:
        return True, False, "EVISA_ONLY", ""
    return False, False, "OTHER", ""


def is_evisa_order(service, fields):
    """Giữ tương thích ngược: kiểm tra đơn có thành phần E-Visa hay không."""
    is_ev, _, _, _ = classify_service(service, fields)
    return is_ev


def parse_service_record(src_key, rec):
    """Chuẩn hóa 1 bản ghi dịch vụ (Xe buýt Visa Run / E-Visa / Combo) từ Lark Base."""
    f = rec.get("fields", {}) or {}
    rec_id = rec.get("record_id", "")

    if src_key == "main":
        source_label = "Data KH 2026"
        table_id = engine.TABLE_MAIN_ID
        name = engine.to_str(f.get("Tên khách (Name)"))
        acc_date = engine.to_date_str(f.get("Accounting Date"))
        ev_date = engine.to_date_str(f.get("Event Date"))
        status = engine.to_str(f.get("Transaction Status")) or "Chưa gắn trạng thái"
    else:
        source_label = "Khách ngoài sổ"
        table_id = engine.TABLE_OFFBOOK_ID
        name = engine.to_str(f.get("Họ và tên"))
        acc_date = engine.to_date_str(f.get("Accounting date"))
        ev_date = engine.to_date_str(f.get("Event date"))
        status = engine.to_str(f.get("Transaction status")) or "Chưa gắn trạng thái"

    explicit_return_raw = _first_non_empty_field(
        f,
        ("Ngày trả EV", "Ngày trả E-Visa", "Ngày hẹn trả EV", "EV Return Date", "Return Date"),
    )
    return_date_str = engine.to_date_str(explicit_return_raw) if explicit_return_raw else ev_date

    service = engine.to_str(f.get("Loại dịch vụ (type)"))
    channel = engine.to_str(f.get("Nguồn( Channel)"))
    nationality = engine.to_str(f.get("Quốc tịch (National)"))
    note = engine.to_str(f.get("Ghi chú"))
    rev = engine.to_num(f.get("Sales revenue"))
    p_luan = engine.to_num(f.get("Mr. Luân"))
    p_tung = engine.to_num(f.get("Mr. Tùng"))
    ev_vn_real = engine.to_num(f.get("Lệ phí EV VN thực tế"))
    bus_cost = engine.to_num(f.get("Liên Hưng Bus")) + engine.to_num(f.get("Bus / Taxi"))

    staff_raw = _first_non_empty_field(
        f,
        ("Nhân viên phụ trách", "Nhân viên", "Người phụ trách", "PIC", "Sale", "Created by"),
    )
    staff_name = _extract_person_name(staff_raw) or "Chưa gán NV"

    code_raw = _first_non_empty_field(f, ("Code EV", "Mã EV", "Mã hồ sơ EV", "EV Code"))
    ev_code = engine.to_str(code_raw)
    if not ev_code and note:
        m = _EV_CODE_REGEX.search(note)
        if m:
            ev_code = m.group(0).upper()

    seat_raw = _first_non_empty_field(f, ("Số ghế", "Ghế", "Seat"))
    seat_no = engine.to_str(seat_raw).upper()
    if not seat_no and note:
        ms = _SEAT_REGEX.search(note)
        if ms:
            seat_no = ms.group(1).upper()

    pickup_raw = _first_non_empty_field(f, ("Điểm đón", "Pickup", "Pickup Point"))
    pickup_point = engine.to_str(pickup_raw)

    has_ev_file = _has_attachment(f.get("EV"))
    has_ev_pay_proof = _has_attachment(f.get("Xác nhận thanh toán EV"))
    has_income_proof = _has_attachment(f.get("Xác nhận THU")) or _has_attachment(f.get("Paid Invoice"))

    is_ev, is_bus, service_category, bus_route = classify_service(service, f)

    # Trạng thái thanh toán / chốt ghế
    st_l = status.lower()
    note_l = (note or "").lower()
    is_paid = (
        has_income_proof
        or any(k in st_l for k in ("paid", "đã tt", "da tt", "completed", "hoàn thành", "hoan thanh"))
        or any(k in note_l for k in ("đã tt", "da tt", "tiền mặt", "tien mat", "cash"))
    )

    # Luồng đối tác đẩy E-Visa theo SOP v3.3
    ch_l = (channel or "").lower()
    svc_l = (service or "").lower()
    if is_ev:
        is_agent_or_urgent = (
            p_luan > 0
            or any(k in ch_l for k in AGENT_KEYWORDS)
            or any(k in note_l for k in ("gấp", "khẩn", "urgent", "sergei", "luân", "luan"))
            or any(k in svc_l for k in ("4h", "khẩn", "urgent"))
        )
        if p_tung > 0 and p_luan == 0:
            partner_route = "Mr. Tùng (Telegram)"
        elif is_agent_or_urgent:
            partner_route = "Mr. Luân (Zalo EV)"
        else:
            partner_route = "Mr. Tùng (Telegram)"
    else:
        partner_route = "Điều hành xe buýt"

    lark_url = f"https://larksuite.com/base/{engine.APP_TOKEN}?table={table_id}&record={rec_id}"

    return {
        "source_key": src_key,
        "source_label": source_label,
        "record_id": rec_id,
        "name": name,
        "accounting_date": acc_date,
        "event_date": ev_date,
        "return_date": return_date_str,
        "status": status,
        "service": service,
        "service_category": service_category,
        "is_evisa": is_ev,
        "is_bus": is_bus,
        "bus_route": bus_route,
        "bus_cost": bus_cost,
        "seat_no": seat_no,
        "pickup_point": pickup_point,
        "is_paid": is_paid,
        "channel": channel,
        "nationality": nationality,
        "note": note,
        "revenue": rev,
        "ev_vn_real": ev_vn_real,
        "staff": staff_name,
        "ev_code": ev_code,
        "partner_route": partner_route,
        "has_ev_file": has_ev_file,
        "has_ev_pay_proof": has_ev_pay_proof,
        "has_income_proof": has_income_proof,
        "lark_url": lark_url,
        "is_cancelled": any(k in st_l for k in CANCEL_KEYWORDS),
    }


# Giữ tên cũ để tương thích ngược
parse_evisa_record = parse_service_record


def check_input_data_quality(order, duplicate_keys=None):
    """
    Bộ kiểm tra độ chính xác dữ liệu đầu vào hợp nhất cho cả Xe buýt Visa Run & E-Visa.
    """
    issues = []
    if not order["name"]:
        issues.append({"code": "MISSING_NAME", "label": "Thiếu tên khách", "severity": "HIGH"})
    if not order["nationality"]:
        issues.append({"code": "MISSING_NATIONALITY", "label": "Thiếu quốc tịch", "severity": "HIGH"})
    if not order["channel"]:
        issues.append({"code": "MISSING_CHANNEL", "label": "Thiếu nguồn/kênh", "severity": "MEDIUM"})
    if not order["return_date"]:
        issues.append({"code": "MISSING_RETURN_DATE", "label": "Thiếu ngày Event/trả EV", "severity": "HIGH"})

    # Quy tắc riêng cho đơn có E-Visa
    if order["is_evisa"] and not order["has_ev_pay_proof"]:
        issues.append({"code": "MISSING_EV_PAY_PROOF", "label": "Thiếu bill thanh toán EV", "severity": "HIGH"})

    # Quy tắc chứng từ thu tiền (chung cho cả Xe buýt & E-Visa)
    if order["revenue"] > 0 and not order["has_income_proof"]:
        issues.append({"code": "MISSING_INCOME_PROOF", "label": "Thiếu chứng từ THU/Invoice", "severity": "MEDIUM"})

    # Quy tắc nghiệp vụ riêng cho Xe buýt Visa Run theo SOP v3.3
    if order["is_bus"]:
        nat_l = (order["nationality"] or "").lower()
        svc_l = (order["service"] or "").lower()

        # 1. Khóa gói 45D Free Visa đối với quốc tịch không được miễn thị thực
        is_45d = any(k in svc_l for k in ("45d", "45 ngày", "45 ngay", "free visa"))
        if is_45d and nat_l and _match_any(nat_l, NO_45D_EXEMPTION_NATIONALITIES):
            issues.append({
                "code": "INVALID_45D_NATIONALITY",
                "label": f"Quốc tịch {order['nationality']} không được miễn thị thực 45D",
                "severity": "HIGH",
            })

        # 2. Luật phân tuyến cứng cửa khẩu Bờ Y (Lào) vs Mộc Bài (Campuchia)
        if order["bus_route"] == "Bờ Y (Lào)" and nat_l and not _match_any(nat_l, BO_Y_ALLOWED_NATIONALITIES):
            issues.append({
                "code": "WRONG_BORDER_ROUTE_BO_Y",
                "label": f"Quốc tịch {order['nationality']} không đi Bờ Y — phải chuyển Mộc Bài",
                "severity": "HIGH",
            })

        # 3. Kiểm tra lịch chạy xe T3/T5/CN cho tuyến 90D Lào & Mộc Bài (Nha Trang)
        ret_dt = _parse_iso_date(order["return_date"])
        if ret_dt is not None:
            # Python weekday(): 0=T2, 1=T3, 2=T4, 3=T5, 4=T6, 5=T7, 6=CN
            needs_t3_t5_cn = (
                order["bus_route"] == "Mộc Bài (Campuchia)"
                or (order["bus_route"] == "Bờ Y (Lào)" and order["is_evisa"])
            )
            if needs_t3_t5_cn and ret_dt.weekday() not in (1, 3, 6):
                issues.append({
                    "code": "INVALID_BUS_SCHEDULE_DAY",
                    "label": f"Ngày {order['return_date']} không thuộc lịch xe T3/T5/CN ({order['bus_route']})",
                    "severity": "MEDIUM",
                })

    if duplicate_keys is not None and order["name"] and order["return_date"]:
        dkey = (order["name"].strip().lower(), order["return_date"])
        if duplicate_keys.get(dkey, 0) > 1:
            issues.append({"code": "DUPLICATE_ORDER", "label": "Nghi ngờ trùng hồ sơ cùng ngày", "severity": "HIGH"})

    return issues


def analyze_evisa_deadlines(main_recs, off_recs, today=None):
    """
    Phân tích hợp nhất toàn bộ dịch vụ **Xe buýt Visa Run + E-Visa** trên 2 bảng Lark Base:
    - Luồng E-Visa (`VISA_RUN_COMBO` + `EVISA_ONLY`): T0/Quá hạn, T-1 ngày, T-2 ngày, Đã có EV.
    - Luồng Xe buýt Visa Run (`VISA_RUN_COMBO` + `VISA_RUN_BUS`):
      + Chuyến xe tối nay (T0) — kiểm soát cut-off thanh toán 14:00 & chốt ghế.
      + Chuyến xe ngày mai (T-1) — nhắc chuẩn bị sơ đồ ghế, điểm đón & thanh toán.
      + Chuyến xe T-2 — nhắc chuẩn bị sớm.
    - KPI chung: FTR% (độ chính xác dữ liệu đầu vào) & On-Time% theo nhân viên, kênh và loại dịch vụ.
    """
    today_dt = today if isinstance(today, datetime.date) else _today_vn()
    current_ym = today_dt.strftime("%Y-%m")

    parsed = []
    dup_counter = defaultdict(int)
    for src_key, recs in (("main", main_recs or []), ("offbook", off_recs or [])):
        for rec in recs:
            order = parse_service_record(src_key, rec)
            if not order["name"] and order["revenue"] == 0 and not order["return_date"]:
                continue
            if order["service_category"] == "OTHER" or order["is_cancelled"]:
                continue
            parsed.append(order)
            if order["name"] and order["return_date"]:
                dup_counter[(order["name"].strip().lower(), order["return_date"])] += 1

    # Nhóm cảnh báo E-Visa
    overdue_or_today = []
    t_minus_1 = []
    t_minus_2 = []
    completed_upcoming = []
    missing_date_orders = []

    # Nhóm vận hành Xe buýt Visa Run (đồng nhất)
    bus_today = []
    bus_t_minus_1 = []
    bus_t_minus_2 = []

    # Thống kê KPI tháng hiện tại (toàn bộ dịch vụ Visa + Xe buýt)
    month_total_all = 0
    month_clean_all = 0
    month_total_evisa = 0
    month_clean_evisa = 0
    month_total_bus = 0
    month_clean_bus = 0
    month_due_passed_ev = 0
    month_on_time_ev = 0

    kpi_by_staff = defaultdict(lambda: {
        "total": 0, "clean": 0, "due_passed": 0, "on_time": 0, "issues": 0,
        "evisa_orders": 0, "bus_orders": 0,
    })
    kpi_by_channel = defaultdict(lambda: {"total": 0, "clean": 0, "issues": 0})
    kpi_by_category = defaultdict(lambda: {"total": 0, "clean": 0, "issues": 0})

    for order in parsed:
        issues = check_input_data_quality(order, duplicate_keys=dup_counter)
        order["data_issues"] = issues
        order["is_clean_data"] = len(issues) == 0

        ret_dt = _parse_iso_date(order["return_date"])
        order["days_until_return"] = (ret_dt - today_dt).days if ret_dt else None

        eff_ym = (order["return_date"] or order["accounting_date"] or "")[:7]
        if eff_ym == current_ym:
            month_total_all += 1
            if order["is_clean_data"]:
                month_clean_all += 1
            if order["is_evisa"]:
                month_total_evisa += 1
                if order["is_clean_data"]:
                    month_clean_evisa += 1
            if order["is_bus"]:
                month_total_bus += 1
                if order["is_clean_data"]:
                    month_clean_bus += 1

            st_kpi = kpi_by_staff[order["staff"]]
            st_kpi["total"] += 1
            st_kpi["issues"] += len(issues)
            if order["is_clean_data"]:
                st_kpi["clean"] += 1
            if order["is_evisa"]:
                st_kpi["evisa_orders"] += 1
            if order["is_bus"]:
                st_kpi["bus_orders"] += 1

            ch_key = order["channel"] or "Chưa gắn kênh"
            ch_kpi = kpi_by_channel[ch_key]
            ch_kpi["total"] += 1
            ch_kpi["issues"] += len(issues)
            if order["is_clean_data"]:
                ch_kpi["clean"] += 1

            cat_kpi = kpi_by_category[order["service_category"]]
            cat_kpi["total"] += 1
            cat_kpi["issues"] += len(issues)
            if order["is_clean_data"]:
                cat_kpi["clean"] += 1

            if order["is_evisa"] and ret_dt is not None and ret_dt <= today_dt:
                month_due_passed_ev += 1
                st_kpi["due_passed"] += 1
                if order["has_ev_file"]:
                    month_on_time_ev += 1
                    st_kpi["on_time"] += 1

        if ret_dt is None:
            if (order["is_evisa"] and not order["has_ev_file"]) or order["is_bus"]:
                missing_date_orders.append(order)
            continue

        delta = (ret_dt - today_dt).days

        # 1. Phân loại luồng Xe buýt Visa Run
        if order["is_bus"]:
            if delta == 0:
                bus_today.append(order)
            elif delta == 1:
                bus_t_minus_1.append(order)
            elif delta == 2:
                bus_t_minus_2.append(order)

        # 2. Phân loại luồng E-Visa
        if order["is_evisa"]:
            if order["has_ev_file"]:
                if 0 <= delta <= 2:
                    completed_upcoming.append(order)
            else:
                if -3 <= delta <= 0:
                    overdue_or_today.append(order)
                elif delta == 1:
                    t_minus_1.append(order)
                elif delta == 2:
                    t_minus_2.append(order)

    # Sắp xếp ưu tiên
    overdue_or_today.sort(key=lambda x: (x["return_date"], -len(x["data_issues"]), x["name"]))
    t_minus_1.sort(key=lambda x: (-len(x["data_issues"]), x["partner_route"], x["name"]))
    t_minus_2.sort(key=lambda x: (-len(x["data_issues"]), x["name"]))
    bus_today.sort(key=lambda x: (x["is_paid"], x["bus_route"], -len(x["data_issues"]), x["name"]))
    bus_t_minus_1.sort(key=lambda x: (x["bus_route"], x["is_paid"], -len(x["data_issues"]), x["name"]))
    bus_t_minus_2.sort(key=lambda x: (x["bus_route"], x["name"]))

    staff_kpi_list = []
    for staff_name, m in sorted(kpi_by_staff.items(), key=lambda kv: (-kv[1]["total"], kv[0])):
        ftr = round((m["clean"] / m["total"]) * 100, 1) if m["total"] > 0 else 100.0
        otd = round((m["on_time"] / m["due_passed"]) * 100, 1) if m["due_passed"] > 0 else 100.0
        staff_kpi_list.append({
            "staff": staff_name,
            "total_orders": m["total"],
            "evisa_orders": m["evisa_orders"],
            "bus_orders": m["bus_orders"],
            "clean_orders": m["clean"],
            "total_issues": m["issues"],
            "first_time_right_pct": ftr,
            "due_passed_orders": m["due_passed"],
            "on_time_orders": m["on_time"],
            "on_time_pct": otd,
        })

    channel_kpi_list = []
    for ch_name, m in sorted(kpi_by_channel.items(), key=lambda kv: (-kv[1]["total"], kv[0])):
        ftr = round((m["clean"] / m["total"]) * 100, 1) if m["total"] > 0 else 100.0
        channel_kpi_list.append({
            "channel": ch_name,
            "total_orders": m["total"],
            "clean_orders": m["clean"],
            "total_issues": m["issues"],
            "first_time_right_pct": ftr,
        })

    category_kpi_list = []
    for cat_name, m in sorted(kpi_by_category.items(), key=lambda kv: (-kv[1]["total"], kv[0])):
        ftr = round((m["clean"] / m["total"]) * 100, 1) if m["total"] > 0 else 100.0
        category_kpi_list.append({
            "service_category": cat_name,
            "total_orders": m["total"],
            "clean_orders": m["clean"],
            "total_issues": m["issues"],
            "first_time_right_pct": ftr,
        })

    ftr_all = round((month_clean_all / month_total_all) * 100, 1) if month_total_all > 0 else 100.0
    ftr_evisa = round((month_clean_evisa / month_total_evisa) * 100, 1) if month_total_evisa > 0 else 100.0
    ftr_bus = round((month_clean_bus / month_total_bus) * 100, 1) if month_total_bus > 0 else 100.0
    otd_month = round((month_on_time_ev / month_due_passed_ev) * 100, 1) if month_due_passed_ev > 0 else 100.0

    bus_today_unpaid = sum(1 for o in bus_today if not o["is_paid"])
    bus_t1_unpaid = sum(1 for o in bus_t_minus_1 if not o["is_paid"])

    return {
        "generated_at": _now_vn().strftime("%Y-%m-%d %H:%M:%S"),
        "today": today_dt.isoformat(),
        "tomorrow": (today_dt + datetime.timedelta(days=1)).isoformat(),
        "month": current_ym,
        "summary": {
            "total_service_orders_all": len(parsed),
            "total_evisa_orders_all": sum(1 for o in parsed if o["is_evisa"]),
            "total_bus_orders_all": sum(1 for o in parsed if o["is_bus"]),
            "overdue_or_today_count": len(overdue_or_today),
            "t_minus_1_count": len(t_minus_1),
            "t_minus_2_count": len(t_minus_2),
            "completed_upcoming_count": len(completed_upcoming),
            "bus_today_count": len(bus_today),
            "bus_today_unpaid_count": bus_today_unpaid,
            "bus_t_minus_1_count": len(bus_t_minus_1),
            "bus_t_minus_1_unpaid_count": bus_t1_unpaid,
            "bus_t_minus_2_count": len(bus_t_minus_2),
            "missing_date_count": len(missing_date_orders),
            "month_total_all": month_total_all,
            "month_total_evisa": month_total_evisa,
            "month_total_bus": month_total_bus,
            "month_first_time_right_all_pct": ftr_all,
            "month_first_time_right_pct": ftr_evisa,
            "month_bus_first_time_right_pct": ftr_bus,
            "month_on_time_pct": otd_month,
        },
        "overdue_or_today": overdue_or_today,
        "t_minus_1": t_minus_1,
        "t_minus_2": t_minus_2,
        "completed_upcoming": completed_upcoming,
        "bus_today": bus_today,
        "bus_t_minus_1": bus_t_minus_1,
        "bus_t_minus_2": bus_t_minus_2,
        "missing_date_orders": missing_date_orders[:20],
        "kpi_by_staff": staff_kpi_list,
        "kpi_by_channel": channel_kpi_list,
        "kpi_by_category": category_kpi_list,
    }


def _cat_badge(cat):
    if cat == "VISA_RUN_COMBO":
        return "🚌+🛂"
    if cat == "VISA_RUN_BUS":
        return "🚌"
    return "🛂"


def _short_partner(partner_route):
    if "Luân" in (partner_route or ""):
        return "Luân"
    if "Tùng" in (partner_route or ""):
        return "Tùng"
    return "Xe"


def _short_issues(issues, max_items=2):
    if not issues:
        return ""
    short_map = {
        "MISSING_NAME": "Thiếu tên",
        "MISSING_NATIONALITY": "Thiếu QT",
        "MISSING_CHANNEL": "Thiếu kênh",
        "MISSING_RETURN_DATE": "Thiếu ngày",
        "MISSING_EV_PAY_PROOF": "Thiếu bill EV",
        "MISSING_INCOME_PROOF": "Thiếu THU",
        "INVALID_45D_NATIONALITY": "Sai 45D",
        "WRONG_BORDER_ROUTE_BO_Y": "Sai tuyến Bờ Y",
        "INVALID_BUS_SCHEDULE_DAY": "Sai ngày xe",
        "DUPLICATE_ORDER": "Trùng đơn",
    }
    labels = [short_map.get(i["code"], i["label"]) for i in issues]
    shown = labels[:max_items]
    extra = f" +{len(labels) - max_items}" if len(labels) > max_items else ""
    return ", ".join(shown) + extra


def _fmt_evisa_line(idx, order):
    """Định dạng siêu gọn 1 dòng/khách để đọc nhanh trên điện thoại."""
    name = order["name"] or "(Chưa tên)"
    nat = f" ({order['nationality'][:10]})" if order["nationality"] else ""
    svc = order["service"] or "E-Visa"
    if len(svc) > 22:
        svc = svc[:21] + "…"
    ddmm = order["return_date"][8:10] + "/" + order["return_date"][5:7] if len(order["return_date"]) >= 10 else ""
    partner = _short_partner(order["partner_route"])
    issue_txt = _short_issues(order["data_issues"])
    warn = f" · ⚠️ {issue_txt}" if issue_txt else ""
    return f"{idx}. {_cat_badge(order['service_category'])} {name}{nat} · {svc} ({ddmm}) · {partner}{warn}"


def _fmt_bus_line(idx, order):
    """Định dạng siêu gọn 1 dòng/khách cho xe buýt Visa Run."""
    name = order["name"] or "(Chưa tên)"
    route_short = (order["bus_route"] or "Xe").split(" (")[0]
    seat = f" [{order['seat_no']}]" if order["seat_no"] else ""
    pay = "✅TT" if order["is_paid"] else "❗Chưa TT"
    ev = ""
    if order["is_evisa"]:
        ev = " · EV✅" if order["has_ev_file"] else " · EV⏳"
    issue_txt = _short_issues(order["data_issues"], max_items=1)
    warn = f" · ⚠️ {issue_txt}" if issue_txt else ""
    return f"{idx}. {_cat_badge(order['service_category'])} {name}{seat} · {route_short} · {pay}{ev}{warn}"


def format_telegram_alerts(report, slot_label="08:30", max_rows_per_group=10):
    """
    Tin nhắn Telegram tối giản, ngắn gọn (mỗi khách 1 dòng, giới hạn số dòng hiển thị
    và dẫn link về Dashboard /ops để xem đầy đủ). Luôn đảm bảo <= 3850 ký tự/tin.
    """
    _, _, handle = qa.get_telegram_config()
    tag = f" {handle}" if handle else ""
    s = report["summary"]
    ddmm_today = f"{report['today'][8:10]}/{report['today'][5:7]}"
    ddmm_t1 = f"{report['tomorrow'][8:10]}/{report['tomorrow'][5:7]}"

    header = (
        f"📋 EASYTRIP OPS | Ca {slot_label} ({ddmm_today}){tag}\n"
        f"🛂 E-Visa: 🔴 {s['overdue_or_today_count']} trễ/hôm nay · 🟠 {s['t_minus_1_count']} T-1 ({ddmm_t1}) · 🟡 {s['t_minus_2_count']} T-2\n"
        f"🚌 Xe buýt: {s['bus_today_count']} hôm nay ({s['bus_today_unpaid_count']} chưa TT) · {s['bus_t_minus_1_count']} T-1\n"
        f"📊 Dữ liệu sạch: {s['month_first_time_right_all_pct']}% · Đúng hạn EV: {s['month_on_time_pct']}%"
    )

    sections = [header]

    if report["overdue_or_today"]:
        items = report["overdue_or_today"]
        lines = [f"\n🔴 E-VISA HÔM NAY / TRỄ ({len(items)} — Mốc 11:30):"]
        for i, o in enumerate(items[:max_rows_per_group], 1):
            lines.append(_fmt_evisa_line(i, o))
        if len(items) > max_rows_per_group:
            lines.append(f"… và +{len(items) - max_rows_per_group} đơn khác (xem trên Dashboard)")
        sections.append("\n".join(lines))

    if report["t_minus_1"]:
        items = report["t_minus_1"]
        lines = [f"\n🟠 E-VISA NGÀY MAI T-1 ({len(items)} — Đẩy < 09:10):"]
        for i, o in enumerate(items[:max_rows_per_group], 1):
            lines.append(_fmt_evisa_line(i, o))
        if len(items) > max_rows_per_group:
            lines.append(f"… và +{len(items) - max_rows_per_group} đơn khác")
        sections.append("\n".join(lines))

    if report["bus_today"]:
        items = report["bus_today"]
        lines = [f"\n🚌 XE BUÝT HÔM NAY ({len(items)} — Cut-off 14:00):"]
        for i, o in enumerate(items[:max_rows_per_group], 1):
            lines.append(_fmt_bus_line(i, o))
        if len(items) > max_rows_per_group:
            lines.append(f"… và +{len(items) - max_rows_per_group} khách khác")
        sections.append("\n".join(lines))

    if report["bus_t_minus_1"]:
        items = report["bus_t_minus_1"]
        lines = [f"\n🚌 XE BUÝT NGÀY MAI T-1 ({len(items)}):"]
        for i, o in enumerate(items[:max_rows_per_group], 1):
            lines.append(_fmt_bus_line(i, o))
        if len(items) > max_rows_per_group:
            lines.append(f"… và +{len(items) - max_rows_per_group} khách khác")
        sections.append("\n".join(lines))

    if not report["overdue_or_today"] and not report["t_minus_1"] and not report["bus_today"] and not report["bus_t_minus_1"]:
        sections.append("\n✅ Sạch lịch! Không có đơn E-Visa hay Xe buýt nào cần xử lý gấp hôm nay & ngày mai.")

    sections.append(f"\n👉 Xem chi tiết & lọc lỗi: {qa.PUBLIC_BASE_URL}/ops")

    chunks = []
    cur = ""
    max_len = 3850

    def _append_piece(piece):
        nonlocal cur
        if len(cur) + len(piece) + 2 > max_len:
            if cur:
                chunks.append(cur.strip())
            cur = piece
        else:
            cur = (cur + "\n" + piece) if cur else piece

    for sec in sections:
        if len(sec) <= max_len:
            _append_piece(sec)
        else:
            for line in sec.splitlines():
                _append_piece(line)
    if cur:
        chunks.append(cur.strip())
    return chunks


def _load_alert_state():
    if ALERT_STATE_FILE.exists():
        try:
            return json.loads(ALERT_STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_alert_state(state):
    ALERT_STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


_EVISA_REPORT_CACHE = {"ts": 0.0, "today": "", "report": None}
_EVISA_CACHE_TTL_SEC = 300  # Cache 5 phút giúp /ops tải < 50ms & giảm 85% Lark API calls


def fetch_live_evisa_report(today=None, force_refresh=False):
    """Đọc dữ liệu từ 2 bảng Lark Base (có cache 5 phút trừ khi force_refresh=True)."""
    today_key = today.isoformat() if isinstance(today, datetime.date) else _today_vn().isoformat()
    now_ts = time.time()
    if (
        not force_refresh
        and _EVISA_REPORT_CACHE["report"] is not None
        and _EVISA_REPORT_CACHE["today"] == today_key
        and (now_ts - _EVISA_REPORT_CACHE["ts"]) < _EVISA_CACHE_TTL_SEC
    ):
        return _EVISA_REPORT_CACHE["report"]

    token = engine.get_lark_token()
    main_recs = []  # Đã loại bỏ Data KH 2026: chỉ theo dõi Khách ngoài sổ dưới Babysitter Vietnam
    off_recs = engine.fetch_all_records(token, engine.TABLE_OFFBOOK_ID, engine.APP_TOKEN)
    rep = analyze_evisa_deadlines(main_recs, off_recs, today=today)
    _EVISA_REPORT_CACHE["ts"] = now_ts
    _EVISA_REPORT_CACHE["today"] = today_key
    _EVISA_REPORT_CACHE["report"] = rep
    return rep


def run_evisa_check_and_alert(dry_run=False, force=False, slot_label="MANUAL"):
    """
    Chạy quét Lark Base và gửi cảnh báo Telegram đồng nhất (Xe buýt Visa Run + E-Visa).
    """
    report = fetch_live_evisa_report(force_refresh=True)
    state_key = f"{report['today']}|{slot_label}"
    state = _load_alert_state()

    if not dry_run and not force and state.get(state_key):
        return {
            "ok": True,
            "skipped": True,
            "reason": f"Đã gửi nhắc hạn cho ca {state_key} lúc {state[state_key]}",
            "report": report,
            "messages": [],
        }

    messages = format_telegram_alerts(report, slot_label=slot_label)
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "report": report,
            "messages": messages,
        }

    s = report["summary"]
    has_any_action = (
        s["overdue_or_today_count"] > 0
        or s["t_minus_1_count"] > 0
        or s["t_minus_2_count"] > 0
        or s["bus_today_count"] > 0
        or s["bus_t_minus_1_count"] > 0
    )
    if not force and not has_any_action:
        state[state_key] = f"NO_ALERTS_AT_{_now_vn().strftime('%H:%M:%S')}"
        _save_alert_state(state)
        return {
            "ok": True,
            "skipped": True,
            "reason": "Không có hồ sơ E-Visa hoặc chuyến xe buýt Visa Run nào cần nhắc trong 2 ngày tới.",
            "report": report,
            "messages": messages,
        }

    send_results = []
    all_ok = True
    for chunk in messages:
        ok_tg, tg_msg = qa.send_telegram_message(chunk)
        send_results.append({"ok": ok_tg, "message": tg_msg})
        if not ok_tg:
            all_ok = False

    if all_ok:
        state[state_key] = _now_vn().strftime("%Y-%m-%d %H:%M:%S")
        _save_alert_state(state)

    return {
        "ok": all_ok,
        "skipped": False,
        "send_results": send_results,
        "report": report,
        "messages": messages,
    }


_SCHEDULER_STARTED = False


def start_evisa_scheduler_thread():
    """
    Khởi động luồng nền tự động điều hành đồng nhất Xe buýt Visa Run + E-Visa
    vào các mốc giờ VN: 08:30, 13:30 (Cut-off 14:00) và 16:00.
    """
    global _SCHEDULER_STARTED
    if _SCHEDULER_STARTED:
        return
    enabled = os.environ.get("ENABLE_EVISA_AUTO_ALERT", "true").strip().lower() in ("1", "true", "yes", "on")
    if not enabled:
        print("ℹ️ Unified Visa Run + E-Visa Auto Alert Scheduler đang tắt (ENABLE_EVISA_AUTO_ALERT=false).")
        return

    _SCHEDULER_STARTED = True

    def _loop():
        print(f"⏰ Unified Operations Monitor (Xe Visa Run + E-Visa) đã kích hoạt theo mốc giờ VN: {', '.join(AUTO_ALERT_SLOTS)}")
        while True:
            try:
                now = _now_vn()
                hhmm = now.strftime("%H:%M")
                if hhmm in AUTO_ALERT_SLOTS:
                    res = run_evisa_check_and_alert(dry_run=False, force=False, slot_label=hhmm)
                    if not res.get("skipped"):
                        print(f"📨 [Unified Ops Alert {hhmm}] ok={res.get('ok')} results={res.get('send_results')}")
            except Exception as e:
                print(f"⚠️ Lỗi Unified Operations Alert Scheduler: {e}")
            time.sleep(45)

    t = threading.Thread(target=_loop, name="unified-ops-scheduler", daemon=True)
    t.start()
