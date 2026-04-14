"""
calendar_backend.py — MediReserve Pro
Appointment slot engine. Generates available time slots for a given
department + date, ranked by urgency and doctor workload.

This is a self-contained mock calendar. In production, swap
`_mock_availability()` for a Google Calendar / Supabase query.
The public API (`get_slots`, `reserve_slot`) stays identical either way.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional


# ── Data model ─────────────────────────────────────────────────────────────────

@dataclass
class Slot:
    """A single available appointment slot."""
    slot_id:        str          # stable unique key: dept-doctor-datetime
    department:     str
    doctor_name:    str
    doctor_initials:str
    date:           date
    start_time:     time
    end_time:       time
    duration_mins:  int
    urgency_allowed:list[str]   # which urgency levels this slot accepts
    slot_type:      str          # "regular" | "priority" | "emergency"
    available:      bool = True

    @property
    def start_str(self) -> str:
        return self.start_time.strftime("%I:%M %p").lstrip("0")

    @property
    def end_str(self) -> str:
        return self.end_time.strftime("%I:%M %p").lstrip("0")

    @property
    def date_str(self) -> str:
        return self.date.strftime("%A, %B %-d")   # e.g. "Tuesday, April 8"

    @property
    def iso_datetime(self) -> str:
        return f"{self.date.isoformat()}T{self.start_time.strftime('%H:%M')}"


# ── Doctor roster per department ───────────────────────────────────────────────

_DOCTORS: dict[str, list[dict]] = {
    "Cardiology":       [{"name": "Dr. Farhan Mirza",   "initials": "FM"},
                         {"name": "Dr. Sara Qureshi",   "initials": "SQ"}],
    "Neurology":        [{"name": "Dr. Imran Sheikh",   "initials": "IS"},
                         {"name": "Dr. Nadia Hussain",  "initials": "NH"}],
    "Orthopedics":      [{"name": "Dr. Ali Hassan",     "initials": "AH"},
                         {"name": "Dr. Zara Malik",     "initials": "ZM"}],
    "Pediatrics":       [{"name": "Dr. Ayesha Raza",    "initials": "AR"},
                         {"name": "Dr. Omar Siddiqui",  "initials": "OS"}],
    "Oncology":         [{"name": "Dr. Bilal Chaudhry", "initials": "BC"}],
    "Dermatology":      [{"name": "Dr. Hina Baig",      "initials": "HB"},
                         {"name": "Dr. Kamran Javed",   "initials": "KJ"}],
    "General Medicine": [{"name": "Dr. Sana Ahmed",     "initials": "SA"},
                         {"name": "Dr. Usman Ghani",    "initials": "UG"},
                         {"name": "Dr. Rabia Tariq",    "initials": "RT"}],
    "Emergency":        [{"name": "Dr. Faisal Nawaz",   "initials": "FN"},
                         {"name": "Dr. Maria Khan",     "initials": "MK"}],
    "Gynecology":       [{"name": "Dr. Asma Jilani",    "initials": "AJ"}],
    "Ophthalmology":    [{"name": "Dr. Tariq Butt",     "initials": "TB"}],
    "ENT":              [{"name": "Dr. Rafia Saleem",   "initials": "RS"}],
    "Psychiatry":       [{"name": "Dr. Naveed Iqbal",   "initials": "NI"}],
    "Urology":          [{"name": "Dr. Hamid Zahoor",   "initials": "HZ"}],
    "Endocrinology":    [{"name": "Dr. Lubna Shah",     "initials": "LS"}],
    "Gastroenterology": [{"name": "Dr. Asif Raza",      "initials": "AsR"}],
}

# Time blocks per slot type
_TIME_BLOCKS = {
    "morning":   [(9, 0), (9, 30), (10, 0), (10, 30), (11, 0), (11, 30)],
    "afternoon": [(14, 0), (14, 30), (15, 0), (15, 30), (16, 0), (16, 30)],
    "emergency": [(8, 0), (12, 0), (17, 0), (20, 0)],
}


# ── Mock availability engine ───────────────────────────────────────────────────

def _seed_for(department: str, target_date: date, doctor: str) -> int:
    """Deterministic seed so the same dept+date+doctor always yields the same slots."""
    key = f"{department}|{target_date.isoformat()}|{doctor}"
    return int(hashlib.md5(key.encode()).hexdigest(), 16) % (2**31)


def _mock_availability(department: str, target_date: date, doctor: str) -> list[time]:
    """
    Returns a reproducible list of available start times for a doctor on a date.
    ~60% of slots are available — realistic occupancy.
    """
    rng    = random.Random(_seed_for(department, target_date, doctor))
    blocks = _TIME_BLOCKS["emergency"] if department == "Emergency" else (
        _TIME_BLOCKS["morning"] + _TIME_BLOCKS["afternoon"]
    )
    available = []
    for h, m in blocks:
        if rng.random() > 0.4:           # 60% available
            available.append(time(h, m))
    return available


def _make_slot_id(dept: str, doctor: str, dt: date, t: time) -> str:
    key = f"{dept}|{doctor}|{dt.isoformat()}|{t.strftime('%H%M')}"
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def _slot_type(t: time, urgency: str) -> str:
    if urgency == "emergency":
        return "emergency"
    if t.hour < 12:
        return "priority" if urgency == "urgent" else "regular"
    return "regular"


# ── Public API ─────────────────────────────────────────────────────────────────

def get_slots(
    department:  str,
    target_date: date,
    urgency:     str  = "routine",
    preferred_doctor: Optional[str] = None,
    count:       int  = 3,
) -> list[Slot]:
    """
    Return up to `count` available slots for a department on a date.

    Ranking logic:
      1. Emergency urgency → earliest slots across all doctors first
      2. Preferred doctor → their slots appear before others
      3. Urgent → morning slots before afternoon
      4. Routine → balanced spread (morning, afternoon, next-day fallback)

    If the target date has fewer than `count` slots, the function looks
    ahead up to 7 days to fill the list.
    """
    doctors   = _DOCTORS.get(department, [{"name": "Dr. On-Call", "initials": "OC"}])
    all_slots: list[Slot] = []

    # Look ahead up to 7 days
    for day_offset in range(8):
        check_date = target_date + timedelta(days=day_offset)

        # Skip Sundays (hospital closed) — adjust for your locale
        if check_date.weekday() == 6:
            continue

        for doc in doctors:
            avail_times = _mock_availability(department, check_date, doc["name"])
            for t in avail_times:
                stype = _slot_type(t, urgency)
                slot  = Slot(
                    slot_id         = _make_slot_id(department, doc["name"], check_date, t),
                    department      = department,
                    doctor_name     = doc["name"],
                    doctor_initials = doc["initials"],
                    date            = check_date,
                    start_time      = t,
                    end_time        = time(t.hour + (1 if t.minute == 30 else 0),
                                          (t.minute + 30) % 60),
                    duration_mins   = 30,
                    urgency_allowed = ["routine", "urgent", "emergency"],
                    slot_type       = stype,
                )
                all_slots.append(slot)

        if len(all_slots) >= count * 3:   # have enough to rank
            break

    if not all_slots:
        return []

    # ── Ranking ────────────────────────────────────────────────────────────────
    def _rank(s: Slot) -> tuple:
        # Preferred doctor bonus
        pref_bonus = 0 if (
            preferred_doctor and preferred_doctor.lower() in s.doctor_name.lower()
        ) else 1
        # Urgency-aware time preference
        if urgency == "emergency":
            time_score = s.start_time.hour * 60 + s.start_time.minute
        elif urgency == "urgent":
            # Morning first, then by date
            time_score = (0 if s.start_time.hour < 12 else 100) + s.start_time.hour
        else:
            # Balanced: prefer 9-11 AM and 2-4 PM on the nearest date
            h = s.start_time.hour
            time_score = 0 if (9 <= h <= 11 or 14 <= h <= 16) else 50
        date_score = (s.date - target_date).days
        return (date_score, pref_bonus, time_score)

    all_slots.sort(key=_rank)

    # De-duplicate: at most one slot per doctor per date in the top results
    seen: set[tuple] = set()
    top: list[Slot] = []
    for s in all_slots:
        key = (s.doctor_name, s.date)
        if key not in seen:
            seen.add(key)
            top.append(s)
        if len(top) >= count:
            break

    return top


def reserve_slot(slot_id: str) -> bool:
    """
    Mark a slot as reserved.
    In production: INSERT into a bookings/slots table with a unique constraint.
    Here: always succeeds (mock).
    """
    return True


def slots_for_date_range(
    department: str,
    start_date: date,
    days:       int  = 7,
    urgency:    str  = "routine",
) -> dict[str, list[Slot]]:
    """
    Returns a dict keyed by ISO date string, value = list of slots.
    Used to power a calendar heatmap (future feature).
    """
    result: dict[str, list[Slot]] = {}
    for i in range(days):
        d = start_date + timedelta(days=i)
        slots = get_slots(department, d, urgency, count=5)
        result[d.isoformat()] = [s for s in slots if s.date == d]
    return result
