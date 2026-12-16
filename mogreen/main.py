"""Start Mo Green: the window, the tray icon and the robot's clock."""

from __future__ import annotations

import sys
import os
import threading
import time
from pathlib import Path

from .app import APP_NAME, CLOUD_URL, Api, app_dir, resource
from .broker import EFGBroker


def broker_factory(trading_id, api_key, paper=False):
    """Trading ID "demo" = made-up prices for trying Mo Green without a broker key."""
    if trading_id.strip().lower() == "demo":
        from .demo import DemoBroker

        return DemoBroker(app_dir())
    return EFGBroker(trading_id, api_key, paper=paper)
from .cloud import Cloud


def set_autostart(enabled: bool = True) -> None:
    """Open Mo Green when Windows starts, so the robot keeps working after a restart."""
    if sys.platform != "win32":
        return
    import winreg
    from pathlib import Path

    if getattr(sys, "frozen", False):
        command = f'"{sys.executable}" --tray'
    else:  # running from the Python install: use pythonw so no black window opens
        exe = Path(sys.executable)
        pyw = exe.with_name("pythonw.exe") if exe.name.lower() == "python.exe" else exe
        run_py = Path(__file__).resolve().parent.parent / "run.py"
        command = f'"{pyw}" "{run_py}" --tray'

    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                         winreg.KEY_SET_VALUE)
    if enabled:
        winreg.SetValueEx(key, "MoGreen", 0, winreg.REG_SZ, command)
    else:
        try:
            winreg.DeleteValue(key, "MoGreen")
        except FileNotFoundError:
            pass
    winreg.CloseKey(key)


INSTANCE_PORT = 47815  # only one Mo Green at a time: a second copy shows the first one's window instead


def screen_api(api):
    """Only the Api's methods, for the window. pywebview walks every public attribute of the object it is
    given, and Api's include the window itself, the broker and price data; walking those froze the window
    at start (16 Dec: "Not Responding", Windows error 0x8001010d)."""
    class ScreenApi:
        pass

    js = ScreenApi()
    for name in dir(api):
        if name.startswith("_"):
            continue
        attr = getattr(type(api), name, None)
        if callable(attr) and not isinstance(attr, type):
            setattr(js, name, getattr(api, name))
    return js


def claim_single_instance():
    """Return a listening socket if this is the only Mo Green running, or None if another copy is.

    Two copies would show a blank window and, worse, run two robots on one account. So a second
    copy just asks the first to show its window, then closes.
    """
    import socket

    def bind():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind(("127.0.0.1", INSTANCE_PORT))
            s.listen(4)
            return s
        except OSError:
            s.close()
            return None

    s = bind()
    if s is None:
        answer = b""
        try:
            with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=3) as c:
                c.settimeout(8)
                c.sendall(b"show")
                answer = c.recv(16)
        except OSError:
            pass
        if answer.startswith(b"ok"):
            return None  # the running copy is fine and showed its window
        # The other copy is stuck (frozen window): close it, with its window processes, and start fresh.
        if not close_stuck_copy():
            return None
        for _ in range(20):
            s = bind()
            if s is not None:
                break
            time.sleep(0.5)
        if s is None:
            return None
    try:
        (app_dir() / "running.pid").write_text(str(os.getpid()))
    except OSError:
        pass
    return s


def close_stuck_copy() -> bool:
    """End a frozen Mo Green (only if the saved process really is Mo Green) and everything it started."""
    import subprocess

    try:
        pid = int((app_dir() / "running.pid").read_text().strip())
    except (OSError, ValueError):
        return False
    if pid == os.getpid() or sys.platform != "win32":
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=10, creationflags=flags).stdout.lower()
        if "mogreen" not in out:
            return False
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, timeout=15,
                       creationflags=flags)
        return True
    except Exception:  # noqa: BLE001
        return False


def bring_to_front(window) -> None:
    for step in (window.show, window.restore):
        try:
            step()
        except Exception:  # noqa: BLE001  older webview versions lack restore()
            pass


def listen_for_show(sock, window) -> None:
    def loop():
        while True:
            try:
                conn, _ = sock.accept()
                with conn:
                    conn.settimeout(3)
                    if conn.recv(16).startswith(b"show"):
                        # Answer only if the window really responds, so a new copy can tell a frozen one.
                        done = threading.Event()
                        threading.Thread(target=lambda: (bring_to_front(window), done.set()), daemon=True).start()
                        if done.wait(5):
                            conn.sendall(b"ok")
            except OSError:
                return

    threading.Thread(target=loop, daemon=True).start()


def tray(window, quit_event: threading.Event, api: Api):
    try:
        import pystray
        from PIL import Image
    except ImportError:
        return None
    img = Image.open(resource("ui/icon.png"))

    def show(icon=None, item=None):
        bring_to_front(window)

    def quit_app(icon, item):
        running = api.st["settings"]["running"]
        if running:
            # Closing stops the robot: make that a conscious choice.
            if not window.create_confirmation_dialog(
                "Quit Mo Green?", "The robot will stop trading until you open Mo Green again."
            ):
                return
        quit_event.set()
        api._wake.set()
        icon.stop()
        window.destroy()

    icon = pystray.Icon("MoGreen", img, APP_NAME, pystray.Menu(
        pystray.MenuItem("Open Mo Green", show, default=True),
        pystray.MenuItem("Quit", quit_app),
    ))
    threading.Thread(target=icon.run, daemon=True).start()
    return icon


def main() -> None:
    import webview

    instance = claim_single_instance()
    if instance is None:
        return  # Mo Green is already running: its window has been brought to the front

    # Until the cloud service is set up (SETUP.md step 3), accounts stay on this PC only.
    from .app import watchdog_arm
    from .version import VERSION
    import datetime as _dt

    try:
        with open(app_dir() / "errors.log", "a", encoding="utf-8") as f:
            f.write(f"--- {_dt.datetime.now():%Y-%m-%d %H:%M:%S} Mo Green v{VERSION} started\n")
    except OSError:
        pass
    watchdog_arm(app_dir(), 120)  # if starting up gets stuck, errors.log says where
    cloud = None if "YOUR-ACCOUNT" in CLOUD_URL else Cloud(CLOUD_URL)
    api = Api(cloud=cloud, broker_factory=broker_factory)
    start_hidden = "--tray" in sys.argv
    window = webview.create_window(APP_NAME, str(resource("ui/index.html")), js_api=screen_api(api),
                                   width=1100, height=760, min_size=(960, 680), hidden=start_hidden)
    api.window = window
    quit_event = threading.Event()

    def on_closing():
        # The close button hides the window; the robot keeps running in the tray.
        if not quit_event.is_set():
            window.hide()
            return False
        return True

    window.events.closing += on_closing

    def quit_app():
        # Used by the updater: close cleanly so the new version can replace this file.
        quit_event.set()
        api._wake.set()
        try:
            window.destroy()
        except Exception:  # noqa: BLE001
            pass

    api.quit_app = quit_app

    def started():
        set_autostart(True)
        listen_for_show(instance, window)
        icon = tray(window, quit_event, api)
        if start_hidden and icon is not None:  # started with Windows: say where it is
            def hello():
                try:
                    ar = api.profile.get("lang") == "ar"
                    icon.notify("Mo Green شغّال. دوس على الأيقونة الخضرا علشان تفتحه." if ar else
                                "Mo Green is running. Click the green icon to open it.", APP_NAME)
                except Exception:  # noqa: BLE001
                    pass
            threading.Timer(4, hello).start()
        # Start the robot only once the window is up. Connecting to the broker (which loads Windows'
        # certificates) while the window is still being created crashed Mo Green at start on 16 Dec
        # (Windows error 0x8001010d), so the two never overlap.
        ready = threading.Event()
        try:
            window.events.loaded += lambda *a: ready.set()
        except Exception:  # noqa: BLE001
            ready.set()

        def run_robot():
            ready.wait(30)
            time.sleep(3)
            api.scheduler(quit_event)

        threading.Thread(target=run_robot, daemon=True).start()

    # Its own browser folder for each start: a window process left behind by the last copy (or an update)
    # kept the shared folder locked, and the new window hung at start (16 Dec). Old folders are cleared.
    import shutil
    import tempfile

    base = Path(tempfile.gettempdir())
    for old in base.glob("mogreen-wv-*"):
        shutil.rmtree(old, ignore_errors=True)
    storage = tempfile.mkdtemp(prefix="mogreen-wv-")
    webview.start(started, debug="--debug" in sys.argv, storage_path=storage)


if __name__ == "__main__":
    main()
