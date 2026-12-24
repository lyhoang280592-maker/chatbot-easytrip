"""
Thanh điều hướng dùng chung (Dark Theme + Mobile PWA Back / Next)
cho toàn bộ hệ sinh thái Dashboard EasyTrip: P&L (/) · Ops (/ops) · Marketing (/marketing) · Thu/Chi (/thu-chi).
"""


def render_app_nav_bar(active_path, is_admin=False):
    if active_path == "/":
        active_path = "/pnl"
    tabs = []
    if is_admin:
        tabs.extend([("/hq", "🏢", "HQ"), ("/pnl", "📊", "P&L")])
    tabs.extend([
        ("/ops", "📋", "Ops"),
        ("/marketing", "📣", "MKT"),
        ("/thu-chi", "🧾", "Thu-Chi"),
        ("/copilot/index.html", "💬", "Copilot"),
    ])

    idx = 0
    for i, (p, _, _) in enumerate(tabs):
        if p == active_path:
            idx = i
            break

    prev_tab = tabs[(idx - 1) % len(tabs)]
    next_tab = tabs[(idx + 1) % len(tabs)]

    tab_links = []
    for p, icon, label in tabs:
        cls = "et-nav-tab active" if p == active_path else "et-nav-tab"
        tab_links.append(
            f'<a class="{cls}" href="{p}"><span class="et-ic">{icon}</span><span class="et-lb">{label}</span></a>'
        )

    return f"""
<style>
  body {{ padding-bottom: calc(74px + env(safe-area-inset-bottom, 0px)) !important; }}
  .et-app-nav {{
    position: fixed; left: 0; right: 0; bottom: 0; z-index: 9999;
    background: rgba(11, 18, 32, 0.96);
    backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px);
    border-top: 1px solid rgba(148, 163, 184, 0.22);
    padding: 8px 10px calc(8px + env(safe-area-inset-bottom, 0px));
    display: flex; align-items: center; justify-content: space-between; gap: 6px;
    box-shadow: 0 -8px 24px rgba(0, 0, 0, 0.45);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }}
  .et-nav-step {{
    display: inline-flex; align-items: center; justify-content: center; gap: 4px;
    padding: 8px 11px; border-radius: 10px; text-decoration: none;
    background: #1e293b; border: 1px solid rgba(148, 163, 184, 0.28);
    color: #e2e8f0; font-size: 12px; font-weight: 700; white-space: nowrap;
    min-width: 68px; transition: 0.15s;
  }}
  .et-nav-step:hover, .et-nav-step:active {{ background: #334155; color: #fff; }}
  .et-nav-center {{
    display: flex; align-items: center; justify-content: center; gap: 4px;
    flex: 1; overflow-x: auto; scrollbar-width: none;
  }}
  .et-nav-center::-webkit-scrollbar {{ display: none; }}
  .et-nav-tab {{
    display: inline-flex; flex-direction: column; align-items: center; justify-content: center;
    padding: 5px 10px; border-radius: 10px; text-decoration: none;
    color: #94a3b8; font-size: 11px; font-weight: 600; min-width: 54px;
    transition: 0.15s; white-space: nowrap;
  }}
  .et-nav-tab .et-ic {{ font-size: 15px; line-height: 1.1; }}
  .et-nav-tab .et-lb {{ margin-top: 2px; }}
  .et-nav-tab.active {{
    background: rgba(56, 189, 248, 0.18); color: #38bdf8;
    border: 1px solid rgba(56, 189, 248, 0.38);
  }}
  .et-nav-tab:hover {{ color: #f8fafc; }}
  @media (max-width: 420px) {{
    .et-nav-step {{ padding: 8px 8px; min-width: 56px; font-size: 11px; }}
    .et-nav-tab {{ padding: 5px 7px; min-width: 46px; font-size: 10.5px; }}
  }}
</style>
<nav class="et-app-nav" aria-label="EasyTrip Navigation">
  <a class="et-nav-step" href="{prev_tab[0]}" title="Trang trước: {prev_tab[2]}">◀ Trước</a>
  <div class="et-nav-center">
    {"".join(tab_links)}
  </div>
  <a class="et-nav-step" href="{next_tab[0]}" title="Trang tiếp: {next_tab[2]}">Tiếp ▶</a>
</nav>
<button id="etPwaInstallBtn" type="button" style="display:none;position:fixed;right:12px;bottom:calc(82px + env(safe-area-inset-bottom,0px));z-index:9998;padding:9px 14px;border-radius:999px;border:1px solid rgba(56,189,248,.6);background:linear-gradient(135deg,#0284c7,#2563eb);color:#fff;font-size:12.5px;font-weight:700;box-shadow:0 8px 22px rgba(2,132,199,.45);cursor:pointer">📲 Cài App HQ</button>
<script>
(function(){{
  if ('serviceWorker' in navigator) {{
    navigator.serviceWorker.register('/sw.js', {{ scope: '/' }}).catch(function(){{}});
  }}
  var dp = null;
  var btn = document.getElementById('etPwaInstallBtn');
  window.addEventListener('beforeinstallprompt', function(e) {{
    e.preventDefault();
    dp = e;
    if (btn) btn.style.display = 'inline-flex';
  }});
  if (btn) {{
    btn.addEventListener('click', async function() {{
      if (!dp) return;
      dp.prompt();
      try {{ await dp.userChoice; }} catch(e) {{}}
      dp = null;
      btn.style.display = 'none';
    }});
  }}
}})();
</script>
"""
