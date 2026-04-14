"""
supabase_db.py — MediReserve Pro (Cloud Variant)
Supabase persistence layer. Replaces the in-memory patient_db and
session-local records list with a real PostgreSQL database.

This module is the ONLY file that imports supabase. Everything else
calls through this interface — so swapping backends requires changing
only this file.

Usage
-----
The module auto-detects whether Supabase credentials are available.
If they are, it uses the DB. If not (e.g. during local dev without
a DB), it falls back to the in-memory stores transparently.

All functions are drop-in replacements for their session.py / patient_db.py
equivalents. No changes needed in ui/ or ai_engine.py.

Schema expected (run schema.sql first):
  bookings  — appointment records
  patients  — patient identity + derived fields
  users     — staff accounts (mirrors auth.py User)
  audit_log — immutable event log

Connection
----------
Add to .streamlit/secrets.toml:
  SUPABASE_URL      = "https://xxxx.supabase.co"
  SUPABASE_ANON_KEY = "eyJ..."
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime
from functools import lru_cache
from typing import Any, Optional

import streamlit as st


# ── Client ─────────────────────────────────────────────────────────────────────

@st.cache_resource
def _get_client():
    """
    Returns a cached Supabase client, or None if not configured.
    Safe on Windows desktop — supabase package is optional.
    """
    try:
        from supabase import create_client  # type: ignore
        url = (st.secrets.get("SUPABASE_URL", "") or os.getenv("SUPABASE_URL", "")).strip()
        key = (st.secrets.get("SUPABASE_ANON_KEY", "") or os.getenv("SUPABASE_ANON_KEY", "")).strip()
        if not url or not key:
            return None
        return create_client(url, key)
    except Exception:
        return None


def is_connected() -> bool:
    """True if Supabase is configured and reachable."""
    return _get_client() is not None


# ── Bookings ───────────────────────────────────────────────────────────────────

def save_booking_db(record: dict) -> dict:
    """
    Persist a booking to Supabase.
    `record` is the same dict that session.save_booking() builds.
    Returns the record enriched with the DB-assigned id and sn.

    Falls back to the record unchanged if Supabase is unavailable.
    """
    sb = _get_client()
    if not sb:
        return record

    payload = {
        "patient_name":    record.get("Name"),
        "department_name": record.get("Department"),
        "appointment_date":record.get("Date"),
        "appointment_time":record.get("Time") if record.get("Time") != "TBD" else None,
        "doctor_name":     record.get("Doctor") if record.get("Doctor") != "TBD" else None,
        "urgency":         (record.get("Urgency") or "Routine").lower(),
        "notes":           record.get("Notes") if record.get("Notes") != "—" else None,
        "source":          _map_source(record.get("Source", "AI Chat")),
        "status":          "pending",
        "booked_by_name":  record.get("Booked By", "Unknown"),
    }

    try:
        res = sb.table("bookings").insert(payload).execute()
        if res.data:
            row = res.data[0]
            record["_db_id"] = row.get("id")
            record["S.No"]   = row.get("sn", record.get("S.No"))
    except Exception as exc:
        # Log silently — never crash a booking because the DB is unreachable
        st.session_state.setdefault("_db_errors", []).append(str(exc))

    return record


def get_bookings_db(
    department: Optional[str] = None,
    status:     Optional[str] = None,
    date_from:  Optional[str] = None,
    date_to:    Optional[str] = None,
    search:     Optional[str] = None,
    limit:      int = 500,
) -> list[dict] | None:
    """
    Fetch bookings from Supabase with optional filters.
    Returns None if Supabase is not connected (caller uses session fallback).
    RLS automatically scopes results to the current user's role.
    """
    sb = _get_client()
    if not sb:
        return None

    try:
        q = (
            sb.table("bookings")
            .select(
                "id, sn, patient_name, department_name, appointment_date, "
                "appointment_time, doctor_name, urgency, status, notes, "
                "source, booked_by_name, created_at"
            )
            .order("appointment_date", desc=False)
            .limit(limit)
        )
        if department: q = q.eq("department_name", department)
        if status:     q = q.eq("status", status)
        if date_from:  q = q.gte("appointment_date", date_from)
        if date_to:    q = q.lte("appointment_date", date_to)
        if search:     q = q.ilike("patient_name", f"%{search}%")

        res = q.execute()
        return [_row_to_record(r) for r in (res.data or [])]
    except Exception:
        return None


def update_booking_status_db(db_id: str, new_status: str) -> bool:
    """Update a booking's lifecycle status."""
    sb = _get_client()
    if not sb:
        return False
    try:
        sb.table("bookings").update({"status": new_status}).eq("id", db_id).execute()
        return True
    except Exception:
        return False


# ── Patients ───────────────────────────────────────────────────────────────────

def upsert_patient_db(name: str, record_dict: dict) -> bool:
    """
    Find or create a patient record in Supabase, then append the appointment.
    Mirrors patient_db.upsert_from_booking() for the cloud variant.
    """
    sb = _get_client()
    if not sb:
        return False

    try:
        # Find by name (normalised)
        name_lower = name.strip().lower()
        res = sb.table("patients").select("id").ilike("name", name).limit(1).execute()

        notes = record_dict.get("Notes", "")
        medicines: list[str] = []
        diagnoses: list[str] = []
        if "Rx:" in notes:
            medicines = [m.strip() for m in notes.split("Rx:", 1)[1].split(";")[0].split(",") if m.strip()]
        if "Diagnosis:" in notes:
            diagnoses = [notes.split("Diagnosis:", 1)[1].split(";")[0].strip()]

        appt_payload = {
            "appointment_date": record_dict.get("Date"),
            "department":       record_dict.get("Department"),
            "doctor":           record_dict.get("Doctor", "TBD"),
            "urgency":          (record_dict.get("Urgency") or "Routine").lower(),
            "status":           "scheduled",
            "notes":            notes,
            "source":           _map_source(record_dict.get("Source", "AI Chat")),
            "medicines":        medicines,
            "diagnoses":        diagnoses,
        }

        if res.data:
            # Patient exists — append appointment
            pid = res.data[0]["id"]
            appt_payload["patient_id"] = pid
            sb.table("appointments").insert(appt_payload).execute()
        else:
            # New patient — create then add appointment
            pt_res = sb.table("patients").insert({"name": name.strip()}).execute()
            if pt_res.data:
                pid = pt_res.data[0]["id"]
                appt_payload["patient_id"] = pid
                sb.table("appointments").insert(appt_payload).execute()

        return True
    except Exception:
        return False


def search_patients_db(query: str) -> list[dict] | None:
    """Search patients by name. Returns None if DB is unavailable."""
    sb = _get_client()
    if not sb:
        return None
    try:
        res = (
            sb.table("patients")
            .select("*, appointments(*)")
            .ilike("name", f"%{query}%")
            .limit(20)
            .execute()
        )
        return res.data or []
    except Exception:
        return None


# ── Users / Auth ───────────────────────────────────────────────────────────────

def sync_user_to_db(user_email: str, full_name: str, role: str) -> None:
    """
    Mirror a staff login to the Supabase profiles table.
    Used for audit and cross-device session context. Fire-and-forget.
    """
    sb = _get_client()
    if not sb:
        return
    try:
        sb.table("staff_profiles").upsert({
            "email":     user_email,
            "full_name": full_name,
            "role":      role,
            "last_seen": datetime.now().isoformat(),
        }, on_conflict="email").execute()
    except Exception:
        pass


# ── Audit log ──────────────────────────────────────────────────────────────────

def log_to_db(
    event:  str,
    target: str,
    actor:  str,
    detail: str = "",
) -> None:
    """
    Write an audit event to Supabase. Non-blocking — errors are swallowed.
    The audit_log table has REVOKE UPDATE, DELETE so rows are immutable.
    """
    sb = _get_client()
    if not sb:
        return
    try:
        sb.table("audit_log").insert({
            "event":   event,
            "target":  target,
            "actor":   actor,
            "detail":  detail,
        }).execute()
    except Exception:
        pass


# ── Real-time subscription ────────────────────────────────────────────────────

def subscribe_bookings(callback) -> None:
    """
    Subscribe to INSERT/UPDATE events on the bookings table.
    Fires `callback(payload)` when any booking changes.
    Used by the Live Ops Dashboard (future feature).

    Example:
        def on_new(payload):
            st.session_state["new_booking"] = payload["new"]

        subscribe_bookings(on_new)
    """
    sb = _get_client()
    if not sb:
        return
    try:
        sb.channel("bookings_live") \
          .on("postgres_changes",
              event="*",
              schema="public",
              table="bookings",
              callback=callback) \
          .subscribe()
    except Exception:
        pass


# ── Helpers ────────────────────────────────────────────────────────────────────

_SOURCE_MAP = {
    "AI Chat":          "ai_chat",
    "Prescription Scan":"prescription_scan",
    "Manual":           "manual_form",
    "Voice":            "voice_command",
}

def _map_source(s: str) -> str:
    return _SOURCE_MAP.get(s, "ai_chat")


def _row_to_record(row: dict) -> dict:
    """Convert a Supabase bookings row back to the internal record dict format."""
    return {
        "S.No":       row.get("sn"),
        "_db_id":     row.get("id"),
        "Name":       row.get("patient_name", ""),
        "Department": row.get("department_name", ""),
        "Date":       row.get("appointment_date", ""),
        "Time":       row.get("appointment_time") or "TBD",
        "Doctor":     row.get("doctor_name") or "TBD",
        "Urgency":    (row.get("urgency") or "routine").title(),
        "Notes":      row.get("notes") or "—",
        "Source":     row.get("source", ""),
        "Booked By":  row.get("booked_by_name", ""),
        "Status":     row.get("status", "pending"),
        "Created":    row.get("created_at", ""),
    }


# ── Connection status widget ───────────────────────────────────────────────────

def render_connection_badge() -> None:
    """
    Shows a small coloured indicator in the sidebar:
      🟢 Supabase connected
      🔴 Local mode (no persistence)
    """
    connected = is_connected()
    color  = "#00C896" if connected else "#EF4444"
    label  = "DB connected" if connected else "Local mode"
    errors = st.session_state.get("_db_errors", [])

    st.markdown(
        f'<div style="display:flex;align-items:center;gap:6px;font-size:11px;'
        f'font-family:\'IBM Plex Mono\',monospace;color:{color};margin-top:8px">'
        f'<div style="width:8px;height:8px;border-radius:50%;background:{color}"></div>'
        f'{label}'
        f'</div>',
        unsafe_allow_html=True,
    )

    if errors and connected:
        with st.expander(f"⚠ {len(errors)} DB warning(s)", expanded=False):
            for e in errors[-5:]:
                st.caption(e)
