"""19 Dec: crash, freeze and fatal-error reports go to the admin, with secrets removed."""

import threading
import time

from mogreen import app as A
from mogreen.crashreport import find_reports, scrub

LOG = """--- 2026-12-16 08:51:02 Mo Green v1.0.41 started
Windows fatal exception: code 0x8001010d

Thread 0x00001f2c (most recent call first):
  File "C:\\Users\\HP\\AppData\\Local\\Temp\\_MEI1\\webview\\x.py", line 10 in run
--- 2026-12-17T10:22:31+02:00 ARAB: robot holds 871 (bought today), account list shows 0.
--- Mo Green closed because of an error:
Traceback (most recent call last):
  File "run.py", line 25, in <module>
  File "C:\\Users\\HP\\AppData\\Local\\Temp\\_MEI1\\mogreen\\main.py", line 280, in main
NameError: name 'Path' is not defined

--- 2026-12-17T11:00:00+02:00 v1.0.55
Traceback (most recent call last):
  File "C:\\Users\\HP\\mogreen\\robot.py", line 300, in tick
KeyError: 'qty' token=abcdefabcdefabcdefabcdefabcdefabcdef1234
Timeout (0:03:00)!
Thread 0x000028c0 (most recent call first):
  File "C:\\Users\\HP\\mogreen\\broker.py", line 120 in _call
  File "C:\\Users\\HP\\mogreen\\robot.py", line 210 in tick

Thread 0x00001c6c (most recent call first):
  File "threading.py", line 300 in wait
"""


def test_finds_crashes_freezes_and_skips_notes():
    r = find_reports(LOG)
    kinds = [x["kind"] for x in r]
    assert kinds == ["startup", "crash", "hang"]
    assert r[0]["summary"].startswith("NameError: name 'Path' is not defined (main.py:280 in main)")
    assert r[1]["summary"].startswith("KeyError: 'qty'")
    assert r[2]["summary"] == "Froze for over 3 minutes at broker.py:120 in _call"
    assert all("abcdefabcdef" not in x["text"] and "Users\\HP" not in x["text"] for x in r)


def test_scrub():
    s = scrub('api_key="sk_live_123" Bearer abc.def password: hunter2 C:\\Users\\Mohamed\\x')
    assert "sk_live_123" not in s and "abc.def" not in s and "hunter2" not in s and "Mohamed" not in s


class FakeCloud:
    def __init__(self):
        self.crashes = []
        self.done = threading.Event()

    def crash(self, token, body):
        self.crashes.append(body)
        self.done.set()
        return {"ok": True}

    def status(self, token, body):
        return {"ok": True}


def test_app_sends_only_new_reports(tmp_path):
    cloud = FakeCloud()
    (tmp_path / "errors.log").write_text("--- old\nTraceback (most recent call last):\nValueError: old\n", "utf-8")
    api = A.Api(folder=tmp_path, cloud=cloud)
    api.profile["token"] = "t"
    api._send_crash_reports()  # first time: only remembers where the log ends
    assert cloud.crashes == []
    with open(tmp_path / "errors.log", "a", encoding="utf-8") as f:
        f.write(LOG)
    api._send_crash_reports()
    cloud.done.wait(2)
    time.sleep(0.1)
    assert [c["kind"] for c in cloud.crashes] == ["startup", "crash", "hang"]
    assert all(c["version"] for c in cloud.crashes)
    cloud.crashes.clear()
    api._send_crash_reports()  # nothing new
    time.sleep(0.1)
    assert cloud.crashes == []


def test_status_report_has_english_alerts_for_the_admin(tmp_path):
    api = A.Api(folder=tmp_path)
    api.profile["lang"] = "ar"
    api.robot.alert("unreachable", "red", "Robot paused: can't reach your broker.", "Details.")
    a = api.status_report()["alerts_admin"]
    assert a == [{"key": "unreachable", "level": "red", "title": "Robot paused: can't reach your broker.", "text": "Details."}]
