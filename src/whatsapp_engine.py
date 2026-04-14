"""
whatsapp_engine.py — MediReserve Pro
Automated Patient Communication Engine.

Sends WhatsApp / SMS reminders, confirmation messages, and
follow-up nudges via Twilio. Handles:
  - 48h reminder
  - 2h reminder
  - Post-appointment follow-up (24h after)
  - No-show re-booking offer
  - Urgency escalation alert (for emergency bookings)
  - Smart personalisation using patient history

Twilio credentials in secrets.toml:
  TWILIO_ACCOUNT_SID = "ACxxxx"
  TWILIO_AUTH_TOKEN  = "xxxx"
  TWILIO_WHATSAPP_FROM = "whatsapp:+14155238886"   (Twilio sandbox)
  TWILIO_SMS_FROM      = "+1415xxxxxxx"

In production: replace send_* with real Twilio calls.
The mock mode (no credentials) logs messages to the audit trail
so you can test the scheduling logic without a Twilio account.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional
import streamlit as st


# ── Message templates ──────────────────────────────────────────────────────────

_TEMPLATES = {
    "confirmation": (
        "Hello {name}! 🏥 Your appointment at MediReserve has been confirmed.\n\n"
        "📅 Date: {date}\n"
        "🕐 Time: {time}\n"
        "🏥 Department: {dept}\n"
        "👨‍⚕️ Doctor: {doctor}\n\n"
        "Reply CONFIRM to confirm or CANCEL to cancel.\n"
        "MediReserve Pro"
    ),
    "reminder_48h": (
        "Reminder ⏰ — {name}, your appointment is in 2 days.\n\n"
        "📅 {date} at {time} | {dept}\n"
        "👨‍⚕️ {doctor}\n\n"
        "Reply CONFIRM to keep it or RESCHEDULE to change it.\n"
        "MediReserve Pro"
    ),
    "reminder_2h": (
        "Your appointment is in 2 hours! 🏥\n\n"
        "{name} → {dept}, {time}\n"
        "Please arrive 10 minutes early.\n\n"
        "Questions? Reply to this message.\n"
        "MediReserve Pro"
    ),
    "followup": (
        "Hello {name}, we hope your {dept} appointment went well! 😊\n\n"
        "If you need a follow-up or have questions, reply here or "
        "book your next appointment at medireserve.pk\n\n"
        "MediReserve Pro"
    ),
    "no_show_offer": (
        "We missed you {name}! 😔\n\n"
        "Your {date} appointment at {dept} was not attended.\n"
        "We'd like to help — reply REBOOK and we'll find the next available slot.\n\n"
        "MediReserve Pro"
    ),
    "emergency_alert": (
        "⚠️ URGENT — {name}, your {dept} booking has been marked EMERGENCY priority.\n\n"
        "Please arrive immediately or call our emergency line: {emergency_number}\n\n"
        "MediReserve Pro"
    ),
}

_EMERGENCY_NUMBER = "+92-42-111-000-111"  # replace with real hospital number


# ── Message data model ─────────────────────────────────────────────────────────

@dataclass
class Message:
    message_id:   str
    recipient:    str           # phone number or "NO_PHONE"
    channel:      str           # whatsapp | sms | mock
    template:     str
    body:         str
    booking_sn:   Optional[int]
    scheduled_at: str           # ISO datetime
    sent_at:      Optional[str] = None
    status:       str           = "queued"  # queued|sent|delivered|failed
    error:        Optional[str] = None

    @property
    def is_sent(self) -> bool:
        return self.status in ("sent", "delivered")


# ── In-memory message queue (swap for Redis/Supabase in production) ────────────

_QUEUE:    list[Message] = []
_MSG_LOG:  list[Message] = []
_MSG_CTR:  int = 0


def _next_id() -> str:
    global _MSG_CTR
    _MSG_CTR += 1
    return f"MSG-{_MSG_CTR:04d}"


# ── Twilio client ──────────────────────────────────────────────────────────────

def _get_twilio():
    """Returns (client, whatsapp_from, sms_from) or (None, None, None)."""
    try:
        from twilio.rest import Client  # type: ignore
        sid   = st.secrets.get("TWILIO_ACCOUNT_SID",    "")
        token = st.secrets.get("TWILIO_AUTH_TOKEN",     "")
        wfrom = st.secrets.get("TWILIO_WHATSAPP_FROM",  "")
        sfrom = st.secrets.get("TWILIO_SMS_FROM",       "")
        if sid and token:
            return Client(sid, token), wfrom, sfrom
    except ImportError:
        pass
    return None, None, None


def _send_real(msg: Message) -> bool:
    """Attempt to send via Twilio. Returns True on success."""
    client, wfrom, sfrom = _get_twilio()
    if not client:
        return False
    try:
        if msg.channel == "whatsapp" and wfrom:
            client.messages.create(
                from_=wfrom,
                to=f"whatsapp:{msg.recipient}",
                body=msg.body,
            )
        else:
            client.messages.create(
                from_=sfrom,
                to=msg.recipient,
                body=msg.body,
            )
        return True
    except Exception as exc:
        msg.error = str(exc)
        return False


# ── Public API ─────────────────────────────────────────────────────────────────

def schedule_confirmation(booking: dict, phone: Optional[str] = None) -> Message:
    """Queue a booking confirmation message immediately."""
    return _enqueue(booking, "confirmation", delay_hours=0, phone=phone)


def schedule_reminders(booking: dict, phone: Optional[str] = None) -> list[Message]:
    """Queue 48h and 2h reminders for an upcoming booking."""
    msgs = []
    try:
        appt = datetime.strptime(
            f"{booking.get('Date', '')} {_parse_time(booking.get('Time', '09:00 AM'))}",
            "%Y-%m-%d %H:%M"
        )
        now = datetime.now()

        # 48h reminder
        t48 = appt - timedelta(hours=48)
        if t48 > now:
            msgs.append(_enqueue(booking, "reminder_48h", scheduled_dt=t48, phone=phone))

        # 2h reminder
        t2 = appt - timedelta(hours=2)
        if t2 > now:
            msgs.append(_enqueue(booking, "reminder_2h", scheduled_dt=t2, phone=phone))

    except Exception:
        pass
    return msgs


def schedule_followup(booking: dict, phone: Optional[str] = None) -> Message:
    """Queue a follow-up message 24h after the appointment."""
    try:
        appt = datetime.strptime(booking.get("Date", ""), "%Y-%m-%d")
        followup_dt = appt + timedelta(hours=24)
    except Exception:
        followup_dt = datetime.now() + timedelta(hours=24)
    return _enqueue(booking, "followup", scheduled_dt=followup_dt, phone=phone)


def schedule_no_show(booking: dict, phone: Optional[str] = None) -> Message:
    """Queue a no-show re-booking offer."""
    return _enqueue(booking, "no_show_offer", delay_hours=2, phone=phone)


def send_emergency_alert(booking: dict, phone: Optional[str] = None) -> Message:
    """Send an emergency alert immediately (no scheduling delay)."""
    msg = _enqueue(booking, "emergency_alert", delay_hours=0, phone=phone)
    _dispatch(msg)  # send immediately
    return msg


def process_queue() -> tuple[int, int]:
    """
    Process all due messages in the queue.
    Returns (sent_count, failed_count).
    Call this on a schedule (e.g. every 5 minutes via st_autorefresh).
    """
    now  = datetime.now().isoformat()
    sent = failed = 0
    for msg in list(_QUEUE):
        if msg.scheduled_at <= now and msg.status == "queued":
            _dispatch(msg)
            if msg.is_sent:
                sent += 1
                _QUEUE.remove(msg)
                _MSG_LOG.append(msg)
            else:
                failed += 1
    return sent, failed


def get_queue() -> list[Message]:
    return list(_QUEUE)

def get_log() -> list[Message]:
    return list(reversed(_MSG_LOG))

def get_stats() -> dict:
    all_msgs = _QUEUE + _MSG_LOG
    return {
        "total":    len(all_msgs),
        "queued":   sum(1 for m in all_msgs if m.status == "queued"),
        "sent":     sum(1 for m in all_msgs if m.is_sent),
        "failed":   sum(1 for m in all_msgs if m.status == "failed"),
        "channels": {"whatsapp": sum(1 for m in all_msgs if m.channel=="whatsapp"),
                     "sms":      sum(1 for m in all_msgs if m.channel=="sms"),
                     "mock":     sum(1 for m in all_msgs if m.channel=="mock")},
    }


# ── Internal helpers ───────────────────────────────────────────────────────────

def _enqueue(
    booking:     dict,
    template:    str,
    delay_hours: float = 0,
    scheduled_dt: Optional[datetime] = None,
    phone:       Optional[str] = None,
) -> Message:
    if scheduled_dt is None:
        scheduled_dt = datetime.now() + timedelta(hours=delay_hours)

    recipient = _clean_phone(phone or booking.get("_phone", ""))
    channel   = "whatsapp" if recipient else "mock"
    body      = _render(template, booking)

    msg = Message(
        message_id   = _next_id(),
        recipient    = recipient or "NO_PHONE",
        channel      = channel,
        template     = template,
        body         = body,
        booking_sn   = booking.get("S.No"),
        scheduled_at = scheduled_dt.isoformat(),
    )
    _QUEUE.append(msg)
    return msg


def _dispatch(msg: Message) -> None:
    """Attempt real send; fall back to mock (log only)."""
    if msg.channel == "mock" or msg.recipient == "NO_PHONE":
        msg.status  = "sent"
        msg.sent_at = datetime.now().isoformat()
        return

    ok = _send_real(msg)
    msg.status  = "sent" if ok else "failed"
    msg.sent_at = datetime.now().isoformat() if ok else None


def _render(template: str, booking: dict) -> str:
    tpl = _TEMPLATES.get(template, "Your appointment details have been updated.")
    return tpl.format(
        name      = booking.get("Name", "Patient"),
        date      = booking.get("Date", "—"),
        time      = booking.get("Time", "TBD"),
        dept      = booking.get("Department", "—"),
        doctor    = booking.get("Doctor", "TBD"),
        emergency_number = _EMERGENCY_NUMBER,
    )


def _clean_phone(phone: str) -> str:
    if not phone:
        return ""
    digits = re.sub(r"[^\d+]", "", phone)
    return digits if len(digits) >= 10 else ""


def _parse_time(time_str: str) -> str:
    """Convert '10:00 AM' → '10:00' for datetime parsing."""
    try:
        t = datetime.strptime(time_str.strip(), "%I:%M %p")
        return t.strftime("%H:%M")
    except Exception:
        return "09:00"
