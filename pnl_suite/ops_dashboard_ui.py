"""
Giao diện Dashboard Điều hành Đồng nhất EasyTrip (/ops)
Thiết kế tối giản, dễ hiểu, ngắn gọn cho cả Quản lý & Nhân sự vận hành (Xe buýt Visa Run + E-Visa).
"""


import shared_nav_ui as nav_ui


def render_ops_dashboard_html(is_admin=False):
    admin_flag = "true" if is_admin else "false"
    admin_btns = (
        '<button class="btn btn-ghost" onclick="previewTelegram()">👁️ Xem tin Telegram</button>'
        '<button class="btn btn-primary" onclick="sendTelegramNow()">📨 Gửi Telegram</button>'
        if is_admin
        else ""
    )
    home_link = '<a class="nav-link" href="/">P&amp;L</a>' if is_admin else ""

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0f172a">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<link rel="manifest" href="/hq-manifest.json">
<link rel="apple-touch-icon" href="/pwa-icon-192.png">
<title>EasyTrip Ops · Điều hành Xe Visa Run &amp; E-Visa</title>
<style>
  :root {{
    --bg: #070b14; --card: #0f172a; --border: #1e293b;
    --text: #f1f5f9; --muted: #94a3b8;
    --red: #f87171; --red-bg: rgba(239, 68, 68, 0.16);
    --amber: #fbbf24; --amber-bg: rgba(245, 158, 11, 0.16);
    --blue: #38bdf8; --blue-bg: rgba(56, 189, 248, 0.16);
    --green: #4ade80; --green-bg: rgba(34, 197, 94, 0.16);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.45;
  }}
  .wrap {{ max-width: 1440px; margin: 0 auto; padding: 20px 24px 84px; }}
  .topbar {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 12px; margin-bottom: 18px;
  }}
  .title-box h1 {{ margin: 0; font-size: 20px; font-weight: 700; letter-spacing: -0.01em; }}
  .title-box .sub {{ font-size: 13px; color: var(--muted); margin-top: 2px; }}
  .actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .nav-link {{
    font-size: 13px; color: var(--muted); text-decoration: none; padding: 7px 10px;
    border-radius: 8px; border: 1px solid var(--border); background: var(--card);
  }}
  .nav-link:hover {{ color: var(--text); border-color: #cbd5e1; }}
  .btn {{
    border: 1px solid var(--border); background: var(--card); color: var(--text);
    padding: 8px 12px; border-radius: 8px; font-size: 13px; font-weight: 600;
    cursor: pointer; transition: 0.15s;
  }}
  .btn:hover {{ background: #1e293b; }}
  .btn-primary {{ background: #2563eb; border-color: #2563eb; color: #fff; }}
  .btn-primary:hover {{ background: #1d4ed8; }}
  .btn-ghost {{ background: #0f172a; }}

  .kpis {{
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 18px;
  }}
  @media (max-width: 860px) {{ .kpis {{ grid-template-columns: repeat(2, 1fr); }} }}
  @media (max-width: 480px) {{ .kpis {{ grid-template-columns: 1fr; }} }}
  .kpi {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px 16px;
  }}
  .kpi .lbl {{ font-size: 12px; color: var(--muted); font-weight: 600; text-transform: uppercase; }}
  .kpi .val {{ font-size: 28px; font-weight: 800; margin: 4px 0 2px; }}
  .kpi .hint {{ font-size: 12px; color: var(--muted); }}
  .kpi.red .val {{ color: var(--red); }}
  .kpi.amber .val {{ color: var(--amber); }}
  .kpi.blue .val {{ color: var(--blue); }}
  .kpi.green .val {{ color: var(--green); }}

  .panel {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    overflow: hidden;
  }}
  .toolbar {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 10px; padding: 12px 14px; border-bottom: 1px solid var(--border);
  }}
  .tabs {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .tab {{
    padding: 7px 12px; border-radius: 8px; border: none; background: transparent;
    color: var(--muted); font-size: 13px; font-weight: 600; cursor: pointer;
  }}
  .tab.active {{ background: var(--blue-bg); color: var(--blue); }}
  .filters {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  .search {{
    border: 1px solid var(--border); border-radius: 8px; padding: 7px 10px;
    font-size: 13px; min-width: 210px; outline: none; background: #0b1220; color: var(--text);
  }}
  @media (max-width: 640px) {{
    .wrap {{ padding: 12px 12px 88px; }}
    .title-box h1 {{ font-size: 17px; }}
    .actions {{ width: 100%; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }}
    .actions .btn, .actions .nav-link {{ text-align: center; min-height: 40px; padding: 8px 6px; font-size: 12px; }}
    .filters {{ width: 100%; }}
    .search {{ width: 100%; min-width: 0; font-size: 16px; }}
    th, td {{ padding: 8px 9px; font-size: 12.5px; }}
  }}
  .search:focus {{ border-color: var(--blue); }}
  .chk {{ font-size: 13px; color: var(--muted); display: flex; align-items: center; gap: 5px; cursor: pointer; }}

  .table-wrap {{ overflow-x: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{
    text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.03em;
    color: var(--muted); background: #0b1220; padding: 10px 12px; border-bottom: 1px solid var(--border);
  }}
  td {{ padding: 10px 12px; border-bottom: 1px solid #1e293b; vertical-align: middle; }}
  tr:hover td {{ background: rgba(30, 41, 59, 0.45); }}
  .badge {{
    display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;
    margin: 1px 3px 1px 0; white-space: nowrap;
  }}
  .b-red {{ background: var(--red-bg); color: var(--red); }}
  .b-amber {{ background: var(--amber-bg); color: var(--amber); }}
  .b-blue {{ background: var(--blue-bg); color: var(--blue); }}
  .b-green {{ background: var(--green-bg); color: var(--green); }}
  .b-gray {{ background: #1e293b; color: #cbd5e1; }}
  .lark-btn {{
    font-size: 12px; color: var(--blue); text-decoration: none; font-weight: 600;
    white-space: nowrap;
  }}
  .lark-btn:hover {{ text-decoration: underline; }}
  .empty {{ padding: 36px 16px; text-align: center; color: var(--muted); font-size: 14px; }}
  .sec-title {{
    font-size: 12px; font-weight: 700; color: var(--muted); text-transform: uppercase;
    padding: 10px 14px; background: #0b1220; border-bottom: 1px solid var(--border);
  }}

  .modal-bg {{
    position: fixed; inset: 0; background: rgba(2, 6, 23, 0.72);
    display: none; align-items: center; justify-content: center; padding: 16px; z-index: 50;
  }}
  .modal-bg.open {{ display: flex; }}
  .modal {{
    background: #0f172a; border: 1px solid #334155; border-radius: 12px; max-width: 680px; width: 100%;
    max-height: 85vh; display: flex; flex-direction: column; overflow: hidden; color: var(--text);
  }}
  .modal-hd {{
    padding: 12px 16px; border-bottom: 1px solid var(--border);
    display: flex; justify-content: space-between; align-items: center; font-weight: 700;
  }}
  .modal-bd {{ padding: 14px 16px; overflow-y: auto; }}
  pre {{
    margin: 0 0 12px; padding: 12px; background: #0f172a; color: #e2e8f0;
    border-radius: 8px; font-size: 12.5px; white-space: pre-wrap; word-break: break-word;
  }}
  .toast {{
    position: fixed; bottom: 18px; right: 18px; background: #0f172a; color: #fff;
    padding: 10px 14px; border-radius: 8px; font-size: 13px; display: none; z-index: 60;
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="title-box">
      <h1>📋 EasyTrip Ops · Xe Visa Run &amp; E-Visa</h1>
      <div class="sub" id="metaLine">Đang tải dữ liệu từ Lark Base…</div>
    </div>
    <div class="actions">
      {home_link}
      <a class="nav-link" href="/marketing">Marketing</a>
      <a class="nav-link" href="/thu-chi">Thu / Chi</a>
      <button class="btn" onclick="loadData(true)">🔄 Tải mới</button>
      {admin_btns}
    </div>
  </div>

  <div class="kpis">
    <div class="kpi red">
      <div class="lbl">🔴 Đơn hàng cần hoàn thành hôm nay</div>
      <div class="val" id="kEvT0">-</div>
      <div class="hint">Mốc đỏ trả EV trước 11:30</div>
    </div>
    <div class="kpi amber">
      <div class="lbl">🟠 E-Visa Ngày mai (T-1)</div>
      <div class="val" id="kEvT1">-</div>
      <div class="hint">Đẩy Mr. Tùng / Luân &lt; 09:10</div>
    </div>
    <div class="kpi blue">
      <div class="lbl">🚌 Xe buýt Hôm nay</div>
      <div class="val" id="kBusT0">-</div>
      <div class="hint" id="kBusHint">Cut-off thanh toán 14:00</div>
    </div>
    <div class="kpi green">
      <div class="lbl">📊 Dữ liệu sạch (FTR%)</div>
      <div class="val" id="kFtr">-</div>
      <div class="hint" id="kOtdHint">Đúng hạn EV: -</div>
    </div>
  </div>

  <div class="panel">
    <div class="toolbar">
      <div class="tabs">
        <button class="tab active" data-tab="evisa" onclick="switchTab('evisa')">🛂 E-Visa (<span id="cEvisa">0</span>)</button>
        <button class="tab" data-tab="bus" onclick="switchTab('bus')">🚌 Xe buýt (<span id="cBus">0</span>)</button>
        <button class="tab" data-tab="kpi" onclick="switchTab('kpi')">📊 KPI Nhân sự &amp; Kênh</button>
      </div>
      <div class="filters" id="filterBar">
        <input class="search" id="q" type="text" placeholder="Tìm tên khách, mã EV, tuyến…" oninput="render()">
        <label class="chk"><input type="checkbox" id="onlyErr" checked onchange="render()"> Chỉ hiện đơn cần xử lý (ẩn đơn Sạch)</label>
      </div>
    </div>
    <div id="content" class="table-wrap"><div class="empty">Đang đồng bộ Lark Base…</div></div>
  </div>
</div>

<div class="modal-bg" id="tgModal" onclick="if(event.target===this) closeModal()">
  <div class="modal">
    <div class="modal-hd">
      <span>👁️ Xem trước tin nhắn Telegram (ngắn gọn)</span>
      <button class="btn" onclick="closeModal()">Đóng</button>
    </div>
    <div class="modal-bd" id="tgModalBody">Đang tạo bản xem trước…</div>
  </div>
</div>
<div class="toast" id="toast"></div>

<script>
const IS_ADMIN = {admin_flag};
let REPORT = null;
let TAB = 'evisa';

function esc(s) {{
  return String(s || '').replace(/[&<>"']/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
}}
function showToast(msg) {{
  const el = document.getElementById('toast');
  el.textContent = msg; el.style.display = 'block';
  setTimeout(() => el.style.display = 'none', 3200);
}}
function switchTab(t) {{
  TAB = t;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === t));
  document.getElementById('filterBar').style.display = t === 'kpi' ? 'none' : 'flex';
  render();
}}

function matchFilter(o) {{
  const onlyErr = document.getElementById('onlyErr').checked;
  if (onlyErr && (!o.data_issues || o.data_issues.length === 0)) return false;
  const q = (document.getElementById('q').value || '').trim().toLowerCase();
  if (!q) return true;
  const hay = [o.name, o.nationality, o.service, o.bus_route, o.ev_code, o.partner_route, o.channel, o.seat_no].join(' ').toLowerCase();
  return hay.includes(q);
}}

function renderIssues(issues) {{
  if (!issues || !issues.length) return '<span class="badge b-green">Sạch</span>';
  return issues.map(i => `<span class="badge ${{i.severity==='HIGH'?'b-red':'b-amber'}}">${{esc(i.label)}}</span>`).join('');
}}

function renderEvisaTab() {{
  const groups = [
    ['🔴 Đơn hàng cần hoàn thành hôm nay', REPORT.overdue_or_today || [], 'b-red'],
    ['🟠 Ngày mai T-1 (Đẩy trước 09:10)', REPORT.t_minus_1 || [], 'b-amber'],
    ['🟡 Chuẩn bị sớm T-2', REPORT.t_minus_2 || [], 'b-gray'],
  ];
  let html = '';
  let totalShown = 0;
  for (const [title, list, badgeCls] of groups) {{
    const rows = list.filter(matchFilter);
    if (!rows.length) continue;
    totalShown += rows.length;
    html += `<div class="sec-title">${{title}} (${{rows.length}})</div>`;
    html += `<table><thead><tr>
      <th>Khách hàng</th><th>Dịch vụ / Ngày</th><th>Đẩy đối tác &amp; Mã EV</th><th>Lỗi đầu vào</th><th>Lark</th>
    </tr></thead><tbody>`;
    for (const o of rows) {{
      const cat = o.service_category === 'VISA_RUN_COMBO' ? '🚌+🛂' : '🛂';
      html += `<tr>
        <td><b>${{cat}} ${{esc(o.name || '(Chưa tên)')}}</b><br><span style="color:var(--muted);font-size:12px">${{esc(o.nationality || 'Chưa rõ QT')}} · ${{esc(o.channel || 'Chưa kênh')}}</span></td>
        <td>${{esc(o.service)}}<br><span class="badge ${{badgeCls}}">${{esc(o.return_date)}}</span></td>
        <td>${{esc(o.partner_route)}}${{o.ev_code ? '<br><code style="font-size:11.5px">'+esc(o.ev_code)+'</code>' : ''}}</td>
        <td>${{renderIssues(o.data_issues)}}</td>
        <td><a class="lark-btn" target="_blank" href="${{esc(o.lark_url)}}">Mở ↗</a></td>
      </tr>`;
    }}
    html += '</tbody></table>';
  }}
  return totalShown ? html : '<div class="empty">✅ Không có hồ sơ E-Visa nào cần xử lý theo bộ lọc hiện tại.</div>';
}}

function renderBusTab() {{
  const groups = [
    ['🚌 Xuất bến HÔM NAY (Cut-off TT 14:00 · 21:15 / 21:30)', REPORT.bus_today || []],
    ['🚌 Chuyến xe NGÀY MAI (T-1)', REPORT.bus_t_minus_1 || []],
    ['🟡 Chuyến xe T-2', REPORT.bus_t_minus_2 || []],
  ];
  let html = '';
  let totalShown = 0;
  for (const [title, list] of groups) {{
    const rows = list.filter(matchFilter);
    if (!rows.length) continue;
    totalShown += rows.length;
    html += `<div class="sec-title">${{title}} (${{rows.length}})</div>`;
    html += `<table><thead><tr>
      <th>Khách hàng</th><th>Tuyến &amp; Ghế</th><th>Thanh toán &amp; EV</th><th>Lỗi đầu vào</th><th>Lark</th>
    </tr></thead><tbody>`;
    for (const o of rows) {{
      const payBadge = o.is_paid ? '<span class="badge b-green">Đã TT</span>' : '<span class="badge b-red">Chưa TT</span>';
      const evBadge = o.is_evisa ? (o.has_ev_file ? '<span class="badge b-green">EV ✅</span>' : '<span class="badge b-amber">EV ⏳</span>') : '<span class="badge b-gray">45D / Xe</span>';
      html += `<tr>
        <td><b>${{esc(o.name || '(Chưa tên)')}}</b><br><span style="color:var(--muted);font-size:12px">${{esc(o.nationality || 'Chưa rõ QT')}} · ${{esc(o.service)}}</span></td>
        <td><b>${{esc(o.bus_route || 'Chưa rõ')}}</b>${{o.seat_no ? ' · <span class="badge b-blue">Ghế '+esc(o.seat_no)+'</span>' : ''}}</td>
        <td>${{payBadge}} ${{evBadge}}</td>
        <td>${{renderIssues(o.data_issues)}}</td>
        <td><a class="lark-btn" target="_blank" href="${{esc(o.lark_url)}}">Mở ↗</a></td>
      </tr>`;
    }}
    html += '</tbody></table>';
  }}
  return totalShown ? html : '<div class="empty">✅ Không có khách Xe buýt Visa Run nào theo bộ lọc hiện tại.</div>';
}}

function renderKpiTab() {{
  const cats = REPORT.kpi_by_category || [];
  const chs = REPORT.kpi_by_channel || [];
  const staffs = REPORT.kpi_by_staff || [];
  const sla = REPORT.crm_sla || null;
  const catLabel = {{ 'VISA_RUN_COMBO': '🚌+🛂 Combo Visa Run + E-Visa', 'VISA_RUN_BUS': '🚌 Xe buýt Visa Run / 45D', 'EVISA_ONLY': '🛂 E-Visa lẻ' }};

  let html = '';

  // 1. Khối SLA Phản hồi khách hàng (< 5 phút) từ CRM SQLite
  if (sla && sla.available) {{
    const ss = sla.summary || {{}};
    const slaTxt = ss.sla_pass_pct !== null && ss.sla_pass_pct !== undefined ? (ss.sla_pass_pct + '%') : 'Chưa có dữ liệu';
    const slaCls = ss.sla_pass_pct >= 90 ? 'b-green' : (ss.sla_pass_pct >= 70 ? 'b-amber' : 'b-red');
    html += `<div class="sec-title">⚡ SLA Phản hồi khách hàng (&lt; ${{sla.sla_target_minutes || 5}} phút) — CRM (${{ss.total_customers}} khách · ${{ss.total_messages}} tin nhắn)</div>`;
    html += `<div style="display:flex;flex-wrap:wrap;gap:12px;padding:12px 14px;border-bottom:1px solid var(--border);font-size:13px">
      <span>Đạt SLA ≤ 5p: <span class="badge ${{slaCls}}">${{slaTxt}}</span></span>
      <span>Phản hồi trung vị: <b>${{esc(ss.median_response_str || '-')}}</b></span>
      <span>Trung bình: <b>${{esc(ss.avg_response_str || '-')}}</b></span>
      <span>Đã đo: <b>${{ss.measured_replies || 0}}</b> lượt</span>
      <span>Chờ phản hồi: <span class="badge ${{ss.unanswered_sessions>0?'b-amber':'b-green'}}">${{ss.unanswered_sessions || 0}} phiên</span></span>
    </div>`;
    if (sla.by_platform && sla.by_platform.length) {{
      html += '<table><thead><tr><th>Kênh CRM</th><th>Phiên chat</th><th>Lượt đã đo SLA</th><th>Đạt ≤ 5 phút</th><th>Trung vị</th><th>Chờ trả lời</th></tr></thead><tbody>';
      for (const p of sla.by_platform) {{
        const pPct = p.sla_pass_pct !== null && p.sla_pass_pct !== undefined ? (p.sla_pass_pct + '%') : '-';
        html += `<tr><td><b>${{esc(p.platform)}}</b></td><td>${{p.sessions}}</td><td>${{p.measured_replies}}</td><td>${{pPct}}</td><td>${{esc(p.median_response_str)}}</td><td>${{p.unanswered_sessions}}</td></tr>`;
      }}
      html += '</tbody></table>';
    }}
    if (sla.slow_responses && sla.slow_responses.length) {{
      html += '<div class="sec-title">🐢 Phản hồi chậm (&gt; 5 phút) gần nhất</div>';
      html += '<table><thead><tr><th>Khách hàng</th><th>Kênh</th><th>Thời gian chờ</th><th>Nội dung hỏi</th></tr></thead><tbody>';
      for (const r of sla.slow_responses.slice(0, 6)) {{
        html += `<tr><td><b>${{esc(r.customer_name)}}</b><br><span style="color:var(--muted);font-size:11.5px">${{esc(r.asked_at)}}</span></td><td>${{esc(r.platform)}}</td><td><span class="badge b-red">${{esc(r.response_str)}}</span></td><td style="color:var(--muted)">${{esc(r.preview)}}</td></tr>`;
      }}
      html += '</tbody></table>';
    }}
  }} else if (sla && !sla.available) {{
    html += `<div class="sec-title">⚡ SLA Phản hồi khách hàng (&lt; 5 phút)</div><div style="padding:12px 14px;color:var(--muted);font-size:13px;border-bottom:1px solid var(--border)">ℹ️ ${{esc(sla.message || 'Chưa kết nối CRM SQLite')}}</div>`;
  }}

  html += '<div class="sec-title">Theo nhóm dịch vụ (Tháng ' + esc(REPORT.month) + ')</div>';
  html += '<table><thead><tr><th>Nhóm dịch vụ</th><th>Tổng đơn</th><th>Đơn sạch</th><th>Tổng lỗi</th><th>Dữ liệu sạch (FTR%)</th></tr></thead><tbody>';
  for (const c of cats) {{
    html += `<tr><td><b>${{catLabel[c.service_category] || esc(c.service_category)}}</b></td><td>${{c.total_orders}}</td><td>${{c.clean_orders}}</td><td>${{c.total_issues}}</td><td><span class="badge ${{c.first_time_right_pct>=80?'b-green':c.first_time_right_pct>=50?'b-amber':'b-red'}}">${{c.first_time_right_pct}}%</span></td></tr>`;
  }}
  html += '</tbody></table>';

  html += '<div class="sec-title">Theo nhân sự phụ trách</div>';
  html += '<table><thead><tr><th>Nhân sự</th><th>Tổng đơn</th><th>E-Visa</th><th>Xe buýt</th><th>FTR% Sạch</th><th>Đúng hạn EV</th></tr></thead><tbody>';
  for (const s of staffs) {{
    html += `<tr><td><b>${{esc(s.staff)}}</b></td><td>${{s.total_orders}}</td><td>${{s.evisa_orders}}</td><td>${{s.bus_orders}}</td><td><span class="badge ${{s.first_time_right_pct>=80?'b-green':'b-amber'}}">${{s.first_time_right_pct}}%</span></td><td><span class="badge ${{s.on_time_pct>=90?'b-green':'b-red'}}">${{s.on_time_pct}}%</span></td></tr>`;
  }}
  html += '</tbody></table>';

  html += '<div class="sec-title">Theo nguồn / kênh khách hàng</div>';
  html += '<table><thead><tr><th>Nguồn / Kênh</th><th>Tổng đơn</th><th>Đơn sạch</th><th>Tổng lỗi</th><th>FTR% Sạch</th></tr></thead><tbody>';
  for (const k of chs.slice(0, 15)) {{
    html += `<tr><td><b>${{esc(k.channel)}}</b></td><td>${{k.total_orders}}</td><td>${{k.clean_orders}}</td><td>${{k.total_issues}}</td><td>${{k.first_time_right_pct}}%</td></tr>`;
  }}
  html += '</tbody></table>';
  return html;
}}

function render() {{
  if (!REPORT) return;
  const box = document.getElementById('content');
  if (TAB === 'evisa') box.innerHTML = renderEvisaTab();
  else if (TAB === 'bus') box.innerHTML = renderBusTab();
  else box.innerHTML = renderKpiTab();
}}

async function loadData(force = false) {{
  document.getElementById('metaLine').textContent = force ? 'Đang kéo dữ liệu mới từ Lark Base…' : 'Đang tải dữ liệu…';
  try {{
    const r = await fetch('/api/service-alerts' + (force ? '?force=1' : ''));
    const j = await r.json();
    if (!j.ok) throw new Error(j.error || 'Lỗi tải dữ liệu');
    REPORT = j.report;
    const s = REPORT.summary;
    document.getElementById('metaLine').textContent = `Cập nhật: ${{REPORT.generated_at}} · Hôm nay ${{REPORT.today}} · Lịch nhắc tự động: 08:30 · 13:30 · 16:00`;
    document.getElementById('kEvT0').textContent = s.overdue_or_today_count;
    document.getElementById('kEvT1').textContent = s.t_minus_1_count;
    document.getElementById('kBusT0').textContent = s.bus_today_count;
    document.getElementById('kBusHint').textContent = `${{s.bus_today_unpaid_count}} chưa TT · Ngày mai: ${{s.bus_t_minus_1_count}} khách`;
    document.getElementById('kFtr').textContent = s.month_first_time_right_all_pct + '%';
    document.getElementById('kOtdHint').textContent = `Đúng hạn EV tháng ${{REPORT.month}}: ${{s.month_on_time_pct}}%`;
    document.getElementById('cEvisa').textContent = s.overdue_or_today_count + s.t_minus_1_count + s.t_minus_2_count;
    document.getElementById('cBus').textContent = s.bus_today_count + s.bus_t_minus_1_count + s.bus_t_minus_2_count;
    render();
  }} catch (e) {{
    document.getElementById('content').innerHTML = `<div class="empty">⚠️ ${{esc(e.message)}}</div>`;
  }}
}}

async function previewTelegram() {{
  document.getElementById('tgModal').classList.add('open');
  document.getElementById('tgModalBody').innerHTML = 'Đang tạo bản xem trước…';
  const r = await fetch('/api/service-alerts/send-telegram', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ dry_run: true, force: true, slot_label: 'PREVIEW' }})
  }});
  const j = await r.json();
  if (!j.ok) {{ document.getElementById('tgModalBody').textContent = j.error || 'Lỗi'; return; }}
  document.getElementById('tgModalBody').innerHTML = (j.messages || []).map((m, i) =>
    `<div style="font-size:12px;color:var(--muted);margin-bottom:4px">Tin nhắn #${{i+1}} (${{m.length}} ký tự)</div><pre>${{esc(m)}}</pre>`
  ).join('');
}}

async function sendTelegramNow() {{
  if (!confirm('Gửi ngay bản tin nhắc hạn Xe buýt + E-Visa lên nhóm Telegram?')) return;
  showToast('Đang gửi Telegram…');
  const r = await fetch('/api/service-alerts/send-telegram', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ dry_run: false, force: true, slot_label: 'MANUAL' }})
  }});
  const j = await r.json();
  showToast(j.ok ? '✅ Đã gửi Telegram thành công!' : ('⚠️ ' + (j.error || 'Gửi thất bại')));
}}

function closeModal() {{ document.getElementById('tgModal').classList.remove('open'); }}
loadData();
</script>
{nav_ui.render_app_nav_bar('/ops', is_admin=is_admin)}
</body>
</html>"""
