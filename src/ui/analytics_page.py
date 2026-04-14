"""
ui/analytics_page.py — MediReserve Pro
Live Operations Intelligence Dashboard.

Sections:
  1. AI ops narrative  — streamed plain-English briefing
  2. Real-time KPIs    — 6 metric cards updating live
  3. Demand forecast   — 7-day bar chart + day breakdown
  4. No-show risk      — ranked risk table with actions
  5. Anomaly feed      — real-time alert cards
  6. Capacity heatmap  — dept utilisation bars
  7. Communications    — WhatsApp/SMS queue stats

Accessible to: admin, receptionist (read-only for viewer)
"""

from __future__ import annotations

from datetime import datetime

import streamlit as st
import pandas as pd

from session import SK, init_session
from auth import require_permission, current_user
from analytics_engine import (
    build_summary,
    score_all,
    detect_anomalies,
    forecast_demand,
    analyse_capacity,
    stream_ops_narrative,
    AnalyticsSummary,
)


_ANALYTICS_CSS = """
<style>
  .kpi-grid { display: grid; grid-template-columns: repeat(3,1fr); gap: 10px; margin-bottom: 24px; }
  .kpi-card { background: var(--color-background-secondary); border-radius: 10px; padding: 14px 16px; }
  .kpi-label { font-family: 'IBM Plex Mono', monospace; font-size: 10px; letter-spacing: 1px;
               text-transform: uppercase; color: var(--color-text-tertiary); margin-bottom: 6px; }
  .kpi-value { font-family: 'Space Grotesk', sans-serif; font-size: 26px; font-weight: 800;
               color: var(--color-text-primary); line-height: 1; }
  .kpi-sub   { font-size: 11px; color: var(--color-text-secondary); margin-top: 3px; }
  .kpi-delta-up   { color: #166534; font-size: 11px; }
  .kpi-delta-down { color: #991b1b; font-size: 11px; }

  .ai-brief-box { background: var(--color-background-secondary);
                  border-left: 3px solid #00C896;
                  border-radius: 0 10px 10px 0;
                  padding: 14px 18px; font-size: 14px; line-height: 1.7;
                  color: var(--color-text-primary); margin-bottom: 24px; }
  .ai-brief-label { font-family: 'IBM Plex Mono', monospace; font-size: 10px;
                    letter-spacing: 1.5px; text-transform: uppercase;
                    color: #00C896; margin-bottom: 8px; }

  .anomaly-card { border-radius: 10px; padding: 12px 14px; margin-bottom: 8px;
                  border: 0.5px solid; }
  .anomaly-critical { background: #fef2f2; border-color: #fecaca; }
  .anomaly-warning  { background: #fff8e1; border-color: #fde68a; }
  .anomaly-info     { background: #e8f2fd; border-color: #bfdbfe; }
  .anomaly-hdr  { font-size: 13px; font-weight: 500; margin-bottom: 4px; }
  .anomaly-body { font-size: 12px; color: var(--color-text-secondary); margin-bottom: 6px; }
  .anomaly-rec  { font-size: 11px; font-style: italic; }
  .anomaly-badge { font-family: 'IBM Plex Mono', monospace; font-size: 9px; font-weight: 600;
                   padding: 1px 7px; border-radius: 100px; display: inline-block; margin-bottom: 4px; }
  .ab-critical { background: #fef2f2; color: #991b1b; border: 0.5px solid #fca5a5; }
  .ab-warning  { background: #fff8e1; color: #92400e; border: 0.5px solid #fde68a; }
  .ab-info     { background: #e8f2fd; color: #1e40af; border: 0.5px solid #bfdbfe; }

  .risk-badge { font-family: 'IBM Plex Mono', monospace; font-size: 10px; font-weight: 600;
                padding: 2px 8px; border-radius: 100px; }
  .risk-critical { background: #fef2f2; color: #991b1b; }
  .risk-high     { background: #fff8e1; color: #92400e; }
  .risk-medium   { background: #fefce8; color: #713f12; }
  .risk-low      { background: #f0fdf4; color: #166534; }

  .forecast-bar-bg { height: 8px; background: var(--color-border-tertiary);
                     border-radius: 4px; overflow: hidden; margin-top: 4px; }
  .forecast-bar-fill { height: 8px; border-radius: 4px; background: #0071e3; }

  .cap-bar-bg   { flex: 1; height: 6px; background: var(--color-border-tertiary);
                  border-radius: 4px; overflow: hidden; }
  .cap-bar-fill { height: 6px; border-radius: 4px; }

  .msg-stat-card { background: var(--color-background-secondary); border-radius: 8px;
                   padding: 10px 14px; text-align: center; }
  .msg-stat-n { font-family: 'Space Grotesk', sans-serif; font-size: 20px;
                font-weight: 800; color: var(--color-text-primary); }
  .msg-stat-l { font-size: 11px; color: var(--color-text-secondary); margin-top: 2px; }

  .section-hdr { font-family: 'IBM Plex Mono', monospace; font-size: 10px;
                 letter-spacing: 1.5px; text-transform: uppercase;
                 color: var(--color-text-tertiary); margin-bottom: 12px;
                 padding-bottom: 8px; border-bottom: 0.5px solid var(--color-border-tertiary); }
</style>
"""


def render_analytics_page() -> None:
    if not require_permission("records"):
        return

    init_session()
    st.markdown(_ANALYTICS_CSS, unsafe_allow_html=True)

    st.markdown(
        '<h2 style="font-family:\'Space Grotesk\',sans-serif;font-weight:800;margin-bottom:4px">'
        'Operations Intelligence</h2>'
        '<p style="color:var(--color-text-secondary);font-size:14px;margin-bottom:20px">'
        'Predictive analytics, no-show risk scoring, demand forecasting, and real-time anomaly detection.</p>',
        unsafe_allow_html=True,
    )

    records: list[dict] = st.session_state.get(SK.RECORDS, [])

    # Add sample data if no bookings yet (demo mode)
    if len(records) < 3:
        records = _demo_records() + records

    summary = build_summary(records)

    # ── Refresh control ────────────────────────────────────────────────────────
    col_r, col_ts = st.columns([1, 3])
    with col_r:
        if st.button("↺ Refresh", use_container_width=True):
            st.rerun()
    with col_ts:
        st.markdown(
            f'<div style="font-family:\'IBM Plex Mono\',monospace;font-size:11px;'
            f'color:var(--color-text-tertiary);padding-top:6px">'
            f'Last updated: {datetime.now().strftime("%H:%M:%S")}</div>',
            unsafe_allow_html=True,
        )

    # ── AI narrative (streamed) ────────────────────────────────────────────────
    st.markdown('<div class="ai-brief-label">AI operations briefing</div>', unsafe_allow_html=True)
    brief_key = "analytics_brief"
    if brief_key not in st.session_state:
        placeholder = st.empty()
        accumulated = ""
        for token in stream_ops_narrative(summary):
            accumulated += token
            placeholder.markdown(
                f'<div class="ai-brief-box">{accumulated}▍</div>',
                unsafe_allow_html=True,
            )
        placeholder.markdown(
            f'<div class="ai-brief-box">{accumulated}</div>',
            unsafe_allow_html=True,
        )
        st.session_state[brief_key] = accumulated
    else:
        st.markdown(
            f'<div class="ai-brief-box">{st.session_state[brief_key]}</div>',
            unsafe_allow_html=True,
        )

    # ── KPI strip ──────────────────────────────────────────────────────────────
    st.markdown('<div class="section-hdr" style="margin-top:20px">Key metrics</div>', unsafe_allow_html=True)
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    kpis = [
        (k1, "Total bookings",      str(summary.total_bookings),       "all time"),
        (k2, "Daily average",       str(summary.avg_daily),            "bookings/day"),
        (k3, "Busiest dept",        summary.busiest_dept[:12],         "by volume"),
        (k4, "High no-show risk",   str(summary.no_show_risk_high),    "need attention"),
        (k5, "Anomalies",           str(len(summary.anomalies)),       "detected today"),
        (k6, "Forecast (tomorrow)", str(summary.forecasts[0].predicted_bookings if summary.forecasts else "—"), "predicted"),
    ]
    for col, label, value, sub in kpis:
        with col:
            st.markdown(
                f'<div class="kpi-card">'
                f'<div class="kpi-label">{label}</div>'
                f'<div class="kpi-value">{value}</div>'
                f'<div class="kpi-sub">{sub}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown("<br>", unsafe_allow_html=True)

    col_left, col_right = st.columns([3, 2], gap="large")

    with col_left:
        # ── Demand forecast ────────────────────────────────────────────────────
        st.markdown('<div class="section-hdr">7-day demand forecast</div>', unsafe_allow_html=True)
        if summary.forecasts:
            max_pred = max(f.predicted_bookings for f in summary.forecasts)
            for f in summary.forecasts:
                pct = int((f.predicted_bookings / max(max_pred, 1)) * 100)
                conf_pct = int(f.confidence * 100)
                st.markdown(
                    f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">'
                    f'<div style="min-width:90px;font-size:12px;color:var(--color-text-primary)">'
                    f'{f.day_name[:3]} {f.date[5:]}</div>'
                    f'<div style="flex:1">'
                    f'<div style="display:flex;justify-content:space-between;font-size:11px;'
                    f'color:var(--color-text-secondary);margin-bottom:2px">'
                    f'<span>{f.busiest_dept}</span>'
                    f'<span style="font-family:\'IBM Plex Mono\',monospace">'
                    f'{f.predicted_bookings} · {conf_pct}% conf</span></div>'
                    f'<div class="forecast-bar-bg">'
                    f'<div class="forecast-bar-fill" style="width:{pct}%"></div>'
                    f'</div></div></div>',
                    unsafe_allow_html=True,
                )

        # ── No-show risk table ─────────────────────────────────────────────────
        st.markdown('<div class="section-hdr" style="margin-top:20px">No-show risk scoring</div>', unsafe_allow_html=True)
        risks = score_all(records)
        if risks:
            risk_data = [
                {
                    "Patient":   r.patient_name,
                    "Dept":      r.department,
                    "Date":      r.date,
                    "Risk":      r.risk_level.title(),
                    "Score":     f"{int(r.risk_score*100)}%",
                    "Action":    r.recommended_action[:45] + "…" if len(r.recommended_action) > 45 else r.recommended_action,
                }
                for r in risks[:8]
            ]
            df_risk = pd.DataFrame(risk_data)
            st.dataframe(
                df_risk,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Risk":   st.column_config.TextColumn("Risk",  width="small"),
                    "Score":  st.column_config.TextColumn("Score", width="small"),
                    "Action": st.column_config.TextColumn("Recommended action"),
                },
            )
        else:
            st.info("No upcoming bookings to score.", icon="✅")

    with col_right:
        # ── Anomaly feed ───────────────────────────────────────────────────────
        st.markdown('<div class="section-hdr">Live anomaly feed</div>', unsafe_allow_html=True)
        anomalies = detect_anomalies(records)
        if anomalies:
            for a in anomalies[:4]:
                sev_cls  = f"anomaly-{a.severity}"
                badge_cls= f"ab-{a.severity}"
                icon = {"critical": "🔴", "warning": "🟡", "info": "🔵"}.get(a.severity, "⚪")
                st.markdown(
                    f'<div class="anomaly-card {sev_cls}">'
                    f'<span class="anomaly-badge {badge_cls}">{a.severity.upper()}</span>'
                    f'<div class="anomaly-hdr">{icon} {a.anomaly_type.replace("_"," ").title()}</div>'
                    f'<div class="anomaly-body">{a.description}</div>'
                    f'<div class="anomaly-rec">→ {a.recommended}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.markdown(
                '<div class="anomaly-card anomaly-info">'
                '<div class="anomaly-hdr">🟢 All clear</div>'
                '<div class="anomaly-body">No anomalies detected. Operations normal.</div>'
                '</div>',
                unsafe_allow_html=True,
            )

        # ── Capacity ───────────────────────────────────────────────────────────
        st.markdown('<div class="section-hdr" style="margin-top:20px">Department capacity</div>', unsafe_allow_html=True)
        capacity = analyse_capacity(records)
        for c in capacity[:6]:
            pct      = int(c.utilisation * 100)
            bar_color = (
                "#ef4444" if c.overflow_risk else
                "#f59e0b" if pct > 60 else
                "#00C896"
            )
            st.markdown(
                f'<div style="margin-bottom:10px">'
                f'<div style="display:flex;justify-content:space-between;'
                f'font-size:12px;margin-bottom:3px">'
                f'<span style="color:var(--color-text-primary)">{c.department}</span>'
                f'<span style="font-family:\'IBM Plex Mono\',monospace;color:var(--color-text-secondary)">'
                f'{pct}%{"  ⚠" if c.overflow_risk else ""}</span>'
                f'</div>'
                f'<div class="cap-bar-bg">'
                f'<div class="cap-bar-fill" style="width:{pct}%;background:{bar_color}"></div>'
                f'</div></div>',
                unsafe_allow_html=True,
            )

        # ── WhatsApp stats ─────────────────────────────────────────────────────
        st.markdown('<div class="section-hdr" style="margin-top:20px">Communications</div>', unsafe_allow_html=True)
        try:
            from whatsapp_engine import get_stats
            stats = get_stats()
            m1, m2, m3 = st.columns(3)
            for col, label, val in [
                (m1, "Queued",  stats["queued"]),
                (m2, "Sent",    stats["sent"]),
                (m3, "Failed",  stats["failed"]),
            ]:
                with col:
                    st.markdown(
                        f'<div class="msg-stat-card">'
                        f'<div class="msg-stat-n">{val}</div>'
                        f'<div class="msg-stat-l">{label}</div>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
        except Exception:
            st.caption("WhatsApp engine not initialised.")

    # ── Clear brief cache on manual refresh ───────────────────────────────────
    if st.button("↺ Regenerate AI briefing", use_container_width=False):
        st.session_state.pop("analytics_brief", None)
        st.rerun()


# ── Demo records for empty state ───────────────────────────────────────────────
def _demo_records() -> list[dict]:
    from datetime import date, timedelta
    today = date.today()
    depts = ["Cardiology","Neurology","Orthopedics","General Medicine","Emergency","Dermatology"]
    urgencies = ["Routine","Urgent","Routine","Routine","Emergency","Routine"]
    names = ["Demo Patient A","Demo Patient B","Demo Patient C","Demo Patient D","Demo Patient E","Demo Patient F"]
    records = []
    for i, (dept, urg, name) in enumerate(zip(depts, urgencies, names)):
        offset = i - 2
        records.append({
            "S.No": i+1, "Name": name, "Department": dept,
            "Date": (today + timedelta(days=offset)).isoformat(),
            "Time": "10:00 AM", "Doctor": "Dr. Demo", "Urgency": urg,
            "Notes": "Demo booking", "Source": "AI Chat", "Booked By": "Demo"
        })
    return records
