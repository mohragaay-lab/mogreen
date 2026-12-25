"""25 Dec 2026: subscriptions. When the subscription (or the free week) has ended, a real-money robot
stops BUYING but keeps selling. Demo and practice mode are always free."""

from test_journeys import make_app, prices, settle, sign_up_and_start_demo  # noqa: F401  (fixtures)

PAST = "2020-01-01T00:00:00+00:00"
FUTURE = "2099-01-01T00:00:00+00:00"


def as_real(api):
    """Make the program believe it trades real money (the made-up broker stays underneath)."""
    api.profile.update(trading_id="12345", paper=False)


def buys_sent(api):
    return sum(1 for o in api.st["orders"].values() if o["side"] == "buy")


def test_demo_and_practice_are_free_even_after_expiry(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    api._store_sub({"state": "expired", "ends": PAST})
    info = api.sub_info()
    assert info["free_mode"] and not info["blocked"]
    api.profile.update(trading_id="12345", paper=True)
    assert api.sub_info()["mode"] == "practice" and not api.sub_info()["blocked"]


def test_no_trial_yet_is_not_blocked(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    as_real(api)
    api._store_sub({"state": "none", "ends": None})
    assert not api.sub_info()["blocked"]


def test_expired_stops_buying_but_keeps_selling(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    assert api.st["positions"]
    as_real(api)
    api._store_sub({"state": "active", "ends": PAST, "plan": "m1"})  # the saved end date has passed
    info = api.sub_info()
    assert info["state"] == "expired" and info["blocked"] and info["days_left"] == 0

    # selling still works while blocked: Stop + sell everything empties the account
    api.stop(True)
    assert settle(api, lambda: not api.st["positions"])
    assert settle(api, lambda: api.st["status"]["state"] == "stopped")
    assert api.robot.buys_blocked == "subscription"
    assert any("Subscription ended" in l["text"] for l in api.st["log"])

    # start again with an empty account: a fresh plan has buys, but none are sent
    assert api.go_live()["ok"]
    before = buys_sent(api)
    api.st["plan"] = None
    settle(api, lambda: False, checks=3)
    assert buys_sent(api) == before, "no new buys after the subscription ended"
    assert not api.st["positions"]


def test_renewing_starts_buying_again(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    as_real(api)
    api._store_sub({"state": "expired", "ends": PAST})
    api._safe_tick()
    assert api.robot.buys_blocked
    api._store_sub({"state": "active", "ends": FUTURE, "plan": "m12"})  # the admin activated a payment
    api._safe_tick()
    assert api.robot.buys_blocked is None
    assert any("buying again" in l["text"] for l in api.st["log"])
    assert api.sub_info()["state"] == "active" and api.sub_info()["days_left"] > 5


def test_status_report_answer_is_saved_and_logout_forgets_it(make_app):
    api = make_app()
    sign_up_and_start_demo(api)
    api._store_sub({"state": "trial", "ends": FUTURE, "trial_ends": FUTURE, "code": "MG-7"})
    assert api.get_state()["sub"]["code"] == "MG-7"
    api.stop(True)
    settle(api, lambda: api.st["status"]["state"] == "stopped")
    assert api.logout(False)["ok"]
    assert "sub" not in api.profile
