"""
Executive Control Tower (/hq) — 1 Nguồn Quản Trị Duy Nhất cho Tổng Quản Lý.
Tổng hợp số liệu trực tiếp từ SQLite (Persistent Disk), PnL Snapshot & cấu hình hệ thống.
"""
import html
import json
import os
import pathlib
import sqlite3
from datetime import datetime, timedelta, timezone

import shared_nav_ui as nav_ui

VN_TZ = timezone(timedelta(hours=7))


def _is_hq_admin(request) -> bool:
    if os.environ.get("REQUIRE_PORTAL_PIN") != "1":
        return True
    import sys
    pnl_dir = str(pathlib.Path(__file__).resolve().parent)
    if pnl_dir not in sys.path:
        sys.path.insert(0, pnl_dir)
    import pnl_server  # type: ignore

    cookie_val = request.cookies.get(pnl_server.AUTH_COOKIE_NAME, "")
    return bool(cookie_val and pnl_server._verify_session(cookie_val, "admin"))


def _collect_hq_metrics(db_path: str) -> dict:
    metrics = {
        "customers": 0,
        "trips_pending": 0,
        "trips_completed": 0,
        "consents": 0,
        "outbox_pending": 0,
        "outbox_rows": [],
        "collected_rev": None,
        "unpaid_rev": None,
        "bsv_rev": 0,
        "bsv_exp": 0,
        "bsv_cnt": 0,
        "pnl_updated": "",
        "db_path": db_path,
        "on_persistent_disk": db_path.startswith("/var/data"),
    }
    if os.path.exists(db_path):
        try:
            con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
            try:
                metrics["customers"] = con.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
                metrics["trips_pending"] = con.execute(
                    "SELECT COUNT(*) FROM trip_history WHERE order_status = 'PENDING'"
                ).fetchone()[0]
                metrics["trips_completed"] = con.execute(
                    "SELECT COUNT(*) FROM trip_history WHERE order_status = 'COMPLETED'"
                ).fetchone()[0]
                metrics["consents"] = con.execute("SELECT COUNT(*) FROM consent_audit_logs").fetchone()[0]
                metrics["outbox_pending"] = con.execute(
                    "SELECT COUNT(*) FROM lark_outbox WHERE status = 'PENDING'"
                ).fetchone()[0]
                rows = con.execute(
                    "SELECT outbox_id, source_endpoint, last_error, attempts, created_at FROM lark_outbox WHERE status = 'PENDING' ORDER BY outbox_id DESC LIMIT 10"
                ).fetchall()
                metrics["outbox_rows"] = [
                    {"id": r[0], "src": r[1], "err": r[2] or "", "att": r[3], "at": r[4]}
                    for r in rows
                ]
            finally:
                con.close()
        except Exception:
            pass

    snap_candidates = [
        pathlib.Path(db_path).parent / "pnl_output" / "pnl_snapshot.json",
        pathlib.Path(__file__).resolve().parent / "output" / "pnl_snapshot.json",
    ]
    for sp in snap_candidates:
        if sp.exists():
            try:
                data = json.loads(sp.read_text(encoding="utf-8"))
                tots = data.get("totals") or {}
                metrics["collected_rev"] = tots.get("collected_rev")
                metrics["unpaid_rev"] = tots.get("unpaid_rev")
                metrics["pnl_updated"] = data.get("generated_at") or ""
                break
            except Exception:
                pass
    voucher_candidates = [
        pathlib.Path(db_path).parent / "pnl_output" / "vouchers_log.json",
        pathlib.Path(__file__).resolve().parent / "output" / "vouchers_log.json",
    ]
    for vp_file in voucher_candidates:
        if vp_file.exists():
            try:
                vlist = json.loads(vp_file.read_text(encoding="utf-8"))
                if isinstance(vlist, list):
                    def _is_bsv(v):
                        return isinstance(v, dict) and (
                            "1056275448" in str(v.get("wallet") or "")
                            or "babysitter" in str(v.get("wallet") or "").lower()
                            or "bảo mẫu" in str(v.get("category") or "").lower()
                        )
                    bsv_thu = [v for v in vlist if _is_bsv(v) and v.get("tx_type") == "Thu"]
                    bsv_chi = [v for v in vlist if _is_bsv(v) and v.get("tx_type") == "Chi"]
                    metrics["bsv_cnt"] = len(bsv_thu) + len(bsv_chi)
                    metrics["bsv_rev"] = sum(int(float(v.get("amount") or 0)) for v in bsv_thu)
                    metrics["bsv_exp"] = sum(int(float(v.get("amount") or 0)) for v in bsv_chi)
                break
            except Exception:
                pass
    return metrics


def _fmt_vnd(val) -> str:
    if val is None:
        return "Chưa đồng bộ (/pnl)"
    try:
        return f"{int(round(float(val))):,} VND"
    except Exception:
        return str(val)


def render_hq_html(db_path: str) -> str:
    m = _collect_hq_metrics(db_path)
    now_str = datetime.now(VN_TZ).strftime("%d/%m/%Y %H:%M GMT+7")
    lark_token = os.getenv("LARK_APP_TOKEN", "JIUZwOYhjicckYknQ2ajuCFUpsb")
    lark_url = f"https://ejpiqmzrvkf1.jp.larksuite.com/wiki/{html.escape(lark_token)}?table=tblSj1LvcRzyUn0d"
    disk_badge = (
        '<span class="badge ok">Persistent Disk (/var/data)</span>'
        if m["on_persistent_disk"]
        else '<span class="badge warn">Local / Ephemeral Disk</span>'
    )
    has_pin = bool(os.getenv("DASHBOARD_PIN", "").strip())
    has_adm = bool(os.getenv("ADMIN_ACCESS_PASSWORD", "").strip())

    outbox_rows_html = ""
    if m["outbox_rows"]:
        for r in m["outbox_rows"]:
            outbox_rows_html += (
                f"<tr><td>#{r['id']}</td><td><code>{html.escape(r['src'])}</code></td>"
                f"<td>{r['att']}</td><td>{html.escape(r['at'])}</td>"
                f"<td style='color:#b91c1c'>{html.escape(r['err'][:120])}</td></tr>"
            )
    else:
        outbox_rows_html = "<tr><td colspan='5' style='color:#059669;font-weight:600'>Không có đơn nào bị kẹt — 100% đã đồng bộ lên Lark Base.</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1.0,viewport-fit=cover"/>
<meta name="theme-color" content="#0f172a"/>
<meta name="mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent"/>
<meta name="apple-mobile-web-app-title" content="BSV HQ"/>
<link rel="manifest" href="/hq-manifest.json"/>
<link rel="apple-touch-icon" href="/pwa-icon-192.png"/>
<title>EasyTrip &amp; Babysitter HQ — Cổng Quản Trị Tổng Hợp</title>
<style>
  body{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;background:#f4f6fb;color:#0f172a;margin:0;padding:24px}}
  .wrap{{max-width:1280px;margin:0 auto}}
  .top{{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;margin-bottom:20px}}
  h1{{margin:0;font-size:24px;font-weight:800}}
  .sub{{color:#475569;font-size:14px;margin-top:4px}}
  .nav{{display:flex;flex-wrap:wrap;gap:8px}}
  .btn{{display:inline-block;padding:9px 14px;border-radius:10px;background:#fff;border:1px solid #cbd5e1;color:#0f172a;text-decoration:none;font-weight:600;font-size:13px;cursor:pointer}}
  .btn.primary{{background:#0071e3;color:#fff;border-color:#0071e3}}
  .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-bottom:20px}}
  .card{{background:#fff;border:1px solid #e2e8f0;border-radius:16px;padding:18px;box-shadow:0 2px 8px rgba(15,23,42,.04)}}
  .k{{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:#64748b;font-weight:700}}
  .v{{font-size:26px;font-weight:800;margin:6px 0}}
  .badge{{display:inline-block;padding:3px 9px;border-radius:999px;font-size:12px;font-weight:700}}
  .badge.ok{{background:#dcfce7;color:#166534}}
  .badge.warn{{background:#fef3c7;color:#92400e}}
  .badge.err{{background:#fee2e2;color:#991b1b}}
  table{{width:100%;border-collapse:collapse;font-size:13px}}
  th,td{{padding:10px;border-bottom:1px solid #e2e8f0;text-align:left}}
  th{{color:#475569;font-size:12px;text-transform:uppercase}}
  .hq-logo-full{{height:46px;width:auto;max-width:220px;object-fit:contain;background:#0f172a;padding:6px 12px;border-radius:10px;border:1px solid #334155}}
  .hq-logo-round{{display:none;width:44px;height:44px;border-radius:50%;object-fit:contain;background:#fff;padding:3px;border:1px solid #cbd5e1}}
  .table-wrap{{overflow-x:auto;-webkit-overflow-scrolling:touch}}
  @media (max-width:639px){{.hq-logo-full{{display:none}}.hq-logo-round{{display:block}}}}
  @media (max-width:768px){{
    body{{padding:12px 12px 88px}}
    h1{{font-size:18px}}
    .grid{{grid-template-columns:1fr !important}}
    .card[style*="span 2"]{{grid-column:span 1 !important}}
    .nav{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;width:100%}}
    .nav .btn{{text-align:center;padding:10px 8px;font-size:12.5px;min-height:42px;display:flex;align-items:center;justify-content:center}}
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div style="display:flex;align-items:center;gap:12px">
      <img class="hq-logo-full" src="/logo.png?v=bsv2026b" alt="Babysitter Vietnam"/>
      <img class="hq-logo-round" src="/logo-round.png?v=bsv2026b" alt="Babysitter Vietnam"/>
      <div>
        <h1>Babysitter Vietnam &amp; EasyTrip HQ — Cổng Quản Trị 1 Nguồn</h1>
        <div class="sub">Cập nhật: {now_str} · Core Server: <code>chatbot-easytrip</code> · {disk_badge}</div>
      </div>
    </div>
    <div class="nav">
      <a class="btn primary" href="{lark_url}" target="_blank" rel="noopener">📊 Lark: Khách Ngoài Sổ</a>
      <a class="btn" href="/pnl">💰 PnL Tài chính</a>
      <a class="btn" href="/thu-chi">🧾 Thu Chi NV</a>
      <a class="btn" href="/ops">🚌 Nghiệp vụ &amp; SLA</a>
      <a class="btn" href="/marketing">📣 Marketing</a>
      <a class="btn" href="/copilot/index.html">💬 Live Chat Studio</a>
      <a class="btn" href="https://www.babysittervietnam.com/visa/" target="_blank" rel="noopener">🌐 Web /visa/</a>
    </div>
  </div>

  <div class="grid">
    <div class="card"><div class="k">Khách hàng (SQLite)</div><div class="v">{m['customers']:,}</div><div class="sub">Hồ sơ đa kênh đã lưu</div></div>
    <div class="card"><div class="k">Đơn chờ thu / Hoàn tất</div><div class="v">{m['trips_pending']:,} / {m['trips_completed']:,}</div><div class="sub">Chỉ nâng VIP khi PAID</div></div>
    <div class="card"><div class="k">Chứng nhận đồng ý ĐT</div><div class="v">{m['consents']:,}</div><div class="sub">Consent Audit SHA-256</div></div>
    <div class="card"><div class="k">Doanh thu đã thu (Visa PnL)</div><div class="v" style="font-size:20px">{_fmt_vnd(m['collected_rev'])}</div><div class="sub">Công nợ chờ thu: {_fmt_vnd(m['unpaid_rev'])}</div></div>
    <div class="card" style="border-color:#86efac"><div class="k" style="color:#15803d">Hoạt động Bảo mẫu (FIN_06)</div><div class="v" style="font-size:18px;color:#15803d">Thu {m['bsv_rev']:,} · Chi {m['bsv_exp']:,}</div><div class="sub">Lãi ròng: <strong>{(m['bsv_rev'] - m['bsv_exp']):,} VND</strong> ({m['bsv_cnt']} phiếu) · <a href="https://ejpiqmzrvkf1.jp.larksuite.com/wiki/JIUZwOYhjicckYknQ2ajuCFUpsb?table=tblpi2Qol68ZhAWM" target="_blank" rel="noopener">Bảng Thu/Chi Bảo mẫu</a> · <a href="https://docs.google.com/spreadsheets/d/1BsFsFmU3SNxt73LNKeeNSbX-OCRpROgP2Se66fiZlZo/edit" target="_blank" rel="noopener">CRM Babysitter</a></div></div>
  </div>

  <div class="grid">
    <div class="card" style="grid-column:span 2">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <div class="k">Hàng đợi đồng bộ Lark Outbox ({m['outbox_pending']} đang chờ)</div>
        <button class="btn primary" type="button" onclick="retryOutbox()">🔄 Đẩy lại Lark ngay</button>
        <button class="btn" type="button" onclick="runReconcile()">🔍 Quét &amp; Đối soát</button>
      </div>
      <div class="table-wrap">
      <table>
        <thead><tr><th>ID</th><th>Nguồn</th><th>Lần thử</th><th>Thời gian</th><th>Lỗi gần nhất</th></tr></thead>
        <tbody>{outbox_rows_html}</tbody>
      </table>
      </div>
      <div id="retry-msg" class="sub" style="margin-top:8px"></div>
      <div id="reconcile-box" class="sub" style="margin-top:8px"></div>
    </div>
    <div class="card">
      <div class="k" style="margin-bottom:10px">Kiểm soát Rủi ro &amp; Bảo mật</div>
      <div style="display:flex;flex-direction:column;gap:8px;font-size:13px">
        <div>PIN Dashboard: {'<span class="badge ok">Đã bật</span>' if has_pin else '<span class="badge err">Thiếu DASHBOARD_PIN</span>'}</div>
        <div>Admin Key: {'<span class="badge ok">Đã bật</span>' if has_adm else '<span class="badge err">Thiếu ADMIN_ACCESS_PASSWORD</span>'}</div>
        <div>Lưu trữ DB: {disk_badge}</div>
        <div>Mốc thuế GTGT: <span class="badge warn">8% → 10% từ 01/01/2027</span></div>
        <div class="sub">Luật 48/2024/QH15 · Rà soát trước 31/12/2026</div>
      </div>
    </div>
  </div>

  <div class="card" style="margin-top:14px;border-color:#93c5fd">
    <div class="k" style="color:#0369a1;margin-bottom:8px">🏦 Tài khoản Công ty Bảo mẫu (Vietcombank — Babysitter Vietnam)</div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:8px 16px;font-size:13px">
      <div><strong>Account Name:</strong> BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED</div>
      <div><strong>Bank:</strong> Bank for Foreign Trade of Vietnam (Vietcombank)</div>
      <div><strong>Account No:</strong> <code>1056275448</code> · <strong>SWIFT:</strong> <code>BFTVVNVX</code></div>
      <div><strong>Address:</strong> 12 Duong Quang Ham Street, Nam Nha Trang Ward, Khanh Hoa Province · <strong>Postal Code:</strong> <code>57136</code></div>
    </div>
    <div class="sub" style="margin-top:8px;color:#b45309;font-weight:700">⚠️ Please write the full bank account name clearly. If the name is incomplete, our bank will reject the transfer.</div>
  </div>
</div>
<script>
async function retryOutbox() {{
  const el = document.getElementById('retry-msg');
  el.textContent = 'Đang thử đẩy lại lên Lark Base...';
  try {{
    const r = await fetch('/api/hq/retry-outbox', {{ method: 'POST' }});
    const d = await r.json();
    el.textContent = 'Đã xử lý: ' + (d.sent || 0) + ' thành công, ' + (d.failed || 0) + ' thất bại.';
    if ((d.sent || 0) > 0) setTimeout(() => location.reload(), 900);
  }} catch (e) {{
    el.textContent = 'Lỗi kết nối: ' + e;
  }}
}}
async function runReconcile() {{
  const box = document.getElementById('reconcile-box');
  box.textContent = 'Đang quét SQLite, sổ thu chi, Persistent Disk & mốc thuế...';
  try {{
    const r = await fetch('/api/hq/reconcile', {{ method: 'POST' }});
    const d = await r.json();
    const okHtml = (d.checks || []).map(x => '<div style="color:#15803d">✅ ' + x + '</div>').join('');
    const wHtml = (d.warnings || []).map(x => '<div style="color:#b45309">⚠️ ' + x + '</div>').join('');
    box.innerHTML = '<div><strong>Kết quả đối soát (' + (d.checked_at || '') + '):</strong></div>' + okHtml + wHtml;
  }} catch (e) {{
    box.textContent = 'Lỗi đối soát: ' + e;
  }}
}}
</script>
{nav_ui.render_app_nav_bar('/hq', is_admin=True)}
</body>
</html>"""
