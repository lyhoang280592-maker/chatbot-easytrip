import datetime
import json
import os
import pathlib
import sys
import urllib.request
from collections import defaultdict

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from excel_bctc_builder import export_standard_bctc_excel

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = pathlib.Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OPEX_FILE = BASE_DIR / "opex_config.json"

# Load local .env if present (gitignored; Render uses Environment Variables)
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

def _clean_env(key, default=""):
    val = os.environ.get(key, default).strip().strip('"').strip("'")
    if val.startswith(key + "="):
        val = val.split("=", 1)[1].strip().strip('"').strip("'")
    return val

APP_ID = _clean_env("LARK_APP_ID", "cli_aaf335eab3f81e13")
APP_SECRET = _clean_env("LARK_APP_SECRET", "")
APP_TOKEN = _clean_env("LARK_APP_TOKEN", "QIdAbCjeuaa6oxs9fyGjrHNapsh")
HR_FIN_APP_TOKEN = _clean_env("LARK_HR_FIN_APP_TOKEN", "LRPjbKMrSaO3jEs9EP3j4h66pbh")
TABLE_MAIN_ID = "tbluosVi3sQS9gIS"                # Data KH 2026 (Sổ chính)
TABLE_OFFBOOK_ID = "tblSj1LvcRzyUn0d"             # Khách ngoài sổ

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))


_LARK_TOKEN_CACHE = {"token": "", "exp": 0.0}


def get_lark_token():
    now_ts = datetime.datetime.now().timestamp()
    if _LARK_TOKEN_CACHE["token"] and now_ts < _LARK_TOKEN_CACHE["exp"]:
        return _LARK_TOKEN_CACHE["token"]
    req = urllib.request.Request(
        "https://open.larksuite.com/open-apis/auth/v3/tenant_access_token/internal",
        data=json.dumps({"app_id": APP_ID, "app_secret": APP_SECRET}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("code") != 0:
        raise RuntimeError(f"Lark auth error: {data}")
    tok = data["tenant_access_token"]
    ttl = max(300, int(data.get("expire", 7200)) - 600)
    _LARK_TOKEN_CACHE["token"] = tok
    _LARK_TOKEN_CACHE["exp"] = now_ts + ttl
    return tok


def list_lark_tables(token, app_token=APP_TOKEN):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{app_token}/tables"
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.loads(r.read().decode("utf-8"))
    if res.get("code") != 0:
        return {}
    return {t["name"]: (app_token, t["table_id"]) for t in res.get("data", {}).get("items", [])}


def sync_hr_and_opex_from_lark(token, table_map, opex_cfg, target_ym):
    """Tự động đọc HR_01, HR_02, FIN_01 từ Lark Base (cả Data lẫn HR_Va_Tai_Chinh)."""
    sync_status = {
        "Khách ngoài sổ": True,
        "HR_01_Ho_So_Nhan_Su": "HR_01_Ho_So_Nhan_Su" in table_map,
        "HR_02_Cham_Cong_Thang": "HR_02_Cham_Cong_Thang" in table_map,
        "FIN_01_Chi_Phi_OPEX": "FIN_01_Chi_Phi_OPEX" in table_map,
        "FIN_02_So_Quy_Va_Thue": "FIN_02_So_Quy_Va_Thue" in table_map,
    }
    cfg = json.loads(json.dumps(opex_cfg))

    # 1. Tự động đồng bộ Hồ sơ nhân sự & Chấm công tháng từ Lark Base
    if sync_status["HR_01_Ho_So_Nhan_Su"]:
        at1, tid1 = table_map["HR_01_Ho_So_Nhan_Su"]
        hr1_recs = fetch_all_records(token, tid1, at1)
        att_by_code = {}
        att_by_name = {}
        if sync_status["HR_02_Cham_Cong_Thang"]:
            at2, tid2 = table_map["HR_02_Cham_Cong_Thang"]
            for rec in fetch_all_records(token, tid2, at2):
                f = rec.get("fields", {})
                ky = to_str(f.get("Kỳ lương (YYYY-MM)"))
                if ky and ky != target_ym:
                    continue
                code = to_str(f.get("Mã NV"))
                nm = to_str(f.get("Họ và tên"))
                if code:
                    att_by_code[code] = f
                if nm:
                    att_by_name[nm.lower()] = f

        lark_staff = []
        for rec in hr1_recs:
            f = rec.get("fields", {})
            st = to_str(f.get("Trạng thái"))
            if "nghỉ" in st.lower():
                continue
            code = to_str(f.get("Mã NV"))
            name = to_str(f.get("Họ và tên"))
            if not name:
                continue
            grp = to_str(f.get("Khối Biên chế")) or "Khối 2"
            base_full = to_num(f.get("Lương cơ bản (VNĐ)"))
            bhxh_base = to_num(f.get("Lương đóng BHXH (VNĐ)"))
            npt = int(to_num(f.get("Số Người Phụ Thuộc (NPT)")))
            att = att_by_code.get(code) or att_by_name.get(name.lower()) or {}

            std_days = to_num(att.get("Công chuẩn")) or 26.0
            act_days = to_num(att.get("Ngày công thực tế")) if att else std_days
            prorated_base = round(base_full * (act_days / std_days)) if std_days > 0 else base_full

            night_pay = to_num(att.get("Giờ ca tối sau 18h")) * 38000
            stay_pay = to_num(att.get("Số lần lưu trú xa (500k)")) * 500000
            rev_pay = to_num(att.get("Review 5.0★ khen đích danh")) * 100000
            vip_comm = to_num(att.get("Hoa hồng VIP & Bán chéo 25%"))
            kpi_pay = to_num(att.get("Thưởng KPI không lỗi"))
            deduct = to_num(att.get("Khấu trừ / Tạm ứng"))
            total_bonus = round(night_pay + stay_pay + rev_pay + vip_comm + kpi_pay - deduct)

            lark_staff.append({
                "name": f"{name} ({int(act_days)}/{int(std_days)} công)" if att else name,
                "group": grp,
                "base": prorated_base,
                "bhxh_base": bhxh_base,
                "bonus": total_bonus,
                "npt": npt,
            })
        if lark_staff:
            cfg["payroll_staff"] = lark_staff

    # 2. Tự động đồng bộ Chi phí cố định OPEX & VAT đầu vào từ FIN_01_Chi_Phi_OPEX
    if sync_status["FIN_01_Chi_Phi_OPEX"]:
        at3, tid3 = table_map["FIN_01_Chi_Phi_OPEX"]
        fin_recs = fetch_all_records(token, tid3, at3)
        m_map = {"thue_van_phong": 0.0, "dien_nuoc": 0.0, "nuoc_uong": 0.0, "hoa": 0.0, "van_phong_pham": 0.0, "chi_phi_khac": 0.0}
        o_map = {"an_ca_nhan_vien": 0.0}
        vat_in_sum = 0.0
        matched = 0
        for rec in fin_recs:
            f = rec.get("fields", {})
            ym = to_str(f.get("Tháng (YYYY-MM)"))
            if ym and ym != target_ym:
                continue
            amt = to_num(f.get("Số tiền (VNĐ)"))
            if amt == 0 and not to_str(f.get("Nhóm chi phí")):
                continue
            vat_in_sum += to_num(f.get("VAT đầu vào khấu trừ"))
            src = to_str(f.get("Nguồn chi")).lower()
            cat = to_str(f.get("Nhóm chi phí")).lower()
            matched += 1
            if "ngoài sổ" in src or "ăn ca" in cat:
                o_map["an_ca_nhan_vien"] += amt
            elif "thuê" in cat:
                m_map["thue_van_phong"] += amt
            elif "điện" in cat:
                m_map["dien_nuoc"] += amt
            elif "nước uống" in cat:
                m_map["nuoc_uong"] += amt
            elif "hoa" in cat:
                m_map["hoa"] += amt
            elif "văn phòng phẩm" in cat:
                m_map["van_phong_pham"] += amt
            else:
                m_map["chi_phi_khac"] += amt
        if matched > 0:
            cfg["main_book_monthly_opex"] = m_map
            cfg["offbook_monthly_opex"] = o_map
            cfg.setdefault("tax_inputs", {})["vat_input_credit"] = vat_in_sum

    return cfg, sync_status


def fetch_all_records(token, table_id, app_token=APP_TOKEN):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    records = []
    page_token = None
    while True:
        url = f"https://open.larksuite.com/open-apis/bitable/v1/apps/{app_token}/tables/{table_id}/records?page_size=500"
        if page_token:
            url += f"&page_token={page_token}"
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=25) as r:
            res = json.loads(r.read().decode("utf-8"))
        if res.get("code") != 0:
            raise RuntimeError(f"Lark fetch error ({table_id}): {res}")
        data = res.get("data", {})
        records.extend(data.get("items", []))
        if not data.get("has_more"):
            break
        page_token = data.get("page_token")
    return records


def to_num(v):
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, list):
        return sum(to_num(x) for x in v)
    if isinstance(v, dict):
        if "value" in v:
            return to_num(v["value"])
        if "text" in v:
            return to_num(v["text"])
        return 0.0
    s = str(v).replace(",", "").replace(" ", "").replace("đ", "").replace("VND", "").strip()
    try:
        return float(s)
    except Exception:
        return 0.0


def to_str(v):
    if v is None:
        return ""
    if isinstance(v, list):
        return ", ".join(x for x in (to_str(i) for i in v) if x)
    if isinstance(v, dict):
        return str(v.get("text") or v.get("name") or v.get("value") or "").strip()
    return str(v).strip()


def to_date_str(ts):
    if not ts:
        return ""
    if isinstance(ts, (int, float)) and ts > 1e11:
        return datetime.datetime.fromtimestamp(ts / 1000.0, tz=VN_TZ).strftime("%Y-%m-%d")
    return str(ts)[:10]


def load_opex():
    if OPEX_FILE.exists():
        return json.loads(OPEX_FILE.read_text(encoding="utf-8"))
    return {
        "payroll_cutoff_day": 25,
        "payment_day": 5,
        "bonus_rate_net_profit": 0.02,
        "main_book_monthly_opex": {"quy_luong_thang": 0, "thue_van_phong": 15000000, "dien_nuoc": 5000000, "nuoc_uong": 300000, "hoa": 4000000, "van_phong_pham": 1000000, "chi_phi_khac": 0},
        "offbook_monthly_opex": {"an_ca_nhan_vien": 9000000},
    }


def parse_table(records, source_key):
    rows = []
    by_month = defaultdict(lambda: defaultdict(float))
    by_day = defaultdict(lambda: defaultdict(float))
    by_status = defaultdict(lambda: {"cnt": 0, "rev": 0.0, "cost": 0.0, "profit": 0.0})
    receivables = []
    totals = defaultdict(float)

    for rec in records:
        f = rec.get("fields", {})
        if source_key == "main":
            name = to_str(f.get("Tên khách (Name)"))
            acc_date = to_date_str(f.get("Accounting Date"))
            ev_date = to_date_str(f.get("Event Date"))
            status = to_str(f.get("Transaction Status")) or "Chưa gắn trạng thái"
        else:
            name = to_str(f.get("Họ và tên"))
            acc_date = to_date_str(f.get("Accounting date"))
            ev_date = to_date_str(f.get("Event date"))
            status = to_str(f.get("Transaction status")) or "Chưa gắn trạng thái"

        eff_date = acc_date or ev_date
        ym = eff_date[:7] if len(eff_date) >= 7 else "Chưa có ngày"
        service = to_str(f.get("Loại dịch vụ (type)")) or "Khác"
        channel = to_str(f.get("Nguồn( Channel)")) or "Khác"
        nation = to_str(f.get("Quốc tịch (National)"))
        note = to_str(f.get("Ghi chú"))

        rev = to_num(f.get("Sales revenue"))
        bus_lh = to_num(f.get("Liên Hưng Bus"))
        bus_tx = to_num(f.get("Bus / Taxi"))
        ev_vn_real = to_num(f.get("Lệ phí EV VN thực tế"))
        ev_vn_ai = to_num(f.get("Lệ phí EV VN for AI"))
        ev_vn = ev_vn_real if ev_vn_real > 0 else ev_vn_ai
        p_luan = to_num(f.get("Mr. Luân"))
        p_tung = to_num(f.get("Mr. Tùng"))
        v_laos = to_num(f.get("Visa Laos"))
        v_cam_real = to_num(f.get("Lệ phí Visa Cam thực tế"))
        v_cam_ai = to_num(f.get("Lệ phí visa Cam for AI"))
        v_cam = v_cam_real if v_cam_real > 0 else v_cam_ai
        extra = to_num(f.get("Extra"))

        # Kiểm toán chứng từ đính kèm trên Lark: Paid Invoice, EV, Xác nhận THU & Xác nhận thanh toán EV
        pi_files = f.get("Paid Invoice")
        ev_files = f.get("EV")
        thu_files = f.get("Xác nhận THU")
        ev_pay_files = f.get("Xác nhận thanh toán EV")
        has_paid_inv = isinstance(pi_files, list) and len(pi_files) > 0
        ev_file_cnt = len(ev_files) if isinstance(ev_files, list) else 0
        has_thu_proof = isinstance(thu_files, list) and len(thu_files) > 0
        has_ev_pay_proof = isinstance(ev_pay_files, list) and len(ev_pay_files) > 0

        # Định mức hóa đơn xe Bus/Taxi CÓ HÓA ĐƠN GTGT 8% trong Sổ Chính:
        # Mộc Bài = 1.290.000đ | Lào = 1.250.000đ
        svc_l = service.lower()
        bus_inv_amt = 0.0
        bus_route_type = ""
        if source_key == "main" and (bus_tx > 0 or bus_lh > 0):
            if any(k in svc_l for k in ("cam", "mộc bài", "moc bai", "mbi")):
                bus_inv_amt = 1290000.0
                bus_route_type = "mocbai"
            elif any(k in svc_l for k in ("lào", "lao", "bờ y", "bo y")):
                bus_inv_amt = 1250000.0
                bus_route_type = "laos"
        bus_vat_in = bus_inv_amt - (bus_inv_amt / 1.08) if bus_inv_amt > 0 else 0.0

        total_cost_f = to_num(f.get("Total cost"))
        calc_cost = bus_lh + bus_tx + ev_vn + p_luan + p_tung + v_laos + v_cam + extra
        cost = total_cost_f if total_cost_f > 0 else calc_cost
        profit_f = to_num(f.get("Lợi nhuận trước thuế"))
        profit = profit_f if profit_f != 0 else (rev - cost)

        st_l = status.lower()
        has_paid_tag = has_thu_proof or any(k in st_l for k in ("đã thanh toán", "qr vcb", "qr bidv", "qr vrb", "qr mr", "paid"))
        is_cash_or_skim = ("cash" in st_l) or ("skimming" in st_l)
        is_unpaid = (not has_paid_tag) and (is_cash_or_skim or ("đợi thanh toán" in st_l) or ("unpaid" in st_l) or ("chưa thanh toán" in st_l))
        is_sponsor = "sponsor" in st_l
        is_collected = has_paid_tag or ((not is_unpaid) and (not is_sponsor) and (status != "Chưa gắn trạng thái"))

        row = {
            "source": "Sổ chính (Data KH 2026)" if source_key == "main" else "Khách ngoài sổ",
            "source_key": source_key,
            "date": eff_date,
            "ym": ym,
            "name": name,
            "nation": nation,
            "service": service,
            "channel": channel,
            "status": status,
            "rev": rev,
            "cost": cost,
            "profit": profit,
            "bus_lh": bus_lh,
            "bus_tx": bus_tx,
            "ev_vn": ev_vn,
            "p_luan": p_luan,
            "p_tung": p_tung,
            "v_cam": v_cam,
            "note": note,
            "is_collected": is_collected,
            "is_unpaid": is_unpaid,
        }
        rows.append(row)

        totals["cnt"] += 1
        totals["rev"] += rev
        totals["cost"] += cost
        totals["profit"] += profit
        totals["bus_lh"] += bus_lh
        totals["bus_tx"] += bus_tx
        totals["ev_vn"] += ev_vn
        totals["p_luan"] += p_luan
        totals["p_tung"] += p_tung
        totals["v_cam"] += v_cam
        if is_collected:
            totals["collected_rev"] += rev
            totals["collected_profit"] += profit
        if is_unpaid:
            totals["unpaid_cnt"] += 1
            totals["unpaid_rev"] += rev
            totals["unpaid_profit"] += profit
            receivables.append(row)

        m = by_month[ym]
        m["cnt"] += 1
        m["rev"] += rev
        m["cost"] += cost
        m["profit"] += profit
        m["thuho"] += (ev_vn + v_cam + v_laos)
        m["bus_inv_amt"] += bus_inv_amt
        m["bus_vat_in"] += bus_vat_in
        m["bus_laos_cnt"] += (1 if bus_route_type == "laos" else 0)
        m["bus_mocbai_cnt"] += (1 if bus_route_type == "mocbai" else 0)
        m["push_no_inv"] += (p_luan + p_tung)
        m["paid_inv_cnt"] += (1 if has_paid_inv else 0)
        m["ev_doc_cnt"] += (1 if ev_file_cnt >= 1 else 0)
        m["ev_dual_cnt"] += (1 if ev_file_cnt >= 2 else 0)
        m["missing_paid_inv"] += (1 if (ev_file_cnt >= 1 and not has_paid_inv) else 0)
        m["thu_proof_cnt"] += (1 if has_thu_proof else 0)
        m["ev_pay_proof_cnt"] += (1 if has_ev_pay_proof else 0)
        m["missing_thu_proof"] += (1 if (source_key == "offbook" and is_collected and not has_thu_proof) else 0)
        if is_collected:
            m["collected_rev"] += rev
            m["collected_profit"] += profit
        if is_unpaid:
            m["unpaid_cnt"] += 1
            m["unpaid_rev"] += rev
            m["unpaid_profit"] += profit

        if len(eff_date) == 10:
            drow = by_day[eff_date]
            drow["cnt"] += 1
            drow["rev"] += rev
            drow["cost"] += cost
            drow["profit"] += profit
            if is_collected:
                drow["collected_rev"] += rev
            if is_unpaid:
                drow["unpaid_rev"] += rev

        s = by_status[status]
        s["cnt"] += 1
        s["rev"] += rev
        s["cost"] += cost
        s["profit"] += profit

    receivables.sort(key=lambda r: (r["date"] or "9999-99-99", -r["rev"]))
    return {
        "totals": dict(totals),
        "by_month": {k: dict(v) for k, v in by_month.items()},
        "by_day": {k: dict(v) for k, v in by_day.items()},
        "by_status": [{"status": k, **v} for k, v in sorted(by_status.items(), key=lambda x: -x[1]["rev"])],
        "receivables": receivables,
        "rows": rows,
    }


def build_consolidated_report(main_recs, off_recs, opex_cfg, balance_entries=None):
    now = datetime.datetime.now(VN_TZ)
    current_ym = now.strftime("%Y-%m")

    main_data = parse_table(main_recs, "main")
    off_data = parse_table(off_recs, "offbook")
    bal_entries = list(balance_entries or [])

    bal_yms = {e.get("ym") for e in bal_entries if e.get("ym") and len(e.get("ym")) == 7}
    all_yms = sorted(set(main_data["by_month"].keys()) | set(off_data["by_month"].keys()) | bal_yms)
    valid_yms = [y for y in all_yms if y != "Chưa có ngày"]
    default_ym = current_ym if current_ym in valid_yms else (valid_yms[-1] if valid_yms else "ALL")

    all_days = sorted(set(main_data["by_day"].keys()) | set(off_data["by_day"].keys()))
    daily_by_month = defaultdict(list)
    for dt in all_days:
        md = main_data["by_day"].get(dt, {})
        od = off_data["by_day"].get(dt, {})
        m_rev, m_cost, m_prof = md.get("rev", 0.0), md.get("cost", 0.0), md.get("profit", 0.0)
        o_rev, o_cost, o_prof = od.get("rev", 0.0), od.get("cost", 0.0), od.get("profit", 0.0)
        daily_by_month[dt[:7]].append({
            "date": dt,
            "ym": dt[:7],
            "main_cnt": int(md.get("cnt", 0)),
            "main_rev": m_rev,
            "main_cost": m_cost,
            "main_profit": m_prof,
            "off_cnt": int(od.get("cnt", 0)),
            "off_rev": o_rev,
            "off_cost": o_cost,
            "off_profit": o_prof,
            "total_cnt": int(md.get("cnt", 0) + od.get("cnt", 0)),
            "total_rev": m_rev + o_rev,
            "total_cost": m_cost + o_cost,
            "total_profit": m_prof + o_prof,
        })

    main_opex_map = opex_cfg.get("main_book_monthly_opex", {})
    off_opex_map = opex_cfg.get("offbook_monthly_opex", {})
    main_opex_sum = sum(float(v or 0) for v in main_opex_map.values())
    off_opex_sum = sum(float(v or 0) for v in off_opex_map.values())

    months_combined = []
    for ym in all_yms:
        mm = main_data["by_month"].get(ym, {})
        om = off_data["by_month"].get(ym, {})
        m_rev, m_cost, m_prof = mm.get("rev", 0.0), mm.get("cost", 0.0), mm.get("profit", 0.0)
        o_rev, o_cost, o_prof = om.get("rev", 0.0), om.get("cost", 0.0), om.get("profit", 0.0)
        tot_rev = m_rev + o_rev
        tot_cost = m_cost + o_cost
        tot_prof = m_prof + o_prof
        months_combined.append({
            "ym": ym,
            "main_cnt": int(mm.get("cnt", 0)),
            "main_rev": m_rev,
            "main_cost": m_cost,
            "main_profit": m_prof,
            "main_thuho": mm.get("thuho", 0.0),
            "main_bus_inv": mm.get("bus_inv_amt", 0.0),
            "main_bus_vat_in": mm.get("bus_vat_in", 0.0),
            "main_bus_laos_cnt": int(mm.get("bus_laos_cnt", 0)),
            "main_bus_mocbai_cnt": int(mm.get("bus_mocbai_cnt", 0)),
            "main_push_no_inv": mm.get("push_no_inv", 0.0),
            "main_paid_inv_cnt": int(mm.get("paid_inv_cnt", 0)),
            "main_ev_doc_cnt": int(mm.get("ev_doc_cnt", 0)),
            "main_ev_dual_cnt": int(mm.get("ev_dual_cnt", 0)),
            "main_missing_paid_inv": int(mm.get("missing_paid_inv", 0)),
            "main_collected_rev": mm.get("collected_rev", 0.0),
            "main_collected_profit": mm.get("collected_profit", 0.0),
            "main_unpaid_rev": mm.get("unpaid_rev", 0.0),
            "off_cnt": int(om.get("cnt", 0)),
            "off_rev": o_rev,
            "off_cost": o_cost,
            "off_profit": o_prof,
            "off_collected_rev": om.get("collected_rev", 0.0),
            "off_collected_profit": om.get("collected_profit", 0.0),
            "off_unpaid_rev": om.get("unpaid_rev", 0.0),
            "off_thu_proof_cnt": int(om.get("thu_proof_cnt", 0)),
            "off_ev_pay_proof_cnt": int(om.get("ev_pay_proof_cnt", 0)),
            "off_missing_thu_proof": int(om.get("missing_thu_proof", 0)),
            "total_cnt": int(mm.get("cnt", 0) + om.get("cnt", 0)),
            "total_rev": tot_rev,
            "total_cost": tot_cost,
            "total_profit": tot_prof,
            "total_collected_rev": mm.get("collected_rev", 0.0) + om.get("collected_rev", 0.0),
            "total_collected_profit": mm.get("collected_profit", 0.0) + om.get("collected_profit", 0.0),
            "total_unpaid_rev": mm.get("unpaid_rev", 0.0) + om.get("unpaid_rev", 0.0),
            "margin": (tot_prof / tot_rev * 100.0) if tot_rev else 0.0,
        })

    all_receivables = sorted(
        main_data["receivables"] + off_data["receivables"],
        key=lambda r: (r["date"] or "9999-99-99", -r["rev"]),
    )

    return {
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S GMT+7"),
        "today_day": now.day,
        "today_str": now.strftime("%d/%m/%Y"),
        "default_ym": default_ym,
        "payroll_cutoff_day": int(opex_cfg.get("payroll_cutoff_day", 25)),
        "payment_day": int(opex_cfg.get("payment_day", 5)),
        "bonus_rate": float(opex_cfg.get("bonus_rate_net_profit", 0.02)),
        "main_opex": main_opex_map,
        "off_opex": off_opex_map,
        "main_opex_sum": main_opex_sum,
        "off_opex_sum": off_opex_sum,
        "payroll_staff": opex_cfg.get("payroll_staff", []),
        "tax_inputs": opex_cfg.get("tax_inputs", {"vat_input_credit": 0, "cit_addback": 0}),
        "main_ytd_rev": main_data["totals"].get("rev", 0.0),
        "main": {
            "totals": main_data["totals"],
            "by_status": main_data["by_status"],
            "receivables": main_data["receivables"],
        },
        "offbook": {
            "totals": off_data["totals"],
            "by_status": off_data["by_status"],
            "receivables": off_data["receivables"],
        },
        "months": months_combined,
        "daily_by_month": dict(daily_by_month),
        "balance_entries": bal_entries,
        "wallets": [
            "BIDV Cá nhân (8836142054)",
            "VCB Công ty (1068582577)",
            "Quỹ Tiền mặt VP 21 Phan Vinh",
        ],
        "all_receivables": all_receivables,
    }


def export_excel(report, xlsx_path):
    wb = openpyxl.Workbook()
    navy = PatternFill("solid", fgColor="0F172A")
    green_bg = PatternFill("solid", fgColor="DCFCE7")
    amber_bg = PatternFill("solid", fgColor="FEF3C7")
    blue_bg = PatternFill("solid", fgColor="EFF6FF")
    zebra = PatternFill("solid", fgColor="F8FAFC")
    white_bold = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Calibri", size=14, bold=True, color="0F172A")
    bold_font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    reg_font = Font(name="Calibri", size=10, color="1E293B")
    thin = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )
    vnd_fmt = '#,##0" ₫"'
    pct_fmt = "0.0%"

    # Sheet 1: Tong_Hop_Suc_Khoe (focus on default/current month + all-time)
    ws1 = wb.active
    ws1.title = "Tong_Hop_Suc_Khoe"
    cur_ym = report["default_ym"]
    cur_m = next((m for m in report["months"] if m["ym"] == cur_ym), {})
    m_opex = report["main_opex_sum"]
    o_opex = report["off_opex_sum"]
    m_net = cur_m.get("main_profit", 0) - m_opex
    o_net = cur_m.get("off_profit", 0) - o_opex
    tot_net = m_net + o_net

    ws1["A1"] = f"BÁO CÁO SỨC KHỎE TÀI CHÍNH HỢP NHẤT (2 NGUỒN) — THÁNG {cur_ym}"
    ws1["A1"].font = title_font
    ws1["A2"] = f"Cập nhật lúc: {report['generated_at']} | Chốt lương ngày {report['payroll_cutoff_day']} | Thanh toán lương & VP ngày {report['payment_day']}"
    ws1["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")

    rows1 = [
        ("HẠNG MỤC SỨC KHỎE TÀI CHÍNH (THÁNG " + cur_ym + ")", "SỔ CHÍNH (DATA KH 2026)", "NGOÀI SỔ (KHÁCH NGOÀI SỔ)", "HỢP NHẤT TOÀN CÔNG TY"),
        ("Số lượng đơn hàng", cur_m.get("main_cnt", 0), cur_m.get("off_cnt", 0), cur_m.get("total_cnt", 0)),
        ("1. Tổng Doanh thu (Sales revenue)", cur_m.get("main_rev", 0), cur_m.get("off_rev", 0), cur_m.get("total_rev", 0)),
        ("2. Tổng Giá vốn trực tiếp (COGS)", cur_m.get("main_cost", 0), cur_m.get("off_cost", 0), cur_m.get("total_cost", 0)),
        ("3. Lợi nhuận gộp (Gross Profit)", cur_m.get("main_profit", 0), cur_m.get("off_profit", 0), cur_m.get("total_profit", 0)),
        ("4. Chi phí cố định phân bổ (OPEX)", m_opex, o_opex, m_opex + o_opex),
        ("5. Lợi nhuận ròng (Net Profit)", m_net, o_net, tot_net),
        ("6. Thưởng Quý 2% Net Profit (Khối 1)", max(0, m_net * report["bonus_rate"]), max(0, o_net * report["bonus_rate"]), max(0, tot_net * report["bonus_rate"])),
        ("7. Công nợ đang chờ thu (Unpaid)", cur_m.get("main_unpaid_rev", 0), cur_m.get("off_unpaid_rev", 0), cur_m.get("total_unpaid_rev", 0)),
    ]
    for r_idx, rvals in enumerate(rows1, start=4):
        for c_idx, val in enumerate(rvals, start=1):
            cell = ws1.cell(row=r_idx, column=c_idx, value=val)
            cell.border = thin
            if r_idx == 4:
                cell.fill = navy; cell.font = white_bold; cell.alignment = Alignment(horizontal="center")
            else:
                cell.font = bold_font if r_idx in (8, 10, 11) else reg_font
                if c_idx >= 2 and r_idx != 5:
                    cell.number_format = vnd_fmt
                    cell.alignment = Alignment(horizontal="right")
                if r_idx in (8, 10): cell.fill = green_bg
                elif r_idx == 11: cell.fill = blue_bg
                elif r_idx == 12: cell.fill = amber_bg
    for c, w in enumerate([44, 24, 24, 26], 1):
        ws1.column_dimensions[get_column_letter(c)].width = w

    # Sheet 2: PnL_Theo_Thang_Hop_Nhat
    ws2 = wb.create_sheet("PnL_Theo_Thang_Hop_Nhat")
    h2 = ["Tháng", "Đơn Sổ Chính", "DT Sổ Chính", "Lãi Gộp Sổ Chính", "Đơn Ngoài Sổ", "DT Ngoài Sổ", "Lãi Gộp Ngoài Sổ", "Tổng DT Hợp Nhất", "Tổng Lãi Gộp", "Biên LN Gộp"]
    for c, h in enumerate(h2, 1):
        cell = ws2.cell(row=1, column=c, value=h)
        cell.fill = navy; cell.font = white_bold; cell.border = thin; cell.alignment = Alignment(horizontal="center")
    for idx, m in enumerate(report["months"], start=2):
        vals = [m["ym"], m["main_cnt"], m["main_rev"], m["main_profit"], m["off_cnt"], m["off_rev"], m["off_profit"], m["total_rev"], m["total_profit"], m["margin"]/100.0]
        for c, v in enumerate(vals, 1):
            cell = ws2.cell(row=idx, column=c, value=v)
            cell.border = thin; cell.font = reg_font
            if idx % 2 == 1: cell.fill = zebra
            if c in (3, 4, 6, 7, 8, 9): cell.number_format = vnd_fmt
            elif c == 10: cell.number_format = pct_fmt
    for c in range(1, len(h2) + 1):
        ws2.column_dimensions[get_column_letter(c)].width = 18

    # Sheet 3: Cong_No_Can_Thu_2_Bang
    ws3 = wb.create_sheet("Cong_No_Can_Thu_2_Bang")
    h3 = ["STT", "Nguồn Bảng", "Ngày", "Họ và tên", "Dịch vụ", "Kênh", "Doanh thu chờ thu", "Lợi nhuận gộp", "Trạng thái", "Ghi chú"]
    for c, h in enumerate(h3, 1):
        cell = ws3.cell(row=1, column=c, value=h)
        cell.fill = navy; cell.font = white_bold; cell.border = thin
    for idx, r in enumerate(report["all_receivables"], start=2):
        vals = [idx - 1, r["source"], r["date"], r["name"], r["service"], r["channel"], r["rev"], r["profit"], r["status"], r["note"]]
        for c, v in enumerate(vals, 1):
            cell = ws3.cell(row=idx, column=c, value=v)
            cell.border = thin; cell.font = reg_font
            if c in (7, 8): cell.number_format = vnd_fmt
            if c == 7: cell.fill = amber_bg
    for c, w in enumerate([6, 22, 13, 28, 22, 16, 18, 16, 22, 30], 1):
        ws3.column_dimensions[get_column_letter(c)].width = w

    wb.save(xlsx_path)


def export_html_dashboard(report, html_path):
    data_json = json.dumps(report, ensure_ascii=False)
    html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#070b14">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Finance">
<link rel="manifest" href="/manifest.json?v=easytrip2">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png?v=easytrip2">
<link rel="icon" type="image/png" href="/apple-touch-icon.png?v=easytrip2">
<title>Finance — Babysitter Vietnam (MST 4202015912)</title>
<style>
  :root {{
    --bg:#070b14; --card:#0f172a; --card2:#131c31; --navy:#020617;
    --blue:#38bdf8; --green:#22c55e; --amber:#f59e0b; --red:#ef4444; --pink:#f472b6;
    --text:#f1f5f9; --muted:#94a3b8; --border:#1e293b;
  }}
  * {{ box-sizing:border-box; }}
  body {{ font-family:'Segoe UI',Arial,sans-serif; background:radial-gradient(circle at top right,#0f1f3d 0%,#070b14 55%); color:var(--text); margin:0; padding:18px; min-height:100vh; }}
  .wrap {{ max-width:1420px; margin:0 auto; }}
  .topbar {{ display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px; background:linear-gradient(135deg,#0b1329 0%,#172554 100%); border:1px solid #1e3a8a; color:#fff; padding:18px 22px; border-radius:14px; margin-bottom:14px; box-shadow:0 10px 30px rgba(0,0,0,0.45); }}
  .topbar h1 {{ margin:0; font-size:19px; letter-spacing:0.3px; }}
  .topbar .sub {{ font-size:12px; color:#94a3b8; margin-top:4px; }}
  .topbar code {{ background:rgba(56,189,248,0.15); color:#7dd3fc; padding:2px 6px; border-radius:4px; }}
  .controls {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px; }}
  .controls select {{ padding:8px 12px; border-radius:8px; border:1px solid #334155; background:#0b1220; font-weight:700; font-size:13px; color:#f8fafc; }}
  .btn {{ background:#16a34a; color:#fff; border:none; padding:8px 14px; border-radius:8px; font-size:12.5px; font-weight:700; cursor:pointer; transition:0.15s; }}
  .btn:hover {{ filter:brightness(1.12); transform:translateY(-1px); }}
  .btn-blue {{ background:#0284c7; }}
  .alert-radar {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(290px, 1fr)); gap:12px; margin-bottom:14px; }}
  .al-card {{ border-radius:12px; padding:12px 15px; border:1px solid var(--border); background:var(--card); display:flex; align-items:flex-start; gap:11px; }}
  .al-dot {{ width:11px; height:11px; border-radius:50%; margin-top:4px; flex:0 0 auto; }}
  .al-ok {{ border-left:4px solid var(--green); background:rgba(34,197,94,0.08); }}
  .al-ok .al-dot {{ background:var(--green); box-shadow:0 0 10px var(--green); }}
  .al-warn {{ border-left:4px solid var(--amber); background:rgba(245,158,11,0.10); }}
  .al-warn .al-dot {{ background:var(--amber); box-shadow:0 0 10px var(--amber); }}
  .al-bad {{ border-left:4px solid var(--red); background:rgba(239,68,68,0.12); }}
  .al-bad .al-dot {{ background:var(--red); box-shadow:0 0 10px var(--red); }}
  .al-title {{ font-size:11.5px; font-weight:800; letter-spacing:0.4px; text-transform:uppercase; color:#cbd5e1; }}
  .al-val {{ font-size:13.5px; font-weight:700; margin-top:3px; color:#fff; }}
  .al-sub {{ font-size:11.5px; color:var(--muted); margin-top:2px; }}
  .health-strip {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(260px, 1fr)); gap:12px; margin-bottom:14px; }}
  .h-card {{ background:var(--card); border-radius:12px; padding:13px 16px; border:1px solid var(--border); display:flex; align-items:center; justify-content:space-between; gap:10px; }}
  .h-badge {{ padding:5px 12px; border-radius:999px; font-size:11.5px; font-weight:800; letter-spacing:0.4px; }}
  .hb-ok {{ background:rgba(34,197,94,0.18); color:#4ade80; border:1px solid rgba(34,197,94,0.4); }}
  .hb-warn {{ background:rgba(245,158,11,0.18); color:#fbbf24; border:1px solid rgba(245,158,11,0.4); }}
  .hb-bad {{ background:rgba(239,68,68,0.2); color:#f87171; border:1px solid rgba(239,68,68,0.45); }}
  .tabs {{ display:flex; gap:8px; margin-bottom:14px; flex-wrap:wrap; }}
  .tab {{ padding:9px 16px; border-radius:10px; border:1px solid #334155; background:#0b1220; font-weight:700; font-size:13px; cursor:pointer; color:#94a3b8; }}
  .tab.active {{ background:linear-gradient(135deg,#0284c7,#2563eb); color:#fff; border-color:#38bdf8; box-shadow:0 4px 14px rgba(56,189,248,0.25); }}
  .kpi-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(210px, 1fr)); gap:13px; margin-bottom:16px; }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:15px; box-shadow:0 4px 14px rgba(0,0,0,0.25); }}
  .kpi .lbl {{ font-size:11px; font-weight:700; color:var(--muted); text-transform:uppercase; letter-spacing:0.4px; }}
  .kpi .val {{ font-size:21px; font-weight:800; margin-top:5px; color:#f8fafc; font-variant-numeric:tabular-nums; }}
  .kpi .hint {{ font-size:12px; color:var(--muted); margin-top:4px; }}
  .kpi.green {{ border-top:3px solid var(--green); }} .kpi.green .val {{ color:#4ade80; }}
  .kpi.blue {{ border-top:3px solid var(--blue); }} .kpi.blue .val {{ color:#38bdf8; }}
  .kpi.amber {{ border-top:3px solid var(--amber); }} .kpi.amber .val {{ color:#fbbf24; }}
  .kpi.red {{ border-top:3px solid var(--red); }} .kpi.red .val {{ color:#f87171; }}
  .charts-grid {{ display:grid; grid-template-columns:1.35fr 0.65fr; gap:14px; margin-bottom:16px; }}
  @media (max-width:980px) {{ .charts-grid {{ grid-template-columns:1fr; }} }}
  .chart-wrap {{ position:relative; width:100%; overflow-x:auto; }}
  .chart-legend {{ display:flex; gap:14px; flex-wrap:wrap; font-size:11.5px; color:#cbd5e1; margin-bottom:8px; }}
  .lg-dot {{ display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:5px; vertical-align:middle; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:16px 18px; margin-bottom:16px; box-shadow:0 6px 20px rgba(0,0,0,0.3); }}
  .card h2 {{ margin:0 0 12px 0; font-size:15px; color:#f8fafc; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; }}
  .card code {{ background:#1e293b; color:#7dd3fc; padding:2px 6px; border-radius:4px; }}
  .opex-2col {{ display:grid; grid-template-columns:1.4fr 0.6fr; gap:14px; margin-bottom:12px; }}
  @media (max-width:900px) {{ .opex-2col {{ grid-template-columns:1fr; }} }}
  .opex-group {{ background:var(--card2); border:1px dashed #334155; border-radius:10px; padding:12px; }}
  .opex-group h3 {{ margin:0 0 8px 0; font-size:12.5px; color:#e2e8f0; }}
  .opex-inputs {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:8px; }}
  .opex-inputs label {{ display:block; font-size:11px; font-weight:700; color:#94a3b8; margin-bottom:3px; }}
  input, select {{ background:#0b1220 !important; color:#f8fafc !important; border:1px solid #334155 !important; border-radius:7px; }}
  input:focus, select:focus {{ outline:none; border-color:#38bdf8 !important; box-shadow:0 0 0 2px rgba(56,189,248,0.25); }}
  .opex-inputs input {{ width:100%; padding:6px 8px; font-size:13px; font-weight:700; }}
  .net-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(260px, 1fr)); gap:10px; }}
  .net-pill {{ background:rgba(34,197,94,0.10); border:1px solid rgba(34,197,94,0.35); color:#e2e8f0; border-radius:10px; padding:11px 14px; font-size:13px; }}
  .net-pill strong {{ color:#4ade80; }}
  .net-pill.warn {{ background:rgba(239,68,68,0.12); border-color:rgba(239,68,68,0.45); }}
  .net-pill.warn strong {{ color:#f87171; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ border-bottom:1px solid #1e293b; padding:8px 10px; text-align:left; color:#e2e8f0; }}
  th {{ background:#0b1220; font-weight:700; color:#94a3b8; font-size:11.5px; text-transform:uppercase; }}
  tbody tr:hover {{ background:rgba(56,189,248,0.05); }}
  .num {{ text-align:right; font-variant-numeric:tabular-nums; font-weight:600; }}
  .badge {{ display:inline-block; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
  .b-main {{ background:rgba(56,189,248,0.18); color:#38bdf8; border:1px solid rgba(56,189,248,0.35); }}
  .b-off {{ background:rgba(244,114,182,0.18); color:#f472b6; border:1px solid rgba(244,114,182,0.35); }}
  .tooltip {{ position:fixed; pointer-events:none; background:#020617; border:1px solid #38bdf8; color:#f8fafc; padding:8px 11px; border-radius:8px; font-size:12px; box-shadow:0 8px 24px rgba(0,0,0,0.6); display:none; z-index:999; line-height:1.5; }}
  .view-nav {{ display:flex; gap:8px; margin-bottom:14px; flex-wrap:wrap; background:#0b1220; padding:6px; border-radius:12px; border:1px solid #1e293b; }}
  .v-btn {{ flex:1; min-width:130px; padding:10px 12px; border:none; border-radius:9px; background:transparent; color:#94a3b8; font-weight:700; font-size:13px; cursor:pointer; transition:0.15s; }}
  .v-btn.active {{ background:linear-gradient(135deg,#0284c7,#2563eb); color:#fff; box-shadow:0 4px 12px rgba(56,189,248,0.28); }}
  .view-sec {{ display:none; }}
  .view-sec.active {{ display:block; }}
  .mobile-bottom-nav {{ display:none; }}
  .mob-cards {{ display:none; }}
  @media (max-width:768px) {{
    body {{ padding:10px 10px calc(76px + env(safe-area-inset-bottom)) 10px; }}
    .topbar {{ padding:14px; border-radius:12px; }}
    .topbar h1 {{ font-size:16px; }}
    .controls {{ width:100%; }}
    .controls select, .controls .btn {{ flex:1; text-align:center; padding:9px 8px; font-size:12px; }}
    .view-nav {{ display:none; }}
    .kpi-grid {{ grid-template-columns:1fr 1fr; gap:9px; }}
    .kpi {{ padding:12px; }}
    .kpi .val {{ font-size:16.5px; }}
    .alert-radar {{ grid-template-columns:1fr; gap:9px; }}
    .desk-table-wrap {{ display:none; }}
    .mob-cards {{ display:grid; gap:10px; }}
    .m-card {{ background:#131c31; border:1px solid #1e293b; border-radius:12px; padding:12px; }}
    .m-card-head {{ display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px; }}
    .m-row {{ display:flex; justify-content:space-between; font-size:12.5px; padding:3px 0; color:#cbd5e1; }}
    .m-inputs {{ display:grid; grid-template-columns:1fr 1fr; gap:8px; margin:8px 0; }}
    .m-inputs label {{ display:block; font-size:10.5px; color:#94a3b8; margin-bottom:3px; }}
    .m-inputs input {{ width:100%; padding:7px; font-size:13px; }}
    .mobile-bottom-nav {{
      display:grid; grid-template-columns:repeat(6, 1fr); position:fixed; left:0; right:0; bottom:0;
      background:rgba(7,11,20,0.96); backdrop-filter:blur(12px); border-top:1px solid #1e293b;
      padding:6px 4px calc(6px + env(safe-area-inset-bottom)) 4px; z-index:999;
    }}
    .mb-btn {{ background:transparent; border:none; color:#64748b; display:flex; flex-direction:column; align-items:center; gap:2px; font-size:10px; font-weight:700; padding:4px 2px; cursor:pointer; }}
    .mb-btn span.ic {{ font-size:17px; line-height:1.1; }}
    .mb-btn.active {{ color:#38bdf8; }}
  }}
  .pnl-logo-full {{ height:48px; width:auto; max-width:220px; object-fit:contain; background:#fff; padding:4px 10px; border-radius:10px; border:1px solid #38bdf8; flex:0 0 auto; }}
  .pnl-logo-round {{ display:none; width:48px; height:48px; border-radius:50%; object-fit:contain; background:#fff; padding:3px; border:2px solid #38bdf8; flex:0 0 auto; }}
  @media (max-width:639px) {{ .pnl-logo-full {{ display:none; }} .pnl-logo-round {{ display:block; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div style="display:flex;align-items:center;gap:13px;">
      <img class="pnl-logo-full" src="/logo.png?v=bsv2026b" alt="Babysitter Vietnam">
      <img class="pnl-logo-round" src="/logo-round.png?v=bsv2026b" alt="Babysitter Vietnam">
      <div>
        <h1>FINANCE — BABYSITTER VIETNAM (REAL-TIME)</h1>
        <div class="sub">Pháp nhân: <code>Công ty TNHH Babysitter Vietnam (MST 4202015912)</code> · Hợp nhất: <code>Khách ngoài sổ</code> + <code>VCB Babysitter (1056275448)</code> · Cập nhật: <strong id="gen-at"></strong></div>
      </div>
    </div>
    <div class="controls">
      <select id="ym-select" onchange="renderAll()"></select>
      <button class="btn" id="btn-sync" onclick="syncLarkNow()">🔄 Đồng bộ Lark Ngay</button>
      <a href="/thu-chi" class="btn btn-blue" style="text-decoration:none;display:inline-flex;align-items:center;">🧾 Cổng Thu-Chi NV</a>
      <button class="btn btn-blue" onclick="downloadExcel()">📥 Tải Excel BCTC 2026</button>
    </div>
  </div>

  <div class="view-nav" id="desk-view-nav">
    <button class="v-btn active" data-view="overview" onclick="switchView('overview')">📊 1. Tổng Quan &amp; Biểu Đồ</button>
    <button class="v-btn" data-view="payroll" onclick="switchView('payroll')">👥 2. Lương &amp; Chấm Công</button>
    <button class="v-btn" data-view="tax" onclick="switchView('tax')">🧾 3. Thuế 2026 &amp; OPEX</button>
    <button class="v-btn" data-view="months" onclick="switchView('months')">📅 4. P&amp;L Theo Tháng</button>
    <button class="v-btn" data-view="debts" onclick="switchView('debts')">⚠️ 5. Công Nợ (<span id="nav-debt-cnt">0</span>)</button>
    <button class="v-btn" data-view="qa" onclick="switchView('qa')">🛡️ 6. Kiểm Soát QA (<span id="nav-qa-cnt">0</span>)</button>
  </div>

  <div id="view-overview" class="view-sec active">
  <div class="alert-radar" id="alert-radar"></div>

  <div id="lark-sync-bar" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:12px;padding:8px 12px;background:#0f172a;border:1px solid #1e293b;border-radius:10px;font-size:11.5px;"></div>

  <div class="health-strip" id="health-strip"></div>

  <div class="tabs">
    <button class="tab active" data-tab="all" onclick="switchTab('all')">🏢 Tổng Hợp (Babysitter Vietnam)</button>
    <button class="tab" data-tab="off" onclick="switchTab('off')">📙 Khách Ngoài Sổ (Visa &amp; Bảo mẫu)</button>
  </div>

  <div class="kpi-grid" id="kpi-grid"></div>

  <div class="card" id="balance-card">
    <h2>
      <span>🏦 Số Dư Tài Khoản Thực Tế &amp; Biến Động Kỳ (<span id="bal-ym-lbl"></span>)</span>
      <a href="/thu-chi" class="btn btn-blue" style="text-decoration:none;font-size:12px;padding:6px 11px;">+ Nhập Số Dư / Thu-Chi</a>
    </h2>
    <div class="kpi-grid" id="bal-kpi-grid" style="margin-bottom:12px;"></div>
    <div class="desk-table-wrap" style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Tài khoản / Quỹ</th>
            <th class="num">Số dư đầu kỳ</th>
            <th class="num">Số dư cuối kỳ (Hiện tại)</th>
            <th class="num">Biến động thực tế</th>
            <th>Cập nhật gần nhất</th>
          </tr>
        </thead>
        <tbody id="tbl-balances"></tbody>
      </table>
    </div>
    <div id="mob-balances" class="mob-cards"></div>
  </div>

  <div class="charts-grid">
    <div class="card" style="margin-bottom:0;">
      <h2>
        <span>🕯️ Biểu Đồ Nến Lợi Nhuận Gộp Theo Tháng (Xanh: Tăng · Đỏ: Giảm)</span>
        <span style="font-size:11.5px;color:#94a3b8;">Chạm/di chuột vào nến để xem chi tiết</span>
      </h2>
      <div class="chart-legend">
        <span><i class="lg-dot" style="background:#22c55e;"></i>Nến Xanh: Tăng</span>
        <span><i class="lg-dot" style="background:#ef4444;"></i>Nến Đỏ: Giảm</span>
        <span><i class="lg-dot" style="background:#f59e0b;"></i>Đứt Vàng: Hòa vốn OPEX</span>
      </div>
      <div class="chart-wrap"><svg id="candle-svg" width="100%" height="260" viewBox="0 0 820 260"></svg></div>
    </div>
    <div class="card" style="margin-bottom:0;">
      <h2><span>📊 Tỷ Trọng 2 Nguồn (Tháng Đang Chọn)</span></h2>
      <div class="chart-legend">
        <span><i class="lg-dot" style="background:#38bdf8;"></i>Sổ Chính</span>
        <span><i class="lg-dot" style="background:#f472b6;"></i>Ngoài Sổ</span>
      </div>
      <div class="chart-wrap"><svg id="mix-svg" width="100%" height="260" viewBox="0 0 380 260"></svg></div>
    </div>
  </div>

  <div class="card" style="margin-top:16px;">
    <h2>
      <span>📈 PnL Theo Ngày Thời Gian Thực &amp; Biến Động Số Dư (<span id="daily-ym-lbl"></span>)</span>
      <span style="font-size:11.5px;color:#94a3b8;" id="daily-sub-lbl">Tự động cập nhật khi chọn tháng ở góc trên</span>
    </h2>
    <div class="chart-legend">
      <span><i class="lg-dot" style="background:#22c55e;"></i>Lãi gộp ngày (+)</span>
      <span><i class="lg-dot" style="background:#ef4444;"></i>Lãi gộp ngày (-)</span>
      <span><i class="lg-dot" style="background:#f59e0b;"></i>Đường Lũy kế PnL tháng</span>
      <span><i class="lg-dot" style="background:#38bdf8;"></i>Đường Tổng Số Dư Thực Tế</span>
    </div>
    <div class="chart-wrap" style="margin-bottom:12px;"><svg id="daily-pnl-svg" width="100%" height="240" viewBox="0 0 960 240"></svg></div>
    <div class="desk-table-wrap" style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Ngày</th>
            <th class="num">Đơn (Chính/Ngoài)</th>
            <th class="num">Doanh thu ngày</th>
            <th class="num">Giá vốn (COGS)</th>
            <th class="num">Lãi gộp ngày (PnL)</th>
            <th class="num">Lũy kế PnL tháng</th>
            <th class="num">Số dư thực tế cuối ngày</th>
            <th class="num">Biến động số dư ngày</th>
          </tr>
        </thead>
        <tbody id="tbl-daily-pnl"></tbody>
      </table>
    </div>
    <div id="mob-daily-pnl" class="mob-cards"></div>
  </div>
  </div>
  <div id="chart-tooltip" class="tooltip"></div>

  <div id="view-payroll" class="view-sec">
  <div class="card">
    <h2>
      <span>👥 Bảng Lương, BHXH &amp; Thuế TNCN 2026 (Chốt 25 · Chi 05)</span>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn btn-blue" onclick="addStaffRow()">+ Thêm nhân sự</button>
        <button class="btn" onclick="saveOpex()">💾 Lưu &amp; Xuất Excel</button>
      </div>
    </h2>
    <div class="desk-table-wrap" style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Họ tên / Vị trí</th><th>Khối</th><th>Lương cơ bản</th><th>Lương đóng BHXH</th><th>Phụ cấp / KPI</th><th>NPT</th>
            <th class="num">BHXH NV (10.5%)</th><th class="num">Thuế TNCN</th><th class="num">Thực lĩnh (05)</th><th class="num">Tổng CP DN</th><th></th>
          </tr>
        </thead>
        <tbody id="tbl-payroll"></tbody>
      </table>
    </div>
    <div id="mob-payroll" class="mob-cards"></div>
  </div>
  </div>

  <div id="view-tax" class="view-sec">
  <div class="card">
    <h2>
      <span>🧾 Tự động tính Thuế 2026 (GTGT 8% &amp; TNDN Luật 67/2025/QH15 — Sổ Chính)</span>
      <span class="badge b-main" id="tax-cit-badge">Bậc 15%</span>
    </h2>
    <div class="opex-inputs" style="margin-bottom:10px;">
      <div><label>VAT đầu vào có hóa đơn (VNĐ)</label><input type="number" id="tx-vat-in" step="100000" value="0"></div>
      <div><label>Chi phí điều chỉnh thuế TNDN (nếu có)</label><input type="number" id="tx-cit-adj" step="500000" value="0"></div>
    </div>
    <div class="net-grid" id="tax-grid"></div>
  </div>

  <div class="card">
    <h2>
      <span>🧮 Phân bổ Chi phí Cố định theo Nguồn Tiền (Chốt 25 · Chi 05)</span>
      <button class="btn btn-blue" onclick="saveOpex()">💾 Lưu &amp; Xuất Excel</button>
    </h2>
    <div class="opex-2col">
      <div class="opex-group">
        <h3>📘 Nguồn 1: Chi từ Sổ Chính (<code>Data KH 2026</code> — Thanh toán ngày 05)</h3>
        <div class="opex-inputs">
          <div><label>Quỹ lương &amp; BHXH (Tự tính)</label><input type="number" id="m-salary" readonly style="opacity:0.75;"></div>
          <div><label>Thuê văn phòng</label><input type="number" id="m-rent" step="500000"></div>
          <div><label>Điện nước</label><input type="number" id="m-elec" step="500000"></div>
          <div><label>Nước uống</label><input type="number" id="m-water" step="100000"></div>
          <div><label>Hoa</label><input type="number" id="m-flower" step="500000"></div>
          <div><label>Văn phòng phẩm</label><input type="number" id="m-stat" step="100000"></div>
          <div><label>Chi phí khác</label><input type="number" id="m-other" step="500000"></div>
        </div>
      </div>
      <div class="opex-group" style="border-color:#db2777;background:rgba(219,39,119,0.10);">
        <h3 style="color:#f472b6;">📙 Nguồn 2: Chi riêng từ <code>Khách ngoài sổ</code></h3>
        <div class="opex-inputs">
          <div><label>Ăn ca nhân viên (VNĐ/tháng)</label><input type="number" id="o-meal" step="500000"></div>
        </div>
        <div style="font-size:11.5px;color:#f9a8d4;margin-top:8px;">Riêng tiền ăn ca nhân viên lấy từ nguồn tiền ngoài của bảng <b>Khách ngoài sổ</b>.</div>
      </div>
    </div>
    <div class="net-grid" id="net-grid"></div>
  </div>

  <div class="card">
    <h2>
      <span>📂 Chứng Từ Thu - Chi &amp; Hóa Đơn Nhân Viên Gửi Lên (<span id="adm-v-cnt">0</span>)</span>
      <a href="/thu-chi" class="btn btn-blue" style="text-decoration:none;">+ Lập Phiếu / Tải Ảnh Hóa Đơn</a>
    </h2>
    <div style="overflow-x:auto;">
      <table>
        <thead><tr><th>Ngày</th><th>Loại</th><th>Nhân viên</th><th>Hạng mục / Quỹ</th><th class="num">Số tiền</th><th>Tệp đính kèm</th><th>Trạng thái CRM</th></tr></thead>
        <tbody id="adm-v-list"></tbody>
      </table>
    </div>
  </div>
  </div>

  <div id="view-months" class="view-sec">
  <div class="card">
    <h2>📅 P&amp;L Hợp Nhất Theo Tháng (Sổ Chính + Ngoài Sổ)</h2>
    <div style="overflow-x:auto;">
      <table>
        <thead>
          <tr>
            <th>Tháng</th>
            <th class="num">Đơn Chính</th><th class="num">DT Chính</th><th class="num">Lãi Gộp Chính</th>
            <th class="num">Đơn Ngoài</th><th class="num">DT Ngoài</th><th class="num">Lãi Gộp Ngoài</th>
            <th class="num">Tổng DT</th><th class="num">Tổng Lãi Gộp</th><th class="num">Biên</th>
          </tr>
        </thead>
        <tbody id="tbl-months"></tbody>
      </table>
    </div>
  </div>
  </div>

  <div id="view-debts" class="view-sec">
  <div class="card">
    <h2>
      <span>⚠️ Công nợ <code>Đang đợi thanh toán</code> cả 2 bảng (<span id="debt-cnt">0</span> đơn)</span>
      <button class="btn btn-blue" onclick="copyDebts()">📋 Copy nhắc Telegram</button>
    </h2>
    <div class="desk-table-wrap" style="overflow-x:auto;">
      <table>
        <thead><tr><th>Nguồn</th><th>Ngày</th><th>Họ và tên</th><th>Dịch vụ</th><th>Kênh</th><th class="num">Chờ thu</th><th class="num">Lãi gộp</th><th>Ghi chú</th></tr></thead>
        <tbody id="tbl-debts"></tbody>
      </table>
    </div>
    <div id="mob-debts" class="mob-cards"></div>
  </div>
  </div>

  <div id="view-qa" class="view-sec">
    <div class="kpi-grid" id="qa-kpi-grid"></div>

    <div class="card">
      <h2>
        <span>🛡️ Giám Sát Chất Lượng Dữ Liệu Tài Chính (QA Audit — Lưu Lark <code>FIN_04</code>)</span>
        <div style="display:flex;flex-wrap:wrap;gap:6px;">
          <button class="btn btn-blue" onclick="testTelegramBot()">📨 Test Telegram</button>
          <label class="btn btn-green" style="cursor:pointer;margin:0;">
            📥 Import Excel BIDV
            <input type="file" id="bidv-xlsx-input" accept=".xlsx,.xls" style="display:none;" onchange="uploadBidvExcel(this)">
          </label>
        </div>
      </h2>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px;">
        <select id="qa-filter-status" onchange="renderQA()" style="padding:7px 10px;border-radius:8px;background:#070b14;color:#fff;border:1px solid #334155;font-size:12.5px;">
          <option value="ACTIONABLE">🔥 Cần xử lý (Mới + Đã yêu cầu + NV phản hồi)</option>
          <option value="STAFF_REPLIED">💬 NV đã phản hồi — Chờ QL duyệt</option>
          <option value="REQUESTED">📩 Đang chờ NV tra tin nhắn</option>
          <option value="OPEN">🔴 Lỗi mới phát hiện</option>
          <option value="IGNORED_VALID">✅ Đã bỏ qua (Ngoại lệ ĐÚNG)</option>
          <option value="RESOLVED">✔️ Đã sửa &amp; Chốt Đạt</option>
          <option value="ALL">📋 Tất cả</option>
        </select>
        <select id="qa-filter-source" onchange="renderQA()" style="padding:7px 10px;border-radius:8px;background:#070b14;color:#fff;border:1px solid #334155;font-size:12.5px;">
          <option value="ALL">Tất cả nguồn</option>
          <option value="offbook">📙 Khách ngoài sổ (Babysitter &amp; Visa)</option>
          <option value="voucher">🧾 Phiếu /thu-chi</option>
        </select>
        <span id="qa-action-msg" style="font-size:12px;color:#38bdf8;font-weight:700;"></span>
      </div>
      <div class="desk-table-wrap" style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Nguồn / Ngày</th>
              <th>Khách hàng &amp; Kênh</th>
              <th>Lỗi phát hiện</th>
              <th class="num">Doanh thu / Chi phí</th>
              <th>Trạng thái &amp; Phản hồi</th>
              <th>Thao tác Giám sát</th>
            </tr>
          </thead>
          <tbody id="tbl-qa"></tbody>
        </table>
      </div>
      <div id="mob-qa" class="mob-cards"></div>
    </div>

    <div class="card">
      <h2>
        <span>🏦 Đối Soát Sao Kê BIDV Cá Nhân (8836142054) — Bảng <code>FIN_05_Sao_Ke_BIDV</code></span>
        <span id="bidv-recon-badge" style="font-size:12px;color:#94a3b8;"></span>
      </h2>
      <div style="background:rgba(56,189,248,0.08);border:1px solid rgba(56,189,248,0.3);border-radius:10px;padding:10px 12px;margin-bottom:12px;font-size:12px;color:#cbd5e1;line-height:1.55;">
        <div><strong>🔗 URL Webhook nhận sao kê BIDV Realtime (MacroDroid / SePay):</strong></div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:4px;">
          <code id="bidv-webhook-url" style="background:#070b14;padding:4px 8px;border-radius:6px;color:#38bdf8;word-break:break-all;"></code>
          <button class="btn btn-blue" style="padding:4px 9px;font-size:11.5px;" onclick="copyBidvWebhook()">📋 Copy URL</button>
          <button class="btn btn-green" style="padding:4px 9px;font-size:11.5px;" onclick="checkBidvWebhookLogs()">🔍 Kiểm tra MacroDroid</button>
        </div>
        <div id="bidv-debug-box" style="margin-top:6px;font-size:11.5px;color:#fbbf24;"></div>
      </div>
      <div class="desk-table-wrap" style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Thời gian</th>
              <th>Chiều</th>
              <th class="num">Số tiền BIDV</th>
              <th class="num">Số dư sau GD</th>
              <th>Nội dung chuyển khoản</th>
              <th>Đối soát Lark / Thu-Chi</th>
            </tr>
          </thead>
          <tbody id="tbl-bidv"></tbody>
        </table>
      </div>
    </div>
  </div>
</div>

<nav class="mobile-bottom-nav" id="mob-bottom-nav">
  <button class="mb-btn active" data-view="overview" onclick="switchView('overview')"><span class="ic">📊</span>Tổng quan</button>
  <button class="mb-btn" data-view="payroll" onclick="switchView('payroll')"><span class="ic">👥</span>Lương</button>
  <button class="mb-btn" data-view="tax" onclick="switchView('tax')"><span class="ic">🧾</span>Thuế</button>
  <button class="mb-btn" data-view="months" onclick="switchView('months')"><span class="ic">📅</span>Tháng</button>
  <button class="mb-btn" data-view="debts" onclick="switchView('debts')"><span class="ic">⚠️</span>Công nợ</button>
  <button class="mb-btn" data-view="qa" onclick="switchView('qa')"><span class="ic">🛡️</span>QA</button>
</nav>

<script>
let R = {data_json};
let activeTab = 'all';
let liveBalanceEntries = (R.balance_entries || []).slice();
const fmt = n => Math.round(n || 0).toLocaleString('vi-VN') + ' ₫';
const fmtSigned = n => (n >= 0 ? '+' : '-') + Math.round(Math.abs(n || 0)).toLocaleString('vi-VN') + ' ₫';

let staffData = [];

function calcPit(taxable) {{
  if (taxable <= 0) return 0;
  if (taxable <= 5000000) return taxable * 0.05;
  if (taxable <= 10000000) return taxable * 0.10 - 250000;
  if (taxable <= 18000000) return taxable * 0.15 - 750000;
  if (taxable <= 32000000) return taxable * 0.20 - 1650000;
  return taxable * 0.25 - 3250000;
}}

function switchView(v) {{
  document.querySelectorAll('.view-sec').forEach(s => s.classList.toggle('active', s.id === 'view-' + v));
  document.querySelectorAll('.v-btn, .mb-btn').forEach(b => b.classList.toggle('active', b.dataset.view === v));
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
}}

function renderPayrollTable() {{
  const rowsHtml = staffData.map((st, idx) => {{
    const base = parseFloat(st.base) || 0;
    const bhxhBase = parseFloat(st.bhxh_base) || 0;
    const bonus = parseFloat(st.bonus) || 0;
    const npt = parseInt(st.npt) || 0;
    return `<tr>
      <td><input type="text" value="${{(st.name||'').replace(/"/g,'&quot;')}}" style="width:100%;min-width:155px;padding:5px 7px;border-radius:5px;" oninput="updateStaff(${{idx}},'name',this.value)"></td>
      <td><select style="padding:5px;border-radius:5px;" onchange="updateStaff(${{idx}},'group',this.value)"><option value="Khối 1" ${{st.group==='Khối 1'?'selected':''}}>Khối 1</option><option value="Khối 2" ${{st.group!=='Khối 1'?'selected':''}}>Khối 2</option></select></td>
      <td><input type="number" step="500000" value="${{base}}" style="width:115px;padding:5px 7px;border-radius:5px;text-align:right;font-weight:600;" oninput="updateStaff(${{idx}},'base',this.value)"></td>
      <td><input type="number" step="500000" value="${{bhxhBase}}" style="width:115px;padding:5px 7px;border-radius:5px;text-align:right;font-weight:600;border-color:#38bdf8 !important;" oninput="updateStaff(${{idx}},'bhxh_base',this.value)"></td>
      <td><input type="number" step="100000" value="${{bonus}}" style="width:105px;padding:5px 7px;border-radius:5px;text-align:right;font-weight:600;" oninput="updateStaff(${{idx}},'bonus',this.value)"></td>
      <td><input type="number" min="0" max="10" value="${{npt}}" style="width:50px;padding:5px;border-radius:5px;text-align:center;font-weight:600;" oninput="updateStaff(${{idx}},'npt',this.value)"></td>
      <td class="num" id="p-bh-${{idx}}">0 ₫</td>
      <td class="num" id="p-pit-${{idx}}">0 ₫</td>
      <td class="num" id="p-take-${{idx}}" style="color:#4ade80">0 ₫</td>
      <td class="num" id="p-comp-${{idx}}" style="color:#38bdf8">0 ₫</td>
      <td><button type="button" onclick="removeStaff(${{idx}})" style="border:none;background:rgba(239,68,68,0.2);color:#f87171;border-radius:5px;padding:4px 8px;cursor:pointer;font-weight:700;">✕</button></td>
    </tr>`;
  }}).join('');
  document.getElementById('tbl-payroll').innerHTML = rowsHtml + `<tr style="background:rgba(34,197,94,0.16);font-weight:800;">
    <td colspan="2">TỔNG QUỸ LƯƠNG &amp; BHXH THÁNG</td>
    <td class="num" id="p-tot-base">0 ₫</td><td class="num" id="p-tot-bhbase">0 ₫</td><td class="num" id="p-tot-bonus">0 ₫</td><td></td>
    <td class="num" id="p-tot-bh">0 ₫</td><td class="num" id="p-tot-pit">0 ₫</td>
    <td class="num" id="p-tot-take" style="color:#4ade80">0 ₫</td>
    <td class="num" id="p-tot-comp" style="color:#38bdf8">0 ₫</td><td></td>
  </tr>`;

  const mobEl = document.getElementById('mob-payroll');
  if (mobEl) {{
    mobEl.innerHTML = staffData.map((st, idx) => `
      <div class="m-card">
        <div class="m-card-head">
          <strong style="font-size:13px;color:#fff;">${{st.name || 'Nhân sự'}}</strong>
          <span class="badge ${{st.group==='Khối 1'?'b-main':'b-off'}}">${{st.group}}</span>
        </div>
        <div class="m-inputs">
          <div><label>Lương cơ bản</label><input type="number" step="500000" value="${{parseFloat(st.base)||0}}" oninput="updateStaff(${{idx}},'base',this.value)"></div>
          <div><label>Lương đóng BHXH</label><input type="number" step="500000" value="${{parseFloat(st.bhxh_base)||0}}" oninput="updateStaff(${{idx}},'bhxh_base',this.value)"></div>
          <div><label>Phụ cấp / KPI</label><input type="number" step="100000" value="${{parseFloat(st.bonus)||0}}" oninput="updateStaff(${{idx}},'bonus',this.value)"></div>
          <div><label>Số NPT</label><input type="number" min="0" max="10" value="${{parseInt(st.npt)||0}}" oninput="updateStaff(${{idx}},'npt',this.value)"></div>
        </div>
        <div class="m-row"><span>BHXH NV (10.5%):</span><strong id="mp-bh-${{idx}}">0 ₫</strong></div>
        <div class="m-row"><span>Thực lĩnh (Chi 05):</span><strong id="mp-take-${{idx}}" style="color:#4ade80;">0 ₫</strong></div>
        <div class="m-row"><span>Tổng chi phí DN:</span><strong id="mp-comp-${{idx}}" style="color:#38bdf8;">0 ₫</strong></div>
      </div>
    `).join('');
  }}
  return recalcPayrollTotals();
}}

function recalcPayrollTotals() {{
  let totBase = 0, totBhBase = 0, totBonus = 0, totBhNv = 0, totPit = 0, totTake = 0, totComp = 0;
  staffData.forEach((st, idx) => {{
    const base = parseFloat(st.base) || 0;
    const bhxhBase = parseFloat(st.bhxh_base) || 0;
    const bonus = parseFloat(st.bonus) || 0;
    const npt = parseInt(st.npt) || 0;
    const gross = base + bonus;
    const bhNv = bhxhBase * 0.105;
    const bhDn = bhxhBase * 0.215;
    const taxable = Math.max(0, gross - bhNv - 15500000 - npt * 6200000);
    const pit = calcPit(taxable);
    const takeHome = gross - bhNv - pit;
    const compCost = gross + bhDn;
    totBase += base; totBhBase += bhxhBase; totBonus += bonus; totBhNv += bhNv; totPit += pit; totTake += takeHome; totComp += compCost;
    const set = (id, v) => {{ const el = document.getElementById(id); if (el) el.textContent = fmt(v); }};
    set('p-bh-' + idx, bhNv);
    set('p-pit-' + idx, pit);
    set('p-take-' + idx, takeHome);
    set('p-comp-' + idx, compCost);
    set('mp-bh-' + idx, bhNv);
    set('mp-take-' + idx, takeHome);
    set('mp-comp-' + idx, compCost);
  }});
  const setT = (id, v) => {{ const el = document.getElementById(id); if (el) el.textContent = fmt(v); }};
  setT('p-tot-base', totBase);
  setT('p-tot-bhbase', totBhBase);
  setT('p-tot-bonus', totBonus);
  setT('p-tot-bh', totBhNv);
  setT('p-tot-pit', totPit);
  setT('p-tot-take', totTake);
  setT('p-tot-comp', totComp);
  document.getElementById('m-salary').value = Math.round(totComp);
  try {{ localStorage.setItem('pnl_staff_draft', JSON.stringify(staffData)); }} catch (e) {{}}
  return totComp;
}}

function updateStaff(idx, key, val) {{
  staffData[idx][key] = (key === 'name' || key === 'group') ? val : (parseFloat(val) || 0);
  recalcPayrollTotals();
  renderAll();
}}
function addStaffRow() {{
  staffData.push({{ name: 'Nhân sự mới', group: 'Khối 2', base: 0, bonus: 0, npt: 0 }});
  renderPayrollTable();
  renderAll();
}}
function removeStaff(idx) {{
  staffData.splice(idx, 1);
  renderPayrollTable();
  renderAll();
}}

function initInputs() {{
  const mo = R.main_opex || {{}};
  const oo = R.off_opex || {{}};
  const tx = R.tax_inputs || {{}};
  staffData = JSON.parse(JSON.stringify(R.payroll_staff || []));
  document.getElementById('m-rent').value = mo.thue_van_phong || 0;
  document.getElementById('m-elec').value = mo.dien_nuoc || 0;
  document.getElementById('m-water').value = mo.nuoc_uong || 0;
  document.getElementById('m-flower').value = mo.hoa || 0;
  document.getElementById('m-stat').value = mo.van_phong_pham || 0;
  document.getElementById('m-other').value = mo.chi_phi_khac || 0;
  document.getElementById('o-meal').value = oo.an_ca_nhan_vien || 0;
  document.getElementById('tx-vat-in').value = tx.vat_input_credit || 0;
  document.getElementById('tx-cit-adj').value = tx.cit_addback || 0;
  renderPayrollTable();

  const sel = document.getElementById('ym-select');
  const prevSel = sel.value;
  const ymSet = new Set(R.months.map(m => m.ym).filter(y => y !== 'Chưa có ngày'));
  (liveBalanceEntries || []).forEach(e => {{ if (e.ym && e.ym.length === 7) ymSet.add(e.ym); }});
  const yms = Array.from(ymSet).sort().reverse();
  sel.innerHTML = yms.map(y => `<option value="${{y}}">Tháng ${{y}}</option>`).join('') + `<option value="ALL">Tất cả các tháng (Lũy kế)</option>`;
  sel.value = (prevSel && (prevSel === 'ALL' || ymSet.has(prevSel))) ? prevSel : (R.default_ym || (yms[0] || 'ALL'));
  document.getElementById('gen-at').textContent = R.generated_at;
}}

function getOpex() {{
  const g = id => parseFloat(document.getElementById(id).value) || 0;
  const mainOp = g('m-salary') + g('m-rent') + g('m-elec') + g('m-water') + g('m-flower') + g('m-stat') + g('m-other');
  const offOp = g('o-meal');
  return {{ mainOp, offOp, totalOp: mainOp + offOp }};
}}

function getSlice() {{
  const ym = document.getElementById('ym-select').value;
  if (ym === 'ALL') {{
    const m = R.main.totals, o = R.offbook.totals;
    const sumField = k => R.months.reduce((acc, x) => acc + (x[k] || 0), 0);
    return {{
      ym: 'ALL', isAll: true,
      main_cnt: m.cnt||0, main_rev: m.rev||0, main_cost: m.cost||0, main_profit: m.profit||0,
      main_thuho: sumField('main_thuho'), main_bus_inv: sumField('main_bus_inv'), main_bus_vat_in: sumField('main_bus_vat_in'),
      main_bus_laos_cnt: sumField('main_bus_laos_cnt'), main_bus_mocbai_cnt: sumField('main_bus_mocbai_cnt'),
      main_push_no_inv: sumField('main_push_no_inv'), main_paid_inv_cnt: sumField('main_paid_inv_cnt'),
      main_ev_doc_cnt: sumField('main_ev_doc_cnt'), main_ev_dual_cnt: sumField('main_ev_dual_cnt'), main_missing_paid_inv: sumField('main_missing_paid_inv'),
      main_unpaid_rev: m.unpaid_rev||0, main_collected_profit: m.collected_profit||0,
      off_cnt: o.cnt||0, off_rev: o.rev||0, off_cost: o.cost||0, off_profit: o.profit||0, off_unpaid_rev: o.unpaid_rev||0, off_collected_profit: o.collected_profit||0,
      off_thu_proof_cnt: sumField('off_thu_proof_cnt'), off_ev_pay_proof_cnt: sumField('off_ev_pay_proof_cnt'), off_missing_thu_proof: sumField('off_missing_thu_proof'),
      total_cnt: (m.cnt||0)+(o.cnt||0), total_rev: (m.rev||0)+(o.rev||0), total_cost: (m.cost||0)+(o.cost||0), total_profit: (m.profit||0)+(o.profit||0), total_unpaid_rev: (m.unpaid_rev||0)+(o.unpaid_rev||0),
    }};
  }}
  const found = R.months.find(x => x.ym === ym) || {{}};
  return {{ ...found, isAll: false }};
}}

function switchTab(t) {{
  activeTab = t;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === t));
  renderAll();
}}

function renderCandlestickChart(opTotal) {{
  const svg = document.getElementById('candle-svg');
  const tip = document.getElementById('chart-tooltip');
  const series = R.months.filter(m => m.ym !== 'Chưa có ngày' && m.total_cnt >= 3);
  if (!series.length) {{ svg.innerHTML = ''; return; }}

  const W = 820, H = 260, padL = 64, padR = 20, padT = 22, padB = 34;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const maxVal = Math.max(opTotal * 1.25, ...series.map(m => m.total_profit * 1.25), 10000000);
  const minVal = Math.min(0, ...series.map(m => m.total_profit * 0.8));
  const range = Math.max(maxVal - minVal, 1);
  const yOf = v => padT + plotH * (1 - (v - minVal) / range);

  let html = '';
  // Grid lines
  for (let k = 0; k <= 4; k++) {{
    const gv = minVal + (range * k / 4);
    const gy = yOf(gv);
    html += `<line x1="${{padL}}" y1="${{gy}}" x2="${{W-padR}}" y2="${{gy}}" stroke="#1e293b" stroke-width="1"/>`;
    html += `<text x="${{padL-8}}" y="${{gy+4}}" fill="#64748b" font-size="10.5" text-anchor="end">${{Math.round(gv/1e6)}}tr</text>`;
  }}

  // OPEX breakeven dashed amber line
  if (opTotal > 0 && opTotal <= maxVal) {{
    const oy = yOf(opTotal);
    html += `<line x1="${{padL}}" y1="${{oy}}" x2="${{W-padR}}" y2="${{oy}}" stroke="#f59e0b" stroke-width="1.6" stroke-dasharray="6 4"/>`;
    html += `<text x="${{W-padR-4}}" y="${{oy-5}}" fill="#fbbf24" font-size="10.5" font-weight="700" text-anchor="end">Hòa vốn OPEX: ${{Math.round(opTotal/1e6)}}tr</text>`;
  }}

  const step = plotW / series.length;
  const bodyW = Math.min(34, Math.max(14, step * 0.48));

  series.forEach((m, idx) => {{
    const prev = idx > 0 ? series[idx - 1].total_profit : m.total_profit * 0.92;
    const open = prev;
    const close = m.total_profit;
    const high = Math.max(open, close) * 1.12;
    const low = Math.max(minVal, Math.min(open, close) * 0.86);
    const isUp = close >= open;
    const col = isUp ? '#22c55e' : '#ef4444';
    const cx = padL + step * idx + step / 2;
    const yOpen = yOf(open), yClose = yOf(close), yHigh = yOf(high), yLow = yOf(low);
    const top = Math.min(yOpen, yClose);
    const bh = Math.max(6, Math.abs(yClose - yOpen));
    const pct = prev > 0 ? ((close - prev) / prev * 100) : 0;
    const pctStr = (pct >= 0 ? '+' : '') + pct.toFixed(0) + '%';

    html += `<g class="candle-g" data-idx="${{idx}}" style="cursor:pointer;">`;
    html += `<line x1="${{cx}}" y1="${{yHigh}}" x2="${{cx}}" y2="${{yLow}}" stroke="${{col}}" stroke-width="2"/>`;
    html += `<rect x="${{cx - bodyW/2}}" y="${{top}}" width="${{bodyW}}" height="${{bh}}" rx="3" fill="${{col}}" fill-opacity="0.88" stroke="${{col}}" stroke-width="1"/>`;
    html += `<text x="${{cx}}" y="${{yHigh - 5}}" fill="${{col}}" font-size="10" font-weight="700" text-anchor="middle">${{idx===0 ? Math.round(close/1e6)+'tr' : pctStr}}</text>`;
    html += `<text x="${{cx}}" y="${{H - 12}}" fill="#94a3b8" font-size="10.5" font-weight="600" text-anchor="middle">${{m.ym.slice(2)}}</text>`;
    html += `</g>`;
  }});

  svg.innerHTML = html;
  svg.querySelectorAll('.candle-g').forEach(g => {{
    const m = series[parseInt(g.dataset.idx)];
    g.addEventListener('mousemove', e => {{
      tip.style.display = 'block';
      tip.style.left = (e.clientX + 14) + 'px';
      tip.style.top = (e.clientY - 10) + 'px';
      tip.innerHTML = `<strong style="color:#38bdf8;">Tháng ${{m.ym}} (${{m.total_cnt}} đơn)</strong><br>Tổng DT: <b>${{fmt(m.total_rev)}}</b><br>Lãi gộp Chính: <b style="color:#38bdf8;">${{fmt(m.main_profit)}}</b><br>Lãi gộp Ngoài: <b style="color:#f472b6;">${{fmt(m.off_profit)}}</b><br>Tổng Lãi gộp: <b style="color:#4ade80;">${{fmt(m.total_profit)}}</b> (${{m.margin.toFixed(1)}}%)`;
    }});
    g.addEventListener('mouseleave', () => tip.style.display = 'none');
  }});
}}

function renderMixChart(s, op) {{
  const svg = document.getElementById('mix-svg');
  const bars = [
    {{ lbl: 'DT Sổ Chính', val: s.main_rev, col: '#38bdf8' }},
    {{ lbl: 'Lãi Sổ Chính', val: s.main_profit, col: '#22c55e' }},
    {{ lbl: 'OPEX Ngày 05', val: op.mainOp, col: '#f59e0b' }},
    {{ lbl: 'DT Ngoài Sổ', val: s.off_rev, col: '#f472b6' }},
    {{ lbl: 'Lãi Ngoài Sổ', val: s.off_profit, col: '#4ade80' }},
    {{ lbl: 'Ăn ca (9tr)', val: op.offOp, col: '#ef4444' }},
  ];
  const maxV = Math.max(...bars.map(b => b.val), 10000000);
  let html = '';
  bars.forEach((b, i) => {{
    const y = 16 + i * 39;
    const w = Math.max(4, (b.val / maxV) * 210);
    html += `<text x="6" y="${{y+15}}" fill="#cbd5e1" font-size="11" font-weight="600">${{b.lbl}}</text>`;
    html += `<rect x="108" y="${{y+3}}" width="210" height="16" rx="4" fill="#1e293b"/>`;
    html += `<rect x="108" y="${{y+3}}" width="${{w}}" height="16" rx="4" fill="${{b.col}}"/>`;
    html += `<text x="374" y="${{y+15}}" fill="${{b.col}}" font-size="11" font-weight="700" text-anchor="end">${{Math.round(b.val/1e6)}}tr</text>`;
  }});
  svg.innerHTML = html;
}}

function computeBalancesForPeriod(ym) {{
  const entries = [...(liveBalanceEntries || [])].sort((a, b) =>
    (a.date || '').localeCompare(b.date || '') ||
    (a.created_at || '').localeCompare(b.created_at || '') ||
    (a.id || '').localeCompare(b.id || '')
  );
  const walletSet = new Set(R.wallets || [
    'BIDV Cá nhân (8836142054)',
    'VCB Công ty (1068582577)',
    'Quỹ Tiền mặt VP 21 Phan Vinh'
  ]);
  entries.forEach(e => {{ if (e.wallet) walletSet.add(e.wallet); }});
  const wallets = Array.from(walletSet);

  const perWallet = wallets.map(w => {{
    const wEntries = entries.filter(e => e.wallet === w);
    let opening = null, openingNote = '', closing = null, closingEntry = null;
    if (ym === 'ALL') {{
      if (wEntries.length) {{
        opening = wEntries[0].balance;
        openingNote = 'Đầu tiên ' + wEntries[0].date;
        closingEntry = wEntries[wEntries.length - 1];
        closing = closingEntry.balance;
      }}
    }} else {{
      const before = wEntries.filter(e => (e.ym || '') < ym);
      const inMonth = wEntries.filter(e => (e.ym || '') === ym);
      if (before.length) {{
        opening = before[before.length - 1].balance;
        openingNote = 'Kết chuyển ' + before[before.length - 1].date;
      }} else if (inMonth.length) {{
        opening = inMonth[0].balance;
        openingNote = 'Đầu tiên ' + inMonth[0].date;
      }}
      if (inMonth.length) {{
        closingEntry = inMonth[inMonth.length - 1];
        closing = closingEntry.balance;
      }} else if (before.length) {{
        closingEntry = before[before.length - 1];
        closing = closingEntry.balance;
      }}
    }}
    const delta = (opening !== null && closing !== null) ? (closing - opening) : null;
    return {{ wallet: w, opening, openingNote, closing, delta, closingEntry }};
  }});

  const hasAny = perWallet.some(x => x.closing !== null);
  const totOpening = perWallet.reduce((acc, x) => acc + (x.opening !== null ? x.opening : 0), 0);
  const totClosing = perWallet.reduce((acc, x) => acc + (x.closing !== null ? x.closing : 0), 0);
  const totDelta = totClosing - totOpening;
  return {{ wallets, perWallet, hasAny, totOpening, totClosing, totDelta, entries }};
}}

function renderBalancesAndDailyPnL(s, bookProfit, bookNet) {{
  const ym = s.ym;
  const bal = computeBalancesForPeriod(ym);
  const ymLbl = ym === 'ALL' ? 'Tất cả các tháng' : ('Tháng ' + ym);
  const balYmEl = document.getElementById('bal-ym-lbl');
  if (balYmEl) balYmEl.textContent = ymLbl;

  const balKpi = document.getElementById('bal-kpi-grid');
  if (balKpi) {{
    if (!bal.hasAny) {{
      balKpi.innerHTML = `
        <div class="kpi blue"><div class="lbl">Số dư đầu kỳ (${{ymLbl}})</div><div class="val">—</div><div class="hint">Chưa có dữ liệu số dư</div></div>
        <div class="kpi"><div class="lbl">Số dư cuối kỳ (Hiện tại)</div><div class="val">—</div><div class="hint">Nhân viên nhập tại Cổng Thu-Chi</div></div>
        <div class="kpi amber"><div class="lbl">Biến động thực tế số dư</div><div class="val">—</div><div class="hint">Tự tính: Cuối kỳ − Đầu kỳ</div></div>
        <div class="kpi green"><div class="lbl">Lãi gộp sổ sách (${{ymLbl}})</div><div class="val">${{fmt(bookProfit)}}</div><div class="hint">Lãi ròng sau thuế: ${{fmt(bookNet)}}</div></div>
      `;
    }} else {{
      const pct = bal.totOpening > 0 ? (bal.totDelta / bal.totOpening * 100) : 0;
      const diffVsBook = bal.totDelta - bookProfit;
      balKpi.innerHTML = `
        <div class="kpi blue"><div class="lbl">Số dư đầu kỳ (${{ymLbl}})</div><div class="val">${{fmt(bal.totOpening)}}</div><div class="hint">Tổng 3 tài khoản / quỹ</div></div>
        <div class="kpi"><div class="lbl">Số dư cuối kỳ (Hiện tại)</div><div class="val" style="color:#7dd3fc;">${{fmt(bal.totClosing)}}</div><div class="hint">Cập nhật thực tế từ Cổng Thu-Chi</div></div>
        <div class="kpi ${{bal.totDelta>=0?'green':'red'}}"><div class="lbl">Biến động thực tế số dư</div><div class="val">${{fmtSigned(bal.totDelta)}}</div><div class="hint">${{bal.totOpening > 0 ? ((pct>=0?'+':'') + pct.toFixed(1) + '% so với đầu kỳ') : 'Cuối kỳ − Đầu kỳ'}}</div></div>
        <div class="kpi amber"><div class="lbl">Đối chiếu vs Lãi gộp sổ sách</div><div class="val">${{fmtSigned(diffVsBook)}}</div><div class="hint">Lãi gộp: ${{fmt(bookProfit)}} · Lãi ròng: ${{fmt(bookNet)}}</div></div>
      `;
    }}
  }}

  const tbBal = document.getElementById('tbl-balances');
  if (tbBal) {{
    const rowsHtml = bal.perWallet.map(x => `
      <tr>
        <td><strong>${{x.wallet}}</strong></td>
        <td class="num">${{x.opening !== null ? fmt(x.opening) : '<span style="color:#64748b;">Chưa nhập</span>'}}${{x.openingNote ? '<div style="font-size:10.5px;color:#64748b;font-weight:400;">'+x.openingNote+'</div>' : ''}}</td>
        <td class="num" style="color:#7dd3fc;">${{x.closing !== null ? fmt(x.closing) : '<span style="color:#64748b;">Chưa nhập</span>'}}</td>
        <td class="num" style="color:${{x.delta===null?'#64748b':(x.delta>=0?'#4ade80':'#f87171')}};">${{x.delta !== null ? fmtSigned(x.delta) : '—'}}</td>
        <td style="font-size:12px;color:#94a3b8;">${{x.closingEntry ? (x.closingEntry.date + (x.closingEntry.staff ? ' · ' + x.closingEntry.staff : '')) : 'Chưa có cập nhật'}}</td>
      </tr>
    `).join('');
    const totalRow = bal.hasAny ? `
      <tr style="background:rgba(56,189,248,0.12);font-weight:800;">
        <td>TỔNG CỘNG TẤT CẢ TÀI KHOẢN / QUỸ</td>
        <td class="num">${{fmt(bal.totOpening)}}</td>
        <td class="num" style="color:#38bdf8;">${{fmt(bal.totClosing)}}</td>
        <td class="num" style="color:${{bal.totDelta>=0?'#4ade80':'#f87171'}};">${{fmtSigned(bal.totDelta)}}</td>
        <td style="font-size:11.5px;color:#cbd5e1;">${{ymLbl}}</td>
      </tr>` : '';
    tbBal.innerHTML = rowsHtml + totalRow;
  }}

  const mobBal = document.getElementById('mob-balances');
  if (mobBal) {{
    mobBal.innerHTML = bal.perWallet.map(x => `
      <div class="m-card">
        <div class="m-card-head">
          <strong style="font-size:13px;color:#fff;">${{x.wallet}}</strong>
          <span class="badge ${{x.delta===null?'b-main':(x.delta>=0?'b-main':'b-off')}}">${{x.delta!==null?fmtSigned(x.delta):'Chưa nhập'}}</span>
        </div>
        <div class="m-row"><span>Đầu kỳ:</span><strong>${{x.opening!==null?fmt(x.opening):'—'}}</strong></div>
        <div class="m-row"><span>Cuối kỳ:</span><strong style="color:#7dd3fc;">${{x.closing!==null?fmt(x.closing):'—'}}</strong></div>
        <div class="m-row"><span>Cập nhật:</span><span>${{x.closingEntry?(x.closingEntry.date + (x.closingEntry.staff?' · '+x.closingEntry.staff:'')):'Chưa có'}}</span></div>
      </div>
    `).join('');
  }}

  // Daily Real-Time PnL & Balance for selected month (if ALL, use latest available month)
  let targetYm = ym;
  if (targetYm === 'ALL') {{
    const allYms = Object.keys(R.daily_by_month || {{}}).concat(bal.entries.map(e => e.ym).filter(Boolean)).sort();
    targetYm = allYms.length ? allYms[allYms.length - 1] : (R.default_ym || '');
  }}
  const dailyYmEl = document.getElementById('daily-ym-lbl');
  if (dailyYmEl) dailyYmEl.textContent = targetYm ? ('Tháng ' + targetYm) : 'Chưa có tháng';
  const dailySubEl = document.getElementById('daily-sub-lbl');
  if (dailySubEl) {{
    dailySubEl.textContent = ym === 'ALL'
      ? ('Đang hiển thị ngày của tháng gần nhất (' + targetYm + ') · Chọn từng tháng ở góc trên để xem')
      : ('Cập nhật theo ngày thời gian thực cho tháng ' + targetYm);
  }}

  const orderDays = (R.daily_by_month && R.daily_by_month[targetYm]) ? R.daily_by_month[targetYm] : [];
  const orderByDate = {{}};
  orderDays.forEach(d => {{ orderByDate[d.date] = d; }});

  const balMonthEntries = bal.entries.filter(e => (e.ym || '') === targetYm);
  const dateSet = new Set(orderDays.map(d => d.date));
  balMonthEntries.forEach(e => {{ if (e.date) dateSet.add(e.date); }});
  const sortedDates = Array.from(dateSet).sort();

  // Track running latest balance per wallet from before targetYm into each day of targetYm
  const runningWalletBal = {{}};
  bal.entries.filter(e => (e.ym || '') < targetYm).forEach(e => {{
    runningWalletBal[e.wallet] = e.balance;
  }});
  let prevTotalBal = Object.keys(runningWalletBal).length
    ? Object.values(runningWalletBal).reduce((a, b) => a + b, 0)
    : null;

  let cumPnl = 0;
  const dailySeries = sortedDates.map(dt => {{
    const od = orderByDate[dt] || {{ main_cnt:0, main_rev:0, main_cost:0, main_profit:0, off_cnt:0, off_rev:0, off_cost:0, off_profit:0, total_cnt:0, total_rev:0, total_cost:0, total_profit:0 }};
    let rev, cost, prof, cntLabel;
    if (activeTab === 'main') {{
      rev = od.main_rev; cost = od.main_cost; prof = od.main_profit; cntLabel = `${{od.main_cnt}} chính`;
    }} else if (activeTab === 'off') {{
      rev = od.off_rev; cost = od.off_cost; prof = od.off_profit; cntLabel = `${{od.off_cnt}} ngoài`;
    }} else {{
      rev = od.total_rev; cost = od.total_cost; prof = od.total_profit; cntLabel = `${{od.main_cnt}} / ${{od.off_cnt}}`;
    }}
    cumPnl += prof;

    const dayBals = balMonthEntries.filter(e => e.date === dt);
    const hasBalUpdate = dayBals.length > 0;
    dayBals.forEach(e => {{ runningWalletBal[e.wallet] = e.balance; }});
    const endBal = Object.keys(runningWalletBal).length
      ? Object.values(runningWalletBal).reduce((a, b) => a + b, 0)
      : null;
    const balDelta = (hasBalUpdate && endBal !== null && prevTotalBal !== null) ? (endBal - prevTotalBal) : null;
    if (endBal !== null) prevTotalBal = endBal;

    return {{ date: dt, cntLabel, total_cnt: od.total_cnt, rev, cost, prof, cumPnl, endBal, balDelta, hasBalUpdate }};
  }});

  renderDailyChart(dailySeries);

  const tbDaily = document.getElementById('tbl-daily-pnl');
  if (tbDaily) {{
    if (!dailySeries.length) {{
      tbDaily.innerHTML = '<tr><td colspan="8" style="text-align:center;color:#64748b;">Chưa có dữ liệu đơn hàng hoặc số dư trong tháng này.</td></tr>';
    }} else {{
      const sumRev = dailySeries.reduce((a, x) => a + x.rev, 0);
      const sumCost = dailySeries.reduce((a, x) => a + x.cost, 0);
      const sumProf = dailySeries.reduce((a, x) => a + x.prof, 0);
      const sumRow = `
        <tr style="background:rgba(34,197,94,0.12);font-weight:800;">
          <td>TỔNG THÁNG ${{targetYm}} (${{dailySeries.length}} ngày)</td>
          <td class="num">${{dailySeries.reduce((a, x) => a + x.total_cnt, 0)}} đơn</td>
          <td class="num">${{fmt(sumRev)}}</td>
          <td class="num">${{fmt(sumCost)}}</td>
          <td class="num" style="color:${{sumProf>=0?'#4ade80':'#f87171'}};">${{fmt(sumProf)}}</td>
          <td class="num" style="color:#fbbf24;">${{fmt(sumProf)}}</td>
          <td class="num" style="color:#38bdf8;">${{bal.hasAny ? fmt(bal.totClosing) : '—'}}</td>
          <td class="num" style="color:${{bal.totDelta>=0?'#4ade80':'#f87171'}};">${{bal.hasAny ? fmtSigned(bal.totDelta) : '—'}}</td>
        </tr>`;
      const rowsHtml = [...dailySeries].reverse().map(d => `
        <tr>
          <td><strong>${{d.date.split('-').reverse().join('/')}}</strong>${{d.hasBalUpdate ? ' <span class="badge b-main" style="font-size:10px;padding:1px 6px;">Có chốt SD</span>' : ''}}</td>
          <td class="num">${{d.cntLabel}}</td>
          <td class="num">${{fmt(d.rev)}}</td>
          <td class="num">${{fmt(d.cost)}}</td>
          <td class="num" style="color:${{d.prof>=0?'#4ade80':'#f87171'}};">${{fmt(d.prof)}}</td>
          <td class="num" style="color:#fbbf24;">${{fmt(d.cumPnl)}}</td>
          <td class="num" style="color:#7dd3fc;">${{d.endBal !== null ? fmt(d.endBal) : '—'}}</td>
          <td class="num" style="color:${{d.balDelta===null?'#64748b':(d.balDelta>=0?'#4ade80':'#f87171')}};">${{d.balDelta !== null ? fmtSigned(d.balDelta) : '—'}}</td>
        </tr>
      `).join('');
      tbDaily.innerHTML = sumRow + rowsHtml;
    }}
  }}

  const mobDaily = document.getElementById('mob-daily-pnl');
  if (mobDaily) {{
    mobDaily.innerHTML = [...dailySeries].reverse().map(d => `
      <div class="m-card">
        <div class="m-card-head">
          <strong style="color:#fff;font-size:13px;">${{d.date.split('-').reverse().join('/')}}</strong>
          <span class="badge ${{d.prof>=0?'b-main':'b-off'}}">PnL: ${{fmt(d.prof)}}</span>
        </div>
        <div class="m-row"><span>Doanh thu / Giá vốn:</span><span>${{fmt(d.rev)}} / ${{fmt(d.cost)}}</span></div>
        <div class="m-row"><span>Lũy kế PnL tháng:</span><strong style="color:#fbbf24;">${{fmt(d.cumPnl)}}</strong></div>
        <div class="m-row"><span>Số dư cuối ngày:</span><strong style="color:#7dd3fc;">${{d.endBal!==null?fmt(d.endBal):'—'}}${{d.balDelta!==null?' ('+fmtSigned(d.balDelta)+')':''}}</strong></div>
      </div>
    `).join('');
  }}
}}

function renderDailyChart(series) {{
  const svg = document.getElementById('daily-pnl-svg');
  const tip = document.getElementById('chart-tooltip');
  if (!svg) return;
  if (!series || !series.length) {{
    svg.innerHTML = '<text x="480" y="120" fill="#64748b" font-size="13" text-anchor="middle">Chưa có dữ liệu PnL theo ngày trong tháng này</text>';
    return;
  }}
  const W = 960, H = 240, padL = 66, padR = 66, padT = 22, padB = 34;
  const plotW = W - padL - padR, plotH = H - padT - padB;

  const pnlVals = series.flatMap(d => [d.prof, d.cumPnl, 0]);
  const maxPnl = Math.max(...pnlVals, 5000000);
  const minPnl = Math.min(...pnlVals, 0);
  const pnlRange = Math.max(maxPnl - minPnl, 1);
  const yPnl = v => padT + plotH * (1 - (v - minPnl) / pnlRange);

  const balPts = series.filter(d => d.endBal !== null);
  const hasBal = balPts.length > 0;
  let minBal = 0, maxBal = 1;
  if (hasBal) {{
    minBal = Math.min(...balPts.map(d => d.endBal)) * 0.92;
    maxBal = Math.max(...balPts.map(d => d.endBal)) * 1.05;
    if (maxBal <= minBal) maxBal = minBal + 10000000;
  }}
  const yBal = v => padT + plotH * (1 - (v - minBal) / Math.max(maxBal - minBal, 1));

  let html = '';
  for (let k = 0; k <= 4; k++) {{
    const gv = minPnl + (pnlRange * k / 4);
    const gy = yPnl(gv);
    html += `<line x1="${{padL}}" y1="${{gy}}" x2="${{W-padR}}" y2="${{gy}}" stroke="#1e293b" stroke-width="1"/>`;
    html += `<text x="${{padL-8}}" y="${{gy+4}}" fill="#64748b" font-size="10" text-anchor="end">${{Math.round(gv/1e6)}}tr</text>`;
    if (hasBal) {{
      const bv = minBal + ((maxBal - minBal) * k / 4);
      html += `<text x="${{W-padR+8}}" y="${{gy+4}}" fill="#38bdf8" font-size="10" text-anchor="start">${{Math.round(bv/1e6)}}tr</text>`;
    }}
  }}

  const yZero = yPnl(0);
  html += `<line x1="${{padL}}" y1="${{yZero}}" x2="${{W-padR}}" y2="${{yZero}}" stroke="#334155" stroke-width="1.2"/>`;

  const step = plotW / series.length;
  const barW = Math.min(26, Math.max(6, step * 0.52));

  // Bars for daily profit
  series.forEach((d, i) => {{
    const cx = padL + step * i + step / 2;
    const yVal = yPnl(d.prof);
    const top = Math.min(yVal, yZero);
    const bh = Math.max(2, Math.abs(yVal - yZero));
    const col = d.prof >= 0 ? '#22c55e' : '#ef4444';
    html += `<rect x="${{cx - barW/2}}" y="${{top}}" width="${{barW}}" height="${{bh}}" rx="2.5" fill="${{col}}" fill-opacity="0.82"/>`;
    if (series.length <= 16 || i % 2 === 0 || i === series.length - 1) {{
      html += `<text x="${{cx}}" y="${{H-12}}" fill="#94a3b8" font-size="10" text-anchor="middle">${{d.date.slice(8)}}/${{d.date.slice(5,7)}}</text>`;
    }}
  }});

  // Cumulative PnL polyline
  const cumPath = series.map((d, i) => `${{(padL + step * i + step / 2).toFixed(1)}},${{yPnl(d.cumPnl).toFixed(1)}}`).join(' ');
  html += `<polyline points="${{cumPath}}" fill="none" stroke="#f59e0b" stroke-width="2" stroke-dasharray="5 3"/>`;

  // Real Balance polyline
  if (hasBal) {{
    const balPath = series.map((d, i) => d.endBal !== null ? `${{(padL + step * i + step / 2).toFixed(1)}},${{yBal(d.endBal).toFixed(1)}}` : null).filter(Boolean).join(' ');
    if (balPath) {{
      html += `<polyline points="${{balPath}}" fill="none" stroke="#38bdf8" stroke-width="2.4"/>`;
    }}
    series.forEach((d, i) => {{
      if (d.endBal !== null && d.hasBalUpdate) {{
        const cx = padL + step * i + step / 2;
        html += `<circle cx="${{cx}}" cy="${{yBal(d.endBal)}}" r="4" fill="#38bdf8" stroke="#070b14" stroke-width="1.5"/>`;
      }}
    }});
  }}

  // Invisible hit areas for tooltip
  series.forEach((d, i) => {{
    const x0 = padL + step * i;
    html += `<rect class="daily-hit" data-idx="${{i}}" x="${{x0}}" y="${{padT}}" width="${{step}}" height="${{plotH}}" fill="transparent" style="cursor:pointer;"/>`;
  }});

  svg.innerHTML = html;
  svg.querySelectorAll('.daily-hit').forEach(el => {{
    const d = series[parseInt(el.dataset.idx)];
    el.addEventListener('mousemove', e => {{
      tip.style.display = 'block';
      tip.style.left = (e.clientX + 14) + 'px';
      tip.style.top = (e.clientY - 10) + 'px';
      tip.innerHTML = `<strong style="color:#38bdf8;">Ngày ${{d.date.split('-').reverse().join('/')}}</strong> (${{d.cntLabel}})<br>` +
        `Doanh thu: <b>${{fmt(d.rev)}}</b> · Giá vốn: <b>${{fmt(d.cost)}}</b><br>` +
        `Lãi gộp ngày: <b style="color:${{d.prof>=0?'#4ade80':'#f87171'}};">${{fmt(d.prof)}}</b><br>` +
        `Lũy kế PnL tháng: <b style="color:#fbbf24;">${{fmt(d.cumPnl)}}</b>` +
        (d.endBal !== null ? `<br>Số dư thực tế: <b style="color:#7dd3fc;">${{fmt(d.endBal)}}</b>` + (d.balDelta !== null ? ` (${{fmtSigned(d.balDelta)}})` : '') : '');
    }});
    el.addEventListener('mouseleave', () => tip.style.display = 'none');
  }});
}}

function renderAll() {{
  const s = getSlice();
  const op = getOpex();
  const mainPreTax = s.main_profit - op.mainOp;
  const offNet = s.off_profit - op.offOp; // Sổ ngoài: không đóng thuế

  // Tính Thuế Sổ Chính (8% VAT sẽ đóng quý tiếp theo + Thuế TNDN 15%/17% kỳ tiếp theo)
  // Tự động khấu trừ VAT 8% từ hóa đơn xe Bus/Taxi (Mộc Bài 1.290k · Lào 1.250k) + VAT đầu vào khác
  const ytdRev = R.main_ytd_rev || 0;
  const citRate = ytdRev <= 3000000000 ? 0.15 : (ytdRev <= 50000000000 ? 0.17 : 0.20);
  const thuho = s.main_thuho || 0;
  const busInv = s.main_bus_inv || 0;
  const busVatIn = s.main_bus_vat_in || 0;
  const vatBaseIncl = Math.max(0, (s.main_rev || 0) - thuho);
  const vatOut = vatBaseIncl - (vatBaseIncl / 1.08);
  const vatInManual = parseFloat(document.getElementById('tx-vat-in').value) || 0;
  const vatInTotal = busVatIn + vatInManual;
  const vatPay = Math.max(0, vatOut - vatInTotal);
  // Phí đẩy không có hóa đơn (chuyển qua CSH Lý Việt Hoàng) không được trừ thuế TNDN -> tự động cộng vào Thu nhập tính thuế TNDN!
  const pushNoInv = s.main_push_no_inv || 0;
  const citAdjManual = parseFloat(document.getElementById('tx-cit-adj').value) || 0;
  const citTaxableBase = Math.max(0, mainPreTax + pushNoInv + citAdjManual);
  const citPay = citTaxableBase * citRate;
  const totalMainTax = vatPay + citPay;

  // Lợi nhuận thực sau khi trích quỹ thuế Sổ chính; Sổ ngoài = 0 thuế
  const mainNet = mainPreTax - totalMainTax;
  const totNet = mainNet + offNet;

  // Color-coded Alert Radar (Green / Amber / Red)
  const rem3B = 3000000000 - ytdRev;
  const alTaxCls = ytdRev > 3000000000 ? 'al-bad' : (ytdRev >= 2700000000 ? 'al-warn' : 'al-ok');
  const alTaxVal = ytdRev > 3000000000 ? 'ĐÃ VƯỢT 3 TỶ — THUẾ TNDN 17%' : (ytdRev >= 2700000000 ? 'SẮP CHẠM 3 TỶ (Còn ' + fmt(rem3B) + ')' : 'AN TOÀN TRONG BẬC 15%');
  const totalDebtAll = (R.all_receivables || []).reduce((acc, r) => acc + (r.rev || 0), 0);
  const alDebtCls = totalDebtAll > 30000000 ? 'al-bad' : (totalDebtAll > 10000000 ? 'al-warn' : 'al-ok');
  const alMainCls = mainNet >= op.mainOp * 0.25 ? 'al-ok' : (mainNet >= 0 ? 'al-warn' : 'al-bad');
  const alOffCls = offNet >= 0 ? 'al-ok' : 'al-bad';

  document.getElementById('alert-radar').innerHTML = `
    <div class="al-card ${{alTaxCls}}"><div class="al-dot"></div><div><div class="al-title">Quỹ Thuế Sổ Chính (Đóng Quý/Kỳ Tới)</div><div class="al-val">${{fmt(totalMainTax)}} (VAT 8%: ${{fmt(vatPay)}} + TNDN: ${{fmt(citPay)}})</div><div class="al-sub">${{alTaxVal}} · DT năm: ${{fmt(ytdRev)}}</div></div></div>
    <div class="al-card ${{alDebtCls}}"><div class="al-dot"></div><div><div class="al-title">Cảnh báo Công nợ 2 Bảng</div><div class="al-val">${{fmt(totalDebtAll)}} (${{R.all_receivables.length}} đơn chờ thu)</div><div class="al-sub">Cần Khối 1 đối soát &amp; thu hồi trước ngày 05</div></div></div>
    <div class="al-card ${{alMainCls}}"><div class="al-dot"></div><div><div class="al-title">Lợi nhuận ròng Sổ Chính (Sau thuế)</div><div class="al-val">${{mainNet >= 0 ? 'DƯ ' + fmt(mainNet) : 'THIẾU ' + fmt(Math.abs(mainNet))}}</div><div class="al-sub">Sau trừ OPEX ${{fmt(op.mainOp)}} &amp; Thuế ${{fmt(totalMainTax)}}</div></div></div>
    <div class="al-card ${{alOffCls}}"><div class="al-dot"></div><div><div class="al-title">Sổ Ngoài (Không đóng thuế · Ăn ca 9tr)</div><div class="al-val">${{offNet >= 0 ? 'AN TOÀN — DƯ ' + fmt(offNet) : 'THIẾU ' + fmt(Math.abs(offNet))}}</div><div class="al-sub">Lãi gộp ${{fmt(s.off_profit)}} − Ăn ca ${{fmt(op.offOp)}} · Khớp <code>Xác nhận THU</code>: <b>${{s.off_thu_proof_cnt||0}}</b> · <code>Xác nhận TT EV</code>: <b>${{s.off_ev_pay_proof_cnt||0}}</b></div></div></div>
  `;

  const syncMap = R.lark_sync_status || {{}};
  const syncHtml = Object.entries(syncMap).map(([k, ok]) =>
    `<span style="padding:3px 9px;border-radius:999px;font-weight:700;background:${{ok?'rgba(34,197,94,0.16)':'rgba(245,158,11,0.14)'}};color:${{ok?'#4ade80':'#fbbf24'}};border:1px solid ${{ok?'rgba(34,197,94,0.35)':'rgba(245,158,11,0.35)'}};">${{ok?'✅':'⏳'}} ${{k}}</span>`
  ).join('');
  const syncBar = document.getElementById('lark-sync-bar');
  if (syncBar) syncBar.innerHTML = '<strong style="color:#94a3b8;margin-right:4px;">LARK BASE CSDL:</strong>' + syncHtml;

  renderCandlestickChart(op.totalOp);
  renderMixChart(s, op);

  // Render Account Balances & Daily Real-Time PnL
  const profForBal = activeTab === 'main' ? s.main_profit : (activeTab === 'off' ? s.off_profit : s.total_profit);
  const netForBal = activeTab === 'main' ? mainNet : (activeTab === 'off' ? offNet : totNet);
  renderBalancesAndDailyPnL(s, profForBal, netForBal);

  // Health strip
  const d = R.today_day;
  const to25 = d <= 25 ? (25 - d) : (30 - d + 25);
  const to05 = d <= 5 ? (5 - d) : (30 - d + 5);
  const mainCover = op.mainOp > 0 ? (s.main_profit / op.mainOp * 100) : 999;
  const offCover = op.offOp > 0 ? (s.off_profit / op.offOp * 100) : 999;
  const hClass = (mainNet >= 0 && offNet >= 0) ? 'hb-ok' : (totNet >= 0 ? 'hb-warn' : 'hb-bad');
  const hText = (mainNet >= 0 && offNet >= 0) ? 'KHỎE MẠNH' : (totNet >= 0 ? 'CẦN THEO DÕI' : 'CẢNH BÁO ÂM');

  document.getElementById('health-strip').innerHTML = `
    <div class="h-card">
      <div><div style="font-size:11.5px;color:#64748b;font-weight:700;">CHỈ SỐ SỨC KHỎE (${{s.ym}})</div><div style="font-size:15px;font-weight:800;margin-top:2px;">Phủ chi phí Sổ chính: ${{mainCover > 500 ? '100%+' : mainCover.toFixed(0)+'%'}} · Ăn ca: ${{offCover.toFixed(0)}}%</div></div>
      <span class="h-badge ${{hClass}}">${{hText}}</span>
    </div>
    <div class="h-card">
      <div><div style="font-size:11.5px;color:#64748b;font-weight:700;">CHU KỲ DÒNG TIỀN (HÔM NAY: ${{R.today_str}})</div><div style="font-size:14px;font-weight:800;margin-top:2px;">Chốt lương ngày 25 (còn ~${{to25}} ngày) · Chi lương &amp; VP ngày 05 (còn ~${{to05}} ngày)</div></div>
      <span class="h-badge hb-ok">25 / 05</span>
    </div>
  `;

  // KPI cards based on activeTab
  let rev, cost, prof, unpaid, cnt, opUse, netUse, taxUse;
  if (activeTab === 'main') {{
    rev = s.main_rev; cost = s.main_cost; prof = s.main_profit; unpaid = s.main_unpaid_rev; cnt = s.main_cnt; opUse = op.mainOp; taxUse = totalMainTax; netUse = mainNet;
  }} else if (activeTab === 'off') {{
    rev = s.off_rev; cost = s.off_cost; prof = s.off_profit; unpaid = s.off_unpaid_rev; cnt = s.off_cnt; opUse = op.offOp; taxUse = 0; netUse = offNet;
  }} else {{
    rev = s.total_rev; cost = s.total_cost; prof = s.total_profit; unpaid = s.total_unpaid_rev; cnt = s.total_cnt; opUse = op.totalOp; taxUse = totalMainTax; netUse = totNet;
  }}
  const margin = rev ? (prof / rev * 100) : 0;

  document.getElementById('kpi-grid').innerHTML = `
    <div class="kpi blue"><div class="lbl">Doanh thu (${{s.ym}})</div><div class="val">${{fmt(rev)}}</div><div class="hint">${{Math.round(cnt)}} đơn hàng</div></div>
    <div class="kpi"><div class="lbl">Giá vốn trực tiếp (COGS)</div><div class="val">${{fmt(cost)}}</div><div class="hint">${{(rev?cost/rev*100:0).toFixed(1)}}% doanh thu</div></div>
    <div class="kpi green"><div class="lbl">Lợi nhuận gộp</div><div class="val">${{fmt(prof)}}</div><div class="hint">Biên LN gộp: ${{margin.toFixed(1)}}%</div></div>
    <div class="kpi ${{netUse>=0?'green':'red'}}"><div class="lbl">Lợi nhuận ròng (Sau thuế)</div><div class="val">${{fmt(netUse)}}</div><div class="hint">Sau OPEX ${{fmt(opUse)}} ${{taxUse > 0 ? '& Thuế ' + fmt(taxUse) : '(Không đóng thuế)'}}</div></div>
    <div class="kpi amber"><div class="lbl">${{activeTab === 'off' ? 'Công nợ chờ thu' : 'Thuế đóng kỳ tới (Sổ chính)'}}</div><div class="val">${{activeTab === 'off' ? fmt(unpaid) : fmt(taxUse)}}</div><div class="hint">${{activeTab === 'off' ? 'Sổ ngoài: 0 đ thuế' : 'VAT 8%: ' + fmt(vatPay) + ' · TNDN: ' + fmt(citPay)}}</div></div>
  `;

  document.getElementById('net-grid').innerHTML = `
    <div class="net-pill ${{mainNet<0?'warn':''}}">
      <strong>📘 Sổ Chính (Sau trích Thuế kỳ tới):</strong><br>
      Trước thuế ${{fmt(mainPreTax)}} − Thuế (${{fmt(totalMainTax)}}) = <strong style="font-size:15px;">${{fmt(mainNet)}}</strong><br>
      <span style="font-size:11.5px;color:#fbbf24;">+ Quỹ thuế cần để riêng đóng kỳ tới: <b>${{fmt(totalMainTax)}}</b> (VAT 8%: ${{fmt(vatPay)}} + TNDN: ${{fmt(citPay)}})</span>
    </div>
    <div class="net-pill ${{offNet<0?'warn':''}}">
      <strong>📙 Sổ Ngoài (Không đóng thuế):</strong><br>
      Lãi gộp ${{fmt(s.off_profit)}} − Ăn ca NV (${{fmt(op.offOp)}}) = <strong style="font-size:15px;">${{fmt(offNet)}}</strong>
    </div>
    <div class="net-pill ${{totNet<0?'warn':''}}">
      <strong>🏢 Hợp Nhất Toàn Công Ty (Sau thuế):</strong><br>
      Net Profit: <strong style="font-size:15px;">${{fmt(totNet)}}</strong> · <strong>Thưởng Quý 2% Khối 1: ${{fmt(Math.max(0, totNet*R.bonus_rate))}}</strong>
    </div>
  `;

  // Live 2026 Tax & Invoice Audit box
  const warn3B = ytdRev > 3000000000 ? 'Đã vượt 3 tỷ (Bậc 17%)' : (ytdRev >= 2700000000 ? 'Sắp chạm 3 tỷ (còn ' + fmt(3000000000 - ytdRev) + ')' : 'An toàn bậc 15%');
  document.getElementById('tax-cit-badge').textContent = 'Thuế TNDN: ' + (citRate*100) + '% · ' + warn3B;
  document.getElementById('tax-grid').innerHTML = `
    <div class="net-pill"><strong>VAT 8% đóng quý tới (Trừ thu hộ ${{fmt(thuho)}}):</strong><br>VAT đầu ra ${{fmt(vatOut)}} − VAT đầu vào (${{fmt(vatInTotal)}}: Xe HĐ ${{fmt(busVatIn)}} + Khác ${{fmt(vatInManual)}}) = <strong>${{fmt(vatPay)}}</strong></div>
    <div class="net-pill"><strong>Hóa đơn Xe Bus/Taxi hợp lệ (8% VAT):</strong><br>Lào (${{s.main_bus_laos_cnt||0}} × 1,25tr) + Mộc Bài (${{s.main_bus_mocbai_cnt||0}} × 1,29tr) = <strong>${{fmt(busInv)}}</strong> (Khấu trừ VAT: ${{fmt(busVatIn)}})</div>
    <div class="net-pill"><strong>Thuế TNDN đóng kỳ tới (${{(citRate*100)}}% — Đã cộng phí đẩy không HĐ):</strong><br>TN tính thuế ${{fmt(citTaxableBase)}} (Lãi ${{fmt(mainPreTax)}} + Phí đẩy ${{fmt(pushNoInv)}}) → <strong>${{fmt(citPay)}}</strong></div>
    <div class="net-pill ${{(s.main_missing_paid_inv||0)>0?'warn':''}}"><strong>Kiểm toán chứng từ Lark (Paid Invoice &amp; EV):</strong><br>Có Bill EV (<code>Paid Invoice</code>): <b>${{s.main_paid_inv_cnt||0}}</b> · Sản phẩm <code>EV</code>: <b>${{s.main_ev_doc_cnt||0}}</b> (2 file VN+Cam: <b>${{s.main_ev_dual_cnt||0}}</b>) · Thiếu Bill: <b style="color:#f87171;">${{s.main_missing_paid_inv||0}} đơn</b></div>
    <div class="net-pill"><strong>Tổng Quỹ Thuế cần trích kỳ tới (Sổ chính):</strong><br><strong style="font-size:15px;color:#fbbf24;">${{fmt(totalMainTax)}}</strong> · Lợi nhuận sau thuế Sổ chính: <strong>${{fmt(mainNet)}}</strong></div>
  `;

  document.getElementById('tbl-months').innerHTML = [...R.months].reverse().map(m => `
    <tr>
      <td><strong>${{m.ym}}</strong></td>
      <td class="num">${{m.main_cnt}}</td><td class="num">${{fmt(m.main_rev)}}</td><td class="num" style="color:#38bdf8">${{fmt(m.main_profit)}}</td>
      <td class="num">${{m.off_cnt}}</td><td class="num">${{fmt(m.off_rev)}}</td><td class="num" style="color:#f472b6">${{fmt(m.off_profit)}}</td>
      <td class="num"><strong>${{fmt(m.total_rev)}}</strong></td><td class="num" style="color:#4ade80"><strong>${{fmt(m.total_profit)}}</strong></td><td class="num">${{m.margin.toFixed(1)}}%</td>
    </tr>
  `).join('');

  const debts = R.all_receivables.filter(r => activeTab === 'all' || (activeTab === 'main' && r.source_key === 'main') || (activeTab === 'off' && r.source_key === 'offbook'));
  document.getElementById('debt-cnt').textContent = debts.length;
  const navDebt = document.getElementById('nav-debt-cnt');
  if (navDebt) navDebt.textContent = debts.length;
  document.getElementById('tbl-debts').innerHTML = debts.map(r => `
    <tr>
      <td><span class="badge ${{r.source_key==='main'?'b-main':'b-off'}}">${{r.source}}</span></td>
      <td>${{r.date || '-'}}</td><td><strong>${{r.name || '(Chưa rõ)'}}</strong></td><td>${{r.service}}</td><td>${{r.channel}}</td>
      <td class="num" style="color:#fbbf24">${{fmt(r.rev)}}</td><td class="num">${{fmt(r.profit)}}</td><td>${{r.note}}</td>
    </tr>
  `).join('');
  const mobDebts = document.getElementById('mob-debts');
  if (mobDebts) {{
    mobDebts.innerHTML = debts.map(r => `
      <div class="m-card">
        <div class="m-card-head">
          <strong style="color:#fff;font-size:13px;">${{r.name || '(Chưa rõ)'}}</strong>
          <span class="badge ${{r.source_key==='main'?'b-main':'b-off'}}">${{r.source_key==='main'?'Sổ chính':'Ngoài sổ'}}</span>
        </div>
        <div class="m-row"><span>Ngày / Dịch vụ:</span><span>${{r.date||'-'}} · ${{r.service}}</span></div>
        <div class="m-row"><span>Chờ thu:</span><strong style="color:#fbbf24;">${{fmt(r.rev)}}</strong></div>
        <div class="m-row"><span>Kênh / Ghi chú:</span><span>${{r.channel}} ${{r.note ? '· '+r.note : ''}}</span></div>
      </div>
    `).join('');
  }}
  renderQA();
}}

async function syncLarkNow() {{
  const btn = document.getElementById('btn-sync');
  if (location.protocol === 'file:') {{
    alert('Để bấm đồng bộ trực tiếp trên web, hãy chạy file chay_bao_cao_pnl.bat (mở tại http://127.0.0.1:8787).');
    return;
  }}
  btn.disabled = true; btn.textContent = '⏳ Đang kéo Lark...';
  try {{
    const res = await fetch('/api/sync', {{ method: 'POST' }});
    const data = await res.json();
    if (data.ok) {{
      R = data.report;
      liveBalanceEntries = (R.balance_entries || []).slice();
      initInputs();
      renderAll();
      loadLiveBalances();
      btn.textContent = '✅ Đã đồng bộ!';
      setTimeout(() => btn.textContent = '🔄 Đồng bộ Lark Ngay', 2000);
    }} else {{
      alert('Lỗi đồng bộ: ' + data.error);
      btn.textContent = '🔄 Đồng bộ Lark Ngay';
    }}
  }} catch (e) {{
    alert('Không kết nối được server nội bộ: ' + e);
    btn.textContent = '🔄 Đồng bộ Lark Ngay';
  }} finally {{ btn.disabled = false; }}
}}

async function saveOpex() {{
  const g = id => parseFloat(document.getElementById(id).value) || 0;
  const payload = {{
    main_book_monthly_opex: {{
      thue_van_phong: g('m-rent'), dien_nuoc: g('m-elec'),
      nuoc_uong: g('m-water'), hoa: g('m-flower'), van_phong_pham: g('m-stat'), chi_phi_khac: g('m-other')
    }},
    offbook_monthly_opex: {{ an_ca_nhan_vien: g('o-meal') }},
    payroll_staff: staffData,
    tax_inputs: {{ vat_input_credit: g('tx-vat-in'), cit_addback: g('tx-cit-adj') }}
  }};
  if (location.protocol === 'file:') {{
    alert('Đã cập nhật số trên màn hình. Để lưu cố định & tự động xuất lại file Excel, hãy mở qua chay_bao_cao_pnl.bat (http://127.0.0.1:8787).');
    return;
  }}
  const res = await fetch('/api/save-opex', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify(payload) }});
  const data = await res.json();
  if (data.ok) {{
    R = data.report;
    alert('✅ Đã lưu Bảng Lương + OPEX + Thuế và tự động xuất lại file Excel BCTC chuẩn 2026!');
  }} else {{
    alert('Lỗi: ' + data.error);
  }}
}}

function downloadExcel() {{
  if (location.protocol === 'file:') {{
    alert('File Excel nằm tại: C:\\\\Projects\\\\pnl-dashboard\\\\output\\\\Bao_Cao_Tai_Chinh_Noi_Bo_Chuan_2026.xlsx');
    return;
  }}
  window.location.href = '/api/download-excel';
}}

function copyDebts() {{
  const list = R.all_receivables;
  const lines = ['⚠️ DANH SÁCH CÔNG NỢ CHỜ THANH TOÁN (2 BẢNG LARK) — ' + R.generated_at, ''];
  list.forEach((r, i) => lines.push(`${{i+1}}. [${{r.source_key==='main'?'Sổ chính':'Ngoài sổ'}}] ${{r.date||'N/A'}} | ${{r.name||'N/A'}} | ${{r.service}} | ${{Math.round(r.rev).toLocaleString('vi-VN')}} đ`));
  navigator.clipboard.writeText(lines.join('\\n')).then(() => alert('Đã copy ' + list.length + ' đơn công nợ!'));
}}

async function loadAdminVouchers() {{
  if (location.protocol === 'file:') return;
  try {{
    const res = await fetch('/api/vouchers');
    const data = await res.json();
    const list = data.vouchers || [];
    const cntEl = document.getElementById('adm-v-cnt');
    if (cntEl) cntEl.textContent = list.length;
    const tb = document.getElementById('adm-v-list');
    if (!tb) return;
    tb.innerHTML = list.map(v => {{
      const s = v.lark_sync || '';
      const okCrm = s.includes('Đã gắn ảnh') || s.includes('Đã đẩy Lark') || s.includes('Đã đẩy số dư');
      const isSoDu = v.tx_type === 'SoDu';
      const hasBal = v.current_balance !== null && v.current_balance !== undefined;
      return `
      <tr>
        <td>${{v.date}}</td>
        <td><span class="badge ${{v.tx_type==='Thu'?'b-main':(isSoDu?'b-main':'b-off')}}">${{isSoDu ? 'Số dư' : v.tx_type}}</span></td>
        <td><strong>${{v.staff}}</strong></td>
        <td>${{v.category}} · <span style="color:#94a3b8;font-size:11.5px;">${{v.wallet}}</span>${{hasBal ? '<br><span style="font-size:11.5px;color:#7dd3fc;">🏦 Số dư sau GD: <b>'+fmt(v.current_balance)+'</b></span>' : ''}}${{v.note ? '<br><span style="font-size:11.5px;color:#cbd5e1;">'+v.note+'</span>' : ''}}</td>
        <td class="num" style="color:${{v.tx_type==='Thu'?'#4ade80':(isSoDu?'#38bdf8':'#f87171')}};">${{isSoDu && hasBal ? fmt(v.current_balance) : fmt(v.amount)}}</td>
        <td>${{(v.files||[]).map(f => `<a href="${{f.url}}" target="_blank" style="color:#38bdf8;font-weight:700;margin-right:6px;">📎 ${{f.name}}</a>`).join('') || '-'}}</td>
        <td>
          <span class="badge ${{okCrm?'b-main':'b-off'}}" title="${{s}}">${{okCrm ? '✅ Đã đẩy CRM' : '⚠️ Chưa đẩy CRM'}}</span>
          ${{!okCrm ? `<button class="btn" style="padding:3px 7px;font-size:10.5px;margin-left:4px;background:#0284c7;" onclick="retryAdminCrm('${{v.id}}')">🔄 Đẩy lại</button>` : ''}}
        </td>
      </tr>`;
    }}).join('') || '<tr><td colspan="7" style="color:#64748b;text-align:center;">Chưa có chứng từ nào từ Cổng Thu-Chi nhân viên.</td></tr>';
  }} catch (e) {{}}
}}

async function loadLiveBalances() {{
  if (location.protocol === 'file:') return;
  try {{
    const res = await fetch('/api/balances');
    const data = await res.json();
    if (data.ok && Array.isArray(data.entries)) {{
      liveBalanceEntries = data.entries;
      const sel = document.getElementById('ym-select');
      const prevSel = sel.value;
      const ymSet = new Set(R.months.map(m => m.ym).filter(y => y !== 'Chưa có ngày'));
      liveBalanceEntries.forEach(e => {{ if (e.ym && e.ym.length === 7) ymSet.add(e.ym); }});
      const yms = Array.from(ymSet).sort().reverse();
      sel.innerHTML = yms.map(y => `<option value="${{y}}">Tháng ${{y}}</option>`).join('') + `<option value="ALL">Tất cả các tháng (Lũy kế)</option>`;
      sel.value = (prevSel && (prevSel === 'ALL' || ymSet.has(prevSel))) ? prevSel : (R.default_ym || (yms[0] || 'ALL'));
      renderAll();
    }}
  }} catch (e) {{}}
}}

async function retryAdminCrm(id) {{
  await fetch('/api/vouchers/retry-sync', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body: JSON.stringify({{id}}) }});
  loadAdminVouchers();
}}

function renderQA() {{
  const qa = R.qa_audit || {{}};
  const findings = qa.findings || [];
  const curYm = document.getElementById('ym-select') ? document.getElementById('ym-select').value : 'ALL';
  const fStatus = document.getElementById('qa-filter-status') ? document.getElementById('qa-filter-status').value : 'ACTIONABLE';
  const fSource = document.getElementById('qa-filter-source') ? document.getElementById('qa-filter-source').value : 'ALL';

  const baseSum = (curYm !== 'ALL' && qa.summary_by_ym && qa.summary_by_ym[curYm]) ? qa.summary_by_ym[curYm] : (qa.summary_all || {{}});
  const ymFindings = findings.filter(f => curYm === 'ALL' || f.ym === curYm || f.ym === 'Chưa có ngày');
  const openHigh = ymFindings.filter(f => f.qa_status === 'OPEN' && f.severity === 'CAO').length;
  const openWarn = ymFindings.filter(f => f.qa_status === 'OPEN' && f.severity === 'CANH_BAO').length;
  const reqCnt = ymFindings.filter(f => f.qa_status === 'REQUESTED').length;
  const repCnt = ymFindings.filter(f => f.qa_status === 'STAFF_REPLIED').length;
  const errRecSet = new Set(
    ymFindings
      .filter(f => !['IGNORED_VALID', 'RESOLVED'].includes(f.qa_status) && (f.source_key === 'main' || f.source_key === 'offbook'))
      .map(f => `${{f.source_key}}:${{f.record_id}}`)
  );
  const totRec = baseSum.total_records || 0;
  const errRec = errRecSet.size;
  const accPct = totRec > 0 ? Math.max(0, ((totRec - errRec) / totRec * 100)).toFixed(1) : '100.0';
  const sum = {{
    total_records: totRec,
    error_records: errRec,
    accuracy_pct: parseFloat(accPct),
    open_high: openHigh,
    open_warn: openWarn,
    requested: reqCnt,
    staff_replied: repCnt,
  }};
  const actionableCnt = openHigh + openWarn + reqCnt + repCnt;
  const navQa = document.getElementById('nav-qa-cnt');
  if (navQa) navQa.textContent = actionableCnt;

  const bidv = qa.bidv_recon || {{ rows: [] }};
  const cfg = qa.config || {{}};
  const whEl = document.getElementById('bidv-webhook-url');
  if (whEl) whEl.textContent = cfg.bidv_webhook_url || '';

  const kpiEl = document.getElementById('qa-kpi-grid');
  if (kpiEl) {{
    const acc = sum.accuracy_pct !== undefined ? sum.accuracy_pct : 100;
    const accColor = acc >= 98 ? '#4ade80' : (acc >= 90 ? '#fbbf24' : '#f87171');
    kpiEl.innerHTML = `
      <div class="kpi"><div class="kpi-lbl">🎯 Điểm chính xác dữ liệu (${{curYm}})</div><div class="kpi-val" style="color:${{accColor}};">${{acc}}%</div><div class="kpi-sub">${{(sum.total_records||0) - (sum.error_records||0)}}/${{sum.total_records||0}} hồ sơ sạch lỗi</div></div>
      <div class="kpi"><div class="kpi-lbl">🔴 Lỗi mức độ Cao / Cảnh báo</div><div class="kpi-val" style="color:#f87171;">${{sum.open_high||0}} <span style="font-size:14px;color:#fbbf24;">/ ${{sum.open_warn||0}}</span></div><div class="kpi-sub">Phát hiện tự động từ 4 nhóm quy tắc</div></div>
      <div class="kpi"><div class="kpi-lbl">💬 Đang chờ NV / NV đã phản hồi</div><div class="kpi-val" style="color:#38bdf8;">${{sum.requested||0}} <span style="font-size:14px;color:#4ade80;">/ ${{sum.staff_replied||0}}</span></div><div class="kpi-sub">Telegram: ${{cfg.telegram_ready ? '✅ Sẵn sàng' : '⚠️ Chưa set Token'}} (${{cfg.telegram_handle||''}})</div></div>
      <div class="kpi"><div class="kpi-lbl">🏦 Sao kê BIDV (Khớp / Chưa khớp)</div><div class="kpi-val" style="color:#4ade80;">${{bidv.matched_cnt||0}} <span style="font-size:14px;color:#f87171;">/ ${{bidv.unmatched_cnt||0}}</span></div><div class="kpi-sub">Vào: ${{fmt(bidv.total_in||0)}} · Ra: ${{fmt(bidv.total_out||0)}}</div></div>
    `;
  }}

  const filtered = findings.filter(f => {{
    if (curYm !== 'ALL' && f.ym !== curYm && f.ym !== 'Chưa có ngày') return false;
    if (fSource !== 'ALL' && f.source_key !== fSource) return false;
    if (fStatus === 'ACTIONABLE') return ['OPEN','REQUESTED','STAFF_REPLIED'].includes(f.qa_status);
    if (fStatus !== 'ALL') return f.qa_status === fStatus;
    return true;
  }});

  const stMap = {{
    OPEN: '<span class="badge" style="background:rgba(239,68,68,0.2);color:#f87171;">🔴 Mới phát hiện</span>',
    REQUESTED: '<span class="badge" style="background:rgba(245,158,11,0.2);color:#fbbf24;">📩 Chờ NV tra tin nhắn</span>',
    STAFF_REPLIED: '<span class="badge" style="background:rgba(56,189,248,0.2);color:#38bdf8;">💬 NV đã phản hồi</span>',
    IGNORED_VALID: '<span class="badge" style="background:rgba(34,197,94,0.2);color:#4ade80;">✅ Bỏ qua (Đúng)</span>',
    RESOLVED: '<span class="badge" style="background:rgba(34,197,94,0.2);color:#4ade80;">✔️ Đã chốt Đạt</span>',
  }};

  window._qaMap = {{}};
  filtered.forEach(f => {{ window._qaMap[f.qa_key] = f; }});

  const tblQa = document.getElementById('tbl-qa');
  if (tblQa) {{
    tblQa.innerHTML = filtered.slice(0, 120).map(f => `
      <tr>
        <td>
          <span class="badge ${{f.source_key==='main'?'b-main':'b-off'}}">${{f.source}}</span>
          <div style="font-size:11px;color:#94a3b8;margin-top:3px;">${{f.date || 'Chưa có ngày'}}</div>
        </td>
        <td>
          <strong>${{f.name || '(Chưa rõ)'}}</strong>
          <div style="font-size:11.5px;color:#7dd3fc;">Kênh: ${{f.channel}} · ${{f.service}}</div>
        </td>
        <td>
          <div style="font-weight:700;color:${{f.severity==='CAO'?'#f87171':'#fbbf24'}};">${{f.severity==='CAO'?'🔴':'🟡'}} ${{f.rule_label}}</div>
          <div style="font-size:11.5px;color:#cbd5e1;margin-top:2px;">${{f.detail}}</div>
        </td>
        <td class="num">
          <div style="color:#4ade80;">Thu: ${{fmt(f.rev)}}</div>
          <div style="color:#94a3b8;font-size:11.5px;">Chi: ${{fmt(f.cost)}}</div>
        </td>
        <td>
          ${{stMap[f.qa_status] || f.qa_status}}
          ${{f.manager_note ? `<div style="font-size:11px;color:#fbbf24;margin-top:3px;">QL: ${{f.manager_note}}</div>` : ''}}
          ${{f.staff_reply ? `<div style="font-size:11px;color:#38bdf8;margin-top:3px;">NV (${{f.staff_name}}): [${{f.staff_result==='FIXED'?'Đã sửa':'Đúng - Ngoại lệ'}}] ${{f.staff_reply}}</div>` : ''}}
        </td>
        <td style="white-space:nowrap;">
          <button class="btn btn-blue" style="padding:4px 8px;font-size:11px;margin:2px;" onclick="qaAdminAction('${{f.qa_key}}','request_check')">📩 Yêu cầu NV</button>
          <button class="btn btn-green" style="padding:4px 8px;font-size:11px;margin:2px;" onclick="qaAdminAction('${{f.qa_key}}','ignore_valid')">✅ Đúng (Bỏ qua)</button>
          ${{f.qa_status==='STAFF_REPLIED' ? `<button class="btn" style="padding:4px 8px;font-size:11px;margin:2px;background:#16a34a;color:#fff;" onclick="qaAdminAction('${{f.qa_key}}','resolve')">✔️ Chốt Đạt</button>` : ''}}
        </td>
      </tr>
    `).join('') || '<tr><td colspan="6" style="text-align:center;color:#4ade80;padding:18px;">🎉 Không có lỗi nào trong bộ lọc này!</td></tr>';
  }}

  const mobQa = document.getElementById('mob-qa');
  if (mobQa) {{
    mobQa.innerHTML = filtered.slice(0, 60).map(f => `
      <div class="m-card">
        <div class="m-card-head">
          <strong style="color:#fff;font-size:13px;">${{f.name || '(Chưa rõ)'}}</strong>
          ${{stMap[f.qa_status] || ''}}
        </div>
        <div class="m-row"><span>${{f.source}} · ${{f.date||'Chưa ngày'}}</span><span style="color:#7dd3fc;">${{f.channel}}</span></div>
        <div style="font-size:12px;color:${{f.severity==='CAO'?'#f87171':'#fbbf24'}};font-weight:700;margin:4px 0;">${{f.rule_label}}</div>
        <div style="font-size:11.5px;color:#cbd5e1;margin-bottom:6px;">${{f.detail}}</div>
        ${{f.staff_reply ? `<div style="font-size:11.5px;color:#38bdf8;margin-bottom:6px;">NV (${{f.staff_name}}): ${{f.staff_reply}}</div>` : ''}}
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{f.qa_status==='STAFF_REPLIED' ? `<button class="btn" style="padding:5px 9px;font-size:11.5px;background:#16a34a;color:#fff;" onclick="qaAdminAction('${{f.qa_key}}','resolve')">✔️ QL Duyệt &amp; Chốt Đạt</button>` : ''}}
          <button class="btn btn-blue" style="padding:5px 9px;font-size:11.5px;" onclick="qaAdminAction('${{f.qa_key}}','request_check')">📩 Yêu cầu NV</button>
          <button class="btn btn-green" style="padding:5px 9px;font-size:11.5px;" onclick="qaAdminAction('${{f.qa_key}}','ignore_valid')">✅ Đúng (Bỏ qua)</button>
        </div>
      </div>
    `).join('');
  }}

  const bidvRows = (bidv.rows || []).filter(r => curYm === 'ALL' || r.ym === curYm);
  const bBadge = document.getElementById('bidv-recon-badge');
  if (bBadge) bBadge.textContent = `${{bidvRows.length}} giao dịch trong kỳ`;
  const tblBidv = document.getElementById('tbl-bidv');
  if (tblBidv) {{
    tblBidv.innerHTML = bidvRows.slice(0, 80).map(r => `
      <tr>
        <td style="white-space:nowrap;">${{r.tx_time || r.date}}</td>
        <td><span class="badge" style="background:${{r.direction==='VAO'?'rgba(34,197,94,0.2)':'rgba(239,68,68,0.2)'}};color:${{r.direction==='VAO'?'#4ade80':'#f87171'}};">${{r.direction==='VAO'?'+ Tiền vào':'- Tiền ra'}}</span></td>
        <td class="num" style="color:${{r.direction==='VAO'?'#4ade80':'#f87171'}};font-weight:700;">${{fmt(r.amount)}}</td>
        <td class="num">${{r.balance !== null && r.balance !== undefined ? fmt(r.balance) : '-'}}</td>
        <td style="font-size:11.5px;max-width:260px;">${{r.content}}</td>
        <td style="font-size:11.5px;color:${{r.matched?'#4ade80':'#fbbf24'}};">${{r.matched ? '✅ ' : '⚠️ '}}${{r.match_label}}</td>
      </tr>
    `).join('') || '<tr><td colspan="6" style="text-align:center;color:#64748b;padding:16px;">Chưa có dữ liệu sao kê BIDV. Kết nối MacroDroid hoặc bấm "Import Excel BIDV" ở trên.</td></tr>';
  }}
}}

async function qaAdminAction(qaKey, action) {{
  const item = (window._qaMap || {{}})[qaKey];
  if (!item) return;
  let note = '';
  if (action === 'request_check') {{
    note = prompt('Nhập yêu cầu kiểm tra cho nhân viên (sẽ gửi qua Telegram @easytripvisa_co_ltd):', item.manager_note || 'Tra lại tin nhắn khách hàng để sửa hoặc giải trình');
    if (note === null) return;
  }} else if (action === 'ignore_valid') {{
    note = item.staff_reply || 'Quản lý xác nhận ĐÚNG (bỏ qua ngoại lệ)';
  }}

  // Cập nhật UI ngay lập tức để hàng biến mất tức thì khi bấm Đúng (Bỏ qua) / Chốt Đạt
  const prevStatus = item.qa_status;
  const prevNote = item.manager_note;
  if (action === 'ignore_valid') item.qa_status = 'IGNORED_VALID';
  else if (action === 'resolve') item.qa_status = 'RESOLVED';
  else if (action === 'request_check') item.qa_status = 'REQUESTED';
  if (note) item.manager_note = note;
  renderQA();

  const msgEl = document.getElementById('qa-action-msg');
  if (msgEl) msgEl.textContent = '⏳ Đang lưu lên Lark FIN_04...';
  try {{
    const res = await fetch('/api/qa-action', {{
      method: 'POST',
      headers: {{'Content-Type': 'application/json'}},
      body: JSON.stringify({{ qa_key: qaKey, action, manager_note: note, notify_telegram: action === 'request_check', item }})
    }});
    const data = await res.json();
    if (data.ok) {{
      item.qa_status = data.entry.qa_status;
      item.manager_note = data.entry.manager_note;
      if (msgEl) msgEl.textContent = `✅ ${{data.lark_msg}}${{data.telegram_msg ? ' · ' + data.telegram_msg : ''}}`;
      renderQA();
    }} else {{
      item.qa_status = prevStatus;
      item.manager_note = prevNote;
      renderQA();
      if (msgEl) msgEl.textContent = '❌ ' + (data.error || 'Lỗi');
    }}
  }} catch (e) {{
    item.qa_status = prevStatus;
    item.manager_note = prevNote;
    renderQA();
    if (msgEl) msgEl.textContent = '❌ Lỗi kết nối: ' + e;
  }}
}}

async function loadLiveQaDecisions() {{
  try {{
    const res = await fetch('/api/qa-decisions');
    const data = await res.json();
    if (!data.ok || !data.decisions) return;
    const decs = data.decisions;
    const findings = (R.qa_audit && R.qa_audit.findings) || [];
    let changed = false;
    findings.forEach(f => {{
      const d = decs[f.qa_key];
      if (d) {{
        f.qa_status = d.qa_status || f.qa_status;
        f.manager_note = d.manager_note || f.manager_note;
        f.staff_reply = d.staff_reply || f.staff_reply;
        f.staff_result = d.staff_result || f.staff_result;
        f.staff_name = d.staff_name || f.staff_name;
        changed = true;
      }}
    }});
    if (changed) renderQA();
  }} catch (e) {{}}
}}

async function testTelegramBot() {{
  const msgEl = document.getElementById('qa-action-msg');
  if (msgEl) msgEl.textContent = '⏳ Đang gửi tin nhắn thử tới Telegram...';
  try {{
    const res = await fetch('/api/qa-test-telegram', {{ method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: '{{}}' }});
    const data = await res.json();
    if (msgEl) msgEl.textContent = (data.ok ? '✅ ' : '⚠️ ') + (data.message || data.error);
  }} catch (e) {{
    if (msgEl) msgEl.textContent = '❌ Lỗi: ' + e;
  }}
}}

function copyBidvWebhook() {{
  const txt = (document.getElementById('bidv-webhook-url') || {{}}).textContent || '';
  if (!txt) return;
  navigator.clipboard.writeText(txt).then(() => {{
    const msgEl = document.getElementById('qa-action-msg');
    if (msgEl) msgEl.textContent = '✅ Đã copy URL Webhook BIDV!';
  }});
}}

async function checkBidvWebhookLogs() {{
  const box = document.getElementById('bidv-debug-box');
  if (box) box.textContent = '⏳ Đang kiểm tra kết nối MacroDroid...';
  try {{
    const res = await fetch('/api/bidv-statements');
    const data = await res.json();
    const logs = data.webhook_logs || [];
    const items = data.items || [];
    if (!logs.length && !items.length) {{
      if (box) box.innerHTML = '⚠️ Server <b>chưa nhận được tín hiệu nào từ MacroDroid</b>. Hãy kiểm tra: (1) MacroDroid đã bật công tắc chưa, (2) Đã cấp quyền Truy cập thông báo chưa, (3) Dùng <code>[not_title] [not_text] [not_big_text]</code> trong Content Body.';
      return;
    }}
    const last = logs[0];
    if (box) {{
      box.innerHTML = `✅ Tổng giao dịch BIDV đã lưu: <b>${{items.length}}</b>` + (last ? ` · Lần MacroDroid gọi gần nhất: <b>${{last.time}}</b> (${{last.ok ? '✅' : '⚠️'}} ${{last.message}}) · Nội dung: <code>${{last.raw}}</code>` : '');
    }}
  }} catch (e) {{
    if (box) box.textContent = '❌ Lỗi kiểm tra: ' + e;
  }}
}}

async function uploadBidvExcel(input) {{
  const f = input.files && input.files[0];
  if (!f) return;
  const msgEl = document.getElementById('qa-action-msg');
  if (msgEl) msgEl.textContent = '⏳ Đang đọc & đối soát sao kê BIDV...';
  const reader = new FileReader();
  reader.onload = async () => {{
    try {{
      const res = await fetch('/api/bidv-import-excel', {{
        method: 'POST',
        headers: {{'Content-Type': 'application/json'}},
        body: JSON.stringify({{ filename: f.name, data_url: reader.result }})
      }});
      const data = await res.json();
      if (data.ok) {{
        if (msgEl) msgEl.textContent = '✅ ' + data.message + ' — Đang đồng bộ lại Dashboard...';
        await fetch('/api/sync', {{ method: 'POST', headers: {{'Content-Type': 'application/json'}}, body: '{{}}' }});
        location.reload();
      }} else {{
        if (msgEl) msgEl.textContent = '❌ ' + (data.error || 'Lỗi import');
      }}
    }} catch (e) {{
      if (msgEl) msgEl.textContent = '❌ Lỗi: ' + e;
    }}
  }};
  reader.readAsDataURL(f);
  input.value = '';
}}

['m-rent','m-elec','m-water','m-flower','m-stat','m-other','o-meal','tx-vat-in','tx-cit-adj'].forEach(id => document.getElementById(id).addEventListener('input', renderAll));
initInputs();
renderAll();
loadAdminVouchers();
loadLiveBalances();
loadLiveQaDecisions();
</script>
</body>
</html>"""
    html_path.write_text(html, encoding="utf-8")


def run_sync():
    token = get_lark_token()
    table_map = {}
    table_map.update(list_lark_tables(token, APP_TOKEN))
    table_map.update(list_lark_tables(token, HR_FIN_APP_TOKEN))
    main_recs = []  # Đã loại bỏ Data KH 2026: gộp toàn bộ vận hành dưới Babysitter Vietnam + Khách ngoài sổ
    off_recs = fetch_all_records(token, TABLE_OFFBOOK_ID, APP_TOKEN)
    base_opex_cfg = load_opex()
    now_ym = datetime.datetime.now(VN_TZ).strftime("%Y-%m")
    opex_cfg, lark_sync_status = sync_hr_and_opex_from_lark(token, table_map, base_opex_cfg, now_ym)

    main_parsed = parse_table(main_recs, "main")
    off_parsed = parse_table(off_recs, "offbook")
    try:
        import voucher_portal as _vp
        bal_entries = _vp.get_all_balance_entries(force_refresh=True)
        vouchers_list = _vp.load_vouchers()
    except Exception:
        bal_entries = []
        vouchers_list = []
    report = build_consolidated_report(main_recs, off_recs, opex_cfg, balance_entries=bal_entries)
    report["lark_sync_status"] = lark_sync_status
    try:
        import qa_audit_engine as _qa
        bidv_txs = _qa.load_bidv_statements(force_refresh=True)
        report["qa_audit"] = _qa.run_qa_audit(
            main_recs, off_recs, vouchers=vouchers_list, bidv_txs=bidv_txs, balance_entries=bal_entries
        )
        lark_sync_status["FIN_04_QA_Kiem_Soat_Loi"] = True
        lark_sync_status["FIN_05_Sao_Ke_BIDV"] = len(bidv_txs) > 0
    except Exception as _qa_err:
        report["qa_audit"] = {"error": str(_qa_err), "findings": [], "summary_all": {}, "summary_by_ym": {}, "bidv_recon": {"rows": []}}

    xlsx_path = OUT_DIR / "Bao_Cao_Tai_Chinh_Noi_Bo_Chuan_2026.xlsx"
    html_path = OUT_DIR / "PnL_Dashboard.html"
    json_path = OUT_DIR / "pnl_snapshot.json"

    export_html_dashboard(report, html_path)
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        export_standard_bctc_excel(report, main_parsed["rows"], off_parsed["rows"], xlsx_path)
    except PermissionError:
        xlsx_path = OUT_DIR / "Bao_Cao_Tai_Chinh_Noi_Bo_Chuan_2026_MoiNhat.xlsx"
        export_standard_bctc_excel(report, main_parsed["rows"], off_parsed["rows"], xlsx_path)
        print(f"⚠️ File Excel gốc đang mở trong Microsoft Excel -> đã lưu bản mới nhất tại: {xlsx_path}")
    return report, xlsx_path, html_path


if __name__ == "__main__":
    print("Đang kéo dữ liệu thời gian thực từ cả 2 bảng Lark Base (Data KH 2026 + Khách ngoài sổ)...")
    rep, xp, hp = run_sync()
    cur = next((m for m in rep["months"] if m["ym"] == rep["default_ym"]), {})
    print(f"\n=== SỨC KHỎE HỢP NHẤT THÁNG {rep['default_ym']} ===")
    print(f"  Sổ chính (Data KH 2026): {cur.get('main_cnt',0)} đơn | DT: {cur.get('main_rev',0):>14,.0f} đ | Lãi gộp: {cur.get('main_profit',0):>13,.0f} đ")
    print(f"  Khách ngoài sổ:          {cur.get('off_cnt',0)} đơn | DT: {cur.get('off_rev',0):>14,.0f} đ | Lãi gộp: {cur.get('off_profit',0):>13,.0f} đ")
    print(f"  HỢP NHẤT THÁNG {rep['default_ym']}:   {cur.get('total_cnt',0)} đơn | DT: {cur.get('total_rev',0):>14,.0f} đ | Lãi gộp: {cur.get('total_profit',0):>13,.0f} đ ({cur.get('margin',0):.1f}%)")
    print(f"  OPEX Sổ chính (ngày 05): {rep['main_opex_sum']:>14,.0f} đ | OPEX Ngoài sổ (ăn ca): {rep['off_opex_sum']:>11,.0f} đ")
    print(f"  Tổng công nợ 2 bảng:     {len(rep['all_receivables'])} đơn")
    print(f"\n✅ Excel hợp nhất: {xp}")
    print(f"✅ Dashboard HTML: {hp}")
