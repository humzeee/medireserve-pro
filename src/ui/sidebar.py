"""
ui/sidebar.py — MediReserve Pro
Navigation sidebar — role-aware: shows only pages the current user can access.
"""

import streamlit as st
from session import SK, init_session
from auth import current_user, logout_user, ROLE_LABELS, ROLE_COLORS


def render_sidebar() -> None:
    init_session()
    user = current_user()
    if not user:
        return

    role_label   = ROLE_LABELS.get(user.role, user.role)
    role_bg, role_fg = ROLE_COLORS.get(user.role, ("#eee", "#555"))

    with st.sidebar:
        # Brand
        st.markdown(
            '<div style="font-family:\'Space Grotesk\',sans-serif;font-size:18px;'
            'font-weight:800;color:#00C896;margin-bottom:2px">MediReserve</div>'
            '<div style="font-size:11px;color:#555;margin-bottom:20px;'
            'font-family:\'IBM Plex Mono\',monospace;letter-spacing:1px">v2 · Cloud</div>',
            unsafe_allow_html=True,
        )

        # User identity card
        st.markdown(
            f'<div style="background:var(--color-background-secondary);border:0.5px solid '
            f'var(--color-border-tertiary);border-radius:10px;padding:12px 14px;margin-bottom:18px">'
            f'<div style="display:flex;align-items:center;gap:10px">'
            f'<div style="width:36px;height:36px;border-radius:50%;background:{user.avatar_color};'
            f'display:flex;align-items:center;justify-content:center;font-family:\'Space Grotesk\','
            f'sans-serif;font-size:13px;font-weight:800;color:#fff;flex-shrink:0">{user.initials}</div>'
            f'<div style="min-width:0">'
            f'<div style="font-size:13px;font-weight:500;color:var(--color-text-primary);'
            f'overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{user.full_name}</div>'
            f'<div style="font-size:10px;font-family:\'IBM Plex Mono\',monospace;font-weight:600;'
            f'color:{role_fg};background:{role_bg};padding:1px 7px;border-radius:100px;'
            f'display:inline-block;margin-top:2px;letter-spacing:.3px">{role_label}</div>'
            f'</div></div></div>',
            unsafe_allow_html=True,
        )

        # ── Navigation — only show pages the user can access ──────────────────
        current_page = st.session_state.get(SK.PAGE, "chat")

        if user.can("chat"):
            if st.button("💬  AI Chat Booking", use_container_width=True,
                         type="primary" if current_page == "chat" else "secondary"):
                st.session_state[SK.PAGE] = "chat"
                st.rerun()

        if user.can("scan"):
            if st.button("📷  Prescription Scanner", use_container_width=True,
                         type="primary" if current_page == "scan" else "secondary"):
                st.session_state[SK.PAGE] = "scan"
                st.rerun()

        if user.can("timeline"):
            if st.button("🕐  Patient Timeline", use_container_width=True,
                         type="primary" if current_page == "timeline" else "secondary"):
                st.session_state[SK.PAGE] = "timeline"
                st.rerun()

        if user.can("records"):
            n     = len(st.session_state.get(SK.RECORDS, []))
            label = f"📊  Patient Records ({n})" if n else "📊  Patient Records"
            if st.button(label, use_container_width=True,
                         type="primary" if current_page == "records" else "secondary"):
                st.session_state[SK.PAGE] = "records"
                st.rerun()

        if user.can("records"):
            if st.button("📈  Ops Intelligence", use_container_width=True,
                         type="primary" if current_page == "analytics" else "secondary"):
                st.session_state[SK.PAGE] = "analytics"
                st.rerun()

        if user.can("chat"):
            if st.button("💬  Communications", use_container_width=True,
                         type="primary" if current_page == "comms" else "secondary"):
                st.session_state[SK.PAGE] = "comms"
                st.rerun()

        if user.can("admin_panel"):
            st.markdown("---")
            if st.button("⚙️  Admin Panel", use_container_width=True,
                         type="primary" if current_page == "admin" else "secondary"):
                st.session_state[SK.PAGE] = "admin"
                st.rerun()

        # ── Sign out ───────────────────────────────────────────────────────────
        st.markdown("---")
        if st.button("↩  Sign out", use_container_width=True):
            logout_user()
            st.rerun()

        # ── DB status badge ────────────────────────────────────────────────────
        try:
            from supabase_db import render_connection_badge
            render_connection_badge()
        except Exception:
            pass

        st.markdown(
            '<div style="font-size:11px;color:var(--color-text-tertiary);margin-top:12px">'
            'MediReserve Pro · v2.0</div>',
            unsafe_allow_html=True,
        )
