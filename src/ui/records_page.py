"""
ui/records_page.py — MediReserve Pro
Patient records viewer with filtering and CSV export.
Reads from Supabase when connected (cloud), falls back to session list (local/desktop).
"""

from __future__ import annotations

import pandas as pd
import streamlit as st
from session import SK, init_session
from auth import current_user


def render_records_page() -> None:
    init_session()

    st.markdown(
        '<h2 style="font-family:\'Space Grotesk\',sans-serif;font-weight:800;'
        'margin-bottom:4px">Patient Records</h2>'
        '<p style="color:var(--color-text-secondary);font-size:14px;margin-bottom:24px">'
        'All confirmed bookings — live from database when connected.</p>',
        unsafe_allow_html=True,
    )

    # ── Load records: Supabase → session fallback ──────────────────────────────
    records = _load_records()

    if not records:
        st.info("No bookings yet. Go to the Chat tab to create one.", icon="📋")
        return

    df = pd.DataFrame(records)

    # Ensure expected columns exist (Supabase rows may use different keys)
    col_map = {
        "patient_name":    "Name",
        "department_name": "Department",
        "appointment_date":"Date",
        "appointment_time":"Time",
        "doctor_name":     "Doctor",
    }
    df.rename(columns=col_map, inplace=True)
    for col in ["Name", "Department", "Date", "Time", "Urgency", "Doctor", "Source", "Booked By"]:
        if col not in df.columns:
            df[col] = "—"

    # ── Filters ────────────────────────────────────────────────────────────────
    col1, col2, col3 = st.columns(3)
    with col1:
        dept_opts   = ["All"] + sorted(df["Department"].dropna().unique().tolist())
        dept_filter = st.selectbox("Department", dept_opts)
    with col2:
        urg_opts    = ["All"] + sorted(df["Urgency"].dropna().unique().tolist())
        urg_filter  = st.selectbox("Priority", urg_opts)
    with col3:
        search = st.text_input("Search name", placeholder="Type to filter…")

    filtered = df.copy()
    if dept_filter != "All":
        filtered = filtered[filtered["Department"] == dept_filter]
    if urg_filter != "All":
        filtered = filtered[filtered["Urgency"] == urg_filter]
    if search:
        filtered = filtered[
            filtered["Name"].str.contains(search, case=False, na=False)
        ]

    # ── Metrics ────────────────────────────────────────────────────────────────
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total bookings", len(df))
    m2.metric("Showing",        len(filtered))
    m3.metric("Departments",    df["Department"].nunique())
    emerg = df[df["Urgency"].str.lower().isin(["emergency", "urgent"])].shape[0] if "Urgency" in df else 0
    m4.metric("Urgent/Emergency", emerg)

    st.markdown("---")

    # ── Table ──────────────────────────────────────────────────────────────────
    show_cols = [c for c in
        ["S.No", "Name", "Department", "Date", "Time", "Urgency", "Doctor", "Booked By", "Source"]
        if c in filtered.columns]

    st.dataframe(
        filtered[show_cols],
        use_container_width=True,
        hide_index=True,
        column_config={
            "S.No":      st.column_config.NumberColumn("S.No",   width="small"),
            "Urgency":   st.column_config.TextColumn("Priority", width="small"),
            "Booked By": st.column_config.TextColumn("Booked by"),
            "Source":    st.column_config.TextColumn("Source",   width="medium"),
        },
    )

    # ── Export ─────────────────────────────────────────────────────────────────
    csv = filtered.to_csv(index=False).encode("utf-8")
    st.download_button(
        "⬇ Export to CSV",
        data=csv,
        file_name="medireserve_bookings.csv",
        mime="text/csv",
        use_container_width=True,
    )


def _load_records() -> list[dict]:
    """
    Try Supabase first (returns all bookings persisted across sessions).
    Fall back to the current session's in-memory list.
    """
    try:
        from supabase_db import get_bookings_db, is_connected
        if is_connected():
            db_records = get_bookings_db(limit=1000)
            if db_records is not None:
                return db_records
    except Exception:
        pass
    return st.session_state.get(SK.RECORDS, [])
