"""
ui/chat_page.py — MediReserve Pro
AI Conversation Interface — v2: Streaming + Appointment Slot Picker.

Flow:
  chatting
    |  patient sends message
    +- stream_clarification() -> tokens appear live in the chat bubble
    +- extract_fields_silent() -> updates BookingState silently
    |
    +- if dept+date now known AND no slot picked yet -> "slot_picking"
    |     get_slots() -> render SlotPickerCard (3 buttons, no text input)
    |
    +- if all required fields present AND slot picked -> "awaiting_confirm"
          show BookingSummaryCard
          patient says confirm/amend/cancel
"""

from __future__ import annotations

from datetime import date, datetime

import streamlit as st

from session import (
    SK, init_session,
    push_message, reset_booking, save_booking, bump_input_key,
)
from ai_engine import (
    BookingState,
    stream_clarification,
    extract_fields_silent,
    handle_confirmation,
    apply_amendment,
    DEPARTMENTS,
    _get_client,
    _GREETING_SYSTEM,
)
from calendar_backend import get_slots, reserve_slot, Slot


# ── Slot picker CSS ────────────────────────────────────────────────────────────
_SLOT_CSS = """
<style>
  .slot-card-wrap { display: flex; gap: 10px; margin: 8px 0 4px; flex-wrap: wrap; }
  .slot-card-html {
    flex: 1; min-width: 140px;
    background: var(--color-background-primary);
    border: 1px solid var(--color-border-secondary);
    border-radius: 10px; padding: 12px 10px; text-align: center;
  }
  .slot-card-html.slot-priority   { border-left: 3px solid #F59E0B; }
  .slot-card-html.slot-emergency  { border-left: 3px solid #EF4444; }
  .slot-time  { font-size: 17px; font-weight: 600; color: var(--color-text-primary); line-height:1.2; }
  .slot-date2 { font-size: 11px; color: var(--color-text-secondary); margin: 2px 0 5px; }
  .slot-doc2  { font-size: 11px; font-weight: 500; color: var(--color-text-primary); }
  .slot-dept2 { font-size: 10px; color: var(--color-text-secondary); }
  .slot-badge2 {
    display: inline-block; font-size: 9px; font-weight: 600;
    padding: 1px 7px; border-radius: 100px; margin-top: 4px;
    font-family: 'IBM Plex Mono', monospace; letter-spacing: .5px;
  }
  .sbadge-priority  { background: #fff4e5; color: #92400E; }
  .sbadge-emergency { background: #fef2f2; color: #991B1B; }
  .sbadge-regular   { background: #f0fdf4; color: #166534; }
</style>
"""


# ── Message rendering ──────────────────────────────────────────────────────────

def _render_message(role: str, content: str) -> None:
    if role == "assistant":
        st.markdown('<div class="msg-label">MediReserve AI</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="msg-ai">{content}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="msg-label msg-label-right">You</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="msg-user">{content}</div>', unsafe_allow_html=True)


def _render_field_strip(state: BookingState) -> None:
    labels = {
        "name":       ("👤", "Name"),
        "department": ("🏥", "Dept"),
        "date":       ("📅", "Date"),
        "time":       ("🕐", "Time"),
        "urgency":    ("⚡", "Priority"),
        "doctor":     ("👨‍⚕️", "Doctor"),
    }
    pills = '<div class="field-strip">'
    for key, (icon, label) in labels.items():
        val = getattr(state, key, None)
        if val and (key != "urgency" or val != "routine"):
            display = val if len(val) < 16 else val[:14] + "…"
            pills += f'<span class="field-pill pill-filled">{icon} {display}</span>'
        elif key == "urgency":
            pills += f'<span class="field-pill pill-filled">{icon} routine</span>'
        else:
            pills += f'<span class="field-pill pill-missing">{icon} {label}?</span>'
    pills += "</div>"
    st.markdown(pills, unsafe_allow_html=True)


def _render_confidence_bar(confidence: float) -> None:
    pct   = int(confidence * 100)
    color = "#00C896" if confidence >= 0.75 else "#F59E0B" if confidence >= 0.4 else "#EF4444"
    st.markdown(f"""
    <div style="display:flex;align-items:center;gap:10px;margin:4px 0 12px">
      <span style="font-size:11px;color:#888;font-family:'IBM Plex Mono',monospace;white-space:nowrap">
        AI confidence
      </span>
      <div class="conf-bar-bg" style="flex:1">
        <div class="conf-bar-fill" style="width:{pct}%;background:{color}"></div>
      </div>
      <span style="font-size:12px;font-weight:600;color:{color};
                   font-family:'IBM Plex Mono',monospace;min-width:36px">
        {pct}%
      </span>
    </div>
    """, unsafe_allow_html=True)


def _render_booking_summary(state: BookingState) -> None:
    urg_class = {
        "routine":   "urg-routine",
        "urgent":    "urg-urgent",
        "emergency": "urg-emergency",
    }.get(state.urgency, "urg-routine")

    rows = [
        ("Patient",    state.name       or "—"),
        ("Department", state.department or "—"),
        ("Date",       state.date       or "—"),
        ("Time",       state.time       or "TBD"),
        ("Doctor",     state.doctor     or "TBD"),
        ("Notes",      state.notes      or "—"),
    ]
    rows_html = "".join(
        f'<div class="booking-row">'
        f'<span class="booking-key">{k}</span>'
        f'<span class="booking-val">{v}</span>'
        f'</div>'
        for k, v in rows
    )
    urgency_row = (
        f'<div class="booking-row">'
        f'<span class="booking-key">Priority</span>'
        f'<span class="urgency-badge {urg_class}">{state.urgency}</span>'
        f'</div>'
    )
    st.markdown(f"""
    <div class="booking-card">
      <div class="booking-title">Booking Summary</div>
      {rows_html}{urgency_row}
    </div>
    """, unsafe_allow_html=True)


# ── Slot picker ────────────────────────────────────────────────────────────────

def _render_slot_picker(slots: list[Slot], state: BookingState) -> None:
    st.markdown(_SLOT_CSS, unsafe_allow_html=True)

    dept = state.department or "your department"
    dstr = state.date or ""
    try:
        dstr_pretty = datetime.strptime(dstr, "%Y-%m-%d").strftime("%A, %B %-d")
    except Exception:
        dstr_pretty = dstr

    st.markdown(
        f'<div class="msg-label">MediReserve AI</div>'
        f'<div class="msg-ai" style="margin-bottom:10px">'
        f'I found available slots in <strong>{dept}</strong> around '
        f'<strong>{dstr_pretty}</strong>. Choose the one that works best for you:</div>',
        unsafe_allow_html=True,
    )

    if not slots:
        st.info("No slots available for that date window. Please try a different date.")
        if st.button("Try a different date", key="slot_try_again"):
            st.session_state[SK.BOOKING].date   = None
            st.session_state[SK.STAGE]          = "chatting"
            st.session_state[SK.PENDING_SLOTS]  = []
            push_message("assistant", "What date would work better for you?")
            bump_input_key()
            st.rerun()
        return

    # Render info cards (HTML only — purely visual)
    cards_html = '<div class="slot-card-wrap">'
    for slot in slots:
        try:
            date_pretty = slot.date.strftime("%a, %b %-d")
        except Exception:
            date_pretty = str(slot.date)
        badge_class = (
            "sbadge-emergency" if slot.slot_type == "emergency" else
            "sbadge-priority"  if slot.slot_type == "priority"  else
            "sbadge-regular"
        )
        badge_label = (
            "Emergency" if slot.slot_type == "emergency" else
            "Priority"  if slot.slot_type == "priority"  else
            "Available"
        )
        card_class = f"slot-card-html slot-{slot.slot_type}"
        cards_html += (
            f'<div class="{card_class}">'
            f'<div class="slot-time">{slot.start_str}</div>'
            f'<div class="slot-date2">{date_pretty}</div>'
            f'<div class="slot-doc2">{slot.doctor_name}</div>'
            f'<div class="slot-dept2">{slot.department}</div>'
            f'<span class="slot-badge2 {badge_class}">{badge_label}</span>'
            f'</div>'
        )
    cards_html += '</div>'
    st.markdown(cards_html, unsafe_allow_html=True)

    # Actual booking buttons below the cards
    btn_cols = st.columns(len(slots), gap="small")
    for i, (col, slot) in enumerate(zip(btn_cols, slots)):
        with col:
            if st.button(
                f"Book {slot.start_str}",
                key=f"slot_btn_{i}_{slot.slot_id}",
                use_container_width=True,
                type="primary",
            ):
                _pick_slot(slot)

    st.markdown("<br>", unsafe_allow_html=True)
    if st.button("Change date", key="slot_change_date"):
        st.session_state[SK.BOOKING].date   = None
        st.session_state[SK.BOOKING].time   = None
        st.session_state[SK.STAGE]          = "chatting"
        st.session_state[SK.PENDING_SLOTS]  = []
        push_message("assistant", "Sure — what date works better for you?")
        bump_input_key()
        st.rerun()


def _pick_slot(slot: Slot) -> None:
    reserve_slot(slot.slot_id)
    booking: BookingState = st.session_state[SK.BOOKING]
    booking.time    = slot.start_str
    booking.doctor  = slot.doctor_name
    booking.slot_id = slot.slot_id
    booking.date    = slot.date.isoformat()
    st.session_state[SK.BOOKING]       = booking
    st.session_state[SK.STAGE]         = "awaiting_confirm"
    st.session_state[SK.PENDING_SLOTS] = []
    try:
        date_pretty = slot.date.strftime("%A, %B %-d")
    except Exception:
        date_pretty = str(slot.date)
    push_message(
        "assistant",
        f"I've held **{slot.start_str}** on **{date_pretty}** "
        f"with **{slot.doctor_name}**. "
        "Here's your full summary — say **confirm** to book or tell me what to change."
    )
    st.rerun()


# ── Streaming greeting helper ──────────────────────────────────────────────────

def _stream_greeting():
    try:
        client = _get_client()
        with client.messages.stream(
            model="claude-haiku-4-5-20251001",
            max_tokens=80,
            system=_GREETING_SYSTEM,
            messages=[{"role": "user", "content": "greet"}],
        ) as stream:
            yield from stream.text_stream
    except Exception:
        yield (
            "Hello! I'm MediReserve Pro. "
            "Tell me about the appointment you need and I'll take care of the rest."
        )


# ── Chat processing ────────────────────────────────────────────────────────────

def _process_chatting(user_input: str) -> None:
    push_message("user", user_input)
    state: BookingState = st.session_state[SK.BOOKING]

    # Stream reply live
    st.markdown('<div class="msg-label">MediReserve AI</div>', unsafe_allow_html=True)
    placeholder = st.empty()
    accumulated = ""
    for token in stream_clarification(
        conversation=st.session_state[SK.MESSAGES],
        current_state=state,
    ):
        accumulated += token
        placeholder.markdown(
            f'<div class="msg-ai">{accumulated}▍</div>',
            unsafe_allow_html=True,
        )
    placeholder.markdown(
        f'<div class="msg-ai">{accumulated}</div>',
        unsafe_allow_html=True,
    )
    push_message("assistant", accumulated)

    # Silent extraction after streaming
    updated = extract_fields_silent(
        conversation=st.session_state[SK.MESSAGES],
        current_state=state,
    )
    st.session_state[SK.BOOKING]      = updated
    st.session_state[SK.LAST_EXTRACT] = updated

    # Routing: slot picker or confirm
    if updated.needs_slot():
        try:
            target = datetime.strptime(updated.date, "%Y-%m-%d").date()
        except Exception:
            target = date.today()
        slots = get_slots(
            department       = updated.department,
            target_date      = target,
            urgency          = updated.urgency,
            preferred_doctor = updated.doctor,
            count            = 3,
        )
        st.session_state[SK.PENDING_SLOTS] = slots
        st.session_state[SK.STAGE]         = "slot_picking"
    elif updated.is_complete() and updated.time:
        st.session_state[SK.STAGE] = "awaiting_confirm"


def _process_confirm(user_input: str) -> None:
    push_message("user", user_input)
    state: BookingState = st.session_state[SK.BOOKING]

    with st.spinner("Processing…"):
        action, reply_msg, amendment = handle_confirmation(user_input, state)

    if action == "confirm":
        source = "Prescription Scan" if st.session_state.get("scan_result") else "AI Chat"
        sn = save_booking(state, source=source)
        st.session_state.pop("scan_result", None)
        st.session_state.pop("scan_edits",  None)
        push_message(
            "assistant",
            f"{reply_msg} Booking **#{sn}** confirmed — "
            f"**{state.time}** on **{state.date}** "
            f"with **{state.doctor or 'your doctor'}**. "
            "Is there anything else you need?"
        )
        reset_booking()

    elif action == "amend" and amendment:
        updated = apply_amendment(state, amendment)
        if amendment.get("field") == "date" and updated.date:
            updated.time    = None
            updated.slot_id = None
            st.session_state[SK.BOOKING] = updated
            try:
                target = datetime.strptime(updated.date, "%Y-%m-%d").date()
            except Exception:
                target = date.today()
            slots = get_slots(
                department       = updated.department,
                target_date      = target,
                urgency          = updated.urgency,
                preferred_doctor = updated.doctor,
                count            = 3,
            )
            st.session_state[SK.PENDING_SLOTS] = slots
            st.session_state[SK.STAGE]         = "slot_picking"
            push_message("assistant", f"{reply_msg} Here are slots for the new date:")
        else:
            st.session_state[SK.BOOKING] = updated
            if updated.is_complete() and updated.time:
                push_message("assistant",
                    f"{reply_msg} Here's the updated summary — say **confirm** when ready.")
                st.session_state[SK.STAGE] = "awaiting_confirm"
            else:
                push_message("assistant", reply_msg)
                st.session_state[SK.STAGE] = "chatting"
    else:
        push_message("assistant",
            reply_msg or "No problem! Let me know if you'd like to start a new booking.")
        reset_booking()


# ── Main ──────────────────────────────────────────────────────────────────────

def render_chat_page() -> None:
    init_session()

    col_chat, col_panel = st.columns([2, 1], gap="large")

    with col_chat:
        # Streaming greeting on first load
        if not st.session_state[SK.GREETING_DONE]:
            st.markdown('<div class="msg-label">MediReserve AI</div>', unsafe_allow_html=True)
            ph = st.empty()
            greeting = ""
            for token in _stream_greeting():
                greeting += token
                ph.markdown(f'<div class="msg-ai">{greeting}▍</div>', unsafe_allow_html=True)
            ph.markdown(f'<div class="msg-ai">{greeting}</div>', unsafe_allow_html=True)
            push_message("assistant", greeting)
            st.session_state[SK.GREETING_DONE] = True

        # Message history
        for msg in st.session_state[SK.MESSAGES]:
            _render_message(msg["role"], msg["content"])

        # Stage UI
        stage = st.session_state[SK.STAGE]
        if stage == "slot_picking":
            _render_slot_picker(
                st.session_state.get(SK.PENDING_SLOTS, []),
                st.session_state[SK.BOOKING],
            )
        elif stage == "awaiting_confirm":
            _render_booking_summary(st.session_state[SK.BOOKING])

        # Input (hidden during slot picking — user must click a slot button)
        if stage != "slot_picking":
            placeholder = (
                "Say 'confirm' to book, or describe what to change…"
                if stage == "awaiting_confirm"
                else "Describe the appointment you need…"
            )
            user_input = st.chat_input(
                placeholder,
                key=f"chat_input_{st.session_state[SK.INPUT_KEY]}",
            )
            if user_input and user_input.strip():
                bump_input_key()
                if stage == "chatting":
                    _process_chatting(user_input.strip())
                elif stage == "awaiting_confirm":
                    _process_confirm(user_input.strip())
                st.rerun()

    # ── Right panel ────────────────────────────────────────────────────────────
    with col_panel:
        st.markdown(
            '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;'
            'letter-spacing:2px;text-transform:uppercase;color:#888;margin-bottom:10px">'
            'Live extraction</p>',
            unsafe_allow_html=True,
        )
        state: BookingState = st.session_state[SK.BOOKING]
        _render_field_strip(state)
        _render_confidence_bar(state.confidence)

        # Stage pill
        stage = st.session_state[SK.STAGE]
        stage_info = {
            "chatting":         ("#e8f2fd", "#185fa5", "Collecting info"),
            "slot_picking":     ("#fff4e5", "#92400e", "Pick a slot"),
            "awaiting_confirm": ("#f0fdf4", "#166534", "Ready to confirm"),
        }
        bg, fg, label = stage_info.get(stage, ("#f1efef", "#555", stage))
        st.markdown(
            f'<div style="background:{bg};color:{fg};font-family:\'IBM Plex Mono\',monospace;'
            f'font-size:10px;font-weight:600;letter-spacing:1px;padding:5px 10px;'
            f'border-radius:100px;text-align:center;margin-bottom:12px">'
            f'{label.upper()}</div>',
            unsafe_allow_html=True,
        )

        with st.expander("Manual override", expanded=False):
            st.caption("Directly correct any misheard field")
            override_field = st.selectbox(
                "Field",
                ["name", "department", "date", "time", "urgency", "doctor", "notes"],
                label_visibility="collapsed",
            )
            if override_field == "department":
                override_val = st.selectbox("Value", DEPARTMENTS,
                                            label_visibility="collapsed")
            elif override_field == "urgency":
                override_val = st.selectbox("Value", ["routine", "urgent", "emergency"],
                                            label_visibility="collapsed")
            else:
                override_val = st.text_input("Value", label_visibility="collapsed",
                                             placeholder=f"Enter {override_field}")
            if st.button("Apply override", use_container_width=True):
                setattr(st.session_state[SK.BOOKING], override_field, override_val)
                b = st.session_state[SK.BOOKING]
                if b.needs_slot():
                    try:
                        target = datetime.strptime(b.date, "%Y-%m-%d").date()
                    except Exception:
                        target = date.today()
                    slots = get_slots(b.department, target, b.urgency, count=3)
                    st.session_state[SK.PENDING_SLOTS] = slots
                    st.session_state[SK.STAGE]         = "slot_picking"
                elif b.is_complete() and b.time:
                    st.session_state[SK.STAGE] = "awaiting_confirm"
                st.rerun()

        st.markdown("---")
        st.markdown(
            '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;'
            'letter-spacing:2px;text-transform:uppercase;color:#888;margin-bottom:8px">'
            'Session</p>',
            unsafe_allow_html=True,
        )
        st.metric("Bookings saved", len(st.session_state[SK.RECORDS]))
        st.metric("Messages",       len(st.session_state[SK.MESSAGES]))

        if st.button("New conversation", use_container_width=True):
            reset_booking()
            st.session_state[SK.MESSAGES]      = []
            st.session_state[SK.GREETING_DONE] = False
            bump_input_key()
            st.rerun()
