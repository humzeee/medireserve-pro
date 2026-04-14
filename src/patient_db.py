"""
patient_db.py — MediReserve Pro
Patient longitudinal database.

Stores every patient as a unified record combining:
  - Demographics
  - Full appointment history (all departments)
  - Medications ever mentioned
  - Diagnoses / chief complaints
  - Allergies & chronic conditions

In production this would be Supabase tables (patients + appointments).
Here it's an in-process dict seeded with realistic data so the timeline
works immediately without any bookings being made first.

Public API
----------
  get_patient(name)           -> PatientRecord | None
  search_patients(query)      -> list[PatientRecord]
  merge_booking(record, dict) -> PatientRecord   (adds a new appointment)
  upsert_from_booking(dict)   -> PatientRecord   (find-or-create + merge)
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional


# ── Data models ────────────────────────────────────────────────────────────────

@dataclass
class Appointment:
    date:        str             # ISO-8601
    department:  str
    doctor:      str
    time:        str
    urgency:     str
    status:      str             # completed | scheduled | cancelled | no_show
    notes:       str
    source:      str             # AI Chat | Manual | Prescription Scan
    diagnoses:   list[str]       = field(default_factory=list)
    medicines:   list[str]       = field(default_factory=list)
    sn:          Optional[int]   = None

    @property
    def date_obj(self) -> date:
        try:
            return datetime.strptime(self.date, "%Y-%m-%d").date()
        except Exception:
            return date.today()

    @property
    def is_past(self) -> bool:
        return self.date_obj < date.today()

    @property
    def display_date(self) -> str:
        try:
            return self.date_obj.strftime("%d %b %Y")
        except Exception:
            return self.date


@dataclass
class PatientRecord:
    patient_id:   str
    name:         str
    cnic:         Optional[str]   = None
    phone:        Optional[str]   = None
    dob:          Optional[str]   = None     # ISO-8601
    blood_group:  Optional[str]   = None
    allergies:    list[str]       = field(default_factory=list)
    conditions:   list[str]       = field(default_factory=list)   # chronic
    appointments: list[Appointment] = field(default_factory=list)

    # Derived — kept up to date by _refresh_derived()
    all_medicines:  list[str]     = field(default_factory=list)
    all_diagnoses:  list[str]     = field(default_factory=list)
    all_departments: list[str]    = field(default_factory=list)

    @property
    def total_visits(self) -> int:
        return len([a for a in self.appointments if a.is_past])

    @property
    def last_visit(self) -> Optional[Appointment]:
        past = sorted(
            [a for a in self.appointments if a.is_past],
            key=lambda a: a.date, reverse=True
        )
        return past[0] if past else None

    @property
    def next_appointment(self) -> Optional[Appointment]:
        future = sorted(
            [a for a in self.appointments if not a.is_past],
            key=lambda a: a.date
        )
        return future[0] if future else None

    @property
    def age(self) -> Optional[int]:
        if not self.dob:
            return None
        try:
            b = datetime.strptime(self.dob, "%Y-%m-%d").date()
            return (date.today() - b).days // 365
        except Exception:
            return None

    def refresh_derived(self) -> None:
        meds  = set()
        diags = set()
        depts = set()
        for a in self.appointments:
            meds.update(a.medicines)
            diags.update(a.diagnoses)
            depts.add(a.department)
        self.all_medicines   = sorted(meds)
        self.all_diagnoses   = sorted(diags)
        self.all_departments = sorted(depts)


# ── Seed data ──────────────────────────────────────────────────────────────────

def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).isoformat()

def _days_ahead(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


_SEED_PATIENTS: list[PatientRecord] = [

    PatientRecord(
        patient_id  = "PT-0001",
        name        = "Ayesha Khan",
        cnic        = "35201-1234567-4",
        phone       = "+92-300-1234567",
        dob         = "1985-03-12",
        blood_group = "B+",
        allergies   = ["Penicillin", "Sulfa drugs"],
        conditions  = ["Hypertension", "Type 2 Diabetes"],
        appointments= [
            Appointment(date=_days_ago(420), department="General Medicine",
                        doctor="Dr. Sana Ahmed", time="10:00 AM", urgency="routine",
                        status="completed", notes="Annual checkup, BP elevated",
                        source="Manual", diagnoses=["Hypertension Stage 1"],
                        medicines=["Amlodipine 5mg", "Metformin 500mg"]),
            Appointment(date=_days_ago(290), department="Cardiology",
                        doctor="Dr. Farhan Mirza", time="09:30 AM", urgency="urgent",
                        status="completed", notes="Chest tightness, ECG performed",
                        source="AI Chat", diagnoses=["Hypertension Stage 2", "Possible angina"],
                        medicines=["Amlodipine 10mg", "Aspirin 75mg", "Metoprolol 50mg"]),
            Appointment(date=_days_ago(180), department="Endocrinology",
                        doctor="Dr. Lubna Shah", time="11:00 AM", urgency="routine",
                        status="completed", notes="HbA1c follow-up, 7.4%",
                        source="Manual", diagnoses=["Type 2 Diabetes - controlled"],
                        medicines=["Metformin 1000mg", "Sitagliptin 100mg"]),
            Appointment(date=_days_ago(90), department="Cardiology",
                        doctor="Dr. Farhan Mirza", time="10:00 AM", urgency="urgent",
                        status="completed", notes="BP 160/100, medication adjusted",
                        source="AI Chat", diagnoses=["Hypertension - uncontrolled"],
                        medicines=["Amlodipine 10mg", "Losartan 50mg", "Aspirin 75mg"]),
            Appointment(date=_days_ago(14), department="Cardiology",
                        doctor="Dr. Farhan Mirza", time="09:00 AM", urgency="routine",
                        status="completed", notes="BP stable at 130/85",
                        source="Prescription Scan", diagnoses=["Hypertension - controlled"],
                        medicines=["Amlodipine 10mg", "Losartan 50mg"]),
            Appointment(date=_days_ahead(21), department="Endocrinology",
                        doctor="Dr. Lubna Shah", time="11:30 AM", urgency="routine",
                        status="scheduled", notes="3-month diabetes review",
                        source="AI Chat", diagnoses=[], medicines=[]),
        ],
    ),

    PatientRecord(
        patient_id  = "PT-0002",
        name        = "Bilal Chaudhry",
        cnic        = "35202-9876543-1",
        phone       = "+92-321-9876543",
        dob         = "1972-07-28",
        blood_group = "O+",
        allergies   = ["NSAIDs"],
        conditions  = ["Chronic back pain", "Anxiety disorder"],
        appointments= [
            Appointment(date=_days_ago(500), department="Orthopedics",
                        doctor="Dr. Ali Hassan", time="02:00 PM", urgency="routine",
                        status="completed", notes="Lumbar disc herniation L4-L5",
                        source="Manual", diagnoses=["Disc herniation L4-L5"],
                        medicines=["Pregabalin 75mg", "Muscle relaxant"]),
            Appointment(date=_days_ago(350), department="Psychiatry",
                        doctor="Dr. Naveed Iqbal", time="03:00 PM", urgency="routine",
                        status="completed", notes="GAD-7 score 14, initiated CBT",
                        source="Manual", diagnoses=["Generalised Anxiety Disorder"],
                        medicines=["Escitalopram 10mg"]),
            Appointment(date=_days_ago(200), department="Orthopedics",
                        doctor="Dr. Ali Hassan", time="10:30 AM", urgency="urgent",
                        status="completed", notes="Acute flare, MRI ordered",
                        source="AI Chat", diagnoses=["Disc herniation - acute flare"],
                        medicines=["Pregabalin 150mg", "Tramadol 50mg"]),
            Appointment(date=_days_ago(60), department="Psychiatry",
                        doctor="Dr. Naveed Iqbal", time="04:00 PM", urgency="routine",
                        status="completed", notes="Improved. GAD-7 score 8",
                        source="Manual", diagnoses=["GAD - improving"],
                        medicines=["Escitalopram 20mg"]),
        ],
    ),

    PatientRecord(
        patient_id  = "PT-0003",
        name        = "Sara Malik",
        cnic        = "35203-5678901-2",
        phone       = "+92-333-5678901",
        dob         = "1995-11-05",
        blood_group = "A-",
        allergies   = [],
        conditions  = ["Asthma (mild persistent)"],
        appointments= [
            Appointment(date=_days_ago(600), department="General Medicine",
                        doctor="Dr. Sana Ahmed", time="09:00 AM", urgency="routine",
                        status="completed", notes="Wheezing, referred to pulmonology",
                        source="Manual", diagnoses=["Asthma - suspected"],
                        medicines=["Salbutamol inhaler PRN"]),
            Appointment(date=_days_ago(450), department="General Medicine",
                        doctor="Dr. Sana Ahmed", time="10:00 AM", urgency="urgent",
                        status="completed", notes="Asthma attack, nebulisation given",
                        source="Manual", diagnoses=["Acute asthma exacerbation"],
                        medicines=["Salbutamol nebuliser", "Prednisolone 30mg"]),
            Appointment(date=_days_ago(200), department="Dermatology",
                        doctor="Dr. Hina Baig", time="02:30 PM", urgency="routine",
                        status="completed", notes="Eczema on arms",
                        source="AI Chat", diagnoses=["Atopic dermatitis"],
                        medicines=["Hydrocortisone cream", "Cetirizine 10mg"]),
            Appointment(date=_days_ago(45), department="General Medicine",
                        doctor="Dr. Usman Ghani", time="11:00 AM", urgency="routine",
                        status="completed", notes="Annual review, asthma well controlled",
                        source="AI Chat", diagnoses=["Asthma - controlled"],
                        medicines=["Fluticasone/Salmeterol inhaler", "Salbutamol PRN"]),
        ],
    ),

    PatientRecord(
        patient_id  = "PT-0004",
        name        = "Omar Siddiqui",
        cnic        = "35204-1122334-5",
        phone       = "+92-345-1122334",
        dob         = "1988-02-14",
        blood_group = "AB+",
        allergies   = ["Contrast dye"],
        conditions  = ["Migraine"],
        appointments= [
            Appointment(date=_days_ago(380), department="Neurology",
                        doctor="Dr. Imran Sheikh", time="09:00 AM", urgency="urgent",
                        status="completed", notes="Severe headaches 3x/week, MRI brain normal",
                        source="Manual", diagnoses=["Migraine without aura"],
                        medicines=["Sumatriptan 50mg", "Topiramate 25mg"]),
            Appointment(date=_days_ago(180), department="Neurology",
                        doctor="Dr. Imran Sheikh", time="10:00 AM", urgency="routine",
                        status="completed", notes="Frequency reduced to 1x/week",
                        source="AI Chat", diagnoses=["Migraine - improving"],
                        medicines=["Sumatriptan 100mg", "Topiramate 50mg"]),
            Appointment(date=_days_ago(30), department="Ophthalmology",
                        doctor="Dr. Tariq Butt", time="03:00 PM", urgency="routine",
                        status="completed", notes="Visual aura check, acuity normal",
                        source="AI Chat", diagnoses=["Migraine with visual aura - query"],
                        medicines=["Topiramate 50mg"]),
        ],
    ),

    PatientRecord(
        patient_id  = "PT-0005",
        name        = "Fatima Zahra",
        cnic        = "35205-7788990-3",
        phone       = "+92-312-7788990",
        dob         = "2001-08-20",
        blood_group = "B-",
        allergies   = ["Latex"],
        conditions  = [],
        appointments= [
            Appointment(date=_days_ago(120), department="Gynecology",
                        doctor="Dr. Asma Jilani", time="11:00 AM", urgency="routine",
                        status="completed", notes="Irregular cycles, PCOS suspected",
                        source="Manual", diagnoses=["PCOS - query"],
                        medicines=["OCP", "Folic acid"]),
            Appointment(date=_days_ago(30), department="Gynecology",
                        doctor="Dr. Asma Jilani", time="10:00 AM", urgency="routine",
                        status="completed", notes="Ultrasound confirms PCOS",
                        source="AI Chat", diagnoses=["Polycystic Ovary Syndrome"],
                        medicines=["Metformin 500mg", "OCP", "Vitamin D"]),
            Appointment(date=_days_ahead(14), department="Endocrinology",
                        doctor="Dr. Lubna Shah", time="09:30 AM", urgency="routine",
                        status="scheduled", notes="Insulin resistance workup",
                        source="AI Chat", diagnoses=[], medicines=[]),
        ],
    ),
]


# ── In-memory store ────────────────────────────────────────────────────────────

_STORE: dict[str, PatientRecord] = {}

def _init_store() -> None:
    if _STORE:
        return
    for p in _SEED_PATIENTS:
        p.refresh_derived()
        _STORE[p.patient_id] = p

_init_store()


# ── Public API ─────────────────────────────────────────────────────────────────

def _normalise(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().strip())


def get_patient(name: str) -> Optional[PatientRecord]:
    """
    Exact + fuzzy name match. Returns the best matching patient or None.
    Case-insensitive; handles partial names ("Ayesha" matches "Ayesha Khan").
    """
    _init_store()
    target = _normalise(name)
    # Exact match first
    for p in _STORE.values():
        if _normalise(p.name) == target:
            return p
    # Partial match (first name or last name)
    for p in _STORE.values():
        parts = _normalise(p.name).split()
        if any(target == part for part in parts):
            return p
        if target in _normalise(p.name):
            return p
    return None


def search_patients(query: str) -> list[PatientRecord]:
    """Return all patients whose name contains the query string."""
    _init_store()
    q = _normalise(query)
    return [p for p in _STORE.values() if q in _normalise(p.name)]


def get_all_patients() -> list[PatientRecord]:
    _init_store()
    return list(_STORE.values())


def merge_booking(record: PatientRecord, booking: dict) -> PatientRecord:
    """
    Add a new appointment from a confirmed booking dict into a patient record.
    Parses diagnoses and medicines out of the Notes field if present.
    """
    # Extract medicines from Notes (Rx: ... pattern from prescription scanner)
    medicines: list[str] = []
    diagnoses: list[str] = []
    notes_str = booking.get("Notes", "") or ""
    if "Rx:" in notes_str:
        rx_part = notes_str.split("Rx:", 1)[1].split(";")[0]
        medicines = [m.strip() for m in rx_part.split(",") if m.strip()]
    if "Diagnosis:" in notes_str:
        diag_part = notes_str.split("Diagnosis:", 1)[1].split(";")[0]
        diagnoses = [diag_part.strip()]

    appt = Appointment(
        date       = booking.get("Date", ""),
        department = booking.get("Department", ""),
        doctor     = booking.get("Doctor", "TBD"),
        time       = booking.get("Time", "TBD"),
        urgency    = booking.get("Urgency", "Routine").lower(),
        status     = "scheduled",
        notes      = booking.get("Notes", "—"),
        source     = booking.get("Source", "AI Chat"),
        diagnoses  = diagnoses,
        medicines  = medicines,
        sn         = booking.get("S.No"),
    )

    record = deepcopy(record)
    record.appointments.append(appt)
    record.refresh_derived()
    _STORE[record.patient_id] = record
    return record


def upsert_from_booking(booking: dict) -> PatientRecord:
    """
    Find existing patient by name, create if not found, then merge booking.
    Called automatically after every confirmed booking.
    """
    _init_store()
    name = booking.get("Name", "")
    record = get_patient(name)

    if record is None:
        pid = f"PT-{len(_STORE)+1:04d}"
        record = PatientRecord(patient_id=pid, name=name)
        _STORE[pid] = record

    return merge_booking(record, booking)
