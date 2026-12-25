// Subscriptions (25 Dec 2026).
// - Demo and practice mode are always free.
// - 7 free days start at the user's FIRST real-money trade (once per account).
// - Plans: 1 month EGP 200, 6 months EGP 1,080 (10% off), 12 months EGP 1,920 (20% off).
// - Payment for now: Instapay to the admin's mobile; the user sends the screenshot on WhatsApp with their
//   email and payment code, and the admin activates the plan on the admin page. Card payment: coming soon.
// - A paid period starts when the current one (trial or paid) ends, so renewing early loses nothing.
// - When everything has ended, the robot stops BUYING but keeps selling (stop losses and exits still run).
// - Reminders 5 and 2 days before the end, and on the day it ends: on screen and on Telegram.
import { tgSend } from "./telegram.js";

export const TRIAL_DAYS = 7;
export const PLANS = {
  m1: { months: 1, price: 200, full: 200, en: "1 month", ar: "شهر" },
  m6: { months: 6, price: 1080, full: 1200, en: "6 months", ar: "6 شهور" },
  m12: { months: 12, price: 1920, full: 2400, en: "12 months", ar: "12 شهر", best: true },
};
export const PAY = { instapay: "01006835328", whatsapp: "201006835328", card: false };

const DAY = 864e5;
const iso = (d) => new Date(d).toISOString();

export function addMonths(when, n) {
  const d = new Date(when);
  const day = d.getUTCDate();
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() + n);
  const last = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
  d.setUTCDate(Math.min(day, last)); // 31 Jan + 1 month = 28/29 Feb, not 3 Mar
  return d;
}

export const payCode = (userId) => `MG-${userId}`;

/** What the user has now. row: the subs row or null. */
export function subView(row, userId, now = new Date()) {
  const t = now.getTime();
  const trialEnds = row && row.trial_ends ? new Date(row.trial_ends).getTime() : null;
  const paidUntil = row && row.paid_until ? new Date(row.paid_until).getTime() : null;
  const ends = Math.max(trialEnds || 0, paidUntil || 0) || null;
  let state = "none"; // no real trade yet: the free trial hasn't started
  if (ends) state = t >= ends ? "expired" : trialEnds && t < trialEnds ? "trial" : "active";
  const view = {
    state,
    trial_started: row ? row.trial_started || null : null,
    trial_ends: trialEnds ? iso(trialEnds) : null,
    paid_from: row ? row.paid_from || null : null,
    paid_until: paidUntil ? iso(paidUntil) : null,
    plan: row ? row.plan || null : null,
    ends: ends ? iso(ends) : null,
    days_left: ends ? Math.max(0, Math.ceil((ends - t) / DAY)) : null,
    code: payCode(userId),
    plans: PLANS, pay: PAY, trial_days: TRIAL_DAYS,
  };
  return view;
}

/** When a payment for `plan` bought at `now` starts and ends (after whatever is still running). */
export function periodFor(row, plan, now = new Date()) {
  const p = PLANS[plan];
  if (!p) throw new Error("Unknown plan");
  const ends = Math.max(row && row.trial_ends ? Date.parse(row.trial_ends) : 0, row && row.paid_until ? Date.parse(row.paid_until) : 0);
  const start = new Date(Math.max(now.getTime(), ends || 0));
  return { start: iso(start), end: iso(addMonths(start, p.months)) };
}

export async function getSub(env, userId) {
  try { return await env.DB.prepare("SELECT * FROM subs WHERE user_id = ?").bind(userId).first(); } catch { return null; }
}

/** Called with every status report: the first real-money trade starts the free trial. */
export async function subOnStatus(env, userId, mode, newTrades, now = new Date()) {
  let row = await getSub(env, userId);
  if (mode === "real" && newTrades.length && !(row && row.trial_started)) {
    const ends = iso(now.getTime() + TRIAL_DAYS * DAY);
    await env.DB.prepare(`INSERT INTO subs (user_id, trial_started, trial_ends, ends_at, updated_at) VALUES (?,?,?,?,?)
      ON CONFLICT(user_id) DO UPDATE SET trial_started=excluded.trial_started, trial_ends=excluded.trial_ends,
      ends_at=MAX(COALESCE(subs.paid_until,''), excluded.trial_ends), updated_at=excluded.updated_at`)
      .bind(userId, iso(now), ends, ends, iso(now)).run();
    row = await getSub(env, userId);
  }
  return subView(row, userId, now);
}

export async function subActivate(env, userId, plan, ref, note, now = new Date()) {
  if (!PLANS[plan]) return { ok: false, error: "Choose a plan." };
  const u = await env.DB.prepare("SELECT id, email FROM users WHERE id = ?").bind(userId).first();
  if (!u) return { ok: false, error: "User not found." };
  const row = await getSub(env, userId);
  const { start, end } = periodFor(row, plan, now);
  const endsAt = [end, row && row.trial_ends].filter(Boolean).sort().pop();
  await env.DB.prepare(`INSERT INTO subs (user_id, plan, paid_from, paid_until, ends_at, n5, n2, n0, updated_at) VALUES (?,?,?,?,?,0,0,0,?)
    ON CONFLICT(user_id) DO UPDATE SET plan=excluded.plan, paid_from=COALESCE(subs.paid_from, excluded.paid_from),
    paid_until=excluded.paid_until, ends_at=excluded.ends_at, n5=0, n2=0, n0=0, updated_at=excluded.updated_at`)
    .bind(userId, plan, start, end, endsAt, iso(now)).run();
  await env.DB.prepare(`INSERT INTO payments (user_id, at, plan, amount, method, ref, note, starts, ends) VALUES (?,?,?,?,?,?,?,?,?)`)
    .bind(userId, iso(now), plan, PLANS[plan].price, "instapay", String(ref || "").slice(0, 80), String(note || "").slice(0, 200), start, end).run();
  const chat = await env.DB.prepare("SELECT chat_id, lang FROM telegram WHERE user_id = ?").bind(userId).first();
  if (chat) {
    const d = end.slice(0, 10);
    const text = chat.lang === "ar"
      ? `✅ <b>اشتراكك في Mo Green اتفعّل</b>\n${PLANS[plan].ar}، لحد ${d}. شكراً!`
      : `✅ <b>Your Mo Green subscription is active</b>\n${PLANS[plan].en}, until ${d}. Thank you!`;
    try { await tgSend(env, chat.chat_id, text); } catch { /* the activation stands even if the message fails */ }
  }
  return { ok: true, start, end, sub: subView(await getSub(env, userId), userId, now) };
}

/** Admin correction: move the end date by some days (negative to take days off). */
export async function subAdjust(env, userId, days, now = new Date()) {
  const n = Math.round(Number(days));
  if (!n || Math.abs(n) > 400) return { ok: false, error: "Days must be between -400 and 400." };
  const row = await getSub(env, userId);
  const base = row && row.paid_until ? Date.parse(row.paid_until) : Math.max(now.getTime(), row && row.trial_ends ? Date.parse(row.trial_ends) : 0);
  const until = iso(base + n * DAY);
  const endsAt = [until, row && row.trial_ends].filter(Boolean).sort().pop();
  await env.DB.prepare(`INSERT INTO subs (user_id, plan, paid_until, ends_at, n5, n2, n0, updated_at) VALUES (?,?,?,?,0,0,0,?)
    ON CONFLICT(user_id) DO UPDATE SET paid_until=excluded.paid_until, ends_at=excluded.ends_at,
    plan=COALESCE(subs.plan, excluded.plan), n5=0, n2=0, n0=0, updated_at=excluded.updated_at`)
    .bind(userId, (row && row.plan) || "manual", until, endsAt, iso(now)).run();
  await env.DB.prepare(`INSERT INTO payments (user_id, at, plan, amount, method, ref, note, starts, ends) VALUES (?,?,?,?,?,?,?,?,?)`)
    .bind(userId, iso(now), "adjust", 0, "admin", "", `${n > 0 ? "+" : ""}${n} days`, iso(base), until).run();
  return { ok: true, sub: subView(await getSub(env, userId), userId, now) };
}

export async function subPayments(env, userId) {
  try {
    const r = await env.DB.prepare("SELECT at, plan, amount, method, ref, note, starts, ends FROM payments WHERE user_id = ? ORDER BY id DESC LIMIT 30").bind(userId).all();
    return r.results || [];
  } catch { return []; }
}

const MSG = {
  en: {
    5: (d) => `⏳ <b>Your Mo Green subscription ends in 5 days</b> (${d}).\nRenew from the program: Subscription → Renew. Renewing now keeps your remaining days.`,
    2: (d) => `⚠️ <b>Your Mo Green subscription ends in 2 days</b> (${d}).\nRenew now so your robot keeps buying. Subscription → Renew in the program.`,
    0: () => `⛔ <b>Your Mo Green subscription has ended.</b>\nYour robot stopped buying new stocks. It still sells by your rules (stop losses and exits), so you're protected. Renew from the program to start buying again.`,
  },
  ar: {
    5: (d) => `⏳ <b>اشتراكك في Mo Green هيخلص بعد 5 أيام</b> (${d}).\nجدّده من البرنامج: الاشتراك ← جدّد. لو جدّدت دلوقتي الأيام الباقية مش بتضيع.`,
    2: (d) => `⚠️ <b>اشتراكك في Mo Green هيخلص بعد يومين</b> (${d}).\nجدّده دلوقتي علشان الروبوت يكمّل شراء. الاشتراك ← جدّد في البرنامج.`,
    0: () => `⛔ <b>اشتراكك في Mo Green خلص.</b>\nالروبوت وقف شراء أسهم جديدة. لسه بيبيع بقواعدك (وقف الخسارة والخروج)، فإنت محمي. جدّد من البرنامج علشان يرجع يشتري.`,
  },
};

/** Every 5 minutes: Telegram reminders 5 and 2 days before the end, and when it ends (once each). */
export async function subCron(env, now = new Date()) {
  let rows;
  try {
    rows = await env.DB.prepare(`SELECT s.user_id, s.ends_at, s.n5, s.n2, s.n0, t.chat_id, t.lang FROM subs s
      JOIN telegram t ON t.user_id = s.user_id WHERE s.ends_at IS NOT NULL AND s.ends_at > ? AND (s.n5 = 0 OR s.n2 = 0 OR s.n0 = 0)`)
      .bind(iso(now.getTime() - 3 * DAY)).all();
  } catch { return; }
  for (const r of rows.results || []) {
    const left = (Date.parse(r.ends_at) - now.getTime()) / DAY;
    const L = MSG[r.lang === "ar" ? "ar" : "en"];
    const d = r.ends_at.slice(0, 10);
    let which = null;
    if (left <= 0 && !r.n0) which = 0;
    else if (left > 0 && left <= 2 && !r.n2) which = 2;
    else if (left > 2 && left <= 5 && !r.n5) which = 5;
    if (which === null) continue;
    try { await tgSend(env, r.chat_id, L[which](d)); } catch { continue; }
    // Mark this one and any earlier one, so a late start doesn't send three messages at once.
    const set = which === 0 ? "n0=1, n2=1, n5=1" : which === 2 ? "n2=1, n5=1" : "n5=1";
    await env.DB.prepare(`UPDATE subs SET ${set} WHERE user_id = ?`).bind(r.user_id).run();
  }
}
