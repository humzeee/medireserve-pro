"""
timeline_ai.py — MediReserve Pro
AI-powered patient summary generator.

Streams a 3-sentence clinical narrative from a PatientRecord so
reception staff see the patient's story before they speak.

Uses claude-haiku for speed (summary is shown while patient walks in).
"""

from __future__ import annotations

from typing import Generator

from ai_engine import _get_client
from patient_db import PatientRecord


_SUMMARY_SYSTEM = """You are a triage assistant in a hospital reception.
Given a patient's medical history, write a concise clinical briefing for
the receptionist — what they need to know before the patient reaches the desk.

Format: 3 sentences max.
  1. Who the patient is and their key chronic conditions.
  2. Most recent visit and why.
  3. One important thing reception should watch for (allergy, urgency pattern, etc.).

Tone: clinical, neutral, factual. No diagnoses — just observations.
Do NOT invent anything not in the data. If there is no notable history, say so briefly."""


def _build_history_text(record: PatientRecord) -> str:
    """Serialise a PatientRecord into a compact text block for the AI."""
    lines = [
        f"Patient: {record.name}",
        f"Age: {record.age or 'unknown'}",
        f"Blood group: {record.blood_group or 'unknown'}",
        f"Allergies: {', '.join(record.allergies) if record.allergies else 'none documented'}",
        f"Chronic conditions: {', '.join(record.conditions) if record.conditions else 'none documented'}",
        f"Total past visits: {record.total_visits}",
        f"Departments visited: {', '.join(record.all_departments)}",
        f"Diagnoses on record: {', '.join(record.all_diagnoses) if record.all_diagnoses else 'none'}",
        f"Medications mentioned: {', '.join(record.all_medicines) if record.all_medicines else 'none'}",
    ]
    if record.last_visit:
        lv = record.last_visit
        lines.append(
            f"Last visit: {lv.display_date} — {lv.department} with {lv.doctor} "
            f"({lv.urgency} — {lv.notes[:80]})"
        )
    if record.next_appointment:
        na = record.next_appointment
        lines.append(f"Upcoming: {na.display_date} — {na.department} with {na.doctor}")

    # Last 3 appointments for context
    past = sorted(
        [a for a in record.appointments if a.is_past],
        key=lambda a: a.date, reverse=True
    )[:3]
    for a in past:
        med_str = f"; Rx: {', '.join(a.medicines)}" if a.medicines else ""
        diag_str = f"; Dx: {', '.join(a.diagnoses)}" if a.diagnoses else ""
        lines.append(f"  Visit {a.display_date}: {a.department} / {a.urgency}{diag_str}{med_str}")

    return "\n".join(lines)


def stream_patient_summary(record: PatientRecord) -> Generator[str, None, None]:
    """
    Streams the AI clinical briefing token by token.
    Use with st.write_stream() or a manual accumulator.
    Falls back to a static summary if the API is unavailable.
    """
    try:
        client = _get_client()
        history = _build_history_text(record)

        with client.messages.stream(
            model="claude-haiku-4-5-20251001",
            max_tokens=180,
            system=_SUMMARY_SYSTEM,
            messages=[{
                "role":    "user",
                "content": f"Generate a reception briefing for:\n\n{history}",
            }],
        ) as stream:
            yield from stream.text_stream

    except Exception:
        # Graceful static fallback
        cond = ", ".join(record.conditions) if record.conditions else "no chronic conditions"
        last = record.last_visit
        last_str = (
            f"Last seen {last.display_date} in {last.department}."
            if last else "No prior visits on record."
        )
        allergy_str = (
            f"Note allergy to: {', '.join(record.allergies)}."
            if record.allergies else ""
        )
        yield f"{record.name}, {record.age or '?'} yrs, {cond}. {last_str} {allergy_str}".strip()
