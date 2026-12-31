"""
EasyTrip CRM Customer Response SLA Monitor (< 5 phút)
-----------------------------------------------------
Đọc dữ liệu hội thoại trực tiếp từ CRM SQLite (`backend/easytrip_chat.db`, bảng
`chat_messages` + `customers`) ở chế độ chỉ đọc (read-only) để đo lường:
1. Tốc độ phản hồi khách hàng (First/Next Response Time) & Tỷ lệ đạt SLA <= 5 phút.
2. Thống kê theo từng kênh (Telegram, Facebook, Website, Zalo).
3. Danh sách các phiên khách hàng đang chờ phản hồi hoặc phản hồi chậm (> 5 phút).

Cấu hình đường dẫn DB qua biến môi trường `CRM_SQLITE_PATH`
(mặc định tự tìm `../backend/easytrip_chat.db`).
"""

import datetime
import json
import os
import pathlib
import sqlite3
import statistics
import time
import urllib.parse
import urllib.request
from collections import defaultdict

BASE_DIR = pathlib.Path(__file__).resolve().parent
DEFAULT_DB_PATH = (
    BASE_DIR.parent / "easytrip_chat.db"
    if (BASE_DIR.parent / "easytrip_chat.db").exists()
    else BASE_DIR.parent / "backend" / "easytrip_chat.db"
)

CHATBOT_API_BASE_URL = os.environ.get("CHATBOT_API_BASE_URL", "https://chatbot-easytrip.onrender.com").rstrip("/")
INTERNAL_SYNC_KEY = os.environ.get("INTERNAL_SYNC_KEY", "").strip()
_REMOTE_CACHE = {"ts": 0.0, "data": None}
_REMOTE_CACHE_TTL = 300  # Cache 5 phút


def fetch_remote_crm_analytics(force_refresh=False):
    """Lấy dữ liệu SLA & Tín hiệu chat 2 chiều từ máy chủ chatbot-easytrip khi chạy trên Render."""
    now_ts = time.time()
    if not force_refresh and _REMOTE_CACHE["data"] is not None and (now_ts - _REMOTE_CACHE["ts"]) < _REMOTE_CACHE_TTL:
        return _REMOTE_CACHE["data"]
    base_url = os.environ.get("CHATBOT_API_BASE_URL", CHATBOT_API_BASE_URL).rstrip("/")
    sync_key = os.environ.get("INTERNAL_SYNC_KEY", "").strip()
    if not base_url:
        return None
    if not sync_key:
        print("⚠️ INTERNAL_SYNC_KEY chưa được cấu hình: bỏ qua gọi remote CRM analytics.")
        return None
    # Key goes in a header, never in the URL (URLs end up in proxy/access logs).
    url = f"{base_url}/api/internal/crm-analytics"
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "EasyTrip-Dashboard/1.0",
            "X-Internal-Key": sync_key,
        })
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if data.get("ok") and data.get("available"):
            _REMOTE_CACHE["ts"] = now_ts
            _REMOTE_CACHE["data"] = data
            return data
    except Exception as e:
        print(f"⚠️ Không gọi được remote CRM analytics ({base_url}): {e}")
    return None

SLA_TARGET_SECONDS = int(os.environ.get("CRM_SLA_TARGET_SECONDS", "300"))  # 5 phút = 300 giây
MAX_PAIR_WINDOW_SECONDS = 24 * 3600  # Chỉ ghép câu trả lời trong vòng 24h kể từ tin nhắn khách

CUSTOMER_ROLES = {"user", "customer", "client"}
REPLY_ROLES = {"assistant", "bot", "staff", "admin", "agent", "sale", "cskh"}


def resolve_crm_db_path():
    for env_name in ("CRM_SQLITE_PATH", "DATABASE_PATH"):
        custom = os.environ.get(env_name, "").strip()
        if custom:
            p = pathlib.Path(custom)
            if p.exists() or env_name == "CRM_SQLITE_PATH":
                return p
    if (BASE_DIR.parent / "easytrip_chat.db").exists():
        return BASE_DIR.parent / "easytrip_chat.db"
    return DEFAULT_DB_PATH


def _parse_ts(ts_str):
    if not ts_str:
        return None
    s = str(ts_str).strip()
    if not s:
        return None
    s = s.replace("T", " ").split(".")[0].rstrip("Z")
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def _norm_platform(p):
    p_l = (p or "").strip().lower()
    if "tele" in p_l:
        return "Telegram"
    if "face" in p_l or p_l == "fb":
        return "Facebook"
    if "zalo" in p_l:
        return "Zalo"
    if "web" in p_l:
        return "Website"
    if "whats" in p_l or p_l == "wa":
        return "WhatsApp"
    if "kakao" in p_l:
        return "KakaoTalk"
    if "insta" in p_l or p_l == "ig":
        return "Instagram"
    return (p or "Khác").strip().title()


def _fmt_duration(seconds):
    if seconds is None:
        return "-"
    sec = max(0, int(round(seconds)))
    if sec < 60:
        return f"{sec}s"
    mins, rem = divmod(sec, 60)
    if mins < 60:
        return f"{mins}p {rem}s" if rem else f"{mins}p"
    hrs, rem_m = divmod(mins, 60)
    return f"{hrs}g {rem_m}p"


def analyze_crm_sla(db_path=None, sla_target_seconds=None, exclude_test_sessions=True):
    """
    Đọc `chat_messages` & `customers` và tính toán chỉ số SLA phản hồi khách hàng.
    Trả về dict JSON-friendly.
    """
    target_sec = int(sla_target_seconds or SLA_TARGET_SECONDS)
    path = pathlib.Path(db_path) if db_path else resolve_crm_db_path()

    if not path.exists():
        # Khi chạy trên Render (không có file SQLite cục bộ) -> tự động lấy từ máy chủ chatbot-easytrip
        if db_path is None:
            remote = fetch_remote_crm_analytics()
            if remote and isinstance(remote.get("sla"), dict):
                return remote["sla"]
        return {
            "available": False,
            "db_path": str(path),
            "sla_target_minutes": round(target_sec / 60, 1),
            "message": "Chưa tìm thấy file CRM SQLite (cấu hình CRM_SQLITE_PATH hoặc đồng bộ easytrip_chat.db).",
            "summary": {
                "total_customers": 0,
                "total_messages": 0,
                "total_sessions": 0,
                "measured_replies": 0,
                "sla_pass_count": 0,
                "sla_pass_pct": None,
                "median_response_sec": None,
                "median_response_str": "-",
                "avg_response_sec": None,
                "avg_response_str": "-",
                "unanswered_sessions": 0,
            },
            "by_platform": [],
            "slow_responses": [],
            "unanswered_recent": [],
        }

    # Mở ở chế độ read-only để không bao giờ khóa DB của backend
    uri = f"file:{path.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        cur = con.cursor()
        total_customers = cur.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        cust_map = {}
        for cid, fname, nat, lang in cur.execute(
            "SELECT customer_id, full_name, nationality, preferred_lang FROM customers"
        ).fetchall():
            cust_map[cid] = {
                "full_name": fname or "",
                "nationality": nat or "",
                "lang": lang or "en",
            }

        rows = cur.execute(
            "SELECT message_id, customer_id, session_id, platform, role, content, created_at "
            "FROM chat_messages ORDER BY session_id ASC, created_at ASC, message_id ASC"
        ).fetchall()
    finally:
        con.close()

    sessions = defaultdict(list)
    total_messages = 0
    for msg_id, cid, sess_id, platform, role, content, created_at in rows:
        if exclude_test_sessions and sess_id and ("test_user" in sess_id.lower() or sess_id.endswith("_999999")):
            continue
        total_messages += 1
        sessions[sess_id].append({
            "message_id": msg_id,
            "customer_id": cid,
            "platform": _norm_platform(platform),
            "role": (role or "").strip().lower(),
            "content": (content or "").strip(),
            "ts": _parse_ts(created_at),
            "ts_str": str(created_at or ""),
        })

    all_response_secs = []
    sla_pass_count = 0
    slow_responses = []
    unanswered_recent = []

    plat_stats = defaultdict(lambda: {
        "sessions": 0,
        "messages": 0,
        "measured_replies": 0,
        "sla_pass": 0,
        "response_secs": [],
        "unanswered": 0,
    })

    for sess_id, msgs in sessions.items():
        if not msgs:
            continue
        plat = msgs[-1]["platform"]
        ps = plat_stats[plat]
        ps["sessions"] += 1
        ps["messages"] += len(msgs)

        pending_user_msg = None
        last_role = None

        for m in msgs:
            role = m["role"]
            if role in CUSTOMER_ROLES:
                if pending_user_msg is None:
                    pending_user_msg = m
                last_role = "user"
            elif role in REPLY_ROLES:
                if pending_user_msg is not None and pending_user_msg["ts"] and m["ts"]:
                    diff = (m["ts"] - pending_user_msg["ts"]).total_seconds()
                    if 0 <= diff <= MAX_PAIR_WINDOW_SECONDS:
                        all_response_secs.append(diff)
                        ps["measured_replies"] += 1
                        ps["response_secs"].append(diff)
                        if diff <= target_sec:
                            sla_pass_count += 1
                            ps["sla_pass"] += 1
                        else:
                            cinfo = cust_map.get(pending_user_msg["customer_id"], {})
                            slow_responses.append({
                                "session_id": sess_id,
                                "customer_name": cinfo.get("full_name") or sess_id,
                                "nationality": cinfo.get("nationality") or "",
                                "platform": plat,
                                "asked_at": pending_user_msg["ts_str"][:19],
                                "replied_at": m["ts_str"][:19],
                                "response_sec": int(round(diff)),
                                "response_str": _fmt_duration(diff),
                                "preview": pending_user_msg["content"][:80],
                            })
                pending_user_msg = None
                last_role = "reply"

        # Nếu tin nhắn cuối cùng của phiên là khách hỏi mà chưa có câu trả lời
        if last_role == "user" and pending_user_msg is not None:
            ps["unanswered"] += 1
            cinfo = cust_map.get(pending_user_msg["customer_id"], {})
            unanswered_recent.append({
                "session_id": sess_id,
                "customer_name": cinfo.get("full_name") or sess_id,
                "nationality": cinfo.get("nationality") or "",
                "platform": plat,
                "last_message_at": pending_user_msg["ts_str"][:19],
                "preview": pending_user_msg["content"][:80],
            })

    measured = len(all_response_secs)
    sla_pct = round((sla_pass_count / measured) * 100, 1) if measured > 0 else None
    med_sec = round(statistics.median(all_response_secs), 1) if measured > 0 else None
    avg_sec = round(sum(all_response_secs) / measured, 1) if measured > 0 else None

    by_platform = []
    for plat_name, st in sorted(plat_stats.items(), key=lambda kv: (-kv[1]["sessions"], kv[0])):
        cnt = st["measured_replies"]
        p_sla = round((st["sla_pass"] / cnt) * 100, 1) if cnt > 0 else None
        p_med = round(statistics.median(st["response_secs"]), 1) if cnt > 0 else None
        by_platform.append({
            "platform": plat_name,
            "sessions": st["sessions"],
            "messages": st["messages"],
            "measured_replies": cnt,
            "sla_pass_count": st["sla_pass"],
            "sla_pass_pct": p_sla,
            "median_response_sec": p_med,
            "median_response_str": _fmt_duration(p_med),
            "unanswered_sessions": st["unanswered"],
        })

    slow_responses.sort(key=lambda x: (-x["response_sec"], x["asked_at"]))
    unanswered_recent.sort(key=lambda x: x["last_message_at"], reverse=True)

    return {
        "available": True,
        "db_path": str(path),
        "sla_target_minutes": round(target_sec / 60, 1),
        "summary": {
            "total_customers": total_customers,
            "total_messages": total_messages,
            "total_sessions": len(sessions),
            "measured_replies": measured,
            "sla_pass_count": sla_pass_count,
            "sla_pass_pct": sla_pct,
            "median_response_sec": med_sec,
            "median_response_str": _fmt_duration(med_sec),
            "avg_response_sec": avg_sec,
            "avg_response_str": _fmt_duration(avg_sec),
            "unanswered_sessions": len(unanswered_recent),
        },
        "by_platform": by_platform,
        "slow_responses": slow_responses[:15],
        "unanswered_recent": unanswered_recent[:15],
    }
