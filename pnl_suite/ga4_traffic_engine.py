"""
GA4 & First-Party Web Traffic Analytics Engine for EasyTrip Visa & Babysitter Vietnam
-----------------------------------------------------------------------------------
- Nếu đã cấu hình GA4_PROPERTY_ID_VISA / GA4_PROPERTY_ID_BABYSITTER + GA4_SERVICE_ACCOUNT_JSON:
  tự động kéo số liệu 30 ngày gần nhất từ Google Analytics 4 Data API v1beta.
- Song song ghi nhận First-Party Telemetry qua POST /api/public/track-visit vào SQLite
  để 2 biểu đồ hình tròn (EasyTrip Visa & Bảo mẫu) hoạt động real-time ngay cả trước khi gắn mã G4A.
"""

import datetime
import json
import os
import pathlib
import sqlite3
import urllib.request

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))


def _resolve_db_path() -> str:
    env_db = os.getenv("DATABASE_PATH", "").strip()
    if env_db:
        return env_db
    return str(pathlib.Path(__file__).resolve().parent.parent / "easytrip_chat.db")


def _ensure_table(con: sqlite3.Connection) -> None:
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS web_traffic_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            site TEXT NOT NULL,
            host TEXT,
            path TEXT,
            source_bucket TEXT NOT NULL,
            raw_source TEXT,
            device TEXT NOT NULL,
            lang TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    con.execute("CREATE INDEX IF NOT EXISTS idx_web_traffic_site_dt ON web_traffic_events(site, created_at)")


def classify_source(host: str, referrer: str, utm_source: str = "", utm_medium: str = "") -> str:
    h = (host or "").lower()
    ref = (referrer or "").lower()
    u = (utm_source or "").lower()
    joined = f"{u} {utm_medium or ''} {ref}"

    if any(k in joined for k in ("chatgpt", "openai", "gemini", "bard", "perplexity", "grok", "x.ai", "claude", "anthropic", "copilot.microsoft")):
        return "AI (ChatGPT / Gemini / Grok)"
    if any(k in joined for k in ("facebook", "fb.", "fbclid", "instagram", "ig.", "l.instagram", "meta", "threads")):
        return "Meta (Facebook / Instagram)"
    if any(k in joined for k in ("t.me", "telegram", "zalo", "zalo.me")):
        return "Telegram / Zalo"
    if any(k in joined for k in ("google.", "bing.", "yahoo.", "duckduckgo", "yandex", "naver", "baidu")):
        return "Google / Search"
    if "easytripvisa.com" in ref or "easytripvisa.com" in h:
        return "easytripvisa.com"
    if "babysittervietnam.com" in ref or "babysittervietnam.com" in h:
        return "babysittervietnam.com/visa" if "/visa" in ref or "/visa" in h else "babysittervietnam.com"
    if ref and not ref.startswith("http://127.0.0.1") and not ref.startswith("http://localhost"):
        return "Nguồn giới thiệu khác"
    return "Direct (Truy cập trực tiếp)"


def classify_device(ua: str, hint_device: str = "") -> str:
    d = (hint_device or "").strip().lower()
    if d in ("mobile", "desktop", "tablet"):
        return d.capitalize()
    u = (ua or "").lower()
    if any(k in u for k in ("ipad", "tablet")):
        return "Tablet"
    if any(k in u for k in ("iphone", "android", "mobile", "phone")):
        return "Mobile"
    return "Desktop"


def record_visit(site: str, host: str = "", path: str = "", referrer: str = "", utm_source: str = "", utm_medium: str = "", user_agent: str = "", device_hint: str = "", lang: str = "") -> dict:
    s_clean = "visa" if str(site).lower() == "visa" or "/visa" in (path or "").lower() else "babysitter"
    src_bucket = classify_source(host, referrer, utm_source, utm_medium)
    dev = classify_device(user_agent, device_hint)
    now_str = datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")
    raw_src = (utm_source or referrer or host or "direct")[:180]
    db_path = _resolve_db_path()
    pathlib.Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path, timeout=5)
    try:
        _ensure_table(con)
        con.execute(
            "INSERT INTO web_traffic_events(site, host, path, source_bucket, raw_source, device, lang, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (s_clean, (host or "")[:120], (path or "")[:160], src_bucket, raw_src, dev, (lang or "")[:12], now_str),
        )
        con.commit()
    finally:
        con.close()
    return {"ok": True, "site": s_clean, "source": src_bucket, "device": dev}


def _query_ga4_property(property_id: str, sa_info: dict, site_kind: str) -> dict:
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request

    creds = service_account.Credentials.from_service_account_info(
        sa_info,
        scopes=["https://www.googleapis.com/auth/analytics.readonly"],
    )
    creds.refresh(Request())
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
    body = {
        "dateRanges": [{"startDate": "30daysAgo", "endDate": "today"}],
        "dimensions": [
            {"name": "hostName"},
            {"name": "sessionSource"},
            {"name": "sessionMedium"},
            {"name": "deviceCategory"},
        ],
        "metrics": [{"name": "sessions"}],
        "limit": 250,
    }
    if site_kind == "visa":
        body["dimensionFilter"] = {
            "orGroup": {
                "expressions": [
                    {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "BEGINS_WITH", "value": "/visa"}}},
                    {"filter": {"fieldName": "hostName", "stringFilter": {"matchType": "CONTAINS", "value": "easytripvisa"}}},
                    {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/english"}}},
                    {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/russian"}}},
                    {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/korean"}}},
                    {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/arabic"}}},
                ]
            }
        }
    else:
        body["dimensionFilter"] = {
            "andGroup": {
                "expressions": [
                    {"notExpression": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "BEGINS_WITH", "value": "/visa"}}}},
                    {"notExpression": {"filter": {"fieldName": "hostName", "stringFilter": {"matchType": "CONTAINS", "value": "easytripvisa"}}}},
                    {"notExpression": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/english"}}}},
                    {"notExpression": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/russian"}}}},
                    {"notExpression": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/korean"}}}},
                    {"notExpression": {"filter": {"fieldName": "pagePath", "stringFilter": {"matchType": "EXACT", "value": "/arabic"}}}},
                ]
            }
        }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        res = json.loads(r.read().decode("utf-8"))

    sources = {}
    devices = {}
    total = 0
    for row in res.get("rows") or []:
        dims = [d.get("value", "") for d in (row.get("dimensionValues") or [])]
        host, s_src, s_med, dev = (dims + ["", "", "", ""])[:4]
        cnt = int((row.get("metricValues") or [{}])[0].get("value") or 0)
        bucket = classify_source(host, "", s_src, s_med)
        if bucket == "Direct (Truy cập trực tiếp)" and host:
            if "easytripvisa" in host.lower():
                bucket = "easytripvisa.com"
            elif "babysittervietnam" in host.lower():
                bucket = "babysittervietnam.com/visa" if site_kind == "visa" else "babysittervietnam.com"
        sources[bucket] = sources.get(bucket, 0) + cnt
        dev_c = (dev or "Desktop").capitalize()
        devices[dev_c] = devices.get(dev_c, 0) + cnt
        total += cnt

    top_countries = []
    top_pages = []
    try:
        for dim_name, target_list, lim in (("country", top_countries, 6), ("pagePath", top_pages, 6)):
            b2 = {
                "dateRanges": [{"startDate": "30daysAgo", "endDate": "today"}],
                "dimensions": [{"name": dim_name}],
                "metrics": [{"name": "sessions"}],
                "dimensionFilter": body["dimensionFilter"],
                "orderBys": [{"metric": {"metricName": "sessions"}, "desc": True}],
                "limit": lim,
            }
            req2 = urllib.request.Request(
                url,
                data=json.dumps(b2).encode("utf-8"),
                headers={"Authorization": f"Bearer {creds.token}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req2, timeout=10) as r2:
                res2 = json.loads(r2.read().decode("utf-8"))
            for rw in res2.get("rows") or []:
                lbl = ((rw.get("dimensionValues") or [{}])[0].get("value") or "").strip() or "(unknown)"
                val = int((rw.get("metricValues") or [{}])[0].get("value") or 0)
                if val > 0:
                    target_list.append({"label": lbl, "count": val})
    except Exception:
        pass

    return {
        "data_mode": "ga4_api",
        "total": total,
        "sources": [{"label": k, "count": v} for k, v in sorted(sources.items(), key=lambda x: -x[1])],
        "devices": [{"label": k, "count": v} for k, v in sorted(devices.items(), key=lambda x: -x[1])],
        "top_countries": top_countries,
        "top_pages": top_pages,
    }


def _query_sqlite_site(site_kind: str) -> dict:
    db_path = _resolve_db_path()
    sources = {}
    devices = {}
    total = 0
    if os.path.exists(db_path):
        cutoff = (datetime.datetime.now(VN_TZ) - datetime.timedelta(days=30)).strftime("%Y-%m-%d 00:00:00")
        con = sqlite3.connect(db_path, timeout=5)
        try:
            _ensure_table(con)
            for src, cnt in con.execute(
                "SELECT source_bucket, COUNT(*) FROM web_traffic_events WHERE site = ? AND created_at >= ? GROUP BY source_bucket",
                (site_kind, cutoff),
            ).fetchall():
                sources[src] = int(cnt)
                total += int(cnt)
            for dev, cnt in con.execute(
                "SELECT device, COUNT(*) FROM web_traffic_events WHERE site = ? AND created_at >= ? GROUP BY device",
                (site_kind, cutoff),
            ).fetchall():
                devices[dev] = int(cnt)
        finally:
            con.close()
    return {
        "data_mode": "first_party_sqlite",
        "total": total,
        "sources": [{"label": k, "count": v} for k, v in sorted(sources.items(), key=lambda x: -x[1])],
        "devices": [{"label": k, "count": v} for k, v in sorted(devices.items(), key=lambda x: -x[1])],
    }


def _load_ga4_sa() -> dict | None:
    raw = os.getenv("GA4_SERVICE_ACCOUNT_JSON", "").strip()
    if raw:
        if raw.startswith("{"):
            return json.loads(raw)
        if os.path.exists(raw):
            return json.loads(pathlib.Path(raw).read_text(encoding="utf-8"))
    return None


def get_traffic_charts_summary() -> dict:
    sa_info = _load_ga4_sa()
    prop_visa = os.getenv("GA4_PROPERTY_ID_VISA", "").strip() or os.getenv("GA4_PROPERTY_ID", "").strip()
    prop_bsv = os.getenv("GA4_PROPERTY_ID_BABYSITTER", "").strip() or prop_visa

    visa_data = None
    bsv_data = None
    ga4_error = None

    if sa_info and prop_visa:
        try:
            visa_data = _query_ga4_property(prop_visa, sa_info, "visa")
        except Exception as e:
            ga4_error = str(e)
    if sa_info and prop_bsv:
        try:
            bsv_data = _query_ga4_property(prop_bsv, sa_info, "babysitter")
        except Exception as e:
            ga4_error = ga4_error or str(e)

    if visa_data is None:
        visa_data = _query_sqlite_site("visa")
    if bsv_data is None:
        bsv_data = _query_sqlite_site("babysitter")

    return {
        "ok": True,
        "ga4_configured": bool(sa_info and prop_visa),
        "ga4_error": ga4_error,
        "generated_at": datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S GMT+7"),
        "visa": visa_data,
        "babysitter": bsv_data,
    }
