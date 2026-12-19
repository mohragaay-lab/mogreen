// Admin monitoring: every client's problems over time, crash reports, daily totals, and short Telegram
// messages to the admin (Mo). Fed by the same 5-minute status reports the programs already send, plus
// /api/crash. The server notices when reports stop (a PC that's off can't say it's off).
//
// Admin Telegram: the admin links a chat from the admin page (a one-hour code, like a user's link).
// Messages are kept short and rare: a red problem once per client and kind every 2 hours, solved notes
// only for problems that were announced, crash reports once per client and error every 6 hours.

import { cairo, tgReady, tgSend } from "./telegram.js";

const OFFLINE_AFTER_MIN = 15;
const SUMMARY_AT = [14, 50]; // Cairo time on market days, after the robots' last orders and cancels
const RENOTIFY_MS = 2 * 3600e3;
const CRASH_RENOTIFY_MS = 6 * 3600e3;
const CRASHES_PER_DAY = 20;
const RUNNING = new Set(["running", "paused", "selling", "selling_then_stop", "selling_then_switch"]);

const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const egp = (v) => Math.round(Number(v) || 0).toLocaleString("en-US");
const signed = (v) => (Number(v) >= 0 ? "+" : "−") + egp(Math.abs(Number(v) || 0));
const clip = (v, n) => (v == null ? null : String(v).slice(0, n));
const hm = (iso) => (iso ? cairo(new Date(iso)).hm : "–");
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json" } });

// Hide anything that looks like a key, token or password before it is stored or shown.
export function scrub(text) {
  return String(text || "")
    .replace(/(api[_-]?key|token|secret|password|authorization)(["']?\s*[:=]\s*)["']?[^\s"',}]+/gi, "$1$2[hidden]")
    .replace(/Bearer\s+[A-Za-z0-9._-]+/g, "Bearer [hidden]")
    .replace(/\b[A-Za-z0-9_\-]{32,}\b/g, "[hidden]");
}

function duration(fromIso, toIso) {
  const m = Math.max(0, Math.round((Date.parse(toIso) - Date.parse(fromIso)) / 60e3));
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60} min`;
}

// Start of the current Cairo day, as a UTC ISO string (works with or without summer time).
function cairoDayStart(when = new Date()) {
  const c = cairo(when);
  const utcMin = when.getUTCHours() * 60 + when.getUTCMinutes();
  let offset = c.h * 60 + c.m - utcMin;
  if (offset < -720) offset += 1440;
  if (offset > 720) offset -= 1440;
  const start = new Date(when.getTime() - (c.h * 60 + c.m) * 60e3 - when.getUTCSeconds() * 1e3 - when.getUTCMilliseconds());
  return { iso: start.toISOString(), offset };
}

// ------------------------------------------------------------ admin settings
async function kvGet(env, k) {
  try { const r = await env.DB.prepare("SELECT v FROM admin_kv WHERE k = ?").bind(k).first(); return r ? r.v : null; } catch { return null; }
}
async function kvSet(env, k, v) {
  await env.DB.prepare("INSERT INTO admin_kv (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v").bind(k, v).run();
}
async function kvDel(env, k) { await env.DB.prepare("DELETE FROM admin_kv WHERE k = ?").bind(k).run(); }

async function toAdmin(env, lines) {
  if (!lines.length || !tgReady(env)) return false;
  const chat = await kvGet(env, "admin_chat");
  if (!chat) return false;
  return tgSend(env, chat, lines.join("\n\n"));
}

async function who(env, userId) {
  const u = await env.DB.prepare("SELECT name, email FROM users WHERE id = ?").bind(userId).first();
  return u ? `<b>${esc(u.name)}</b>` : `client #${userId}`;
}

// ------------------------------------------------------------ admin Telegram link
export async function adminTgLink(env) {
  if (!tgReady(env)) return json({ ok: false, error: "Telegram isn't set up on the server yet (run Setup Telegram)." }, 503);
  const code = [...crypto.getRandomValues(new Uint8Array(12))].map((x) => "abcdefghijkmnpqrstuvwxyz23456789"[x % 32]).join("");
  await kvSet(env, "admin_code", JSON.stringify({ code, at: new Date().toISOString() }));
  return json({ ok: true, url: `https://t.me/${env.TELEGRAM_BOT_USERNAME}?start=adm_${code}` });
}

// Called by the Telegram webhook for "/start adm_<code>".
export async function adminTgClaim(env, chatId, code) {
  let saved = null;
  try { saved = JSON.parse((await kvGet(env, "admin_code")) || "null"); } catch { saved = null; }
  if (!saved || saved.code !== code || Date.now() - Date.parse(saved.at) > 3600e3) {
    await tgSend(env, chatId, "This admin link has expired. Open the admin page and press \"Send admin alerts to Telegram\" again.");
    return;
  }
  await kvDel(env, "admin_code");
  await kvSet(env, "admin_chat", String(chatId));
  await tgSend(env, chatId, "✅ Admin alerts for Mo Green will come to this chat: clients' serious problems, PCs going offline during market hours, crash reports, and a daily summary after the close.");
}

export async function adminTgUnlink(env) { await kvDel(env, "admin_chat"); return json({ ok: true }); }

export async function adminTgTest(env) {
  const sent = await toAdmin(env, ["🔔 Test message from the Mo Green admin page. Admin alerts work."]);
  return sent ? json({ ok: true }) : json({ ok: false, error: "No admin chat linked yet, or Telegram isn't set up." }, 400);
}

// ------------------------------------------------------------ from each status report
export async function monitorOnStatus(env, userId, b, newTrades) {
  const now = new Date();
  const nowIso = now.toISOString();
  const version = clip(b.version, 20);
  const out = [];
  // The problems the program reports now (red and amber only), in English.
  const src = Array.isArray(b.alerts_admin) ? b.alerts_admin : Array.isArray(b.alerts_full) ? b.alerts_full : [];
  const current = src.filter((a) => a && a.key && (a.level === "red" || a.level === "amber"))
    .map((a) => ({ key: clip(a.key, 60), level: a.level, title: clip(a.title, 200) || "", text: clip(a.text, 500) || "" }));
  const open = (await env.DB.prepare("SELECT * FROM problems WHERE user_id = ? AND ended_at IS NULL").bind(userId).all()).results || [];
  const openKeys = new Set(open.map((p) => p.key));
  const curKeys = new Set(current.map((a) => a.key));
  const name = await who(env, userId);

  // Reports came back: close "offline" (the PC is on again).
  for (const p of open.filter((p) => p.key === "offline")) {
    await env.DB.prepare("UPDATE problems SET ended_at = ? WHERE id = ?").bind(nowIso, p.id).run();
    if (p.notified) out.push(`🟢 ${name} is back online (was silent from ${hm(p.started_at)}, ${duration(p.started_at, nowIso)}).`);
  }
  // Problems that ended.
  for (const p of open.filter((p) => p.key !== "offline" && !curKeys.has(p.key))) {
    await env.DB.prepare("UPDATE problems SET ended_at = ? WHERE id = ?").bind(nowIso, p.id).run();
    if (p.notified) out.push(`✅ ${name}: solved — ${esc(p.title)} (lasted ${duration(p.started_at, nowIso)}).`);
  }
  // New problems.
  for (const a of current.filter((a) => !openKeys.has(a.key))) {
    let notify = a.level === "red";
    if (notify) {
      const base = a.key.split("-")[0];
      const recent = await env.DB.prepare(`SELECT 1 FROM problems WHERE user_id = ? AND notified = 1 AND (key = ? OR key LIKE ?)
        AND started_at > ? LIMIT 1`).bind(userId, a.key, `${base}-%`, new Date(now - RENOTIFY_MS).toISOString()).first();
      if (recent) notify = false; // already told the admin about this kind of problem lately
    }
    await env.DB.prepare(`INSERT INTO problems (user_id, key, level, title, text, version, started_at, notified) VALUES (?,?,?,?,?,?,?,?)`)
      .bind(userId, a.key, a.level, a.title, scrub(a.text), version, nowIso, notify ? 1 : 0).run();
    if (notify) out.push(`🔴 ${name} (${esc(b.mode || "?")}, v${esc(version || "?")}): ${esc(a.title)}\n${esc(scrub(a.text)).slice(0, 300)}`);
  }
  // Today's trades and result, per client.
  if (newTrades && newTrades.length) {
    const day = cairo(now).day;
    let buys = 0, sells = 0, value = 0, pnl = 0;
    for (const t of newTrades) {
      if (t.side === "buy") buys++; else sells++;
      value += (Number(t.qty) || 0) * (Number(t.price) || 0);
      if (t.side === "sell" && Number.isFinite(t.pnl)) pnl += t.pnl;
    }
    await env.DB.prepare(`INSERT INTO daily (user_id, day, mode, buys, sells, value, pnl) VALUES (?,?,?,?,?,?,?)
      ON CONFLICT(user_id, day) DO UPDATE SET mode = excluded.mode, buys = buys + excluded.buys, sells = sells + excluded.sells,
      value = value + excluded.value, pnl = pnl + excluded.pnl`).bind(userId, day, clip(b.mode, 20), buys, sells, value, pnl).run();
  }
  await toAdmin(env, out);
}

// ------------------------------------------------------------ crash reports from the program
export async function crashReport(env, userId, b) {
  const since = new Date(Date.now() - 864e5).toISOString();
  const n = await env.DB.prepare("SELECT COUNT(*) AS n FROM crashes WHERE user_id = ? AND at > ?").bind(userId, since).first();
  if (n && n.n >= CRASHES_PER_DAY) return json({ ok: true, kept: false });
  const kind = ["crash", "hang", "fatal", "startup"].includes(b.kind) ? b.kind : "crash";
  const summary = scrub(clip(b.summary, 200) || "");
  const text = scrub(clip(b.text, 6000) || "");
  const version = clip(b.version, 20);
  const at = new Date().toISOString();
  const recent = await env.DB.prepare("SELECT 1 FROM crashes WHERE user_id = ? AND summary = ? AND at > ? LIMIT 1")
    .bind(userId, summary, new Date(Date.now() - CRASH_RENOTIFY_MS).toISOString()).first();
  await env.DB.prepare("INSERT INTO crashes (user_id, at, version, kind, summary, text) VALUES (?,?,?,?,?,?)")
    .bind(userId, at, version, kind, summary, text).run();
  await env.DB.prepare("DELETE FROM crashes WHERE id < (SELECT MAX(id) - 2000 FROM crashes)").run();
  if (!recent) {
    const label = { crash: "error", hang: "freeze", fatal: "crash", startup: "crash at start" }[kind];
    await toAdmin(env, [`💥 ${await who(env, userId)} (v${esc(version || "?")}): Mo Green ${label}\n<code>${esc(summary)}</code>\nFull report on the admin page.`]);
  }
  return json({ ok: true, kept: true });
}

// ------------------------------------------------------------ every 5 minutes
export async function monitorCron(env, when = new Date()) {
  const now = cairo(when);
  const minutes = now.h * 60 + now.m;
  const inHours = now.trading && minutes >= 10 * 60 + 5 && minutes < 14 * 60 + 30;
  if (inHours) {
    // Clients whose robot was running but whose PC stopped reporting.
    const stale = new Date(when - OFFLINE_AFTER_MIN * 60e3).toISOString();
    const rows = (await env.DB.prepare(`SELECT s.user_id, s.updated_at, s.state, s.mode, s.version FROM status s
      WHERE s.updated_at < ? AND s.updated_at > ? AND NOT EXISTS (SELECT 1 FROM problems p WHERE p.user_id = s.user_id
      AND p.key = 'offline' AND p.ended_at IS NULL)`).bind(stale, new Date(when - 864e5).toISOString()).all()).results || [];
    const out = [];
    for (const r of rows.filter((r) => RUNNING.has(r.state))) {
      const notify = r.mode === "real" || r.mode === "practice";
      await env.DB.prepare(`INSERT INTO problems (user_id, key, level, title, text, version, started_at, notified) VALUES (?,?,?,?,?,?,?,?)`)
        .bind(r.user_id, "offline", "red", "PC offline during market hours",
          "The robot was running but the PC stopped reporting (off, asleep, no internet, or Mo Green closed).", r.version,
          r.updated_at, notify ? 1 : 0).run();
      if (notify) out.push(`🟠 ${await who(env, r.user_id)} (${esc(r.mode)}): PC silent since ${hm(r.updated_at)} while the robot was running.`);
    }
    await toAdmin(env, out);
  }
  if (now.trading && minutes >= SUMMARY_AT[0] * 60 + SUMMARY_AT[1] && (await kvGet(env, "summary_day")) !== now.day) {
    if (await kvGet(env, "admin_chat")) {
      await kvSet(env, "summary_day", now.day);
      await toAdmin(env, [await dailySummary(env, when)]);
    }
  }
}

// ------------------------------------------------------------ today across all clients
function newer(a, b) {
  const pa = String(a || "0").split(".").map(Number), pb = String(b || "0").split(".").map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) > (pb[i] || 0);
  return false;
}

export async function today(env, when = new Date()) {
  const c = cairo(when);
  const { iso: dayStart } = cairoDayStart(when);
  const stale = new Date(when - OFFLINE_AFTER_MIN * 60e3).toISOString();
  const week = new Date(when - 7 * 864e5).toISOString();
  const st = (await env.DB.prepare(`SELECT s.*, u.name FROM status s JOIN users u ON u.id = s.user_id WHERE s.updated_at > ?`)
    .bind(week).all()).results || [];
  const clients = { live_real: 0, live_practice: 0, live_demo: 0, offline: 0, paused: 0, not_trading: 0 };
  const versions = {};
  let latest = "0";
  for (const s of st) {
    const running = RUNNING.has(s.state);
    if (running && s.updated_at < stale) clients.offline++;
    else if (s.state === "paused") clients.paused++;
    else if (running) clients[s.mode === "real" ? "live_real" : s.mode === "practice" ? "live_practice" : "live_demo"]++;
    else clients.not_trading++;
    if (s.version) { versions[s.version] = (versions[s.version] || 0) + 1; if (newer(s.version, latest)) latest = s.version; }
  }
  const daily = (await env.DB.prepare(`SELECT d.*, u.name FROM daily d JOIN users u ON u.id = d.user_id WHERE d.day = ?
    ORDER BY d.pnl ASC`).bind(c.day).all()).results || [];
  const trades = { real: { n: 0, value: 0, pnl: 0, clients: 0 }, practice: { n: 0, value: 0, pnl: 0, clients: 0 } };
  for (const d of daily) {
    const t = trades[d.mode === "real" ? "real" : "practice"];
    t.n += d.buys + d.sells; t.value += d.value; t.pnl += d.pnl; t.clients++;
  }
  const problems = (await env.DB.prepare(`SELECT p.*, u.name FROM problems p JOIN users u ON u.id = p.user_id
    WHERE p.started_at >= ? OR p.ended_at IS NULL ORDER BY p.started_at DESC LIMIT 200`).bind(dayStart).all()).results || [];
  const crashes = (await env.DB.prepare(`SELECT c.id, c.user_id, c.at, c.version, c.kind, c.summary, u.name FROM crashes c
    LEFT JOIN users u ON u.id = c.user_id WHERE c.at >= ? ORDER BY c.at DESC LIMIT 50`).bind(dayStart).all()).results || [];
  return { day: c.day, trading_day: c.trading, clients, versions, latest, trades, daily, problems, crashes };
}

export async function dailySummary(env, when = new Date()) {
  const t = await today(env, when);
  const c = t.clients;
  const lines = [`📊 <b>Mo Green daily summary</b> · ${t.day}`];
  lines.push(`<b>Clients</b>: ${c.live_real} live with real money, ${c.live_practice} practice, ${c.paused} paused, ${c.offline} offline, ${c.not_trading} not trading.`);
  const r = t.trades.real, p = t.trades.practice;
  lines.push((r.n ? `<b>Real money today</b>: ${r.n} trades by ${r.clients} client${r.clients === 1 ? "" : "s"}, EGP ${egp(r.value)} traded, result EGP ${signed(r.pnl)} after fees.`
    : "<b>Real money today</b>: no trades.") + (p.n ? `\nPractice: ${p.n} trades, result EGP ${signed(p.pnl)}.` : ""));
  const worst = t.daily.filter((d) => d.mode === "real" && d.pnl < 0).slice(0, 3);
  if (worst.length) lines.push(`Biggest losses: ${worst.map((d) => `${esc(d.name)} ${signed(d.pnl)}`).join(", ")}.`);
  const probs = t.problems.filter((x) => x.level === "red");
  if (probs.length) {
    const openN = probs.filter((x) => !x.ended_at).length;
    const shown = probs.slice(0, 8).map((x) => `• ${esc(x.name)}: ${esc(x.title)} (${hm(x.started_at)}${x.ended_at ? `, ${duration(x.started_at, x.ended_at)}` : ", still open"})`);
    lines.push(`<b>Problems</b>: ${probs.length} today, ${openN} still open.\n${shown.join("\n")}${probs.length > 8 ? `\n…and ${probs.length - 8} more on the admin page.` : ""}`);
  } else {
    lines.push("<b>Problems</b>: none today. 👍");
  }
  if (t.crashes.length) lines.push(`<b>Crash reports</b>: ${t.crashes.length} (${[...new Set(t.crashes.map((x) => x.name || "?"))].map(esc).join(", ")}).`);
  const old = Object.entries(t.versions).filter(([v]) => v !== t.latest);
  if (old.length) lines.push(`<b>Versions</b>: newest ${esc(t.latest)}; older: ${old.map(([v, n]) => `${esc(v)} ×${n}`).join(", ")}.`);
  return lines.join("\n\n");
}

// ------------------------------------------------------------ admin page
export async function adminMonitor(env) {
  const t = await today(env);
  const week = new Date(Date.now() - 7 * 864e5).toISOString();
  const recent = (await env.DB.prepare(`SELECT p.id, p.user_id, p.key, p.level, p.title, p.text, p.version, p.started_at, p.ended_at, u.name
    FROM problems p JOIN users u ON u.id = p.user_id WHERE p.started_at > ? OR p.ended_at IS NULL
    ORDER BY p.started_at DESC LIMIT 300`).bind(week).all()).results || [];
  const crashes = (await env.DB.prepare(`SELECT c.id, c.user_id, c.at, c.version, c.kind, c.summary, u.name FROM crashes c
    LEFT JOIN users u ON u.id = c.user_id WHERE c.at > ? ORDER BY c.at DESC LIMIT 100`).bind(week).all()).results || [];
  return json({ ok: true, admin_tg: Boolean(await kvGet(env, "admin_chat")), tg_ready: tgReady(env), today: t, problems: recent, crashes });
}

export async function adminCrash(env, id) {
  const c = await env.DB.prepare("SELECT c.*, u.name, u.email FROM crashes c LEFT JOIN users u ON u.id = c.user_id WHERE c.id = ?").bind(id).first();
  return c ? json({ ok: true, crash: c }) : json({ ok: false, error: "Not found." }, 404);
}

export async function userProblems(env, userId) {
  const p = (await env.DB.prepare(`SELECT key, level, title, version, started_at, ended_at FROM problems WHERE user_id = ?
    ORDER BY started_at DESC LIMIT 50`).bind(userId).all()).results || [];
  const c = (await env.DB.prepare(`SELECT id, at, version, kind, summary FROM crashes WHERE user_id = ? ORDER BY at DESC LIMIT 20`)
    .bind(userId).all()).results || [];
  return { problems: p, crashes: c };
}
