"""
ui/admin_page.py — MediReserve Pro
Admin Panel — user management, role assignment, and auth audit log.
Only accessible to users with role = "admin".
"""

from __future__ import annotations

from datetime import datetime

import streamlit as st
import pandas as pd

from auth import (
    current_user,
    get_all_users,
    get_auth_log,
    create_user,
    update_user,
    change_password,
    deactivate_user,
    validate_password,
    ROLES,
    ROLE_LABELS,
    ROLE_COLORS,
    require_permission,
)
from ai_engine import DEPARTMENTS


_ADMIN_CSS = """
<style>
  .user-card {
    background: var(--color-background-primary);
    border: 0.5px solid var(--color-border-tertiary);
    border-radius: 12px; padding: 16px 18px; margin-bottom: 10px;
    display: flex; align-items: center; gap: 14px;
  }
  .user-card:hover { border-color: var(--color-border-secondary); }
  .user-av {
    width: 42px; height: 42px; border-radius: 50%; flex-shrink: 0;
    display: flex; align-items: center; justify-content: center;
    font-family: 'Space Grotesk', sans-serif; font-size: 15px;
    font-weight: 800; color: #fff;
  }
  .user-name { font-size: 14px; font-weight: 500; color: var(--color-text-primary); }
  .user-email { font-size: 12px; color: var(--color-text-secondary); }
  .user-meta  { font-size: 11px; color: var(--color-text-tertiary); margin-top: 2px; }
  .role-pill {
    font-family: 'IBM Plex Mono', monospace; font-size: 10px;
    font-weight: 600; padding: 2px 9px; border-radius: 100px;
    letter-spacing: .5px; display: inline-block;
  }
  .status-active   { color: #166534; background: #f0fdf4; border: 0.5px solid #bbf7d0; }
  .status-inactive { color: #6b7280; background: #f4f4f5; border: 0.5px solid #d4d4d8; }
  .log-row {
    font-family: 'IBM Plex Mono', monospace; font-size: 11px;
    padding: 6px 0; border-bottom: 0.5px solid var(--color-border-tertiary);
    display: grid; grid-template-columns: 140px 140px 1fr 1fr; gap: 8px;
    color: var(--color-text-secondary);
  }
  .log-row:last-child { border-bottom: none; }
  .log-event { font-weight: 600; color: var(--color-text-primary); }
  .section-hdr {
    font-family: 'IBM Plex Mono', monospace; font-size: 10px;
    letter-spacing: 1.5px; text-transform: uppercase;
    color: var(--color-text-tertiary); margin-bottom: 12px;
    padding-bottom: 8px; border-bottom: 0.5px solid var(--color-border-tertiary);
  }
</style>
"""


def _role_pill(role: str) -> str:
    bg, fg = ROLE_COLORS.get(role, ("#eee", "#555"))
    label  = ROLE_LABELS.get(role, role)
    return f'<span class="role-pill" style="background:{bg};color:{fg}">{label}</span>'


def render_admin_page() -> None:
    if not require_permission("admin_panel"):
        return

    st.markdown(_ADMIN_CSS, unsafe_allow_html=True)
    me = current_user()

    st.markdown(
        '<h2 style="font-family:\'Space Grotesk\',sans-serif;font-weight:800;margin-bottom:4px">'
        'Admin Panel</h2>'
        '<p style="color:var(--color-text-secondary);font-size:14px;margin-bottom:24px">'
        'Manage staff accounts, roles, and access permissions.</p>',
        unsafe_allow_html=True,
    )

    tab_users, tab_create, tab_log = st.tabs(
        ["👥  Staff Accounts", "➕  Create Account", "🔐  Auth Log"]
    )

    # ── TAB 1: Staff accounts ──────────────────────────────────────────────────
    with tab_users:
        st.markdown('<div class="section-hdr">All accounts</div>', unsafe_allow_html=True)

        users = get_all_users()
        users.sort(key=lambda u: (u.role, u.full_name))

        for user in users:
            col_card, col_actions = st.columns([3, 1], gap="small")
            with col_card:
                status_cls = "status-active" if user.is_active else "status-inactive"
                status_txt = "Active" if user.is_active else "Inactive"
                dept_str   = f" · {user.department}" if user.department else ""
                last_login = (
                    datetime.fromisoformat(user.last_login).strftime("%d %b, %H:%M")
                    if user.last_login else "Never"
                )
                st.markdown(f"""
                <div class="user-card">
                  <div class="user-av" style="background:{user.avatar_color}">{user.initials}</div>
                  <div style="flex:1;min-width:0">
                    <div class="user-name">{user.full_name}
                      {"&nbsp;<span style='font-size:10px;color:var(--color-text-tertiary)'>(you)</span>" if user.email == me.email else ""}
                    </div>
                    <div class="user-email">{user.email}</div>
                    <div class="user-meta">
                      {_role_pill(user.role)}{dept_str}
                      &nbsp;·&nbsp;
                      <span class="role-pill {status_cls}">{status_txt}</span>
                      &nbsp;·&nbsp; Last login: {last_login}
                    </div>
                  </div>
                </div>
                """, unsafe_allow_html=True)

            with col_actions:
                with st.expander("Edit", expanded=False):
                    # Role change
                    new_role = st.selectbox(
                        "Role",
                        ROLES,
                        index=ROLES.index(user.role),
                        key=f"role_{user.user_id}",
                        label_visibility="collapsed",
                    )
                    new_dept = st.selectbox(
                        "Department",
                        ["All (unrestricted)"] + DEPARTMENTS,
                        index=(
                            DEPARTMENTS.index(user.department) + 1
                            if user.department in DEPARTMENTS else 0
                        ),
                        key=f"dept_{user.user_id}",
                        label_visibility="collapsed",
                    )
                    if st.button("Save role", key=f"save_{user.user_id}",
                                 use_container_width=True):
                        dept = None if new_dept == "All (unrestricted)" else new_dept
                        ok, msg = update_user(
                            user.email,
                            {"role": new_role, "department": dept},
                            updated_by=me.email,
                        )
                        if ok:
                            st.success(msg)
                        else:
                            st.error(msg)
                        st.rerun()

                    # Password reset
                    st.markdown(
                        '<div style="font-size:11px;color:var(--color-text-secondary);margin:8px 0 4px">'
                        'Reset password</div>',
                        unsafe_allow_html=True,
                    )
                    new_pw = st.text_input(
                        "New password", type="password",
                        key=f"pw_{user.user_id}",
                        label_visibility="collapsed",
                        placeholder="New password",
                    )
                    if st.button("Set password", key=f"setpw_{user.user_id}",
                                 use_container_width=True):
                        if new_pw:
                            ok, msg = change_password(user.email, new_pw, changed_by=me.email)
                            if ok:
                                st.success(msg)
                            else:
                                st.error(msg)
                        else:
                            st.warning("Enter a new password first.")

                    # Deactivate (cannot deactivate yourself)
                    if user.email != me.email:
                        st.markdown("<br>", unsafe_allow_html=True)
                        action_label = "Reactivate" if not user.is_active else "Deactivate"
                        if st.button(action_label, key=f"deact_{user.user_id}",
                                     use_container_width=True):
                            if user.is_active:
                                ok, msg = deactivate_user(user.email, by=me.email)
                            else:
                                ok, msg = update_user(
                                    user.email, {"is_active": True}, updated_by=me.email
                                )
                            if ok:
                                st.success(msg)
                            st.rerun()

    # ── TAB 2: Create account ──────────────────────────────────────────────────
    with tab_create:
        st.markdown('<div class="section-hdr">New staff account</div>', unsafe_allow_html=True)

        c1, c2 = st.columns(2)
        with c1:
            new_name  = st.text_input("Full name *", placeholder="Dr. Sara Ahmed")
        with c2:
            new_email = st.text_input("Email address *", placeholder="sara@hospital.pk")

        c3, c4 = st.columns(2)
        with c3:
            new_role  = st.selectbox("Role *", ROLES,
                                     format_func=lambda r: ROLE_LABELS[r])
        with c4:
            dept_opts = ["None (all departments)"] + DEPARTMENTS
            new_dept  = st.selectbox("Department scope", dept_opts,
                                     help="Restrict doctor-role users to one department.")

        c5, c6 = st.columns(2)
        with c5:
            new_pw  = st.text_input("Password *", type="password", placeholder="Min 8 chars + 1 digit")
        with c6:
            new_pw2 = st.text_input("Confirm password *", type="password", placeholder="Repeat password")

        # Live password validation feedback
        if new_pw:
            violations = validate_password(new_pw)
            if violations:
                for v in violations:
                    st.caption(f"⚠ {v}")
            else:
                st.caption("✓ Password meets requirements.")

        if st.button("Create account", type="primary"):
            if not all([new_name, new_email, new_role, new_pw, new_pw2]):
                st.error("Please fill in all required fields.")
            elif new_pw != new_pw2:
                st.error("Passwords do not match.")
            else:
                dept = None if new_dept == "None (all departments)" else new_dept
                ok, msg = create_user(
                    full_name  = new_name,
                    email      = new_email,
                    role       = new_role,
                    password   = new_pw,
                    department = dept,
                    created_by = me.email,
                )
                if ok:
                    st.success(f"✓ {msg}")
                    st.balloons()
                else:
                    st.error(msg)

    # ── TAB 3: Auth log ────────────────────────────────────────────────────────
    with tab_log:
        st.markdown('<div class="section-hdr">Authentication events</div>', unsafe_allow_html=True)

        log = get_auth_log(limit=200)
        if not log:
            st.info("No auth events recorded yet.")
        else:
            df = pd.DataFrame(log)
            st.dataframe(
                df,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "timestamp": st.column_config.TextColumn("When", width="medium"),
                    "event":     st.column_config.TextColumn("Event", width="medium"),
                    "target":    st.column_config.TextColumn("Account", width="large"),
                    "actor":     st.column_config.TextColumn("Performed by", width="large"),
                    "detail":    st.column_config.TextColumn("Detail"),
                },
            )
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "⬇ Export auth log",
                data=csv,
                file_name="medireserve_auth_log.csv",
                mime="text/csv",
            )
