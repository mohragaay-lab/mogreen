"""Start Mo Green: the window, the tray icon and the robot's clock."""

from __future__ import annotations

import sys
import threading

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


def tray(window, quit_event: threading.Event, api: Api):
    try:
        import pystray
        from PIL import Image
    except ImportError:
        return None
    img = Image.open(resource("ui/icon.png"))

    def show(icon=None, item=None):
        window.show()

    def quit_app(icon, item):
        running = api.st["settings"]["running"]
        if running:
            # Closing stops the robot: make that a conscious choice.
            if not window.create_confirmation_dialog(
                "Quit Mo Green?", "The robot will stop trading until you open Mo Green again."
            ):
                return
        quit_event.set()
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

    # Until the cloud service is set up (SETUP.md step 3), accounts stay on this PC only.
    cloud = None if "YOUR-ACCOUNT" in CLOUD_URL else Cloud(CLOUD_URL)
    api = Api(cloud=cloud, broker_factory=broker_factory)
    start_hidden = "--tray" in sys.argv
    window = webview.create_window(APP_NAME, str(resource("ui/index.html")), js_api=api,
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
        try:
            window.destroy()
        except Exception:  # noqa: BLE001
            pass

    api.quit_app = quit_app

    def started():
        set_autostart(True)
        tray(window, quit_event, api)
        threading.Thread(target=api.scheduler, args=(quit_event,), daemon=True).start()

    webview.start(started, debug="--debug" in sys.argv)


if __name__ == "__main__":
    main()
