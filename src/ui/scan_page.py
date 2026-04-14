"""
ui/scan_page.py — MediReserve Pro
Prescription Vision Scanner page.

Flow:
  1. Patient uploads or photographs a prescription image
  2. Claude vision extracts all fields (name, dept, doctor, medicines, diagnosis)
  3. Results shown in an editable review panel — every field is correctable
  4. "Use this prescription" pushes the BookingState into the chat flow
     and redirects to the chat page for date selection + confirmation
"""

from __future__ import annotations

import io
from datetime import date

import streamlit as st

from session import SK, init_session, push_message, bump_input_key
from ai_engine import BookingState, DEPARTMENTS
from vision_engine import scan_prescription, merge_scan_into_state, PrescriptionScan


# ── CSS (scanner-specific) ────────────────────────────────────────────────────
_SCAN_CSS = """
<style>
  .scan-zone {
    border: 2px dashed #00C896;
    border-radius: 16px;
    padding: 40px 24px;
    text-align: center;
    background: #00C89608;
    margin-bottom: 20px;
  }
  .scan-zone-icon { font-size: 48px; margin-bottom: 8px; display: block; }
  .scan-zone-label {
    font-size: 15px; color: #888; line-height: 1.5;
    font-family: 'DM Sans', sans-serif;
  }

  .scan-result-card {
    background: var(--color-background-primary, #fff);
    border: 1px solid #e0e0e0;
    border-radius: 14px;
    padding: 20px 22px;
    margin-bottom: 16px;
  }
  .scan-result-title {
    font-family: 'Space Grotesk', sans-serif;
    font-size: 16px; font-weight: 700; color: #00C896;
    margin-bottom: 14px; display: flex; align-items: center; gap: 8px;
  }

  .rx-pill {
    display: inline-block;
    background: #f0fdf4; border: 1px solid #bbf7d0;
    color: #166534; font-size: 12px; font-weight: 500;
    padding: 3px 10px; border-radius: 100px; margin: 3px 3px 3px 0;
    font-family: 'IBM Plex Mono', monospace;
  }
  .rx-pill-empty {
    color: #aaa; font-size: 13px; font-style: italic;
  }

  .conf-badge {
    display: inline-block; font-size: 11px; font-weight: 600;
    padding: 3px 10px; border-radius: 100px;
    font-family: 'IBM Plex Mono', monospace; letter-spacing: .5px;
  }
  .conf-high   { background: #f0fdf4; color: #166534; border: 1px solid #bbf7d0; }
  .conf-medium { background: #fefce8; color: #854d0e; border: 1px solid #fde68a; }
  .conf-low    { background: #fef2f2; color: #991b1b; border: 1px solid #fecaca; }

  .warn-box {
    background: #fefce8; border: 1px solid #fde68a;
    border-radius: 8px; padding: 10px 14px;
    font-size: 13px; color: #854d0e; margin-bottom: 12px;
  }
  .raw-text-box {
    background: #f8f8f8; border-radius: 8px;
    padding: 12px 14px; font-family: 'IBM Plex Mono', monospace;
    font-size: 12px; color: #555; white-space: pre-wrap;
    max-height: 200px; overflow-y: auto;
  }

  .step-badge {
    display: inline-flex; align-items: center; justify-content: center;
    width: 26px; height: 26px; border-radius: 50%;
    background: #00C896; color: #fff;
    font-size: 13px; font-weight: 700; margin-right: 8px;
    flex-shrink: 0;
  }
  .step-row {
    display: flex; align-items: center;
    font-size: 14px; font-weight: 500; margin-bottom: 16px; color: #333;
  }
</style>
"""


# ── Helpers ───────────────────────────────────────────────────────────────────

def _confidence_badge(conf: float) -> str:
    pct = int(conf * 100)
    cls = "conf-high" if conf >= 0.75 else "conf-medium" if conf >= 0.45 else "conf-low"
    label = "High" if conf >= 0.75 else "Medium" if conf >= 0.45 else "Low"
    return f'<span class="conf-badge {cls}">{label} confidence · {pct}%</span>'


def _render_medicines(medicines: list[str]) -> str:
    if not medicines:
        return '<span class="rx-pill-empty">None detected</span>'
    return "".join(f'<span class="rx-pill">💊 {m}</span>' for m in medicines)


def _render_scan_summary(scan: PrescriptionScan) -> None:
    """Non-editable summary card shown immediately after scan."""
    conf_html = _confidence_badge(scan.confidence)
    meds_html = _render_medicines(scan.medicines)

    st.markdown(f"""
    <div class="scan-result-card">
      <div class="scan-result-title">
        📋 Prescription read {conf_html}
      </div>
      <table style="width:100%;font-size:14px;border-collapse:collapse">
        <tr>
          <td style="color:#888;padding:6px 0;width:130px;vertical-align:top">Patient</td>
          <td style="font-weight:500;padding:6px 0">{scan.patient_name or '<em style="color:#aaa">Not found</em>'}</td>
        </tr>
        <tr>
          <td style="color:#888;padding:6px 0;vertical-align:top">Doctor</td>
          <td style="font-weight:500;padding:6px 0">{scan.doctor_name or '<em style="color:#aaa">Not found</em>'}</td>
        </tr>
        <tr>
          <td style="color:#888;padding:6px 0;vertical-align:top">Clinic</td>
          <td style="padding:6px 0">{scan.clinic_name or '<em style="color:#aaa">Not found</em>'}</td>
        </tr>
        <tr>
          <td style="color:#888;padding:6px 0;vertical-align:top">Department</td>
          <td style="font-weight:500;padding:6px 0;color:#0071e3">{scan.department or '<em style="color:#aaa">Not detected</em>'}</td>
        </tr>
        <tr>
          <td style="color:#888;padding:6px 0;vertical-align:top">Diagnosis</td>
          <td style="padding:6px 0">{scan.diagnosis or '<em style="color:#aaa">Not written</em>'}</td>
        </tr>
        <tr>
          <td style="color:#888;padding:6px 0;vertical-align:top">Medicines</td>
          <td style="padding:6px 0">{meds_html}</td>
        </tr>
      </table>
    </div>
    """, unsafe_allow_html=True)

    if scan.warnings:
        warnings_html = "<br>".join(f"⚠ {w}" for w in scan.warnings)
        st.markdown(f'<div class="warn-box">{warnings_html}</div>', unsafe_allow_html=True)


# ── Main page ─────────────────────────────────────────────────────────────────

def render_scan_page() -> None:
    init_session()
    st.markdown(_SCAN_CSS, unsafe_allow_html=True)

    st.markdown(
        '<h2 style="font-family:\'Space Grotesk\',sans-serif;font-weight:800;margin-bottom:4px">'
        'Prescription Scanner</h2>'
        '<p style="color:#888;font-size:14px;margin-bottom:28px">'
        'Upload a prescription photo — AI fills the booking form automatically.</p>',
        unsafe_allow_html=True,
    )

    # ── Step indicators ───────────────────────────────────────────────────────
    scan: PrescriptionScan | None = st.session_state.get("scan_result")
    step = 2 if scan else 1

    st.markdown(f"""
    <div style="display:flex;gap:0;margin-bottom:28px">
      <div class="step-row" style="flex:1">
        <span class="step-badge" style="background:{'#00C896' if step >= 1 else '#ddd'}">1</span>
        Upload image
      </div>
      <div class="step-row" style="flex:1">
        <span class="step-badge" style="background:{'#00C896' if step >= 2 else '#ddd'}">2</span>
        Review & correct
      </div>
      <div class="step-row" style="flex:1">
        <span class="step-badge" style="background:{'#00C896' if step >= 3 else '#ddd'}">3</span>
        Pick date & confirm
      </div>
    </div>
    """, unsafe_allow_html=True)

    col_left, col_right = st.columns([1, 1], gap="large")

    # ────────────────────────────────────────────────────────────────────────
    # LEFT: Upload zone + image preview
    # ────────────────────────────────────────────────────────────────────────
    with col_left:
        st.markdown("""
        <div class="scan-zone">
          <span class="scan-zone-icon">📄</span>
          <div class="scan-zone-label">
            Upload a prescription slip, photo, or scanned document.<br>
            JPEG · PNG · WebP supported.
          </div>
        </div>
        """, unsafe_allow_html=True)

        uploaded = st.file_uploader(
            "Choose prescription image",
            type=["jpg", "jpeg", "png", "webp"],
            label_visibility="collapsed",
            key="prescription_upload",
        )

        if uploaded:
            st.image(uploaded, caption="Uploaded prescription", use_container_width=True)

            # Scan button
            if st.button(
                "🔍  Scan with AI Vision",
                type="primary",
                use_container_width=True,
            ):
                image_bytes = uploaded.read()
                with st.spinner("Claude is reading the prescription…"):
                    result = scan_prescription(image_bytes)
                st.session_state["scan_result"] = result
                st.session_state["scan_edits"] = {
                    "patient_name": result.patient_name or "",
                    "department":   result.department or "",
                    "doctor_name":  result.doctor_name or "",
                    "urgency":      result.urgency,
                    "diagnosis":    result.diagnosis or "",
                    "appointment_date": "",
                }
                st.rerun()

        # Raw text expander (debug / audit)
        if scan and scan.raw_text:
            with st.expander("📝 Raw text read from image", expanded=False):
                st.markdown(
                    f'<div class="raw-text-box">{scan.raw_text}</div>',
                    unsafe_allow_html=True
                )

    # ────────────────────────────────────────────────────────────────────────
    # RIGHT: Scan results + editable fields
    # ────────────────────────────────────────────────────────────────────────
    with col_right:
        if not scan:
            st.markdown(
                '<div style="color:#aaa;font-size:14px;text-align:center;'
                'padding:60px 0">Upload and scan a prescription to see extracted fields here.</div>',
                unsafe_allow_html=True
            )
            return

        # Summary card (read-only at a glance)
        _render_scan_summary(scan)

        if scan.low_quality:
            st.warning(
                "Image quality is low — some fields may be incorrect. "
                "Please verify everything below before booking.",
                icon="⚠️"
            )

        # ── Editable fields ───────────────────────────────────────────────
        st.markdown(
            '<p style="font-family:\'IBM Plex Mono\',monospace;font-size:10px;'
            'letter-spacing:2px;text-transform:uppercase;color:#888;margin-bottom:12px">'
            'Verify & correct extracted fields</p>',
            unsafe_allow_html=True
        )

        edits: dict = st.session_state.get("scan_edits", {})

        edits["patient_name"] = st.text_input(
            "Patient name *",
            value=edits.get("patient_name", ""),
            placeholder="e.g. Ayesha Khan",
        )

        dept_options = [""] + DEPARTMENTS
        dept_default_idx = 0
        if edits.get("department") in DEPARTMENTS:
            dept_default_idx = dept_options.index(edits["department"])
        elif edits.get("department"):
            dept_options = [edits["department"]] + dept_options
            dept_default_idx = 0

        edits["department"] = st.selectbox(
            "Department *",
            options=dept_options,
            index=dept_default_idx,
            format_func=lambda x: x if x else "— Select department —",
        )

        edits["doctor_name"] = st.text_input(
            "Referring doctor",
            value=edits.get("doctor_name", ""),
            placeholder="e.g. Dr. Farhan Mirza",
        )

        edits["diagnosis"] = st.text_input(
            "Diagnosis / complaint",
            value=edits.get("diagnosis", ""),
            placeholder="e.g. Hypertension, follow-up",
        )

        # Medicines — editable comma-separated
        meds_default = ", ".join(scan.medicines) if scan.medicines else ""
        meds_edited = st.text_area(
            "Medicines (comma-separated)",
            value=meds_default,
            height=80,
            placeholder="e.g. Metformin 500mg, Amlodipine 5mg",
        )
        edits["medicines"] = [m.strip() for m in meds_edited.split(",") if m.strip()]

        edits["urgency"] = st.selectbox(
            "Priority",
            options=["routine", "urgent", "emergency"],
            index=["routine", "urgent", "emergency"].index(
                edits.get("urgency", "routine")
            ),
        )

        # Appointment date — must be picked here (prescription date ≠ booking date)
        st.markdown(
            '<p style="font-size:12px;color:#888;margin:4px 0 2px">Appointment date *</p>',
            unsafe_allow_html=True
        )
        min_date = date.today()
        date_val = st.date_input(
            "Appointment date",
            value=None,
            min_value=min_date,
            label_visibility="collapsed",
            key="scan_appt_date",
        )
        edits["appointment_date"] = date_val.isoformat() if date_val else ""

        st.session_state["scan_edits"] = edits

        st.markdown("<br>", unsafe_allow_html=True)

        # ── Validation + proceed ──────────────────────────────────────────
        missing = []
        if not edits.get("patient_name", "").strip():
            missing.append("Patient name")
        if not edits.get("department"):
            missing.append("Department")
        if not edits.get("appointment_date"):
            missing.append("Appointment date")

        if missing:
            st.info(f"Still needed: {', '.join(missing)}", icon="ℹ️")

        col_use, col_reset = st.columns([3, 1])

        with col_use:
            if st.button(
                "✅  Use this prescription & continue booking",
                type="primary",
                use_container_width=True,
                disabled=bool(missing),
            ):
                _apply_scan_to_booking(edits, scan)

        with col_reset:
            if st.button("↺ Rescan", use_container_width=True):
                st.session_state.pop("scan_result", None)
                st.session_state.pop("scan_edits", None)
                st.rerun()


# ── Apply scan → booking state → redirect to chat ────────────────────────────

def _apply_scan_to_booking(edits: dict, scan: PrescriptionScan) -> None:
    """
    Build BookingState from edited scan fields, inject it into session,
    push a summary message into the chat history, and navigate to chat page
    where the patient just needs to confirm.
    """
    # Build notes from diagnosis + medicines
    notes_parts = []
    if edits.get("diagnosis"):
        notes_parts.append(f"Diagnosis: {edits['diagnosis']}")
    if edits.get("medicines"):
        notes_parts.append("Rx: " + ", ".join(edits["medicines"]))

    booking = BookingState(
        name       = edits["patient_name"].strip(),
        department = edits["department"],
        date       = edits["appointment_date"],
        doctor     = edits.get("doctor_name", "").strip() or None,
        urgency    = edits.get("urgency", "routine"),
        notes      = "; ".join(notes_parts) if notes_parts else None,
        confidence = scan.confidence,
    )

    # Inject into session
    st.session_state[SK.BOOKING] = booking
    st.session_state[SK.STAGE]   = "awaiting_confirm"

    # Push a summary message into the chat so the flow feels seamless
    meds_str = (", ".join(edits["medicines"]) if edits.get("medicines") else "none listed")
    summary_msg = (
        f"📄 **Prescription scanned** for **{booking.name}**.\n\n"
        f"Extracted: {booking.department} · {booking.date} · "
        f"Dr. {booking.doctor or 'TBD'} · {booking.urgency.title()} priority.\n"
        f"Medicines: {meds_str}.\n\n"
        "Does everything look correct? Say **confirm** to book, or tell me what to change."
    )
    push_message("assistant", summary_msg)

    # Ensure chat greeting is marked done so we don't overwrite the message
    st.session_state[SK.GREETING_DONE] = True

    # Navigate to chat for final confirmation
    st.session_state[SK.PAGE] = "chat"
    bump_input_key()
    st.rerun()
