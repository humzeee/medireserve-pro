"""
auth.py — MediReserve Pro
Authentication & Role-Based Access Control.

Provides:
  - Secure password hashing (bcrypt via hashlib PBKDF2)
  - In-memory user store (swap for Supabase in production)
  - Role definitions: admin | receptionist | doctor | viewer
  - Permission gates per feature
  - Login / logout / session helpers
  - Audit log for auth events

Roles & permissions
-------------------
  admin        — full access: all pages, manage users, view audit log
  receptionist — chat, scanner, records, timeline  (cannot manage users)
  doctor       — timeline + records read-only      (cannot book or scan)
  viewer       — records read-only only            (demo / management)

Password policy
---------------
  Min 8 chars, at least one digit. Enforced at creation time.
  Passwords stored as PBKDF2-SHA256 hash + salt. Never in plaintext.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

import streamlit as st


# ── Role definitions ───────────────────────────────────────────────────────────

ROLES = ["admin", "receptionist", "doctor", "viewer"]

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "admin":        {"chat", "scan", "timeline", "records", "admin_panel", "manage_users"},
    "receptionist": {"chat", "scan", "timeline", "records"},
    "doctor":       {"timeline", "records"},
    "viewer":       {"records"},
}

ROLE_LABELS = {
    "admin":        "Administrator",
    "receptionist": "Receptionist",
    "doctor":       "Doctor",
    "viewer":       "View Only",
}

ROLE_COLORS = {
    "admin":        ("#fef2f2", "#991b1b"),
    "receptionist": ("#e8f2fd", "#185fa5"),
    "doctor":       ("#f0fdf4", "#166534"),
    "viewer":       ("#f5f5f4", "#57534e"),
}


# ── User model ─────────────────────────────────────────────────────────────────

@dataclass
class User:
    user_id:     str
    full_name:   str
    email:       str
    role:        str
    department:  Optional[str]    # scoped for doctor role; None = all
    is_active:   bool             = True
    created_at:  str              = field(default_factory=lambda: datetime.now().isoformat())
    last_login:  Optional[str]    = None
    _pw_hash:    str              = ""    # PBKDF2 hash
    _pw_salt:    str              = ""    # hex salt

    def check_password(self, password: str) -> bool:
        return _verify_password(password, self._pw_hash, self._pw_salt)

    def can(self, permission: str) -> bool:
        return permission in ROLE_PERMISSIONS.get(self.role, set())

    @property
    def initials(self) -> str:
        parts = self.full_name.strip().split()
        return (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else self.full_name[:2].upper()

    @property
    def avatar_color(self) -> str:
        colors = ["#0071E3", "#00C896", "#8B5CF6", "#F59E0B",
                  "#EF4444", "#10B981", "#EC4899", "#6366F1"]
        return colors[hash(self.user_id) % len(colors)]


# ── Password hashing (PBKDF2-SHA256) ──────────────────────────────────────────

def _hash_password(password: str) -> tuple[str, str]:
    """Returns (hash_hex, salt_hex)."""
    salt = secrets.token_hex(32)
    pw_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations=260_000,
    ).hex()
    return pw_hash, salt


def _verify_password(password: str, pw_hash: str, salt: str) -> bool:
    """Constant-time comparison to prevent timing attacks."""
    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations=260_000,
    ).hex()
    return hmac.compare_digest(candidate, pw_hash)


def _make_user(
    user_id: str,
    full_name: str,
    email: str,
    role: str,
    password: str,
    department: Optional[str] = None,
) -> User:
    pw_hash, salt = _hash_password(password)
    return User(
        user_id    = user_id,
        full_name  = full_name,
        email      = email,
        role       = role,
        department = department,
        _pw_hash   = pw_hash,
        _pw_salt   = salt,
    )


# ── Password policy ────────────────────────────────────────────────────────────

def validate_password(password: str) -> list[str]:
    """Returns a list of policy violations (empty = password is valid)."""
    errors = []
    if len(password) < 8:
        errors.append("At least 8 characters required.")
    if not re.search(r"\d", password):
        errors.append("At least one number required.")
    if not re.search(r"[A-Za-z]", password):
        errors.append("At least one letter required.")
    return errors


# ── Seed user store ────────────────────────────────────────────────────────────
# In production: replace with Supabase auth.users + profiles table.
# Default passwords shown — force change on first login in production.

_USERS: dict[str, User] = {}

def _init_users() -> None:
    if _USERS:
        return
    seed = [
        ("USR-001", "Dr. Sarah Admin",    "admin@medireserve.pk",        "admin",        "Admin1234",     None),
        ("USR-002", "Zara Ahmed",          "zara@medireserve.pk",         "receptionist", "Recept1234",    None),
        ("USR-003", "Kamran Javed",        "kamran@medireserve.pk",       "receptionist", "Recept5678",    None),
        ("USR-004", "Dr. Farhan Mirza",    "farhan@medireserve.pk",       "doctor",       "Doctor1234",    "Cardiology"),
        ("USR-005", "Dr. Imran Sheikh",    "imran@medireserve.pk",        "doctor",       "Doctor5678",    "Neurology"),
        ("USR-006", "Management View",     "mgmt@medireserve.pk",         "viewer",       "Viewer1234",    None),
    ]
    for args in seed:
        user = _make_user(*args)
        _USERS[user.email] = user

_init_users()


# ── Auth store API ─────────────────────────────────────────────────────────────

def authenticate(email: str, password: str) -> Optional[User]:
    """Returns User on success, None on failure. Always constant-time."""
    _init_users()
    user = _USERS.get(email.strip().lower())
    if user is None:
        # Dummy hash to prevent timing oracle (email enumeration)
        _verify_password(password, "0" * 64, "0" * 64)
        return None
    if not user.is_active:
        return None
    if not user.check_password(password):
        return None
    user.last_login = datetime.now().isoformat()
    return user


def get_all_users() -> list[User]:
    _init_users()
    return list(_USERS.values())


def get_user(email: str) -> Optional[User]:
    _init_users()
    return _USERS.get(email.lower())


def create_user(
    full_name: str,
    email: str,
    role: str,
    password: str,
    department: Optional[str] = None,
    created_by: Optional[str] = None,
) -> tuple[bool, str]:
    """
    Create a new user account.
    Returns (success, message).
    """
    _init_users()
    email = email.strip().lower()

    if not email or "@" not in email:
        return False, "Invalid email address."
    if email in _USERS:
        return False, "An account with that email already exists."
    if role not in ROLES:
        return False, f"Invalid role. Must be one of: {', '.join(ROLES)}"

    violations = validate_password(password)
    if violations:
        return False, " ".join(violations)

    uid = f"USR-{len(_USERS)+1:03d}"
    user = _make_user(uid, full_name.strip(), email, role, password, department)
    _USERS[email] = user

    _log_auth_event("USER_CREATED", email, actor=created_by,
                    detail=f"role={role}, dept={department}")
    return True, f"Account created for {full_name}."


def update_user(
    email: str,
    updates: dict,
    updated_by: Optional[str] = None,
) -> tuple[bool, str]:
    """
    Update user fields. Supports: full_name, role, department, is_active.
    Password changes go through change_password().
    """
    _init_users()
    user = _USERS.get(email.lower())
    if not user:
        return False, "User not found."

    allowed = {"full_name", "role", "department", "is_active"}
    for key, val in updates.items():
        if key in allowed:
            setattr(user, key, val)

    _log_auth_event("USER_UPDATED", email, actor=updated_by,
                    detail=str(updates))
    return True, "Account updated."


def change_password(
    email: str,
    new_password: str,
    changed_by: Optional[str] = None,
) -> tuple[bool, str]:
    """Change a user's password with policy validation."""
    _init_users()
    user = _USERS.get(email.lower())
    if not user:
        return False, "User not found."
    violations = validate_password(new_password)
    if violations:
        return False, " ".join(violations)
    pw_hash, salt = _hash_password(new_password)
    user._pw_hash = pw_hash
    user._pw_salt = salt
    _log_auth_event("PASSWORD_CHANGED", email, actor=changed_by)
    return True, "Password updated successfully."


def deactivate_user(email: str, by: str) -> tuple[bool, str]:
    user = _USERS.get(email.lower())
    if not user:
        return False, "User not found."
    user.is_active = False
    _log_auth_event("USER_DEACTIVATED", email, actor=by)
    return True, f"{user.full_name} deactivated."


# ── Auth event log ─────────────────────────────────────────────────────────────

_AUTH_LOG: list[dict] = []

def _log_auth_event(
    event: str,
    target_email: str,
    actor: Optional[str] = None,
    detail: str = "",
) -> None:
    _AUTH_LOG.append({
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "event":     event,
        "target":    target_email,
        "actor":     actor or "system",
        "detail":    detail,
    })

def get_auth_log(limit: int = 100) -> list[dict]:
    return list(reversed(_AUTH_LOG))[:limit]


# ── Streamlit session helpers ──────────────────────────────────────────────────

AUTH_KEY     = "_auth_user"          # stores User object in session
AUTH_CHECKED = "_auth_checked"       # prevents re-checking on every rerun

def is_logged_in() -> bool:
    return st.session_state.get(AUTH_KEY) is not None

def current_user() -> Optional[User]:
    return st.session_state.get(AUTH_KEY)

def login_user(user: User) -> None:
    st.session_state[AUTH_KEY]     = user
    st.session_state[AUTH_CHECKED] = True
    _log_auth_event("LOGIN", user.email)

def logout_user() -> None:
    user = current_user()
    if user:
        _log_auth_event("LOGOUT", user.email)
    # Clear all session state except auth log
    keys_to_clear = [k for k in st.session_state.keys()]
    for k in keys_to_clear:
        del st.session_state[k]

def require_permission(permission: str) -> bool:
    """
    Returns True if current user has the permission.
    Shows an error and returns False if not.
    """
    user = current_user()
    if not user or not user.can(permission):
        st.error("You don't have permission to access this page.", icon="🔒")
        return False
    return True
