// Telegram messages for Mo Green users: daily report, errors, trades, and "your PC is off".
// The PC reports to /api/status every ~5 minutes while Mo Green is open. The server, not the PC,
// notices when those reports stop: a PC that's off can't say it's off.
//
// Secrets (set by "Setup Telegram"): TELEGRAM_BOT_TOKEN, TELEGRAM_BOT_USERNAME, TG_WEBHOOK_SECRET.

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

const T = {
  en: {
    linked: "✅ <b>Mo Green is connected.</b>\nYou'll get a daily report after the market closes, every buy and sell, and a warning if something goes wrong or your PC goes off during market hours.\n\nSend /status any time to see how your robot is doing. Send /stop to stop these messages.",
    bad_code: "This link has expired. In Mo Green, open Telegram alerts and press Connect again.",
    start_help: "To connect, open Mo Green on your PC, then Telegram alerts → Connect Telegram.",
    stopped_msgs: "You won't get Mo Green messages anymore. Connect again from Mo Green any time.",
    not_linked: "This chat isn't connected to Mo Green. In Mo Green, open Telegram alerts → Connect Telegram.",
    help: "/status: how your robot is doing now\n/stop: stop these messages",
    test: "👋 Test message from Mo Green. Telegram alerts work.",
    offline: (since) => `⚠️ <b>Mo Green stopped checking in</b> (last check ${since}).\nYour PC may be off, asleep or offline, or Mo Green was closed. <b>The robot can't trade until it's back.</b> Your stocks stay safe in your broker account.`,
    online: (since) => `✅ <b>Mo Green is back online</b> (it was away since ${since}). It checked your positions.`,
    cleared: (t) => `✅ Solved: ${t}`,
    started: "▶️ Your robot started.",
    stopped: "⏹ Your robot stopped. Your stocks stay in your account.",
    bought: (t) => `🟢 Bought ${t.qty} <b>${esc(t.symbol)}</b> at EGP ${Number(t.price).toFixed(2)} (EGP ${egp(t.qty * t.price)}).`,
    sold: (t) => `🔵 Sold ${t.qty} <b>${esc(t.symbol)}</b> at EGP ${Number(t.price).toFixed(2)} (EGP ${egp(t.qty * t.price)}).`,
    report_title: (day) => `📊 <b>Mo Green daily report</b>, ${day}`,
    now_title: "📊 <b>Your robot now</b>",
    state: { running: "🟢 Running", paused: "🔴 Paused", stopped: "⚪ Stopped", selling: "🟠 Selling everything, then stopping" },
    offline_now: (since) => `⚠️ Not checking in since ${since}: PC off or Mo Green closed.`,
    sys: "System", limit: "Money limit", invested: "Invested", gain: "Open gain/loss", cash: "Cash in account",
    today: "Today", no_trades: "No trades today.", holds: "What it holds", none: "No stocks.",
    problems: "Needs your attention", mode_practice: " (practice money)", unknown: "No report from Mo Green yet.",
    egp: "EGP",
  },
  ar: {
    linked: "✅ <b>Mo Green اتوصل.</b>\nهيوصلك تقرير يومي بعد إقفال البورصة، وكل عملية بيع وشراء، وتنبيه لو حصلت مشكلة أو الجهاز اتقفل في مواعيد البورصة.\n\nابعت /status في أي وقت تعرف الروبوت عامل إيه. ابعت /stop علشان توقف الرسايل.",
    bad_code: "اللينك ده انتهى. في Mo Green افتح تنبيهات تليجرام ودوس توصيل تاني.",
    start_help: "علشان توصّل، افتح Mo Green على الجهاز، وبعدين تنبيهات تليجرام ← وصّل تليجرام.",
    stopped_msgs: "مش هتوصلك رسايل Mo Green تاني. تقدر توصّل تاني من Mo Green في أي وقت.",
    not_linked: "الشات ده مش متوصل بـ Mo Green. في Mo Green افتح تنبيهات تليجرام ← وصّل تليجرام.",
    help: "/status: الروبوت عامل إيه دلوقتي\n/stop: وقّف الرسايل",
    test: "👋 رسالة تجربة من Mo Green. تنبيهات تليجرام شغالة.",
    offline: (since) => `⚠️ <b>Mo Green بطّل يبعت</b> (آخر فحص ${since}).\nممكن الجهاز مقفول أو نايم أو مفيش إنترنت، أو Mo Green اتقفل. <b>الروبوت مش هيقدر يتداول لحد ما يرجع.</b> أسهمك في أمان في حساب السمسرة.`,
    online: (since) => `✅ <b>Mo Green رجع أونلاين</b> (كان مقطوع من ${since}). راجع أسهمك.`,
    cleared: (t) => `✅ اتحلت: ${t}`,
    started: "▶️ الروبوت اشتغل.",
    stopped: "⏹ الروبوت وقف. أسهمك فاضلة في حسابك.",
    bought: (t) => `🟢 اشترى ${t.qty} <b>${esc(t.symbol)}</b> بسعر ${Number(t.price).toFixed(2)} جنيه (${egp(t.qty * t.price)} جنيه).`,
    sold: (t) => `🔵 باع ${t.qty} <b>${esc(t.symbol)}</b> بسعر ${Number(t.price).toFixed(2)} جنيه (${egp(t.qty * t.price)} جنيه).`,
    report_title: (day) => `📊 <b>تقرير Mo Green اليومي</b>، ${day}`,
    now_title: "📊 <b>الروبوت دلوقتي</b>",
    state: { running: "🟢 شغّال", paused: "🔴 متوقف مؤقتاً", stopped: "⚪ واقف", selling: "🟠 بيبيع كل حاجة وبعدين هيقف" },
    offline_now: (since) => `⚠️ مبيبعتش من ${since}: الجهاز مقفول أو Mo Green مقفول.`,
    sys: "النظام", limit: "حد الفلوس", invested: "المستثمر", gain: "المكسب/الخسارة المفتوحة", cash: "الكاش في الحساب",
    today: "النهارده", no_trades: "مفيش عمليات النهارده.", holds: "الأسهم اللي معاه", none: "مفيش أسهم.",
    problems: "محتاج تبص عليه", mode_practice: " (فلوس تجربة)", unknown: "لسه موصلش تقرير من Mo Green.",
    egp: "جنيه",
  },
};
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
    if ((a.level === "red" || a.level === "amber") && !seenKeys.has(a.key)) {
      out.push(`${a.level === "red" ? "🔴" : "🟠"} <b>${esc(a.title)}</b>${a.text ? "\n" + esc(a.text) : ""}`);
    }
  }
  const nowKeys = new Set(alerts.map((a) => a.key));
  for (const x of seen) {
    if (typeof x === "object" && x.level === "red" && !nowKeys.has(x.key)) out.push(t.cleared(esc(x.title)));
  }
  for (const tr of newTrades || []) out.push(tr.side === "buy" ? t.bought(tr) : t.sold(tr));
  const keep = alerts.filter((a) => a.level === "red" || a.level === "amber").map((a) => ({ key: a.key, level: a.level, title: a.title }));
  const detail = JSON.stringify({ holdings: Array.isArray(b.holdings) ? b.holdings.slice(0, 30) : [], alerts: keep });
  await env.DB.prepare("UPDATE telegram SET lang = ?, alert_keys = ?, offline_since = NULL, detail = ?, running = ? WHERE user_id = ?")
    .bind(lang, JSON.stringify(keep), detail.slice(0, 20000), RUNNING.has(b.state) ? 1 : 0, userId).run();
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
