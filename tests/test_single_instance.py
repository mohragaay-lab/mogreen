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
    monkeypatch.setattr(M, "INSTANCE_PORT", 47999)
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
