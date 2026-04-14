"""
launcher.py — MediReserve Pro Desktop
Windows launcher — PyInstaller entry point.
Finds a free port, starts Streamlit, opens the browser, shows a system tray icon.
"""
from __future__ import annotations
import os, socket, subprocess, sys, threading, time, webbrowser
from pathlib import Path

def _root():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent

def _free_port(start=8501, end=8599):
    for p in range(start, end+1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try: s.bind(("127.0.0.1", p)); return p
            except OSError: continue
    raise RuntimeError("No free port found in 8501-8599.")

def _wait(port, timeout=60.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1.0): return True
        except: time.sleep(0.3)
    return False

def _tray(port, stop):
    try:
        import pystray
        from PIL import Image, ImageDraw
        sz = 64
        img = Image.new("RGBA", (sz, sz), (0,0,0,0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([4,4,sz-5,sz-5], radius=12, fill=(0,180,130,255))
        p=12; lw=5; mx=sz//2; my=sz//2
        d.line([(p,sz-p),(p,p)], fill="white", width=lw)
        d.line([(p,p),(mx,my)],  fill="white", width=lw)
        d.line([(mx,my),(sz-p,p)], fill="white", width=lw)
        d.line([(sz-p,p),(sz-p,sz-p)], fill="white", width=lw)
        url = f"http://127.0.0.1:{port}"
        def on_open(i,_): webbrowser.open(url)
        def on_quit(i,_): i.stop(); stop.set()
        icon = pystray.Icon(
            "MediReserve Pro", img, "MediReserve Pro",
            pystray.Menu(
                pystray.MenuItem("Open MediReserve Pro", on_open, default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", on_quit)
            )
        )
        icon.run()
    except Exception:
        stop.wait()

def _fatal(msg):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, msg, "MediReserve Pro", 0x10)
    except Exception:
        print("FATAL:", msg, file=sys.stderr)
    sys.exit(1)

def main():
    root   = _root()
    app_py = root / "app.py"
    if not app_py.exists():
        _fatal(f"app.py not found at:\n{app_py}\n\nPlease reinstall MediReserve Pro.")

    try:
        port = _free_port()
    except RuntimeError as e:
        _fatal(str(e))

    cmd = [
        sys.executable, "-m", "streamlit", "run", str(app_py),
        "--server.port",              str(port),
        "--server.address",           "127.0.0.1",
        "--server.headless",          "true",
        "--server.fileWatcherType",   "none",
        "--browser.gatherUsageStats", "false",
        "--client.showErrorDetails",  "false",
    ]

    CREATE_NO_WINDOW = 0x08000000
    env = {**os.environ, "PYTHONPATH": str(root)}

    try:
        proc = subprocess.Popen(
            cmd, cwd=str(root), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=CREATE_NO_WINDOW
        )
    except Exception as e:
        _fatal(f"Could not start server:\n{e}")

    if not _wait(port):
        proc.terminate()
        try:
            _, err = proc.communicate(timeout=5)
            detail = err.decode(errors="replace")[:500]
        except Exception:
            detail = "(no details)"
        _fatal(
            f"MediReserve Pro did not start within 60 seconds.\n\n"
            f"Port: {port}\n\n"
            f"Error:\n{detail}\n\n"
            "Try running as Administrator."
        )

    webbrowser.open(f"http://127.0.0.1:{port}")

    stop = threading.Event()
    threading.Thread(target=_tray, args=(port, stop), daemon=True).start()
    try:
        stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        proc.terminate()
        try: proc.wait(timeout=8)
        except: proc.kill()

if __name__ == "__main__":
    main()
