"""The "Check everything" button: every reason the robot could fail to trade, checked in one go.

Each check returns a row with a level (ok, info, warn, fail), a title and a plain
explanation, in English and Arabic. Nothing here places, changes or cancels an order:
it only reads from the internet, the broker and the robot's own memory.
"""

from __future__ import annotations

import socket
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from .broker import BrokerError
from .robot import KEY_LIFE_DAYS, is_trading_day, now_cairo, round_price

BROKER_HOST = "tradingapis.efghermesone.com"
INTERNET_HOSTS = (("1.1.1.1", 443), ("8.8.8.8", 443))
ORDER = {"fail": 0, "warn": 1, "info": 2, "ok": 3}


class Net:
    """The two network questions the checks ask. Tests replace this with a fake."""

    def tcp(self, host: str, port: int = 443, timeout: float = 5.0) -> bool:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    def server_time(self, url: str, timeout: float = 8.0) -> datetime | None:
        """The time on the broker's server, from its answer's Date header (UTC)."""
        try:
            req = urllib.request.Request(url, method="HEAD")
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
                d = r.headers.get("Date")
        except urllib.error.HTTPError as e:  # an error page still carries the server's clock
            d = e.headers.get("Date") if e.headers else None
        except Exception:  # noqa: BLE001
            return None
        try:
            return parsedate_to_datetime(d) if d else None
        except (TypeError, ValueError):
            return None


AR_DAYS = ["الاتنين", "التلات", "الأربع", "الخميس", "الجمعة", "السبت", "الحد"]


def _row(area, level, en_title, en_text, ar_title, ar_text) -> dict:
    return {"area": area, "level": level, "title": {"en": en_title, "ar": ar_title},
            "text": {"en": en_text, "ar": ar_text}}


def _egp(x: float) -> str:
    return f"{x:,.0f}"


def run(api, net: Net | None = None, now: datetime | None = None) -> list[dict]:
    net = net or Net()
    now = now or now_cairo()
    st = api.st.d
    settings, status = st["settings"], st["status"]
    rows: list[dict] = []
    add = rows.append
    tid = (api.profile.get("trading_id") or "").strip().lower()
    demo = tid == "demo"
    paper = bool(api.profile.get("paper"))

    # ------------------------------------------------------------ 1. internet and the broker's server
    reachable = True
    if demo:
        add(_row("connection", "info", "Demo mode", "Nothing real is traded, so connection checks are skipped.",
                 "وضع التجربة", "مفيش تداول حقيقي، فمش بنفحص الاتصال."))
    else:
        internet = any(net.tcp(h, p) for h, p in INTERNET_HOSTS)
        server = net.tcp(BROKER_HOST, 443)
        reachable = server
        if not internet and not server:
            add(_row("connection", "fail", "No internet",
                     "This PC isn't connected to the internet. The robot can't trade until it is.",
                     "مفيش إنترنت", "الجهاز مش متوصل بالإنترنت. الروبوت مش هيقدر يتداول لحد ما يتوصل."))
        elif not server:
            add(_row("connection", "fail", "Broker's trading server doesn't answer",
                     f"The internet works, but {BROKER_HOST} doesn't answer. It may be down for a while, "
                     "or a firewall or antivirus on this PC is blocking it.",
                     "سيرفر التداول بتاع شركة السمسرة مش بيرد",
                     f"الإنترنت شغال، بس {BROKER_HOST} مش بيرد. ممكن يكون واقف شوية، أو فيه برنامج حماية على الجهاز بيمنعه."))
        else:
            add(_row("connection", "ok", "Internet and broker's server", "Both answer.",
                     "الإنترنت وسيرفر شركة السمسرة", "الاتنين بيردوا."))

        # PC clock: every order is signed with the time, so a wrong clock gets orders refused.
        if server:
            srv = net.server_time(f"https://{BROKER_HOST}/")
            if srv is not None:
                off = abs((datetime.now(timezone.utc) - srv).total_seconds())
                if off > 300:
                    add(_row("connection", "fail", "This PC's clock is wrong",
                             f"It's {off/60:.0f} minutes off. Orders are signed with the time, so the broker may "
                             "refuse them. Fix it: Settings → Time & language → Set time automatically → Sync now.",
                             "ساعة الجهاز غلط",
                             f"متأخرة أو مقدّمة {off/60:.0f} دقيقة. الأوامر بتتمضي بالوقت، فشركة السمسرة ممكن ترفضها. "
                             "صلّحها: الإعدادات ← الوقت واللغة ← ضبط الوقت تلقائياً ← مزامنة الآن."))
                elif off > 60:
                    add(_row("connection", "warn", "This PC's clock is a little off",
                             f"It's {off:.0f} seconds off. Turn on \"Set time automatically\" in Windows settings.",
                             "ساعة الجهاز مش مظبوطة قوي",
                             f"فرق {off:.0f} ثانية. شغّل \"ضبط الوقت تلقائياً\" من إعدادات ويندوز."))
                else:
                    add(_row("connection", "ok", "PC clock", f"Correct (within {off:.0f} seconds).",
                             "ساعة الجهاز", f"مظبوطة (فرق {off:.0f} ثانية)."))

    # ------------------------------------------------------------ 2. login and API key
    broker = None
    if not tid:
        add(_row("account", "fail", "Not connected to your broker", "Enter your Trading ID and API key first.",
                 "مش متوصل بشركة السمسرة", "دخّل الـ Trading ID ومفتاح الـ API الأول."))
    elif not reachable:
        add(_row("account", "info", "Login not checked", "Needs the broker's server to answer first.",
                 "مافحصناش الدخول", "محتاج سيرفر شركة السمسرة يرد الأول."))
    elif not api._connect_saved():
        add(_row("account", "fail", "Couldn't log in to your broker",
                 "Your API key may be wrong or expired. Make a new key on younit.io and paste it in Mo Green.",
                 "مقدرش يدخل على حسابك", "ممكن مفتاح الـ API يكون غلط أو انتهى. اعمل مفتاح جديد على younit.io والصقه في Mo Green."))
    else:
        broker = api.broker
    cash = None
    if broker is not None:
        try:
            cash = float(broker.cash())
            mode_en = " (practice mode)" if paper else ""
            mode_ar = " (وضع التجربة)" if paper else ""
            add(_row("account", "ok", "Logged in to your broker" + mode_en, f"Cash in your account: EGP {_egp(cash)}.",
                     "داخل على حسابك" + mode_ar, f"الكاش في حسابك: {_egp(cash)} جنيه."))
        except BrokerError as e:
            broker = None
            if e.kind == "key":
                add(_row("account", "fail", "Your API key doesn't work",
                         "Make a new key on younit.io and paste it in Mo Green (Update key).",
                         "مفتاح الـ API مش شغال", "اعمل مفتاح جديد على younit.io والصقه في Mo Green (تحديث المفتاح)."))
            else:
                add(_row("account", "fail", "Couldn't read your account", f"The broker said: {str(e)[:200]}",
                         "مقدرش يقرا حسابك", f"شركة السمسرة قالت: {str(e)[:200]}"))

    kc = settings.get("key_created")
    if kc and not demo:
        left = KEY_LIFE_DAYS - (now.date() - date.fromisoformat(kc)).days
        if left <= 0:
            add(_row("account", "fail", "API key expired", "Make a new key on younit.io and paste it in Mo Green.",
                     "مفتاح الـ API انتهى", "اعمل مفتاح جديد على younit.io والصقه في Mo Green."))
        elif left <= 2:
            add(_row("account", "warn", f"API key expires in {left} day{'s' if left > 1 else ''}",
                     "Renew it now so the robot doesn't stop.",
                     f"مفتاح الـ API هينتهي خلال {left} يوم", "جدّده دلوقتي علشان الروبوت ميقفش."))
        else:
            add(_row("account", "ok", "API key", f"Valid for about {left} more days.",
                     "مفتاح الـ API", f"صالح حوالي {left} يوم كمان."))

    # ------------------------------------------------------------ 3. this PC's security chip
    if broker is not None and not demo and not paper:
        try:
            ds = broker.device_status()
        except BrokerError as e:
            ds = {"error": str(e)}
        if ds:
            chip, reg = ds.get("chip"), ds.get("status")
            dev_alert = st["alerts"].get("device")
            if ds.get("error"):
                add(_row("pc", "warn", "Couldn't check the security chip", ds["error"][:200],
                         "مقدرش يفحص شريحة الأمان", ds["error"][:200]))
            elif chip == "not_found":
                add(_row("pc", "fail", "No security chip (TPM) on this PC",
                         "EFG only accepts orders from a PC with a security chip. Use another PC.",
                         "مفيش شريحة أمان (TPM) في الجهاز ده", "EFG بتقبل الأوامر بس من جهاز فيه شريحة أمان. استخدم جهاز تاني."))
            elif chip == "no_permission":
                add(_row("pc", "fail", "Mo Green isn't allowed to use the security chip",
                         "Close Mo Green, then open it again. If it still fails, restart the PC.",
                         "Mo Green مش مسموح له يستخدم شريحة الأمان", "اقفل Mo Green وافتحه تاني. لو لسه، اعمل ريستارت للجهاز."))
            elif dev_alert:
                raw = dev_alert.get("text", "")
                detail = (raw.split("Details:", 1)[1] if "Details:" in raw else raw).strip()[:200]
                add(_row("pc", "fail", "The broker didn't accept this PC's security chip",
                         f"Run \"Mo Green PC check\" on this PC to see why, or try another PC. Error: {detail}",
                         "شركة السمسرة مقبلتش شريحة الأمان في الجهاز ده",
                         f"شغّل \"Mo Green PC check\" على الجهاز ده علشان تعرف السبب، أو جرّب جهاز تاني. الخطأ: {detail}"))
            elif reg == "enrolled":
                add(_row("pc", "ok", "This PC is registered for orders", "EFG accepted this PC's security chip.",
                         "الجهاز ده متسجّل للأوامر", "EFG قبلت شريحة الأمان في الجهاز ده."))
            elif reg == "pending_activation":
                add(_row("pc", "info", "This PC is almost registered",
                         "It finishes with the first real order. Nothing to do.",
                         "الجهاز قرب يتسجّل", "التسجيل بيخلص مع أول أمر حقيقي. مفيش حاجة تعملها."))
            else:
                add(_row("pc", "info", "This PC isn't registered for orders yet",
                         "It registers by itself at the first order: Windows asks for permission once. Click Yes.",
                         "الجهاز ده لسه مش متسجّل للأوامر", "بيتسجّل لوحده مع أول أمر: ويندوز هيطلب إذن مرة واحدة. دوس نعم."))

    # ------------------------------------------------------------ 4. the robot itself
    running = settings.get("running")
    pause = status.get("pause")
    in_hours = is_trading_day(now.date()) and (10, 0) <= (now.hour, now.minute) < (14, 30)
    if not settings.get("system"):
        add(_row("robot", "fail", "No system chosen", "Choose a trading system first.",
                 "مفيش نظام متختار", "اختار نظام تداول الأول."))
    elif not running:
        add(_row("robot", "warn", "The robot is stopped", "Press Start robot when you want it to trade.",
                 "الروبوت واقف", "دوس تشغيل الروبوت لما تحب يتداول."))
    elif pause:
        add(_row("robot", "fail", "The robot is paused",
                 "It can't reach your broker or the API key stopped working. See the red message on the home screen.",
                 "الروبوت متوقف مؤقتاً", "مش قادر يوصل لشركة السمسرة أو مفتاح الـ API وقف. شوف الرسالة الحمرا في الشاشة الرئيسية."))
    else:
        last = status.get("last_check")
        late = False
        if last and in_hours:
            try:
                late = (now - datetime.fromisoformat(last)).total_seconds() > 15 * 60
            except ValueError:
                late = False
        if late:
            add(_row("robot", "warn", "The robot hasn't checked in a while", f"Last check: {last[11:16]}. "
                     "Keep the PC awake and Mo Green open during market hours.",
                     "الروبوت مافحصش من فترة", f"آخر فحص: {last[11:16]}. خلي الجهاز صاحي وMo Green مفتوح في مواعيد البورصة."))
        else:
            add(_row("robot", "ok", "The robot is running", "It checks every 5 minutes during market hours.",
                     "الروبوت شغال", "بيفحص كل 5 دقايق في مواعيد البورصة."))
    if "crash" in st["alerts"]:
        add(_row("robot", "fail", "The robot hit an error", st["alerts"]["crash"].get("text", "")[:220],
                 "الروبوت حصل له خطأ", st["alerts"]["crash"].get("text", "")[:220]))

    # ------------------------------------------------------------ 5. market and prices
    if not is_trading_day(now.date()):
        add(_row("market", "info", "Market closed today", "The Egyptian Exchange trades Sunday to Thursday, 10:00–14:30.",
                 "البورصة مقفولة النهارده", "البورصة المصرية بتشتغل من الأحد للخميس، 10:00–14:30."))
    elif not in_hours:
        add(_row("market", "info", "Market closed now", "It opens 10:00–14:30 Cairo time. The robot trades 10:30–14:15.",
                 "البورصة مقفولة دلوقتي", "بتفتح من 10:00 لـ 14:30 بتوقيت القاهرة. الروبوت بيتداول من 10:30 لـ 14:15."))
    elif broker is not None:
        try:
            if broker.market_open():
                add(_row("market", "ok", "Market is open", "Orders can go in now.", "البورصة مفتوحة", "الأوامر ممكن تدخل دلوقتي."))
            else:
                add(_row("market", "info", "The broker says the market is closed today",
                         "It may be a public holiday or a market break.",
                         "شركة السمسرة بتقول البورصة مقفولة النهارده", "ممكن تكون أجازة رسمية أو توقف للسوق."))
        except BrokerError:
            pass
    dl = api.download
    if dl.get("running"):
        add(_row("market", "info", "Downloading prices", f"{dl.get('done', 0)} of {dl.get('total', 0)} stocks so far.",
                 "بينزّل الأسعار", f"{dl.get('done', 0)} من {dl.get('total', 0)} سهم لحد دلوقتي."))
    elif dl.get("error"):
        add(_row("market", "warn", "Couldn't download prices", "It tries again by itself. The robot plans only with fresh prices.",
                 "مقدرش ينزّل الأسعار", "هيحاول تاني لوحده. الروبوت بيعمل خطته بأسعار جديدة بس."))
    elif dl.get("finished_on") == str(now.date()):
        add(_row("market", "ok", "Prices are up to date", "Downloaded today.", "الأسعار محدّثة", "اتنزّلت النهارده."))
    elif not demo:
        add(_row("market", "warn", "Prices not updated today yet",
                 "The robot waits for fresh prices before it makes today's plan. It downloads them by itself.",
                 "الأسعار لسه متحدّثتش النهارده", "الروبوت بيستنى الأسعار الجديدة قبل ما يعمل خطة النهارده. بينزّلها لوحده."))

    # ------------------------------------------------------------ 6. money
    system = settings.get("system") or {}
    limit = float(settings.get("limit_egp") or 0)
    if cash is not None and system:
        sizing = system.get("sizing", {})
        min_trade = float(sizing.get("min_trade_egp", 0) or 0)
        invested = sum(p["qty"] * p["entry_price"] for p in st["positions"].values())
        if cash < max(min_trade, 1):
            add(_row("money", "warn", "Not enough cash for a new buy",
                     f"Your account has EGP {_egp(cash)}; the smallest buy is EGP {_egp(min_trade)}. "
                     "The robot keeps selling by your rules, but buys nothing new until you add money.",
                     "الكاش مش كفاية لشراء جديد",
                     f"حسابك فيه {_egp(cash)} جنيه، وأقل شراء {_egp(min_trade)} جنيه. الروبوت بيكمّل يبيع حسب قواعدك، "
                     "بس مش هيشتري جديد لحد ما تزوّد فلوس."))
        elif invested + cash < limit:
            add(_row("money", "info", "The robot uses less than your limit",
                     f"Your limit is EGP {_egp(limit)}, but your account has EGP {_egp(cash)} cash plus "
                     f"EGP {_egp(invested)} in the robot's stocks. Add money to use the full limit.",
                     "الروبوت بيستخدم أقل من حدّك",
                     f"حدّك {_egp(limit)} جنيه، بس حسابك فيه {_egp(cash)} جنيه كاش و{_egp(invested)} جنيه في أسهم الروبوت. "
                     "زوّد فلوس علشان يستخدم الحد كله."))
        else:
            add(_row("money", "ok", "Enough money", f"Cash EGP {_egp(cash)}, limit EGP {_egp(limit)}.",
                     "الفلوس كفاية", f"كاش {_egp(cash)} جنيه، والحد {_egp(limit)} جنيه."))

    # ------------------------------------------------------------ 7. the robot's stocks: can they be sold?
    hold = None
    if broker is not None:
        try:
            hold = broker.holdings()
        except BrokerError:
            hold = None
    if hold is not None:
        if not st["positions"]:
            add(_row("stocks", "info", "The robot holds no stocks right now", "", "الروبوت مش ماسك أسهم دلوقتي", ""))
        for sym, p in st["positions"].items():
            real = hold.get(sym)
            if real is None or real.qty <= 0:
                add(_row("stocks", "warn", f"{sym} isn't in your account",
                         "The robot will notice at its next check and stop managing it.",
                         f"{sym} مش في حسابك", "الروبوت هياخد باله في الفحص الجاي ويبطّل يديره."))
                continue
            if real.suspended:
                add(_row("stocks", "fail", f"{sym} is suspended by the exchange",
                         "No one can buy or sell it until trading resumes. The robot keeps trying.",
                         f"{sym} موقوف من البورصة", "محدش يقدر يشتري أو يبيع فيه لحد ما التداول يرجع. الروبوت بيفضل يحاول."))
                continue
            want = p["qty"]
            if p.get("intraday") and p.get("entry_date") == str(now.date()):
                add(_row("stocks", "ok", f"{sym}: {want:,} shares bought today, sold today with a same-day (T+0) sell",
                         "They show as not settled (T+2) at the broker; Intraday-list stocks can still be sold today.",
                         f"{sym}: {want:,} سهم اتشروا النهارده، هيتباعوا النهارده ببيع نفس الجلسة (T+0)",
                         "بيظهروا عند شركة السمسرة إنهم لسه متسوّوش (T+2)؛ أسهم قائمة نفس الجلسة ممكن تتباع النهارده."))
                continue
            if p.get("intraday") and p.get("kept_on") == str(now.date()):
                # Kept on purpose by the system's "keep the best" rule: not a problem, even if not settled yet.
                nxt = now.date() + timedelta(days=1)
                while not is_trading_day(nxt):
                    nxt += timedelta(days=1)
                day_en, day_ar = nxt.strftime("%A %d %b"), AR_DAYS[nxt.weekday()] + nxt.strftime(" %d/%m")
                add(_row("stocks", "ok", f"{sym}: {want:,} shares kept by your system's rule until the next session",
                         f"Your system keeps it today and sells it at the next session ({day_en}). "
                         "Nothing to do.",
                         f"{sym}: {want:,} سهم نظامك محتفظ بيهم لحد الجلسة الجاية",
                         f"نظامك محتفظ بيه النهارده وهيبيعه في الجلسة الجاية ({day_ar}). مفيش حاجة مطلوبة منك."))
                continue
            if real.sellable >= want:
                add(_row("stocks", "ok", f"{sym}: {want:,} shares can be sold", "",
                         f"{sym}: {want:,} سهم ممكن يتباعوا", ""))
                continue
            parts_en, parts_ar = [], []
            if real.unsettled:
                parts_en.append(f"{real.unsettled:,} not settled yet (shares bought recently can only be sold after "
                                "settlement, T+1 or T+2)")
                parts_ar.append(f"{real.unsettled:,} لسه متسوّوش (الأسهم اللي اتشرت قريب متتباعش غير بعد التسوية، T+1 أو T+2)")
            if real.frozen:
                parts_en.append(f"{real.frozen:,} frozen by the broker or the exchange")
                parts_ar.append(f"{real.frozen:,} مجمّدين من شركة السمسرة أو البورصة")
            if not parts_en:
                parts_en.append("the broker hasn't released the rest yet")
                parts_ar.append("شركة السمسرة لسه مفرجتش عن الباقي")
            add(_row("stocks", "warn", f"{sym}: only {real.sellable:,} of {want:,} shares can be sold now",
                     (lambda t: t[:1].upper() + t[1:])("; ".join(parts_en)) + ". The robot sells them once they're free.",
                     f"{sym}: {real.sellable:,} بس من {want:,} سهم ممكن يتباعوا دلوقتي",
                     "؛ ".join(parts_ar) + ". الروبوت هيبيعهم أول ما يتاحوا."))

    # ------------------------------------------------------------ 8. today's planned orders vs today's price limits
    plan = st.get("plan") or {}
    if broker is not None and plan.get("date") == str(now.date()):
        orders = system.get("orders", {})
        for b in plan.get("buys", []):
            if b.get("done"):
                continue
            sym = b["symbol"]
            try:
                q = broker.quote(sym)
            except BrokerError:
                continue
            px = round_price(b["signal_close"] * (1 + orders.get("buy_limit_pct_above_close", 1) / 100))
            if q.max_price and q.last >= q.max_price:
                add(_row("orders", "warn", f"Planned buy {sym}: at today's top price limit",
                         "No one is selling at the limit-up price, so the robot skips it.",
                         f"شراء {sym} المخطط: عند الحد الأعلى للسعر النهارده", "محدش بيبيع عند الحد الأعلى، فالروبوت هيتخطاه."))
            elif q.min_price and px < q.min_price:
                add(_row("orders", "warn", f"Planned buy {sym}: price fell far below the signal",
                         f"The robot's price (EGP {px:,.2f}) is under today's lowest allowed price "
                         f"(EGP {q.min_price:,.2f}), so it skips it.",
                         f"شراء {sym} المخطط: السعر نزل كتير تحت الإشارة",
                         f"سعر الروبوت ({px:,.2f} جنيه) أقل من أقل سعر مسموح النهارده ({q.min_price:,.2f} جنيه)، فهيتخطاه."))
            else:
                add(_row("orders", "ok", f"Planned buy {sym}",
                         f"Up to EGP {px:,.2f}; now EGP {q.last:,.2f}"
                         + (f" (allowed today EGP {q.min_price:,.2f}–{q.max_price:,.2f})." if q.max_price else "."),
                         f"شراء {sym} المخطط",
                         f"لحد {px:,.2f} جنيه؛ دلوقتي {q.last:,.2f} جنيه"
                         + (f" (المسموح النهارده {q.min_price:,.2f}–{q.max_price:,.2f} جنيه)." if q.max_price else ".")))
        for x in plan.get("sells", []):
            sym = x["symbol"]
            if sym not in st["positions"]:
                continue
            try:
                q = broker.quote(sym)
            except BrokerError:
                continue
            if q.min_price and q.last <= q.min_price:
                add(_row("orders", "warn", f"Planned sell {sym}: at today's lowest price limit",
                         "No one is buying at limit-down. The robot keeps trying, today and at the next open.",
                         f"بيع {sym} المخطط: عند الحد الأدنى للسعر النهارده",
                         "محدش بيشتري عند الحد الأدنى. الروبوت بيفضل يحاول، النهارده وأول الجلسة الجاية."))
    if system.get("timeframe") == "intraday":
        d = system.get("intraday") or {}
        day = st.get("day") or {}
        if day.get("date") == str(now.date()) and day.get("watch") is not None:
            n = len(day["watch"])
            add(_row("orders", "ok" if n else "warn", f"Day trading: following {n} stocks",
                     f"{day.get('buys', 0)} of {d.get('max_trades_per_day')} buys used today. "
                     f"Buys {d.get('first_entry')}–{d.get('last_entry')}, sells everything by {d.get('close_all')}.",
                     f"تداول في نفس الجلسة: بيتابع {n} سهم",
                     f"استخدم {day.get('buys', 0)} من {d.get('max_trades_per_day')} عمليات شراء النهارده. "
                     f"بيشتري {d.get('first_entry')}–{d.get('last_entry')}، وبيبيع كله قبل {d.get('close_all')}."))
        else:
            add(_row("orders", "info", "Day trading: today's stock list not picked yet",
                     f"It reads the exchange's Intraday (T+0) list and picks the stocks to follow before "
                     f"{d.get('first_entry', '10:30')}.",
                     "تداول في نفس الجلسة: لسه مختارش أسهم النهارده",
                     f"بيقرا قائمة التداول في نفس الجلسة من البورصة ويختار الأسهم قبل {d.get('first_entry', '10:30')}."))
    stuck = [o for o in st["orders"].values() if o.get("status") in ("unknown", "sending")]
    for o in stuck:
        add(_row("orders", "warn", f"{o['side'].title()} order for {o['symbol']}: waiting for the broker's answer",
                 "The connection dropped while sending. The robot checks with the broker before trying again, "
                 "so it never buys twice.",
                 f"أمر {'شراء' if o['side'] == 'buy' else 'بيع'} {o['symbol']}: مستني رد شركة السمسرة",
                 "الاتصال اتقطع وهو بيبعت. الروبوت بيتأكد مع شركة السمسرة قبل ما يحاول تاني، علشان ميشتريش مرتين."))

    rows.sort(key=lambda r: ORDER[r["level"]])
    return rows


def summary(rows: list[dict]) -> dict:
    n = {lvl: sum(1 for r in rows if r["level"] == lvl) for lvl in ORDER}
    if n["fail"]:
        return {"level": "fail", "en": (f"{n['fail']} problems stop" if n['fail'] > 1 else "1 problem stops") + " the robot from trading.",
                "ar": f"فيه {n['fail']} مشكلة بتمنع الروبوت من التداول."}
    if n["warn"]:
        return {"level": "warn", "en": f"The robot can trade, but {n['warn']} thing{'s' if n['warn'] > 1 else ''} need{'' if n['warn'] > 1 else 's'} a look.",
                "ar": f"الروبوت يقدر يتداول، بس فيه {n['warn']} حاجة محتاجة تبص عليها."}
    return {"level": "ok", "en": "Everything looks good.", "ar": "كل حاجة تمام."}
