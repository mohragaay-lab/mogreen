"""Arabic versions of everything the robot writes. The robot writes English; the
screens show Arabic by matching each English message to its pattern here."""

from __future__ import annotations

import re

S = r"(?P<sym>[A-Z0-9]+)"
N = r"(?P<n>[\d,.]+)"

REASONS = [
    (r"buy signal \(retry\)", "إشارة شراء (محاولة تانية)"),
    (r"buy signal", "إشارة شراء"),
    (r"sell signal", "إشارة بيع"),
    (r"sell rule", "قاعدة البيع"),
    (r"stop loss \((?P<n>[\d.]+)%\)", "وقف الخسارة ({n}%)"),
    (r"take profit \((?P<n>[\d.]+)%\)", "جني الأرباح ({n}%)"),
    (r"held (?P<n>\d+) days", "احتفظ بيه {n} يوم"),
    (r"market is in a downtrend", "السوق في اتجاه هابط"),
    (r"you stopped the robot", "إنت وقفت الروبوت"),
    (r"day-trading buy rule", "قاعدة الشراء (تداول في نفس الجلسة)"),
    (r"day trading: sell everything by (?P<t>[\d:]+)", "تداول في نفس الجلسة: بيع كل حاجة قبل {t}"),
    (r"day trade left from a previous day", "صفقة يومية فضلت من يوم قبل كده"),
    (r"held (?P<m>\d+) minutes", "عدّى {m} دقيقة من الشراء"),
    (r"bought at the last session: next-day \(T\+1\) sell", "اتشرى في الجلسة اللي فاتت: بيع اليوم التالي (T+1)"),
]

PATTERNS = [
    (r"Subscription ended: no new buys\. The robot still sells by your rules\.",
     "الاشتراك خلص: مفيش شراء جديد. الروبوت لسه بيبيع بقواعدك."),
    (r"Subscription active: buying again\.", "الاشتراك اتفعّل: الروبوت رجع يشتري."),
    (r"Robot started\.", "الروبوت اشتغل."),
    (r"Stopping: selling everything first\.", "بيقف: هيبيع كل حاجة الأول."),
    (r"Robot stopped\. Your stocks stay in your account\.", "الروبوت وقف. أسهمك فاضلة في حسابك."),
    (r"System changed to (?P<name>.+)\.", "النظام اتغيّر لـ {name}."),
    (r"Money limit changed from EGP (?P<a>[\d,]+) to EGP (?P<b>[\d,]+)\.", "حد الفلوس اتغيّر من {a} جنيه لـ {b} جنيه."),
    (r"Robot was offline (?P<a>[\d:]+)–(?P<b>[\d:]+)\. Checking your positions now\.",
     "الروبوت كان مقفول من {a} لـ {b}. بيراجع أسهمك دلوقتي."),
    (r"Market closed today\.", "البورصة مقفولة النهارده."),
    (r"Trading has ended for today\.", "التداول خلص النهارده."),
    (r"Your API key stopped working\.", "مفتاح الـ API وقف."),
    (r"Make a new key on younit\.io and paste it here\. Nothing trades until then\.",
     "اعمل مفتاح جديد على younit.io والصقه هنا. مفيش تداول لحد ما تعمل كده."),
    (r"Make a new key on younit\.io and paste it here\.", "اعمل مفتاح جديد على younit.io والصقه هنا."),
    (r"Paused: the API key stopped working\.", "متوقف مؤقتاً: مفتاح الـ API وقف."),
    (r"Robot paused: can't reach your broker\.", "الروبوت متوقف مؤقتاً: مش قادر يوصل لشركة السمسرة."),
    (r"No new buys until it's back\. It keeps trying to sell\.", "مفيش شراء جديد لحد ما يرجع. بيفضل يحاول يبيع."),
    (r"Paused: couldn't reach your broker\.", "متوقف مؤقتاً: مقدرش يوصل لشركة السمسرة."),
    (r"Broker said: (?P<x>.+)", "شركة السمسرة قالت: {x}"),
    (r"Back online \(offline since (?P<x>.+)\)\. Checked your positions\.", "رجع أونلاين (كان مقطوع من {x}). راجع أسهمك."),
    (r"Your API key has expired\.", "مفتاح الـ API انتهى."),
    (r"Your API key expires in (?P<n>\d+) days?\.", "مفتاح الـ API هينتهي خلال {n} يوم."),
    (r"Renew it now so the robot doesn't stop\. It takes 1 minute\.", "جدّده دلوقتي علشان الروبوت ميقفش. بياخد دقيقة."),
    (r"(?P<side>Buy|Sell) " + S + r" rejected by the broker\.", "{side_ar} {sym} اترفض من شركة السمسرة."),
    (S + r" is suspended\.", "{sym} موقوف عن التداول."),
    (r"The robot can't sell it until trading resumes, and won't buy more\.",
     "الروبوت مش هيقدر يبيعه لحد ما التداول يرجع، ومش هيشتري منه تاني."),
    (S + r" sold by you \(no longer in your account\)\.", "إنت بعت {sym} (مبقاش في حسابك)."),
    (S + r": you have fewer shares than the robot bought\. Now managing (?P<n>\d+)\.",
     "{sym}: عندك أسهم أقل من اللي الروبوت اشتراها. بيدير {n} بس دلوقتي."),
    (r"More " + S + r" shares than the robot bought\.", "أسهم {sym} أكتر من اللي الروبوت اشتراها."),
    (r"The robot only manages its own shares\. The extra ones are yours\.", "الروبوت بيدير أسهمه بس. الزيادة بتاعتك."),
    (r"Checked with the broker: your (?P<side>buy|sell) order for " + S + r" did go through\.",
     "اتأكد مع شركة السمسرة: أمر {side_ar} {sym} اتنفّذ فعلاً."),
    (r"Checked with the broker: bought (?P<n>\d+) " + S + r"\.", "اتأكد مع شركة السمسرة: اشترى {n} {sym}."),
    (r"Checked with the broker: the (?P<side>buy|sell) order for " + S + r" didn't go through\.",
     "اتأكد مع شركة السمسرة: أمر {side_ar} {sym} متنفذش."),
    (r"(?P<side>Buy|Sell) order for " + S + r" didn't get a clear answer from the broker: (?P<e>.+)",
     "أمر {side_ar} {sym} ما وصلوش رد واضح من شركة السمسرة: {e}"),
    (r"Placed order: (?P<side>buy|sell) (?P<n>\d+) " + S + r" at up to EGP (?P<p>[\d,.]+)\. Waiting for it to fill\.",
     "حط أمر {side_ar} {n} {sym} بسعر لحد {p} جنيه. مستني يتنفّذ."),
    (r"Bought (?P<n>\d+) " + S + r" at EGP (?P<p>[\d,.]+)\. Your rule: (?P<r>.+)\.",
     "اشترى {n} {sym} بسعر {p} جنيه. قاعدتك: {r}."),
    (r"Sold (?P<n>\d+) " + S + r" at EGP (?P<p>[\d,.]+), (?P<g>[+−]EGP [\d,]+)\. Your rule: (?P<r>.+)\.",
     "باع {n} {sym} بسعر {p} جنيه، {g}. قاعدتك: {r}."),
    (r"No price history yet\. Waiting for the download\.", "لسه مفيش أسعار قديمة. مستني التنزيل."),
    (r"Price history is out of date\. Waiting for the update before trading\.", "الأسعار القديمة مش محدّثة. مستني التحديث قبل التداول."),
    (r"Waiting: market is in a downtrend\.", "مستني: السوق في اتجاه هابط."),
    (r"Your system keeps cash until the market turns up\.", "نظامك بيقعد كاش لحد ما السوق يطلع."),
    (r"Skipped " + S + r": no free slot \(already holding (?P<n>\d+) stocks\)\.",
     "اتخطى {sym}: مفيش مكان (معاه {n} أسهم بالفعل)."),
    (r"Also matched your rules, but all (?P<n>\d+) slots are taken: (?P<list>.+)\.",
     "كمان طابقوا قواعدك، بس الأماكن ({n}) كلها محجوزة: {list}."),
    (r"Today's plan: sell (?P<a>\d+), buy (?P<b>\d+)\.", "خطة النهارده: بيع {a}، شراء {b}."),
    (r"Day trading today: following (?P<n>\d+) stocks from the Intraday list \((?P<m>\d+) stocks\): (?P<list>.+)\.",
     "تداول في نفس الجلسة النهارده: بيتابع {n} سهم من قائمة التداول في نفس الجلسة ({m} سهم): {list}."),
    (r"Day trading today: no stock on the Intraday list passes your rules\.",
     "تداول في نفس الجلسة النهارده: مفيش سهم في القائمة بيعدّي قواعدك."),
    (r"Day trading: your market filter says no buys today\.", "تداول في نفس الجلسة: فلتر السوق بتاعك بيقول مفيش شراء النهارده."),
    (r"Money limit is now EGP (?P<n>[\d,]+) \(profit added\)\.", "حد الفلوس بقى {n} جنيه (اتضاف المكسب)."),
    (r"Money limit is now EGP (?P<n>[\d,]+) \(loss taken off\)\.", "حد الفلوس بقى {n} جنيه (اتخصمت الخسارة)."),
    (r"Keeping (?P<keep>.+?) \(highest (?P<by>average volume|average traded value|% change) over (?P<d>\d+) days\) until the next session; selling (?P<rest>.+)\.",
     "هحتفظ بـ {keep} (الأعلى في {by} آخر {d} يوم) للجلسة الجاية؛ وهبيع {rest}."),
    (r"Keeping (?P<keep>.+?) \(highest (?P<by>average volume|average traded value|% change) over (?P<d>\d+) days\) until the next session\.",
     "هحتفظ بـ {keep} (الأعلى في {by} آخر {d} يوم) للجلسة الجاية."),
    (r"Day trading: reached (?P<n>\d+) buys today\. No more buys\.", "تداول في نفس الجلسة: وصل لـ {n} عمليات شراء النهارده. مفيش شراء تاني."),
    (r"Couldn't read today's Intraday \(T\+0\) list from the broker\. Trying again in a minute\.",
     "مقدرش يقرا قائمة التداول في نفس الجلسة من شركة السمسرة. هيحاول تاني بعد دقيقة."),
    (r"Cancelled (?P<side>buy|sell) " + S + r": didn't fill in two candles; not chasing the price\.",
     "اتلغى أمر {side_ar} {sym}: متنفّذش في شمعتين؛ مش هيجري ورا السعر."),
    (r"Cancelled (?P<side>buy|sell) " + S + r": re-pricing to sell before the close\.",
     "اتلغى أمر {side_ar} {sym}: بيغيّر السعر علشان يبيع قبل الإقفال."),
    (r"Cancelled (?P<side>buy|sell) " + S + r": no new buys after (?P<t>[\d:]+)\.",
     "اتلغى أمر {side_ar} {sym}: مفيش شراء جديد بعد {t}."),
    (r"Cancelled (?P<side>buy|sell) " + S + r": market closing\.", "اتلغى أمر {side_ar} {sym}: البورصة بتقفل."),
    (r"Took back (?P<q>\d+) " + S + r" bought today; it will be sold today\.", "رجّع {q} {sym} اتشروا النهارده؛ هيتباعوا النهارده."),
    (r"Couldn't sell " + S + r" before the close\. Will sell it at the next session\.",
     "مقدرش يبيع {sym} قبل الإقفال. هيبيعه في الجلسة الجاية."),
    (r"Skipped " + S + r": not enough cash or room under your limit\.", "اتخطى {sym}: الكاش أو المساحة تحت حدّك مش كفاية."),
    (r"No new buys until it's back\. It keeps trying to sell\. Last try (?P<t>\d\d:\d\d); it tries again every 5 minutes\.",
     "مفيش شراء جديد لحد ما يرجع. بيفضل يحاول يبيع. آخر محاولة {t}؛ بيحاول تاني كل 5 دقايق."),
    (r"Your broker stopped accepting Mo Green's login\. This usually means the same account logged in on another device \(your broker's app or website\): only one login can be active at a time\. Close the broker's app or website; Mo Green logs in again by itself(?: \(support ID (?P<sid>[0-9]+)\))?\. Last try (?P<t>\d\d:\d\d); it tries again every 5 minutes\.",
     "شركة السمسرة بطّلت تقبل دخول Mo Green. ده غالبًا معناه إن نفس الحساب اتفتح على جهاز تاني (تطبيق أو موقع شركة السمسرة): مسموح بدخول واحد بس في نفس الوقت. اقفل التطبيق أو الموقع؛ Mo Green هيدخل تاني لوحده{sid}. آخر محاولة {t}؛ بيحاول تاني كل 5 دقايق."),
    (r"Logging in to your broker again\.", "بيدخل على حساب شركة السمسرة تاني."),
    (r"Your account is registered on another PC\.", "حسابك متسجّل على جهاز تاني."),
    (r"EFG allows orders from one PC per account\. On the EFG Hermes ONE website: Account → Trading → Younit API Key → enrolled devices, revoke the old PC\. The next order registers this one\.",
     "EFG بتسمح بالأوامر من جهاز واحد لكل حساب. على موقع EFG Hermes ONE: الحساب ← التداول ← Younit API Key ← الأجهزة المسجّلة، الغي الجهاز القديم. أول أمر جاي هيسجّل الجهاز ده."),
    (r"Checked with the broker: the (?P<side>buy|sell) order for " + S + r" is closed \((?P<a>\d+) of (?P<b>\d+) done\)\.",
     "اتأكد مع شركة السمسرة: أمر {sym} اتقفل ({a} من {b} اتنفّذ)."),
    (r"Skipped " + S + r": not enough cash\.", "اتخطى {sym}: الكاش مش كفاية."),
    (r"Skipped " + S + r": amount too small\.", "اتخطى {sym}: المبلغ صغير قوي."),
    (r"Skipped " + S + r": at limit-up\.", "اتخطى {sym}: عند الحد الأعلى للسعر."),
    (r"Skipped " + S + r": price fell far below the signal\.", "اتخطى {sym}: السعر نزل كتير تحت الإشارة."),
    (r"(?P<side>Buy|Sell) " + S + r" rejected: (?P<x>.+)", "{side_ar} {sym} اترفض: {x}"),
    (r"Trying to sell " + S + r": not done yet\.", "بيحاول يبيع {sym}: لسه متمش."),
    (r"Can't sell " + S + r" yet: (?P<n>\d+) shares aren't settled \(T\+1/T\+2\)\. Tries again at the next check\.",
     "مش قادر يبيع {sym} لسه: {n} سهم لسه متسوّوش (T+1/T+2). هيحاول تاني في الفحص الجاي."),
    (r"Can't sell " + S + r" yet: (?P<n>\d+) shares are frozen by the broker\. Tries again at the next check\.",
     "مش قادر يبيع {sym} لسه: {n} سهم مجمّدين من شركة السمسرة. هيحاول تاني في الفحص الجاي."),
    (r"Can't sell " + S + r" yet: the broker hasn't released the shares\. Tries again at the next check\.",
     "مش قادر يبيع {sym} لسه: شركة السمسرة لسه مفرجتش عن الأسهم. هيحاول تاني في الفحص الجاي."),
    (r"It's at limit-down\. The robot keeps trying, and tries again at the next open\.",
     "السهم عند الحد الأدنى. الروبوت بيفضل يحاول، وهيحاول تاني أول الجلسة الجاية."),
    (r"Tried to sell " + S + r": at limit-down, not sold\.", "حاول يبيع {sym}: عند الحد الأدنى، متباعش."),
    (r"Everything sold\. Robot stopped\.", "اتباع كل حاجة. الروبوت وقف."),
    (r"Over your limit: no new buys for now\.", "فوق الحد بتاعك: مفيش شراء جديد دلوقتي."),
    (r"The robot won't sell to get under it\. It buys again once sells bring it back under\.",
     "الروبوت مش هيبيع علشان ينزل تحته. هيرجع يشتري لما البيع يرجّعه تحت الحد."),
    (r"Your account has EGP (?P<n>[\d,]+)\.", "حسابك فيه {n} جنيه."),
    (r"The robot uses only that\. Add money to your broker account and it will use it, up to your EGP (?P<n>[\d,]+) limit\.",
     "الروبوت بيستخدم المبلغ ده بس. زوّد فلوس في حساب السمسرة وهيستخدمها، لحد {n} جنيه."),
    (r"Missed " + S + r": price moved away\. Order cancelled at the close\. Will try once more tomorrow\.",
     "فاته {sym}: السعر بعد. الأمر اتلغى في الإقفال. هيحاول مرة كمان بكره."),
    (r"Missed " + S + r": price moved away\.", "فاته {sym}: السعر بعد."),
    (r"Bought (?P<a>\d+) of (?P<b>\d+) " + S + r"\. Cancelled the rest at the close\.",
     "اشترى {a} من {b} {sym}. لغى الباقي في الإقفال."),
    (r"API key renewed\.", "مفتاح الـ API اتجدّد."),
    (r"Switched to real trading\.", "اتحوّل للتداول الحقيقي."),
    (r"Switched to practice mode\.", "اتحوّل لوضع التجربة."),
]
_COMPILED = [(re.compile("^" + p + "$"), ar) for p, ar in PATTERNS]
_REASONS = [(re.compile("^" + p + "$"), ar) for p, ar in REASONS]


def _reason(text: str) -> str:
    for rx, ar in _REASONS:
        m = rx.match(text)
        if m:
            return ar.format(**m.groupdict())
    return text


def to_arabic(text: str) -> str:
    for rx, ar in _COMPILED:
        m = rx.match(text)
        if m:
            g = dict(m.groupdict())
            if "side" in g:
                g["side_ar"] = "شراء" if g["side"].lower() == "buy" else "بيع"
            if "r" in g:
                g["r"] = _reason(g["r"])
            if "sid" in g:
                g["sid"] = f" (رقم الدعم {g['sid']})" if g["sid"] else ""
            if "g" in g:
                g["g"] = g["g"].replace("EGP ", "") + " جنيه"
            return ar.format(**g)
    return text


def has_arabic(text: str) -> bool:
    return any(rx.match(text) for rx, _ in _COMPILED)
