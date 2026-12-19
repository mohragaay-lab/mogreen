// Telegram messages for Mo Green users: daily report, errors, trades, and "your PC is off".
// The PC reports to /api/status every ~5 minutes while Mo Green is open. The server, not the PC,
// notices when those reports stop: a PC that's off can't say it's off.
//
// Secrets (set by "Setup Telegram"): TELEGRAM_BOT_TOKEN, TELEGRAM_BOT_USERNAME, TG_WEBHOOK_SECRET.

import { adminTgClaim } from "./monitor.js";

const OFFLINE_AFTER_MIN = 15;
const DAILY_AT = [14, 45]; // Cairo time, after the robot's last orders (14:15) and cancels (14:20)
const RUNNING = new Set(["running", "paused", "selling", "selling_then_stop", "selling_then_switch"]);

const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const egp = (v) => (v == null ? "–" : Math.round(v).toLocaleString("en-US"));
const sign = (v) => (v == null ? "–" : (v >= 0 ? "+" : "−") + egp(Math.abs(v)));
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json" } });

export const tgReady = (env) => Boolean(env.TELEGRAM_BOT_TOKEN && env.TELEGRAM_BOT_USERNAME);

// Cairo wall-clock parts for a moment in time.
export function cairo(d = new Date()) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-GB", {
    timeZone: "Africa/Cairo", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    weekday: "short", hourCycle: "h23",
  }).formatToParts(d).map((x) => [x.type, x.value]));
  return { day: `${p.year}-${p.month}-${p.day}`, h: Number(p.hour), m: Number(p.minute), wd: p.weekday,
    hm: `${p.hour}:${p.minute}`, trading: ["Sun", "Mon", "Tue", "Wed", "Thu"].includes(p.weekday) };
}

export async function tgSend(env, chatId, text) {
  if (!tgReady(env)) return false;
  try {
    const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ chat_id: chatId, text: text.slice(0, 4000), parse_mode: "HTML", disable_web_page_preview: true }),
    });
    if (r.status === 403) { // the user blocked the bot: stop messaging them
      await env.DB.prepare("DELETE FROM telegram WHERE chat_id = ?").bind(String(chatId)).run();
    }
    return r.ok;
  } catch { return false; }
}

const px = (v) => { const n = Number(v); return n < 2 ? n.toFixed(3) : n.toFixed(2); };
const T = {
  en: {
    linked: "👋 <b>Hi! Mo Green is connected.</b>\nFrom now on I'll tell you here whenever I buy or sell, send you a short report after the market closes, and let you know right away if something needs your attention (or if your PC goes off during market hours).\n\nSend /status any time to see how things are. Send /stop if you'd rather not get these messages.",
    bad_code: "This link has expired. In Mo Green, open Telegram alerts and press Connect again. It only takes a second.",
    start_help: "To connect, open Mo Green on your PC, then Telegram alerts → Connect Telegram.",
    stopped_msgs: "Done, I won't send you messages anymore. You can connect again from Mo Green any time.",
    not_linked: "This chat isn't connected to Mo Green yet. In Mo Green, open Telegram alerts → Connect Telegram.",
    help: "/status: how your robot is doing right now\n/stop: stop these messages",
    test: "👋 Hi, this is Mo Green. Telegram alerts work, you're all set.",
    offline: (since) => `⚠️ <b>I can't see your PC</b> since ${since}.\nIt may be off, asleep or without internet, or Mo Green was closed. Until it's back I can't buy or sell anything. Your stocks and money are safe in your broker account.\n\nTurn the PC on and open Mo Green when you can, and I'll pick up from where I left off.`,
    online: (since) => `✅ <b>I'm back online</b> (I was away since ${since}). Everything is working fine now.\nI'm checking what I bought and sold while I was away, following your rules, and I'll let you know if anything looks unusual.`,
    started: "▶️ <b>I've started.</b> I'll follow your rules from now on and tell you about every trade here.",
    stopped: "⏹ <b>I've stopped.</b> I won't buy or sell anything until you start me again. Your stocks stay in your account.",
    bought: (t) => `🟢 <b>Bought ${t.qty} ${esc(t.symbol)}</b> at EGP ${px(t.price)} (about EGP ${egp(t.qty * t.price)}).${t.reason ? `\nWhy: ${esc(t.reason)}.` : ""}`,
    sold: (t) => `🔵 <b>Sold ${t.qty} ${esc(t.symbol)}</b> at EGP ${px(t.price)} (about EGP ${egp(t.qty * t.price)}).${t.pnl != null ? ` ${t.pnl >= 0 ? "Made" : "Lost"} EGP ${egp(Math.abs(t.pnl))} after fees.` : ""}${t.reason ? `\nWhy: ${esc(t.reason)}.` : ""}`,
    report_title: (day) => `📊 <b>Your Mo Green day</b>, ${day}`,
    now_title: "📊 <b>Here's how things are right now</b>",
    state: { running: "🟢 I'm running", paused: "🔴 I'm paused for now", stopped: "⚪ I'm stopped", selling: "🟠 I'm selling everything, then I'll stop" },
    offline_now: (since) => `⚠️ I haven't heard from your PC since ${since}: it may be off or Mo Green closed.`,
    sys: "System", limit: "Money limit", invested: "In stocks now", gain: "Open gain/loss", cash: "Cash you can use",
    today: "Today's trades", no_trades: "No trades today: your rules didn't call for any.", holds: "What I'm holding", none: "Nothing right now.",
    problems: "Needs your attention", mode_practice: " (practice money)", unknown: "I haven't had a report from your PC yet. Open Mo Green and it'll check in within a few minutes.",
    egp: "EGP",
    // A problem appears / is solved. By alert key (prefix): what's happening, what I'm doing, what you can do.
    problem: {
      unreachable: (a) => `🔴 <b>I can't reach your broker right now.</b>\nI've paused new buys to be safe, and I'm trying again every few minutes by myself. Your stocks and money are safe with your broker.${/another device|login/i.test(a.text) ? "\nThis usually happens when your account logs in on your broker's app or website: only one login can be active at a time. Close the app or website and I'll log in again by myself." : ""}\nNothing for you to do unless this lasts more than half an hour.`,
      key: (a) => /expires in/i.test(a.title) ? `🟠 <b>Your API key expires soon.</b>\n${esc(a.title)} Renew it on younit.io and paste it in Mo Green (Update key). It takes a minute, and I'll keep running meanwhile.` : `🔴 <b>Your API key stopped working</b>, so I've paused.\nMake a new key on younit.io and paste it in Mo Green (Update key). I'll carry on as soon as it's in.`,
      device: (a) => `🔴 <b>EFG needs to confirm this PC before I can trade.</b>\n${esc(a.text)}`,
      susp: (a) => `🔴 <b>${esc(a.title.replace(/ is suspended\.?$/, ""))} is suspended by the exchange.</b>\nNo one can buy or sell it until trading resumes. I'll keep trying to sell it and won't buy more.`,
      stuck: (a) => `🔴 <b>${esc(a.title)}</b>\n${esc(a.text)} I'll keep trying; if you prefer, you can also sell it yourself in the EFG app.`,
      crash: (a) => `🔴 <b>Something went wrong inside Mo Green.</b>\nI'll try again at the next check. If you see this more than once, send Mo a screenshot of Mo Green. (${esc(a.text)})`,
      over_limit: () => "🟠 <b>Your stocks are worth more than your money limit</b>, so I won't buy more for now. Nothing's wrong: raise the limit in Mo Green if you'd like me to keep buying.",
      other: (a) => `${a.level === "red" ? "🔴" : "🟠"} <b>${esc(a.title)}</b>${a.text ? "\n" + esc(a.text) : ""}`,
    },
    solved: {
      unreachable: () => "✅ <b>Good news: I'm back in touch with your broker.</b> Everything is working fine now.\nI'm checking what I bought and sold while I was away, following your rules, and I'll let you know if anything looks unusual.",
      key: () => "✅ <b>Your API key works again.</b> I'm back to trading by your rules.",
      device: () => "✅ <b>This PC is confirmed with EFG.</b> I can place orders again.",
      susp: (a) => `✅ <b>${esc(a.title.replace(/ is suspended\.?$/, ""))} is trading again.</b> I'm back to handling it normally.`,
      stuck: (a) => `✅ <b>Sorted:</b> ${esc(a.title.replace(/^Trying to sell /, "").replace(/:.*$/, ""))} is sold.`,
      crash: () => "✅ <b>All good again</b>: the problem inside Mo Green has cleared and I'm running normally.",
      other: (a) => `✅ <b>Sorted:</b> ${esc(a.title)}`,
    },
  },
  ar: {
    linked: "👋 <b>أهلاً! Mo Green اتوصل.</b>\nمن دلوقتي هقولك هنا كل مرة أشتري أو أبيع، وأبعتلك تقرير قصير بعد إقفال البورصة، وأنبّهك على طول لو حاجة محتاجة منك تبص عليها (أو لو الجهاز اتقفل في مواعيد البورصة).\n\nابعت /status في أي وقت تعرف الدنيا ماشية إزاي. ابعت /stop لو مش عايز الرسايل دي.",
    bad_code: "اللينك ده انتهى. في Mo Green افتح تنبيهات تليجرام ودوس توصيل تاني. مش هتاخد ثانية.",
    start_help: "علشان توصّل، افتح Mo Green على الجهاز، وبعدين تنبيهات تليجرام ← وصّل تليجرام.",
    stopped_msgs: "تمام، مش هبعتلك رسايل تاني. تقدر توصّل تاني من Mo Green في أي وقت.",
    not_linked: "الشات ده لسه مش متوصل بـ Mo Green. في Mo Green افتح تنبيهات تليجرام ← وصّل تليجرام.",
    help: "/status: الروبوت عامل إيه دلوقتي\n/stop: وقّف الرسايل",
    test: "👋 أهلاً، أنا Mo Green. تنبيهات تليجرام شغالة، كله تمام.",
    offline: (since) => `⚠️ <b>مش شايف جهازك</b> من ${since}.\nممكن يكون مقفول أو نايم أو مفيش إنترنت، أو Mo Green اتقفل. لحد ما يرجع مش هقدر أشتري أو أبيع حاجة. أسهمك وفلوسك في أمان في حساب السمسرة.\n\nشغّل الجهاز وافتح Mo Green أول ما تقدر، وهكمّل من حيث وقفت.`,
    online: (since) => `✅ <b>رجعت أونلاين</b> (كنت غايب من ${since}). كل حاجة شغالة تمام دلوقتي.\nبراجع اللي اشتريته وبعته وأنا غايب حسب قواعدك، وهقولك لو في حاجة غريبة.`,
    started: "▶️ <b>اشتغلت.</b> همشي على قواعدك من دلوقتي وهقولك هنا على كل عملية.",
    stopped: "⏹ <b>وقفت.</b> مش هشتري ولا هبيع حاجة لحد ما تشغّلني تاني. أسهمك فاضلة في حسابك.",
    bought: (t) => `🟢 <b>اشتريت ${t.qty} ${esc(t.symbol)}</b> بسعر ${px(t.price)} جنيه (حوالي ${egp(t.qty * t.price)} جنيه).${t.reason ? `\nالسبب: ${esc(t.reason)}.` : ""}`,
    sold: (t) => `🔵 <b>بعت ${t.qty} ${esc(t.symbol)}</b> بسعر ${px(t.price)} جنيه (حوالي ${egp(t.qty * t.price)} جنيه).${t.pnl != null ? ` ${t.pnl >= 0 ? "كسبت" : "خسرت"} ${egp(Math.abs(t.pnl))} جنيه بعد المصاريف.` : ""}${t.reason ? `\nالسبب: ${esc(t.reason)}.` : ""}`,
    report_title: (day) => `📊 <b>يومك مع Mo Green</b>، ${day}`,
    now_title: "📊 <b>الدنيا ماشية كده دلوقتي</b>",
    state: { running: "🟢 شغّال", paused: "🔴 واقف مؤقتاً", stopped: "⚪ واقف", selling: "🟠 ببيع كل حاجة وبعدين هقف" },
    offline_now: (since) => `⚠️ مسمعتش من جهازك من ${since}: ممكن يكون مقفول أو Mo Green مقفول.`,
    sys: "النظام", limit: "حد الفلوس", invested: "في الأسهم دلوقتي", gain: "المكسب/الخسارة المفتوحة", cash: "الكاش اللي تقدر تستخدمه",
    today: "عمليات النهارده", no_trades: "مفيش عمليات النهارده: قواعدك مطلبتش حاجة.", holds: "اللي ماسكه", none: "مفيش حاجة دلوقتي.",
    problems: "محتاج تبص عليه", mode_practice: " (فلوس تجربة)", unknown: "لسه موصلنيش تقرير من جهازك. افتح Mo Green وهيبعت خلال دقايق.",
    egp: "جنيه",
    problem: {
      unreachable: (a) => `🔴 <b>مش قادر أوصل لشركة السمسرة دلوقتي.</b>\nوقفت الشراء الجديد احتياطي، وبحاول تاني لوحدي كل كام دقيقة. أسهمك وفلوسك في أمان عند شركة السمسرة.${/another device|login/i.test(a.text) ? "\nده غالبًا بيحصل لما حسابك يتفتح على تطبيق أو موقع شركة السمسرة: مسموح بدخول واحد بس في نفس الوقت. اقفل التطبيق أو الموقع وأنا هدخل تاني لوحدي." : ""}\nمش محتاج تعمل حاجة إلا لو ده طوّل أكتر من نص ساعة.`,
      key: (a) => /expires in/i.test(a.title) ? "🟠 <b>مفتاح الـ API هيخلص قريب.</b>\nجدّده من younit.io والصقه في Mo Green (حدّث المفتاح). بياخد دقيقة، وأنا هفضل شغّال لحد ما تعمل كده." : "🔴 <b>مفتاح الـ API وقف</b>، فوقفت مؤقتاً.\nاعمل مفتاح جديد من younit.io والصقه في Mo Green (حدّث المفتاح). هكمّل أول ما يتحط.",
      device: (a) => `🔴 <b>EFG محتاجة تأكّد الجهاز ده قبل ما أقدر أتداول.</b>\n${esc(a.text)}`,
      susp: (a) => `🔴 <b>${esc(a.title.replace(/ is suspended\.?$/, ""))} موقوف من البورصة.</b>\nمحدش يقدر يبيع أو يشتري فيه لحد ما التداول يرجع. هفضل أحاول أبيعه ومش هشتري منه تاني.`,
      stuck: (a) => `🔴 <b>${esc(a.title)}</b>\n${esc(a.text)} هفضل أحاول؛ ولو تحب تقدر تبيعه بنفسك من تطبيق EFG.`,
      crash: (a) => `🔴 <b>حصلت مشكلة جوه Mo Green.</b>\nهحاول تاني في الفحص الجاي. لو شفت الرسالة دي أكتر من مرة ابعت لـ Mo صورة من Mo Green. (${esc(a.text)})`,
      over_limit: () => "🟠 <b>قيمة أسهمك عدّت حد الفلوس</b>، فمش هشتري تاني دلوقتي. مفيش مشكلة: زوّد الحد من Mo Green لو عايزني أكمّل شراء.",
      other: (a) => `${a.level === "red" ? "🔴" : "🟠"} <b>${esc(a.title)}</b>${a.text ? "\n" + esc(a.text) : ""}`,
    },
    solved: {
      unreachable: () => "✅ <b>خبر حلو: رجعت أوصل لشركة السمسرة.</b> كل حاجة شغالة تمام دلوقتي.\nبراجع اللي اشتريته وبعته وأنا غايب حسب قواعدك، وهقولك لو في حاجة غريبة.",
      key: () => "✅ <b>مفتاح الـ API رجع يشتغل.</b> رجعت أتداول حسب قواعدك.",
      device: () => "✅ <b>الجهاز اتأكد عند EFG.</b> أقدر أبعت أوامر تاني.",
      susp: (a) => `✅ <b>${esc(a.title.replace(/ is suspended\.?$/, ""))} رجع يتداول.</b> رجعت أتعامل معاه عادي.`,
      stuck: (a) => `✅ <b>اتحلت:</b> ${esc(a.title.replace(/^Trying to sell /, "").replace(/:.*$/, ""))} اتباع.`,
      crash: () => "✅ <b>كله تمام تاني</b>: المشكلة اللي جوه Mo Green خلصت وأنا شغّال عادي.",
      other: (a) => `✅ <b>اتحلت:</b> ${esc(a.title)}`,
    },
  },
};
const kindOf = (key) => { const k = String(key || ""); const base = k.split("-")[0];
  return ["unreachable", "key", "device", "susp", "stuck", "crash", "over_limit"].includes(base) ? base : "other"; };
const L = (lang) => T[lang === "ar" ? "ar" : "en"];
const stateKey = (s) => (s && s.startsWith("selling") ? "selling" : s === "paused" ? "paused" : s === "running" ? "running" : "stopped");
const hmOf = (iso) => (iso ? cairo(new Date(iso)).hm : "–");

// ------------------------------------------------------------ linking (from the Mo Green program)
export async function tgLink(env, userId) {
  if (!tgReady(env)) return json({ ok: false, error: "Telegram alerts aren't switched on yet. Ask Mo to run Setup Telegram." }, 503);
  const code = [...crypto.getRandomValues(new Uint8Array(12))].map((b) => "abcdefghjkmnpqrstuvwxyz23456789"[b % 31]).join("");
  await env.DB.prepare("DELETE FROM tg_codes WHERE created_at < ?").bind(new Date(Date.now() - 3600e3).toISOString()).run();
  await env.DB.prepare("INSERT INTO tg_codes (code, user_id, created_at) VALUES (?,?,?)").bind(code, userId, new Date().toISOString()).run();
  return json({ ok: true, url: `https://t.me/${env.TELEGRAM_BOT_USERNAME}?start=${code}` });
}

export async function tgInfo(env, userId) {
  const row = await env.DB.prepare("SELECT linked_at FROM telegram WHERE user_id = ?").bind(userId).first();
  return json({ ok: true, ready: tgReady(env), linked: Boolean(row), linked_at: row?.linked_at || null,
    bot: env.TELEGRAM_BOT_USERNAME || null });
}

export async function tgUnlink(env, userId) {
  await env.DB.prepare("DELETE FROM telegram WHERE user_id = ?").bind(userId).run();
  return json({ ok: true });
}

export async function tgTest(env, userId) {
  const row = await env.DB.prepare("SELECT chat_id, lang FROM telegram WHERE user_id = ?").bind(userId).first();
  if (!row) return json({ ok: false, error: "Telegram isn't connected yet." }, 400);
  const sent = await tgSend(env, row.chat_id, L(row.lang).test);
  return sent ? json({ ok: true }) : json({ ok: false, error: "Telegram didn't accept the message. Try connecting again." }, 502);
}

// ------------------------------------------------------------ messages from Telegram (webhook)
export async function tgWebhook(env, req) {
  if (!env.TG_WEBHOOK_SECRET || req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.TG_WEBHOOK_SECRET) {
    return new Response("forbidden", { status: 403 });
  }
  let u = {};
  try { u = await req.json(); } catch { return new Response("ok"); }
  const msg = u.message;
  if (!msg || !msg.chat || typeof msg.text !== "string") return new Response("ok");
  const chatId = String(msg.chat.id);
  const lang = (msg.from?.language_code || "").startsWith("ar") ? "ar" : "en";
  const [cmd, arg] = msg.text.trim().split(/\s+/, 2);
  if (cmd === "/start") {
    if (!arg) { await tgSend(env, chatId, L(lang).start_help); return new Response("ok"); }
    if (arg.startsWith("adm_")) { await adminTgClaim(env, chatId, arg.slice(4)); return new Response("ok"); }
    const c = await env.DB.prepare("SELECT user_id, created_at FROM tg_codes WHERE code = ?").bind(arg).first();
    if (!c || Date.now() - Date.parse(c.created_at) > 3600e3) { await tgSend(env, chatId, L(lang).bad_code); return new Response("ok"); }
    await env.DB.prepare("DELETE FROM tg_codes WHERE code = ?").bind(arg).run();
    const st = await env.DB.prepare("SELECT state FROM status WHERE user_id = ?").bind(c.user_id).first();
    await env.DB.prepare(`INSERT INTO telegram (user_id, chat_id, linked_at, lang, alert_keys, running) VALUES (?,?,?,?,?,?)
      ON CONFLICT(user_id) DO UPDATE SET chat_id=excluded.chat_id, linked_at=excluded.linked_at`)
      .bind(c.user_id, chatId, new Date().toISOString(), lang, "[]", RUNNING.has(st?.state) ? 1 : 0).run();
    const row = await env.DB.prepare("SELECT lang FROM telegram WHERE user_id = ?").bind(c.user_id).first();
    await tgSend(env, chatId, L(row?.lang || lang).linked);
    return new Response("ok");
  }
  const row = await env.DB.prepare("SELECT * FROM telegram WHERE chat_id = ?").bind(chatId).first();
  if (!row) { await tgSend(env, chatId, L(lang).not_linked); return new Response("ok"); }
  if (cmd === "/stop") {
    await env.DB.prepare("DELETE FROM telegram WHERE chat_id = ?").bind(chatId).run();
    await tgSend(env, chatId, L(row.lang).stopped_msgs);
  } else if (cmd === "/status" || cmd === "/report") {
    await tgSend(env, chatId, await report(env, row, cairo(), false));
  } else {
    await tgSend(env, chatId, L(row.lang).help);
  }
  return new Response("ok");
}

// ------------------------------------------------------------ the report (daily, or /status)
async function report(env, row, now, daily) {
  const t = L(row.lang);
  const s = await env.DB.prepare("SELECT * FROM status WHERE user_id = ?").bind(row.user_id).first();
  if (!s) return t.unknown;
  const m = await env.DB.prepare("SELECT * FROM money WHERE user_id = ?").bind(row.user_id).first();
  let detail = {};
  try { detail = JSON.parse(row.detail || "{}"); } catch { /* keep empty */ }
  const lines = [daily ? t.report_title(now.day) : t.now_title, ""];
  lines.push(`${t.state[stateKey(s.state)]}${s.mode === "practice" ? t.mode_practice : ""}`);
  if (row.offline_since) lines.push(t.offline_now(hmOf(row.offline_since)));
  if (s.system) lines.push(`${t.sys}: ${esc(s.system)}`);
  if (m) {
    lines.push(`${t.limit}: ${t.egp} ${egp(m.limit_egp)}`);
    lines.push(`${t.invested}: ${t.egp} ${egp(m.invested_egp)}`);
    if (m.gain_egp != null) lines.push(`${t.gain}: ${t.egp} ${sign(m.gain_egp)}`);
    if (m.cash_egp != null) lines.push(`${t.cash}: ${t.egp} ${egp(m.cash_egp)}`);
  }
  const tr = await env.DB.prepare("SELECT symbol, side, qty, price FROM trades WHERE user_id = ? AND at LIKE ? ORDER BY at")
    .bind(row.user_id, `${now.day}%`).all();
  lines.push("", `<b>${t.today}</b>`);
  const trades = tr.results || [];
  if (!trades.length) lines.push(t.no_trades);
  for (const x of trades) lines.push(x.side === "buy" ? t.bought(x) : t.sold(x));
  const holds = Array.isArray(detail.holdings) ? detail.holdings : [];
  lines.push("", `<b>${t.holds}</b>`);
  if (!holds.length) lines.push(t.none);
  for (const h of holds.slice(0, 20)) {
    const g = h.last && h.entry ? ` (${sign(h.qty * (h.last - h.entry))})` : "";
    lines.push(`• ${esc(h.symbol)}: ${h.qty}${h.last ? ` @ ${Number(h.last).toFixed(2)}` : ""}${g}`);
  }
  const probs = (Array.isArray(detail.alerts) ? detail.alerts : []).filter((a) => a.level === "red" || a.level === "amber");
  if (probs.length) {
    lines.push("", `<b>${t.problems}</b>`);
    for (const a of probs.slice(0, 5)) lines.push(`${a.level === "red" ? "🔴" : "🟠"} ${esc(a.title)}`);
  } else if (daily) {
    lines.push("", row.lang === "ar" ? "كله تمام النهارده، مفيش حاجة محتاجة منك. 👍" : "All good today, nothing needs your attention. 👍");
  }
  return lines.join("\n");
}

// ------------------------------------------------------------ called on every status report from the program
export async function tgOnStatus(env, userId, b, prev, newTrades) {
  if (!tgReady(env)) return;
  const row = await env.DB.prepare("SELECT * FROM telegram WHERE user_id = ?").bind(userId).first();
  if (!row) return;
  const lang = b.lang === "ar" ? "ar" : row.lang === "ar" && !b.lang ? "ar" : "en";
  const t = L(lang);
  const out = [];
  if (row.offline_since) out.push(t.online(hmOf(row.offline_since)));
  // (a "back in touch with the broker" note below replaces this one when both happen at once)
  const prevState = prev ? stateKey(prev.state) : null;
  const curState = stateKey(b.state);
  if (prevState && prevState !== curState) {
    if (curState === "running" && prevState === "stopped") out.push(t.started);
    if (curState === "stopped") out.push(t.stopped);
  }
  const alerts = (Array.isArray(b.alerts_full) ? b.alerts_full : []).filter((a) => a && a.key)
    .map((a) => ({ key: String(a.key).slice(0, 60), level: String(a.level || ""), title: String(a.title || "").slice(0, 200),
      text: String(a.text || "").slice(0, 400) }));
  let seen = [];
  try { seen = JSON.parse(row.alert_keys || "[]"); } catch { seen = []; }
  const seenKeys = new Set(seen.map((x) => (typeof x === "string" ? x : x.key)));
  for (const a of alerts) {
    if ((a.level === "red" || a.level === "amber") && !seenKeys.has(a.key)) out.push(t.problem[kindOf(a.key)](a));
  }
  const nowKeys = new Set(alerts.map((a) => a.key));
  let backOnline = false;
  for (const x of seen) {
    if (typeof x === "object" && x.level === "red" && !nowKeys.has(x.key)) {
      if (kindOf(x.key) === "unreachable") backOnline = true;
      out.push(t.solved[kindOf(x.key)](x));
    }
  }
  for (const tr of newTrades || []) out.push(tr.side === "buy" ? t.bought(tr) : t.sold(tr));
  const keep = alerts.filter((a) => a.level === "red" || a.level === "amber").map((a) => ({ key: a.key, level: a.level, title: a.title }));
  const detail = JSON.stringify({ holdings: Array.isArray(b.holdings) ? b.holdings.slice(0, 30) : [], alerts: keep });
  await env.DB.prepare("UPDATE telegram SET lang = ?, alert_keys = ?, offline_since = NULL, detail = ?, running = ? WHERE user_id = ?")
    .bind(lang, JSON.stringify(keep), detail.slice(0, 20000), RUNNING.has(b.state) ? 1 : 0, userId).run();
  if (row.offline_since && backOnline) out.shift(); // one "I'm back" message, not two
  if (out.length) await tgSend(env, row.chat_id, out.join("\n\n"));
}

// ------------------------------------------------------------ every 5 minutes (Cloudflare cron)
export async function tgCron(env, when = new Date()) {
  if (!tgReady(env)) return;
  const now = cairo(when);
  const rows = (await env.DB.prepare(`SELECT t.*, s.updated_at AS seen_at FROM telegram t
    LEFT JOIN status s ON s.user_id = t.user_id`).all()).results || [];
  const minutes = now.h * 60 + now.m;
  const inHours = now.trading && minutes >= 10 * 60 + 5 && minutes < 14 * 60 + 30;
  for (const r of rows) {
    // "Your PC is off": the robot was running, it's market time, and the PC stopped reporting.
    if (inHours && r.running && !r.offline_since && r.seen_at && when - Date.parse(r.seen_at) > OFFLINE_AFTER_MIN * 60e3) {
      await env.DB.prepare("UPDATE telegram SET offline_since = ? WHERE user_id = ?").bind(r.seen_at, r.user_id).run();
      await tgSend(env, r.chat_id, L(r.lang).offline(hmOf(r.seen_at)));
    }
    // Daily report after the close, on market days, once.
    if (now.trading && minutes >= DAILY_AT[0] * 60 + DAILY_AT[1] && r.daily_day !== now.day && r.seen_at) {
      await env.DB.prepare("UPDATE telegram SET daily_day = ? WHERE user_id = ?").bind(now.day, r.user_id).run();
      await tgSend(env, r.chat_id, await report(env, r, now, true));
    }
  }
}
