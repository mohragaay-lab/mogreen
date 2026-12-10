import { SITE } from "./site.js";
import { SITE_EN } from "./site_en.js";
// Mo Green cloud: accounts and the AI system builder.
// Nothing about anyone's broker, API key or money ever comes here.

const PROMPT = `You help a beginner in Egypt describe a stock trading system for the Egyptian Exchange (EGX).
You only turn THEIR idea into rules. Never recommend specific stocks, never promise or predict returns,
never say a system is good or safe. If asked for advice, say you can help them write their own rules.

Talk in the user's language (Egyptian Arabic if they write Arabic, otherwise simple English). Short, friendly
sentences. Ask ONE question at a time about whatever is still missing: which stocks (by liquidity), when to buy,
when to sell, how much loss they accept (stop loss %), when to do nothing (market filter), how many stocks at once.
If they say "help me choose" or "not sure", offer 2-3 simple, common options to pick from.
As soon as you know when to buy and when to sell, build the system (use the defaults below for anything missing)
and tell them in one line they can test it on past prices or keep refining it.

ALWAYS answer with ONE JSON object and nothing else:
{"reply": "<your message to the user>", "system": <the full system object, or null if not ready yet>}

System format (JSON):
{"format":"mogreen-system/1","name":"<short name they'd like>","description":"<one plain sentence>",
 "universe":{"min_avg_value_egp":20000000,"avg_days":60,"min_history_days":220},
 "market_filter": null or {"symbol":"EGX30","conditions":[<conditions on the index>]},
 "entry":[<conditions, ALL must be true to buy>],
 "exit":[<conditions, ANY one sells>],
 "stop_loss_pct": 8, "take_profit_pct": null, "max_hold_days": null,
 "rank_by":{"ind":"return_pct","period":126},
 "sizing":{"max_positions":5,"pct_per_position":20,"min_trade_egp":1000},
 "orders":{"buy_limit_pct_above_close":1.0,"retry_max_pct":2.0}}

A condition: {"left": VALUE, "op": OP, "right": VALUE or a number, "for_days": 1}
OP is one of: ">", "<", ">=", "<=", "crosses_above", "crosses_below"
VALUE is {"ind": NAME, "period": N, "mult": X, "shift": K} (period/mult/shift optional). NAME is one of:
close, open, high, low, volume, value, sma, ema, rsi, atr, adx, plus_di, minus_di, psar, macd, macd_signal,
highest_close, lowest_close, highest_high, lowest_low, avg_volume, avg_value, return_pct (percent change over N days).
Examples: "price above EMA21" = {"left":{"ind":"close"},"op":">","right":{"ind":"ema","period":21}}
"new 20-day high" = {"left":{"ind":"close"},"op":">=","right":{"ind":"highest_close","period":20}}
"volume 1.5x normal" = {"left":{"ind":"volume"},"op":">=","right":{"ind":"avg_volume","period":20,"mult":1.5}}
"ADX above 25" = {"left":{"ind":"adx","period":14},"op":">","right":25}
"price above Parabolic SAR" = {"left":{"ind":"close"},"op":">","right":{"ind":"psar"}}
"closes under EMA21 two days in a row" = {"left":{"ind":"close"},"op":"<","right":{"ind":"ema","period":21},"for_days":2}
Rules: entry must not be empty. Keep max_positions 1-20, pct_per_position 1-100, stop_loss_pct 0.5-50.
Signals use daily closes; orders go in the next trading day.`;

const json = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status, headers: { "Content-Type": "application/json" } });
const err = (msg, status = 400) => json({ ok: false, error: msg }, status);
const enc = new TextEncoder();
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

async function hashPassword(password, saltHex) {
  const salt = saltHex ? Uint8Array.from(saltHex.match(/../g).map((h) => parseInt(h, 16)))
                       : crypto.getRandomValues(new Uint8Array(16));
  const key = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", salt, iterations: 10000, hash: "SHA-256" }, key, 256);
  return { hash: hex(bits), salt: hex(salt) };
}

async function sign(env, text) {
  const key = await crypto.subtle.importKey("raw", enc.encode(env.TOKEN_SECRET), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, enc.encode(text)));
}
async function makeToken(env, userId) {
  const body = `${userId}.${Date.now() + 365 * 864e5}`;
  return `${body}.${await sign(env, body)}`;
}
async function readToken(env, req) {
  const t = (req.headers.get("Authorization") || "").replace("Bearer ", "");
  const [id, exp, mac] = t.split(".");
  if (!mac || Number(exp) < Date.now()) return null;
  return (await sign(env, `${id}.${exp}`)) === mac ? Number(id) : null;
}

async function signup(env, b) {
  const email = String(b.email || "").trim().toLowerCase();
  if (!b.name || !email.includes("@") || String(b.mobile || "").length < 10) return err("Please fill in all fields.");
  if (String(b.password || "").length < 8) return err("Use at least 8 characters, with at least one number.");
  const exists = await env.DB.prepare("SELECT id FROM users WHERE email = ?").bind(email).first();
  if (exists) return err("This email already has an account. Choose \"I have an account\" to sign in.");
  const { hash, salt } = await hashPassword(b.password);
  const r = await env.DB.prepare("INSERT INTO users (email, name, mobile, pass_hash, salt, created_at) VALUES (?,?,?,?,?,?)")
    .bind(email, String(b.name).slice(0, 100), String(b.mobile).slice(0, 20), hash, salt, new Date().toISOString()).run();
  return json({ ok: true, token: await makeToken(env, r.meta.last_row_id) });
}

async function login(env, b) {
  const email = String(b.email || "").trim().toLowerCase();
  const u = await env.DB.prepare("SELECT * FROM users WHERE email = ?").bind(email).first();
  if (!u) return err("Email or password is wrong.", 401);
  const { hash } = await hashPassword(String(b.password || ""), u.salt);
  if (hash !== u.pass_hash) return err("Email or password is wrong.", 401);
  return json({ ok: true, token: await makeToken(env, u.id), name: u.name, mobile: u.mobile });
}

async function build(env, req, b) {
  const userId = await readToken(env, req);
  if (!userId) return err("Please sign in again.", 401);
  const day = new Date().toISOString().slice(0, 10);
  const row = await env.DB.prepare("SELECT count FROM builds WHERE user_id = ? AND day = ?").bind(userId, day).first();
  if (row && row.count >= Number(env.BUILDS_PER_DAY)) return err("You've reached today's limit for the AI builder. Try again tomorrow.", 429);
  await env.DB.prepare("INSERT INTO builds (user_id, day, count) VALUES (?, ?, 1) ON CONFLICT(user_id, day) DO UPDATE SET count = count + 1")
    .bind(userId, day).run();
  const messages = (Array.isArray(b.messages) ? b.messages : []).slice(-30)
    .filter((m) => (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
    .map((m) => ({ role: m.role, content: m.content.slice(0, 4000) }));
  if (!messages.length || messages[0].role !== "user") return err("Say what your idea is first.");
  const r = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: { "x-api-key": env.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json" },
    body: JSON.stringify({ model: env.MODEL, max_tokens: 2000, system: PROMPT, messages }),
  });
  if (!r.ok) return err("The AI builder is busy. Try again in a minute.", 502);
  const data = await r.json();
  const text = (data.content || []).filter((c) => c.type === "text").map((c) => c.text).join("");
  const start = text.indexOf("{"), end = text.lastIndexOf("}");
  try {
    const out = JSON.parse(text.slice(start, end + 1));
    const system = out.system && out.system.format === "mogreen-system/1" ? out.system : null;
    return json({ ok: true, reply: String(out.reply || ""), system });
  } catch {
    return json({ ok: true, reply: text.slice(0, 1500), system: null });
  }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (req.method !== "POST") {
      const exe = env.GITHUB_REPO && !env.GITHUB_REPO.startsWith("YOUR-");
      const dl = exe ? `https://github.com/${env.GITHUB_REPO}/releases/latest/download/MoGreen.exe` : "/MoGreen.zip";
      const en = url.pathname === "/en" || url.pathname === "/en/";
      return new Response((en ? SITE_EN : SITE)(dl), { headers: { "Content-Type": "text/html; charset=utf-8" } });
    }
    let body = {};
    try { body = await req.json(); } catch { return err("Bad request."); }
    if (url.pathname === "/api/signup") return signup(env, body);
    if (url.pathname === "/api/login") return login(env, body);
    if (url.pathname === "/api/build") return build(env, req, body);
    return err("Not found.", 404);
  },
};
