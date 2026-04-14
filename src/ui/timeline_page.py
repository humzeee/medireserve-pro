"""
ui/timeline_page.py — MediReserve Pro
Patient Timeline View.

Layout (two-column):
  LEFT  (2/3): Search bar → patient header card → vertical timeline
  RIGHT (1/3): AI briefing (streamed) → vitals strip → meds list →
               allergies → departments radar → quick-book button
"""

from __future__ import annotations

from datetime import date, datetime

import streamlit as st

from session import SK, init_session
from patient_db import (
    PatientRecord,
    Appointment,
    get_patient,
    search_patients,
    get_all_patients,
)
from timeline_ai import stream_patient_summary


# ── CSS ────────────────────────────────────────────────────────────────────────
_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500&family=Space+Grotesk:wght@700;800&family=IBM+Plex+Mono:wght@400;500&display=swap');

.tl-page { font-family: 'DM Sans', sans-serif; }

/* Patient header */
.pt-header {
  display: flex; align-items: center; gap: 18px;
  background: var(--color-background-primary);
  border: 0.5px solid var(--color-border-secondary);
  border-radius: 14px; padding: 18px 20px; margin-bottom: 20px;
}
.pt-avatar {
  width: 56px; height: 56px; border-radius: 50%; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-family: 'Space Grotesk', sans-serif; font-size: 20px;
  font-weight: 800; color: #fff;
}
.pt-name  { font-family: 'Space Grotesk', sans-serif; font-size: 20px;
            font-weight: 800; color: var(--color-text-primary); margin-bottom: 3px; }
.pt-meta  { font-size: 13px; color: var(--color-text-secondary);
            display: flex; gap: 14px; flex-wrap: wrap; }
.pt-meta span { display: flex; align-items: center; gap: 4px; }
.pt-badge { font-family: 'IBM Plex Mono', monospace; font-size: 10px;
            font-weight: 600; padding: 2px 8px; border-radius: 100px;
            letter-spacing: .5px; }
.badge-bg { background: var(--color-background-info);    color: var(--color-text-info); }
.badge-rg { background: #E6F1FB; color: #185FA5; }
.badge-od { background: var(--color-background-danger);  color: var(--color-text-danger); }
.badge-ab { background: var(--color-background-warning); color: var(--color-text-warning); }

/* Stat strip */
.stat-strip { display: grid; grid-template-columns: repeat(4,1fr); gap: 8px; margin-bottom: 20px; }
.stat-box   { background: var(--color-background-secondary); border-radius: 8px;
              padding: 10px 12px; text-align: center; }
.stat-num   { font-family: 'Space Grotesk', sans-serif; font-size: 22px;
              font-weight: 800; color: var(--color-text-primary); line-height: 1; }
.stat-lbl   { font-size: 11px; color: var(--color-text-secondary); margin-top: 3px; }

/* Timeline */
.tl-wrap       { position: relative; padding-left: 28px; }
.tl-spine      { position: absolute; left: 9px; top: 8px; bottom: 0;
                 width: 2px; background: var(--color-border-secondary); }
.tl-item       { position: relative; margin-bottom: 20px; }
.tl-dot        { position: absolute; left: -24px; top: 6px;
                 width: 14px; height: 14px; border-radius: 50%;
                 border: 2px solid var(--color-background-primary);
                 box-shadow: 0 0 0 2px var(--color-border-primary); }
.dot-completed { background: #00C896; box-shadow: 0 0 0 2px #00C89660; }
.dot-scheduled { background: #0071E3; box-shadow: 0 0 0 2px #0071E360; }
.dot-cancelled { background: #888;    box-shadow: 0 0 0 2px #88888860; }
.dot-no_show   { background: #EF4444; box-shadow: 0 0 0 2px #EF444460; }
.tl-card       { background: var(--color-background-primary);
                 border: 0.5px solid var(--color-border-tertiary);
                 border-radius: 10px; padding: 12px 14px; }
.tl-card:hover { border-color: var(--color-border-secondary);
                 background: var(--color-background-secondary); }
.tl-card-head  { display: flex; justify-content: space-between;
                 align-items: flex-start; margin-bottom: 6px; }
.tl-dept       { font-size: 13px; font-weight: 500; color: var(--color-text-primary); }
.tl-date-str   { font-family: 'IBM Plex Mono', monospace; font-size: 11px;
                 color: var(--color-text-secondary); }
.tl-doctor     { font-size: 12px; color: var(--color-text-secondary); margin-bottom: 5px; }
.tl-notes      { font-size: 12px; color: var(--color-text-primary);
                 line-height: 1.5; margin-bottom: 6px; }
.tl-tags       { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
.tl-tag        { font-size: 10px; padding: 2px 7px; border-radius: 100px;
                 font-family: 'IBM Plex Mono', monospace; }
.tag-dx        { background: #EEF2FF; color: #3730A3; }
.tag-rx        { background: #F0FDF4; color: #166534; }
.tag-urg-routine   { background: #F0FDF4; color: #166534; }
.tag-urg-urgent    { background: #FFF8E1; color: #B45309; }
.tag-urg-emergency { background: #FEF2F2; color: #991B1B; }
.tl-status-pill { font-size: 10px; font-weight: 600; padding: 2px 8px;
                  border-radius: 100px; font-family: 'IBM Plex Mono', monospace; }
.status-completed { background: #F0FDF4; color: #166534; }
.status-scheduled { background: #E8F2FD; color: #185FA5; }
.status-cancelled { background: #F4F4F4; color: #666; }
.status-no_show   { background: #FEF2F2; color: #991B1B; }

/* Future appointment highlight */
.tl-card.future { border-color: #0071E360; background: #E8F2FD22; }
.tl-card.future .tl-dept { color: #0071E3; }

/* Right panel */
.panel-section { margin-bottom: 20px; }
.panel-lbl     { font-family: 'IBM Plex Mono', monospace; font-size: 9px;
                 letter-spacing: 1.5px; text-transform: uppercase;
                 color: var(--color-text-tertiary); margin-bottom: 10px; }
.ai-brief      { background: var(--color-background-secondary);
                 border-left: 3px solid #00C896;
                 border-radius: 0 8px 8px 0;
                 padding: 12px 14px; font-size: 13px;
                 line-height: 1.65; color: var(--color-text-primary); }
.med-chip      { display: inline-flex; align-items: center; gap: 4px;
                 background: #F0FDF4; border: 0.5px solid #BBF7D0;
                 color: #166534; font-size: 11px; padding: 3px 9px;
                 border-radius: 100px; margin: 2px; font-family: 'IBM Plex Mono', monospace; }
.allergy-chip  { display: inline-flex; align-items: center; gap: 4px;
                 background: #FEF2F2; border: 0.5px solid #FECACA;
                 color: #991B1B; font-size: 11px; padding: 3px 9px;
                 border-radius: 100px; margin: 2px; font-family: 'IBM Plex Mono', monospace; }
.condition-chip{ display: inline-flex; align-items: center;
                 background: #EEF2FF; border: 0.5px solid #C7D2FE;
                 color: #3730A3; font-size: 11px; padding: 3px 9px;
                 border-radius: 100px; margin: 2px; font-family: 'IBM Plex Mono', monospace; }
.dept-row      { display: flex; align-items: center; justify-content: space-between;
                 padding: 5px 0; border-bottom: 0.5px solid var(--color-border-tertiary);
                 font-size: 12px; }
.dept-row:last-child { border-bottom: none; }
.dept-bar-bg   { flex: 1; height: 4px; background: var(--color-border-tertiary);
                 border-radius: 4px; margin: 0 10px; overflow: hidden; }
.dept-bar-fill { height: 4px; border-radius: 4px; background: #0071E3; }

/* Quick-book button */
.qbook-btn     { width: 100%; padding: 12px; background: #00C896; color: #fff;
                 border: none; border-radius: 8px; font-family: 'DM Sans', sans-serif;
                 font-size: 14px; font-weight: 500; cursor: pointer; margin-top: 4px; }
.empty-state   { text-align: center; padding: 60px 20px;
                 color: var(--color-text-secondary); font-size: 14px;
                 line-height: 1.7; }
.empty-icon    { font-size: 40px; margin-bottom: 12px; display: block; }

/* Year divider */
.year-divider  { display: flex; align-items: center; gap: 10px;
                 margin: 24px 0 16px; }
.year-label    { font-family: 'IBM Plex Mono', monospace; font-size: 11px;
                 font-weight: 600; color: var(--color-text-secondary);
                 white-space: nowrap; }
.year-line     { flex: 1; height: 0.5px; background: var(--color-border-secondary); }
</style>
"""


# ── Avatar colour wheel ────────────────────────────────────────────────────────

_AVATAR_COLORS = [
    "#0071E3", "#00C896", "#8B5CF6", "#F59E0B",
    "#EF4444", "#10B981", "#EC4899", "#6366F1",
]

def _avatar_color(name: str) -> str:
    return _AVATAR_COLORS[hash(name) % len(_AVATAR_COLORS)]

def _initials(name: str) -> str:
    parts = name.strip().split()
    return (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else name[:2].upper()


# ── Header card ────────────────────────────────────────────────────────────────

def _render_patient_header(record: PatientRecord) -> None:
    color  = _avatar_color(record.name)
    inits  = _initials(record.name)
    age    = f"{record.age} yrs" if record.age else "age unknown"
    bg     = record.blood_group or "—"
    cnic   = record.cnic or "—"
    phone  = record.phone or "—"

    # Blood group badge style
    bg_class = (
        "badge-od" if "O" in bg else
        "badge-ab" if "AB" in bg else
        "badge-rg" if bg != "—" else "badge-bg"
    )

    cond_pills = "".join(
        f'<span class="condition-chip">{c}</span>'
        for c in record.conditions
    ) if record.conditions else '<span style="font-size:12px;color:#aaa">No chronic conditions</span>'

    st.markdown(f"""
    <div class="pt-header">
      <div class="pt-avatar" style="background:{color}">{inits}</div>
      <div style="flex:1;min-width:0">
        <div class="pt-name">{record.name}</div>
        <div class="pt-meta">
          <span>🎂 {age}</span>
          <span>🩸 <span class="pt-badge {bg_class}">{bg}</span></span>
          <span>🪪 {cnic}</span>
          <span>📞 {phone}</span>
        </div>
        <div style="margin-top:8px">{cond_pills}</div>
      </div>
      <div style="text-align:right;font-family:'IBM Plex Mono',monospace;font-size:10px;
                  color:#aaa;flex-shrink:0">{record.patient_id}</div>
    </div>
    """, unsafe_allow_html=True)


# ── Stat strip ─────────────────────────────────────────────────────────────────

def _render_stat_strip(record: PatientRecord) -> None:
    lv = record.last_visit
    last_str = lv.display_date if lv else "—"
    nxt = record.next_appointment
    nxt_str = nxt.date_obj.strftime("%-d %b") if nxt else "None"

    st.markdown(f"""
    <div class="stat-strip">
      <div class="stat-box">
        <div class="stat-num">{record.total_visits}</div>
        <div class="stat-lbl">Total visits</div>
      </div>
      <div class="stat-box">
        <div class="stat-num">{len(record.all_departments)}</div>
        <div class="stat-lbl">Departments</div>
      </div>
      <div class="stat-box">
        <div class="stat-num">{len(record.all_medicines)}</div>
        <div class="stat-lbl">Medications</div>
      </div>
      <div class="stat-box">
        <div class="stat-num" style="font-size:14px">{nxt_str}</div>
        <div class="stat-lbl">Next appt</div>
      </div>
    </div>
    """, unsafe_allow_html=True)


# ── Timeline ───────────────────────────────────────────────────────────────────

def _render_timeline(record: PatientRecord) -> None:
    if not record.appointments:
        st.markdown(
            '<div class="empty-state">'
            '<span class="empty-icon">📭</span>'
            'No appointment history recorded yet.</div>',
            unsafe_allow_html=True,
        )
        return

    # Sort newest first (future at top, then past descending)
    sorted_appts = sorted(
        record.appointments,
        key=lambda a: (0 if not a.is_past else 1, a.date),
        reverse=False,  # future first, then past newest-first
    )
    # Re-sort: future asc, past desc
    future = sorted([a for a in sorted_appts if not a.is_past], key=lambda a: a.date)
    past   = sorted([a for a in sorted_appts if a.is_past],   key=lambda a: a.date, reverse=True)
    ordered = future + past

    current_year = None
    items_html   = []

    for appt in ordered:
        year = appt.date_obj.year
        if year != current_year:
            current_year = year
            label = "Upcoming" if not appt.is_past else str(year)
            items_html.append(
                f'<div class="year-divider">'
                f'<span class="year-label">{label}</span>'
                f'<div class="year-line"></div>'
                f'</div>'
            )

        dot_class  = f"dot-{appt.status}"
        card_class = "tl-card" + (" future" if not appt.is_past else "")
        status_cls = f"status-{appt.status}"
        urg_cls    = f"tag-urg-{appt.urgency}"

        # Diagnoses pills
        dx_pills = "".join(
            f'<span class="tl-tag tag-dx">Dx: {d}</span>' for d in appt.diagnoses
        )
        # Medicine pills (max 3 shown)
        rx_pills = "".join(
            f'<span class="tl-tag tag-rx">Rx: {m}</span>' for m in appt.medicines[:3]
        )
        if len(appt.medicines) > 3:
            rx_pills += f'<span class="tl-tag tag-rx">+{len(appt.medicines)-3} more</span>'

        tags_row = ""
        if dx_pills or rx_pills:
            tags_row = f'<div class="tl-tags">{dx_pills}{rx_pills}</div>'

        items_html.append(f"""
        <div class="tl-item">
          <div class="{dot_class} tl-dot"></div>
          <div class="{card_class}">
            <div class="tl-card-head">
              <span class="tl-dept">{appt.department}</span>
              <div style="display:flex;align-items:center;gap:6px">
                <span class="tl-tag {urg_cls}">{appt.urgency}</span>
                <span class="tl-status-pill {status_cls}">{appt.status}</span>
              </div>
            </div>
            <div class="tl-date-str">{appt.display_date} &nbsp;·&nbsp; {appt.time} &nbsp;·&nbsp; {appt.doctor}</div>
            <div class="tl-notes" style="margin-top:6px">{appt.notes}</div>
            {tags_row}
          </div>
        </div>
        """)

    html = (
        '<div class="tl-wrap">'
        '<div class="tl-spine"></div>'
        + "".join(items_html)
        + '</div>'
    )
    st.markdown(html, unsafe_allow_html=True)


# ── Right panel ────────────────────────────────────────────────────────────────

def _render_ai_brief(record: PatientRecord) -> None:
    st.markdown('<div class="panel-lbl">AI reception briefing</div>', unsafe_allow_html=True)
    brief_ph = st.empty()
    accumulated = ""
    for token in stream_patient_summary(record):
        accumulated += token
        brief_ph.markdown(
            f'<div class="ai-brief">{accumulated}▍</div>',
            unsafe_allow_html=True,
        )
    brief_ph.markdown(
        f'<div class="ai-brief">{accumulated}</div>',
        unsafe_allow_html=True,
    )


def _render_allergies(record: PatientRecord) -> None:
    st.markdown('<div class="panel-lbl">Allergies</div>', unsafe_allow_html=True)
    if record.allergies:
        chips = "".join(
            f'<span class="allergy-chip">⚠ {a}</span>' for a in record.allergies
        )
        st.markdown(
            f'<div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:16px">{chips}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div style="font-size:12px;color:var(--color-text-secondary);'
            'margin-bottom:16px">No known allergies</div>',
            unsafe_allow_html=True,
        )


def _render_medications(record: PatientRecord) -> None:
    st.markdown('<div class="panel-lbl">Medications ever mentioned</div>', unsafe_allow_html=True)
    if record.all_medicines:
        chips = "".join(
            f'<span class="med-chip">💊 {m}</span>' for m in record.all_medicines
        )
        st.markdown(
            f'<div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:16px">{chips}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div style="font-size:12px;color:var(--color-text-secondary);'
            'margin-bottom:16px">None on record</div>',
            unsafe_allow_html=True,
        )


def _render_dept_breakdown(record: PatientRecord) -> None:
    from collections import Counter
    st.markdown('<div class="panel-lbl">Visits by department</div>', unsafe_allow_html=True)
    counts = Counter(a.department for a in record.appointments if a.is_past)
    if not counts:
        st.markdown(
            '<div style="font-size:12px;color:var(--color-text-secondary);margin-bottom:16px">'
            'No past visits yet.</div>',
            unsafe_allow_html=True,
        )
        return
    total = sum(counts.values())
    rows  = "".join(
        f'<div class="dept-row">'
        f'<span style="color:var(--color-text-primary);min-width:130px">{dept}</span>'
        f'<div class="dept-bar-bg"><div class="dept-bar-fill" '
        f'style="width:{int(cnt/total*100)}%"></div></div>'
        f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:11px;'
        f'color:var(--color-text-secondary);min-width:18px;text-align:right">{cnt}</span>'
        f'</div>'
        for dept, cnt in counts.most_common()
    )
    st.markdown(
        f'<div style="margin-bottom:16px">{rows}</div>',
        unsafe_allow_html=True,
    )


# ── Main page ──────────────────────────────────────────────────────────────────

def render_timeline_page() -> None:
    init_session()
    st.markdown(_CSS, unsafe_allow_html=True)

    # ── Search bar ─────────────────────────────────────────────────────────────
    st.markdown(
        '<h2 style="font-family:\'Space Grotesk\',sans-serif;font-weight:800;'
        'margin-bottom:4px">Patient Timeline</h2>'
        '<p style="color:var(--color-text-secondary);font-size:14px;margin-bottom:20px">'
        'Longitudinal history — every visit, diagnosis, and medication in one view.</p>',
        unsafe_allow_html=True,
    )

    # Search row
    search_col, btn_col = st.columns([5, 1], gap="small")
    with search_col:
        query = st.text_input(
            "Search patient",
            placeholder="Type a name — e.g. Ayesha, Bilal, Sara…",
            label_visibility="collapsed",
            key="timeline_search",
        )
    with btn_col:
        search_clicked = st.button("Search", use_container_width=True, type="primary")

    # Inline search-as-you-type suggestions
    record: PatientRecord | None = None

    if query:
        matches = search_patients(query)
        if len(matches) == 1:
            record = matches[0]
        elif len(matches) > 1:
            st.markdown(
                f'<p style="font-size:12px;color:var(--color-text-secondary);margin:4px 0 8px">'
                f'{len(matches)} patients found — select one:</p>',
                unsafe_allow_html=True,
            )
            names = [m.name for m in matches]
            chosen = st.radio(
                "Select", names, label_visibility="collapsed",
                horizontal=True, key="timeline_pick",
            )
            record = next((m for m in matches if m.name == chosen), None)
        else:
            st.info(
                f'No patient named "{query}" found. '
                "They'll appear here after their first booking.",
                icon="🔍",
            )

    # Quick-access patient list when nothing typed
    if not query:
        st.markdown(
            '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;'
            'letter-spacing:1.5px;text-transform:uppercase;'
            'color:var(--color-text-tertiary);margin:16px 0 8px">Recent patients</p>',
            unsafe_allow_html=True,
        )
        all_pts = get_all_patients()
        # Sort by last visit date
        all_pts.sort(
            key=lambda p: p.last_visit.date if p.last_visit else "0000",
            reverse=True,
        )
        cols = st.columns(min(len(all_pts), 4), gap="small")
        for i, (col, pt) in enumerate(zip(cols, all_pts[:4])):
            with col:
                color = _avatar_color(pt.name)
                inits = _initials(pt.name)
                lv    = pt.last_visit
                lv_str = lv.display_date if lv else "No visits"
                st.markdown(f"""
                <div style="background:var(--color-background-primary);
                            border:0.5px solid var(--color-border-tertiary);
                            border-radius:12px;padding:14px 14px 10px;text-align:center;
                            cursor:pointer">
                  <div style="width:40px;height:40px;border-radius:50%;background:{color};
                              display:flex;align-items:center;justify-content:center;
                              font-family:'Space Grotesk',sans-serif;font-size:15px;
                              font-weight:800;color:#fff;margin:0 auto 8px">{inits}</div>
                  <div style="font-size:13px;font-weight:500;
                              color:var(--color-text-primary);margin-bottom:2px">{pt.name}</div>
                  <div style="font-size:11px;color:var(--color-text-secondary)">{lv_str}</div>
                  <div style="font-size:10px;color:var(--color-text-tertiary);
                              margin-top:3px">{pt.total_visits} visit{'s' if pt.total_visits!=1 else ''}</div>
                </div>
                """, unsafe_allow_html=True)
                if st.button(f"View {pt.name.split()[0]}", key=f"quick_{i}",
                             use_container_width=True):
                    st.session_state["timeline_search"] = pt.name
                    st.rerun()
        return

    if not record:
        return

    st.markdown("---")

    # ── Two-column layout ──────────────────────────────────────────────────────
    col_tl, col_panel = st.columns([2, 1], gap="large")

    with col_tl:
        _render_patient_header(record)
        _render_stat_strip(record)

        st.markdown(
            '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;'
            'letter-spacing:1.5px;text-transform:uppercase;'
            'color:var(--color-text-tertiary);margin-bottom:12px">Appointment history</p>',
            unsafe_allow_html=True,
        )
        _render_timeline(record)

    with col_panel:
        # AI briefing (streamed) — runs once per patient view
        brief_key = f"brief_done_{record.patient_id}"
        cached_brief_key = f"brief_text_{record.patient_id}"

        if not st.session_state.get(brief_key):
            _render_ai_brief(record)
            st.session_state[brief_key] = True
        else:
            # Re-display cached brief without re-streaming
            cached = st.session_state.get(cached_brief_key, "")
            if cached:
                st.markdown(
                    '<div class="panel-lbl">AI reception briefing</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="ai-brief">{cached}</div>',
                    unsafe_allow_html=True,
                )
            else:
                _render_ai_brief(record)

        st.markdown("---")
        _render_allergies(record)
        _render_medications(record)
        _render_dept_breakdown(record)

        st.markdown("---")
        # Quick-book button — pre-fills the chat with this patient's name
        if st.button(
            f"📅  Book appointment for {record.name.split()[0]}",
            use_container_width=True,
            type="primary",
            key="tl_quickbook",
        ):
            # Pre-load name into the booking state and jump to chat
            from ai_engine import BookingState
            st.session_state[SK.BOOKING] = BookingState(name=record.name)
            st.session_state[SK.PAGE]    = "chat"
            # Push a context message so the AI knows who it's booking for
            from session import push_message
            st.session_state[SK.MESSAGES].append({
                "role":    "assistant",
                "content": (
                    f"Welcome back, **{record.name}**! I can see your history. "
                    f"Which department do you need today?"
                ),
            })
            st.session_state[SK.GREETING_DONE] = True
            st.rerun()
