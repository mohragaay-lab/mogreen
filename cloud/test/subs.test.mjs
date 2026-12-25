// Run: node cloud/test/subs.test.mjs  (subscriptions: free trial, admin activation, reminders)
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { build } from "esbuild";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const out = join(tmpdir(), "mg-subs-test.mjs");
await build({ entryPoints: [fileURLToPath(new URL("../src/worker.js", import.meta.url))], bundle: true, format: "esm", outfile: out, logLevel: "warning" });
const worker = (await import(pathToFileURL(out).href + "?" + Date.now())).default;
const subsOut = join(tmpdir(), "mg-subs-mod.mjs");
await build({ entryPoints: [fileURLToPath(new URL("../src/subs.js", import.meta.url))], bundle: true, format: "esm", outfile: subsOut, logLevel: "warning" });
const S = await import(pathToFileURL(subsOut).href + "?" + Date.now());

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
const env = { DB: d1(), TOKEN_SECRET: "s", ADMIN_PASSWORD: "pw", TELEGRAM_BOT_TOKEN: "t", TELEGRAM_BOT_USERNAME: "b",
  TG_WEBHOOK_SECRET: "wh", BUILDS_PER_DAY: "40", MODEL: "x" };
const post = async (path, body, headers = {}) => (await worker.fetch(new Request("https://x" + path,
  { method: "POST", body: JSON.stringify(body), headers }), env)).json();
const admin = (path, body = {}) => post(path, body, { "X-Admin-Password": "pw" });

// ---- pure rules
assert.equal(S.addMonths("2027-01-31T10:00:00Z", 1).toISOString(), "2027-02-28T10:00:00.000Z");
assert.equal(S.addMonths("2027-03-15T00:00:00Z", 12).toISOString(), "2028-03-15T00:00:00.000Z");
assert.deepEqual([S.PLANS.m1.price, S.PLANS.m6.price, S.PLANS.m12.price], [200, 1080, 1920]);
assert.equal(S.subView(null, 7).state, "none");
const now = new Date("2027-01-10T08:00:00Z");
// renewing early starts after the current end
assert.equal(S.periodFor({ paid_until: "2027-01-20T00:00:00.000Z" }, "m1", now).start, "2027-01-20T00:00:00.000Z");
// paying during the free week: the paid month starts when the trial ends
assert.equal(S.periodFor({ trial_ends: "2027-01-12T00:00:00.000Z" }, "m1", now).end, "2027-02-12T00:00:00.000Z");
// after it all ended: starts now
assert.equal(S.periodFor({ paid_until: "2027-01-01T00:00:00.000Z" }, "m6", now).end, "2027-07-10T08:00:00.000Z");

// ---- a client
const su = await post("/api/signup", { name: "Mo", email: "mo@x.com", mobile: "01000000000", password: "secret123" });
const auth = { Authorization: "Bearer " + su.token };
const uid = Number(su.token.split(".")[0]);
let r = await post("/api/status", { version: "1", state: "running", mode: "practice", trades: [{ uid: "p1", side: "buy", qty: 1, price: 10, symbol: "A", at: "2027-01-10T10:30:00" }] }, auth);
assert.equal(r.sub.state, "none", "practice trades never start the trial");
r = await post("/api/status", { version: "1", state: "running", mode: "real", trades: [] }, auth);
assert.equal(r.sub.state, "none", "no real trade yet");
r = await post("/api/status", { version: "1", state: "running", mode: "real", trades: [{ uid: "r1", side: "buy", qty: 1, price: 10, symbol: "A", at: "2027-01-10T10:30:00" }] }, auth);
assert.equal(r.sub.state, "trial"); assert.equal(r.sub.days_left, 7); assert.equal(r.sub.code, `MG-${uid}`);
const trialEnds = r.sub.trial_ends;
r = await post("/api/status", { version: "1", state: "running", mode: "real", trades: [{ uid: "r2", side: "sell", qty: 1, price: 11, symbol: "A", at: "2027-01-10T10:30:00" }] }, auth);
assert.equal(r.sub.trial_ends, trialEnds, "the trial starts once only");

// ---- the admin activates 12 months during the trial: it starts when the trial ends
const a = await admin("/api/admin/sub_activate", { id: uid, plan: "m12", ref: "IPN 123" });
assert.ok(a.ok); assert.equal(a.start, trialEnds);
assert.equal(a.sub.state, "trial"); assert.ok(a.sub.days_left > 365);
const u = await admin("/api/admin/user", { id: uid });
assert.equal(u.user.payments.length, 1); assert.equal(u.user.payments[0].amount, 1920);
assert.equal((await admin("/api/admin/sub_activate", { id: uid, plan: "x" })).ok, false);
assert.equal((await post("/api/sub", {}, auth)).sub.plan, "m12");

// ---- reminders: 5 days, 2 days, then ended (once each), only for users with Telegram
env.DB.raw.prepare("INSERT INTO telegram (user_id, chat_id, linked_at, lang) VALUES (?,?,?,?)").run(uid, "555", "x", "ar");
const ends = new Date((await post("/api/sub", {}, auth)).sub.ends);
const at = (days) => new Date(ends.getTime() - days * 864e5);
sent.length = 0;
await S.subCron(env, at(10)); assert.equal(sent.length, 0);
await S.subCron(env, at(4.5)); assert.equal(sent.length, 1); assert.match(sent[0].text, /بعد 5 أيام/);
await S.subCron(env, at(4)); assert.equal(sent.length, 1, "not twice");
await S.subCron(env, at(1.5)); assert.equal(sent.length, 2); assert.match(sent[1].text, /بعد يومين/);
await S.subCron(env, at(-0.1)); assert.equal(sent.length, 3); assert.match(sent[2].text, /خلص/);
await S.subCron(env, at(-1)); assert.equal(sent.length, 3);
// renewing resets the reminders for the new end date
const r2 = await admin("/api/admin/sub_activate", { id: uid, plan: "m1" });
assert.ok(r2.ok); assert.match(sent.at(-1).text, /اتفعّل/);
const row = env.DB.raw.prepare("SELECT n5, n2, n0 FROM subs WHERE user_id = ?").get(uid);
assert.deepEqual([row.n5, row.n2, row.n0], [0, 0, 0]);

// ---- admin correction
const adj = await admin("/api/admin/sub_adjust", { id: uid, days: 3 });
assert.ok(adj.ok);
assert.equal((await admin("/api/admin/sub_adjust", { id: uid, days: 0 })).ok, false);
// admin list shows the end date
const list = await admin("/api/admin/users");
assert.ok(list.users.find((x) => x.id === uid).sub_ends);
console.log("subs tests passed");
