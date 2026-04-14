"""
vision_engine.py — MediReserve Pro
Prescription Vision Scanner: Claude vision API extracts all booking
fields from a photo or uploaded image of a prescription slip.

Entirely self-contained — only ai_engine.py's BookingState is imported.
Nothing else touches the Anthropic SDK for vision calls.
"""

from __future__ import annotations

import base64
import io
import json
import re
from dataclasses import dataclass, field
from typing import Optional

import anthropic

from ai_engine import BookingState, DEPARTMENTS, _get_client


# ── Prescription data model ────────────────────────────────────────────────────

@dataclass
class PrescriptionScan:
    """
    Everything Claude extracted from the prescription image.
    Richer than BookingState — carries medicines and raw scan text too.
    """
    # Booking fields (maps 1-to-1 to BookingState)
    patient_name:   Optional[str]       = None
    department:     Optional[str]       = None
    doctor_name:    Optional[str]       = None
    urgency:        str                 = "routine"
    notes:          Optional[str]       = None

    # Prescription-specific extras
    medicines:      list[str]           = field(default_factory=list)
    diagnosis:      Optional[str]       = None
    clinic_name:    Optional[str]       = None
    prescription_date: Optional[str]    = None   # date ON the slip (not booking date)

    # Quality signals
    confidence:     float               = 0.0    # 0–1 extraction confidence
    low_quality:    bool                = False  # True if image was too blurry/dark
    warnings:       list[str]           = field(default_factory=list)
    raw_text:       Optional[str]       = None   # verbatim text Claude read from image

    def to_booking_state(self) -> BookingState:
        """
        Convert scan result → BookingState, ready to merge into the booking flow.
        Date is intentionally left None — patient still picks appointment date.
        """
        notes_parts = []
        if self.diagnosis:
            notes_parts.append(f"Diagnosis: {self.diagnosis}")
        if self.medicines:
            notes_parts.append("Rx: " + ", ".join(self.medicines))

        return BookingState(
            name       = self.patient_name,
            department = self.department,
            doctor     = self.doctor_name,
            urgency    = self.urgency,
            notes      = "; ".join(notes_parts) if notes_parts else None,
            confidence = self.confidence,
        )


# ── Prompt ─────────────────────────────────────────────────────────────────────

_VISION_SYSTEM = f"""You are MediReserve Pro's prescription scanner.
Your job: extract structured data from a photo of a medical prescription slip.
The slip may be handwritten, printed, or a mix of both.
It may be in English, Urdu, or a mix.

Valid departments: {", ".join(DEPARTMENTS)}

Return ONLY a JSON object — no prose, no markdown — with this exact schema:
{{
  "patient_name":       string | null,
  "doctor_name":        string | null,
  "clinic_name":        string | null,
  "department":         string | null,
  "diagnosis":          string | null,
  "medicines":          [string, ...],
  "prescription_date":  "YYYY-MM-DD" | null,
  "urgency":            "routine" | "urgent" | "emergency",
  "confidence":         float 0.0–1.0,
  "low_quality":        bool,
  "warnings":           [string, ...],
  "raw_text":           string
}}

Rules:
- patient_name: look for "Patient:", "Name:", "Mr./Mrs./Ms." labels or top-of-slip name.
- doctor_name:  look for "Dr.", signature block, letterhead.
- department:   infer from speciality (e.g. "Cardiologist" → "Cardiology").
                Must be one of the valid departments, or null.
- diagnosis:    the primary condition or complaint written on the slip.
- medicines:    list every medicine name. Include dosage if legible (e.g. "Metformin 500mg").
- urgency:      infer from "URGENT", "STAT", red stamps, or diagnosis severity.
- confidence:   0.9+ if all key fields read cleanly; 0.5–0.8 if some fields unclear;
                below 0.5 if image is very poor quality.
- low_quality:  true if image is too blurry, dark, or cropped to extract reliably.
- warnings:     list any fields that were guessed or unclear.
- raw_text:     the full verbatim text you can read from the image (useful for debug).
"""


# ── Image helpers ──────────────────────────────────────────────────────────────

def _to_base64(image_bytes: bytes) -> tuple[str, str]:
    """
    Returns (base64_data, media_type).
    Auto-detects JPEG vs PNG by magic bytes.
    """
    if image_bytes[:4] == b'\x89PNG':
        media_type = "image/png"
    elif image_bytes[:2] in (b'\xff\xd8', b'\xff\xe0', b'\xff\xe1'):
        media_type = "image/jpeg"
    elif image_bytes[:4] == b'RIFF' and image_bytes[8:12] == b'WEBP':
        media_type = "image/webp"
    else:
        media_type = "image/jpeg"   # safe fallback

    return base64.standard_b64encode(image_bytes).decode("utf-8"), media_type


def _resize_if_needed(image_bytes: bytes, max_bytes: int = 4_500_000) -> bytes:
    """
    Resize image if it exceeds Anthropic's ~5MB limit.
    Requires Pillow. Falls back to original if Pillow unavailable.
    """
    if len(image_bytes) <= max_bytes:
        return image_bytes
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes))
        # Reduce by 70% until under limit
        quality = 85
        while quality > 20:
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=quality)
            if buf.tell() <= max_bytes:
                return buf.getvalue()
            quality -= 15
        return buf.getvalue()
    except ImportError:
        return image_bytes   # Pillow not installed, send as-is


# ── Core scan function ─────────────────────────────────────────────────────────

def scan_prescription(image_bytes: bytes) -> PrescriptionScan:
    """
    Send a prescription image to Claude vision.
    Returns a PrescriptionScan with all extracted fields.

    Args:
        image_bytes: raw bytes of the uploaded image (JPEG, PNG, or WebP)

    Returns:
        PrescriptionScan — never raises; on error returns scan with low_quality=True
    """
    client = _get_client()

    # Prep image
    image_bytes  = _resize_if_needed(image_bytes)
    b64_data, media_type = _to_base64(image_bytes)

    try:
        response = client.messages.create(
            model="claude-opus-4-6",   # best vision accuracy
            max_tokens=1024,
            system=_VISION_SYSTEM,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type":       "base64",
                            "media_type": media_type,
                            "data":       b64_data,
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "Please scan this prescription and extract all booking fields. "
                            "Return JSON only."
                        ),
                    },
                ],
            }],
        )

        raw = response.content[0].text.strip()
        raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
        data = json.loads(raw)

    except json.JSONDecodeError as exc:
        return PrescriptionScan(
            low_quality=True,
            confidence=0.0,
            warnings=[f"JSON parse error: {exc}"],
        )
    except anthropic.APIError as exc:
        return PrescriptionScan(
            low_quality=True,
            confidence=0.0,
            warnings=[f"API error: {exc}"],
        )

    # ── Map response → PrescriptionScan ───────────────────────────────────────
    def _dept(raw_dept):
        """Validate department against the known list."""
        if not raw_dept:
            return None
        for d in DEPARTMENTS:
            if d.lower() == raw_dept.lower():
                return d
        return raw_dept   # keep unrecognised value; UI will show a warning

    return PrescriptionScan(
        patient_name      = data.get("patient_name"),
        department        = _dept(data.get("department")),
        doctor_name       = data.get("doctor_name"),
        urgency           = data.get("urgency", "routine"),
        diagnosis         = data.get("diagnosis"),
        medicines         = data.get("medicines") or [],
        clinic_name       = data.get("clinic_name"),
        prescription_date = data.get("prescription_date"),
        confidence        = float(data.get("confidence", 0.0)),
        low_quality       = bool(data.get("low_quality", False)),
        warnings          = data.get("warnings") or [],
        raw_text          = data.get("raw_text"),
        notes             = None,  # built in to_booking_state()
    )


# ── Merge scan into existing BookingState ─────────────────────────────────────

def merge_scan_into_state(
    scan: PrescriptionScan,
    existing: BookingState,
) -> BookingState:
    """
    Merge prescription scan results into an existing BookingState.
    Scan fields take precedence; existing fields kept if scan returned None.
    Date is deliberately NOT copied — patient must pick their appointment date.
    """
    def _pick(scan_val, existing_val):
        return scan_val if scan_val is not None else existing_val

    notes_parts = []
    if scan.diagnosis:
        notes_parts.append(f"Diagnosis: {scan.diagnosis}")
    if scan.medicines:
        notes_parts.append("Rx: " + ", ".join(scan.medicines))
    merged_notes = "; ".join(notes_parts) if notes_parts else existing.notes

    return BookingState(
        name       = _pick(scan.patient_name, existing.name),
        department = _pick(scan.department,   existing.department),
        date       = existing.date,            # preserved — patient picks this
        time       = existing.time,
        doctor     = _pick(scan.doctor_name,  existing.doctor),
        urgency    = scan.urgency if scan.urgency != "routine" else existing.urgency,
        notes      = merged_notes or existing.notes,
        confidence = scan.confidence,
    )
