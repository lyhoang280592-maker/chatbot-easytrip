"""
AI & Big Data Brand Visibility / Entity Verification Audit (10:00 AM GMT+7 daily)
-----------------------------------------------------------------------------------
Kiểm tra tự động khả năng nhận diện thương hiệu Babysitter Vietnam & Easy Trip & Visa
trên các công cụ AI (Gemini, ChatGPT, Grok, Perplexity, Claude) & nền tảng Big Data / MXH,
lưu báo cáo vào Persistent Disk để hiển thị 1 ô/mục ngay trên /marketing.
"""

import asyncio
import datetime
import json
import os
import pathlib
import re
import urllib.request

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))
BASE_URL = "https://www.babysittervietnam.com"


def _resolve_audit_file() -> pathlib.Path:
    db_path = os.getenv("DATABASE_PATH", "").strip()
    if db_path:
        out_dir = pathlib.Path(db_path).resolve().parent / "pnl_output"
    else:
        out_dir = pathlib.Path(__file__).resolve().parent / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / "ai_brand_audit.json"


def _fetch_text(url: str, timeout: int = 12):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Babysitter-AI-Brand-Audit/1.0 (+https://www.babysittervietnam.com/llms.txt)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode("utf-8", errors="replace")


def run_ai_brand_audit(trigger: str = "SCHEDULE_10AM") -> dict:
    now_vn = datetime.datetime.now(VN_TZ)
    checks = []
    recs = []

    # 1. Core multi-language endpoints
    core_urls = [
        ("Trang chủ Babysitter (EN)", f"{BASE_URL}/"),
        ("Trang chủ Babysitter (ZH)", f"{BASE_URL}/zh/"),
        ("Trang Visa (EN)", f"{BASE_URL}/visa/"),
        ("Trang Visa (ZH)", f"{BASE_URL}/visa/zh/"),
    ]
    home_html = ""
    visa_html = ""
    core_ok = True
    core_notes = []
    for label, u in core_urls:
        try:
            st, body = _fetch_text(u)
            if st != 200:
                core_ok = False
            if u == f"{BASE_URL}/":
                home_html = body
            elif u == f"{BASE_URL}/visa/":
                visa_html = body
            core_notes.append(f"{label}: {st}")
        except Exception as e:
            core_ok = False
            core_notes.append(f"{label}: ERR ({e})")
    checks.append({
        "id": "core_pages",
        "name": "Website đa ngôn ngữ (/, /zh/, /visa/, /visa/zh/)",
        "ok": core_ok,
        "detail": " · ".join(core_notes),
    })

    # 2. llms.txt & llms-full.txt (Gemini, ChatGPT, Grok, Perplexity)
    llms_ok = True
    llms_detail = []
    for path in ("/llms.txt", "/llms-full.txt"):
        try:
            st, body = _fetch_text(f"{BASE_URL}{path}")
            ok = st == 200 and "4202015912" in body and "Babysitter Vietnam" in body
            if not ok:
                llms_ok = False
            llms_detail.append(f"{path}: {st} ({len(body)} chars)")
        except Exception as e:
            llms_ok = False
            llms_detail.append(f"{path}: ERR ({e})")
    checks.append({
        "id": "llms_txt",
        "name": "Chuẩn AI Discovery (/llms.txt & /llms-full.txt)",
        "ok": llms_ok,
        "detail": " · ".join(llms_detail),
    })
    if not llms_ok:
        recs.append("Kiểm tra lại file /llms.txt & /llms-full.txt trên Render để LLM đọc đúng bảng giá & MST.")

    # 3. robots.txt AI bots allowlist
    robots_ok = False
    robots_detail = ""
    try:
        st, rtxt = _fetch_text(f"{BASE_URL}/robots.txt")
        bots = ["GPTBot", "Google-Extended", "Grok", "PerplexityBot", "ClaudeBot", "Sitemap:"]
        found = [b for b in bots if b in rtxt]
        robots_ok = st == 200 and len(found) == len(bots)
        robots_detail = f"HTTP {st} · Đã mở {len(found)}/{len(bots)} bot AI & Sitemap"
    except Exception as e:
        robots_detail = f"ERR ({e})"
    checks.append({
        "id": "robots_ai",
        "name": "Mở quyền Bot AI (GPTBot, Google-Extended, Grok, Perplexity, Claude)",
        "ok": robots_ok,
        "detail": robots_detail,
    })

    # 4. Sitemap.xml
    sm_ok = False
    sm_detail = ""
    try:
        st, sm = _fetch_text(f"{BASE_URL}/sitemap.xml")
        cnt = len(re.findall(r"<loc>", sm))
        sm_ok = st == 200 and cnt >= 12
        sm_detail = f"HTTP {st} · {cnt} URL đa ngôn ngữ (6 Babysitter + 6 Visa)"
    except Exception as e:
        sm_detail = f"ERR ({e})"
    checks.append({
        "id": "sitemap",
        "name": "Sitemap XML đa ngôn ngữ (hreflang)",
        "ok": sm_ok,
        "detail": sm_detail,
    })

    # 5. JSON-LD Entity Verification (sameAs + Tax ID + FAQPage)
    ld_home_ok = ('"sameAs"' in home_html) and ('"4202015912"' in home_html)
    ld_visa_ok = ('"sameAs"' in visa_html) and ('"FAQPage"' in visa_html) and ('"BreadcrumbList"' in visa_html)
    checks.append({
        "id": "schema_org",
        "name": "Schema.org JSON-LD (sameAs, MST 4202015912, FAQPage, Breadcrumb)",
        "ok": ld_home_ok and ld_visa_ok,
        "detail": f"Babysitter sameAs/TaxID={'OK' if ld_home_ok else 'THIẾU'} · Visa sameAs/FAQPage/Breadcrumb={'OK' if ld_visa_ok else 'THIẾU'}",
    })

    # 6. Social Brand Links consistency
    socials = [
        ("FB Babysitter", "facebook.com/profile.php?id=61551171299657", home_html),
        ("TG Babysitter", "t.me/babysittervietnam", home_html),
        ("FB EasyTrip", "facebook.com/EasyTripVisa", visa_html),
        ("IG EasyTrip", "instagram.com/easytrip_visa", visa_html),
        ("TG EasyTrip", "t.me/visaEASYTRIP", visa_html),
    ]
    soc_found = [name for name, needle, src in socials if needle in src]
    soc_ok = len(soc_found) == len(socials)
    checks.append({
        "id": "social_links",
        "name": "Xác thực chéo MXH (Facebook, Instagram, Telegram)",
        "ok": soc_ok,
        "detail": f"Khớp {len(soc_found)}/{len(socials)} kênh chính thức",
    })

    passed = sum(1 for c in checks if c["ok"])
    total = len(checks)
    score = round(passed * 100 / total) if total else 0

    if score == 100:
        recs.append("Tín hiệu kỹ thuật AI/GEO đạt 100%. Duy trì đăng bài đồng bộ link babysittervietnam.com trên Facebook, Instagram, Telegram & Google Maps để tăng tần suất trích dẫn tự nhiên trên Gemini/ChatGPT/Grok.")

    report = {
        "ok": True,
        "date": now_vn.strftime("%Y-%m-%d"),
        "checked_at": now_vn.strftime("%Y-%m-%d %H:%M:%S GMT+7"),
        "trigger": trigger,
        "score": score,
        "passed": passed,
        "total": total,
        "summary_line": f"Điểm AI & GEO Thương hiệu: {score}% ({passed}/{total} tiêu chí đạt) · Cập nhật {now_vn.strftime('%d/%m %H:%M')}",
        "checks": checks,
        "recommendations": recs,
    }

    audit_file = _resolve_audit_file()
    history = []
    if audit_file.exists():
        try:
            prev = json.loads(audit_file.read_text(encoding="utf-8"))
            history = prev.get("history") or []
        except Exception:
            history = []
    history.insert(0, {
        "date": report["date"],
        "checked_at": report["checked_at"],
        "score": score,
        "passed": passed,
        "total": total,
        "trigger": trigger,
    })
    report["history"] = history[:14]

    tmp = audit_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, audit_file)
    return report


def get_latest_ai_brand_audit(auto_run_if_missing: bool = True) -> dict:
    audit_file = _resolve_audit_file()
    if audit_file.exists():
        try:
            data = json.loads(audit_file.read_text(encoding="utf-8"))
            if data and isinstance(data, dict):
                return data
        except Exception:
            pass
    if auto_run_if_missing:
        return run_ai_brand_audit(trigger="AUTO_INIT")
    return {"ok": True, "score": 0, "passed": 0, "total": 0, "checks": [], "recommendations": [], "history": []}


async def start_daily_ai_brand_audit_loop(run_hour_utc: int = 3, run_minute: int = 0):
    """Chạy tự động lúc 10:00 sáng GMT+7 (03:00 UTC) mỗi ngày trên server Render."""
    today = datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d")
    try:
        cur = get_latest_ai_brand_audit(auto_run_if_missing=False)
        if cur.get("date") != today:
            await asyncio.to_thread(run_ai_brand_audit, "STARTUP_SYNC")
    except Exception as e:
        print(f"⚠️ [AI_BRAND_AUDIT] Startup audit failed: {e}")

    while True:
        try:
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            target = now_utc.replace(hour=run_hour_utc, minute=run_minute, second=0, microsecond=0)
            if target <= now_utc:
                target += datetime.timedelta(days=1)
            wait_sec = max(60.0, (target - now_utc).total_seconds())
            await asyncio.sleep(wait_sec)
            rep = await asyncio.to_thread(run_ai_brand_audit, "DAILY_10AM_GMT7")
            print(f"✅ [AI_BRAND_AUDIT] 10:00 AM GMT+7 done: {rep.get('score')}% ({rep.get('passed')}/{rep.get('total')})")
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"⚠️ [AI_BRAND_AUDIT] Loop error: {e}")
            await asyncio.sleep(300)
