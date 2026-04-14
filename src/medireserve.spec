# -*- mode: python ; coding: utf-8 -*-
# MediReserve Pro — PyInstaller spec
# Runs on GitHub Actions windows-latest (Windows Server 2022, Python 3.11)

import sys
from pathlib import Path
import streamlit as _st

ROOT    = Path(SPECPATH)
ST_PATH = Path(_st.__file__).parent

HIDDEN = [
    # Streamlit
    "streamlit","streamlit.runtime","streamlit.runtime.caching",
    "streamlit.runtime.scriptrunner","streamlit.runtime.state",
    "streamlit.web.cli","streamlit.web.server","streamlit.components.v1",
    "streamlit.runtime.uploaded_file_manager","streamlit.runtime.legacy_caching",
    "streamlit.runtime.metrics_util","streamlit.runtime.stats",
    # Anthropic / HTTP
    "anthropic","anthropic._models","httpx","httpcore","anyio","sniffio",
    "certifi","charset_normalizer","idna","urllib3",
    # Data
    "pandas","pandas._libs","pandas._libs.tslibs","pandas._libs.tslibs.timedeltas",
    "pandas._libs.tslibs.np_datetime","pandas._libs.tslibs.nattype",
    "openpyxl","xlsxwriter",
    # Image
    "PIL","PIL.Image","PIL.JpegImagePlugin","PIL.PngImagePlugin",
    "PIL.WebPImagePlugin","PIL.IcoImagePlugin",
    # Crypto / stdlib
    "hashlib","hmac","secrets",
    # App modules
    "auth","session","ai_engine","calendar_backend","patient_db",
    "timeline_ai","vision_engine","analytics_engine","whatsapp_engine",
    "supabase_db","desktop_config",
    "ui","ui.chat_page","ui.records_page","ui.scan_page","ui.sidebar",
    "ui.timeline_page","ui.login_page","ui.admin_page",
    "ui.analytics_page","ui.comms_page",
    # Packaging / altair (Streamlit dep)
    "altair","toolz","jinja2","markupsafe","packaging","importlib_metadata",
    "click","tornado","watchdog","rich","toml","tomli",
]

DATAS = [
    (str(ST_PATH / "static"),   "streamlit/static"),
    (str(ST_PATH / "runtime"),  "streamlit/runtime"),
    (str(ROOT / ".streamlit"),  ".streamlit"),
]

a = Analysis(
    [str(ROOT / "launcher.py")],
    pathex        = [str(ROOT)],
    binaries      = [],
    datas         = DATAS,
    hiddenimports = HIDDEN,
    hookspath     = [str(ROOT / ".." / "installer" / "hooks")],
    excludes      = [
        "matplotlib","scipy","sklearn","tensorflow","torch",
        "cv2","numba","notebook","IPython","pytest","test","tests",
        "tkinter","wx","PyQt5","PyQt6","PySide2","PySide6",
    ],
    noarchive = False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries = True,
    name             = "MediReserve Pro",
    debug            = False,
    strip            = False,
    upx              = False,
    console          = False,
    icon             = str(ROOT / ".." / "installer" / "assets" / "icon.ico"),
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip = False,
    upx   = False,
    name  = "MediReserve Pro",
)
