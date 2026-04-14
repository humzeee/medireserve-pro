"""
ui/comms_page.py — MediReserve Pro
Patient Communications Centre.
Send, schedule, and track WhatsApp/SMS messages from the queue.
"""

from __future__ import annotations

from datetime import datetime

import streamlit as st
import pandas as pd

from session import SK, init_session
from auth import require_permission
from whatsapp_engine import (
    get_queue, get_log, get_stats, process_queue,
    schedule_confirmation, schedule_reminders,
    schedule_followup, schedule_no_show,
)


_CSS = """
<style>
  .msg-card { background: var(--color-background-primary);
              border: 0.5px solid var(--color-border-tertiary);
              border-radius: 10px; padding: 12px 16px; margin-bottom: 8px; }
  .msg-card:hover { border-color: var(--color-border-secondary); }
  .msg-channel-wa  { background:#e8f5e9; color:#1b5e20; }
  .msg-channel-sms { background:#e8f2fd; color:#0c447c; }
  .msg-channel-mock{ background:#f5f5f4; color:#57534e; }
  .msg-pill { font-family:'IBM Plex Mono',monospace; font-size:10px; font-weight:600;
              padding:2px 8px; border-radius:100px; display:inline-block; }
  .status-queued    { background:#fefce8; color:#713f12; }
  .status-sent      { background:#f0fdf4; color:#166534; }
  .status-delivered { background:#e8f2fd; color:#185fa5; }
  .status-failed    { background:#fef2f2; color:#991b1b; }
  .msg-body { font-size:12px; color:var(--color-text-secondary);
              white-space:pre-wrap; margin-top:6px; line-height:1.5;
              background:var(--color-background-secondary); padding:8px 10px;
              border-radius:6px; font-family:'IBM Plex Mono',monospace; }
  .stat-row { display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin-bottom:20px; }
  .stat-box { background:var(--color-background-secondary); border-radius:8px; padding:12px; text-align:center; }
  .stat-n { font-family:'Space Grotesk',sans-serif; font-size:22px; font-weight:800; color:var(--color-text-primary); }
  .stat-l { font-size:11px; color:var(--color-text-secondary); }
</style>
"""

_CHANNEL_ICONS = {"whatsapp": "💬", "sms": "📱", "mock": "🔇"}
_STATUS_ICONS  = {"queued": "⏳", "sent": "✅", "delivered": "✅", "failed": "❌"}


def render_comms_page() -> None:
    if not require_permission("chat"):  # receptionists and admins
        return

    init_session()
    st.markdown(_CSS, unsafe_allow_html=True)

    st.markdown(
        '<h2 style="font-family:\'Space Grotesk\',sans-serif;font-weight:800;margin-bottom:4px">'
        'Communications Centre</h2>'
        '<p style="color:var(--color-text-secondary);font-size:14px;margin-bottom:20px">'
        'WhatsApp and SMS queue — automated appointment reminders and follow-ups.</p>',
        unsafe_allow_html=True,
    )

    # ── Stats ──────────────────────────────────────────────────────────────────
    stats = get_stats()
    st.markdown(
        f'<div class="stat-row">'
        f'<div class="stat-box"><div class="stat-n">{stats["total"]}</div>'
        f'<div class="stat-l">All messages</div></div>'
        f'<div class="stat-box"><div class="stat-n">{stats["queued"]}</div>'
        f'<div class="stat-l">Queued</div></div>'
        f'<div class="stat-box"><div class="stat-n">{stats["sent"]}</div>'
        f'<div class="stat-l">Sent</div></div>'
        f'<div class="stat-box"><div class="stat-n">{stats["failed"]}</div>'
        f'<div class="stat-l">Failed</div></div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── Manual trigger ─────────────────────────────────────────────────────────
    c1, c2 = st.columns(2)
    with c1:
        if st.button("▶ Process queue now", type="primary", use_container_width=True):
            sent, failed = process_queue()
            if sent + failed > 0:
                st.success(f"Processed: {sent} sent, {failed} failed.")
            else:
                st.info("Nothing due in the queue.")
            st.rerun()

    with c2:
        records = st.session_state.get(SK.RECORDS, [])
        if records and st.button("📨 Schedule all reminders", use_container_width=True):
            count = 0
            for r in records:
                msgs = schedule_reminders(r)
                count += len(msgs)
            st.success(f"Queued {count} reminder messages.")
            st.rerun()

    tab_queue, tab_log, tab_compose = st.tabs(
        ["⏳  Queue", "✅  Sent log", "✏️  Compose"]
    )

    # ── Queue ──────────────────────────────────────────────────────────────────
    with tab_queue:
        queue = get_queue()
        if not queue:
            st.info("Queue is empty.", icon="✅")
        else:
            for msg in queue[:20]:
                _render_message_card(msg)

    # ── Log ────────────────────────────────────────────────────────────────────
    with tab_log:
        log = get_log()
        if not log:
            st.info("No messages sent yet.")
        else:
            log_data = [
                {
                    "ID":        msg.message_id,
                    "Template":  msg.template.replace("_", " ").title(),
                    "Recipient": msg.recipient,
                    "Channel":   msg.channel.title(),
                    "Status":    msg.status.title(),
                    "Sent":      msg.sent_at[:16] if msg.sent_at else "—",
                    "Booking":   f"#{msg.booking_sn}" if msg.booking_sn else "—",
                }
                for msg in log[:50]
            ]
            st.dataframe(
                pd.DataFrame(log_data),
                use_container_width=True, hide_index=True,
            )
            csv = pd.DataFrame(log_data).to_csv(index=False).encode()
            st.download_button("⬇ Export log", csv, "comms_log.csv", "text/csv")

    # ── Compose ────────────────────────────────────────────────────────────────
    with tab_compose:
        st.markdown(
            '<p style="font-size:13px;color:var(--color-text-secondary);margin-bottom:16px">'
            'Manually queue a message for a specific booking.</p>',
            unsafe_allow_html=True,
        )
        records = st.session_state.get(SK.RECORDS, [])
        if not records:
            st.info("No bookings yet. Create a booking first.")
            return

        booking_labels = [f"#{r['S.No']} — {r['Name']} ({r['Department']}, {r['Date']})" for r in records]
        chosen_idx = st.selectbox("Select booking", range(len(records)),
                                  format_func=lambda i: booking_labels[i])
        chosen = records[chosen_idx]

        phone = st.text_input("Patient phone (optional)", placeholder="+92-300-1234567",
                              help="Leave blank to queue in mock/log mode.")
        if phone:
            chosen["_phone"] = phone

        msg_type = st.selectbox("Message type", [
            "confirmation", "reminder_48h", "reminder_2h",
            "followup", "no_show_offer"
        ], format_func=lambda x: x.replace("_", " ").title())

        col_send, col_preview = st.columns(2)
        with col_preview:
            if st.button("Preview", use_container_width=True):
                from whatsapp_engine import _render as _r
                st.code(_r(msg_type, chosen), language=None)

        with col_send:
            if st.button("Queue message", type="primary", use_container_width=True):
                fn = {
                    "confirmation":  schedule_confirmation,
                    "reminder_48h":  lambda b, p: schedule_reminders(b, p)[0] if schedule_reminders(b, p) else None,
                    "reminder_2h":   lambda b, p: schedule_reminders(b, p)[-1] if schedule_reminders(b, p) else None,
                    "followup":      schedule_followup,
                    "no_show_offer": schedule_no_show,
                }.get(msg_type)
                if fn:
                    msg = fn(chosen, phone or None)
                    if msg:
                        st.success(f"✓ {msg.message_id} queued ({msg.channel}).")
                        st.rerun()


def _render_message_card(msg) -> None:
    ch_cls  = f"msg-channel-{msg.channel}"
    st_cls  = f"status-{msg.status}"
    ch_icon = _CHANNEL_ICONS.get(msg.channel, "📨")
    st_icon = _STATUS_ICONS.get(msg.status, "•")

    scheduled = msg.scheduled_at[:16].replace("T", " ")

    st.markdown(
        f'<div class="msg-card">'
        f'<div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px">'
        f'<div style="display:flex;gap:6px;align-items:center">'
        f'<span class="msg-pill {ch_cls}">{ch_icon} {msg.channel.title()}</span>'
        f'<span class="msg-pill {st_cls}">{st_icon} {msg.status.title()}</span>'
        f'<span style="font-size:11px;color:var(--color-text-tertiary)">'
        f'{msg.template.replace("_"," ").title()}</span>'
        f'</div>'
        f'<span style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;'
        f'color:var(--color-text-tertiary)">due {scheduled} · {msg.message_id}</span>'
        f'</div>'
        f'<div style="font-size:12px;color:var(--color-text-secondary)">'
        f'To: {msg.recipient} · Booking #{msg.booking_sn}</div>'
        f'<div class="msg-body">{msg.body[:200]}{"…" if len(msg.body)>200 else ""}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
