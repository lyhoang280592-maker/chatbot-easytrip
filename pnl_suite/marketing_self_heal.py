"""
EasyTrip Marketing Self-Healing & Auto-Diagnostics Engine
---------------------------------------------------------
Kiểm tra sức khỏe toàn diện hệ thống Marketing (/marketing) và tự động vá lỗi:
1. Kiểm tra Persistent Disk (/var/data/pnl_output) khi chạy với DATABASE_PATH.
2. Kiểm tra tính toàn vẹn JSON (snapshot, watchlist, tasks, studio, comment_copilot) — tự backup & khôi phục nếu corrupt.
3. Kiểm tra Circuit Breaker của các nguồn quét (RSS, Reddit, Telegram, Web) & tự reset nguồn hồi phục.
4. Kiểm tra độ tươi dữ liệu & trạng thái tích hợp (Gemini API, GA4, Telegram, Landing Page HTTP 200).
5. Dọn ảnh upload mồ côi cũ hơn 45 ngày trong UPLOAD_DIR để tiết kiệm dung lượng Disk.
"""

import datetime
import json
import os
import pathlib
import shutil
import time
import urllib.request

import marketing_content_studio as mkt_studio
import marketing_intel_engine as mkt_intel
import qa_audit_engine as qa

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))


def _now_str():
    return datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _check_and_repair_json(path: pathlib.Path, default_obj, auto_fix: bool):
    if not path.exists():
        if auto_fix:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(default_obj, ensure_ascii=False, indent=2), encoding="utf-8")
            return "FIXED", f"Đã khởi tạo file mặc định {path.name}"
        return "WARN", f"Chưa có file {path.name}"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if type(data) is not type(default_obj):
            raise ValueError("Sai kiểu dữ liệu gốc")
        return "PASS", f"{path.name} hợp lệ"
    except Exception as e:
        if auto_fix:
            bak = path.with_suffix(f".corrupt.{int(time.time())}.json")
            try:
                shutil.copy2(str(path), str(bak))
            except Exception:
                pass
            path.write_text(json.dumps(default_obj, ensure_ascii=False, indent=2), encoding="utf-8")
            return "FIXED", f"Đã sao lưu bản lỗi {path.name} → {bak.name} và khôi phục cấu trúc sạch ({e})"
        return "FAIL", f"{path.name} bị lỗi JSON: {e}"


def _check_landing_page(url: str):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "EasyTrip-SelfHeal/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status == 200, f"HTTP {resp.status}"
    except Exception as e:
        return False, str(e)[:80]


def run_self_heal(auto_fix: bool = True, reset_circuit_breakers: bool = False) -> dict:
    checks = []
    fixed_actions = []

    # 1. Persistent Disk check
    raw_db = os.getenv("DATABASE_PATH", "").strip()
    if raw_db and os.path.isabs(raw_db):
        expected_dir = pathlib.Path(raw_db).parent / "pnl_output"
        ok_disk = str(mkt_intel.OUT_DIR) == str(expected_dir) and str(mkt_studio.OUT_DIR) == str(expected_dir)
        if not ok_disk and auto_fix:
            expected_dir.mkdir(parents=True, exist_ok=True)
            mkt_intel.OUT_DIR = expected_dir
            mkt_intel.MKT_SNAPSHOT_FILE = expected_dir / "marketing_intel_snapshot.json"
            mkt_intel.MKT_WATCHLIST_FILE = expected_dir / "marketing_watchlist.json"
            mkt_intel.MKT_TASKS_FILE = expected_dir / "marketing_tasks.json"
            mkt_intel.MKT_ALERT_STATE_FILE = expected_dir / "marketing_alert_state.json"
            mkt_intel.MKT_COMMENTS_FILE = expected_dir / "marketing_comment_copilot.json"
            mkt_intel.MKT_HEALTH_FILE = expected_dir / "marketing_health.json"
            mkt_studio.OUT_DIR = expected_dir
            mkt_studio.UPLOAD_DIR = expected_dir / "uploads"
            mkt_studio.STUDIO_FILE = expected_dir / "marketing_posts_studio.json"
            fixed_actions.append("Đã đồng bộ lại OUT_DIR về Persistent Disk")
            checks.append({"name": "Persistent Disk (/var/data)", "status": "FIXED", "detail": str(expected_dir)})
        else:
            checks.append({
                "name": "Persistent Disk (/var/data)",
                "status": "PASS" if ok_disk else "FAIL",
                "detail": str(mkt_intel.OUT_DIR),
            })
    else:
        checks.append({"name": "Persistent Disk (Local Mode)", "status": "PASS", "detail": str(mkt_intel.OUT_DIR)})

    # 2. JSON Integrity checks & auto-repair
    json_targets = [
        (mkt_intel.MKT_WATCHLIST_FILE, mkt_intel.DEFAULT_WATCHLIST),
        (mkt_intel.MKT_TASKS_FILE, {}),
        (mkt_intel.MKT_COMMENTS_FILE, []),
        (mkt_studio.STUDIO_FILE, {"generated_at": "", "engine": "", "gaps": [], "posts": []}),
    ]
    for fpath, default_obj in json_targets:
        st, msg = _check_and_repair_json(fpath, default_obj, auto_fix=auto_fix)
        if st == "FIXED":
            fixed_actions.append(msg)
        checks.append({"name": f"Toàn vẹn dữ liệu ({fpath.name})", "status": st, "detail": msg})

    # 3. Source Health & Circuit Breakers
    health = mkt_intel._load_json(mkt_intel.MKT_HEALTH_FILE, {"sources": {}})
    sources = health.get("sources") or {}
    broken_sources = [k for k, v in sources.items() if int(v.get("fail_streak", 0)) >= 5]
    if reset_circuit_breakers and broken_sources:
        for k in broken_sources:
            sources[k]["fail_streak"] = 0
        mkt_intel._save_json(mkt_intel.MKT_HEALTH_FILE, health)
        fixed_actions.append(f"Đã mở lại {len(broken_sources)} nguồn từng lỗi: {', '.join(broken_sources)}")
        checks.append({"name": "Nguồn quét cộng đồng", "status": "FIXED", "detail": f"Đã reset {len(broken_sources)} nguồn"})
    elif broken_sources:
        checks.append({
            "name": "Nguồn quét cộng đồng",
            "status": "WARN",
            "detail": f"{len(broken_sources)} nguồn đang tạm ngắt (Circuit Breaker): {', '.join(broken_sources[:4])}",
        })
    else:
        checks.append({
            "name": "Nguồn quét cộng đồng",
            "status": "PASS",
            "detail": f"{len(sources)} nguồn đang hoạt động bình thường",
        })

    # 4. Integrations (Gemini, GA4, Telegram)
    has_gemini = bool(os.environ.get("GEMINI_API_KEY", qa.GEMINI_API_KEY).strip())
    has_ga4 = bool(os.environ.get("GA4_PROPERTY_ID", "").strip())
    tg_tok, tg_chat, _ = qa.get_telegram_config()
    has_tg = bool(tg_tok and tg_chat)
    checks.append({
        "name": "Kết nối AI & Analytics (Gemini / GA4 / Telegram)",
        "status": "PASS" if (has_gemini and has_tg) else "WARN",
        "detail": f"Gemini={'OK' if has_gemini else 'Fallback'} · GA4={'OK' if has_ga4 else 'Off'} · Telegram={'OK' if has_tg else 'Missing'}",
    })

    # 5. Live Landing Pages
    ok_home, msg_home = _check_landing_page("https://www.babysittervietnam.com/")
    ok_visa, msg_visa = _check_landing_page("https://www.babysittervietnam.com/visa/")
    checks.append({
        "name": "Landing Pages (Babysitter & Visa)",
        "status": "PASS" if (ok_home and ok_visa) else "WARN",
        "detail": f"Home: {msg_home} | Visa: {msg_visa}",
    })

    # 6. Prune orphaned old uploads (>45 days)
    pruned = 0
    if auto_fix and mkt_studio.UPLOAD_DIR.exists():
        studio = mkt_studio._load_studio()
        used_files = {pathlib.Path(str(p.get("image_url") or "")).name for p in studio.get("posts", []) if p.get("image_url")}
        cutoff = time.time() - 45 * 86400
        for f in mkt_studio.UPLOAD_DIR.iterdir():
            if f.is_file() and f.name.startswith("mkt_") and f.name not in used_files and f.stat().st_mtime < cutoff:
                try:
                    f.unlink()
                    pruned += 1
                except Exception:
                    pass
    if pruned:
        fixed_actions.append(f"Đã dọn {pruned} ảnh Marketing cũ không còn dùng (>45 ngày)")
    checks.append({"name": "Dung lượng ảnh Studio", "status": "PASS", "detail": f"Đã dọn {pruned} file thừa"})

    fail_cnt = sum(1 for c in checks if c["status"] == "FAIL")
    warn_cnt = sum(1 for c in checks if c["status"] == "WARN")
    overall = "HEALTHY" if fail_cnt == 0 and warn_cnt == 0 else ("DEGRADED" if fail_cnt == 0 else "CRITICAL")

    return {
        "ok": True,
        "checked_at": _now_str(),
        "overall_status": overall,
        "fail_count": fail_cnt,
        "warn_count": warn_cnt,
        "fixed_count": len(fixed_actions),
        "fixed_actions": fixed_actions,
        "checks": checks,
    }
