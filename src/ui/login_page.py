"""
ui/login_page.py — MediReserve Pro
Login screen. Shown to any unauthenticated visitor.
Handles: login, first-time "demo credentials" hint, error states.
"""

from __future__ import annotations

import streamlit as st
from auth import authenticate, login_user, ROLE_LABELS, ROLE_COLORS


_LOGIN_CSS = """
<style>
  .login-wrap {
    max-width: 420px; margin: 60px auto 0;
  }
  .login-logo {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 28px; font-weight: 800; color: #00C896;
    margin-bottom: 2px; letter-spacing: -0.5px;
  }
  .login-tagline {
    font-family: 'IBM Plex Mono', monospace;
    font-size: 11px; color: #888; letter-spacing: 1.5px;
    text-transform: uppercase; margin-bottom: 36px;
  }
  .login-card {
    background: var(--color-background-primary);
    border: 0.5px solid var(--color-border-secondary);
    border-radius: 16px; padding: 32px 32px 28px;
  }
  .login-card h2 {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 20px; font-weight: 700;
    color: var(--color-text-primary);
    margin-bottom: 6px;
  }
  .login-sub {
    font-size: 13px; color: var(--color-text-secondary);
    margin-bottom: 28px;
  }
  .login-footer {
    text-align: center; font-size: 12px;
    color: var(--color-text-tertiary); margin-top: 28px;
  }
  .demo-grid {
    display: grid; grid-template-columns: 1fr 1fr;
    gap: 8px; margin-top: 12px;
  }
  .demo-card {
    background: var(--color-background-secondary);
    border: 0.5px solid var(--color-border-tertiary);
    border-radius: 8px; padding: 10px 12px; cursor: pointer;
  }
  .demo-card:hover {
    border-color: var(--color-border-secondary);
    background: var(--color-background-primary);
  }
  .demo-role {
    font-size: 10px; font-weight: 600;
    font-family: 'IBM Plex Mono', monospace;
    padding: 1px 7px; border-radius: 100px;
    display: inline-block; margin-bottom: 4px;
  }
  .demo-email { font-size: 11px; color: var(--color-text-primary); font-weight: 500; }
  .demo-pass  { font-size: 11px; color: var(--color-text-secondary); font-family: 'IBM Plex Mono', monospace; }
  .error-box {
    background: var(--color-background-danger);
    border: 0.5px solid var(--color-border-danger);
    border-radius: 8px; padding: 10px 14px;
    font-size: 13px; color: var(--color-text-danger);
    margin-bottom: 16px;
  }
</style>
"""

# Demo credentials for each role
_DEMO_ACCOUNTS = [
    ("admin",        "admin@medireserve.pk",  "Admin1234"),
    ("receptionist", "zara@medireserve.pk",   "Recept1234"),
    ("doctor",       "farhan@medireserve.pk", "Doctor1234"),
    ("viewer",       "mgmt@medireserve.pk",   "Viewer1234"),
]


def render_login_page() -> None:
    st.markdown(_LOGIN_CSS, unsafe_allow_html=True)

    st.markdown('<div class="login-wrap">', unsafe_allow_html=True)

    # Logo
    st.markdown(
        '<div class="login-logo">MediReserve Pro</div>'
        '<div class="login-tagline">Intelligent Booking Platform</div>',
        unsafe_allow_html=True,
    )

    # Card
    st.markdown('<div class="login-card">', unsafe_allow_html=True)
    st.markdown(
        '<h2>Sign in</h2>'
        '<div class="login-sub">Enter your hospital credentials to continue.</div>',
        unsafe_allow_html=True,
    )

    # Error from previous attempt
    if st.session_state.get("_login_error"):
        st.markdown(
            f'<div class="error-box">⚠ {st.session_state["_login_error"]}</div>',
            unsafe_allow_html=True,
        )

    # Form fields
    email = st.text_input(
        "Email address",
        placeholder="you@hospital.pk",
        key="login_email",
    )
    password = st.text_input(
        "Password",
        type="password",
        placeholder="••••••••",
        key="login_password",
    )

    col_btn, col_forgot = st.columns([2, 1])
    with col_btn:
        sign_in = st.button("Sign in", type="primary", use_container_width=True)
    with col_forgot:
        st.markdown(
            '<div style="text-align:right;padding-top:6px;font-size:12px;color:var(--color-text-secondary)">'
            'Contact admin</div>',
            unsafe_allow_html=True,
        )

    if sign_in:
        if not email or not password:
            st.session_state["_login_error"] = "Please enter your email and password."
            st.rerun()
        else:
            user = authenticate(email.strip(), password)
            if user:
                st.session_state.pop("_login_error", None)
                login_user(user)
                st.rerun()
            else:
                st.session_state["_login_error"] = (
                    "Incorrect email or password. Please try again."
                )
                st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)  # close .login-card

    # Demo credentials section
    with st.expander("Demo credentials — click any to auto-fill", expanded=False):
        st.markdown(
            '<div style="font-size:12px;color:var(--color-text-secondary);margin-bottom:10px">'
            'These accounts are pre-loaded for demonstration. '
            'Each role has different access levels.</div>',
            unsafe_allow_html=True,
        )
        for role, demo_email, demo_pass in _DEMO_ACCOUNTS:
            bg, fg = ROLE_COLORS[role]
            role_label = ROLE_LABELS[role]
            col1, col2 = st.columns([3, 1])
            with col1:
                st.markdown(
                    f'<div class="demo-card">'
                    f'<span class="demo-role" style="background:{bg};color:{fg}">{role_label}</span><br>'
                    f'<span class="demo-email">{demo_email}</span><br>'
                    f'<span class="demo-pass">{demo_pass}</span>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with col2:
                if st.button("Use", key=f"demo_{role}", use_container_width=True):
                    user = authenticate(demo_email, demo_pass)
                    if user:
                        login_user(user)
                        st.rerun()

    st.markdown(
        '<div class="login-footer">MediReserve Pro · Secure Hospital Booking System</div>',
        unsafe_allow_html=True,
    )
    st.markdown('</div>', unsafe_allow_html=True)  # close .login-wrap
