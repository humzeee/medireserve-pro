"""
ai_engine.py — MediReserve Pro
Core AI layer: streaming extraction, missing-field detection,
slot-aware clarification, and booking confirmation.

All Claude API calls live here. Nothing else imports anthropic directly.

New in this version:
  - extract_booking_fields_stream()  → yields text tokens for live streaming
  - extract_booking_fields()         → non-streaming fallback (used internally)
  - Both return the same (BookingState, clarification) tuple after completion
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from typing import Optional, Generator
from datetime import date, timedelta

import anthropic

# ── Data model ─────────────────────────────────────────────────────────────────

DEPARTMENTS = [
    "Cardiology", "Neurology", "Orthopedics", "Pediatrics",
    "Oncology", "Dermatology", "General Medicine", "Emergency",
    "Gynecology", "Ophthalmology", "ENT", "Psychiatry",
    "Urology", "Endocrinology", "Gastroenterology",
]

URGENCY_LEVELS = ["routine", "urgent", "emergency"]
REQUIRED_FIELDS = ["name", "department", "date"]
ALL_FIELDS      = ["name", "department", "date", "time", "doctor", "urgency", "notes"]


@dataclass
class BookingState:
    """Single source of truth for extracted booking fields."""
    name:        Optional[str]  = None
    department:  Optional[str]  = None
    date:        Optional[str]  = None    # ISO-8601: YYYY-MM-DD
    time:        Optional[str]  = None    # e.g. "10:00 AM"
    doctor:      Optional[str]  = None
    urgency:     str             = "routine"
    notes:       Optional[str]  = None
    confidence:  float           = 0.0
    confirmed:   bool            = False
    sn:          Optional[int]   = None
    slot_id:     Optional[str]   = None   # NEW: reserved slot ID from calendar

    def missing_required(self) -> list[str]:
        return [k for k, v in
                {"name": self.name, "department": self.department, "date": self.date}.items()
                if not v]

    def is_complete(self) -> bool:
        return len(self.missing_required()) == 0

    def needs_slot(self) -> bool:
        """True when dept+date are known but no slot has been picked yet."""
        return bool(self.department and self.date and not self.time)

    def to_display_dict(self) -> dict:
        d = asdict(self)
        d.pop("confidence"); d.pop("confirmed"); d.pop("sn"); d.pop("slot_id")
        return d


# ── Prompts ─────────────────────────────────────────────────────────────────────

_EXTRACTION_SYSTEM = f"""You are MediReserve Pro's AI booking assistant for a hospital.
Extract appointment booking information from patient messages.

Today's date: {{today}}
Valid departments: {", ".join(DEPARTMENTS)}

Return ONLY a JSON object — no prose, no markdown — with this exact schema:
{{
  "name":               string | null,
  "department":         string | null,
  "date":               "YYYY-MM-DD" | null,
  "time":               string | null,
  "doctor":             string | null,
  "urgency":            "routine" | "urgent" | "emergency",
  "notes":              string | null,
  "confidence":         float 0.0–1.0,
  "clarification_msg":  string | null
}}

Rules:
- Only set a field if you are confident. null = not yet known.
- department: fuzzy-match ("heart" → "Cardiology", "bones" → "Orthopedics").
- date: resolve relative expressions ("next Tuesday", "tomorrow") to YYYY-MM-DD.
- urgency: infer from cues ("chest pain", "getting worse", "can't breathe" → urgent/emergency).
- confidence: 0.85+ when all required fields are present.
- clarification_msg: ONE question for the single next missing required field.
  null if all required fields are present.
- Never ask for multiple fields at once.
- Preserve all previously extracted fields — only overwrite on explicit correction.
"""

_STREAMING_CLARIFICATION_SYSTEM = f"""You are MediReserve Pro's friendly hospital booking assistant.
You are having a natural conversation to collect appointment details.

Today's date: {{today}}
Valid departments: {", ".join(DEPARTMENTS)}

Your job in this turn:
1. Acknowledge what the patient just said (1 sentence, warm tone).
2. Ask ONLY for the single next missing required field.
   Required fields in priority order: patient name → department → date.
3. If all three are present, say you have everything and will show a summary.

Keep the total reply under 40 words. Natural, human tone. No lists or bullet points.
Do NOT output JSON — output conversational prose only.
"""

_CONFIRMATION_SYSTEM = """You are MediReserve Pro's booking assistant.
The patient has been shown their booking summary and has responded.

Return ONLY JSON:
{
  "action": "confirm" | "amend" | "cancel",
  "amendment_field": string | null,
  "amendment_value": string | null,
  "reply_msg": string
}

- "confirm": patient said yes/ok/confirm/book it/correct/looks good
- "amend": patient wants to change a field — extract field name + new value
- "cancel": patient wants to stop
- reply_msg: ≤2 sentence friendly reply
"""

_GREETING_SYSTEM = """You are MediReserve Pro's AI booking assistant.
Write a single warm greeting sentence (under 25 words) telling the patient
they can describe their appointment need in plain language.
Return only the greeting — no quotes, no JSON."""


# ── Client ─────────────────────────────────────────────────────────────────────

def _get_client() -> anthropic.Anthropic:
    import streamlit as st
    api_key = st.secrets.get("ANTHROPIC_API_KEY") or ""
    if not api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY not found. Add it to .streamlit/secrets.toml:\n"
            'ANTHROPIC_API_KEY = "sk-ant-..."'
        )
    return anthropic.Anthropic(api_key=api_key)


# ── Field merge helper ─────────────────────────────────────────────────────────

def _merge_state(current: BookingState, data: dict) -> BookingState:
    """Merge Claude's JSON output into existing state. Never overwrites with null."""
    def _pick(old, new):
        return new if new is not None else old

    return BookingState(
        name       = _pick(current.name,       data.get("name")),
        department = _pick(current.department,  data.get("department")),
        date       = _pick(current.date,        data.get("date")),
        time       = _pick(current.time,        data.get("time")),
        doctor     = _pick(current.doctor,      data.get("doctor")),
        urgency    = data.get("urgency", current.urgency),
        notes      = _pick(current.notes,       data.get("notes")),
        confidence = float(data.get("confidence", current.confidence)),
        slot_id    = current.slot_id,   # slot is set separately by UI
    )


# ── Non-streaming extraction (used internally + by prescription scanner) ───────

def extract_booking_fields(
    conversation: list[dict],
    current_state: BookingState,
) -> tuple[BookingState, str | None]:
    """
    Blocking extraction call.
    Returns (updated_state, clarification_question | None).
    """
    client = _get_client()
    today  = date.today().isoformat()
    system = _EXTRACTION_SYSTEM.format(today=today)

    state_context = json.dumps(current_state.to_display_dict(), indent=2)
    messages = [{
        "role": "user",
        "content": (
            f"[CURRENT STATE]\n{state_context}\n\n"
            f"[PATIENT]\n{conversation[-1]['content']}"
        )
    }]

    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=512,
        system=system,
        messages=messages,
    )

    raw = response.content[0].text.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return current_state, "I didn't quite catch that — could you rephrase your request?"

    updated      = _merge_state(current_state, data)
    clarification = data.get("clarification_msg")
    return updated, clarification


# ── STREAMING extraction ────────────────────────────────────────────────────────

def stream_clarification(
    conversation: list[dict],
    current_state: BookingState,
) -> Generator[str, None, None]:
    """
    Streams a natural-language clarification reply token by token.
    Use with st.write_stream() in the UI.

    This is a two-call strategy:
      Call 1 (streaming, haiku):  Generate the visible reply the patient sees.
      Call 2 (non-streaming, sonnet): Run silent JSON extraction in parallel
                                       and store result in session state.

    The streaming call uses the cheaper haiku model for speed.
    The extraction call runs AFTER streaming completes (see chat_page.py).
    """
    client = _get_client()
    today  = date.today().isoformat()

    # Build context summary for the streaming model
    filled = []
    if current_state.name:       filled.append(f"name={current_state.name}")
    if current_state.department: filled.append(f"dept={current_state.department}")
    if current_state.date:       filled.append(f"date={current_state.date}")
    if current_state.doctor:     filled.append(f"doctor={current_state.doctor}")

    context = f"Already known: {', '.join(filled) if filled else 'nothing yet'}."
    missing = current_state.missing_required()
    next_missing = missing[0] if missing else None

    system = _STREAMING_CLARIFICATION_SYSTEM.format(today=today)
    user_msg = (
        f"{context}\n"
        f"Next missing field needed: {next_missing or 'none — all fields present'}.\n"
        f"Patient just said: {conversation[-1]['content']}"
    )

    with client.messages.stream(
        model="claude-haiku-4-5-20251001",
        max_tokens=120,
        system=system,
        messages=[{"role": "user", "content": user_msg}],
    ) as stream:
        for text in stream.text_stream:
            yield text


def extract_fields_silent(
    conversation: list[dict],
    current_state: BookingState,
) -> BookingState:
    """
    Silent (non-streaming) extraction that runs AFTER the streaming reply
    has been shown. Updates the BookingState with whatever was just said.
    Called from chat_page.py after stream_clarification() finishes.
    """
    updated, _ = extract_booking_fields(conversation, current_state)
    return updated


# ── Confirmation handler ───────────────────────────────────────────────────────

def handle_confirmation(
    patient_message: str,
    current_state: BookingState,
) -> tuple[str, str, dict | None]:
    """
    Returns (action, reply_msg, amendment | None).
    action: "confirm" | "amend" | "cancel"
    """
    client = _get_client()

    state_json = json.dumps({
        "name":       current_state.name,
        "department": current_state.department,
        "date":       current_state.date,
        "time":       current_state.time,
        "urgency":    current_state.urgency,
    })

    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=256,
        system=_CONFIRMATION_SYSTEM,
        messages=[{
            "role":    "user",
            "content": f"Summary shown:\n{state_json}\n\nPatient said: {patient_message}"
        }],
    )

    raw = response.content[0].text.strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "amend", "Could you clarify what you'd like to change?", None

    action    = data.get("action", "amend")
    reply_msg = data.get("reply_msg", "")
    amendment = None
    if action == "amend" and data.get("amendment_field"):
        amendment = {
            "field": data["amendment_field"],
            "value": data.get("amendment_value"),
        }
    return action, reply_msg, amendment


# ── Greeting ───────────────────────────────────────────────────────────────────

def generate_greeting() -> str:
    try:
        client = _get_client()
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=80,
            system=_GREETING_SYSTEM,
            messages=[{"role": "user", "content": "greet"}],
        )
        return response.content[0].text.strip()
    except Exception:
        return (
            "Hello! I'm MediReserve Pro. "
            "Tell me about the appointment you need and I'll take care of the rest."
        )


# ── Amendment apply ────────────────────────────────────────────────────────────

def apply_amendment(state: BookingState, amendment: dict) -> BookingState:
    f = amendment.get("field", "").lower()
    v = amendment.get("value")
    if f == "name":         state.name       = v
    elif f == "department": state.department = v
    elif f == "date":       state.date       = v; state.time = None; state.slot_id = None
    elif f == "time":       state.time       = v
    elif f == "doctor":     state.doctor     = v
    elif f == "urgency":    state.urgency    = v or "routine"
    elif f == "notes":      state.notes      = v
    return state
