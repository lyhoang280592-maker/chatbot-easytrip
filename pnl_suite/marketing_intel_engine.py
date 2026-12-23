"""
EasyTrip Marketing Intelligence, Competitor Radar & Team Task Engine
--------------------------------------------------------------------
Chạy tự động 2 lần/ngày vào lúc 14:00 và 22:00 (GMT+7) để:
1. Quét bài viết/cập nhật mới nhất về E-Visa, Visa Run, cửa khẩu từ nguồn công khai
   (Google News RSS 4 thị trường EN/RU/KO/VI + các kênh Telegram công khai đối thủ).
2. Đọc 2 chiều dữ liệu hội thoại khách hàng đa kênh của EasyTrip (easytrip_chat.db)
   để nắm nhu cầu/câu hỏi nổi bật & đối chiếu với biến động thị trường.
3. Phân tích chiến lược đối thủ & đề xuất giải pháp kinh doanh toàn diện cho Quản lý
   (dùng Gemini REST API nếu có GEMINI_API_KEY, tự fallback thông minh nếu không).
4. Sinh danh sách đầu việc cụ thể cho nhóm Marketing (có lưu trạng thái TODO/DONE)
   và gửi nhắc việc ngắn gọn qua Telegram lúc 14:00 & 22:00.
"""

import datetime
import html
import json
import os
import pathlib
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter

import crm_sla_monitor as crm_sla
import qa_audit_engine as qa

BASE_DIR = pathlib.Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)

MKT_SNAPSHOT_FILE = OUT_DIR / "marketing_intel_snapshot.json"
MKT_WATCHLIST_FILE = OUT_DIR / "marketing_watchlist.json"
MKT_TASKS_FILE = OUT_DIR / "marketing_tasks.json"
MKT_ALERT_STATE_FILE = OUT_DIR / "marketing_alert_state.json"

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))

# 2 khung giờ quét thị trường & nhắc việc Marketing tự động mỗi ngày (GMT+7)
MARKETING_SCHEDULE_SLOTS = ("14:00", "22:00")

# Nhóm & Topic Telegram chuyên biệt cho nhắc việc Marketing (https://t.me/c/3887071472/6)
MARKETING_TELEGRAM_CHAT_ID = os.environ.get("MARKETING_TELEGRAM_CHAT_ID", "-1003887071472").strip()
MARKETING_TELEGRAM_TOPIC_ID = os.environ.get("MARKETING_TELEGRAM_TOPIC_ID", "6").strip()

DEFAULT_WATCHLIST = {
    "rss_queries": [
        {
            "id": "en_visarun",
            "market": "EN",
            "label": "Quốc tế (EN) — E-Visa & Visa Run",
            "query": '"Vietnam e-visa" OR "Vietnam visa run" OR "Moc Bai border" OR "Lao Bao border"',
            "hl": "en-US",
            "gl": "US",
            "ceid": "US:en",
        },
        {
            "id": "ru_visarun",
            "market": "RU",
            "label": "Nga & CIS (RU) — Визаран & Е-виза",
            "query": '"визаран вьетнам" OR "е-виза вьетнам" OR "нячанг визаран"',
            "hl": "ru",
            "gl": "RU",
            "ceid": "RU:ru",
        },
        {
            "id": "ko_visarun",
            "market": "KO",
            "label": "Hàn Quốc (KO) — 베트남 비자런 & 이비자",
            "query": '"베트남 비자런" OR "베트남 이비자" OR "베트남 전자비자"',
            "hl": "ko",
            "gl": "KR",
            "ceid": "KR:ko",
        },
        {
            "id": "vi_policy",
            "market": "VI",
            "label": "Chính sách VN & Cửa khẩu",
            "query": '"e-visa Việt Nam" OR "thị thực điện tử" OR "cửa khẩu Mộc Bài" OR "cửa khẩu Bờ Y"',
            "hl": "vi",
            "gl": "VN",
            "ceid": "VN:vi",
        },
        {
            "id": "competitor_brands",
            "market": "RU",
            "label": "Đối thủ (Google / Web / Facebook Mentions)",
            "query": '"sir_visaranus" OR "dyadya_vanya_vietnam" OR "relocationtovietnam" OR "viet_viza" OR "visarunDanang" OR "visarun_nhattang_laos" OR "innam.com.vn"',
            "hl": "ru",
            "gl": "RU",
            "ceid": "RU:ru",
        },
    ],
    # Kênh Telegram công khai đối thủ (chỉ đọc qua web preview t.me/s/<username>, KHÔNG join nhóm)
    "telegram_public_channels": [
        "visarun_nhattang_laos",
        "sir_visaranus",
        "dyadya_vanya_vietnam",
        "relocationtovietnam",
        "viet_viza",
        "visarunDanang",
    ],
    # Website đối thủ (chỉ đọc thụ động RSS / trang công khai)
    "competitor_websites": [
        "https://innam.com.vn/",
    ],
}

CUSTOMER_TOPIC_RULES = [
    ("price_compare", "Giá & So sánh gói", ("giá", "price", "cost", "сколько", "цена", "얼마", "가격", "bao nhiêu", "discount", "giảm giá")),
    ("urgent_evisa", "E-Visa khẩn (1h–4h)", ("urgent", "khẩn", "gấp", "4h", "1h", "same day", "срочно", "긴급", "fast")),
    ("border_route", "Tuyến cửa khẩu (Bờ Y / Mộc Bài / Lao Bảo)", ("bờ y", "bo y", "mộc bài", "moc bai", "lao bảo", "lao bao", "cambodia", "laos", "камбодж", "лаос")),
    ("overstay_policy", "Hạn Visa / Overstay / Hộ chiếu", ("overstay", "hết hạn", "expire", "passport", "hộ chiếu", "паспорт", "만료", "45d", "90d")),
    ("bus_seat_family", "Xe buýt / Ghế / Trẻ em", ("ghế", "seat", "bus", "xe", "место", "автобус", "trẻ em", "baby", "kid", "child")),
    ("fast_track", "VIP Airport Fast Track", ("fast track", "fasttrack", "airport", "sân bay", "аэропорт", "공항")),
]


def _now_vn():
    return datetime.datetime.now(VN_TZ)


def _load_json(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def _save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def get_watchlist():
    wl = _load_json(MKT_WATCHLIST_FILE, None)
    if not isinstance(wl, dict) or not wl.get("rss_queries"):
        wl = json.loads(json.dumps(DEFAULT_WATCHLIST))
        _save_json(MKT_WATCHLIST_FILE, wl)
        return wl
    changed = False
    if not wl.get("telegram_public_channels"):
        wl["telegram_public_channels"] = list(DEFAULT_WATCHLIST["telegram_public_channels"])
        changed = True
    if not wl.get("competitor_websites"):
        wl["competitor_websites"] = list(DEFAULT_WATCHLIST["competitor_websites"])
        changed = True
    if changed:
        _save_json(MKT_WATCHLIST_FILE, wl)
    return wl


def update_watchlist(telegram_channels=None, rss_queries=None):
    wl = get_watchlist()
    if telegram_channels is not None:
        cleaned = []
        for ch in telegram_channels:
            c = str(ch or "").strip().lstrip("@")
            c = c.replace("https://t.me/s/", "").replace("https://t.me/", "").strip("/")
            if c and c not in cleaned:
                cleaned.append(c)
        wl["telegram_public_channels"] = cleaned
    if rss_queries is not None and isinstance(rss_queries, list) and rss_queries:
        wl["rss_queries"] = rss_queries
    _save_json(MKT_WATCHLIST_FILE, wl)
    return wl


# ==============================================================================
# 1. QUÉT TIN THỊ TRƯỜNG & MẠNG XÃ HỘI CÔNG KHAI (RSS + TELEGRAM PUBLIC)
# ==============================================================================

def _fetch_google_news_rss(item, max_items=6):
    q = urllib.parse.quote_plus(item["query"])
    url = (
        f"https://news.google.com/rss/search?q={q}"
        f"&hl={item.get('hl', 'en-US')}&gl={item.get('gl', 'US')}&ceid={item.get('ceid', 'US:en')}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "EasyTrip-MarketRadar/1.0"})
    posts = []
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw_xml = resp.read()
        root = ET.fromstring(raw_xml)
        for el in root.findall(".//item")[:max_items]:
            title = (el.findtext("title") or "").strip()
            link = (el.findtext("link") or "").strip()
            pub = (el.findtext("pubDate") or "").strip()
            src_el = el.find("source")
            source = (src_el.text or "").strip() if src_el is not None and src_el.text else "Google News"
            if title:
                posts.append({
                    "market": item.get("market", "EN"),
                    "channel_type": "News/Social",
                    "source": source,
                    "title": html.unescape(title),
                    "snippet": "",
                    "url": link,
                    "published_at": pub[:25],
                })
    except Exception as e:
        posts.append({
            "market": item.get("market", "EN"),
            "channel_type": "Error",
            "source": item.get("label", "RSS"),
            "title": f"Không tải được nguồn {item.get('id')}: {str(e)[:80]}",
            "snippet": "",
            "url": "",
            "published_at": _now_vn().strftime("%Y-%m-%d %H:%M"),
            "is_error": True,
        })
    return posts


def _fetch_public_telegram_channel(username, max_items=6):
    """Đọc bài đăng mới nhất (kèm URL ảnh nếu có) từ kênh Telegram công khai qua trang preview t.me/s/<username>."""
    url = f"https://t.me/s/{urllib.parse.quote(username)}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 EasyTrip-MarketRadar/1.0"})
    posts = []
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            page = resp.read().decode("utf-8", errors="ignore")
        msg_wraps = re.split(r'<div class="tgme_widget_message_wrap', page)[1:]
        for wrap in msg_wraps[-max_items:][::-1]:
            m_txt = re.search(
                r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>',
                wrap,
                flags=re.DOTALL | re.IGNORECASE,
            )
            m_img = re.search(
                r'tgme_widget_message_photo_wrap[^>]*background-image:url\([\'\"]?(https://[^\'\")]+)',
                wrap,
                flags=re.IGNORECASE,
            )
            m_time = re.search(r'<time[^>]*datetime="([^"]+)"', wrap, flags=re.IGNORECASE)
            clean = ""
            if m_txt:
                clean = re.sub(r"<br\s*/?>", " ", m_txt.group(1), flags=re.IGNORECASE)
                clean = re.sub(r"<[^>]+>", "", clean)
                clean = html.unescape(re.sub(r"\s+", " ", clean)).strip()
            img_url = html.unescape(m_img.group(1)).strip() if m_img else ""
            if not clean and not img_url:
                continue
            ts = m_time.group(1)[:19].replace("T", " ") if m_time else ""
            posts.append({
                "market": "RU" if re.search(r"[А-Яа-яЁё]", clean) else ("KO" if re.search(r"[가-힣]", clean) else "EN"),
                "channel_type": "Telegram Public",
                "source": f"@{username}",
                "title": (clean[:120] + ("…" if len(clean) > 120 else "")) if clean else f"Ảnh đăng từ @{username}",
                "snippet": clean[:260],
                "url": url,
                "image_url": img_url,
                "published_at": ts,
            })
    except Exception:
        pass
    return posts


def _fetch_competitor_website(url, max_items=4):
    """Đọc thụ động tin mới từ website đối thủ (ưu tiên RSS /feed/, fallback tiêu đề trang chủ)."""
    if isinstance(url, dict):
        url = url.get("url") or ""
    base = str(url or "").strip().rstrip("/")
    if not base:
        return []
    host = urllib.parse.urlparse(base).netloc or base
    posts = []
    # 1. Thử đọc RSS (/feed/ hoặc /rss)
    for feed_path in ("/feed/", "/rss", "/rss.xml"):
        try:
            req = urllib.request.Request(base + feed_path, headers={"User-Agent": "Mozilla/5.0 EasyTrip-MarketRadar/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw_xml = resp.read()
            root = ET.fromstring(raw_xml)
            for el in root.findall(".//item")[:max_items]:
                title = html.unescape((el.findtext("title") or "").strip())
                link = (el.findtext("link") or base).strip()
                pub = (el.findtext("pubDate") or "").strip()
                if title:
                    posts.append({
                        "market": "RU" if re.search(r"[А-Яа-яЁё]", title) else ("VI" if re.search(r"[àáạảãâầấậẩẫăằắặẳẵđèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹ]", title.lower()) else "EN"),
                        "channel_type": "Competitor Web",
                        "source": host,
                        "title": title[:130],
                        "snippet": "",
                        "url": link,
                        "published_at": pub[:25],
                    })
            if posts:
                return posts
        except Exception:
            continue

    # 2. Fallback: đọc tiêu đề & đề mục chính (title/h1/h2) trên trang công khai
    try:
        req = urllib.request.Request(base + "/", headers={"User-Agent": "Mozilla/5.0 EasyTrip-MarketRadar/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            page = resp.read().decode("utf-8", errors="ignore")
        m_title = re.search(r"<title[^>]*>(.*?)</title>", page, flags=re.DOTALL | re.IGNORECASE)
        m_og = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', page, flags=re.IGNORECASE)
        raw_imgs = re.findall(r'<img[^>]+src=["\'](https?://[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)["\']', page, flags=re.IGNORECASE)
        img_pool = ([m_og.group(1)] if m_og else []) + [u for u in raw_imgs if "icon" not in u.lower() and "logo" not in u.lower()]
        h_tags = re.findall(r"<h[12][^>]*>(.*?)</h[12]>", page, flags=re.DOTALL | re.IGNORECASE)
        seen = set()
        candidates = ([m_title.group(1)] if m_title else []) + h_tags
        for idx_h, raw_h in enumerate(candidates):
            clean = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", raw_h))).strip()
            if len(clean) >= 12 and clean.lower() not in seen:
                seen.add(clean.lower())
                posts.append({
                    "market": "RU" if re.search(r"[А-Яа-яЁё]", clean) else ("VI" if re.search(r"[àáạảãâầấậẩẫăằắặẳẵđ]", clean.lower()) else "EN"),
                    "channel_type": "Competitor Web",
                    "source": host,
                    "title": clean[:130],
                    "snippet": "",
                    "url": base + "/",
                    "image_url": img_pool[idx_h] if idx_h < len(img_pool) else (img_pool[0] if img_pool else ""),
                    "published_at": _now_vn().strftime("%Y-%m-%d"),
                })
            if len(posts) >= max_items:
                break
    except Exception:
        pass
    return posts


def collect_market_updates(watchlist=None, max_per_source=5):
    wl = watchlist or get_watchlist()
    items = []
    for q in wl.get("rss_queries", []):
        items.extend(_fetch_google_news_rss(q, max_items=max_per_source))
    for ch in wl.get("telegram_public_channels", []):
        items.extend(_fetch_public_telegram_channel(ch, max_items=max_per_source))
    for site in wl.get("competitor_websites", []):
        items.extend(_fetch_competitor_website(site, max_items=min(4, max_per_source)))
    return [i for i in items if not i.get("is_error")]


# ==============================================================================
# 2. ĐỌC 2 CHIỀU DỮ LIỆU KHÁCH HÀNG ĐA KÊNH CHAT CỦA EASYTRIP
# ==============================================================================

def analyze_customer_chat_signals(db_path=None, max_recent=400):
    """
    Đọc trực tiếp tin nhắn 2 chiều (user + staff) từ easytrip_chat.db để nắm:
    - Top chủ đề khách đang quan tâm / hỏi nhiều nhất trên Telegram, Facebook, Zalo, Website.
    - Tỷ lệ tin nhắn theo kênh & theo ngôn ngữ thị trường.
    - Các câu hỏi mẫu gần đây của khách + tốc độ phản hồi SLA hiện tại.
    """
    path = pathlib.Path(db_path) if db_path else crm_sla.resolve_crm_db_path()
    sla_report = crm_sla.analyze_crm_sla(db_path=path)

    if not path.exists():
        if db_path is None:
            remote = crm_sla.fetch_remote_crm_analytics()
            if remote and isinstance(remote.get("chat_signals"), dict):
                return remote["chat_signals"]
        return {
            "available": False,
            "sla_summary": sla_report.get("summary", {}),
            "topics": [],
            "languages": [],
            "recent_customer_questions": [],
            "two_way_stats": {"user_msgs": 0, "staff_msgs": 0},
        }

    uri = f"file:{path.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        cur = con.cursor()
        rows = cur.execute(
            "SELECT session_id, platform, role, content, created_at "
            "FROM chat_messages ORDER BY message_id DESC LIMIT ?",
            (max_recent,),
        ).fetchall()
        lang_rows = cur.execute(
            "SELECT COALESCE(NULLIF(LOWER(preferred_lang), ''), 'en') AS lg, COUNT(*) "
            "FROM customers GROUP BY lg ORDER BY COUNT(*) DESC LIMIT 6"
        ).fetchall()
    finally:
        con.close()

    topic_counts = Counter()
    topic_labels = {code: label for code, label, _ in CUSTOMER_TOPIC_RULES}
    user_msgs = 0
    staff_msgs = 0
    recent_questions = []

    for sess_id, platform, role, content, created_at in rows:
        if sess_id and ("test_user" in sess_id.lower() or sess_id.endswith("_999999")):
            continue
        r_l = (role or "").strip().lower()
        txt = (content or "").strip()
        if not txt:
            continue
        if r_l in ("user", "customer", "client"):
            user_msgs += 1
            txt_l = txt.lower()
            matched_topics = []
            for code, _, kws in CUSTOMER_TOPIC_RULES:
                if any(k in txt_l for k in kws):
                    topic_counts[code] += 1
                    matched_topics.append(topic_labels[code])
            if len(recent_questions) < 12 and len(txt) >= 8:
                recent_questions.append({
                    "platform": crm_sla._norm_platform(platform),
                    "created_at": str(created_at or "")[:16],
                    "text": txt[:140],
                    "topics": matched_topics[:2],
                })
        elif r_l in ("staff", "assistant", "bot", "admin", "agent"):
            staff_msgs += 1

    topics = [
        {"code": code, "label": topic_labels[code], "count": cnt}
        for code, cnt in topic_counts.most_common()
    ]
    languages = [{"lang": lg.upper(), "customers": cnt} for lg, cnt in lang_rows]

    return {
        "available": True,
        "sla_summary": sla_report.get("summary", {}),
        "by_platform": sla_report.get("by_platform", []),
        "topics": topics,
        "languages": languages,
        "recent_customer_questions": recent_questions,
        "two_way_stats": {"user_msgs": user_msgs, "staff_msgs": staff_msgs},
    }


# ==============================================================================
# 3. PHÂN TÍCH CHIẾN LƯỢC ĐỐI THỦ & ĐỀ XUẤT GIẢI PHÁP (GEMINI AI + FALLBACK)
# ==============================================================================

def _build_rule_based_strategy(market_posts, chat_signals):
    """Bộ phân tích dự phòng đảm bảo hệ thống luôn có đề xuất sắc bén kể cả khi không gọi được Gemini."""
    market_counts = Counter(p.get("market", "EN") for p in market_posts)
    top_topics = chat_signals.get("topics") or []
    top_topic_lbl = top_topics[0]["label"] if top_topics else "Giá & Tuyến cửa khẩu"

    market_alerts = []
    for p in market_posts[:4]:
        market_alerts.append({
            "market": p["market"],
            "headline": p["title"][:110],
            "impact": "Theo dõi thay đổi chính sách/giá dịch vụ ảnh hưởng trực tiếp tới lịch Visa Run & E-Visa.",
        })
    if not market_alerts:
        market_alerts.append({
            "market": "ALL",
            "headline": "Chưa ghi nhận biến động chính sách đột biến trong khung giờ này",
            "impact": "Tập trung tối ưu tỷ lệ chốt đơn và độ phủ nội dung 4 thị trường.",
        })

    competitor_moves = [
        {
            "segment": "Nga & CIS (RU)",
            "observation": f"Ghi nhận {market_counts.get('RU', 0)} tin/bài mới quanh Visa Run Nha Trang & E-Visa. Đối thủ cạnh tranh mạnh bằng seeding nhóm Telegram & giá rẻ cho 45D.",
            "counter_move": "Nhấn mạnh lợi thế xe giường nằm riêng tư, miễn phí vé trẻ <9 tuổi và gói ưu đãi khách cũ Telegram.",
        },
        {
            "segment": "Quốc tế & Hàn (EN / KO)",
            "observation": f"Ghi nhận {market_counts.get('EN', 0) + market_counts.get('KO', 0)} bài mới tập trung vào E-Visa khẩn 1h–4h và Airport Fast Track.",
            "counter_move": "Đẩy mạnh cam kết hoàn tiền 100% nếu trễ và chạy Google Search Ads vào nhóm từ khóa khẩn cấp.",
        },
    ]

    management_recs = [
        {
            "priority": "HIGH",
            "title": f"Đồng bộ kịch bản tư vấn quanh chủ đề nóng nhất của khách: {top_topic_lbl}",
            "action": "Cập nhật bảng giá so sánh minh bạch 1 chạm (45D vs 90D, Bờ Y vs Mộc Bài) và gửi mẫu trả lời nhanh cho team CSKH để giữ SLA < 5 phút.",
            "expected_impact": "Tăng tỷ lệ chuyển đổi lead đa kênh thêm 15–20%.",
        },
        {
            "priority": "HIGH",
            "title": "Kích hoạt bán chéo EasyTrip × Babysitter Vietnam (-25%)",
            "action": "Gắn mã ưu đãi -25% dịch vụ Visa/Fast Track vào mọi tin nhắn xác nhận đơn gia đình có trẻ em.",
            "expected_impact": "Tăng giá trị đơn hàng trung bình (AOV) với chi phí marketing 0đ.",
        },
        {
            "priority": "MEDIUM",
            "title": "Theo dõi sát 100% nguồn lead qua UTM Tracking mới trên Website",
            "action": "Yêu cầu team Marketing gắn chuẩn ?utm_source=...&utm_campaign=... cho mọi bài đăng & Ads để đo ROAS thực tế trên Lark Base.",
            "expected_impact": "Cắt giảm 20–30% ngân sách quảng cáo không hiệu quả.",
        },
    ]

    today_str = _now_vn().strftime("%Y-%m-%d")
    marketing_tasks = [
        {
            "id": f"mkt_{today_str}_ru_tg",
            "market": "RU",
            "channel": "Telegram / Expat Groups",
            "priority": "HIGH",
            "title": "Đăng bài lịch xe Visa Run tuần này (Bờ Y / Mộc Bài) kèm ưu đãi trẻ <9 tuổi miễn phí",
            "due": f"{today_str} 18:00",
            "status": "TODO",
        },
        {
            "id": f"mkt_{today_str}_en_seo",
            "market": "EN",
            "channel": "Website / Google Ads",
            "priority": "HIGH",
            "title": "Kiểm tra link UTM chiến dịch E-Visa khẩn 4h & cập nhật bài giải đáp thủ tục cửa khẩu",
            "due": f"{today_str} 17:30",
            "status": "TODO",
        },
        {
            "id": f"mkt_{today_str}_ko_naver",
            "market": "KO",
            "channel": "Naver / Kakao / Facebook",
            "priority": "MEDIUM",
            "title": "Đăng bài review 5.0★ thực tế dịch vụ E-Visa 4h + VIP Airport Fast Track tại Đà Nẵng/Cam Ranh",
            "due": f"{today_str} 21:00",
            "status": "TODO",
        },
        {
            "id": f"mkt_{today_str}_audit_chat",
            "market": "ALL",
            "channel": "CRM / CSKH",
            "priority": "MEDIUM",
            "title": f"Đối chiếu 10 câu hỏi gần nhất của khách về '{top_topic_lbl}' để cập nhật FAQ & kịch bản Ads",
            "due": f"{today_str} 21:30",
            "status": "TODO",
        },
    ]

    return {
        "engine": "rule_based",
        "market_alerts": market_alerts,
        "competitor_moves": competitor_moves,
        "management_recommendations": management_recs,
        "marketing_tasks": marketing_tasks,
    }


def _analyze_with_gemini(market_posts, chat_signals):
    api_key = os.environ.get("GEMINI_API_KEY", qa.GEMINI_API_KEY).strip()
    if not api_key:
        return None

    posts_brief = [
        {"market": p["market"], "source": p["source"], "title": p["title"][:140]}
        for p in market_posts[:16]
    ]
    chat_brief = {
        "topics": chat_signals.get("topics", [])[:6],
        "languages": chat_signals.get("languages", [])[:5],
        "recent_questions": [q["text"][:100] for q in chat_signals.get("recent_customer_questions", [])[:8]],
    }
    today_str = _now_vn().strftime("%Y-%m-%d")

    prompt = (
        "Bạn là Giám đốc Chiến lược Marketing (CMO) của EasyTrip & Visa tại Việt Nam "
        "(dịch vụ: Xe buýt Visa Run Bờ Y/Mộc Bài/Lao Bảo/Hữu Nghị, E-Visa khẩn 1h–4h, VIP Airport Fast Track, "
        "4 thị trường EN/RU/KO/AR, bán chéo Babysitter Vietnam -25%).\n"
        f"Hôm nay là {today_str}. Hãy dựa vào dữ liệu thị trường mới quét và tín hiệu hội thoại khách hàng thực tế dưới đây, "
        "trả về DUY NHẤT 1 JSON hợp lệ (không markdown, không giải thích) đúng cấu trúc:\n"
        "{\n"
        '  "market_alerts": [{"market": "EN|RU|KO|VI", "headline": "ngắn gọn", "impact": "tác động tới EasyTrip"}],\n'
        '  "competitor_moves": [{"segment": "thị trường", "observation": "đối thủ đang làm gì", "counter_move": "cách EasyTrip phản công"}],\n'
        '  "management_recommendations": [{"priority": "HIGH|MEDIUM", "title": "đề xuất ngắn gọn", "action": "hành động cụ thể", "expected_impact": "kết quả kỳ vọng"}],\n'
        '  "marketing_tasks": [{"id": "mkt_1", "market": "RU|EN|KO|AR|ALL", "channel": "kênh", "priority": "HIGH|MEDIUM", "title": "đầu việc cụ thể cho team Marketing", "due": "YYYY-MM-DD HH:MM", "status": "TODO"}]\n'
        "}\n"
        "Giới hạn mỗi mảng từ 2 đến 4 mục, viết tiếng Việt cực kỳ súc tích, thực chiến.\n"
        f"DỮ LIỆU THỊ TRƯỜNG MỚI QUÉT:\n{json.dumps(posts_brief, ensure_ascii=False)}\n"
        f"TÍN HIỆU KHÁCH HÀNG EASYTRIP ĐA KÊNH:\n{json.dumps(chat_brief, ensure_ascii=False)}"
    )

    candidate_models = list(dict.fromkeys([
        m for m in (os.environ.get("GEMINI_MODEL", "").strip(), "gemini-2.5-flash", "gemini-3.6-flash") if m
    ]))
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "responseMimeType": "application/json"},
    }
    raw_payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for model_name in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            req = urllib.request.Request(
                url,
                data=raw_payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"].strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.DOTALL)
            parsed = json.loads(txt)
            if isinstance(parsed, dict) and parsed.get("management_recommendations"):
                parsed["engine"] = "gemini_ai"
                parsed["model"] = model_name
                for idx, t in enumerate(parsed.get("marketing_tasks", []), 1):
                    t.setdefault("id", f"mkt_{today_str}_{idx}")
                    t.setdefault("status", "TODO")
                return parsed
        except Exception as e:
            print(f"⚠️ Gemini Marketing Analysis ({model_name}) lỗi: {e}")
    print("⚠️ Gemini Marketing Analysis fallback sang rule-based sau khi thử hết models")
    return None


def _merge_task_statuses(new_tasks):
    """Giữ lại trạng thái DONE của các đầu việc nhân sự đã tick trước đó."""
    saved = _load_json(MKT_TASKS_FILE, {})
    merged = []
    for t in new_tasks:
        tid = t.get("id")
        if tid and tid in saved:
            t["status"] = saved[tid].get("status", t.get("status", "TODO"))
            t["updated_at"] = saved[tid].get("updated_at", "")
        merged.append(t)
    return merged


def toggle_marketing_task(task_id, status="DONE"):
    saved = _load_json(MKT_TASKS_FILE, {})
    norm_status = "DONE" if str(status).upper() == "DONE" else "TODO"
    saved[str(task_id)] = {
        "status": norm_status,
        "updated_at": _now_vn().strftime("%Y-%m-%d %H:%M:%S"),
    }
    _save_json(MKT_TASKS_FILE, saved)

    snap = get_latest_marketing_report(auto_generate=False)
    if snap and isinstance(snap.get("strategy", {}).get("marketing_tasks"), list):
        for t in snap["strategy"]["marketing_tasks"]:
            if t.get("id") == task_id:
                t["status"] = norm_status
                t["updated_at"] = saved[str(task_id)]["updated_at"]
        _save_json(MKT_SNAPSHOT_FILE, snap)
    return saved[str(task_id)]


# ==============================================================================
# 4. CHẠY QUÉT TỔNG HỢP + ĐỊNH DẠNG NHẮC VIỆC TELEGRAM (14:00 & 22:00)
# ==============================================================================

def run_marketing_intelligence(use_ai=True, slot_label="MANUAL"):
    wl = get_watchlist()
    posts = collect_market_updates(watchlist=wl, max_per_source=5)
    chat_signals = analyze_customer_chat_signals()

    strategy = _analyze_with_gemini(posts, chat_signals) if use_ai else None
    if not strategy:
        strategy = _build_rule_based_strategy(posts, chat_signals)
    strategy["marketing_tasks"] = _merge_task_statuses(strategy.get("marketing_tasks", []))

    todo_count = sum(1 for t in strategy["marketing_tasks"] if t.get("status") != "DONE")
    report = {
        "generated_at": _now_vn().strftime("%Y-%m-%d %H:%M:%S"),
        "date": _now_vn().strftime("%Y-%m-%d"),
        "slot": slot_label,
        "schedule_slots": list(MARKETING_SCHEDULE_SLOTS),
        "summary": {
            "market_posts_count": len(posts),
            "top_customer_topic": (chat_signals["topics"][0]["label"] if chat_signals.get("topics") else "Chưa có dữ liệu"),
            "recommendations_count": len(strategy.get("management_recommendations", [])),
            "pending_tasks_count": todo_count,
            "total_tasks_count": len(strategy.get("marketing_tasks", [])),
            "analysis_engine": strategy.get("engine", "rule_based"),
        },
        "watchlist": wl,
        "market_posts": posts,
        "chat_signals": chat_signals,
        "strategy": strategy,
    }
    _save_json(MKT_SNAPSHOT_FILE, report)
    return report


def get_latest_marketing_report(auto_generate=True):
    snap = _load_json(MKT_SNAPSHOT_FILE, None)
    if snap and isinstance(snap, dict):
        # Luôn đồng bộ trạng thái tick mới nhất cho task
        if isinstance(snap.get("strategy", {}).get("marketing_tasks"), list):
            snap["strategy"]["marketing_tasks"] = _merge_task_statuses(snap["strategy"]["marketing_tasks"])
            snap["summary"]["pending_tasks_count"] = sum(
                1 for t in snap["strategy"]["marketing_tasks"] if t.get("status") != "DONE"
            )
        return snap
    if auto_generate:
        return run_marketing_intelligence(use_ai=True, slot_label="INIT")
    return None


def format_marketing_telegram_brief(report, slot_label="14:00"):
    """Bản tin Telegram ngắn gọn nhắc việc nhóm Marketing & báo cáo biến động cho Quản lý."""
    _, _, handle = qa.get_telegram_config()
    tag = f" {handle}" if handle else ""
    ddmm = f"{report['date'][8:10]}/{report['date'][5:7]}" if len(report.get("date", "")) >= 10 else ""
    s = report["summary"]
    st = report["strategy"]

    lines = [
        f"📣 EASYTRIP MARKETING RADAR | Ca {slot_label} ({ddmm}){tag}",
        f"📰 {s['market_posts_count']} tin thị trường · 💬 Khách hỏi nhiều nhất: {s['top_customer_topic']}",
        "",
        "🎯 ĐỀ XUẤT CHO QUẢN LÝ:",
    ]
    for i, rec in enumerate(st.get("management_recommendations", [])[:3], 1):
        lines.append(f"{i}. [{rec.get('priority', 'HIGH')}] {rec.get('title')}")

    pending_tasks = [t for t in st.get("marketing_tasks", []) if t.get("status") != "DONE"]
    lines.append(f"\n✅ NHẮC VIỆC NHÓM MARKETING ({len(pending_tasks)} việc cần làm):")
    if pending_tasks:
        for i, t in enumerate(pending_tasks[:5], 1):
            lines.append(f"{i}. [{t.get('market', 'ALL')} · {t.get('channel', '')}] {t.get('title')}")
    else:
        lines.append("🎉 Nhóm Marketing đã hoàn thành 100% đầu việc hôm nay!")

    lines.append(f"\n👉 Xem phân tích đối thủ & tick việc: {qa.PUBLIC_BASE_URL}/marketing")
    msg = "\n".join(lines)
    return msg[:3950]


def send_marketing_telegram_brief(report=None, dry_run=False, force=False, slot_label="MANUAL"):
    rep = report or run_marketing_intelligence(use_ai=True, slot_label=slot_label)
    state_key = f"{rep['date']}|{slot_label}"
    state = _load_json(MKT_ALERT_STATE_FILE, {})

    if not dry_run and not force and state.get(state_key):
        return {
            "ok": True,
            "skipped": True,
            "reason": f"Đã gửi báo cáo Marketing ca {state_key} lúc {state[state_key]}",
            "report": rep,
            "message": "",
        }

    msg = format_marketing_telegram_brief(rep, slot_label=slot_label)
    if dry_run:
        return {"ok": True, "dry_run": True, "report": rep, "message": msg}

    mkt_chat_id = os.environ.get("MARKETING_TELEGRAM_CHAT_ID", MARKETING_TELEGRAM_CHAT_ID).strip()
    mkt_topic_id = os.environ.get("MARKETING_TELEGRAM_TOPIC_ID", MARKETING_TELEGRAM_TOPIC_ID).strip()
    ok_tg, tg_msg = qa.send_telegram_message(msg, chat_id=mkt_chat_id, topic_id=mkt_topic_id)
    if ok_tg:
        state[state_key] = _now_vn().strftime("%Y-%m-%d %H:%M:%S")
        _save_json(MKT_ALERT_STATE_FILE, state)
    return {
        "ok": ok_tg,
        "skipped": False,
        "chat_id": mkt_chat_id,
        "topic_id": mkt_topic_id,
        "telegram_result": tg_msg,
        "report": rep,
        "message": msg,
    }


_MKT_SCHEDULER_STARTED = False


def start_marketing_scheduler_thread():
    """Tự động quét thị trường & nhắc việc Marketing 2 lần/ngày lúc 14:00 và 22:00 (GMT+7)."""
    global _MKT_SCHEDULER_STARTED
    if _MKT_SCHEDULER_STARTED:
        return
    enabled = os.environ.get("ENABLE_MARKETING_RADAR", "true").strip().lower() in ("1", "true", "yes", "on")
    if not enabled:
        print("ℹ️ Marketing Radar Scheduler đang tắt (ENABLE_MARKETING_RADAR=false).")
        return

    _MKT_SCHEDULER_STARTED = True

    def _loop():
        print(f"📣 EasyTrip Marketing Radar đã kích hoạt tự động theo mốc giờ VN: {', '.join(MARKETING_SCHEDULE_SLOTS)}")
        while True:
            try:
                hhmm = _now_vn().strftime("%H:%M")
                if hhmm in MARKETING_SCHEDULE_SLOTS:
                    res = send_marketing_telegram_brief(dry_run=False, force=False, slot_label=hhmm)
                    if not res.get("skipped"):
                        print(f"📨 [Marketing Radar {hhmm}] ok={res.get('ok')} result={res.get('telegram_result')}")
            except Exception as e:
                print(f"⚠️ Lỗi Marketing Radar Scheduler: {e}")
            time.sleep(45)

    t = threading.Thread(target=_loop, name="marketing-radar-scheduler", daemon=True)
    t.start()
