"""
Giao diện Dashboard Chiến lược Marketing & Radar Thị trường EasyTrip (/marketing)
Tối giản, ngắn gọn, trực quan cho Quản lý & Nhóm Marketing (4 thị trường EN / RU / KO / VI).
"""


import shared_nav_ui as nav_ui


def render_marketing_dashboard_html(is_admin=False):
    admin_flag = "true" if is_admin else "false"
    admin_btns = (
        '<button class="btn" onclick="scanNow()">🔄 Quét thị trường ngay</button>'
        '<button class="btn" onclick="previewTg()">👁️ Xem tin Telegram</button>'
        '<button class="btn btn-primary" onclick="sendTgNow()">📨 Nhắc việc Telegram</button>'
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
<title>EasyTrip Marketing · Radar Thị trường &amp; Chiến lược</title>
<style>
  :root {{
    --bg: #070b14; --card: #0f172a; --border: #1e293b;
    --text: #f1f5f9; --muted: #94a3b8;
    --red: #f87171; --red-bg: rgba(239, 68, 68, 0.16);
    --amber: #fbbf24; --amber-bg: rgba(245, 158, 11, 0.16);
    --blue: #38bdf8; --blue-bg: rgba(56, 189, 248, 0.16);
    --green: #4ade80; --green-bg: rgba(34, 197, 94, 0.16);
    --purple: #c084fc; --purple-bg: rgba(168, 85, 247, 0.16);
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
  .kpi .val {{ font-size: 24px; font-weight: 800; margin: 5px 0 2px; }}
  .kpi .hint {{ font-size: 12px; color: var(--muted); }}
  .kpi.blue .val {{ color: var(--blue); }}
  .kpi.purple .val {{ color: var(--purple); }}
  .kpi.amber .val {{ color: var(--amber); }}
  .kpi.green .val {{ color: var(--green); }}

  .panel {{
    background: var(--card); border: 1px solid var(--border); border-radius: 12px; overflow: hidden;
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
  .sec-title {{
    font-size: 12px; font-weight: 700; color: var(--muted); text-transform: uppercase;
    padding: 10px 14px; background: #0b1220; border-bottom: 1px solid var(--border);
  }}
  .cards {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; padding: 14px; }}
  @media (max-width: 780px) {{ .cards {{ grid-template-columns: 1fr; }} }}
  .card-item {{
    border: 1px solid var(--border); border-radius: 10px; padding: 13px 14px; background: #0b1220;
  }}
  .card-item h3 {{ margin: 4px 0 6px; font-size: 14.5px; color: var(--text); }}
  .card-item p {{ margin: 4px 0; font-size: 13px; color: #cbd5e1; }}
  .badge {{
    display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;
    margin-right: 4px;
  }}
  .b-red {{ background: var(--red-bg); color: var(--red); }}
  .b-amber {{ background: var(--amber-bg); color: var(--amber); }}
  .b-blue {{ background: var(--blue-bg); color: var(--blue); }}
  .b-green {{ background: var(--green-bg); color: var(--green); }}
  .b-purple {{ background: var(--purple-bg); color: var(--purple); }}
  .b-gray {{ background: #1e293b; color: #cbd5e1; }}

  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th {{
    text-align: left; font-size: 11px; text-transform: uppercase; color: var(--muted);
    background: #0b1220; padding: 10px 12px; border-bottom: 1px solid var(--border);
  }}
  td {{ padding: 10px 12px; border-bottom: 1px solid #1e293b; vertical-align: middle; }}
  tr:hover td {{ background: rgba(30, 41, 59, 0.45); }}
  .link {{ color: var(--blue); text-decoration: none; font-weight: 600; }}
  .link:hover {{ text-decoration: underline; }}
  .empty {{ padding: 34px 16px; text-align: center; color: var(--muted); font-size: 14px; }}
  .done-row {{ opacity: 0.55; text-decoration: line-through; }}
  .wl-box {{
    padding: 14px; border-top: 1px solid var(--border); background: #0b1220;
    display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
  }}
  .wl-input {{
    flex: 1; min-width: 240px; border: 1px solid var(--border); border-radius: 8px;
    padding: 8px 10px; font-size: 13px; background: #070b14; color: var(--text);
  }}

  .modal-bg {{
    position: fixed; inset: 0; background: rgba(2, 6, 23, 0.72);
    display: none; align-items: center; justify-content: center; padding: 16px; z-index: 50;
  }}
  .modal-bg.open {{ display: flex; }}
  .modal {{
    background: #0f172a; border: 1px solid #334155; border-radius: 12px; max-width: 660px; width: 100%;
    max-height: 85vh; display: flex; flex-direction: column; overflow: hidden; color: var(--text);
  }}
  .modal-hd {{
    padding: 12px 16px; border-bottom: 1px solid var(--border);
    display: flex; justify-content: space-between; align-items: center; font-weight: 700;
  }}
  .modal-bd {{ padding: 14px 16px; overflow-y: auto; }}
  pre {{
    margin: 0; padding: 12px; background: #0f172a; color: #e2e8f0;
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
      <h1>📣 EasyTrip Marketing · Radar Thị trường &amp; Đối thủ</h1>
      <div class="sub" id="metaLine">Đang tải dữ liệu chiến lược…</div>
    </div>
    <div class="actions">
      {home_link}
      <a class="nav-link" href="/ops">Ops</a>
      <a class="nav-link" href="/thu-chi">Thu / Chi</a>
      {admin_btns}
    </div>
  </div>

  <div class="kpis">
    <div class="kpi blue">
      <div class="lbl">📰 Tin thị trường mới</div>
      <div class="val" id="kPosts">-</div>
      <div class="hint">Tự quét 2 lần/ngày: 14:00 &amp; 22:00</div>
    </div>
    <div class="kpi purple">
      <div class="lbl">💬 Khách hỏi nhiều nhất</div>
      <div class="val" id="kTopic" style="font-size:17px;line-height:1.3">-</div>
      <div class="hint" id="kChatHint">Đọc 2 chiều Telegram/FB/Zalo/Web</div>
    </div>
    <div class="kpi amber">
      <div class="lbl">🎯 Đề xuất Quản lý</div>
      <div class="val" id="kRecs">-</div>
      <div class="hint" id="kEngine">Đang phân tích…</div>
    </div>
    <div class="kpi green">
      <div class="lbl">✅ Việc Marketing cần làm</div>
      <div class="val" id="kTasks">-</div>
      <div class="hint">Tick hoàn thành &amp; nhắc qua Telegram</div>
    </div>
  </div>

  <div id="aiBrandBanner" class="kpi" style="margin-bottom:14px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;border-color:rgba(56,189,248,0.35);background:linear-gradient(90deg,rgba(15,23,42,0.96),rgba(14,35,68,0.92))">
    <div>
      <div class="lbl" style="color:var(--blue)">🤖 BÁO CÁO NHẬN DIỆN THƯƠNG HIỆU AI &amp; BIG DATA (TỰ ĐỘNG 10:00 SÁNG HẰNG NGÀY)</div>
      <div id="aiBrandHeadline" style="font-size:15px;font-weight:700;margin-top:4px">Đang kiểm tra tín hiệu AI (Gemini, ChatGPT, Grok, Google, MXH)…</div>
    </div>
    <div style="display:flex;gap:8px;align-items:center">
      <button class="btn" onclick="switchTab('ai_brand')">📊 Xem chi tiết</button>
      <button class="btn btn-primary" onclick="scanAiBrandNow()">🔄 Quét AI ngay</button>
    </div>
  </div>

  <div class="panel">
    <div class="toolbar">
      <div class="tabs">
        <button class="tab active" data-tab="studio" onclick="switchTab('studio')">✍️ AI Viết bài &amp; Tạo ảnh (<span id="cStudio">0</span>)</button>
        <button class="tab" data-tab="ai_brand" onclick="switchTab('ai_brand')">🤖 AI &amp; GEO Thương hiệu (<span id="cAiBrand">-</span>)</button>
        <button class="tab" data-tab="traffic" onclick="switchTab('traffic')">🥧 Biểu đồ Traffic (GA4)</button>
        <button class="tab" data-tab="strategy" onclick="switchTab('strategy')">🎯 Đề xuất Quản lý &amp; Đối thủ</button>
        <button class="tab" data-tab="posts" onclick="switchTab('posts')">📰 Tin thị trường (<span id="cPosts">0</span>)</button>
        <button class="tab" data-tab="chat" onclick="switchTab('chat')">💬 Tín hiệu Khách đa kênh</button>
        <button class="tab" data-tab="tasks" onclick="switchTab('tasks')">✅ Việc nhóm Marketing (<span id="cTasks">0</span>)</button>
      </div>
      <div id="mktFilter" style="display:none">
        <select id="selMarket" class="btn" onchange="render()">
          <option value="ALL">Tất cả 4 thị trường</option>
          <option value="EN">Quốc tế (EN)</option>
          <option value="RU">Nga &amp; CIS (RU)</option>
          <option value="KO">Hàn Quốc (KO)</option>
          <option value="VI">Chính sách VN (VI)</option>
        </select>
      </div>
    </div>
    <div id="content"><div class="empty">Đang tải dữ liệu…</div></div>
  </div>
</div>

<div class="modal-bg" id="tgModal" onclick="if(event.target===this) closeModal()">
  <div class="modal">
    <div class="modal-hd">
      <span>👁️ Xem trước tin nhắn nhắc việc Marketing (14:00 / 22:00)</span>
      <button class="btn" onclick="closeModal()">Đóng</button>
    </div>
    <div class="modal-bd"><pre id="tgBody">Đang tạo…</pre></div>
  </div>
</div>
<div class="toast" id="toast"></div>

<script>
const IS_ADMIN = {admin_flag};
let DATA = null;
let STUDIO = null;
let AI_BRAND = null;
let TRAFFIC_DATA = null;
let BRAND_ASSETS = [];
let COMP_VISUALS = [];
let PICKER_POST_ID = null;
let REMIX_POST_ID = null;
let TAB = 'studio';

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
  document.getElementById('mktFilter').style.display = t === 'posts' ? 'block' : 'none';
  render();
}}

function renderStrategy() {{
  const st = DATA.strategy || {{}};
  const recs = st.management_recommendations || [];
  const comps = st.competitor_moves || [];
  const alerts = st.market_alerts || [];

  let html = '<div class="sec-title">🎯 Giải pháp kinh doanh đề xuất cho Quản lý EasyTrip</div><div class="cards">';
  for (const r of recs) {{
    const pCls = r.priority === 'HIGH' ? 'b-red' : 'b-amber';
    html += `<div class="card-item">
      <span class="badge ${{pCls}}">${{esc(r.priority)}}</span>
      <h3>${{esc(r.title)}}</h3>
      <p><b>Hành động:</b> ${{esc(r.action)}}</p>
      <p style="color:var(--green)"><b>Kỳ vọng:</b> ${{esc(r.expected_impact)}}</p>
    </div>`;
  }}
  html += '</div>';

  html += '<div class="sec-title">⚔️ Phân tích chiến lược đối thủ &amp; Phương án phản công</div><div class="cards">';
  for (const c of comps) {{
    html += `<div class="card-item">
      <span class="badge b-blue">${{esc(c.segment)}}</span>
      <p><b>Đối thủ đang làm:</b> ${{esc(c.observation)}}</p>
      <p><b>EasyTrip phản công:</b> ${{esc(c.counter_move)}}</p>
    </div>`;
  }}
  html += '</div>';

  if (alerts.length) {{
    html += '<div class="sec-title">🔥 Biến động nổi bật vừa ghi nhận</div><table><thead><tr><th>Thị trường</th><th>Tiêu đề</th><th>Tác động</th></tr></thead><tbody>';
    for (const a of alerts) {{
      html += `<tr><td><span class="badge b-purple">${{esc(a.market)}}</span></td><td><b>${{esc(a.headline)}}</b></td><td style="color:var(--muted)">${{esc(a.impact)}}</td></tr>`;
    }}
    html += '</tbody></table>';
  }}
  return html;
}}

function renderPosts() {{
  const sel = document.getElementById('selMarket').value;
  const rows = (DATA.market_posts || []).filter(p => sel === 'ALL' || p.market === sel);
  if (!rows.length) return '<div class="empty">Chưa có bài viết cho thị trường này. Bấm "Quét thị trường ngay" để cập nhật.</div>';
  let html = '<table><thead><tr><th>Thị trường</th><th>Nguồn</th><th>Nội dung cập nhật mới nhất</th><th>Thời gian</th></tr></thead><tbody>';
  for (const p of rows) {{
    html += `<tr>
      <td><span class="badge b-blue">${{esc(p.market)}}</span></td>
      <td><b>${{esc(p.source)}}</b><br><span style="font-size:11px;color:var(--muted)">${{esc(p.channel_type)}}</span></td>
      <td>${{p.url ? `<a class="link" target="_blank" href="${{esc(p.url)}}">${{esc(p.title)}} ↗</a>` : esc(p.title)}}</td>
      <td style="color:var(--muted);white-space:nowrap">${{esc(p.published_at || '-')}}</td>
    </tr>`;
  }}
  html += '</tbody></table>';
  return html;
}}

function renderChat() {{
  const cs = DATA.chat_signals || {{}};
  if (!cs.available) return '<div class="empty">ℹ️ Chưa kết nối được file CRM SQLite (easytrip_chat.db) trên môi trường hiện tại.</div>';
  const tw = cs.two_way_stats || {{}};
  let html = `<div class="sec-title">💬 Tín hiệu hội thoại 2 chiều gần đây (${{tw.user_msgs || 0}} tin khách · ${{tw.staff_msgs || 0}} tin nhân viên/bot)</div>`;
  html += '<div class="cards"><div class="card-item"><h3>Chủ đề khách hỏi nhiều nhất</h3>';
  for (const t of (cs.topics || [])) {{
    html += `<p>• <b>${{esc(t.label)}}</b>: <span class="badge b-purple">${{t.count}} lượt</span></p>`;
  }}
  html += '</div><div class="card-item"><h3>Phân bổ ngôn ngữ khách hàng (CRM)</h3>';
  for (const l of (cs.languages || [])) {{
    html += `<p>• Thị trường <b>${{esc(l.lang)}}</b>: <span class="badge b-blue">${{l.customers}} khách</span></p>`;
  }}
  html += '</div></div>';

  const qs = cs.recent_customer_questions || [];
  if (qs.length) {{
    html += '<div class="sec-title">Câu hỏi thực tế gần đây của khách (đối chiếu nhu cầu thị trường)</div>';
    html += '<table><thead><tr><th>Kênh</th><th>Thời gian</th><th>Nội dung khách hỏi</th><th>Nhóm nhu cầu</th></tr></thead><tbody>';
    for (const q of qs) {{
      html += `<tr><td><span class="badge b-gray">${{esc(q.platform)}}</span></td><td style="color:var(--muted);white-space:nowrap">${{esc(q.created_at)}}</td><td>${{esc(q.text)}}</td><td>${{(q.topics || []).map(x => `<span class="badge b-amber">${{esc(x)}}</span>`).join('')}}</td></tr>`;
    }}
    html += '</tbody></table>';
  }}
  return html;
}}

function renderTasks() {{
  const tasks = (DATA.strategy && DATA.strategy.marketing_tasks) || [];
  let html = '<div class="sec-title">✅ Checklist công việc nhóm Marketing (Nhắc tự động lúc 14:00 &amp; 22:00)</div>';
  if (!tasks.length) {{
    html += '<div class="empty">Chưa có đầu việc nào.</div>';
  }} else {{
    html += '<table><thead><tr><th>Xong</th><th>Thị trường &amp; Kênh</th><th>Đầu việc cụ thể</th><th>Hạn</th><th>Ưu tiên</th></tr></thead><tbody>';
    for (const t of tasks) {{
      const isDone = t.status === 'DONE';
      html += `<tr class="${{isDone ? 'done-row' : ''}}">
        <td><input type="checkbox" ${{isDone ? 'checked' : ''}} onchange="toggleTask('${{esc(t.id)}}', this.checked)"></td>
        <td><span class="badge b-blue">${{esc(t.market)}}</span> ${{esc(t.channel)}}</td>
        <td><b>${{esc(t.title)}}</b></td>
        <td style="color:var(--muted);white-space:nowrap">${{esc(t.due || '-')}}</td>
        <td><span class="badge ${{t.priority==='HIGH'?'b-red':'b-amber'}}">${{esc(t.priority)}}</span></td>
      </tr>`;
    }}
    html += '</tbody></table>';
  }}

  if (IS_ADMIN) {{
    const curChs = ((DATA.watchlist && DATA.watchlist.telegram_public_channels) || []).join(', ');
    html += `<div class="wl-box">
      <b style="font-size:12.5px">📡 Kênh Telegram công khai đối thủ/cộng đồng (cách nhau dấu phẩy):</b>
      <input class="wl-input" id="wlChannels" value="${{esc(curChs)}}" placeholder="vd: nhatrang_visarun, vietnam_expat_news">
      <button class="btn" onclick="saveWatchlist()">Lưu danh sách theo dõi</button>
    </div>`;
  }}
  return html;
}}

function renderStudio() {{
  if (!STUDIO) return '<div class="empty">Đang khởi tạo AI Content Studio &amp; tạo ảnh có Logo EasyTrip…</div>';
  const gaps = STUDIO.gaps || [];
  const posts = STUDIO.posts || [];

  let html = `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <span>🔍 Rà soát thiếu sót đa kênh của EasyTrip (${{gaps.length}} điểm cần khắc phục)</span>
    ${{IS_ADMIN ? '<button class="btn btn-primary" style="padding:6px 11px;font-size:12px;" onclick="generateStudioNow()">✨ AI Đề xuất bài &amp; Tạo ảnh có Logo mới</button>' : ''}}
  </div>`;

  if (gaps.length) {{
    html += '<div class="cards" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr));">';
    for (const g of gaps) {{
      html += `<div class="card-item">
        <span class="badge ${{g.severity==='HIGH'?'b-red':'b-amber'}}">${{esc(g.severity)}}</span>
        <span class="badge b-blue">${{esc(g.channel)}}</span>
        <p style="margin-top:6px;"><b>Thiếu sót:</b> ${{esc(g.issue)}}</p>
        <p style="color:var(--green);"><b>Khắc phục:</b> ${{esc(g.fix)}}</p>
      </div>`;
    }}
    html += '</div>';
  }}

  html += `<div class="sec-title">✍️ Bài viết AI đề xuất &amp; Ảnh có Logo EasyTrip (Quản lý sửa nhẹ → Phê duyệt → Copy &amp; Tải ảnh tự đăng)</div>`;
  if (!posts.length) return html + '<div class="empty">Chưa có bài viết nào. Bấm nút "AI Đề xuất bài &amp; Tạo ảnh có Logo mới".</div>';

  html += '<div style="display:flex;flex-direction:column;gap:14px;padding:14px;">';
  for (const p of posts) {{
    const stCls = p.status === 'APPROVED' ? 'b-green' : (p.status === 'PUBLISHED' ? 'b-purple' : 'b-amber');
    const stLbl = p.status === 'APPROVED' ? '✅ ĐÃ PHÊ DUYỆT' : (p.status === 'PUBLISHED' ? '🚀 ĐÃ ĐĂNG' : '📝 NHÁP CHỜ DUYỆT');
    const recs = p.recommended_assets || [];
    const selId = p.selected_asset_id || '';
    const isOverlay = p.overlay_text !== false;
    const recThumbs = recs.map(r => {{
      const active = r.id === selId ? 'border:2px solid #38bdf8;box-shadow:0 0 0 2px rgba(56,189,248,0.35);' : 'border:1px solid var(--border);opacity:0.86;';
      return `<img src="${{esc(r.url)}}" title="${{esc(r.title)}} (bấm để chọn làm ảnh nền)" onclick="regenImage('${{esc(p.id)}}','${{esc(r.id)}}',null)" style="width:44px;height:44px;object-fit:cover;border-radius:7px;cursor:pointer;${{active}}">`;
    }}).join('');
    html += `<div class="card-item" style="display:grid;grid-template-columns:300px 1fr;gap:16px;align-items:start;">
      <div style="display:flex;flex-direction:column;gap:8px;">
        ${{p.image_url
          ? `<img src="${{esc(p.image_url)}}" alt="Branded Post" style="width:100%;aspect-ratio:1/1;object-fit:cover;border-radius:10px;border:1px solid var(--border);background:#070b14;">`
          : `<div style="width:100%;aspect-ratio:1/1;border-radius:10px;border:1px dashed var(--border);display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12.5px;">Chưa tạo ảnh</div>`
        }}
        ${{recs.length && IS_ADMIN ? `
          <div style="background:#070b14;border:1px solid var(--border);border-radius:9px;padding:8px;">
            <div style="font-size:11px;color:#38bdf8;font-weight:700;margin-bottom:6px;">📸 Ảnh đề xuất từ kho EasyTrip (bấm để đổi):</div>
            <div style="display:flex;gap:5px;flex-wrap:wrap;">${{recThumbs}}</div>
          </div>` : ''}}
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:7px 8px;font-size:12px;background:linear-gradient(135deg,#0f3a6e,#0d5c75);border-color:#38bdf8;color:#fff;font-weight:700;" onclick="openCompetitorRemix('${{esc(p.id)}}')">⚡ Biên tập ảnh đối thủ</button>` : ''}}
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:6px 8px;font-size:11.5px;" onclick="openAssetPicker('${{esc(p.id)}}')">🗂️ Kho ảnh EasyTrip</button>` : ''}}
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:6px 8px;font-size:11.5px;" onclick="regenImage('${{esc(p.id)}}','${{esc(selId)}}',${{!isOverlay}})">${{isOverlay ? '🏷️ Chỉ ghép Logo' : '✍️ Ghép Logo + Chữ'}}</button>` : ''}}
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:7px 8px;font-size:12px;" onclick="regenImage('${{esc(p.id)}}','',null,true)">✨ Tạo lại AI</button>` : ''}}
          ${{p.image_url ? `<a class="btn btn-primary" style="flex:1;padding:7px 8px;font-size:12px;text-align:center;text-decoration:none;" href="${{esc(p.image_url)}}" download>⬇️ Tải ảnh</a>` : ''}}
        </div>
        <div style="font-size:11px;color:var(--muted);">Nguồn ảnh: ${{esc(p.image_engine || '-')}} · Đã ghép Logo EasyTrip</div>
        ${{p.remix_note ? `<div style="font-size:11px;color:#38bdf8;background:#070b14;border:1px solid #1e3a5f;border-radius:7px;padding:6px 8px;line-height:1.4;">⚡ <b>Remix:</b> ${{esc(p.remix_note)}}</div>` : ''}}
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;">
        <div>
          <span class="badge b-blue">${{esc(p.market)}}</span>
          <span class="badge b-gray">${{esc(p.channel)}}</span>
          <span class="badge ${{stCls}}">${{stLbl}}</span>
        </div>
        <div style="font-size:12.5px;color:var(--amber);"><b>🎯 Khắc phục:</b> ${{esc(p.gap_addressed)}}</div>
        <div style="font-size:12.5px;color:#94a3b8;"><b>🇻🇳 Tóm tắt cho Quản lý:</b> ${{esc(p.vi_summary)}}</div>
        <label style="font-size:11.5px;color:var(--muted);font-weight:700;">Nội dung bài đăng (chỉnh sửa nhẹ tại đây):</label>
        <textarea id="body_${{esc(p.id)}}" rows="7" style="width:100%;background:#070b14;color:#f1f5f9;border:1px solid var(--border);border-radius:8px;padding:9px;font-size:13px;line-height:1.5;font-family:inherit;">${{esc(p.body)}}</textarea>
        <label style="font-size:11.5px;color:var(--muted);font-weight:700;">Image Prompt (AI tự tạo — có thể sửa rồi bấm Tạo lại ảnh):</label>
        <textarea id="prompt_${{esc(p.id)}}" rows="2" style="width:100%;background:#070b14;color:#94a3b8;border:1px solid var(--border);border-radius:8px;padding:7px 9px;font-size:12px;font-family:inherit;">${{esc(p.image_prompt)}}</textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:4px;">
          <button class="btn" onclick="savePost('${{esc(p.id)}}', null)">💾 Lưu sửa</button>
          <button class="btn btn-primary" onclick="savePost('${{esc(p.id)}}', 'APPROVED')">✅ Phê duyệt</button>
          <button class="btn" onclick="copyPostBody('${{esc(p.id)}}')">📋 Copy bài để đăng</button>
          <button class="btn" onclick="savePost('${{esc(p.id)}}', 'PUBLISHED')">🚀 Đánh dấu Đã đăng</button>
        </div>
      </div>
    </div>`;
  }}
  html += '</div>';
  return html;
}}

function renderAiBrand() {{
  if (!AI_BRAND) return '<div class="empty">Đang tải báo cáo nhận diện thương hiệu AI…</div>';
  const chks = AI_BRAND.checks || [];
  const recs = AI_BRAND.recommendations || [];
  const hist = AI_BRAND.history || [];
  let html = `<div class="sec-title">🤖 Báo cáo Nhận diện Thương hiệu AI &amp; Big Data (Tự động 10:00 sáng GMT+7) · Điểm: ${{esc(AI_BRAND.score)}}% (${{esc(AI_BRAND.passed)}}/${{esc(AI_BRAND.total)}}) · Cập nhật: ${{esc(AI_BRAND.checked_at || '-')}}</div><div class="cards">`;
  for (const c of chks) {{
    const cls = c.ok ? 'b-green' : 'b-red';
    const lbl = c.ok ? 'ĐẠT' : 'CẦN SỬA';
    html += `<div class="card-item">
      <span class="badge ${{cls}}">${{lbl}}</span>
      <h3>${{esc(c.name)}}</h3>
      <p style="color:var(--muted)">${{esc(c.detail)}}</p>
    </div>`;
  }}
  html += '</div>';
  if (recs.length) {{
    html += '<div class="sec-title">💡 Khuyến nghị tối ưu hóa AI &amp; Mạng xã hội</div><div class="cards">';
    for (const r of recs) {{
      html += `<div class="card-item"><p>${{esc(r)}}</p></div>`;
    }}
    html += '</div>';
  }}
  if (hist.length) {{
    html += '<div class="sec-title">📅 Lịch sử quét gần đây</div><table><thead><tr><th>Ngày</th><th>Thời gian (GMT+7)</th><th>Điểm AI/GEO</th><th>Nguồn chạy</th></tr></thead><tbody>';
    for (const h of hist) {{
      html += `<tr><td>${{esc(h.date)}}</td><td>${{esc(h.checked_at)}}</td><td><span class="badge ${{h.score >= 90 ? 'b-green' : 'b-amber'}}">${{esc(h.score)}}% (${{esc(h.passed)}}/${{esc(h.total)}})</span></td><td>${{esc(h.trigger)}}</td></tr>`;
    }}
    html += '</tbody></table>';
  }}
  return html;
}}

function _donutSvg(items) {{
  const palette = ['#38bdf8','#4ade80','#f472b6','#fbbf24','#a78bfa','#fb7185','#94a3b8'];
  const total = items.reduce((s, x) => s + (x.count || 0), 0);
  if (!total) return '<div style="width:150px;height:150px;border-radius:50%;border:14px solid #1e293b;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12px">Chưa có dữ liệu</div>';
  const r = 56, c = 2 * Math.PI * r;
  let off = 0;
  let segs = '';
  items.forEach((it, idx) => {{
    const pct = (it.count || 0) / total;
    const len = pct * c;
    const col = palette[idx % palette.length];
    segs += `<circle cx="75" cy="75" r="${{r}}" fill="none" stroke="${{col}}" stroke-width="22" stroke-dasharray="${{len.toFixed(2)}} ${{c.toFixed(2)}}" stroke-dashoffset="${{(-off).toFixed(2)}}" transform="rotate(-90 75 75)"/>`;
    off += len;
  }});
  return `<svg width="150" height="150" viewBox="0 0 150 150" style="flex-shrink:0">${{segs}}<text x="75" y="72" text-anchor="middle" fill="#f8fafc" font-size="18" font-weight="800">${{total}}</text><text x="75" y="90" text-anchor="middle" fill="#94a3b8" font-size="10">lượt</text></svg>`;
}}

function _renderSitePieCard(title, siteData) {{
  const d = siteData || {{ total: 0, sources: [], devices: [], data_mode: 'first_party_sqlite' }};
  const palette = ['#38bdf8','#4ade80','#f472b6','#fbbf24','#a78bfa','#fb7185','#94a3b8'];
  const total = d.total || 0;
  const modeTag = d.data_mode === 'ga4_api'
    ? '<span class="badge b-green">GA4 Data API (30 ngày)</span>'
    : '<span class="badge b-amber">Live First-Party (Chờ gắn G4A / Service Account)</span>';
  let leg = '';
  (d.sources || []).forEach((it, idx) => {{
    const pct = total ? Math.round((it.count || 0) * 100 / total) : 0;
    const col = palette[idx % palette.length];
    leg += `<div style="display:flex;justify-content:space-between;align-items:center;font-size:12.5px;margin:4px 0"><span style="display:flex;align-items:center;gap:6px"><i style="width:10px;height:10px;border-radius:50%;background:${{col}};display:inline-block"></i>${{esc(it.label)}}</span><b>${{it.count}} (${{pct}}%)</b></div>`;
  }});
  const devBadges = (d.devices || []).map(x => `<span class="badge b-blue">${{esc(x.label)}}: ${{x.count}}</span>`).join(' ') || '<span class="badge b-gray">Chưa có thiết bị</span>';
  return `<div class="card-item">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:10px">
      <h3 style="margin:0">${{esc(title)}}</h3>${{modeTag}}
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:center">
      ${{_donutSvg(d.sources || [])}}
      <div style="flex:1;min-width:190px">${{leg || '<div style="color:var(--muted);font-size:12.5px">Chưa ghi nhận lượt truy cập nào.</div>'}}</div>
    </div>
    <div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border)">
      <div style="font-size:11px;color:var(--muted);margin-bottom:4px">THIẾT BỊ TRUY CẬP:</div>
      ${{devBadges}}
    </div>
  </div>`;
}}

function renderTrafficCharts() {{
  if (!TRAFFIC_DATA) return '<div class="empty">Đang tải dữ liệu biểu đồ Traffic…</div>';
  const note = TRAFFIC_DATA.ga4_configured
    ? 'Đang lấy số liệu chính thức 30 ngày gần nhất từ Google Analytics 4 Data API.'
    : 'Chưa cấu hình GA4_PROPERTY_ID & GA4_SERVICE_ACCOUNT_JSON trên Render — đang hiển thị dữ liệu thực đo trực tiếp từ web (/ và /visa/).';
  return `<div class="sec-title">🥧 Biểu đồ Traffic Nguồn &amp; Thiết bị · ${{esc(note)}}</div>
    <div class="cards">
      ${{_renderSitePieCard('1 · EasyTrip Visa (easytripvisa.com & /visa/)', TRAFFIC_DATA.visa)}}
      ${{_renderSitePieCard('2 · Bảo mẫu (Babysitter Vietnam)', TRAFFIC_DATA.babysitter)}}
    </div>`;
}}

function render() {{
  const box = document.getElementById('content');
  if (TAB === 'studio') {{ box.innerHTML = renderStudio(); return; }}
  if (TAB === 'ai_brand') {{ box.innerHTML = renderAiBrand(); return; }}
  if (TAB === 'traffic') {{ box.innerHTML = renderTrafficCharts(); return; }}
  if (!DATA) return;
  if (TAB === 'strategy') box.innerHTML = renderStrategy();
  else if (TAB === 'posts') box.innerHTML = renderPosts();
  else if (TAB === 'chat') box.innerHTML = renderChat();
  else box.innerHTML = renderTasks();
}}

async function loadStudio() {{
  try {{
    const r = await fetch('/api/marketing-studio');
    const j = await r.json();
    if (j.ok) {{
      STUDIO = j.studio;
      document.getElementById('cStudio').textContent = (STUDIO.posts || []).length;
      if (TAB === 'studio') render();
    }}
  }} catch (e) {{}}
}}

async function generateStudioNow() {{
  showToast('✨ AI đang phân tích thiếu sót đa kênh, viết 4 bài & tạo ảnh có Logo EasyTrip…');
  const r = await fetch('/api/marketing-studio/generate', {{ method: 'POST', headers: {{'Content-Type':'application/json'}}, body: JSON.stringify({{ use_ai: true }}) }});
  const j = await r.json();
  if (j.ok) {{
    STUDIO = j.studio;
    document.getElementById('cStudio').textContent = (STUDIO.posts || []).length;
    render();
    showToast('✅ Đã tạo xong bộ bài viết & ảnh có Logo EasyTrip!');
  }} else showToast('⚠️ ' + (j.error || 'Lỗi tạo chiến dịch'));
}}

async function savePost(id, status) {{
  const bodyEl = document.getElementById('body_' + id);
  const promptEl = document.getElementById('prompt_' + id);
  const r = await fetch('/api/marketing-studio/post/update', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ post_id: id, body: bodyEl ? bodyEl.value : undefined, image_prompt: promptEl ? promptEl.value : undefined, status }})
  }});
  const j = await r.json();
  if (j.ok) {{
    showToast(status === 'APPROVED' ? '✅ Đã phê duyệt bài viết!' : (status === 'PUBLISHED' ? '🚀 Đã đánh dấu Đã đăng!' : '💾 Đã lưu chỉnh sửa!'));
    loadStudio();
  }} else showToast('⚠️ ' + (j.error || 'Lỗi lưu'));
}}

async function regenImage(id, baseAssetId, overlayText, useAiBg) {{
  const promptEl = document.getElementById('prompt_' + id);
  showToast('🎨 Đang ghép ảnh từ kho EasyTrip & đóng dấu Logo…');
  const payload = {{
    post_id: id,
    image_prompt: promptEl ? promptEl.value : undefined,
    base_asset_id: baseAssetId || undefined,
    overlay_text: overlayText === undefined ? null : overlayText,
    use_ai_bg: !!useAiBg
  }};
  const r = await fetch('/api/marketing-studio/post/image', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify(payload)
  }});
  const j = await r.json();
  if (j.ok) {{ showToast('✅ Đã cập nhật ảnh mới có Logo EasyTrip!'); loadStudio(); }}
  else showToast('⚠️ ' + (j.error || 'Lỗi tạo ảnh'));
}}

async function openAssetPicker(postId) {{
  PICKER_POST_ID = postId;
  if (!BRAND_ASSETS.length) {{
    try {{
      const r = await fetch('/api/marketing-studio/assets');
      const j = await r.json();
      if (j.ok) BRAND_ASSETS = j.assets || [];
    }} catch (e) {{}}
  }}
  let modal = document.getElementById('etAssetModal');
  if (!modal) {{
    modal = document.createElement('div');
    modal.id = 'etAssetModal';
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(4,8,18,0.86);z-index:9999;display:flex;align-items:center;justify-content:center;padding:20px;';
    modal.innerHTML = `<div style="background:#0f172a;border:1px solid #334155;border-radius:14px;max-width:960px;width:100%;max-height:86vh;display:flex;flex-direction:column;overflow:hidden;">
      <div style="padding:14px 18px;border-bottom:1px solid #1e293b;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
        <b style="color:#38bdf8;font-size:15px;">🗂️ Kho ảnh thương hiệu Easy Trip &amp; Visa (${{BRAND_ASSETS.length}} ảnh chuẩn hóa)</b>
        <div style="display:flex;gap:8px;align-items:center;">
          <select id="etCatFilter" onchange="renderAssetModalGrid()" style="background:#070b14;color:#f1f5f9;border:1px solid #334155;border-radius:7px;padding:5px 9px;font-size:12px;">
            <option value="all">Tất cả danh mục</option>
            <option value="poster_illustrated_visarun">Poster minh họa VisaRun</option>
            <option value="real_operations_trust">Ảnh thật Văn phòng / Đội ngũ / Xe</option>
            <option value="promo_campaign_ad">Quảng cáo / Fast Track / Flash Sale</option>
            <option value="studio_3d_maps">Ảnh Studio 3D &amp; Cửa khẩu</option>
            <option value="infographic_guide">Infographic hướng dẫn</option>
            <option value="meta_facebook_import">Facebook Fanpage</option>
            <option value="meta_instagram_import">Instagram @easytrip_visa</option>
          </select>
          <button class="btn" style="padding:5px 10px;" onclick="document.getElementById('etAssetModal').style.display='none'">✕ Đóng</button>
        </div>
      </div>
      <div id="etAssetGrid" style="padding:16px;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:12px;"></div>
    </div>`;
    document.body.appendChild(modal);
  }}
  modal.style.display = 'flex';
  renderAssetModalGrid();
}}

function renderAssetModalGrid() {{
  const cat = (document.getElementById('etCatFilter') || {{}}).value || 'all';
  const list = BRAND_ASSETS.filter(a => cat === 'all' || a.category === cat);
  const grid = document.getElementById('etAssetGrid');
  if (!grid) return;
  grid.innerHTML = list.map(a => `
    <div onclick="selectAssetFromModal('${{esc(a.id)}}')" style="background:#070b14;border:1px solid #1e293b;border-radius:10px;overflow:hidden;cursor:pointer;transition:border-color .15s;" onmouseover="this.style.borderColor='#38bdf8'" onmouseout="this.style.borderColor='#1e293b'">
      <img src="${{esc(a.url)}}" loading="lazy" style="width:100%;aspect-ratio:1/1;object-fit:cover;display:block;">
      <div style="padding:7px;font-size:11px;color:#cbd5e1;line-height:1.3;"><b>${{esc(a.id)}}</b> · ${{esc(a.title.slice(0,48))}}</div>
    </div>`).join('');
}}

function selectAssetFromModal(assetId) {{
  const modal = document.getElementById('etAssetModal');
  if (modal) modal.style.display = 'none';
  if (PICKER_POST_ID) regenImage(PICKER_POST_ID, assetId, null, false);
}}

async function openCompetitorRemix(postId) {{
  REMIX_POST_ID = postId;
  let modal = document.getElementById('etRemixModal');
  if (!modal) {{
    modal = document.createElement('div');
    modal.id = 'etRemixModal';
    modal.style.cssText = 'position:fixed;inset:0;background:rgba(4,8,18,0.88);z-index:9999;display:flex;align-items:center;justify-content:center;padding:20px;';
    modal.innerHTML = `<div style="background:#0f172a;border:1px solid #38bdf8;border-radius:14px;max-width:960px;width:100%;max-height:88vh;display:flex;flex-direction:column;overflow:hidden;">
      <div style="padding:14px 18px;border-bottom:1px solid #1e293b;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
        <b style="color:#38bdf8;font-size:15px;">⚡ Biên tập lại ảnh đối thủ theo phong cách Easy Trip &amp; Visa</b>
        <div style="display:flex;gap:8px;align-items:center;">
          <select id="etRemixMode" style="background:#070b14;color:#f1f5f9;border:1px solid #334155;border-radius:7px;padding:5px 9px;font-size:12px;">
            <option value="auto">✨ Tự động (AI vẽ lại mới → fallback Biên tập Brand)</option>
            <option value="style_edit">🎨 Biên tập trực tiếp (cắt viền đối thủ + màu &amp; Logo EasyTrip)</option>
          </select>
          <button class="btn" style="padding:5px 10px;" onclick="document.getElementById('etRemixModal').style.display='none'">✕ Đóng</button>
        </div>
      </div>
      <div style="padding:14px 18px;background:#070b14;border-bottom:1px solid #1e293b;display:flex;flex-direction:column;gap:8px;">
        <div style="font-size:12.5px;color:#cbd5e1;font-weight:700;">📤 Cách 1: Tải ảnh đối thủ bất kỳ từ máy (Facebook / Telegram / Zalo) hoặc dán link ảnh:</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          <input type="file" id="etCompFile" accept="image/*" style="font-size:12px;color:#cbd5e1;background:#0f172a;border:1px solid #334155;border-radius:7px;padding:5px 8px;" />
          <input type="text" id="etCompUrl" placeholder="Hoặc dán URL ảnh đối thủ (https://...)" style="flex:1;min-width:220px;background:#0f172a;color:#f1f5f9;border:1px solid #334155;border-radius:7px;padding:7px 10px;font-size:12px;" />
          <button class="btn btn-primary" style="padding:7px 14px;font-size:12px;" onclick="runCustomCompetitorRemix()">⚡ Biên tập ngay</button>
        </div>
      </div>
      <div style="padding:12px 18px 4px;font-size:12.5px;color:#38bdf8;font-weight:700;">📡 Cách 2: Chọn nhanh ảnh đối thủ vừa quét tự động từ Radar (bấm vào ảnh để biên tập theo chất EasyTrip):</div>
      <div id="etCompGrid" style="padding:12px 18px 18px;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(175px,1fr));gap:12px;">
        <div style="color:#94a3b8;font-size:12.5px;">Đang quét ảnh đối thủ từ Radar…</div>
      </div>
    </div>`;
    document.body.appendChild(modal);
  }}
  modal.style.display = 'flex';
  const grid = document.getElementById('etCompGrid');
  if (!COMP_VISUALS.length) {{
    grid.innerHTML = '<div style="color:#94a3b8;font-size:12.5px;">Đang tải ảnh mới nhất từ các kênh đối thủ…</div>';
    try {{
      const r = await fetch('/api/marketing-studio/competitor-visuals');
      const j = await r.json();
      if (j.ok) COMP_VISUALS = j.visuals || [];
    }} catch (e) {{}}
  }}
  if (!COMP_VISUALS.length) {{
    grid.innerHTML = '<div style="color:#94a3b8;font-size:12.5px;">Chưa có ảnh mới từ kênh công khai. Bạn hãy dùng Cách 1 phía trên để tải ảnh chụp bài đối thủ lên và biên tập ngay!</div>';
    return;
  }}
  grid.innerHTML = COMP_VISUALS.map((v, idx) => `
    <div onclick="runRadarCompetitorRemix(${{idx}})" style="background:#070b14;border:1px solid #1e293b;border-radius:10px;overflow:hidden;cursor:pointer;" onmouseover="this.style.borderColor='#38bdf8'" onmouseout="this.style.borderColor='#1e293b'">
      <img src="${{esc(v.image_url)}}" loading="lazy" style="width:100%;aspect-ratio:1/1;object-fit:cover;display:block;">
      <div style="padding:7px;font-size:11px;color:#cbd5e1;line-height:1.35;">
        <b style="color:#f59e0b;">${{esc(v.source)}}</b><br>${{esc((v.title || '').slice(0,55))}}
      </div>
    </div>`).join('');
}}

async function runRadarCompetitorRemix(idx) {{
  const v = COMP_VISUALS[idx];
  if (!v || !REMIX_POST_ID) return;
  const mode = (document.getElementById('etRemixMode') || {{}}).value || 'auto';
  document.getElementById('etRemixModal').style.display = 'none';
  showToast('⚡ Đang phân tích ảnh đối thủ ' + v.source + ' & biên tập lại theo phong cách EasyTrip…');
  const r = await fetch('/api/marketing-studio/post/remix-competitor', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ post_id: REMIX_POST_ID, competitor_image_url: v.image_url, competitor_source: v.source, competitor_caption: v.snippet || v.title, remix_mode: mode }})
  }});
  const j = await r.json();
  if (j.ok) {{ showToast('✅ Đã biên tập xong ảnh đối thủ theo phong cách EasyTrip!'); loadStudio(); }}
  else showToast('⚠️ ' + (j.error || 'Lỗi biên tập ảnh'));
}}

async function runCustomCompetitorRemix() {{
  if (!REMIX_POST_ID) return;
  const fileEl = document.getElementById('etCompFile');
  const urlEl = document.getElementById('etCompUrl');
  const mode = (document.getElementById('etRemixMode') || {{}}).value || 'auto';
  let imageDataUrl = null;
  if (fileEl && fileEl.files && fileEl.files[0]) {{
    imageDataUrl = await new Promise((resolve) => {{
      const fr = new FileReader();
      fr.onload = () => resolve(fr.result);
      fr.readAsDataURL(fileEl.files[0]);
    }});
  }}
  const compUrl = urlEl ? urlEl.value.trim() : '';
  if (!imageDataUrl && !compUrl) {{ showToast('⚠️ Hãy chọn file ảnh đối thủ hoặc dán URL ảnh trước!'); return; }}
  document.getElementById('etRemixModal').style.display = 'none';
  showToast('⚡ Đang phân tích & biên tập ảnh đối thủ theo phong cách EasyTrip…');
  const r = await fetch('/api/marketing-studio/post/remix-competitor', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ post_id: REMIX_POST_ID, image_data_url: imageDataUrl, competitor_image_url: compUrl || undefined, competitor_source: 'Ảnh đối thủ tải lên', remix_mode: mode }})
  }});
  const j = await r.json();
  if (j.ok) {{ showToast('✅ Đã biên tập xong ảnh theo phong cách EasyTrip!'); loadStudio(); }}
  else showToast('⚠️ ' + (j.error || 'Lỗi biên tập ảnh'));
}}

function copyPostBody(id) {{
  const el = document.getElementById('body_' + id);
  if (!el) return;
  navigator.clipboard.writeText(el.value).then(() => showToast('📋 Đã copy nội dung bài đăng!'));
}}

function applyData(rep) {{
  DATA = rep;
  const s = rep.summary || {{}};
  document.getElementById('metaLine').textContent = `Cập nhật: ${{rep.generated_at}} (Ca ${{rep.slot}}) · Lịch tự động: 14:00 & 22:00 hàng ngày`;
  document.getElementById('kPosts').textContent = s.market_posts_count || 0;
  document.getElementById('kTopic').textContent = s.top_customer_topic || '-';
  document.getElementById('kRecs').textContent = s.recommendations_count || 0;
  document.getElementById('kEngine').textContent = s.analysis_engine === 'gemini_ai' ? 'Phân tích bởi Gemini AI' : 'Phân tích tự động (Rule Engine)';
  document.getElementById('kTasks').textContent = `${{s.pending_tasks_count || 0}} / ${{s.total_tasks_count || 0}}`;
  document.getElementById('cPosts').textContent = s.market_posts_count || 0;
  document.getElementById('cTasks').textContent = s.pending_tasks_count || 0;
  render();
}}

async function loadData() {{
  const r = await fetch('/api/marketing-intel');
  const j = await r.json();
  if (j.ok) applyData(j.report);
}}

async function scanNow() {{
  showToast('Đang quét tin thị trường 4 khu vực & phân tích đối thủ…');
  const r = await fetch('/api/marketing-intel/scan', {{ method: 'POST', headers: {{'Content-Type':'application/json'}}, body: JSON.stringify({{ slot_label: 'MANUAL' }}) }});
  const j = await r.json();
  if (j.ok) {{ applyData(j.report); showToast('✅ Đã cập nhật phân tích thị trường mới nhất!'); }}
  else showToast('⚠️ ' + (j.error || 'Lỗi quét'));
}}

async function toggleTask(id, checked) {{
  const r = await fetch('/api/marketing-intel/task', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ task_id: id, status: checked ? 'DONE' : 'TODO' }})
  }});
  const j = await r.json();
  if (j.ok) {{ showToast(checked ? '✅ Đã đánh dấu hoàn thành!' : '↩️ Đã mở lại công việc'); loadData(); }}
}}

async function saveWatchlist() {{
  const raw = document.getElementById('wlChannels').value || '';
  const list = raw.split(',').map(x => x.trim()).filter(Boolean);
  const r = await fetch('/api/marketing-intel/watchlist', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ telegram_public_channels: list }})
  }});
  const j = await r.json();
  showToast(j.ok ? '✅ Đã lưu danh sách kênh đối thủ!' : '⚠️ Lỗi lưu');
}}

async function previewTg() {{
  document.getElementById('tgModal').classList.add('open');
  document.getElementById('tgBody').textContent = 'Đang tạo bản xem trước…';
  const r = await fetch('/api/marketing-intel/send-telegram', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ dry_run: true, force: true, slot_label: 'PREVIEW' }})
  }});
  const j = await r.json();
  document.getElementById('tgBody').textContent = j.ok ? j.message : (j.error || 'Lỗi');
}}

async function sendTgNow() {{
  if (!confirm('Gửi ngay bản tin phân tích thị trường & nhắc việc nhóm Marketing lên Telegram?')) return;
  showToast('Đang gửi Telegram…');
  const r = await fetch('/api/marketing-intel/send-telegram', {{
    method: 'POST', headers: {{'Content-Type':'application/json'}},
    body: JSON.stringify({{ dry_run: false, force: true, slot_label: 'MANUAL' }})
  }});
  const j = await r.json();
  showToast(j.ok ? '✅ Đã gửi nhắc việc Marketing lên Telegram!' : ('⚠️ ' + (j.error || 'Lỗi gửi')));
}}

function closeModal() {{ document.getElementById('tgModal').classList.remove('open'); }}
async function loadAiBrand() {{
  try {{
    const r = await fetch('/api/marketing-intel/ai-brand-audit');
    const j = await r.json();
    if (j && j.ok) {{
      AI_BRAND = j;
      document.getElementById('cAiBrand').textContent = (j.score || 0) + '%';
      document.getElementById('aiBrandHeadline').textContent = j.summary_line || 'Đã cập nhật';
      if (TAB === 'ai_brand') render();
    }}
  }} catch (e) {{}}
}}
async function scanAiBrandNow() {{
  showToast('🤖 Đang kiểm tra trực tiếp llms.txt, robots.txt, JSON-LD & MXH…');
  const r = await fetch('/api/marketing-intel/ai-brand-audit/scan', {{ method: 'POST', headers: {{'Content-Type':'application/json'}}, body: '{{}}' }});
  const j = await r.json();
  if (j && j.ok) {{
    AI_BRAND = j;
    document.getElementById('cAiBrand').textContent = (j.score || 0) + '%';
    document.getElementById('aiBrandHeadline').textContent = j.summary_line;
    if (TAB === 'ai_brand') render();
    showToast('✅ Đã cập nhật báo cáo nhận diện thương hiệu AI!');
  }} else showToast('⚠️ Lỗi quét AI Brand');
}}
async function loadTrafficCharts() {{
  try {{
    const r = await fetch('/api/marketing-intel/traffic-charts');
    const j = await r.json();
    if (j && j.ok) {{
      TRAFFIC_DATA = j;
      if (TAB === 'traffic') render();
    }}
  }} catch (e) {{}}
}}
loadData();
loadStudio();
loadAiBrand();
loadTrafficCharts();
</script>
{nav_ui.render_app_nav_bar('/marketing', is_admin=is_admin)}
</body>
</html>"""
