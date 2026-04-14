"""
desktop_config.py — MediReserve Pro (Desktop Variant)
Secure local configuration for the Windows standalone build.

Replaces .streamlit/secrets.toml with an encrypted config file stored in
the user's Windows AppData folder. The encryption key is derived from the
machine's unique hardware ID — so the config can't simply be copied to
another machine to extract keys.

Storage location:
  %APPDATA%\\MediReserve Pro\\config.enc   (Windows)
  ~/.config/medireserve/config.enc          (Linux/Mac fallback)

Usage:
  from desktop_config import get_config, set_config, has_config

  # First-run setup wizard calls:
  set_config({"ANTHROPIC_API_KEY": "sk-ant-..."})

  # Application reads:
  key = get_config("ANTHROPIC_API_KEY")

The config module falls back gracefully to st.secrets if running in
cloud/source mode, so the same codebase works for both variants.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import struct
import sys
from pathlib import Path
from typing import Any, Optional


# ── Config directory ───────────────────────────────────────────────────────────

def _config_dir() -> Path:
    system = platform.system()
    if system == "Windows":
        appdata = os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "MediReserve Pro"
    return Path.home() / ".config" / "medireserve"


def _config_path() -> Path:
    return _config_dir() / "config.enc"


# ── Machine ID (used as part of the encryption key) ───────────────────────────

def _machine_id() -> bytes:
    """
    Returns a stable bytes identifier for this machine.
    On Windows: reads MachineGuid from registry.
    Fallback: hostname + sys.prefix.
    """
    try:
        if platform.system() == "Windows":
            try:
                import winreg  # type: ignore[import]
                key = winreg.OpenKey(
                    winreg.HKEY_LOCAL_MACHINE,
                    r"SOFTWARE\Microsoft\Cryptography",
                )
                guid, _ = winreg.QueryValueEx(key, "MachineGuid")
                return guid.encode()
            except Exception:
                pass
    except Exception:
        pass
    return (platform.node() + sys.prefix).encode()


def _derive_key(salt: bytes) -> bytes:
    """Derive a 32-byte AES key from the machine ID + salt using PBKDF2."""
    return hashlib.pbkdf2_hmac(
        "sha256",
        _machine_id(),
        salt,
        iterations=100_000,
        dklen=32,
    )


# ── Encryption (AES-256-CBC via pycryptodome, XOR fallback) ───────────────────

def _encrypt(data: bytes, key: bytes) -> bytes:
    """
    Encrypts data with AES-256-CBC if pycryptodome is available,
    otherwise falls back to XOR with the key (adequate for local storage,
    not for transmission). Returns: 16-byte IV + ciphertext.
    """
    try:
        from Crypto.Cipher import AES  # pycryptodome
        from Crypto.Util.Padding import pad
        import secrets as _sec
        iv = _sec.token_bytes(16)
        cipher = AES.new(key, AES.MODE_CBC, iv)
        return iv + cipher.encrypt(pad(data, 16))
    except ImportError:
        # XOR fallback: repeat key to match data length
        extended = (key * ((len(data) // len(key)) + 1))[:len(data)]
        return bytes(a ^ b for a, b in zip(data, extended))


def _decrypt(data: bytes, key: bytes) -> bytes:
    try:
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import unpad
        iv, ct = data[:16], data[16:]
        cipher = AES.new(key, AES.MODE_CBC, iv)
        return unpad(cipher.decrypt(ct), 16)
    except ImportError:
        extended = (key * ((len(data) // len(key)) + 1))[:len(data)]
        return bytes(a ^ b for a, b in zip(data, extended))


# ── Public API ─────────────────────────────────────────────────────────────────

def has_config() -> bool:
    """True if a desktop config file exists."""
    return _config_path().exists()


def get_config(key: str, default: Any = None) -> Any:
    """
    Read a value from the encrypted desktop config.
    Falls back to st.secrets transparently when running in cloud mode.
    """
    # Cloud / source mode: use st.secrets
    if not _is_desktop_mode():
        try:
            import streamlit as st
            return st.secrets.get(key, default)
        except Exception:
            return default

    # Desktop mode: read from encrypted file
    if not _config_path().exists():
        return default
    try:
        raw   = _config_path().read_bytes()
        salt  = raw[:32]
        enc   = raw[32:]
        key_b = _derive_key(salt)
        plain = _decrypt(enc, key_b)
        cfg   = json.loads(plain.decode())
        return cfg.get(key, default)
    except Exception:
        return default


def set_config(settings: dict[str, str]) -> None:
    """
    Write settings to the encrypted desktop config file.
    Existing values not in `settings` are preserved.
    """
    _config_dir().mkdir(parents=True, exist_ok=True)

    # Merge with existing
    existing = _load_raw_config()
    existing.update(settings)

    import secrets as _sec
    salt  = _sec.token_bytes(32)
    key_b = _derive_key(salt)
    plain = json.dumps(existing).encode()
    enc   = _encrypt(plain, key_b)
    _config_path().write_bytes(salt + enc)


def _load_raw_config() -> dict:
    if not _config_path().exists():
        return {}
    try:
        raw   = _config_path().read_bytes()
        salt  = raw[:32]
        enc   = raw[32:]
        key_b = _derive_key(salt)
        return json.loads(_decrypt(enc, key_b).decode())
    except Exception:
        return {}


def _is_desktop_mode() -> bool:
    """True when running as a PyInstaller bundle."""
    return getattr(sys, "frozen", False)


# ── First-run setup wizard (Streamlit UI) ────────────────────────────────────

def render_setup_wizard() -> bool:
    """
    Shown on first launch when no config exists.
    Collects the Anthropic API key and saves it.
    Returns True once setup is complete (triggers st.rerun()).
    """
    import streamlit as st

    st.markdown("""
    <style>
      .setup-wrap { max-width: 480px; margin: 80px auto; }
      .setup-card { background: var(--color-background-primary);
                    border: 0.5px solid var(--color-border-secondary);
                    border-radius: 16px; padding: 32px; }
      .setup-logo { font-family: 'Space Grotesk', sans-serif; font-size: 26px;
                    font-weight: 800; color: #00C896; margin-bottom: 4px; }
      .setup-sub  { font-family: 'IBM Plex Mono', monospace; font-size: 10px;
                    color: #888; letter-spacing: 1.5px; margin-bottom: 28px; }
    </style>
    <div class="setup-wrap">
      <div class="setup-logo">MediReserve Pro</div>
      <div class="setup-sub">FIRST-TIME SETUP · DESKTOP EDITION</div>
      <div class="setup-card">
    """, unsafe_allow_html=True)

    st.markdown("### Welcome")
    st.markdown(
        "Before you begin, enter your **Anthropic API key** — this powers the AI booking "
        "assistant and prescription scanner. Your key is stored encrypted on this machine only."
    )

    api_key = st.text_input(
        "Anthropic API Key",
        type="password",
        placeholder="sk-ant-api03-...",
        help="Get your key at https://console.anthropic.com",
    )

    st.markdown(
        '<a href="https://console.anthropic.com" target="_blank" style="font-size:12px">'
        'Get your API key →</a>',
        unsafe_allow_html=True,
    )

    if st.button("Save & Launch", type="primary", use_container_width=True):
        if not api_key or not api_key.startswith("sk-"):
            st.error("Please enter a valid Anthropic API key (starts with 'sk-').")
        else:
            set_config({"ANTHROPIC_API_KEY": api_key})
            st.success("Configuration saved. Launching MediReserve Pro…")
            st.rerun()
            return True

    st.markdown("</div></div>", unsafe_allow_html=True)
    return False
