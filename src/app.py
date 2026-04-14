"""
MediReserve Pro
Entry point. Run with: streamlit run app.py
"""

import streamlit as st

st.set_page_config(
    page_title="MediReserve Pro",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ── Global CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500&family=Space+Grotesk:wght@700;800&family=IBM+Plex+Mono:wght@400;500&display=swap');

  html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
  #MainMenu, footer, header { visibility: hidden; }
  .block-container { padding-top: 0 !important; max-width: 960px; }

  .nav {
    background: #000; border-bottom: 2px solid #00C896;
    padding: 0 32px; height: 62px;
    display: flex; align-items: center; justify-content: space-between;
    margin: -1rem -1rem 2rem; border-radius: 0;
  }
  .brand { font-family: 'Space Grotesk', sans-serif; font-size: 20px; color: #00C896; letter-spacing: -0.5px; }
  .brand-sub { font-family: 'IBM Plex Mono', monospace; font-size: 10px; color: #555; letter-spacing: 2px; text-transform: uppercase; display: block; margin-top: -3px; }
  .nav-right { display: flex; align-items: center; gap: 12px; }
  .nav-pill { background: #00C89620; border: 1px solid #00C896; color: #00C896; font-family: 'IBM Plex Mono', monospace; font-size: 10px; letter-spacing: 1.5px; padding: 4px 12px; border-radius: 100px; }
  .nav-user { display: flex; align-items: center; gap: 8px; }
  .nav-avatar { width: 30px; height: 30px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-family: 'Space Grotesk', sans-serif; font-size: 11px; font-weight: 800; color: #fff; flex-shrink: 0; }
  .nav-name { font-size: 12px; color: #888; font-family: 'IBM Plex Mono', monospace; }
  .nav-role { font-size: 10px; color: #555; font-family: 'IBM Plex Mono', monospace; letter-spacing: .5px; }

  .msg-user { background: #0071e3; color: #fff; padding: 12px 16px; border-radius: 18px 18px 4px 18px; margin: 6px 0 6px auto; max-width: 78%; width: fit-content; font-size: 15px; line-height: 1.5; }
  .msg-ai { background: #f0f0f0; color: #111; padding: 12px 16px; border-radius: 18px 18px 18px 4px; margin: 6px auto 6px 0; max-width: 82%; width: fit-content; font-size: 15px; line-height: 1.5; }
  @media (prefers-color-scheme: dark) { .msg-ai { background: #1e1e1e; color: #f0f0f0; } }
  .msg-label { font-size: 11px; color: #888; margin: 2px 0; font-family: 'IBM Plex Mono', monospace; }
  .msg-label-right { text-align: right; }

  .field-strip { display: flex; flex-wrap: wrap; gap: 8px; padding: 14px 16px; background: #f8f8f8; border-radius: 12px; margin: 12px 0; border: 1px solid #e0e0e0; }
  @media (prefers-color-scheme: dark) { .field-strip { background: #1a1a1a; border-color: #333; } }
  .field-pill { font-family: 'IBM Plex Mono', monospace; font-size: 12px; padding: 4px 10px; border-radius: 100px; }
  .pill-filled { background: #00C89620; color: #00956e; border: 1px solid #00C896; }
  .pill-missing { background: #f0f0f0; color: #888; border: 1px dashed #ccc; }
  @media (prefers-color-scheme: dark) { .pill-missing { background: #252525; color: #666; border-color: #444; } }

  .conf-bar-bg { height: 4px; background: #e0e0e0; border-radius: 4px; margin: 8px 0 4px; overflow: hidden; }
  .conf-bar-fill { height: 4px; border-radius: 4px; transition: width .4s; }

  .booking-card { background: #fff; border: 1.5px solid #00C896; border-radius: 16px; padding: 24px 24px 20px; margin: 16px 0; }
  @media (prefers-color-scheme: dark) { .booking-card { background: #111; } }
  .booking-title { font-family: 'Space Grotesk', sans-serif; font-size: 18px; font-weight: 700; margin-bottom: 14px; color: #00C896; }
  .booking-row { display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 0.5px solid #eee; font-size: 14px; }
  @media (prefers-color-scheme: dark) { .booking-row { border-color: #2a2a2a; } }
  .booking-row:last-child { border-bottom: none; }
  .booking-key { color: #888; }
  .booking-val { font-weight: 500; }
  .urgency-badge { font-size: 11px; font-weight: 600; padding: 3px 10px; border-radius: 100px; letter-spacing: .5px; text-transform: uppercase; }
  .urg-routine { background: #e8f5e9; color: #2e7d32; }
  .urg-urgent  { background: #fff8e1; color: #f57f17; }
  .urg-emergency { background: #ffebee; color: #c62828; }
</style>
""", unsafe_allow_html=True)

# ── Auth gate ──────────────────────────────────────────────────────────────────
from auth import is_logged_in, current_user, logout_user, ROLE_LABELS, ROLE_COLORS
from ui.login_page import render_login_page

if not is_logged_in():
    render_login_page()
    st.stop()

# ── Authenticated: render navbar with user info ────────────────────────────────
user = current_user()
role_label = ROLE_LABELS.get(user.role, user.role)
role_bg, role_fg = ROLE_COLORS.get(user.role, ("#eee", "#555"))

st.markdown(f"""
<div class="nav">
  <div class="brand">MediReserve Pro <span class="brand-sub">Intelligent Booking Platform</span></div>
  <div class="nav-right">
    <div class="nav-user">
      <div class="nav-avatar" style="background:{user.avatar_color}">{user.initials}</div>
      <div>
        <div class="nav-name">{user.full_name}</div>
        <div class="nav-role" style="color:{role_fg}">{role_label}</div>
      </div>
    </div>
    <span class="nav-pill">LIVE</span>
  </div>
</div>
""", unsafe_allow_html=True)

# ── Page routing ───────────────────────────────────────────────────────────────
from ui.chat_page      import render_chat_page
from ui.records_page   import render_records_page
from ui.scan_page      import render_scan_page
from ui.timeline_page  import render_timeline_page
from ui.admin_page     import render_admin_page
from ui.analytics_page import render_analytics_page
from ui.comms_page     import render_comms_page
from ui.sidebar        import render_sidebar

render_sidebar()

page = st.session_state.get("page", "chat")

if page == "chat":
    if user.can("chat"):       render_chat_page()
    else: st.error("Your role does not have access to the booking chat.", icon="🔒")

elif page == "scan":
    if user.can("scan"):       render_scan_page()
    else: st.error("Your role does not have access to the prescription scanner.", icon="🔒")

elif page == "timeline":
    if user.can("timeline"):   render_timeline_page()
    else: st.error("Your role does not have access to patient timelines.", icon="🔒")

elif page == "records":
    if user.can("records"):    render_records_page()
    else: st.error("Your role does not have access to patient records.", icon="🔒")

elif page == "analytics":
    if user.can("records"):    render_analytics_page()
    else: st.error("Analytics requires Records access.", icon="🔒")

elif page == "comms":
    if user.can("chat"):       render_comms_page()
    else: st.error("Communications requires Chat access.", icon="🔒")

elif page == "admin":
    if user.can("admin_panel"): render_admin_page()
    else: st.error("Administrator access required.", icon="🔒")
