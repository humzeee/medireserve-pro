"""
session.py — MediReserve Pro
Centralised Streamlit session state management.
All st.session_state keys are defined and initialised here.
Import and call init_session() at the top of every page.
"""

import streamlit as st
from ai_engine import BookingState


# ── Key registry ───────────────────────────────────────────────────────────────
# Using a class as a typed namespace avoids string typos across files.

class SK:
    """Session key constants."""
    PAGE           = "page"
    MESSAGES       = "messages"        # list[dict]  — full conversation
    BOOKING        = "booking"         # BookingState
    STAGE          = "stage"           # "chatting" | "slot_picking" | "awaiting_confirm"
    RECORDS        = "records"         # list[dict]  — saved bookings
    GREETING_DONE  = "greeting_done"   # bool
    INPUT_KEY      = "input_key"       # int — forces chat input to clear
    LAST_EXTRACT   = "last_extract"    # BookingState snapshot after last extraction
    PENDING_SLOTS  = "pending_slots"   # list[Slot]  — offered slots awaiting pick
    STREAM_BUFFER  = "stream_buffer"   # str — accumulated streamed text
    # Auth (managed by auth.py — listed here for reference only)
    # _auth_user    → User object
    # _auth_checked → bool


def init_session() -> None:
    defaults: dict = {
        SK.PAGE:          "chat",
        SK.MESSAGES:      [],
        SK.BOOKING:       BookingState(),
        SK.STAGE:         "chatting",
        SK.RECORDS:       [],
        SK.GREETING_DONE: False,
        SK.INPUT_KEY:     0,
        SK.LAST_EXTRACT:  None,
        SK.PENDING_SLOTS: [],
        SK.STREAM_BUFFER: "",
    }
    for key, default in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = default


# ── Helpers ────────────────────────────────────────────────────────────────────

def push_message(role: str, content: str) -> None:
    """Append a message to the conversation history."""
    st.session_state[SK.MESSAGES].append({"role": role, "content": content})


def reset_booking() -> None:
    """Clear the current booking attempt and return to chat stage."""
    st.session_state[SK.BOOKING]       = BookingState()
    st.session_state[SK.STAGE]         = "chatting"
    st.session_state[SK.LAST_EXTRACT]  = None
    st.session_state[SK.PENDING_SLOTS] = []
    st.session_state[SK.STREAM_BUFFER] = ""


def save_booking(booking: BookingState, source: str = "AI Chat") -> int:
    """
    Persist a confirmed booking.
    1. Appends to the session records list (always — instant UI update).
    2. Persists to Supabase if connected (cloud variant).
    3. Upserts the patient into patient_db (local timeline).
    4. Tags the record with the logged-in user.
    Returns the assigned S.No.
    """
    from auth import current_user as _current_user
    user      = _current_user()
    booked_by = user.full_name if user else "System"

    records = st.session_state[SK.RECORDS]
    sn = len(records) + 1
    booking.sn        = sn
    booking.confirmed = True
    record_dict = {
        "S.No":       sn,
        "Name":       booking.name,
        "Department": booking.department,
        "Date":       booking.date,
        "Time":       booking.time or "TBD",
        "Doctor":     booking.doctor or "TBD",
        "Urgency":    booking.urgency.title(),
        "Notes":      booking.notes or "—",
        "Source":     source,
        "Booked By":  booked_by,
    }

    # ── 1. Session list (always) ───────────────────────────────────────────────
    records.append(record_dict)
    st.session_state[SK.RECORDS] = records

    # ── 2. Supabase (cloud variant, non-blocking) ──────────────────────────────
    try:
        from supabase_db import save_booking_db, upsert_patient_db, is_connected
        if is_connected():
            record_dict = save_booking_db(record_dict)
            upsert_patient_db(booking.name or "", record_dict)
    except Exception:
        pass

    # ── 3. Local patient timeline ─────────────────────────────────────────────
    try:
        from patient_db import upsert_from_booking
        upsert_from_booking(record_dict)
        for key in list(st.session_state.keys()):
            if key.startswith("brief_done_") or key.startswith("brief_text_"):
                del st.session_state[key]
    except Exception:
        pass

    # ── 4. Auto-queue WhatsApp confirmation + reminders ──────────────────────
    try:
        from whatsapp_engine import schedule_confirmation, schedule_reminders
        schedule_confirmation(record_dict)
        schedule_reminders(record_dict)
    except Exception:
        pass

    return sn


def bump_input_key() -> None:
    """Increment input key to force the chat input widget to clear."""
    st.session_state[SK.INPUT_KEY] = st.session_state.get(SK.INPUT_KEY, 0) + 1
