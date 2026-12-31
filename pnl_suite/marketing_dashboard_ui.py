"""
Giao diện Dashboard Chiến lược Marketing & Radar Thị trường EasyTrip (/marketing)
Tối giản, ngắn gọn, trực quan cho Quản lý & Nhóm Marketing (4 thị trường EN / RU / KO / VI).
"""


import shared_nav_ui as nav_ui


def render_marketing_dashboard_html(is_admin=False):
    admin_flag = "true" if is_admin else "false"
    admin_btns = (
        '<button class="btn" id="btnScanNow" onclick="scanNow()">🔄 Quét thị trường ngay</button>'
        '<button class="btn" id="btnPreviewTg" onclick="previewTg()">👁️ Xem tin Telegram</button>'
        '<button class="btn btn-primary" id="btnSendTg" onclick="sendTgNow()">📨 Nhắc việc Telegram</button>'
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
  .studio-post-grid {{
    display: grid; grid-template-columns: 300px 1fr; gap: 16px; align-items: start;
  }}
  @media (max-width: 768px) {{
    .studio-post-grid {{ grid-template-columns: 1fr; }}
  }}
  .lang-switch {{
    display: inline-flex; gap: 4px; background: #0b1220; border: 1px solid var(--border);
    padding: 3px; border-radius: 10px;
  }}
  .lang-btn {{
    border: none; background: transparent; color: var(--muted); padding: 5px 9px;
    border-radius: 7px; font-size: 12px; font-weight: 700; cursor: pointer;
  }}
  .lang-btn.active {{ background: var(--blue); color: #0f172a; }}
  [dir="rtl"] th, [dir="rtl"] td {{ text-align: right; }}
  [dir="rtl"] .badge {{ margin-right: 0; margin-left: 4px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="title-box">
      <h1 id="hdrTitle">📣 EasyTrip Marketing · Radar Thị trường &amp; Đối thủ</h1>
      <div class="sub" id="metaLine">Đang tải dữ liệu chiến lược…</div>
    </div>
    <div class="actions">
      <div class="lang-switch" role="group" aria-label="Language">
        <button type="button" class="lang-btn active" data-mkt-lang="vi" onclick="setMktLang('vi')">🇻🇳 VI</button>
        <button type="button" class="lang-btn" data-mkt-lang="ko" onclick="setMktLang('ko')">🇰🇷 한국어</button>
        <button type="button" class="lang-btn" data-mkt-lang="ar" onclick="setMktLang('ar')">🇸🇦 العربية</button>
      </div>
      {home_link}
      <a class="nav-link" id="navOps" href="/ops">Ops</a>
      <a class="nav-link" id="navThuChi" href="/thu-chi">Thu / Chi</a>
      {admin_btns}
    </div>
  </div>

  <div class="kpis">
    <div class="kpi blue">
      <div class="lbl" id="lblKPosts">📰 Tin thị trường mới</div>
      <div class="val" id="kPosts">-</div>
      <div class="hint" id="hintKPosts">Tự quét 2 lần/ngày: 14:00 &amp; 22:00</div>
    </div>
    <div class="kpi purple">
      <div class="lbl" id="lblKTopic">💬 Khách hỏi nhiều nhất</div>
      <div class="val" id="kTopic" style="font-size:17px;line-height:1.3">-</div>
      <div class="hint" id="kChatHint">Đọc 2 chiều Telegram/FB/Zalo/Web</div>
    </div>
    <div class="kpi amber">
      <div class="lbl" id="lblKRecs">🎯 Đề xuất Quản lý</div>
      <div class="val" id="kRecs">-</div>
      <div class="hint" id="kEngine">Đang phân tích…</div>
    </div>
    <div class="kpi green">
      <div class="lbl" id="lblKTasks">✅ Việc Marketing cần làm</div>
      <div class="val" id="kTasks">-</div>
      <div class="hint" id="hintKTasks">Tick hoàn thành &amp; nhắc qua Telegram</div>
    </div>
  </div>

  <div id="aiBrandBanner" class="kpi" style="margin-bottom:14px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px;border-color:rgba(56,189,248,0.35);background:linear-gradient(90deg,rgba(15,23,42,0.96),rgba(14,35,68,0.92))">
    <div>
      <div class="lbl" id="lblAiBanner" style="color:var(--blue)">🤖 BÁO CÁO NHẬN DIỆN THƯƠNG HIỆU AI &amp; BIG DATA (TỰ ĐỘNG 10:00 SÁNG HẰNG NGÀY)</div>
      <div id="aiBrandHeadline" style="font-size:15px;font-weight:700;margin-top:4px">Đang kiểm tra tín hiệu AI (Gemini, ChatGPT, Grok, Google, MXH)…</div>
    </div>
    <div style="display:flex;gap:8px;align-items:center">
      <button class="btn" id="btnAiDetail" onclick="switchTab('ai_brand')">📊 Xem chi tiết</button>
      <button class="btn btn-primary" id="btnAiScan" onclick="scanAiBrandNow()">🔄 Quét AI ngay</button>
    </div>
  </div>

  <div class="panel">
    <div class="toolbar">
      <div class="tabs">
        <button class="tab active" data-tab="studio" onclick="switchTab('studio')"><span id="tabLblStudio">✍️ AI Viết bài &amp; Tạo ảnh</span> (<span id="cStudio">0</span>)</button>
        <button class="tab" data-tab="copilot" onclick="switchTab('copilot')"><span id="tabLblCopilot">🎯 Săn Khách &amp; Bình Luận</span> (<span id="cCopilot">0</span>)</button>
        <button class="tab" data-tab="ai_brand" onclick="switchTab('ai_brand')"><span id="tabLblAiBrand">🤖 AI &amp; GEO Thương hiệu</span> (<span id="cAiBrand">-</span>)</button>
        <button class="tab" data-tab="traffic" onclick="switchTab('traffic')"><span id="tabLblTraffic">🥧 Biểu đồ Traffic (GA4)</span></button>
        <button class="tab" data-tab="strategy" onclick="switchTab('strategy')"><span id="tabLblStrategy">🎯 Đề xuất Quản lý &amp; Đối thủ</span></button>
        <button class="tab" data-tab="posts" onclick="switchTab('posts')"><span id="tabLblPosts">📰 Tin thị trường</span> (<span id="cPosts">0</span>)</button>
        <button class="tab" data-tab="chat" onclick="switchTab('chat')"><span id="tabLblChat">💬 Tín hiệu Khách đa kênh</span></button>
        <button class="tab" data-tab="tasks" onclick="switchTab('tasks')"><span id="tabLblTasks">✅ Việc nhóm Marketing</span> (<span id="cTasks">0</span>)</button>
        <button class="tab" data-tab="health" onclick="switchTab('health')"><span id="tabLblHealth">🛡️ Tự Kiểm Tra &amp; Vá Lỗi</span> (<span id="cHealth">-</span>)</button>
      </div>
      <div id="mktFilter" style="display:none">
        <select id="selMarket" class="btn" onchange="render()">
          <option value="ALL">Tất cả 6 thị trường</option>
          <option value="EN">Quốc tế (EN)</option>
          <option value="KO">Hàn Quốc (KO)</option>
          <option value="AR">Ả Rập &amp; UAE (AR)</option>
          <option value="RU">Nga &amp; CIS (RU)</option>
          <option value="ZH">Trung Quốc (ZH)</option>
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
      <span id="tgModalTitle">👁️ Xem trước tin nhắn nhắc việc Marketing (14:00 / 22:00)</span>
      <button class="btn" id="btnTgClose" onclick="closeModal()">Đóng</button>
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
let COPILOT_ITEMS = [];
let HEALTH_DATA = null;
let COPILOT_FILTER = 'ALL';
let CHAT_CHAN_FILTER = 'ALL';
let CHAT_TOPIC_FILTER = 'ALL';
let CHAT_QUERY = '';
let COMPOSE_STATE = {{ prompt: '', market: 'AUTO', channel: 'Facebook / Fanpage', service: 'AUTO', result: '', url: '', engine: '' }};
let DYN_TR = {{}};
let BRAND_ASSETS = [];
let COMP_VISUALS = [];
let PICKER_POST_ID = null;
let REMIX_POST_ID = null;
let TAB = 'studio';
let STUDIO_FILTER = 'ALL';
let MKT_LANG = 'vi';

const MKT_I18N = {{
  vi: {{
    hdrTitle: '📣 EasyTrip Marketing · Radar Thị trường & Đối thủ',
    lblKPosts: '📰 Tin thị trường mới',
    hintKPosts: 'Tự quét 2 lần/ngày: 14:00 & 22:00',
    lblKTopic: '💬 Khách hỏi nhiều nhất',
    kChatHint: 'Đọc 2 chiều Telegram/FB/Zalo/Web',
    lblKRecs: '🎯 Đề xuất Quản lý',
    lblKTasks: '✅ Việc Marketing cần làm',
    hintKTasks: 'Tick hoàn thành & nhắc qua Telegram',
    lblAiBanner: '🤖 BÁO CÁO NHẬN DIỆN THƯƠNG HIỆU AI & BIG DATA (TỰ ĐỘNG 10:00 SÁNG HẰNG NGÀY)',
    btnAiDetail: '📊 Xem chi tiết',
    btnAiScan: '🔄 Quét AI ngay',
    tabStudio: '✍️ AI Viết bài & Tạo ảnh',
    tabAiBrand: '🤖 AI & GEO Thương hiệu',
    tabTraffic: '🥧 Biểu đồ Traffic (GA4)',
    tabStrategy: '🎯 Đề xuất Quản lý & Đối thủ',
    tabPosts: '📰 Tin thị trường',
    tabChat: '💬 Tín hiệu Khách đa kênh',
    tabTasks: '✅ Việc nhóm Marketing',
    tabCopilot: '🎯 Săn Khách & Bình Luận',
    tabHealth: '🛡️ Tự Kiểm Tra & Vá Lỗi',
    emptyPosts: 'Không có bài viết nào phù hợp với bộ lọc thị trường hiện tại.',
    engineAi: 'Phân tích bởi Gemini AI',
    engineRule: 'Phân tích tự động (Rule Engine)',
    updatedPrefix: 'Cập nhật:',
    loading: 'Đang tải dữ liệu…',
    retry: '🔄 Tải lại',
    loadErr: 'Không thể tải dữ liệu. Vui lòng thử lại.',
    stAll: 'Tất cả bài',
    stDraft: '📝 Nháp chờ duyệt',
    stApproved: '✅ Đã duyệt',
    stPublished: '🚀 Đã đăng',
    secGaps: '🔍 Rà soát thiếu sót đa kênh của EasyTrip',
    secPosts: '✍️ Bài viết AI đề xuất & Ảnh có Logo EasyTrip',
    btnGenStudio: '✨ AI Đề xuất bài & Tạo ảnh có Logo mới',
    btnRemix: '⚡ Biên tập ảnh đối thủ',
    btnPicker: '🗂️ Kho ảnh EasyTrip',
    btnSave: '💾 Lưu sửa',
    btnApprove: '✅ Phê duyệt',
    btnCopy: '📋 Copy bài để đăng',
    btnPublished: '🚀 Đánh dấu Đã đăng',
    btnDownload: '⬇️ Tải ảnh',
    btnAiRegen: '✨ Tạo lại AI',
    lblBody: 'Nội dung bài đăng (chỉnh sửa nhẹ tại đây):',
    lblPrompt: 'Image Prompt (AI tự tạo — có thể sửa rồi bấm Tạo lại ảnh):',
    lblSummaryMgr: '🇻🇳 Tóm tắt cho Quản lý:',
    lblGapFix: '🎯 Khắc phục:',
    secAiTitle: '🤖 Báo cáo Nhận diện Thương hiệu AI & Big Data (Tự động 10:00 sáng GMT+7)',
    secAiRecs: '💡 Khuyến nghị tối ưu hóa AI & Mạng xã hội',
    secAiHist: '📅 Lịch sử quét gần đây',
    secTraffic: '🥧 Biểu đồ Traffic Nguồn, Thiết bị, Quốc gia & Trang đích',
    trafficGa4Note: 'Đang lấy số liệu chính thức 30 ngày gần nhất từ Google Analytics 4 Data API.',
    trafficSqNote: 'Đang hiển thị dữ liệu đo trực tiếp từ web (/ và /visa/).',
    lblDevices: 'THIẾT BỊ TRUY CẬP:',
    lblCountries: 'QUỐC GIA HÀNG ĐẦU:',
    lblPages: 'TRANG ĐÍCH / NGÔN NGỮ XEM NHIỀU:',
    lblVisits: 'lượt',
    secRecs: '🎯 Giải pháp kinh doanh đề xuất cho Quản lý EasyTrip',
    secComps: '⚔️ Phân tích chiến lược đối thủ & Phương án phản công',
    secAlerts: '🔥 Biến động nổi bật vừa ghi nhận',
    lblAction: 'Hành động:',
    lblImpact: 'Kỳ vọng:',
    lblCompDoing: 'Đối thủ đang làm:',
    lblCounter: 'EasyTrip phản công:',
    secChatTitle: '💬 Tín hiệu hội thoại 2 chiều gần đây',
    chatUserMsgs: 'tin khách',
    chatStaffMsgs: 'tin nhân viên/bot',
    chatTopTopics: 'Chủ đề khách hỏi nhiều nhất',
    chatLangDist: 'Phân bổ ngôn ngữ khách hàng (CRM)',
    chatRecentQs: 'Câu hỏi thực tế gần đây của khách',
    chatNoDb: 'ℹ️ Chưa có dữ liệu hội thoại 2 chiều hoặc chưa kết nối CRM SQLite.',
    secTasksTitle: '✅ Checklist công việc nhóm Marketing (Nhắc tự động lúc 14:00 & 22:00)',
    taskProgress: 'Tiến độ hoàn thành:',
    thDone: 'Xong', thMarket: 'Thị trường & Kênh', thTask: 'Đầu việc cụ thể', thDue: 'Hạn', thPrio: 'Ưu tiên',
    thSrc: 'Nguồn', thContent: 'Nội dung cập nhật mới nhất', thTime: 'Thời gian', thHead: 'Tiêu đề', thImp: 'Tác động',
    thChan: 'Kênh', thQ: 'Nội dung khách hỏi', thNeed: 'Nhóm nhu cầu',
    thDate: 'Ngày', thScore: 'Điểm AI/GEO', thTrig: 'Nguồn chạy',
    navOps: 'Vận hành', navThuChi: 'Thu / Chi', btnScanNow: '🔄 Quét thị trường ngay', btnPreviewTg: '👁️ Xem tin Telegram', btnSendTg: '📨 Nhắc việc Telegram',
    tgModalTitle: '👁️ Xem trước tin nhắn nhắc việc Marketing (14:00 / 22:00)', btnClose: 'Đóng',
    optAllMkt: 'Tất cả 6 thị trường', optEN: 'Quốc tế (EN)', optKO: 'Hàn Quốc (KO)', optAR: 'Ả Rập & UAE (AR)', optRU: 'Nga & CIS (RU)', optZH: 'Trung Quốc (ZH)', optVI: 'Chính sách VN (VI)',
    cmpTitle: '💬 AI Soạn Tin Nhắn / Thông Báo Khách Hàng (Chuẩn MXH + Link Web Chính Thức)',
    cmpOptAuto: '🌐 Tự nhận diện ngôn ngữ', cmpOptVI: '🇻🇳 Tiếng Việt (VI)', cmpOptEN: '🇬🇧 English (EN)', cmpOptRU: '🇷🇺 Русский (RU)', cmpOptKO: '🇰🇷 한국어 (KO)', cmpOptAR: '🇸🇦 العربية (AR)', cmpOptZH: '🇨🇳 中文 (ZH)',
    cmpChFB: '📘 Facebook / Fanpage', cmpChTG: '✈️ Telegram / Nhóm', cmpChChat: '💬 Zalo / WhatsApp / KakaoTalk', cmpChWeb: '📣 Thông báo Web / Email',
    cmpSvcAuto: '🎯 Tự chọn dịch vụ & link', cmpSvcVisa: '🛂 EasyTrip Visa & Visa Run (/visa/)', cmpSvcBSV: '👶 Babysitter Vietnam (/)', cmpSvcOverstay: '🚨 Overstay Khẩn cấp', cmpSvcFT: '⚡ VIP Airport Fast Track',
    cmpPh: 'Nhập yêu cầu cho AI (vd: Thông báo lịch xe Visa Run Mộc Bài cuối tuần này, hoặc lời chúc gửi khách)…',
    btnCompose: '✨ AI Soạn Ngay', cmpResLbl: '✅ Kết quả AI', btnOpenLink: '🔗 Mở link web', btnCopyRes: '📋 Copy gửi khách',
    copTitle: '🎯 Bộ Tự Quét Săn Khách Cộng Đồng (FB Groups · Reddit · Telegram · Tự chạy mỗi 30 phút)',
    btnAutoHunt: '🔍 Lưu Bộ Lọc & Tự Quét Ngay', btnBookmarklet: '📌 Bookmarklet FB Kín',
    copKwsLbl: '🔑 Từ khóa tự quét (cách nhau dấu phẩy):', copFbsLbl: '👥 Tên / Link Nhóm Facebook công khai:', copTgsLbl: '✈️ Kênh Telegram công khai:',
    copManualSum: '+ Dán thủ công 1 bài viết từ nhóm Facebook kín (nếu nhóm không cho Google index)',
    copSourcePh: 'Tên nhóm FB / Nguồn', copUrlPh: 'Link bài viết gốc (tùy chọn)', copTextPh: 'Dán nội dung bài hỏi cần AI gợi ý bình luận…', btnCapPost: '✨ Chấm điểm & Gợi ý bình luận',
    copAll: 'Tất cả', copNew: '🔥 Chờ bình luận', copCommented: '💬 Đã bình luận', copConverted: '💰 Đã chốt đơn',
    copSample: 'Mẫu', btnCopyOpen: '📋 Copy & Mở', btnMarkCommented: '💬 Đã bình luận', btnMarkConverted: '💰 Đã chốt đơn', btnMarkIgnore: '🙈 Bỏ qua',
    chatObjTitle: '🚧 Rào cản chốt đơn & Giờ vàng', chatNoObj: 'Chưa phát hiện rào cản nổi bật', chatPeakLbl: '⏰ Giờ cao điểm:',
    chatAllChans: 'Tất cả kênh (TG/FB/Zalo/WA/Kakao)', chatAllTopics: 'Tất cả chủ đề', chatSearchPh: 'Tìm từ khóa chat…',
    healTitle: '🛡️ Tự Kiểm Tra Hệ Thống & Vá Lỗi Tự Động', btnRunHeal: '🔧 Quét lỗi & Tự vá ngay', healFixedHdr: '✅ Đã tự động vá:',
    thItem: 'Hạng mục', thStatus: 'Trạng thái', thDetail: 'Chi tiết',
    trSite1: '1 · EasyTrip Visa (easytripvisa.com & /visa/)', trSite2: '2 · Babysitter Vietnam',
    topicMap: {{}}, objMap: {{}},
    tok: {{ HIGH: 'CAO', MEDIUM: 'TRUNG BÌNH', LOW: 'THẤP', DONE: 'HOÀN THÀNH', TODO: 'CHỜ LÀM', PASS: 'ĐẠT', FAIL: 'CẦN SỬA' }}
  }},
  ko: {{
    hdrTitle: '📣 EasyTrip 마케팅 코파일럿 · 시장·트래픽·콘텐츠 관제',
    lblKPosts: '📰 신규 시장 동향',
    hintKPosts: '매일 2회 자동 스캔: 14:00 & 22:00',
    lblKTopic: '💬 고객 최다 문의 주제',
    kChatHint: 'Telegram·FB·Zalo·웹 양방향 수집',
    lblKRecs: '🎯 관리자 전략 제안',
    lblKTasks: '✅ 마케팅 팀 할 일',
    hintKTasks: '완료 체크 & Telegram 자동 알림',
    lblAiBanner: '🤖 AI & 빅데이터 브랜드 인지도 보고서 (매일 오전 10:00 자동 점검)',
    btnAiDetail: '📊 상세 보기',
    btnAiScan: '🔄 지금 AI 스캔',
    tabStudio: '✍️ AI 콘텐츠 & 이미지 스튜디오',
    tabAiBrand: '🤖 AI & GEO 브랜드 진단',
    tabTraffic: '🥧 트래픽 분석 (GA4)',
    tabStrategy: '🎯 전략 제안 & 경쟁사 분석',
    tabPosts: '📰 시장 뉴스',
    tabChat: '💬 고객 다채널 시그널',
    tabTasks: '✅ 마케팅 업무 체크리스트',
    tabCopilot: '🎯 리드 헌팅 & 댓글 코파일럿',
    tabHealth: '🛡️ 자동 점검 & 자가 복구',
    emptyPosts: '현재 시장 필터에 해당하는 게시글이 없습니다.',
    engineAi: 'Gemini AI 분석',
    engineRule: '자동 규칙 엔진 분석',
    updatedPrefix: '업데이트:',
    loading: '데이터를 불러오는 중…',
    retry: '🔄 다시 불러오기',
    loadErr: '데이터를 불러오지 못했습니다. 다시 시도해 주세요.',
    stAll: '전체 게시물',
    stDraft: '📝 승인 대기',
    stApproved: '✅ 승인 완료',
    stPublished: '🚀 게시 완료',
    secGaps: '🔍 채널별 보완 필요 항목',
    secPosts: '✍️ AI 추천 게시물 & EasyTrip 로고 이미지 (수정 → 승인 → 복사 후 업로드)',
    btnGenStudio: '✨ 새 AI 게시물·로고 이미지 생성',
    btnRemix: '⚡ 경쟁사 이미지 리믹스',
    btnPicker: '🗂️ EasyTrip 이미지 보관함',
    btnSave: '💾 수정 저장',
    btnApprove: '✅ 승인하기',
    btnCopy: '📋 본문 복사',
    btnPublished: '🚀 게시 완료 표시',
    btnDownload: '⬇️ 이미지 저장',
    btnAiRegen: '✨ AI 이미지 재생성',
    lblBody: '게시물 본문 (직접 수정 가능):',
    lblPrompt: '이미지 프롬프트 (수정 후 재생성 가능):',
    lblSummaryMgr: '📌 관리자 요약:',
    lblGapFix: '🎯 해결 포인트:',
    secAiTitle: '🤖 AI & 빅데이터 브랜드 인지도 보고서 (매일 10:00 GMT+7)',
    secAiRecs: '💡 AI 검색 및 SNS 최적화 권장 사항',
    secAiHist: '📅 최근 스캔 이력',
    secTraffic: '🥧 유입 경로 · 기기 · 국가 · 인기 페이지 분석',
    trafficGa4Note: 'Google Analytics 4 Data API 최근 30일 공식 데이터 기준입니다.',
    trafficSqNote: '웹사이트(/ 및 /visa/) 실시간 자체 측정 데이터 기준입니다.',
    lblDevices: '접속 기기:',
    lblCountries: '상위 접속 국가:',
    lblPages: '인기 페이지 / 언어별 경로:',
    lblVisits: '회',
    secRecs: '🎯 관리자용 비즈니스 전략 제안',
    secComps: '⚔️ 경쟁사 동향 분석 & 대응 전략',
    secAlerts: '🔥 최근 주요 시장 변동 알림',
    lblAction: '실행 방안:',
    lblImpact: '기대 효과:',
    lblCompDoing: '경쟁사 동향:',
    lblCounter: 'EasyTrip 대응책:',
    secChatTitle: '💬 최근 양방향 고객 대화 시그널',
    chatUserMsgs: '고객 메시지',
    chatStaffMsgs: '직원/봇 응답',
    chatTopTopics: '고객 최다 질문 주제',
    chatLangDist: 'CRM 고객 언어 분포',
    chatRecentQs: '최근 실제 고객 질문',
    chatNoDb: 'ℹ️ 양방향 대화 데이터가 아직 없거나 CRM SQLite 연결을 확인 중입니다.',
    secTasksTitle: '✅ 마케팅 팀 업무 체크리스트 (14:00 & 22:00 자동 알림)',
    taskProgress: '완료 진행률:',
    thDone: '완료', thMarket: '시장 & 채널', thTask: '세부 업무', thDue: '기한', thPrio: '우선순위',
    thSrc: '출처', thContent: '최신 업데이트 내용', thTime: '시간', thHead: '제목', thImp: '영향',
    thChan: '채널', thQ: '고객 질문 내용', thNeed: '관심 주제',
    thDate: '날짜', thScore: 'AI/GEO 점수', thTrig: '실행 방식',
    navOps: '운영 관리', navThuChi: '수입·지출', btnScanNow: '🔄 지금 시장 스캔', btnPreviewTg: '👁️ 텔레그램 미리보기', btnSendTg: '📨 텔레그램 알림 발송',
    tgModalTitle: '👁️ 마케팅 팀 텔레그램 알림 미리보기 (14:00 / 22:00)', btnClose: '닫기',
    optAllMkt: '전체 6개 시장', optEN: '글로벌 (EN)', optKO: '대한민국 (KO)', optAR: '아랍·UAE (AR)', optRU: '러시아·CIS (RU)', optZH: '중국 (ZH)', optVI: '베트남 정책 (VI)',
    cmpTitle: '💬 AI 고객 메시지·공지 작성기 (SNS 표준 구조 + 공식 웹사이트 링크 자동 포함)',
    cmpOptAuto: '🌐 언어 자동 감지', cmpOptVI: '🇻🇳 베트남어 (VI)', cmpOptEN: '🇬🇧 영어 (EN)', cmpOptRU: '🇷🇺 러시아어 (RU)', cmpOptKO: '🇰🇷 한국어 (KO)', cmpOptAR: '🇸🇦 아랍어 (AR)', cmpOptZH: '🇨🇳 중국어 (ZH)',
    cmpChFB: '📘 페이스북 / 팬페이지', cmpChTG: '✈️ 텔레그램 / 채널', cmpChChat: '💬 카카오톡 / 왓츠앱 / 잘로', cmpChWeb: '📣 웹사이트 공지 / 이메일',
    cmpSvcAuto: '🎯 서비스·링크 자동 선택', cmpSvcVisa: '🛂 EasyTrip 비자 & 비자런 (/visa/)', cmpSvcBSV: '👶 Babysitter Vietnam (/)', cmpSvcOverstay: '🚨 오버스테이 긴급 지원', cmpSvcFT: '⚡ VIP 공항 패스트트랙',
    cmpPh: 'AI에게 작성할 내용을 입력하세요 (예: 이번 주말 목바이 비자런 버스 일정 안내, 또는 고객 감사 인사)…',
    btnCompose: '✨ AI 즉시 작성', cmpResLbl: '✅ AI 작성 결과', btnOpenLink: '🔗 웹 링크 열기', btnCopyRes: '📋 복사해서 발송',
    copTitle: '🎯 커뮤니티 자동 리드 헌팅 (페이스북 그룹 · 레딧 · 텔레그램 · 30분마다 자동 스캔)',
    btnAutoHunt: '🔍 필터 저장 & 지금 자동 스캔', btnBookmarklet: '📌 비공개 페이스북 북마클릿',
    copKwsLbl: '🔑 자동 스캔 키워드 (쉼표로 구분):', copFbsLbl: '👥 공개 페이스북 그룹명 / 링크:', copTgsLbl: '✈️ 공개 텔레그램 채널:',
    copManualSum: '+ 비공개 페이스북 그룹 게시글 수동 붙여넣기 (검색엔진 미노출 그룹용)',
    copSourcePh: '페이스북 그룹명 / 출처', copUrlPh: '원본 게시글 링크 (선택사항)', copTextPh: 'AI 댓글 추천을 받을 질문 내용을 붙여넣으세요…', btnCapPost: '✨ 의도 점수 분석 & 댓글 생성',
    copAll: '전체', copNew: '🔥 댓글 대기', copCommented: '💬 댓글 완료', copConverted: '💰 계약 전환',
    copSample: '추천', btnCopyOpen: '📋 복사 & 열기', btnMarkCommented: '💬 댓글 완료', btnMarkConverted: '💰 계약 전환', btnMarkIgnore: '🙈 무시',
    chatObjTitle: '🚧 결제 이탈 요인 & 골든 타임', chatNoObj: '특이 이탈 요인이 아직 없습니다', chatPeakLbl: '⏰ 문의 집중 시간대:',
    chatAllChans: '전체 채널 (텔레그램/FB/잘로/왓츠앱/카카오)', chatAllTopics: '전체 주제', chatSearchPh: '대화 키워드 검색…',
    healTitle: '🛡️ 시스템 자동 진단 & 자가 복구', btnRunHeal: '🔧 오류 점검 & 자동 복구', healFixedHdr: '✅ 자동 복구 완료 항목:',
    thItem: '점검 항목', thStatus: '상태', thDetail: '상세 내용',
    trSite1: '1 · EasyTrip 비자 (easytripvisa.com & /visa/)', trSite2: '2 · Babysitter Vietnam (베이비시터)',
    topicMap: {{ price_compare: '가격 및 패키지 비교', urgent_evisa: '긴급 전자비자 (1~4시간)', border_route: '국경 노선 (보이/목바이/라오바오)', overstay_policy: '비자 만료 / 오버스테이 / 여권', bus_seat_family: '버스 / 좌석 / 아동 동반', fast_track: 'VIP 공항 패스트트랙', babysitter_nanny: '베이비시터 / 아이 돌봄' }},
    objMap: {{ price_hesitation: '가격 부담 / 타사 비교', trust_concern: '신뢰도 / 사기 우려', urgent_time: '긴급 일정 / 출발 임박', doc_missing: '서류 미비 / 여권·아동 문제' }},
    tok: {{ HIGH: '높음', MEDIUM: '보통', LOW: '낮음', DONE: '완료', TODO: '대기', PASS: '통과', FAIL: '수정 필요' }}
  }},
  ar: {{
    hdrTitle: '📣 مساعد التسويق EasyTrip · رادار السوق والمنافسين',
    lblKPosts: '📰 أخبار السوق الجديدة',
    hintKPosts: 'فحص تلقائي مرتين يومياً: 14:00 و 22:00',
    lblKTopic: '💬 أكثر استفسارات العملاء',
    kChatHint: 'تحليل ثنائي الاتجاه (تيليجرام/فيسبوك/زالو/ويب)',
    lblKRecs: '🎯 توصيات الإدارة',
    lblKTasks: '✅ مهام فريق التسويق',
    hintKTasks: 'تأكيد الإنجاز وتنبيهات تيليجرام',
    lblAiBanner: '🤖 تقرير ظهور العلامة التجارية في الذكاء الاصطناعي والبيانات الضخمة (يومياً 10:00 صباحاً)',
    btnAiDetail: '📊 عرض التفاصيل',
    btnAiScan: '🔄 فحص AI الآن',
    tabStudio: '✍️ استوديو المحتوى والصور بالذكاء الاصطناعي',
    tabAiBrand: '🤖 ظهور العلامة في AI و GEO',
    tabTraffic: '🥧 إحصائيات الزيارات (GA4)',
    tabStrategy: '🎯 التوصيات والمنافسون',
    tabPosts: '📰 أخبار السوق',
    tabChat: '💬 إشارات العملاء متعددة القنوات',
    tabTasks: '✅ مهام فريق التسويق',
    tabCopilot: '🎯 اقتناص العملاء والتعليقات',
    tabHealth: '🛡️ الفحص والإصلاح التلقائي',
    emptyPosts: 'لا توجد منشورات مطابقة لفلتر السوق الحالي.',
    engineAi: 'تحليل Gemini AI',
    engineRule: 'تحليل تلقائي (Rule Engine)',
    updatedPrefix: 'آخر تحديث:',
    loading: 'جارٍ تحميل البيانات…',
    retry: '🔄 إعادة المحاولة',
    loadErr: 'تعذر تحميل البيانات. يرجى المحاولة مرة أخرى.',
    stAll: 'جميع المنشورات',
    stDraft: '📝 مسودة للمراجعة',
    stApproved: '✅ معتمد',
    stPublished: '🚀 منشور',
    secGaps: '🔍 مراجعة الفجوات التسويقية متعددة القنوات',
    secPosts: '✍️ منشورات مقترحة بالذكاء الاصطناعي وصور بشعار EasyTrip',
    btnGenStudio: '✨ توليد منشور وصورة جديدة بشعار الشركة',
    btnRemix: '⚡ تعديل صورة منافس',
    btnPicker: '🗂️ مكتبة صور EasyTrip',
    btnSave: '💾 حفظ التعديل',
    btnApprove: '✅ اعتماد',
    btnCopy: '📋 نسخ النص للنشر',
    btnPublished: '🚀 تحديد كمنشور',
    btnDownload: '⬇️ تنزيل الصورة',
    btnAiRegen: '✨ إعادة توليد AI',
    lblBody: 'نص المنشور (يمكنك التعديل هنا):',
    lblPrompt: 'وصف الصورة للذكاء الاصطناعي:',
    lblSummaryMgr: '📌 ملخص للإدارة:',
    lblGapFix: '🎯 يعالج:',
    secAiTitle: '🤖 تقرير ظهور العلامة في AI والبيانات الضخمة (10:00 صباحاً GMT+7)',
    secAiRecs: '💡 توصيات تحسين الظهور في الذكاء الاصطناعي والشبكات',
    secAiHist: '📅 سجل الفحص الأخير',
    secTraffic: '🥧 تحليل مصادر الزيارات والأجهزة والدول والصفحات',
    trafficGa4Note: 'بيانات رسمية لآخر 30 يوماً من Google Analytics 4 Data API.',
    trafficSqNote: 'بيانات قياس مباشر من الموقع (/ و /visa/).',
    lblDevices: 'الأجهزة المستخدمة:',
    lblCountries: 'أبرز الدول:',
    lblPages: 'أكثر الصفحات واللغات زيارة:',
    lblVisits: 'زيارة',
    secRecs: '🎯 حلول وتوصيات تجارية لإدارة EasyTrip',
    secComps: '⚔️ تحليل تحركات المنافسين وخطة الرد',
    secAlerts: '🔥 أبرز تحركات السوق المسجلة حديثاً',
    lblAction: 'الإجراء:',
    lblImpact: 'الأثر المتوقع:',
    lblCompDoing: 'ما يفعله المنافس:',
    lblCounter: 'رد EasyTrip:',
    secChatTitle: '💬 إشارات المحادثات ثنائية الاتجاه مؤخراً',
    chatUserMsgs: 'رسائل العملاء',
    chatStaffMsgs: 'ردود الموظفين/البوت',
    chatTopTopics: 'أكثر مواضيع استفسار العملاء',
    chatLangDist: 'توزيع لغات العملاء (CRM)',
    chatRecentQs: 'أسئلة العملاء الفعلية مؤخراً',
    chatNoDb: 'ℹ️ لا توجد بيانات محادثات ثنائية حالياً أو قاعدة CRM قيد الاتصال.',
    secTasksTitle: '✅ قائمة مهام فريق التسويق (تنبيه تلقائي 14:00 و 22:00)',
    taskProgress: 'نسبة الإنجاز:',
    thDone: 'تم', thMarket: 'السوق والقناة', thTask: 'المهمة المطلوبة', thDue: 'الموعد', thPrio: 'الأولوية',
    thSrc: 'المصدر', thContent: 'أحدث المستجدات', thTime: 'الوقت', thHead: 'العنوان', thImp: 'الأثر',
    thChan: 'القناة', thQ: 'استفسار العميل', thNeed: 'التصنيف',
    thDate: 'التاريخ', thScore: 'نقاط AI/GEO', thTrig: 'مصدر التشغيل',
    navOps: 'العمليات', navThuChi: 'الإيرادات والمصروفات', btnScanNow: '🔄 فحص السوق الآن', btnPreviewTg: '👁️ معاينة تيليجرام', btnSendTg: '📨 إرسال تنبيه تيليجرام',
    tgModalTitle: '👁️ معاينة رسالة مهام فريق التسويق (14:00 / 22:00)', btnClose: 'إغلاق',
    optAllMkt: 'جميع الأسواق الستة', optEN: 'الدولي (EN)', optKO: 'كوريا الجنوبية (KO)', optAR: 'الدول العربية والإمارات (AR)', optRU: 'روسيا (RU)', optZH: 'الصين (ZH)', optVI: 'سياسات فيتنام (VI)',
    cmpTitle: '💬 كاتب الرسائل والإعلانات بالذكاء الاصطناعي (تنسيق احترافي + رابط الموقع الرسمي)',
    cmpOptAuto: '🌐 كشف اللغة تلقائياً', cmpOptVI: '🇻🇳 الفيتنامية (VI)', cmpOptEN: '🇬🇧 الإنجليزية (EN)', cmpOptRU: '🇷🇺 الروسية (RU)', cmpOptKO: '🇰🇷 الكورية (KO)', cmpOptAR: '🇸🇦 العربية (AR)', cmpOptZH: '🇨🇳 الصينية (ZH)',
    cmpChFB: '📘 فيسبوك / صفحة المعجبين', cmpChTG: '✈️ تيليجرام / قناة', cmpChChat: '💬 واتساب / زالو / كاكاوتوك', cmpChWeb: '📣 إشعار الموقع / البريد',
    cmpSvcAuto: '🎯 اختيار الخدمة والرابط تلقائياً', cmpSvcVisa: '🛂 تأشيرة فيتنام وفيزا رن (/visa/)', cmpSvcBSV: '👶 جليسة الأطفال Babysitter Vietnam (/)', cmpSvcOverstay: '🚨 دعم تجاوز مدة الإقامة العاجل', cmpSvcFT: '⚡ خدمة المطار السريعة VIP',
    cmpPh: 'اكتب طلبك للذكاء الاصطناعي (مثال: إعلان تهنئة أو جدول رحلات فيزا رن هذا الأسبوع مع خصم)…',
    btnCompose: '✨ إنشاء بالذكاء الاصطناعي', cmpResLbl: '✅ النتيجة الجاهزة', btnOpenLink: '🔗 فتح رابط الموقع', btnCopyRes: '📋 نسخ للإرسال',
    copTitle: '🎯 الماسح التلقائي لاقتناص العملاء (مجموعات فيسبوك · ريديت · تيليجرام · كل 30 دقيقة)',
    btnAutoHunt: '🔍 حفظ الفلاتر والفحص الآن', btnBookmarklet: '📌 أداة المجموعات المغلقة',
    copKwsLbl: '🔑 كلمات البحث التلقائي (مفصولة بفاصلة):', copFbsLbl: '👥 أسماء / روابط مجموعات فيسبوك العامة:', copTgsLbl: '✈️ قنوات تيليجرام العامة:',
    copManualSum: '+ لصق منشور يدوياً من مجموعة فيسبوك مغلقة',
    copSourcePh: 'اسم المجموعة / المصدر', copUrlPh: 'رابط المنشور الأصلي (اختياري)', copTextPh: 'الصق نص سؤال العميل ليقترح الذكاء الاصطناعي أفضل رد…', btnCapPost: '✨ تحليل النية واقتراح الرد',
    copAll: 'الكل', copNew: '🔥 بانتظار الرد', copCommented: '💬 تم التعليق', copConverted: '💰 تم الحجز',
    copSample: 'نموذج', btnCopyOpen: '📋 نسخ وفتح', btnMarkCommented: '💬 تم التعليق', btnMarkConverted: '💰 تم الحجز', btnMarkIgnore: '🙈 تجاهل',
    chatObjTitle: '🚧 عوائق إتمام الحجز وأوقات الذروة', chatNoObj: 'لا توجد عوائق بارزة حالياً', chatPeakLbl: '⏰ ساعات الذروة:',
    chatAllChans: 'جميع القنوات (تيليجرام/فيسبوك/زالو/واتساب/كاكاو)', chatAllTopics: 'جميع المواضيع', chatSearchPh: 'ابحث في رسائل العملاء…',
    healTitle: '🛡️ الفحص الذاتي والإصلاح التلقائي للنظام', btnRunHeal: '🔧 فحص وإصلاح الآن', healFixedHdr: '✅ تم الإصلاح تلقائياً:',
    thItem: 'البند', thStatus: 'الحالة', thDetail: 'التفاصيل',
    trSite1: '1 · خدمات التأشيرة EasyTrip Visa (/visa/)', trSite2: '2 · خدمة جليسة الأطفال Babysitter Vietnam',
    topicMap: {{ price_compare: 'مقارنة الأسعار والباقات', urgent_evisa: 'تأشيرة إلكترونية عاجلة (1-4 ساعات)', border_route: 'رحلات الحدود (بو واي / موك باي / لاو باو)', overstay_policy: 'صلاحية التأشيرة وتجاوز المدة', bus_seat_family: 'الحافلات والمقاعد والأطفال', fast_track: 'استقبال المطار VIP Fast Track', babysitter_nanny: 'رعاية الأطفال وجليسة أطفال' }},
    objMap: {{ price_hesitation: 'التردد بسبب السعر', trust_concern: 'مخاوف الموثوقية والضمان', urgent_time: 'الاستعجال وضيق الوقت', doc_missing: 'نقص الوثائق أو الجواز' }},
    tok: {{ HIGH: 'عالي', MEDIUM: 'متوسط', LOW: 'منخفض', DONE: 'مكتمل', TODO: 'قيد الانتظار', PASS: 'مستوفى', FAIL: 'يحتاج إصلاح' }}
  }}
}};

function tMkt(key) {{
  return (MKT_I18N[MKT_LANG] && MKT_I18N[MKT_LANG][key]) || MKT_I18N.vi[key] || key;
}}
function tTok(tok) {{
  const map = (MKT_I18N[MKT_LANG] && MKT_I18N[MKT_LANG].tok) || MKT_I18N.vi.tok;
  return map[tok] || tok;
}}
function trDyn(s) {{
  const k = String(s || '').trim();
  if (!k || MKT_LANG === 'vi') return s || '';
  return DYN_TR[k] || s || '';
}}
async function loadDynTranslations(lang) {{
  if (!lang || lang === 'vi') {{ DYN_TR = {{}}; return; }}
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/i18n?lang=' + encodeURIComponent(lang), null, 30000);
    if (res.ok && res.data && res.data.translations) {{
      DYN_TR = res.data.translations;
      if (AI_BRAND && AI_BRAND.summary_line) {{
        document.getElementById('aiBrandHeadline').textContent = trDyn(AI_BRAND.summary_line);
      }}
      render();
    }}
  }} catch (e) {{}}
}}
function tTopic(code, fallback) {{
  const m = (MKT_I18N[MKT_LANG] && MKT_I18N[MKT_LANG].topicMap) || {{}};
  return m[code] || fallback || code;
}}
function tObj(code, fallback) {{
  const m = (MKT_I18N[MKT_LANG] && MKT_I18N[MKT_LANG].objMap) || {{}};
  return m[code] || fallback || code;
}}
function setMktLang(l) {{
  if (!MKT_I18N[l]) l = 'vi';
  MKT_LANG = l;
  try {{ localStorage.setItem('et_mkt_lang', l); }} catch (_) {{}}
  document.documentElement.lang = l;
  document.documentElement.dir = l === 'ar' ? 'rtl' : 'ltr';
  document.querySelectorAll('.lang-btn').forEach(b => b.classList.toggle('active', b.dataset.mktLang === l));
  const ids = [
    ['hdrTitle','hdrTitle'], ['lblKPosts','lblKPosts'], ['hintKPosts','hintKPosts'],
    ['lblKTopic','lblKTopic'], ['kChatHint','kChatHint'], ['lblKRecs','lblKRecs'],
    ['lblKTasks','lblKTasks'], ['hintKTasks','hintKTasks'], ['lblAiBanner','lblAiBanner'],
    ['btnAiDetail','btnAiDetail'], ['btnAiScan','btnAiScan'],
    ['navOps','navOps'], ['navThuChi','navThuChi'], ['btnScanNow','btnScanNow'],
    ['btnPreviewTg','btnPreviewTg'], ['btnSendTg','btnSendTg'], ['tgModalTitle','tgModalTitle'], ['btnTgClose','btnClose'],
    ['tabLblStudio','tabStudio'], ['tabLblCopilot','tabCopilot'], ['tabLblAiBrand','tabAiBrand'], ['tabLblTraffic','tabTraffic'],
    ['tabLblStrategy','tabStrategy'], ['tabLblPosts','tabPosts'], ['tabLblChat','tabChat'], ['tabLblTasks','tabTasks'], ['tabLblHealth','tabHealth']
  ];
  for (const [id, k] of ids) {{
    const el = document.getElementById(id);
    if (el) el.textContent = tMkt(k);
  }}
  const selM = document.getElementById('selMarket');
  if (selM && selM.options.length >= 7) {{
    const mKeys = ['optAllMkt','optEN','optKO','optAR','optRU','optZH','optVI'];
    for (let i = 0; i < 7; i++) selM.options[i].textContent = tMkt(mKeys[i]);
  }}
  if (DATA && DATA.chat_signals) {{
    const tps = DATA.chat_signals.topics || [];
    const kT = document.getElementById('kTopic');
    if (kT && tps.length) kT.textContent = tTopic(tps[0].code, tps[0].label);
  }}
  render();
  if (l !== 'vi') loadDynTranslations(l);
}}
(function initMktLang() {{
  try {{
    const qp = new URLSearchParams(window.location.search).get('lang');
    const saved = localStorage.getItem('et_mkt_lang');
    const initL = (qp && MKT_I18N[qp]) ? qp : ((saved && MKT_I18N[saved]) ? saved : 'vi');
    MKT_LANG = initL;
  }} catch (_) {{}}
}})();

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

  let html = `<div class="sec-title">${{esc(tMkt('secRecs'))}} (${{recs.length}})</div><div class="cards">`;
  for (const r of recs) {{
    const pCls = r.priority === 'HIGH' ? 'b-red' : 'b-amber';
    html += `<div class="card-item">
      <span class="badge ${{pCls}}">${{esc(tTok(r.priority))}}</span>
      <h3>${{esc(trDyn(r.title))}}</h3>
      <p><b>${{esc(tMkt('lblAction'))}}</b> ${{esc(trDyn(r.action))}}</p>
      <p style="color:var(--green)"><b>${{esc(tMkt('lblImpact'))}}</b> ${{esc(trDyn(r.expected_impact))}}</p>
    </div>`;
  }}
  html += '</div>';

  html += `<div class="sec-title">${{esc(tMkt('secComps'))}} (${{comps.length}})</div><div class="cards">`;
  for (const c of comps) {{
    html += `<div class="card-item">
      <span class="badge b-blue">${{esc(trDyn(c.segment))}}</span>
      <p><b>${{esc(tMkt('lblCompDoing'))}}</b> ${{esc(trDyn(c.observation))}}</p>
      <p><b>${{esc(tMkt('lblCounter'))}}</b> ${{esc(trDyn(c.counter_move))}}</p>
    </div>`;
  }}
  html += '</div>';

  if (alerts.length) {{
    html += `<div class="sec-title">${{esc(tMkt('secAlerts'))}}</div><table><thead><tr><th>${{esc(tMkt('thMarket'))}}</th><th>${{esc(tMkt('thHead'))}}</th><th>${{esc(tMkt('thImp'))}}</th></tr></thead><tbody>`;
    for (const a of alerts) {{
      html += `<tr><td><span class="badge b-purple">${{esc(a.market)}}</span></td><td><b>${{esc(trDyn(a.headline))}}</b></td><td style="color:var(--muted)">${{esc(trDyn(a.impact))}}</td></tr>`;
    }}
    html += '</tbody></table>';
  }}
  return html;
}}

function renderPosts() {{
  const sel = document.getElementById('selMarket').value;
  const rows = (DATA.market_posts || []).filter(p => sel === 'ALL' || p.market === sel);
  if (!rows.length) return `<div class="empty">${{esc(tMkt('emptyPosts'))}}</div>`;
  let html = `<table><thead><tr><th>${{esc(tMkt('thMarket'))}}</th><th>${{esc(tMkt('thSrc'))}}</th><th>${{esc(tMkt('thContent'))}}</th><th>Intent</th><th>${{esc(tMkt('thTime'))}}</th></tr></thead><tbody>`;
  for (const p of rows) {{
    const sc = Number(p.intent_score || 0);
    const scCls = sc >= 85 ? 'b-red' : (sc >= 70 ? 'b-amber' : 'b-gray');
    html += `<tr>
      <td><span class="badge b-blue">${{esc(p.market)}}</span></td>
      <td><b>${{esc(p.source)}}</b><br><span style="font-size:11px;color:var(--muted)">${{esc(p.channel_type)}}</span></td>
      <td>${{p.url ? `<a class="link" target="_blank" href="${{esc(p.url)}}">${{esc(p.title)}} ↗</a>` : esc(p.title)}}
        ${{p.recommended_service ? `<div style="font-size:11px;color:#38bdf8;margin-top:3px">🎯 ${{esc(p.recommended_service)}}</div>` : ''}}</td>
      <td><span class="badge ${{scCls}}">${{sc}}/100</span></td>
      <td style="color:var(--muted);white-space:nowrap">${{esc(p.published_at || '-')}}</td>
    </tr>`;
  }}
  html += '</tbody></table>';
  return html;
}}

function renderChat() {{
  const cs = DATA.chat_signals || {{}};
  if (!cs.available) return `<div class="empty">${{esc(tMkt('chatNoDb'))}}</div>`;
  const tw = cs.two_way_stats || {{}};
  let html = `<div class="sec-title">${{esc(tMkt('secChatTitle'))}} (${{tw.user_msgs || 0}} ${{esc(tMkt('chatUserMsgs'))}} · ${{tw.staff_msgs || 0}} ${{esc(tMkt('chatStaffMsgs'))}})</div>`;
  html += `<div class="cards"><div class="card-item"><h3>${{esc(tMkt('chatTopTopics'))}}</h3>`;
  const topics = cs.topics || [];
  if (!topics.length) html += `<p style="color:var(--muted)">${{esc(tMkt('chatNoDb'))}}</p>`;
  for (const t of topics) {{
    html += `<p>• <b>${{esc(tTopic(t.code, t.label))}}</b>: <span class="badge b-purple">${{t.count}} ${{esc(tMkt('lblVisits'))}}</span></p>`;
  }}
  html += `</div><div class="card-item"><h3>${{esc(tMkt('chatLangDist'))}}</h3>`;
  for (const l of (cs.languages || [])) {{
    html += `<p>• <b>${{esc(l.lang)}}</b>: <span class="badge b-blue">${{l.customers}}</span></p>`;
  }}
  html += '</div>';

  const objs = cs.objections || [];
  const peaks = cs.peak_hours || [];
  const ci = cs.conversion_insights || {{}};
  html += `<div class="card-item"><h3>${{esc(tMkt('chatObjTitle'))}}</h3>`;
  if (!objs.length) html += `<p style="color:var(--muted)">${{esc(tMkt('chatNoObj'))}}</p>`;
  for (const o of objs) {{
    html += `<p>• <b>${{esc(tObj(o.code, o.label))}}</b>: <span class="badge b-red">${{o.count}}</span></p>`;
  }}
  if (peaks.length) {{
    html += `<p style="margin-top:8px"><b>${{esc(tMkt('chatPeakLbl'))}}</b> ${{peaks.map(x => `<span class="badge b-amber">${{esc(x.hour)}} (${{x.count}})</span>`).join(' ')}}</p>`;
  }}
  if (ci.recommended_studio_angle && MKT_LANG === 'vi') {{
    html += `<p style="color:var(--green);margin-top:6px">💡 ${{esc(ci.recommended_studio_angle)}}</p>`;
  }}
  html += '</div></div>';

  const allQs = cs.recent_customer_questions || [];
  const chans = [...new Set(['Telegram', 'Facebook', 'Zalo', 'WhatsApp', 'KakaoTalk', 'Website', ...allQs.map(q => q.platform).filter(Boolean)])];
  const topicOpts = (cs.topics || []).map(t => ({{ raw: t.label, disp: tTopic(t.code, t.label) }}));
  const qs = allQs.filter(q => {{
    if (CHAT_CHAN_FILTER !== 'ALL' && q.platform !== CHAT_CHAN_FILTER) return false;
    if (CHAT_TOPIC_FILTER !== 'ALL' && !(q.topics || []).includes(CHAT_TOPIC_FILTER)) return false;
    if (CHAT_QUERY && !String(q.text || '').toLowerCase().includes(CHAT_QUERY.toLowerCase())) return false;
    return true;
  }});

  html += `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <span>${{esc(tMkt('chatRecentQs'))}} (${{qs.length}}/${{allQs.length}})</span>
    <div style="display:flex;gap:6px;flex-wrap:wrap;">
      <select class="btn" onchange="CHAT_CHAN_FILTER=this.value;render()">
        <option value="ALL" ${{CHAT_CHAN_FILTER==='ALL'?'selected':''}}>${{esc(tMkt('chatAllChans'))}}</option>
        ${{chans.map(c => `<option value="${{esc(c)}}" ${{CHAT_CHAN_FILTER===c?'selected':''}}>${{esc(c)}}</option>`).join('')}}
      </select>
      <select class="btn" onchange="CHAT_TOPIC_FILTER=this.value;render()">
        <option value="ALL" ${{CHAT_TOPIC_FILTER==='ALL'?'selected':''}}>${{esc(tMkt('chatAllTopics'))}}</option>
        ${{topicOpts.map(tp => `<option value="${{esc(tp.raw)}}" ${{CHAT_TOPIC_FILTER===tp.raw?'selected':''}}>${{esc(tp.disp)}}</option>`).join('')}}
      </select>
      <input class="wl-input" style="min-width:160px;padding:5px 9px;" value="${{esc(CHAT_QUERY)}}" oninput="CHAT_QUERY=this.value;render()" placeholder="${{esc(tMkt('chatSearchPh'))}}">
    </div>
  </div>`;
  if (qs.length) {{
    html += `<table><thead><tr><th>${{esc(tMkt('thChan'))}}</th><th>${{esc(tMkt('thTime'))}}</th><th>${{esc(tMkt('thQ'))}}</th><th>${{esc(tMkt('thNeed'))}}</th></tr></thead><tbody>`;
    for (const q of qs) {{
      html += `<tr><td><span class="badge b-gray">${{esc(q.platform)}}</span></td><td style="color:var(--muted);white-space:nowrap">${{esc(q.created_at)}}</td><td>${{esc(q.text)}}</td><td>${{(q.topics || []).map(x => `<span class="badge b-amber">${{esc(x)}}</span>`).join('')}}</td></tr>`;
    }}
    html += '</tbody></table>';
  }} else {{
    html += `<div class="empty">${{esc(tMkt('emptyPosts'))}}</div>`;
  }}
  return html;
}}

function renderTasks() {{
  const tasks = (DATA.strategy && DATA.strategy.marketing_tasks) || [];
  const doneCnt = tasks.filter(t => t.status === 'DONE').length;
  const pct = tasks.length ? Math.round((doneCnt * 100) / tasks.length) : 0;
  let html = `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <span>${{esc(tMkt('secTasksTitle'))}}</span>
    <span style="font-size:12px;color:#4ade80;">${{esc(tMkt('taskProgress'))}} ${{doneCnt}} / ${{tasks.length}} (${{pct}}%)</span>
  </div>`;
  if (!tasks.length) {{
    html += `<div class="empty">-</div>`;
  }} else {{
    html += `<table><thead><tr><th>${{esc(tMkt('thDone'))}}</th><th>${{esc(tMkt('thMarket'))}}</th><th>${{esc(tMkt('thTask'))}}</th><th>${{esc(tMkt('thDue'))}}</th><th>${{esc(tMkt('thPrio'))}}</th></tr></thead><tbody>`;
    for (const t of tasks) {{
      const isDone = t.status === 'DONE';
      html += `<tr class="${{isDone ? 'done-row' : ''}}">
        <td><input type="checkbox" ${{isDone ? 'checked' : ''}} onchange="toggleTask('${{esc(t.id)}}', this.checked)"></td>
        <td><span class="badge b-blue">${{esc(t.market)}}</span> ${{esc(t.channel)}}</td>
        <td><b>${{esc(trDyn(t.title))}}</b></td>
        <td style="color:var(--muted);white-space:nowrap">${{esc(t.due || '-')}}</td>
        <td><span class="badge ${{t.priority==='HIGH'?'b-red':'b-amber'}}">${{esc(tTok(t.priority))}}</span></td>
      </tr>`;
    }}
    html += '</tbody></table>';
  }}

  if (IS_ADMIN) {{
    const curChs = ((DATA.watchlist && DATA.watchlist.telegram_public_channels) || []).join(', ');
    html += `<div class="wl-box">
      <b style="font-size:12.5px">📡 Telegram Watchlist:</b>
      <input class="wl-input" id="wlChannels" value="${{esc(curChs)}}" placeholder="vd: nhatrang_visarun, vietnam_expat_news">
      <button class="btn" onclick="saveWatchlist()">💾</button>
    </div>`;
  }}
  return html;
}}

function renderStudio() {{
  const csBox = `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;background:rgba(56,189,248,0.08);">
    <span>${{esc(tMkt('cmpTitle'))}}</span>
  </div>
  <div style="padding:14px;border-bottom:1px solid var(--border);background:rgba(15,23,42,0.55);">
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;margin-bottom:8px;">
      <select id="cmpMarket" class="btn" onchange="COMPOSE_STATE.market=this.value">
        <option value="AUTO" ${{COMPOSE_STATE.market==='AUTO'?'selected':''}}>${{esc(tMkt('cmpOptAuto'))}}</option>
        <option value="VI" ${{COMPOSE_STATE.market==='VI'?'selected':''}}>${{esc(tMkt('cmpOptVI'))}}</option>
        <option value="EN" ${{COMPOSE_STATE.market==='EN'?'selected':''}}>${{esc(tMkt('cmpOptEN'))}}</option>
        <option value="RU" ${{COMPOSE_STATE.market==='RU'?'selected':''}}>${{esc(tMkt('cmpOptRU'))}}</option>
        <option value="KO" ${{COMPOSE_STATE.market==='KO'?'selected':''}}>${{esc(tMkt('cmpOptKO'))}}</option>
        <option value="AR" ${{COMPOSE_STATE.market==='AR'?'selected':''}}>${{esc(tMkt('cmpOptAR'))}}</option>
        <option value="ZH" ${{COMPOSE_STATE.market==='ZH'?'selected':''}}>${{esc(tMkt('cmpOptZH'))}}</option>
      </select>
      <select id="cmpChannel" class="btn" onchange="COMPOSE_STATE.channel=this.value">
        <option value="Facebook / Fanpage" ${{COMPOSE_STATE.channel==='Facebook / Fanpage'?'selected':''}}>${{esc(tMkt('cmpChFB'))}}</option>
        <option value="Telegram / Channel" ${{COMPOSE_STATE.channel==='Telegram / Channel'?'selected':''}}>${{esc(tMkt('cmpChTG'))}}</option>
        <option value="Zalo / WhatsApp / KakaoTalk" ${{COMPOSE_STATE.channel==='Zalo / WhatsApp / KakaoTalk'?'selected':''}}>${{esc(tMkt('cmpChChat'))}}</option>
        <option value="Email / Thông báo Web" ${{COMPOSE_STATE.channel==='Email / Thông báo Web'?'selected':''}}>${{esc(tMkt('cmpChWeb'))}}</option>
      </select>
      <select id="cmpService" class="btn" onchange="COMPOSE_STATE.service=this.value">
        <option value="AUTO" ${{COMPOSE_STATE.service==='AUTO'?'selected':''}}>${{esc(tMkt('cmpSvcAuto'))}}</option>
        <option value="VISA" ${{COMPOSE_STATE.service==='VISA'?'selected':''}}>${{esc(tMkt('cmpSvcVisa'))}}</option>
        <option value="BABYSITTER" ${{COMPOSE_STATE.service==='BABYSITTER'?'selected':''}}>${{esc(tMkt('cmpSvcBSV'))}}</option>
        <option value="OVERSTAY" ${{COMPOSE_STATE.service==='OVERSTAY'?'selected':''}}>${{esc(tMkt('cmpSvcOverstay'))}}</option>
        <option value="FAST_TRACK" ${{COMPOSE_STATE.service==='FAST_TRACK'?'selected':''}}>${{esc(tMkt('cmpSvcFT'))}}</option>
      </select>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:stretch;">
      <textarea id="composePrompt" rows="2" oninput="COMPOSE_STATE.prompt=this.value" onkeydown="if((event.ctrlKey||event.metaKey)&&event.key==='Enter')composeAiMessage(document.getElementById('btnComposeAi'))" style="flex:1;min-width:250px;background:#070b14;color:#f1f5f9;border:1px solid var(--border);border-radius:8px;padding:9px;font-size:13px;font-family:inherit;" placeholder="${{esc(tMkt('cmpPh'))}}">${{esc(COMPOSE_STATE.prompt)}}</textarea>
      <button class="btn btn-primary" id="btnComposeAi" onclick="composeAiMessage(this)" style="min-width:140px;font-weight:700;">${{esc(tMkt('btnCompose'))}}</button>
    </div>
    ${{COMPOSE_STATE.result ? `<div style="margin-top:10px;background:#070b14;border:1px solid rgba(56,189,248,0.4);border-radius:9px;padding:10px;">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
        <span style="font-size:12px;color:#38bdf8;font-weight:700;">${{esc(tMkt('cmpResLbl'))}} (${{esc(COMPOSE_STATE.market)}} · ${{esc(COMPOSE_STATE.engine)}})</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{COMPOSE_STATE.url ? `<a class="btn" style="padding:4px 9px;font-size:11.5px;text-decoration:none;" target="_blank" href="${{esc(COMPOSE_STATE.url)}}">${{esc(tMkt('btnOpenLink'))}}</a>` : ''}}
          <button class="btn btn-primary" style="padding:4px 10px;font-size:11.5px;" onclick="copyComposedText()">${{esc(tMkt('btnCopyRes'))}}</button>
        </div>
      </div>
      <textarea id="composeResult" rows="7" oninput="COMPOSE_STATE.result=this.value" style="width:100%;background:#0b1220;color:#f8fafc;border:1px solid var(--border);border-radius:8px;padding:9px;font-size:13px;line-height:1.55;font-family:inherit;">${{esc(COMPOSE_STATE.result)}}</textarea>
    </div>` : ''}}
  </div>`;

  if (!STUDIO) return csBox + `<div class="empty">${{esc(tMkt('loading'))}}</div>`;
  const gaps = STUDIO.gaps || [];
  const allPosts = STUDIO.posts || [];
  const posts = allPosts.filter(p => STUDIO_FILTER === 'ALL' || (p.status || 'DRAFT') === STUDIO_FILTER);

  let html = csBox + `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <span>${{esc(tMkt('secGaps'))}} (${{gaps.length}})</span>
    ${{IS_ADMIN ? `<button class="btn btn-primary" style="padding:6px 11px;font-size:12px;" onclick="generateStudioNow()">${{esc(tMkt('btnGenStudio'))}}</button>` : ''}}
  </div>`;

  if (gaps.length) {{
    html += '<div class="cards" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr));">';
    for (const g of gaps) {{
      html += `<div class="card-item">
        <span class="badge ${{g.severity==='HIGH'?'b-red':'b-amber'}}">${{esc(tTok(g.severity))}}</span>
        <span class="badge b-blue">${{esc(trDyn(g.channel))}}</span>
        <p style="margin-top:6px;">${{esc(trDyn(g.issue))}}</p>
        <p style="color:var(--green);"><b>${{esc(tMkt('lblGapFix'))}}</b> ${{esc(trDyn(g.fix))}}</p>
      </div>`;
    }}
    html += '</div>';
  }}

  html += `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <span>${{esc(tMkt('secPosts'))}} (${{posts.length}}/${{allPosts.length}})</span>
    <div style="display:flex;gap:6px;flex-wrap:wrap;">
      <button class="btn ${{STUDIO_FILTER==='ALL'?'btn-primary':''}}" style="padding:4px 9px;font-size:11.5px;" onclick="STUDIO_FILTER='ALL';render()">${{esc(tMkt('stAll'))}}</button>
      <button class="btn ${{STUDIO_FILTER==='DRAFT'?'btn-primary':''}}" style="padding:4px 9px;font-size:11.5px;" onclick="STUDIO_FILTER='DRAFT';render()">${{esc(tMkt('stDraft'))}}</button>
      <button class="btn ${{STUDIO_FILTER==='APPROVED'?'btn-primary':''}}" style="padding:4px 9px;font-size:11.5px;" onclick="STUDIO_FILTER='APPROVED';render()">${{esc(tMkt('stApproved'))}}</button>
      <button class="btn ${{STUDIO_FILTER==='PUBLISHED'?'btn-primary':''}}" style="padding:4px 9px;font-size:11.5px;" onclick="STUDIO_FILTER='PUBLISHED';render()">${{esc(tMkt('stPublished'))}}</button>
    </div>
  </div>`;
  if (!posts.length) return html + `<div class="empty">-</div>`;

  html += '<div style="display:flex;flex-direction:column;gap:14px;padding:14px;">';
  for (const p of posts) {{
    const stCls = p.status === 'APPROVED' ? 'b-green' : (p.status === 'PUBLISHED' ? 'b-purple' : 'b-amber');
    const stLbl = p.status === 'APPROVED' ? tMkt('stApproved') : (p.status === 'PUBLISHED' ? tMkt('stPublished') : tMkt('stDraft'));
    const recs = p.recommended_assets || [];
    const selId = p.selected_asset_id || '';
    const isOverlay = p.overlay_text !== false;
    const recThumbs = recs.map(r => {{
      const active = r.id === selId ? 'border:2px solid #38bdf8;box-shadow:0 0 0 2px rgba(56,189,248,0.35);' : 'border:1px solid var(--border);opacity:0.86;';
      return `<img src="${{esc(r.url)}}" title="${{esc(r.title)}}" onclick="regenImage('${{esc(p.id)}}','${{esc(r.id)}}',null)" style="width:44px;height:44px;object-fit:cover;border-radius:7px;cursor:pointer;${{active}}">`;
    }}).join('');
    html += `<div class="card-item studio-post-grid">
      <div style="display:flex;flex-direction:column;gap:8px;">
        ${{p.image_url
          ? `<img src="${{esc(p.image_url)}}" alt="Branded Post" style="width:100%;aspect-ratio:1/1;object-fit:cover;border-radius:10px;border:1px solid var(--border);background:#070b14;">`
          : `<div style="width:100%;aspect-ratio:1/1;border-radius:10px;border:1px dashed var(--border);display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12.5px;">-</div>`
        }}
        ${{recs.length && IS_ADMIN ? `
          <div style="background:#070b14;border:1px solid var(--border);border-radius:9px;padding:8px;">
            <div style="display:flex;gap:5px;flex-wrap:wrap;">${{recThumbs}}</div>
          </div>` : ''}}
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:7px 8px;font-size:12px;background:linear-gradient(135deg,#0f3a6e,#0d5c75);border-color:#38bdf8;color:#fff;font-weight:700;" onclick="openCompetitorRemix('${{esc(p.id)}}')">${{esc(tMkt('btnRemix'))}}</button>` : ''}}
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:6px 8px;font-size:11.5px;" onclick="openAssetPicker('${{esc(p.id)}}')">${{esc(tMkt('btnPicker'))}}</button>` : ''}}
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:6px 8px;font-size:11.5px;" onclick="regenImage('${{esc(p.id)}}','${{esc(selId)}}',${{!isOverlay}})">${{isOverlay ? '🏷️ Logo' : '✍️ Logo+Text'}}</button>` : ''}}
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${{IS_ADMIN ? `<button class="btn" style="flex:1;padding:7px 8px;font-size:12px;" onclick="regenImage('${{esc(p.id)}}','',null,true)">${{esc(tMkt('btnAiRegen'))}}</button>` : ''}}
          ${{p.image_url ? `<a class="btn btn-primary" style="flex:1;padding:7px 8px;font-size:12px;text-align:center;text-decoration:none;" href="${{esc(p.image_url)}}" download>${{esc(tMkt('btnDownload'))}}</a>` : ''}}
        </div>
        ${{p.remix_note ? `<div style="font-size:11px;color:#38bdf8;background:#070b14;border:1px solid #1e3a5f;border-radius:7px;padding:6px 8px;line-height:1.4;">⚡ <b>Remix:</b> ${{esc(p.remix_note)}}</div>` : ''}}
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;">
        <div>
          <span class="badge b-blue">${{esc(p.market)}}</span>
          <span class="badge b-gray">${{esc(p.channel)}}</span>
          <span class="badge ${{stCls}}">${{esc(stLbl)}}</span>
        </div>
        <div style="font-size:12.5px;color:var(--amber);"><b>${{esc(tMkt('lblGapFix'))}}</b> ${{esc(trDyn(p.gap_addressed))}}</div>
        <div style="font-size:12.5px;color:#94a3b8;"><b>${{esc(tMkt('lblSummaryMgr'))}}</b> ${{esc(trDyn(p.vi_summary))}}</div>
        <label style="font-size:11.5px;color:var(--muted);font-weight:700;">${{esc(tMkt('lblBody'))}}</label>
        <textarea id="body_${{esc(p.id)}}" rows="7" style="width:100%;background:#070b14;color:#f1f5f9;border:1px solid var(--border);border-radius:8px;padding:9px;font-size:13px;line-height:1.5;font-family:inherit;">${{esc(p.body)}}</textarea>
        <label style="font-size:11.5px;color:var(--muted);font-weight:700;">${{esc(tMkt('lblPrompt'))}}</label>
        <textarea id="prompt_${{esc(p.id)}}" rows="2" style="width:100%;background:#070b14;color:#94a3b8;border:1px solid var(--border);border-radius:8px;padding:7px 9px;font-size:12px;font-family:inherit;">${{esc(p.image_prompt)}}</textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:4px;">
          <button class="btn" onclick="savePost('${{esc(p.id)}}', null)">${{esc(tMkt('btnSave'))}}</button>
          <button class="btn btn-primary" onclick="savePost('${{esc(p.id)}}', 'APPROVED')">${{esc(tMkt('btnApprove'))}}</button>
          <button class="btn" onclick="copyPostBody('${{esc(p.id)}}')">${{esc(tMkt('btnCopy'))}}</button>
          <button class="btn" onclick="savePost('${{esc(p.id)}}', 'PUBLISHED')">${{esc(tMkt('btnPublished'))}}</button>
        </div>
      </div>
    </div>`;
  }}
  html += '</div>';
  return html;
}}

function renderAiBrand() {{
  if (!AI_BRAND) return `<div class="empty">${{esc(tMkt('loading'))}}</div>`;
  const chks = AI_BRAND.checks || [];
  const recs = AI_BRAND.recommendations || [];
  const hist = AI_BRAND.history || [];
  let html = `<div class="sec-title">${{esc(tMkt('secAiTitle'))}} · ${{esc(AI_BRAND.score)}}% (${{esc(AI_BRAND.passed)}}/${{esc(AI_BRAND.total)}}) · ${{esc(AI_BRAND.checked_at || '-')}}</div><div class="cards">`;
  for (const c of chks) {{
    const cls = c.ok ? 'b-green' : 'b-red';
    const lbl = c.ok ? tTok('PASS') : tTok('FAIL');
    html += `<div class="card-item">
      <span class="badge ${{cls}}">${{esc(lbl)}}</span>
      <h3>${{esc(c.name)}}</h3>
      <p style="color:var(--muted)">${{esc(c.detail)}}</p>
    </div>`;
  }}
  html += '</div>';
  if (recs.length) {{
    html += `<div class="sec-title">${{esc(tMkt('secAiRecs'))}}</div><div class="cards">`;
    for (const r of recs) {{
      html += `<div class="card-item"><p>${{esc(r)}}</p></div>`;
    }}
    html += '</div>';
  }}
  if (hist.length) {{
    html += `<div class="sec-title">${{esc(tMkt('secAiHist'))}}</div><table><thead><tr><th>${{esc(tMkt('thDate'))}}</th><th>${{esc(tMkt('thTime'))}}</th><th>${{esc(tMkt('thScore'))}}</th><th>${{esc(tMkt('thTrig'))}}</th></tr></thead><tbody>`;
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
  if (!total) return '<div style="width:150px;height:150px;border-radius:50%;border:14px solid #1e293b;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:12px">-</div>';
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
  return `<svg width="150" height="150" viewBox="0 0 150 150" style="flex-shrink:0">${{segs}}<text x="75" y="72" text-anchor="middle" fill="#f8fafc" font-size="18" font-weight="800">${{total}}</text><text x="75" y="90" text-anchor="middle" fill="#94a3b8" font-size="10">${{esc(tMkt('lblVisits'))}}</text></svg>`;
}}

function _renderSitePieCard(title, siteData) {{
  const d = siteData || {{ total: 0, sources: [], devices: [], top_countries: [], top_pages: [], data_mode: 'first_party_sqlite' }};
  const palette = ['#38bdf8','#4ade80','#f472b6','#fbbf24','#a78bfa','#fb7185','#94a3b8'];
  const total = d.total || 0;
  const modeTag = d.data_mode === 'ga4_api'
    ? '<span class="badge b-green">GA4 Data API (30d)</span>'
    : '<span class="badge b-amber">First-Party Live</span>';
  let leg = '';
  (d.sources || []).forEach((it, idx) => {{
    const pct = total ? Math.round((it.count || 0) * 100 / total) : 0;
    const col = palette[idx % palette.length];
    leg += `<div style="display:flex;justify-content:space-between;align-items:center;font-size:12.5px;margin:4px 0"><span style="display:flex;align-items:center;gap:6px"><i style="width:10px;height:10px;border-radius:50%;background:${{col}};display:inline-block"></i>${{esc(it.label)}}</span><b>${{it.count}} (${{pct}}%)</b></div>`;
  }});
  const devBadges = (d.devices || []).map(x => `<span class="badge b-blue">${{esc(x.label)}}: ${{x.count}}</span>`).join(' ') || '<span class="badge b-gray">-</span>';
  const countryBadges = (d.top_countries || []).map(x => `<span class="badge b-purple">${{esc(x.label)}}: ${{x.count}}</span>`).join(' ');
  const pageBadges = (d.top_pages || []).map(x => `<span class="badge b-gray" style="margin-bottom:4px">${{esc(x.label)}}: ${{x.count}}</span>`).join(' ');
  return `<div class="card-item">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:10px">
      <h3 style="margin:0">${{esc(title)}}</h3>${{modeTag}}
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:16px;align-items:center">
      ${{_donutSvg(d.sources || [])}}
      <div style="flex:1;min-width:190px">${{leg || '<div style="color:var(--muted);font-size:12.5px">-</div>'}}</div>
    </div>
    <div style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border)">
      <div style="font-size:11px;color:var(--muted);margin-bottom:4px">${{esc(tMkt('lblDevices'))}}</div>
      ${{devBadges}}
    </div>
    ${{countryBadges ? `<div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--border)"><div style="font-size:11px;color:var(--muted);margin-bottom:4px">${{esc(tMkt('lblCountries'))}}</div>${{countryBadges}}</div>` : ''}}
    ${{pageBadges ? `<div style="margin-top:10px;padding-top:8px;border-top:1px solid var(--border)"><div style="font-size:11px;color:var(--muted);margin-bottom:4px">${{esc(tMkt('lblPages'))}}</div>${{pageBadges}}</div>` : ''}}
  </div>`;
}}

function renderTrafficCharts() {{
  if (!TRAFFIC_DATA) return `<div class="empty">${{esc(tMkt('loading'))}}</div>`;
  const note = TRAFFIC_DATA.ga4_configured ? tMkt('trafficGa4Note') : tMkt('trafficSqNote');
  return `<div class="sec-title">${{esc(tMkt('secTraffic'))}} · ${{esc(note)}}</div>
    <div class="cards">
      ${{_renderSitePieCard(tMkt('trSite1'), TRAFFIC_DATA.visa)}}
      ${{_renderSitePieCard(tMkt('trSite2'), TRAFFIC_DATA.babysitter)}}
    </div>`;
}}

function renderCopilot() {{
  const items = (COPILOT_ITEMS || []).filter(x => COPILOT_FILTER === 'ALL' || (x.status || 'NEW') === COPILOT_FILTER);
  const wl = (DATA && DATA.watchlist) || {{}};
  const defKws = (wl.auto_keywords && wl.auto_keywords.length) ? wl.auto_keywords.join(', ') : 'Vietnam visa run, Moc Bai, babysitter Nha Trang, Fast Track, overstay Vietnam';
  const defGrps = (wl.fb_groups && wl.fb_groups.length) ? wl.fb_groups.join(', ') : 'Expats in Nha Trang, Da Nang Expats, Expats in Ho Chi Minh City';
  const defTgs = (wl.telegram_public_channels || []).join(', ');
  const bmHref = `javascript:(function(){{var t=window.getSelection().toString().trim()||document.title;var u=location.href;window.open('${{location.origin}}/marketing?capture='+encodeURIComponent(JSON.stringify({{title:t.slice(0,160),text:t,url:u,source:'Facebook Group'}})),'_blank');}})();`;
  let html = `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <span>${{esc(tMkt('copTitle'))}}</span>
    <div style="display:flex;gap:6px;flex-wrap:wrap;">
      <button class="btn btn-primary" id="btnAutoHunt" onclick="autoHuntNow(this)">${{esc(tMkt('btnAutoHunt'))}}</button>
      <a class="btn" href="${{esc(bmHref)}}" onclick="event.preventDefault();showToast(tMkt('btnBookmarklet'));">${{esc(tMkt('btnBookmarklet'))}}</a>
    </div>
  </div>
  <div style="padding:14px;border-bottom:1px solid var(--border);background:rgba(15,23,42,0.5);">
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;margin-bottom:8px;">
      <div>
        <div style="font-size:11px;color:var(--muted);margin-bottom:4px;">${{esc(tMkt('copKwsLbl'))}}</div>
        <input id="huntKeywords" class="wl-input" style="width:100%;" value="${{esc(defKws)}}">
      </div>
      <div>
        <div style="font-size:11px;color:var(--muted);margin-bottom:4px;">${{esc(tMkt('copFbsLbl'))}}</div>
        <input id="huntFbGroups" class="wl-input" style="width:100%;" value="${{esc(defGrps)}}">
      </div>
      <div>
        <div style="font-size:11px;color:var(--muted);margin-bottom:4px;">${{esc(tMkt('copTgsLbl'))}}</div>
        <input id="huntTgChannels" class="wl-input" style="width:100%;" value="${{esc(defTgs)}}">
      </div>
    </div>
    <details style="margin-top:6px;">
      <summary style="cursor:pointer;font-size:12px;color:#38bdf8;">${{esc(tMkt('copManualSum'))}}</summary>
      <div style="margin-top:8px;display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px;">
        <input id="capSource" class="wl-input" placeholder="${{esc(tMkt('copSourcePh'))}}" value="Facebook Group">
        <input id="capUrl" class="wl-input" placeholder="${{esc(tMkt('copUrlPh'))}}">
        <select id="capMarket" class="btn">
          <option value="AUTO">${{esc(tMkt('cmpOptAuto'))}}</option>
          <option value="EN">${{esc(tMkt('cmpOptEN'))}}</option>
          <option value="RU">${{esc(tMkt('cmpOptRU'))}}</option>
          <option value="KO">${{esc(tMkt('cmpOptKO'))}}</option>
          <option value="AR">${{esc(tMkt('cmpOptAR'))}}</option>
          <option value="ZH">${{esc(tMkt('cmpOptZH'))}}</option>
          <option value="VI">${{esc(tMkt('cmpOptVI'))}}</option>
        </select>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">
        <textarea id="capText" rows="2" style="flex:1;min-width:240px;background:#070b14;color:#f1f5f9;border:1px solid var(--border);border-radius:8px;padding:8px;font-size:13px;font-family:inherit;" placeholder="${{esc(tMkt('copTextPh'))}}"></textarea>
        <button class="btn btn-primary" id="btnCapturePost" onclick="submitCapturePost(this)">${{esc(tMkt('btnCapPost'))}}</button>
      </div>
    </details>
  </div>
  <div style="padding:10px 14px;display:flex;gap:6px;flex-wrap:wrap;border-bottom:1px solid var(--border);">
    <button class="btn ${{COPILOT_FILTER==='ALL'?'btn-primary':''}}" style="padding:4px 10px;font-size:12px;" onclick="COPILOT_FILTER='ALL';render()">${{esc(tMkt('copAll'))}} (${{(COPILOT_ITEMS||[]).length}})</button>
    <button class="btn ${{COPILOT_FILTER==='NEW'?'btn-primary':''}}" style="padding:4px 10px;font-size:12px;" onclick="COPILOT_FILTER='NEW';render()">${{esc(tMkt('copNew'))}}</button>
    <button class="btn ${{COPILOT_FILTER==='COMMENTED'?'btn-primary':''}}" style="padding:4px 10px;font-size:12px;" onclick="COPILOT_FILTER='COMMENTED';render()">${{esc(tMkt('copCommented'))}}</button>
    <button class="btn ${{COPILOT_FILTER==='CONVERTED'?'btn-primary':''}}" style="padding:4px 10px;font-size:12px;" onclick="COPILOT_FILTER='CONVERTED';render()">${{esc(tMkt('copConverted'))}}</button>
  </div>`;

  if (!items.length) return html + `<div class="empty">${{esc(tMkt('emptyPosts'))}}</div>`;
  html += `<div class="cards" style="grid-template-columns:1fr;">`;
  for (const it of items) {{
    const sc = Number(it.intent_score || 0);
    const scCls = sc >= 85 ? 'b-red' : (sc >= 70 ? 'b-amber' : 'b-blue');
    const stCls = it.status === 'CONVERTED' ? 'b-green' : (it.status === 'COMMENTED' ? 'b-purple' : 'b-amber');
    const sugs = it.suggested_comments || [];
    html += `<div class="card-item">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;margin-bottom:6px;">
        <div>
          <span class="badge ${{scCls}}">🔥 Intent ${{sc}}/100</span>
          <span class="badge b-blue">${{esc(it.market)}}</span>
          <span class="badge b-gray">${{esc(it.source)}}</span>
          <span class="badge ${{stCls}}">${{esc(it.status)}}</span>
        </div>
        <div style="font-size:11.5px;color:var(--muted)">🎯 ${{esc(it.recommended_service)}} · ${{esc(it.captured_at || '')}}</div>
      </div>
      <h3 style="margin-bottom:4px;">${{it.url ? `<a class="link" target="_blank" href="${{esc(it.url)}}">${{esc(it.title)}} ↗</a>` : esc(it.title)}}</h3>
      ${{it.snippet ? `<p style="color:var(--muted);margin-bottom:8px;">${{esc(it.snippet)}}</p>` : ''}}
      <div style="display:flex;flex-direction:column;gap:6px;margin:8px 0;">
        ${{sugs.map((sg, idx) => `<div style="background:#070b14;border:1px solid var(--border);border-radius:8px;padding:8px;display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
          <div style="font-size:12.5px;line-height:1.45;flex:1;"><b>${{esc(tMkt('copSample'))}} ${{idx+1}}:</b> ${{esc(sg)}}</div>
          <button class="btn" style="padding:5px 9px;font-size:11.5px;white-space:nowrap;" onclick="copyCommentAndOpen('${{esc(it.id)}}', ${{idx}}, '${{esc(it.url || '')}}')">${{esc(tMkt('btnCopyOpen'))}}</button>
        </div>`).join('')}}
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;">
        <button class="btn" style="padding:5px 9px;font-size:11.5px;" onclick="setCommentStatus('${{esc(it.id)}}','COMMENTED')">${{esc(tMkt('btnMarkCommented'))}}</button>
        <button class="btn btn-primary" style="padding:5px 9px;font-size:11.5px;" onclick="setCommentStatus('${{esc(it.id)}}','CONVERTED')">${{esc(tMkt('btnMarkConverted'))}}</button>
        <button class="btn" style="padding:5px 9px;font-size:11.5px;" onclick="setCommentStatus('${{esc(it.id)}}','IGNORED')">${{esc(tMkt('btnMarkIgnore'))}}</button>
      </div>
    </div>`;
  }}
  html += `</div>`;
  return html;
}}

function renderHealth() {{
  if (!HEALTH_DATA) return `<div class="empty">${{esc(tMkt('loading'))}}</div>`;
  const h = HEALTH_DATA;
  const stBadge = h.overall_status === 'HEALTHY' ? 'b-green' : (h.overall_status === 'DEGRADED' ? 'b-amber' : 'b-red');
  let html = `<div class="sec-title" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
    <span>${{esc(tMkt('healTitle'))}} · <span class="badge ${{stBadge}}">${{esc(h.overall_status)}}</span> <span style="font-size:12px;color:var(--muted)">(${{esc(h.checked_at)}})</span></span>
    <button class="btn btn-primary" onclick="runSelfHealNow(this)">${{esc(tMkt('btnRunHeal'))}}</button>
  </div>`;
  if ((h.fixed_actions || []).length) {{
    html += `<div style="margin:12px 14px;padding:10px 12px;background:rgba(34,197,94,0.12);border:1px solid rgba(34,197,94,0.35);border-radius:8px;font-size:13px;">
      <b>${{esc(tMkt('healFixedHdr'))}} (${{h.fixed_actions.length}})</b><br>${{h.fixed_actions.map(x => '• ' + esc(x)).join('<br>')}}
    </div>`;
  }}
  html += `<table><thead><tr><th>${{esc(tMkt('thItem'))}}</th><th>${{esc(tMkt('thStatus'))}}</th><th>${{esc(tMkt('thDetail'))}}</th></tr></thead><tbody>`;
  for (const c of (h.checks || [])) {{
    const cls = (c.status === 'PASS' || c.status === 'FIXED') ? 'b-green' : (c.status === 'WARN' ? 'b-amber' : 'b-red');
    html += `<tr><td><b>${{esc(trDyn(c.name))}}</b></td><td><span class="badge ${{cls}}">${{esc(c.status)}}</span></td><td style="color:var(--muted)">${{esc(trDyn(c.detail))}}</td></tr>`;
  }}
  html += `</tbody></table>`;
  return html;
}}

function render() {{
  const box = document.getElementById('content');
  if (TAB === 'studio') {{ box.innerHTML = renderStudio(); return; }}
  if (TAB === 'copilot') {{ box.innerHTML = renderCopilot(); return; }}
  if (TAB === 'health') {{ box.innerHTML = renderHealth(); return; }}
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
  document.getElementById('metaLine').textContent = `${{tMkt('updatedPrefix')}} ${{rep.generated_at}} (${{rep.slot}}) · 14:00 & 22:00`;
  document.getElementById('kPosts').textContent = s.market_posts_count || 0;
  const topT = (rep.chat_signals && rep.chat_signals.topics && rep.chat_signals.topics[0]) || null;
  document.getElementById('kTopic').textContent = topT ? tTopic(topT.code, topT.label) : (s.top_customer_topic || '-');
  document.getElementById('kRecs').textContent = s.recommendations_count || 0;
  document.getElementById('kEngine').textContent = s.analysis_engine === 'gemini_ai' ? tMkt('engineAi') : tMkt('engineRule');
  document.getElementById('kTasks').textContent = `${{s.pending_tasks_count || 0}} / ${{s.total_tasks_count || 0}}`;
  document.getElementById('cPosts').textContent = s.market_posts_count || 0;
  document.getElementById('cTasks').textContent = s.pending_tasks_count || 0;
  const activeTag = document.activeElement && document.activeElement.tagName;
  if (!(TAB === 'studio' && (activeTag === 'TEXTAREA' || activeTag === 'INPUT' || activeTag === 'SELECT'))) {{
    render();
  }}
}}

async function composeAiMessage(btn) {{
  const prompt = (document.getElementById('composePrompt').value || '').trim();
  const market = document.getElementById('cmpMarket').value || 'AUTO';
  const channel = document.getElementById('cmpChannel').value || 'Facebook / Fanpage';
  const service = document.getElementById('cmpService').value || 'AUTO';
  COMPOSE_STATE.prompt = prompt;
  COMPOSE_STATE.market = market;
  COMPOSE_STATE.channel = channel;
  COMPOSE_STATE.service = service;
  if (!prompt) {{ showToast('⚠️ Hãy nhập yêu cầu để AI soạn nội dung!'); return; }}
  if (btn) btn.disabled = true;
  showToast('✨ AI đang soạn tin nhắn chuẩn MXH & gắn link web…');
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/compose', {{
      method: 'POST', headers: {{'Content-Type':'application/json'}},
      body: JSON.stringify({{ prompt, market, channel, service }})
    }}, 30000);
    if (res.ok) {{
      COMPOSE_STATE.result = res.data.content || '';
      COMPOSE_STATE.url = res.data.website_url || '';
      COMPOSE_STATE.engine = res.data.engine || 'ai';
      COMPOSE_STATE.market = res.data.market || market;
      render();
      showToast('✅ AI đã soạn xong mẫu tin nhắn kèm link web!');
    }} else {{
      showToast('⚠️ ' + ((res.data && res.data.error) || 'Lỗi soạn nội dung'));
    }}
  }} catch (e) {{
    showToast('⚠️ Lỗi kết nối khi gọi AI');
  }} finally {{
    if (btn) btn.disabled = false;
  }}
}}

function copyComposedText() {{
  const el = document.getElementById('composeResult');
  const txt = el ? el.value : COMPOSE_STATE.result;
  if (txt) navigator.clipboard.writeText(txt).then(() => showToast('📋 Đã copy nội dung kèm link web!'));
}}

async function safeJsonFetch(url, opts, timeoutMs = 25000) {{
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {{
    const r = await fetch(url, Object.assign({{}}, opts || {{}}, {{ signal: ctrl.signal }}));
    const j = await r.json();
    return {{ ok: r.ok && j && j.ok !== false, status: r.status, data: j }};
  }} finally {{
    clearTimeout(timer);
  }}
}}

async function autoHuntNow(btn) {{
  const kws = (document.getElementById('huntKeywords').value || '').split(',').map(x => x.trim()).filter(Boolean);
  const grps = (document.getElementById('huntFbGroups').value || '').split(',').map(x => x.trim()).filter(Boolean);
  const tgs = (document.getElementById('huntTgChannels').value || '').split(',').map(x => x.trim()).filter(Boolean);
  if (btn) btn.disabled = true;
  showToast('🔍 Đang tự động quét cộng đồng & tạo gợi ý bình luận…');
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/auto-hunt', {{
      method: 'POST', headers: {{'Content-Type':'application/json'}},
      body: JSON.stringify({{ auto_keywords: kws, fb_groups: grps, telegram_public_channels: tgs }})
    }}, 55000);
    if (res.ok) {{
      COPILOT_ITEMS = res.data.items || [];
      const newCnt = COPILOT_ITEMS.filter(x => x.status === 'NEW').length;
      document.getElementById('cCopilot').textContent = newCnt || COPILOT_ITEMS.length;
      if (res.data.report) applyData(res.data.report);
      else render();
      showToast(`✅ Đã tự quét xong: tìm thấy ${{COPILOT_ITEMS.length}} cơ hội bình luận!`);
    }} else {{
      showToast('⚠️ ' + ((res.data && res.data.error) || 'Lỗi quét tự động'));
    }}
  }} catch (e) {{
    showToast('⚠️ Lỗi kết nối khi tự quét');
  }} finally {{
    if (btn) btn.disabled = false;
  }}
}}

async function loadCopilot() {{
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/comment-copilot');
    if (res.ok) {{
      COPILOT_ITEMS = res.data.items || [];
      const newCnt = COPILOT_ITEMS.filter(x => x.status === 'NEW').length;
      document.getElementById('cCopilot').textContent = newCnt || COPILOT_ITEMS.length;
      if (TAB === 'copilot') render();
    }}
  }} catch (e) {{}}
}}

async function submitCapturePost(btn) {{
  const text = (document.getElementById('capText').value || '').trim();
  const url = (document.getElementById('capUrl').value || '').trim();
  const source = (document.getElementById('capSource').value || 'Facebook Group').trim();
  const market = document.getElementById('capMarket').value || 'AUTO';
  if (!text) {{ showToast('⚠️ Nhập nội dung bài viết/bình luận cần phân tích'); return; }}
  if (btn) btn.disabled = true;
  showToast('✨ AI đang chấm điểm Intent & tạo bình luận UTM…');
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/capture-post', {{
      method: 'POST', headers: {{'Content-Type':'application/json'}},
      body: JSON.stringify({{ text, url, source, market, use_ai: true }})
    }});
    if (res.ok) {{
      document.getElementById('capText').value = '';
      document.getElementById('capUrl').value = '';
      showToast(`✅ Đã thêm vào hàng đợi (Intent ${{res.data.item.intent_score}}/100)!`);
      await loadCopilot();
    }} else {{
      showToast('⚠️ ' + (res.data && res.data.error || 'Lỗi phân tích'));
    }}
  }} catch (e) {{
    showToast('⚠️ Lỗi kết nối máy chủ');
  }} finally {{
    if (btn) btn.disabled = false;
  }}
}}

function copyCommentAndOpen(id, idx, url) {{
  const it = (COPILOT_ITEMS || []).find(x => x.id === id);
  const txt = (it && it.suggested_comments && it.suggested_comments[idx]) || '';
  if (txt) navigator.clipboard.writeText(txt).then(() => showToast('📋 Đã copy bình luận kèm link UTM!'));
  if (url) window.open(url, '_blank');
}}

async function setCommentStatus(id, status) {{
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/comment-status', {{
      method: 'POST', headers: {{'Content-Type':'application/json'}},
      body: JSON.stringify({{ id, status }})
    }});
    if (res.ok) {{ showToast('✅ Đã cập nhật trạng thái!'); loadCopilot(); }}
  }} catch (e) {{ showToast('⚠️ Lỗi cập nhật'); }}
}}

async function loadHealth() {{
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/health');
    if (res.ok) {{
      HEALTH_DATA = res.data;
      document.getElementById('cHealth').textContent = res.data.overall_status || 'OK';
      if (TAB === 'health') render();
    }}
  }} catch (e) {{}}
}}

async function runSelfHealNow(btn) {{
  if (btn) btn.disabled = true;
  showToast('🔧 Đang kiểm tra & tự vá lỗi hệ thống Marketing…');
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/self-heal', {{
      method: 'POST', headers: {{'Content-Type':'application/json'}},
      body: JSON.stringify({{ reset_sources: true }})
    }});
    if (res.ok) {{
      HEALTH_DATA = res.data;
      document.getElementById('cHealth').textContent = res.data.overall_status || 'OK';
      render();
      showToast(`✅ Hoàn tất: ${{res.data.overall_status}} (đã vá ${{res.data.fixed_count || 0}} mục)`);
    }}
  }} catch (e) {{
    showToast('⚠️ Lỗi chạy Self-Heal');
  }} finally {{
    if (btn) btn.disabled = false;
  }}
}}

async function loadData() {{
  try {{
    const r = await fetch('/api/marketing-intel');
    const j = await r.json();
    if (j && j.ok) applyData(j.report);
    else if (TAB !== 'studio' && TAB !== 'ai_brand' && TAB !== 'traffic') {{
      document.getElementById('content').innerHTML = `<div class="empty">${{esc(tMkt('loadErr'))}} <button class="btn" onclick="loadData()">${{esc(tMkt('retry'))}}</button></div>`;
    }}
  }} catch (e) {{
    if (TAB !== 'studio' && TAB !== 'ai_brand' && TAB !== 'traffic') {{
      document.getElementById('content').innerHTML = `<div class="empty">${{esc(tMkt('loadErr'))}} <button class="btn" onclick="loadData()">${{esc(tMkt('retry'))}}</button></div>`;
    }}
  }}
}}

async function scanNow() {{
  showToast('Đang quét tin thị trường đa nguồn & phân tích đối thủ…');
  try {{
    const res = await safeJsonFetch('/api/marketing-intel/scan', {{ method: 'POST', headers: {{'Content-Type':'application/json'}}, body: JSON.stringify({{ slot_label: 'MANUAL' }}) }}, 55000);
    if (res.ok) {{ applyData(res.data.report); loadCopilot(); showToast('✅ Đã cập nhật phân tích thị trường mới nhất!'); }}
    else showToast('⚠️ ' + ((res.data && res.data.error) || 'Lỗi quét'));
  }} catch (e) {{
    showToast('⚠️ Lỗi kết nối hoặc timeout khi quét');
  }}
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
setMktLang(MKT_LANG);
loadData();
loadStudio();
loadCopilot();
loadHealth();
loadAiBrand();
loadTrafficCharts();

// Hỗ trợ nhận bài viết trực tiếp từ Bookmarklet (?capture=...)
(function checkBookmarkletCapture() {{
  try {{
    const cap = new URLSearchParams(window.location.search).get('capture');
    if (cap) {{
      const obj = JSON.parse(cap);
      switchTab('copilot');
      setTimeout(() => {{
        const tEl = document.getElementById('capText');
        const uEl = document.getElementById('capUrl');
        const sEl = document.getElementById('capSource');
        if (tEl) tEl.value = obj.text || obj.title || '';
        if (uEl) uEl.value = obj.url || '';
        if (sEl) sEl.value = obj.source || 'Facebook Group';
      }}, 150);
    }}
  }} catch (_) {{}}
}})();

// Real-time auto-refresh mỗi 45 giây khi tab đang mở
setInterval(() => {{
  if (document.hidden) return;
  loadData();
  loadCopilot();
}}, 45000);
</script>
{nav_ui.render_app_nav_bar('/marketing', is_admin=is_admin)}
</body>
</html>"""
