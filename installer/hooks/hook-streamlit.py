# installer/hooks/hook-streamlit.py
# Custom PyInstaller hook for Streamlit.
# Collects runtime data files that the auto-analyser misses.

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

# Collect all Streamlit submodules
hiddenimports = collect_submodules("streamlit")

# Collect static assets (HTML, JS, CSS, fonts)
datas = collect_data_files("streamlit", include_py_files=False)
