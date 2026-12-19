// Run: node cloud/test/monitor.test.mjs  (uses Node's built-in SQLite as a stand-in for Cloudflare D1)
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const out = join(tmpdir(), "mg-worker-test.mjs");
await build({ entryPoints: [fileURLToPath(new URL("../src/worker.js", import.meta.url))], bundle: true, format: "esm", outfile: out, logLevel: "warning" });
const worker = (await import(pathToFileURL(out).href + "?" + Date.now())).default;

function d1() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("../schema.sql", import.meta.url), "utf8"));
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    first: async () => db.prepare(sql).get(...args) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    run: async () => { const r = db.prepare(sql).run(...args); return { meta: { last_row_id: Number(r.lastInsertRowid), changes: r.changes } }; },
  });
  return { prepare: (sql) => stmt(sql), batch: async (list) => Promise.all(list.map((s) => s.run())), raw: db };
}

const sent = [];
globalThis.fetch = async (url, opts) => {
  if (String(url).includes("api.telegram.org")) { sent.push(JSON.parse(opts.body)); return new Response("{}", { status: 200 }); }
  throw new Error("unexpected fetch " + url);
};
const env = { DB: d1(), TOKEN_SECRET: "s", ADMIN_PASSWORD: "pw", TELEGRAM_BOT_TOKEN: "t", TELEGRAM_BOT_USERNAME: "MoGreenAlertsBot",
  TG_WEBHOOK_SECRET: "wh", BUILDS_PER_DAY: "40", MODEL: "x" };
const post = async (path, body, headers = {}) => {
  const r = await worker.fetch(new Request("https://x" + path, { method: "POST", body: JSON.stringify(body), headers }), env);
  return r.json();
};
const admin = (path, body = {}) => post(path, body, { "X-Admin-Password": "pw" });

// A client signs up.
const su = await post("/api/signup", { name: "Mohamed", email: "mo@x.com", mobile: "01000000000", password: "secret123" });
const auth = { Authorization: "Bearer " + su.token };

// The admin links Telegram.
const link = await admin("/api/admin/tg_link");
assert.ok(link.ok && link.url.includes("start=adm_"));
const code = link.url.split("adm_")[1];
const hook = (text) => worker.fetch(new Request("https://x/tg/hook", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": "wh" },
  body: JSON.stringify({ message: { chat: { id: 999 }, from: { language_code: "en" }, text } }) }), env);
await hook("/start adm_" + code);
assert.match(sent.pop().text, /Admin alerts for Mo Green will come to this chat/);
await hook("/start adm_" + code);  // used codes don't work twice
assert.match(sent.pop().text, /expired/);

// A status report with a red problem: the admin hears about it once.
const gw = { key: "unreachable", level: "red", title: "Robot paused: can't reach your broker.",
  text: "Your broker stopped accepting Mo Green's login. api_key=abcd1234efgh5678ijkl9012mnop3456qrst" };
const base = { version: "1.0.55", state: "paused", mode: "real", alerts_admin: [gw], trades: [] };
await post("/api/status", base, auth);
let m = sent.filter((x) => x.chat_id === "999");
assert.equal(m.length, 1); assert.match(m[0].text, /🔴 <b>Mohamed<\/b> \(real, v1.0.55\): Robot paused/);
assert.ok(!m[0].text.includes("abcd1234efgh5678ijkl9012mnop3456qrst"), "keys are hidden");
sent.length = 0;
await post("/api/status", base, auth); // same problem still open: no new message
assert.equal(sent.filter((x) => x.chat_id === "999").length, 0);

// Solved + trades counted into today's totals.
await post("/api/status", { ...base, state: "running", alerts_admin: [],
  trades: [{ uid: "a1", at: "2026-12-17T10:01:00", symbol: "CCAP", side: "buy", qty: 44, price: 5.61 },
           { uid: "a2", at: "2026-12-17T10:30:00", symbol: "CCAP", side: "sell", qty: 44, price: 5.55, pnl: -8.1 }] }, auth);
m = sent.filter((x) => x.chat_id === "999");
assert.equal(m.length, 1); assert.match(m[0].text, /✅ <b>Mohamed<\/b>: solved — Robot paused/);
sent.length = 0;

// The same kind of problem again within 2 hours: recorded, but no second message.
await post("/api/status", base, auth);
assert.equal(sent.filter((x) => x.chat_id === "999").length, 0);
await post("/api/status", { ...base, state: "running", alerts_admin: [] }, auth);
assert.equal(sent.filter((x) => x.chat_id === "999").length, 0, "no 'solved' for an unannounced problem");

// Amber problems go to history and the summary, not to Telegram.
await post("/api/status", { ...base, state: "running", alerts_admin: [{ key: "stocks-ACAMD", level: "amber", title: "ACAMD: 0 of 119 can be sold", text: "" }] }, auth);
assert.equal(sent.filter((x) => x.chat_id === "999").length, 0);

// A crash report: hidden keys, one message, the same error again stays quiet.
let r = await post("/api/crash", { version: "1.0.55", kind: "crash", summary: "KeyError: 'qty'", text: "Traceback...\ntoken=SECRETSECRETSECRETSECRETSECRETSECRET" }, auth);
assert.ok(r.ok && r.kept);
m = sent.filter((x) => x.chat_id === "999"); assert.equal(m.length, 1); assert.match(m[0].text, /💥 <b>Mohamed<\/b> \(v1.0.55\): Mo Green error/);
sent.length = 0;
await post("/api/crash", { version: "1.0.55", kind: "crash", summary: "KeyError: 'qty'", text: "again" }, auth);
assert.equal(sent.filter((x) => x.chat_id === "999").length, 0);
const mon = await admin("/api/admin/monitor");
assert.ok(mon.ok && mon.admin_tg);
assert.equal(mon.crashes.length, 2);
const full = await admin("/api/admin/crash", { id: mon.crashes[1].id });
assert.ok(!full.crash.text.includes("SECRETSECRET"), "crash text scrubbed");
assert.equal(mon.problems.length, 3);
assert.equal(mon.today.trades.real.n, 2);
assert.ok(Math.abs(mon.today.trades.real.pnl - -8.1) < 1e-9);

// The PC goes silent during market hours (Sunday 11:00 Cairo = 09:00 UTC).
const sunday = new Date("2026-12-20T09:00:00Z");
env.DB.raw.prepare("UPDATE status SET updated_at = ?, state = 'running'").run(new Date(sunday - 20 * 60e3).toISOString());
await worker.scheduled({ scheduledTime: sunday.getTime() }, env, { waitUntil: (p) => p });
await new Promise((res) => setTimeout(res, 50));
m = sent.filter((x) => x.chat_id === "999"); assert.equal(m.length, 1); assert.match(m[0].text, /PC silent since 10:40/);
sent.length = 0;
await worker.scheduled({ scheduledTime: sunday.getTime() + 300e3 }, env, { waitUntil: (p) => p });
await new Promise((res) => setTimeout(res, 50));
assert.equal(sent.filter((x) => x.chat_id === "999").length, 0, "offline announced once");
await post("/api/status", { ...base, state: "running", alerts_admin: [] }, auth);
m = sent.filter((x) => x.chat_id === "999"); assert.equal(m.length, 1); assert.match(m[0].text, /back online/);
sent.length = 0;

// Daily summary at 14:50 Cairo, once.
const close = new Date("2026-12-20T12:50:00Z");
await worker.scheduled({ scheduledTime: close.getTime() }, env, { waitUntil: (p) => p });
await new Promise((res) => setTimeout(res, 50));
m = sent.filter((x) => x.chat_id === "999"); assert.equal(m.length, 1);
console.log("----- daily summary -----\n" + m[0].text + "\n-------------------------");
assert.match(m[0].text, /Mo Green daily summary/);
sent.length = 0;
await worker.scheduled({ scheduledTime: close.getTime() + 300e3 }, env, { waitUntil: (p) => p });
await new Promise((res) => setTimeout(res, 50));
assert.equal(sent.filter((x) => x.chat_id === "999").length, 0, "summary once a day");

// User panel carries their problem history.
const det = await admin("/api/admin/user", { id: 1 });
assert.ok(det.user.problems.length >= 3 && det.user.crashes.length === 2);
// Crash endpoint needs a signed-in program.
assert.equal((await post("/api/crash", { summary: "x" })).ok, false);
console.log("ALL MONITOR TESTS PASSED");
