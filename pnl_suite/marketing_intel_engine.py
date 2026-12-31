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

import concurrent.futures
import datetime
import hashlib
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
MKT_COMMENTS_FILE = OUT_DIR / "marketing_comment_copilot.json"
MKT_HEALTH_FILE = OUT_DIR / "marketing_health.json"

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
        {
            "id": "zh_visarun",
            "market": "ZH",
            "label": "Trung Quốc (ZH) — 越南电子签 & 续签 & 保姆",
            "query": '"越南电子签" OR "越南签证" OR "越南木牌" OR "芽庄保姆"',
            "hl": "zh-CN",
            "gl": "CN",
            "ceid": "CN:zh-Hans",
        },
        {
            "id": "ar_visarun",
            "market": "AR",
            "label": "Ả Rập & GCC (AR) — فيتنام فيزا & جليسة أطفال",
            "query": '"تأشيرة فيتنام" OR "فيزا فيتنام" OR "فيتنام سياحة"',
            "hl": "ar",
            "gl": "AE",
            "ceid": "AE:ar",
        },
        {
            "id": "fb_groups_public",
            "market": "EN",
            "label": "Facebook Groups Công khai (Visa Run & Babysitter)",
            "query": 'site:facebook.com/groups ("Vietnam visa run" OR "Moc Bai" OR "Nha Trang babysitter" OR "Da Nang visa" OR "Fast Track Vietnam")',
            "hl": "en-US",
            "gl": "VN",
            "ceid": "VN:en",
        },
    ],
    # Subreddit cộng đồng Expat/Du lịch Việt Nam (JSON public feed)
    "reddit_subreddits": [
        {"sub": "VietNam", "query": "visa OR evisa OR overstay OR babysitter OR fast track OR moc bai", "market": "EN"},
        {"sub": "solotravel", "query": "Vietnam visa OR evisa OR fast track", "market": "EN"},
        {"sub": "digitalnomad", "query": "Vietnam visa run OR Da Nang OR Nha Trang", "market": "EN"},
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
    ("price_compare", "Giá & So sánh gói", ("giá", "price", "cost", "сколько", "цена", "얼마", "가격", "bao nhiêu", "discount", "giảm giá", "多少钱", "费用", "سعر", "كم")),
    ("urgent_evisa", "E-Visa khẩn (1h–4h)", ("urgent", "khẩn", "gấp", "4h", "1h", "same day", "срочно", "긴급", "fast", "加急", "عاجل")),
    ("border_route", "Tuyến cửa khẩu (Bờ Y / Mộc Bài / Lao Bảo)", ("bờ y", "bo y", "mộc bài", "moc bai", "lao bảo", "lao bao", "cambodia", "laos", "камбодж", "лаос", "木牌", "老挝", "كمبوديا")),
    ("overstay_policy", "Hạn Visa / Overstay / Hộ chiếu", ("overstay", "hết hạn", "expire", "passport", "hộ chiếu", "паспорт", "만료", "45d", "90d", "逾期", "انتهاء")),
    ("bus_seat_family", "Xe buýt / Ghế / Trẻ em", ("ghế", "seat", "bus", "xe", "место", "автобус", "trẻ em", "baby", "kid", "child", "大巴", "儿童", "باص")),
    ("fast_track", "VIP Airport Fast Track", ("fast track", "fasttrack", "airport", "sân bay", "аэропорт", "공항", "快速通道", "مطار")),
    ("babysitter_nanny", "Bảo mẫu / Trông trẻ (Babysitter)", ("babysitter", "nanny", "bảo mẫu", "trông trẻ", "няня", "베이비시터", "돌봄", "保姆", "جليسة")),
]

OBJECTION_RULES = [
    ("price_hesitation", "Ngại giá / So sánh giá", ("đắt", "expensive", "too much", "cheaper", "discount", "дорого", "скидка", "비싸", "할인", "太贵", "غالي")),
    ("trust_concern", "Lo ngại uy tín / Sợ lừa đảo", ("scam", "legit", "trust", "safe", "lừa đảo", "uy tín", "гарант", "безопас", "사기", "믿을", "骗", "ضمان")),
    ("urgent_time", "Cần gấp / Sợ không kịp chuyến", ("today", "tomorrow", "tonight", "urgent", "hôm nay", "ngày mai", "gấp", "срочно", "сегодня", "오늘", "내일", "今天", "عاجل")),
    ("doc_missing", "Vướng giấy tờ / Trẻ em / Hộ chiếu", ("no passport", "lost", "child", "baby", "expired", "mất hộ chiếu", "hết hạn", "ребенок", "просроч", "여권", "만료", "护照")),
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


def update_watchlist(telegram_channels=None, rss_queries=None, auto_keywords=None, fb_groups=None, reddit_subreddits=None):
    wl = get_watchlist()
    if telegram_channels is not None:
        cleaned = []
        for ch in telegram_channels:
            c = str(ch or "").strip().lstrip("@")
            c = c.replace("https://t.me/s/", "").replace("https://t.me/", "").strip("/")
            if c and c not in cleaned:
                cleaned.append(c)
        wl["telegram_public_channels"] = cleaned
    if reddit_subreddits is not None and isinstance(reddit_subreddits, list):
        wl["reddit_subreddits"] = reddit_subreddits
    if auto_keywords is not None:
        kws = [str(k).strip() for k in auto_keywords if str(k).strip()]
        wl["auto_keywords"] = kws
        # Tự động tạo/cập nhật query săn khách theo từ khóa
        base_qs = [q for q in wl.get("rss_queries", []) if q.get("id") != "custom_hunt_kw"]
        if kws:
            q_str = " OR ".join(f'"{k}"' for k in kws[:10])
            base_qs.insert(0, {
                "id": "custom_hunt_kw",
                "market": "EN",
                "label": "Từ khóa Săn Khách Tự Động",
                "query": q_str,
                "hl": "en-US",
                "gl": "VN",
                "ceid": "VN:en",
            })
        wl["rss_queries"] = base_qs
    if fb_groups is not None:
        grps = [str(g).strip() for g in fb_groups if str(g).strip()]
        wl["fb_groups"] = grps
        base_qs = [q for q in wl.get("rss_queries", []) if q.get("id") != "custom_fb_groups"]
        if grps:
            grp_terms = " OR ".join(f'"{g.replace("https://www.facebook.com/groups/", "").replace("https://facebook.com/groups/", "").strip("/")}"' for g in grps[:8])
            base_qs.insert(0, {
                "id": "custom_fb_groups",
                "market": "EN",
                "label": "Nhóm Facebook Mục Tiêu",
                "query": f"site:facebook.com/groups ({grp_terms})",
                "hl": "en-US",
                "gl": "VN",
                "ceid": "VN:en",
            })
        wl["rss_queries"] = base_qs
    if rss_queries is not None and isinstance(rss_queries, list) and rss_queries:
        wl["rss_queries"] = rss_queries
    _save_json(MKT_WATCHLIST_FILE, wl)
    return wl


def _call_llm_text(prompt, temperature=0.55, json_mode=False, timeout_sec=20):
    """Gọi AI đa nhà cung cấp qua httpx: Gemini -> DeepSeek -> Groq để đảm bảo không rớt về rule_based trên Render."""
    try:
        import httpx
    except Exception:
        httpx = None

    def _post_json(url, payload_dict, headers_dict):
        if httpx is not None:
            with httpx.Client(timeout=timeout_sec) as client:
                r = client.post(url, json=payload_dict, headers=headers_dict)
                if r.status_code == 200:
                    return r.json()
                print(f"⚠️ LLM HTTP {r.status_code} ({url.split('/')[2]}): {r.text[:160]}")
                return None
        req = urllib.request.Request(
            url,
            data=json.dumps(payload_dict, ensure_ascii=False).encode("utf-8"),
            headers=headers_dict,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            return json.loads(resp.read().decode("utf-8"))

    # 1. Gemini
    gem_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or getattr(qa, "GEMINI_API_KEY", "") or "").strip()
    if gem_key:
        candidate_models = list(dict.fromkeys([
            m for m in (os.environ.get("GEMINI_MODEL", "").strip(), "gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash") if m
        ]))
        gen_cfg = {"temperature": temperature}
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        for model_name in candidate_models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={gem_key}"
            try:
                res = _post_json(url, {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen_cfg}, {"Content-Type": "application/json"})
                if res:
                    txt = res["candidates"][0]["content"]["parts"][0]["text"].strip()
                    if txt:
                        return txt, f"gemini:{model_name}"
            except Exception as e:
                print(f"⚠️ Gemini ({model_name}) lỗi: {e}")

    # 2. DeepSeek
    ds_key = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if ds_key:
        for dmodel in list(dict.fromkeys([m for m in (os.environ.get("DEEPSEEK_MODEL", "").strip(), "deepseek-chat") if m])):
            try:
                body = {"model": dmodel, "messages": [{"role": "user", "content": prompt}], "temperature": temperature}
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                res = _post_json("https://api.deepseek.com/chat/completions", body, {"Content-Type": "application/json", "Authorization": f"Bearer {ds_key}"})
                if res:
                    txt = res["choices"][0]["message"]["content"].strip()
                    if txt:
                        return txt, f"deepseek:{dmodel}"
            except Exception as e:
                print(f"⚠️ DeepSeek ({dmodel}) lỗi: {e}")

    # 3. Groq
    groq_raw = f"{os.environ.get('GROQ_API_KEYS', '')},{os.environ.get('GROQ_API_KEY', '')}"
    groq_keys = [k.strip() for k in groq_raw.split(",") if k.strip()]
    groq_models = list(dict.fromkeys([m for m in (os.environ.get("GROQ_MODEL", "").strip(), "llama-3.3-70b-versatile", "openai/gpt-oss-120b", "llama-3.1-8b-instant") if m]))
    for gkey in groq_keys[:3]:
        for gmodel in groq_models:
            try:
                body = {"model": gmodel, "messages": [{"role": "user", "content": prompt}], "temperature": temperature}
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                res = _post_json("https://api.groq.com/openai/v1/chat/completions", body, {"Content-Type": "application/json", "Authorization": f"Bearer {gkey}"})
                if res:
                    txt = res["choices"][0]["message"]["content"].strip()
                    if txt:
                        return txt, f"groq:{gmodel}"
            except Exception as e:
                print(f"⚠️ Groq ({gmodel}) lỗi: {e}")

    return "", "rule_based"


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


def _fetch_reddit_posts(item, max_items=6):
    """Đọc bài viết mới từ subreddit công khai qua Reddit JSON API."""
    sub = str(item.get("sub") or "VietNam").strip()
    q = urllib.parse.quote_plus(str(item.get("query") or "visa OR babysitter"))
    url = f"https://www.reddit.com/r/{urllib.parse.quote(sub)}/search.json?q={q}&restrict_sr=1&sort=new&t=week&limit={max_items}"
    req = urllib.request.Request(url, headers={"User-Agent": "EasyTrip-MarketRadar/2.0 (by /u/easytrip_monitor)"})
    posts = []
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        for child in (data.get("data") or {}).get("children", [])[:max_items]:
            d = child.get("data") or {}
            title = (d.get("title") or "").strip()
            selftext = (d.get("selftext") or "").strip()
            permalink = d.get("permalink") or ""
            created_utc = d.get("created_utc")
            ts = ""
            if created_utc:
                ts = datetime.datetime.fromtimestamp(float(created_utc), tz=VN_TZ).strftime("%Y-%m-%d %H:%M")
            if title:
                posts.append({
                    "market": item.get("market", "EN"),
                    "channel_type": "Reddit Community",
                    "source": f"r/{sub}",
                    "title": html.unescape(title)[:150],
                    "snippet": html.unescape(selftext)[:280],
                    "url": f"https://www.reddit.com{permalink}" if permalink else f"https://www.reddit.com/r/{sub}",
                    "published_at": ts,
                })
    except Exception as e:
        posts.append({
            "market": item.get("market", "EN"),
            "channel_type": "Error",
            "source": f"r/{sub}",
            "title": f"Lỗi đọc Reddit r/{sub}: {str(e)[:80]}",
            "snippet": "",
            "url": "",
            "published_at": _now_vn().strftime("%Y-%m-%d %H:%M"),
            "is_error": True,
        })
    return posts


def score_post_intent(post):
    """Chấm điểm ý định mua hàng (0-100) & gắn link UTM theo dịch vụ phù hợp."""
    text = f"{post.get('title', '')} {post.get('snippet', '')}".lower()
    score = 35
    category = "NEWS"
    service_slug = "visa"
    service_label = "EasyTrip Visa & Visa Run"

    if any(k in text for k in ("overstay", "expired", "quá hạn", "просроч", "만료", "逾期")):
        score = 95
        category = "OVERSTAY_URGENT"
        service_slug = "visa/?service=legal_overstay_support"
        service_label = "Hỗ trợ Overstay Khẩn cấp"
    elif any(k in text for k in ("fast track", "fasttrack", "airport", "immigration queue", "sân bay", "аэропорт", "공항", "快速通道")):
        score = 88
        category = "FAST_TRACK"
        service_slug = "visa/?service=fasttrack_vip"
        service_label = "VIP Airport Fast Track"
    elif any(k in text for k in ("babysitter", "nanny", "childcare", "bảo mẫu", "trông trẻ", "няня", "베이비시터", "保姆", "جليسة")):
        score = 86
        category = "BABYSITTER"
        service_slug = ""
        service_label = "Babysitter Vietnam"
    elif any(k in text for k in ("visa run", "moc bai", "mộc bài", "bo y", "bờ y", "lao bao", "huu nghi", "визаран", "비자런", "木牌")):
        score = 84
        category = "VISA_RUN"
        service_slug = "visa/"
        service_label = "Visa Run Xe Buýt / Limousine"
    elif any(k in text for k in ("e-visa", "evisa", "urgent", "1h", "4h", "е-виза", "이비자", "전자비자", "电子签", "فيزا")):
        score = 78
        category = "EVISA"
        service_slug = "visa/"
        service_label = "E-Visa Việt Nam Khẩn"
    elif any(k in text for k in ("?", "how", "where", "recommend", "need", "help", "giúp", "tư vấn", "посоветуйте", "подскажите", "추천")):
        score = 68

    mkt = str(post.get("market") or "EN").lower()
    lang_prefix = f"{mkt}/" if mkt in ("vi", "ru", "ko", "ar", "zh") else ""
    if service_slug == "":
        base = f"https://www.babysittervietnam.com/{lang_prefix}"
    elif service_slug.startswith("visa/?"):
        qs = service_slug.split("?", 1)[1]
        base = f"https://www.babysittervietnam.com/visa/{lang_prefix}?{qs}"
    else:
        base = f"https://www.babysittervietnam.com/visa/{lang_prefix}"
    sep = "&" if "?" in base else "?"
    src_slug = re.sub(r"[^a-z0-9]+", "_", str(post.get("source") or "community").lower()).strip("_")[:24] or "community"
    utm_link = f"{base}{sep}utm_source={src_slug}&utm_medium=comment_copilot&utm_campaign={category.lower()}"

    enriched = dict(post)
    enriched["intent_score"] = score
    enriched["intent_category"] = category
    enriched["recommended_service"] = service_label
    enriched["utm_link"] = utm_link
    enriched["post_hash"] = hashlib.sha1(f"{post.get('url', '')}|{post.get('title', '')[:80]}".encode("utf-8", errors="ignore")).hexdigest()[:12]
    return enriched


def _update_source_health(source_results):
    health = _load_json(MKT_HEALTH_FILE, {"sources": {}, "last_scan_at": ""})
    sources = health.setdefault("sources", {})
    now_s = _now_vn().strftime("%Y-%m-%d %H:%M:%S")
    for src_name, ok, err_msg, count in source_results:
        prev = sources.get(src_name, {"fail_streak": 0})
        if ok:
            sources[src_name] = {"ok": True, "fail_streak": 0, "last_ok": now_s, "last_count": count, "last_error": ""}
        else:
            sources[src_name] = {
                "ok": False,
                "fail_streak": int(prev.get("fail_streak", 0)) + 1,
                "last_ok": prev.get("last_ok", ""),
                "last_count": 0,
                "last_error": str(err_msg or "error")[:120],
                "last_fail": now_s,
            }
    health["last_scan_at"] = now_s
    _save_json(MKT_HEALTH_FILE, health)


def collect_market_updates(watchlist=None, max_per_source=5):
    """Quét song song đa nguồn (RSS, Facebook public mentions, Reddit, Telegram, Web) với ThreadPoolExecutor."""
    wl = watchlist or get_watchlist()
    health_snap = _load_json(MKT_HEALTH_FILE, {"sources": {}}).get("sources", {})

    tasks = []
    for q in wl.get("rss_queries", []):
        tasks.append(("rss", q.get("id") or q.get("label") or "rss", q))
    for rd in wl.get("reddit_subreddits", []):
        tasks.append(("reddit", f"r/{rd.get('sub', 'VietNam')}", rd))
    for ch in wl.get("telegram_public_channels", []):
        tasks.append(("tg", f"@{ch}", ch))
    for site in wl.get("competitor_websites", []):
        tasks.append(("web", str(site), site))

    def _run_one(kind, src_name, arg):
        # Circuit breaker: bỏ qua tạm nếu nguồn lỗi liên tiếp >= 5 lần (tự hồi khi reset health)
        if int((health_snap.get(src_name) or {}).get("fail_streak", 0)) >= 5:
            return src_name, False, "Circuit breaker (5+ lỗi liên tiếp)", []
        try:
            if kind == "rss":
                res = _fetch_google_news_rss(arg, max_items=max_per_source)
            elif kind == "reddit":
                res = _fetch_reddit_posts(arg, max_items=max_per_source)
            elif kind == "tg":
                res = _fetch_public_telegram_channel(arg, max_items=max_per_source)
            else:
                res = _fetch_competitor_website(arg, max_items=min(4, max_per_source))
            errs = [x for x in res if x.get("is_error")]
            clean = [x for x in res if not x.get("is_error")]
            if errs and not clean:
                return src_name, False, errs[0].get("title", "error"), []
            return src_name, True, "", clean
        except Exception as e:
            return src_name, False, str(e), []

    raw_items = []
    source_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futs = [pool.submit(_run_one, k, s, a) for k, s, a in tasks]
        for fut in concurrent.futures.as_completed(futs):
            src_name, ok, err_msg, clean = fut.result()
            source_results.append((src_name, ok, err_msg, len(clean)))
            raw_items.extend(clean)

    _update_source_health(source_results)

    # Khử trùng lặp theo hash URL + tiêu đề, sau đó chấm điểm Intent giảm dần
    seen_hashes = set()
    scored = []
    for item in raw_items:
        enr = score_post_intent(item)
        if enr["post_hash"] not in seen_hashes:
            seen_hashes.add(enr["post_hash"])
            scored.append(enr)
    scored.sort(key=lambda x: (-int(x.get("intent_score", 0)), x.get("published_at", "")))
    return scored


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
    obj_counts = Counter()
    obj_labels = {code: label for code, label, _ in OBJECTION_RULES}
    hour_counts = Counter()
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
            for ocode, _, okws in OBJECTION_RULES:
                if any(k in txt_l for k in okws):
                    obj_counts[ocode] += 1
            m_hr = re.search(r"(?:\s|T)(\d{2}):\d{2}", str(created_at or ""))
            if m_hr:
                hour_counts[f"{m_hr.group(1)}:00"] += 1
            if len(recent_questions) < 60 and len(txt) >= 8:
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
    objections = [
        {"code": code, "label": obj_labels[code], "count": cnt}
        for code, cnt in obj_counts.most_common()
    ]
    peak_hours = [{"hour": h, "count": cnt} for h, cnt in hour_counts.most_common(4)]
    languages = [{"lang": lg.upper(), "customers": cnt} for lg, cnt in lang_rows]

    top_t = topics[0]["label"] if topics else "Chưa rõ"
    top_o = objections[0]["label"] if objections else "Chưa ghi nhận rào cản lớn"
    conversion_insights = {
        "top_demand": top_t,
        "top_objection": top_o,
        "peak_hours": peak_hours,
        "recommended_studio_angle": f"Tập trung giải quyết '{top_o}' và đẩy mạnh ưu đãi cho chủ đề '{top_t}' vào khung giờ vàng.",
    }

    return {
        "available": True,
        "sla_summary": sla_report.get("summary", {}),
        "by_platform": sla_report.get("by_platform", []),
        "topics": topics,
        "objections": objections,
        "peak_hours": peak_hours,
        "conversion_insights": conversion_insights,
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
    copilot_items = sync_comment_copilot_from_posts(posts)
    hot_leads_count = sum(1 for c in copilot_items if int(c.get("intent_score", 0)) >= 80)

    todo_count = sum(1 for t in strategy["marketing_tasks"] if t.get("status") != "DONE")
    report = {
        "generated_at": _now_vn().strftime("%Y-%m-%d %H:%M:%S"),
        "date": _now_vn().strftime("%Y-%m-%d"),
        "slot": slot_label,
        "schedule_slots": list(MARKETING_SCHEDULE_SLOTS),
        "summary": {
            "market_posts_count": len(posts),
            "hot_leads_count": hot_leads_count,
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
        "source_health": _load_json(MKT_HEALTH_FILE, {"sources": {}}).get("sources", {}),
    }
    _save_json(MKT_SNAPSHOT_FILE, report)
    return report


# ==============================================================================
# 5. COMMENT COPILOT & 1-CLICK COMMUNITY CAPTURE (FB GROUPS / REDDIT / TG)
# ==============================================================================

def _build_fallback_comments(post):
    """Sinh 3 mẫu bình luận tự nhiên theo ngôn ngữ & dịch vụ (không spam, giải đáp trước + CTA UTM)."""
    mkt = str(post.get("market") or "EN").upper()
    cat = str(post.get("intent_category") or "VISA_RUN")
    utm = str(post.get("utm_link") or "https://www.babysittervietnam.com/visa/")

    if mkt == "RU":
        if cat == "BABYSITTER":
            return [
                f"Если нужна проверенная няня в Нячанге или Дананге (есть русскоговорящая поддержка, без экранов для детей), посмотрите варианты здесь: {utm}",
                f"Мы пользовались Babysitter Vietnam — всё прозрачно по часам и официально. Можно рассчитать стоимость тут: {utm}",
            ]
        return [
            f"По визарану (Бо И / Мок Бай / Лао Бао) сейчас удобнее всего ехать слип-басом или ВИП-трансфером с готовой eVisa Камбоджи. Подробное расписание и цены: {utm}",
            f"Если нужно срочно продлить визу или сделать e-Visa за 1–4 часа без скрытых доплат, посмотрите актуальные условия на {utm}",
        ]
    if mkt == "KO":
        if cat == "BABYSITTER":
            return [
                f"베트남 여행 중 검증된 베이비시터가 필요하시면 Babysitter Vietnam을 확인해 보세요 (투명한 시간당 요금, 스크린 프리 케어): {utm}",
                f"아이 돌봄 서비스 예약 및 카카오톡 상담은 여기서 바로 확인 가능합니다: {utm}",
            ]
        return [
            f"베트남 비자런이나 긴급 전자비자(1~4시간), 공항 패스트트랙이 필요하시면 투명한 정찰제 안내를 여기서 확인해 보세요: {utm}",
            f"일정과 출입국 규정이 자주 바뀌니 출발 전 최신 조건을 먼저 확인하시는 걸 추천드립니다: {utm}",
        ]
    if mkt == "AR":
        return [
            f"إذا كنت تبحث عن خدمة فيزا سريعة أو استقبال VIP في المطار أو جليسة أطفال موثوقة في فيتنام، يمكنك الاطلاع على التفاصيل والأسعار الواضحة هنا: {utm}",
            f"للمساعدة الفورية في إجراءات التأشيرة أو الفاست تراك في فيتنام بدون رسوم مخفية: {utm}",
        ]
    if mkt == "ZH":
        return [
            f"如果需要加急办理越南电子签（1-4小时）或木牌/老挝边境签证巴士，可以在这里查看透明报价和班次：{utm}",
            f"机场VIP快速通道或越南持证保姆服务也可以在这里直接预约中文/英文客服：{utm}",
        ]
    if mkt == "VI":
        return [
            f"Nếu bạn đang cần hỗ trợ E-Visa khẩn (1h–4h), Visa Run cửa khẩu hoặc xử lý quá hạn đúng quy định NĐ 282/2025, có thể xem bảng giá minh bạch tại: {utm}",
            f"Bên mình có sẵn xe tuyến Mộc Bài / Bờ Y / Lao Bảo / Hữu Nghị và dịch vụ Bảo mẫu Babysitter Vietnam, bạn tham khảo chi tiết ở đây nhé: {utm}",
        ]
    # Default EN
    if cat == "BABYSITTER":
        return [
            f"If you're looking for a vetted, screen-free babysitter in Vietnam (transparent hourly rates, English-speaking support), you can check availability & calculate rates here: {utm}",
            f"Happy to share a reliable local option — Babysitter Vietnam handles hotel/villa childcare with clear pricing and instant booking: {utm}",
        ]
    if cat == "OVERSTAY_URGENT":
        return [
            f"Overstay rules under Decree 282/2025 are strict — best to prepare your entry/residence records right away before going to Immigration. You can submit an urgent check here: {utm}",
            f"If you need fast legal guidance for a Vietnam visa overstay or urgent exit clearance, check the checklist here: {utm}",
        ]
    if cat == "FAST_TRACK":
        return [
            f"Airport immigration queues can be long during peak hours — VIP Fast Track gets you through in minutes with meet-and-greet at the gate. Details & transparent pricing: {utm}",
            f"You can book Vietnam Airport Fast Track (SGN / HAN / DAD / CXR) directly online with zero hidden fees here: {utm}",
        ]
    return [
        f"For a smooth border run (Moc Bai / Bo Y / Lao Bao / Huu Nghi) or urgent 1h–4h Vietnam e-Visa, you can check exact schedules and transparent all-in pricing here: {utm}",
        f"Just make sure your passport has 6+ months validity and check whether Cambodia/Laos eVisa is included in your bus package — full guide & booking: {utm}",
    ]


def generate_comment_suggestions(post, use_ai=False):
    """Tạo gợi ý bình luận (dùng Gemini khi capture thủ công hoặc bài cực nóng, fallback nhanh cho batch)."""
    fallback = _build_fallback_comments(post)
    if not use_ai:
        return fallback
    api_key = os.environ.get("GEMINI_API_KEY", qa.GEMINI_API_KEY).strip()
    if not api_key:
        return fallback
    utm = str(post.get("utm_link") or "https://www.babysittervietnam.com/visa/")
    mkt = str(post.get("market") or "EN").upper()
    prompt = (
        f"Bạn là chuyên gia tư vấn cộng đồng của EasyTrip & Babysitter Vietnam. "
        f"Hãy viết 2 mẫu bình luận ngắn (mỗi mẫu 2-3 câu, tự nhiên, hữu ích, KHÔNG giống spam quảng cáo) bằng ngôn ngữ {mkt} "
        f"để trả lời bài viết sau và khéo léo gắn link {utm} ở cuối.\n"
        f"Tiêu đề: {post.get('title', '')}\nNội dung: {post.get('snippet', '')}\n"
        'Trả về DUY NHẤT JSON: {"comments": ["mẫu 1", "mẫu 2"]}'
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    try:
        model_name = os.environ.get("GEMINI_MODEL", "").strip() or "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=12) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        txt = res["candidates"][0]["content"]["parts"][0]["text"].strip()
        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.DOTALL)
        parsed = json.loads(txt)
        comments = [str(c).strip() for c in (parsed.get("comments") or []) if str(c).strip()]
        if comments:
            return comments[:3]
    except Exception:
        pass
    return fallback


def get_comment_copilot_list():
    items = _load_json(MKT_COMMENTS_FILE, [])
    return items if isinstance(items, list) else []


def sync_comment_copilot_from_posts(posts):
    """Đồng bộ top bài viết có Intent >= 65 vào hàng đợi Comment Copilot (giữ nguyên trạng thái đã xử lý)."""
    existing = get_comment_copilot_list()
    by_hash = {x.get("post_hash"): x for x in existing if x.get("post_hash")}
    now_s = _now_vn().strftime("%Y-%m-%d %H:%M:%S")

    for p in posts:
        if int(p.get("intent_score", 0)) < 55:
            continue
        ph = p.get("post_hash")
        if not ph:
            continue
        if ph in by_hash:
            continue
        by_hash[ph] = {
            "id": f"cmt_{ph}",
            "post_hash": ph,
            "market": p.get("market", "EN"),
            "source": p.get("source", ""),
            "channel_type": p.get("channel_type", "Community"),
            "title": p.get("title", ""),
            "snippet": p.get("snippet", ""),
            "url": p.get("url", ""),
            "published_at": p.get("published_at", now_s),
            "intent_score": p.get("intent_score", 70),
            "intent_category": p.get("intent_category", "VISA_RUN"),
            "recommended_service": p.get("recommended_service", ""),
            "utm_link": p.get("utm_link", ""),
            "suggested_comments": generate_comment_suggestions(p, use_ai=False),
            "status": "NEW",
            "captured_at": now_s,
            "updated_at": now_s,
        }

    merged = list(by_hash.values())
    merged.sort(key=lambda x: (0 if x.get("status") == "NEW" else 1, -int(x.get("intent_score", 0)), x.get("captured_at", "")), reverse=False)
    merged = merged[:80]
    _save_json(MKT_COMMENTS_FILE, merged)
    return merged


def capture_community_post(title="", text="", url="", source="Facebook Group", market="EN", use_ai=True):
    """Tiếp nhận bài viết/bình luận từ Chrome Bookmarklet hoặc nhân viên dán thủ công để AI chấm điểm & gợi ý bình luận."""
    clean_title = str(title or "").strip()[:180]
    clean_text = str(text or "").strip()[:1200]
    clean_url = str(url or "").strip()[:500]
    if not clean_title and clean_text:
        clean_title = clean_text[:120]
    if not clean_title:
        return {"ok": False, "error": "Thiếu nội dung bài viết"}

    # Tự nhận diện ngôn ngữ nếu không truyền rõ
    sample = f"{clean_title} {clean_text}"
    if not market or market == "AUTO":
        if re.search(r"[А-Яа-яЁё]", sample):
            market = "RU"
        elif re.search(r"[가-힣]", sample):
            market = "KO"
        elif re.search(r"[\u0600-\u06FF]", sample):
            market = "AR"
        elif re.search(r"[\u4e00-\u9fff]", sample):
            market = "ZH"
        elif re.search(r"[àáạảãâầấậẩẫăằắặẳẵđ]", sample.lower()):
            market = "VI"
        else:
            market = "EN"

    now_s = _now_vn().strftime("%Y-%m-%d %H:%M:%S")
    raw_post = {
        "market": market.upper(),
        "channel_type": "FB Group / Capture",
        "source": str(source or "Facebook Group").strip()[:60],
        "title": clean_title,
        "snippet": clean_text[:300],
        "url": clean_url,
        "published_at": now_s,
    }
    scored = score_post_intent(raw_post)
    suggestions = generate_comment_suggestions(scored, use_ai=use_ai)

    item = {
        "id": f"cmt_{scored['post_hash']}",
        "post_hash": scored["post_hash"],
        "market": scored["market"],
        "source": scored["source"],
        "channel_type": scored["channel_type"],
        "title": scored["title"],
        "snippet": scored["snippet"],
        "url": scored["url"],
        "published_at": now_s,
        "intent_score": scored["intent_score"],
        "intent_category": scored["intent_category"],
        "recommended_service": scored["recommended_service"],
        "utm_link": scored["utm_link"],
        "suggested_comments": suggestions,
        "status": "NEW",
        "captured_at": now_s,
        "updated_at": now_s,
    }

    existing = get_comment_copilot_list()
    existing = [x for x in existing if x.get("post_hash") != item["post_hash"]]
    existing.insert(0, item)
    _save_json(MKT_COMMENTS_FILE, existing[:80])

    # Bắn cảnh báo nóng qua Telegram nếu Intent >= 85
    if int(item["intent_score"]) >= 85:
        try:
            tg_msg = (
                f"🔥 HOT LEAD CỘNG ĐỒNG ({item['intent_score']}/100 · {item['market']})\n"
                f"📌 Nguồn: {item['source']}\n"
                f"💬 {item['title']}\n"
                f"🎯 Gợi ý dịch vụ: {item['recommended_service']}\n"
                f"🔗 Bài gốc: {item['url'] or 'Chưa có link'}\n"
                f"👉 Vào {qa.PUBLIC_BASE_URL}/marketing để copy bình luận UTM!"
            )
            mkt_chat_id = os.environ.get("MARKETING_TELEGRAM_CHAT_ID", MARKETING_TELEGRAM_CHAT_ID).strip()
            mkt_topic_id = os.environ.get("MARKETING_TELEGRAM_TOPIC_ID", MARKETING_TELEGRAM_TOPIC_ID).strip()
            qa.send_telegram_message(tg_msg[:3900], chat_id=mkt_chat_id, topic_id=mkt_topic_id)
        except Exception:
            pass

    return {"ok": True, "item": item}


def update_comment_status(comment_id, status="COMMENTED"):
    norm = str(status or "COMMENTED").upper()
    if norm not in ("NEW", "COMMENTED", "REPLIED", "CONVERTED", "IGNORED"):
        norm = "COMMENTED"
    items = get_comment_copilot_list()
    updated = None
    now_s = _now_vn().strftime("%Y-%m-%d %H:%M:%S")
    for it in items:
        if it.get("id") == comment_id:
            it["status"] = norm
            it["updated_at"] = now_s
            updated = it
            break
    if updated:
        _save_json(MKT_COMMENTS_FILE, items)
    return updated


def compose_marketing_message(prompt_text="", market="AUTO", channel="Facebook / Telegram / Zalo", service="AUTO"):
    """AI soạn mẫu tin nhắn / thông báo gửi khách hàng chuẩn cấu trúc content MXH + luôn kèm link web chính thức."""
    req_txt = str(prompt_text or "").strip()
    if not req_txt:
        return {"ok": False, "error": "Vui lòng nhập yêu cầu cần AI soạn."}

    mkt = str(market or "AUTO").strip().upper()
    if mkt == "AUTO":
        if re.search(r"[А-Яа-яЁё]", req_txt):
            mkt = "RU"
        elif re.search(r"[가-힣]", req_txt):
            mkt = "KO"
        elif re.search(r"[\u0600-\u06FF]", req_txt):
            mkt = "AR"
        elif re.search(r"[\u4e00-\u9fff]", req_txt):
            mkt = "ZH"
        elif re.search(r"[àáạảãâầấậẩẫăằắặẳẵđ]", req_txt.lower()):
            mkt = "VI"
        else:
            mkt = "EN"

    lang_slug = f"{mkt.lower()}/" if mkt in ("VI", "RU", "KO", "AR", "ZH") else ""
    svc = str(service or "AUTO").strip().upper()
    low = req_txt.lower()
    if svc == "AUTO":
        if any(k in low for k in ("babysitter", "nanny", "bảo mẫu", "trông trẻ", "няня", "베이비시터", "保姆", "جليسة")):
            svc = "BABYSITTER"
        elif any(k in low for k in ("overstay", "quá hạn", "nđ 282", "nghị định 282", "просроч", "만료")):
            svc = "OVERSTAY"
        elif any(k in low for k in ("fast track", "fasttrack", "sân bay", "аэропорт", "공항")):
            svc = "FAST_TRACK"
        else:
            svc = "VISA"

    if svc == "BABYSITTER":
        base_url = f"https://www.babysittervietnam.com/{lang_slug}"
        svc_name = "Babysitter Vietnam"
    elif svc == "OVERSTAY":
        base_url = f"https://www.babysittervietnam.com/visa/{lang_slug}?service=legal_overstay_support"
        svc_name = "Hỗ trợ Overstay Khẩn cấp"
    elif svc == "FAST_TRACK":
        base_url = f"https://www.babysittervietnam.com/visa/{lang_slug}?service=fasttrack_vip"
        svc_name = "VIP Airport Fast Track"
    else:
        base_url = f"https://www.babysittervietnam.com/visa/{lang_slug}"
        svc_name = "EasyTrip Visa & Visa Run"

    sep = "&" if "?" in base_url else "?"
    ch_slug = re.sub(r"[^a-z0-9]+", "_", str(channel or "social").lower()).strip("_")[:20] or "social"
    website_url = f"{base_url}{sep}utm_source={ch_slug}&utm_medium=ai_composer&utm_campaign={svc.lower()}"

    lang_names = {
        "VI": "Tiếng Việt",
        "EN": "English",
        "RU": "Russian (Русский)",
        "KO": "Korean (한국어)",
        "AR": "Arabic (العربية)",
        "ZH": "Simplified Chinese (简体中文)",
    }
    target_lang_name = lang_names.get(mkt, "Tiếng Việt")

    ai_prompt = (
        f"Bạn là người sáng tạo nội dung tự do cho Babysitter Vietnam & Easy Trip & Visa.\n"
        f"Hãy viết bằng ngôn ngữ: {target_lang_name} (cho kênh {channel}).\n"
        f"Yêu cầu từ người dùng: {req_txt}\n\n"
        f"Hãy tự do sáng tạo một nội dung thật hay, tự nhiên, giàu cảm xúc, đúng ngữ cảnh như người thật viết — "
        f"không cần tuân theo khuôn mẫu cứng nhắc hay khẩu hiệu bán hàng sáo rỗng. "
        f"Cuối bài khéo léo đính kèm link trang web chính thức: {website_url}"
    )

    content, engine = _call_llm_text(ai_prompt, temperature=0.85, json_mode=False, timeout_sec=22)

    if not content:
        if mkt == "VI":
            content = (
                f"✨ {req_txt.splitlines()[0][:110]}\n\n"
                f"{req_txt}\n\n"
                f"Trân trọng cảm ơn quý khách đã luôn tin tưởng và đồng hành cùng {svc_name}. "
                f"Chúng tôi cam kết tiếp tục mang đến trải nghiệm an tâm, tận tâm và minh bạch nhất trong từng hành trình sắp tới.\n\n"
                f"👉 Xem thông tin & đặt dịch vụ chính thức tại: {website_url}\n\n"
                f"#BabysitterVietnam #EasyTripVisa #NhaTrang #DaNang #VietnamTravel"
            )
        else:
            content = (
                f"✨ {req_txt.splitlines()[0][:110]}\n\n"
                f"{req_txt}\n\n"
                f"Thank you for trusting {svc_name}. We are always here 24/7 to support you and your family in Vietnam.\n\n"
                f"👉 Official details & booking: {website_url}\n\n"
                f"#BabysitterVietnam #EasyTripVisa #VietnamTravel"
            )
    elif website_url not in content:
        content = f"{content}\n\n👉 {website_url}"

    return {
        "ok": True,
        "market": mkt,
        "channel": channel,
        "service": svc_name,
        "website_url": website_url,
        "engine": engine,
        "content": content,
    }


def translate_marketing_ui_data(target_lang="ko"):
    """Dịch toàn bộ dữ liệu động (Gaps, Strategy, Tasks, Health, AI Brand) sang tiếng Hàn/Ả Rập thuần 100%, có cache theo hash."""
    lang = str(target_lang or "").strip().lower()
    if lang not in ("ko", "ar"):
        return {"ok": True, "lang": lang, "translations": {}}

    cache_file = OUT_DIR / f"mkt_i18n_cache_{lang}.json"
    cache = _load_json(cache_file, {})
    if not isinstance(cache, dict):
        cache = {}

    strings = set()
    snap = get_latest_marketing_report(auto_generate=False, refresh_chat=False) or {}
    st = snap.get("strategy") or {}
    for r in st.get("management_recommendations", []):
        for k in ("title", "action", "expected_impact"):
            if r.get(k): strings.add(str(r[k]).strip())
    for c in st.get("competitor_moves", []):
        for k in ("segment", "observation", "counter_move"):
            if c.get(k): strings.add(str(c[k]).strip())
    for a in st.get("market_alerts", []):
        for k in ("headline", "impact"):
            if a.get(k): strings.add(str(a[k]).strip())
    for t in st.get("marketing_tasks", []):
        if t.get("title"): strings.add(str(t["title"]).strip())
    for p in snap.get("market_posts", []):
        if p.get("recommended_service"): strings.add(str(p["recommended_service"]).strip())

    studio_file = OUT_DIR / "marketing_posts_studio.json"
    studio = _load_json(studio_file, {})
    for g in studio.get("gaps", []):
        for k in ("issue", "fix", "channel"):
            if g.get(k): strings.add(str(g[k]).strip())
    for p in studio.get("posts", []):
        for k in ("gap_addressed", "vi_summary"):
            if p.get(k): strings.add(str(p[k]).strip())

    ai_file = OUT_DIR / "ai_brand_audit.json"
    ai_rep = _load_json(ai_file, {})
    for c in ai_rep.get("checks", []):
        for k in ("name", "detail"):
            if c.get(k): strings.add(str(c[k]).strip())
    for rec in ai_rep.get("recommendations", []):
        if rec: strings.add(str(rec).strip())
    if ai_rep.get("summary_line"):
        strings.add(str(ai_rep["summary_line"]).strip())

    try:
        import marketing_self_heal as mkt_heal
        h_rep = mkt_heal.run_self_heal(auto_fix=False)
        for c in h_rep.get("checks", []):
            for k in ("name", "detail"):
                if c.get(k): strings.add(str(c[k]).strip())
    except Exception:
        pass

    missing = [s for s in strings if s and s not in cache]
    if missing:
        lang_full = "100% pure natural Korean (한국어, no Vietnamese/English words except brand names Babysitter Vietnam/EasyTrip and URLs)" if lang == "ko" else "100% pure natural Arabic (العربية, no Vietnamese/English words except brand names Babysitter Vietnam/EasyTrip and URLs)"
        for i in range(0, len(missing), 30):
            batch = missing[i:i + 30]
            numbered = {str(idx): txt for idx, txt in enumerate(batch)}
            prompt = (
                f"Translate every value in this JSON object from Vietnamese into {lang_full}.\n"
                "Return ONLY a valid JSON object with the exact same numeric string keys.\n"
                f"{json.dumps(numbered, ensure_ascii=False)}"
            )
            raw_out, _ = _call_llm_text(prompt, temperature=0.1, json_mode=True, timeout_sec=25)
            if raw_out:
                try:
                    raw_out = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_out, flags=re.DOTALL)
                    parsed = json.loads(raw_out)
                    if isinstance(parsed, dict):
                        for idx, orig in enumerate(batch):
                            tr = str(parsed.get(str(idx)) or "").strip()
                            if tr:
                                cache[orig] = tr
                except Exception:
                    pass
        _save_json(cache_file, cache)

    result_map = {s: cache[s] for s in strings if s in cache}
    return {"ok": True, "lang": lang, "translations": result_map}


def get_latest_marketing_report(auto_generate=True, refresh_chat=True):
    snap = _load_json(MKT_SNAPSHOT_FILE, None)
    if snap and isinstance(snap, dict):
        # Luôn đồng bộ trạng thái tick mới nhất cho task
        if isinstance(snap.get("strategy", {}).get("marketing_tasks"), list):
            snap["strategy"]["marketing_tasks"] = _merge_task_statuses(snap["strategy"]["marketing_tasks"])
            snap["summary"]["pending_tasks_count"] = sum(
                1 for t in snap["strategy"]["marketing_tasks"] if t.get("status") != "DONE"
            )
        # Luôn làm mới tín hiệu hội thoại thực tế từ easytrip_chat.db (tránh bị kẹt "Chưa có dữ liệu" từ snapshot cũ)
        if refresh_chat:
            live_chat = analyze_customer_chat_signals()
            if live_chat.get("available"):
                snap["chat_signals"] = live_chat
                if isinstance(snap.get("summary"), dict):
                    snap["summary"]["top_customer_topic"] = (
                        live_chat["topics"][0]["label"] if live_chat.get("topics") else snap["summary"].get("top_customer_topic", "Chưa có dữ liệu")
                    )
        snap["watchlist"] = get_watchlist()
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
    """Tự động quét thị trường & nhắc việc Marketing 2 lần/ngày (14:00 & 22:00) + tự động quét Săn Khách mỗi 30 phút."""
    global _MKT_SCHEDULER_STARTED
    if _MKT_SCHEDULER_STARTED:
        return
    enabled = os.environ.get("ENABLE_MARKETING_RADAR", "true").strip().lower() in ("1", "true", "yes", "on")
    if not enabled:
        print("ℹ️ Marketing Radar Scheduler đang tắt (ENABLE_MARKETING_RADAR=false).")
        return

    _MKT_SCHEDULER_STARTED = True
    auto_mins = max(10, int(os.environ.get("MARKETING_AUTO_SCAN_MINUTES", "30") or "30"))

    def _loop():
        print(f"📣 EasyTrip Marketing Radar đã kích hoạt: Ca {', '.join(MARKETING_SCHEDULE_SLOTS)} + Tự động săn khách mỗi {auto_mins} phút")
        last_auto_ts = 0.0
        while True:
            try:
                now_ts = time.time()
                hhmm = _now_vn().strftime("%H:%M")
                if hhmm in MARKETING_SCHEDULE_SLOTS:
                    res = send_marketing_telegram_brief(dry_run=False, force=False, slot_label=hhmm)
                    if not res.get("skipped"):
                        print(f"📨 [Marketing Radar {hhmm}] ok={res.get('ok')} result={res.get('telegram_result')}")
                elif (now_ts - last_auto_ts) >= (auto_mins * 60):
                    last_auto_ts = now_ts
                    run_marketing_intelligence(use_ai=False, slot_label="AUTO_RADAR")
            except Exception as e:
                print(f"⚠️ Lỗi Marketing Radar Scheduler: {e}")
            time.sleep(45)

    t = threading.Thread(target=_loop, name="marketing-radar-scheduler", daemon=True)
    t.start()
