"""Opening Mo Green twice shows the first window instead of a second, blank one (and a second robot)."""
import time

from mogreen import main as M


class FakeWindow:
    def __init__(self):
        self.shown = 0

    def show(self):
        self.shown += 1

    def restore(self):
        pass


def test_second_copy_shows_first_window(monkeypatch):
    import socket
    with socket.socket() as t:
        t.bind(("127.0.0.1", 0))
        free = t.getsockname()[1]
    monkeypatch.setattr(M, "INSTANCE_PORT", free)
    first = M.claim_single_instance()
    assert first is not None
    w = FakeWindow()
    M.listen_for_show(first, w)
    assert M.claim_single_instance() is None  # the second copy steps aside...
    for _ in range(50):
        if w.shown:
            break
        time.sleep(0.05)
    assert w.shown == 1  # ...and the first window comes to the front
    first.close()


def test_window_only_sees_api_methods(tmp_path):
    """pywebview walks every public attribute; the window, broker and price data must not be among them."""
    from mogreen.app import Api
    from mogreen.main import screen_api
    api = Api(folder=tmp_path)
    api.window = object()
    js = screen_api(api)
    names = {n for n in dir(js) if not n.startswith("_")}
    assert {"get_state", "go_live", "stop", "health_check"} <= names
    assert not names & {"window", "broker", "history", "st", "robot", "updater", "cloud", "profile"}
    assert all(callable(getattr(js, n)) for n in names)


def test_start_runs_through_with_a_fake_window(monkeypatch, tmp_path):
    """16 Dec: a missing import crashed Mo Green at start. Run main() up to the window, with a fake webview."""
    import sys
    import types
    calls = {}

    class Ev:
        def __iadd__(self, f):
            return self

    class Win:
        def __init__(self):
            self.events = types.SimpleNamespace(closing=Ev(), loaded=Ev())

    wv = types.ModuleType("webview")
    wv.create_window = lambda *a, **k: (calls.setdefault("window", k), Win())[1]
    wv.start = lambda *a, **k: calls.setdefault("start", k)
    monkeypatch.setitem(sys.modules, "webview", wv)
    monkeypatch.setattr(M, "claim_single_instance", lambda: object())
    M.main()
    assert "storage_path" in calls["start"]
    assert not hasattr(calls["window"]["js_api"], "window")
