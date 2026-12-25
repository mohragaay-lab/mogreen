CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  mobile TEXT NOT NULL,
  pass_hash TEXT NOT NULL,
  salt TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS builds (
  user_id INTEGER NOT NULL,
  day TEXT NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS status (
  user_id INTEGER PRIMARY KEY,
  updated_at TEXT NOT NULL,
  version TEXT,
  state TEXT,
  mode TEXT,
  system TEXT,
  pause TEXT,
  alerts TEXT,
  positions INTEGER,
  last_check TEXT
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  email TEXT,
  at TEXT NOT NULL,
  kind TEXT NOT NULL,
  text TEXT
);
CREATE INDEX IF NOT EXISTS events_user ON events (user_id, id);
CREATE TABLE IF NOT EXISTS money (
  user_id INTEGER PRIMARY KEY,
  updated_at TEXT NOT NULL,
  mode TEXT,
  limit_egp REAL,
  invested_egp REAL,
  gain_egp REAL,
  cash_egp REAL
);
CREATE TABLE IF NOT EXISTS trades (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  uid TEXT NOT NULL,
  at TEXT NOT NULL,
  mode TEXT,
  symbol TEXT,
  side TEXT,
  qty INTEGER,
  price REAL,
  value REAL,
  UNIQUE (user_id, uid)
);
CREATE INDEX IF NOT EXISTS trades_at ON trades (at);
CREATE TABLE IF NOT EXISTS telegram (
  user_id INTEGER PRIMARY KEY,
  chat_id TEXT NOT NULL,
  linked_at TEXT NOT NULL,
  lang TEXT,
  alert_keys TEXT,
  offline_since TEXT,
  daily_day TEXT,
  detail TEXT,
  running INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS telegram_chat ON telegram (chat_id);
CREATE TABLE IF NOT EXISTS tg_codes (
  code TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  created_at TEXT NOT NULL
);
-- Admin monitoring (19 Dec 2026): problem history, crash reports, daily totals, admin settings.
CREATE TABLE IF NOT EXISTS problems (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  key TEXT NOT NULL,
  level TEXT,
  title TEXT,
  text TEXT,
  version TEXT,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  notified INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS problems_open ON problems (user_id, ended_at);
CREATE INDEX IF NOT EXISTS problems_started ON problems (started_at);
CREATE TABLE IF NOT EXISTS crashes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER,
  at TEXT NOT NULL,
  version TEXT,
  kind TEXT,
  summary TEXT,
  text TEXT
);
CREATE INDEX IF NOT EXISTS crashes_at ON crashes (at);
CREATE TABLE IF NOT EXISTS daily (
  user_id INTEGER NOT NULL,
  day TEXT NOT NULL,
  mode TEXT,
  buys INTEGER DEFAULT 0,
  sells INTEGER DEFAULT 0,
  value REAL DEFAULT 0,
  pnl REAL DEFAULT 0,
  PRIMARY KEY (user_id, day)
);
CREATE TABLE IF NOT EXISTS admin_kv (
  k TEXT PRIMARY KEY,
  v TEXT
);
-- Subscriptions (25 Dec 2026): 7 free days from the first real trade, then paid plans activated by the admin.
CREATE TABLE IF NOT EXISTS subs (
  user_id INTEGER PRIMARY KEY,
  trial_started TEXT,
  trial_ends TEXT,
  plan TEXT,
  paid_from TEXT,
  paid_until TEXT,
  ends_at TEXT,
  n5 INTEGER DEFAULT 0,
  n2 INTEGER DEFAULT 0,
  n0 INTEGER DEFAULT 0,
  updated_at TEXT
);
CREATE INDEX IF NOT EXISTS subs_ends ON subs (ends_at);
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  at TEXT NOT NULL,
  plan TEXT,
  amount REAL,
  method TEXT,
  ref TEXT,
  note TEXT,
  starts TEXT,
  ends TEXT
);
CREATE INDEX IF NOT EXISTS payments_user ON payments (user_id, id);
