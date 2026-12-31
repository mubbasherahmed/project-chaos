"""
C.H.A.O.S. vault: the local SQLite database (SRS Section 6, Figure 6.1).

Seven tables: Sessions, Messages, NotesAndFacts, TasksAndReminders, Habits, HabitLogs and
SettingsAndAudit. Every write is committed immediately (WAL + synchronous=FULL), so a crash or
power cut loses nothing that was already said.

On first use the vault imports the older chaos_data.db (or the JSON files of the very first
versions). The old file is only read, never changed, except when the user erases their
conversation history: then the old copies of the chats are erased as well.
"""
import datetime
import json
import os
import re
import sqlite3
import threading

SCHEMA = """
CREATE TABLE IF NOT EXISTS Sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 120),
    file_ref   TEXT UNIQUE,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    pinned     INTEGER NOT NULL DEFAULT 0 CHECK (pinned IN (0, 1))
);
CREATE TABLE IF NOT EXISTS Messages (
    msg_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES Sessions(session_id) ON DELETE CASCADE,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content    TEXT NOT NULL,
    language   TEXT,
    latency_ms INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON Messages(session_id, msg_id);
CREATE TABLE IF NOT EXISTS NotesAndFacts (
    item_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    kind         TEXT NOT NULL CHECK (kind IN ('note', 'fact')),
    key_or_title TEXT NOT NULL DEFAULT '',
    body_value   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notes_facts_kind ON NotesAndFacts(kind, item_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_fact_key ON NotesAndFacts(key_or_title) WHERE kind = 'fact';
CREATE TABLE IF NOT EXISTS TasksAndReminders (
    task_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL,
    priority   TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('high', 'medium', 'low')),
    due_at     TEXT,
    status     TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done')),
    kind       TEXT NOT NULL CHECK (kind IN ('task', 'reminder')),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_kind ON TasksAndReminders(kind, status);
CREATE TABLE IF NOT EXISTS Habits (
    habit_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL UNIQUE,
    current_streak INTEGER NOT NULL DEFAULT 0 CHECK (current_streak >= 0),
    best_streak    INTEGER NOT NULL DEFAULT 0 CHECK (best_streak >= 0)
);
CREATE TABLE IF NOT EXISTS HabitLogs (
    log_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    habit_id  INTEGER NOT NULL REFERENCES Habits(habit_id) ON DELETE CASCADE,
    log_date  TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 1,
    UNIQUE (habit_id, log_date)
);
CREATE TABLE IF NOT EXISTS SettingsAndAudit (
    pref_key      TEXT PRIMARY KEY,
    pref_value    TEXT,          -- JSON
    pin_hash      TEXT,          -- JSON: salt, PBKDF2-HMAC-SHA256 hash, rounds (row 'pin_hash' only)
    ram_metric_mb REAL           -- last measured RAM (row 'metric.chaos_ram_mb' only)
);
"""

METRIC_HISTORY = 500  # measurements kept per metric
LEGACY_JSON = {"chaos_memory.json": "memory", "chaos_todo.json": "todos",
               "chaos_reminders.json": "reminders", "chaos_habits.json": "habits"}


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _title(text):
    text = " ".join(str(text or "").split())
    return (text[:57] + "...") if len(text) > 60 else (text or "Conversation")


def streaks(dates, today=None):
    """(current, best) run of consecutive days in a list of 'YYYY-MM-DD' strings.
    The current run still counts if it ended yesterday: today isn't over yet."""
    days = sorted({datetime.date.fromisoformat(d) for d in dates})
    if not days:
        return 0, 0
    best = run = 1
    for a, b in zip(days, days[1:]):
        run = run + 1 if (b - a).days == 1 else 1
        best = max(best, run)
    today = today or datetime.date.today()
    return (run if (today - days[-1]).days <= 1 else 0), best


class Vault:
    def __init__(self, data_dir):
        self.dir = data_dir
        self.path = os.path.join(data_dir, "chaos_vault.db")
        self.old_path = os.path.join(data_dir, "chaos_data.db")
        self.lock = threading.RLock()
        self.session_id = None  # created when the first message of a conversation is saved
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA secure_delete=ON")  # erased chats are overwritten on disk
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self._migrate()

    # ------------------------------------------------------------ basics
    def write(self, sql, params=()):
        with self.lock, self.conn:  # 'with conn' commits, or rolls back on an error
            return self.conn.execute(sql, params).lastrowid

    def read(self, sql, params=()):
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    def close(self):
        with self.lock:
            self.conn.close()

    # ------------------------------------------------------------ settings, PIN, measurements
    def get(self, key, default=None):
        column = "pin_hash" if key == "pin_hash" else "pref_value"
        rows = self.read(f"SELECT {column} FROM SettingsAndAudit WHERE pref_key = ?", (key,))
        if not rows or rows[0][0] is None:
            return default
        try:
            return json.loads(rows[0][0])
        except ValueError:
            return default

    def _set(self, key, value):
        column = "pin_hash" if key == "pin_hash" else "pref_value"
        self.conn.execute(
            f"INSERT INTO SettingsAndAudit (pref_key, {column}) VALUES (?, ?) "
            f"ON CONFLICT(pref_key) DO UPDATE SET {column} = excluded.{column}",
            (key, json.dumps(value, ensure_ascii=False)))

    def set(self, key, value):
        with self.lock, self.conn:
            self._set(key, value)

    def delete_setting(self, key):
        self.write("DELETE FROM SettingsAndAudit WHERE pref_key = ?", (key,))

    def add_metric(self, name, value):
        with self.lock, self.conn:
            values = self.get("metric." + name, [])
            values.append([now(), round(float(value), 4)])
            self._set("metric." + name, values[-METRIC_HISTORY:])
            if name == "chaos_ram_mb":
                self.conn.execute("UPDATE SettingsAndAudit SET ram_metric_mb = ? WHERE pref_key = ?",
                                  (float(value), "metric." + name))

    def metric_values(self, name, limit=20):
        return [v for _, v in self.get("metric." + name, [])[-limit:]]

    # ------------------------------------------------------------ sessions and messages
    def new_session(self):
        """The next message starts a new conversation."""
        with self.lock:
            self.session_id = None

    def open_session(self, session_id):
        if not self.read("SELECT 1 FROM Sessions WHERE session_id = ?", (session_id,)):
            return False
        with self.lock:
            self.session_id = session_id
        return True

    def add_message(self, role, content, language=None, latency_ms=None):
        with self.lock, self.conn:
            stamp = now()
            if self.session_id is None:
                self.session_id = self.conn.execute(
                    "INSERT INTO Sessions (title, created_at, updated_at) VALUES (?, ?, ?)",
                    (_title(content if role == "user" else "Conversation"), stamp, stamp)).lastrowid
            elif role == "user" and not self.conn.execute(
                    "SELECT 1 FROM Messages WHERE session_id = ? AND role = 'user' LIMIT 1", (self.session_id,)).fetchone():
                self.conn.execute("UPDATE Sessions SET title = ? WHERE session_id = ?", (_title(content), self.session_id))
            self.conn.execute(
                "INSERT INTO Messages (session_id, role, content, language, latency_ms, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (self.session_id, role, str(content), language, latency_ms, stamp))
            self.conn.execute("UPDATE Sessions SET updated_at = ? WHERE session_id = ?", (stamp, self.session_id))

    def messages(self, session_id=None, limit=None):
        """Messages, oldest first: of one session, or the latest ones of all sessions."""
        where, params = ("WHERE session_id = ? ", [session_id]) if session_id else ("", [])
        sql = f"SELECT role, content, created_at FROM Messages {where}ORDER BY msg_id DESC"
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        return [{"role": r, "content": c, "timestamp": t} for r, c, t in reversed(self.read(sql, params))]

    def sessions(self, limit=30):
        rows = self.read(
            "SELECT s.session_id, s.title, s.created_at, s.updated_at, s.pinned, COUNT(m.msg_id) FROM Sessions s "
            "LEFT JOIN Messages m ON m.session_id = s.session_id GROUP BY s.session_id "
            "ORDER BY s.pinned DESC, s.updated_at DESC, s.session_id DESC LIMIT ?", (limit,))
        return [{"id": i, "title": t, "day": c[:10], "updated": u, "pinned": bool(p), "count": n}
                for i, t, c, u, p, n in rows]

    def clear_history(self):
        """Erase every conversation, including the copies older versions left behind."""
        with self.lock:
            with self.conn:
                self.conn.execute("DELETE FROM Messages")
                self.conn.execute("DELETE FROM Sessions")
                self._set("llm_context", [])
            self.session_id = None
            self.conn.execute("VACUUM")
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            if os.path.exists(self.old_path):
                old = sqlite3.connect(self.old_path)
                try:
                    old.execute("PRAGMA secure_delete=ON")
                    names = {n for (n,) in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                    if "conversations" in names:
                        old.execute("DELETE FROM conversations")
                    if "store" in names:
                        old.execute("DELETE FROM store WHERE name = 'llm_context'")
                    old.commit()
                    old.execute("VACUUM")
                    old.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                finally:
                    old.close()
            for folder in (self.dir, os.path.join(self.dir, "backup", "legacy_data")):
                path = os.path.join(folder, "conversation_history.json")
                if os.path.exists(path):
                    os.remove(path)

    # ------------------------------------------------------------ notes and facts
    def add_note(self, text):
        return self.write("INSERT INTO NotesAndFacts (kind, key_or_title, body_value, updated_at) VALUES ('note', ?, ?, ?)",
                          (_title(text), text, now()))

    def update_note(self, note_id, text):
        self.write("UPDATE NotesAndFacts SET key_or_title = ?, body_value = ?, updated_at = ? WHERE item_id = ? AND kind = 'note'",
                   (_title(text), text, now(), note_id))

    def delete_note(self, note_id):
        self.write("DELETE FROM NotesAndFacts WHERE item_id = ? AND kind = 'note'", (note_id,))

    def notes(self, limit=200):
        return [{"id": i, "content": c, "timestamp": t} for i, c, t in self.read(
            "SELECT item_id, body_value, updated_at FROM NotesAndFacts WHERE kind = 'note' ORDER BY item_id DESC LIMIT ?", (limit,))]

    def facts(self):
        return {k: {"value": v, "timestamp": t} for k, v, t in self.read(
            "SELECT key_or_title, body_value, updated_at FROM NotesAndFacts WHERE kind = 'fact' ORDER BY item_id")}

    def set_fact(self, key, value):
        self.write("INSERT INTO NotesAndFacts (kind, key_or_title, body_value, updated_at) VALUES ('fact', ?, ?, ?) "
                   "ON CONFLICT(key_or_title) WHERE kind = 'fact' DO UPDATE SET body_value = excluded.body_value, "
                   "updated_at = excluded.updated_at", (key.strip().lower(), str(value), now()))

    def delete_fact(self, key):
        with self.lock, self.conn:
            return self.conn.execute("DELETE FROM NotesAndFacts WHERE kind = 'fact' AND key_or_title = ?",
                                     (key.strip().lower(),)).rowcount > 0

    # ------------------------------------------------------------ tasks and reminders
    def items(self, kind):
        return [{"id": i, "title": t, "priority": p, "due_at": d, "done": s == "done", "created": c}
                for i, t, p, d, s, c in self.read(
                "SELECT task_id, title, priority, due_at, status, created_at FROM TasksAndReminders "
                "WHERE kind = ? ORDER BY task_id", (kind,))]

    def add_item(self, kind, title, priority="medium", due_at=None):
        return self.write("INSERT INTO TasksAndReminders (title, priority, due_at, kind, created_at) VALUES (?, ?, ?, ?, ?)",
                          (title, priority if priority in ("high", "medium", "low") else "medium", due_at, kind, now()))

    def update_item(self, item_id, title=None, priority=None, done=None, due_at=None):
        sets, params = [], []
        for column, value in (("title", title), ("priority", priority), ("due_at", due_at),
                              ("status", None if done is None else ("done" if done else "pending"))):
            if value is not None:
                sets.append(f"{column} = ?")
                params.append(value)
        if sets:
            self.write(f"UPDATE TasksAndReminders SET {', '.join(sets)} WHERE task_id = ?", (*params, item_id))

    def delete_item(self, item_id):
        self.write("DELETE FROM TasksAndReminders WHERE task_id = ?", (item_id,))

    # ------------------------------------------------------------ habits
    def track_habit(self, name, day=None):
        """Log a habit once per date. Returns (newly logged, current streak, best streak)."""
        name = name.strip().lower()
        with self.lock, self.conn:
            self.conn.execute("INSERT OR IGNORE INTO Habits (name) VALUES (?)", (name,))
            habit = self.conn.execute("SELECT habit_id FROM Habits WHERE name = ?", (name,)).fetchone()[0]
            added = self.conn.execute("INSERT OR IGNORE INTO HabitLogs (habit_id, log_date) VALUES (?, ?)",
                                      (habit, day or datetime.date.today().isoformat())).rowcount > 0
            current, best = streaks([d for (d,) in self.conn.execute(
                "SELECT log_date FROM HabitLogs WHERE habit_id = ? AND completed = 1", (habit,))])
            self.conn.execute("UPDATE Habits SET current_streak = ?, best_streak = ? WHERE habit_id = ?", (current, best, habit))
        return added, current, best

    def habits(self):
        out = []
        for habit, name in self.read("SELECT habit_id, name FROM Habits ORDER BY name"):
            dates = [d for (d,) in self.read("SELECT log_date FROM HabitLogs WHERE habit_id = ? AND completed = 1 ORDER BY log_date", (habit,))]
            current, best = streaks(dates)
            out.append({"id": habit, "name": name, "current": current, "best": best, "dates": dates})
        return out

    def delete_habit(self, habit_id):
        self.write("DELETE FROM Habits WHERE habit_id = ?", (habit_id,))

    # ------------------------------------------------------------ import from older versions
    def _migrate(self):
        if self.get("migrated"):
            return
        source, store, talk, notes, settings, metrics = None, {}, [], [], {}, []
        if os.path.exists(self.old_path):
            source = "chaos_data.db"
            old = sqlite3.connect(self.old_path)
            try:
                old.execute("PRAGMA query_only=ON")
                names = {n for (n,) in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                if "conversations" in names:
                    talk = old.execute("SELECT timestamp, role, content, language FROM conversations ORDER BY id").fetchall()
                if "notes" in names:
                    notes = old.execute("SELECT timestamp, content FROM notes ORDER BY id").fetchall()
                if "store" in names:
                    store = {n: json.loads(d) for n, d in old.execute("SELECT name, data FROM store")}
                if "settings" in names:
                    settings = {k: json.loads(v) for k, v in old.execute("SELECT key, value FROM settings")}
                if "metrics" in names:
                    metrics = old.execute("SELECT timestamp, name, value FROM metrics ORDER BY id").fetchall()
            finally:
                old.close()
        else:
            for filename, name in LEGACY_JSON.items():
                data = self._read_json(filename)
                if data is not None:
                    store[name], source = data, "JSON files"
            history = self._read_json("conversation_history.json")
            if isinstance(history, list):
                source = "JSON files"
                stamp = datetime.datetime.fromtimestamp(os.path.getmtime(
                    os.path.join(self.dir, "conversation_history.json"))).isoformat(timespec="seconds")
                talk = [(stamp, m.get("role"), m.get("content"), None) for m in history if isinstance(m, dict)]
            notes_path = os.path.join(self.dir, "workspace", "notes.txt")
            if os.path.exists(notes_path):
                source = "JSON files"
                with open(notes_path, encoding="utf-8") as f:
                    for line in f:
                        m = re.match(r"\[(.+?)\]\s*(.+)", line.strip())
                        if m:
                            notes.append((m.group(1).replace(" ", "T"), m.group(2)))

        # One transaction: either everything is imported or nothing is, and it is retried next time
        with self.lock, self.conn:
            c, by_day = self.conn, {}
            for stamp, role, content, language in talk:
                if role not in ("user", "assistant", "system") or not content:
                    continue
                day = stamp[:10]
                if day not in by_day:
                    first = next((x[2] for x in talk if x[0][:10] == day and x[1] == "user" and x[2]), "Conversation")
                    by_day[day] = c.execute("INSERT INTO Sessions (title, file_ref, created_at, updated_at) VALUES (?, ?, ?, ?)",
                                            (_title(first), "import:" + day, stamp, stamp)).lastrowid
                c.execute("INSERT INTO Messages (session_id, role, content, language, created_at) VALUES (?, ?, ?, ?, ?)",
                          (by_day[day], role, content, language, stamp))
                c.execute("UPDATE Sessions SET updated_at = ? WHERE session_id = ?", (stamp, by_day[day]))
            for stamp, content in notes:
                c.execute("INSERT INTO NotesAndFacts (kind, key_or_title, body_value, updated_at) VALUES ('note', ?, ?, ?)",
                          (_title(content), content, stamp))
            for key, v in (store.get("memory") or {}).items():
                value, stamp = (v.get("value", ""), v.get("timestamp")) if isinstance(v, dict) else (v, None)
                c.execute("INSERT OR REPLACE INTO NotesAndFacts (kind, key_or_title, body_value, updated_at) VALUES ('fact', ?, ?, ?)",
                          (key.strip().lower(), str(value), stamp or now()))
            for t in store.get("todos") or []:
                c.execute("INSERT INTO TasksAndReminders (title, priority, status, kind, created_at) VALUES (?, ?, ?, 'task', ?)",
                          (t.get("task", ""), t.get("priority") if t.get("priority") in ("high", "medium", "low") else "medium",
                           "done" if t.get("done") else "pending", t.get("created") or now()))
            for r in store.get("reminders") or []:
                due = r.get("time") or now()
                done = r.get("triggered") or due <= datetime.datetime.now().isoformat()
                c.execute("INSERT INTO TasksAndReminders (title, due_at, status, kind, created_at) VALUES (?, ?, ?, 'reminder', ?)",
                          (r.get("message", ""), due, "done" if done else "pending", now()))
            for name, h in (store.get("habits") or {}).items():
                c.execute("INSERT OR IGNORE INTO Habits (name) VALUES (?)", (name.strip().lower(),))
                habit = c.execute("SELECT habit_id FROM Habits WHERE name = ?", (name.strip().lower(),)).fetchone()[0]
                dates = [d for d in h.get("dates", []) if re.fullmatch(r"\d{4}-\d\d-\d\d", str(d))]
                for d in dates:
                    c.execute("INSERT OR IGNORE INTO HabitLogs (habit_id, log_date) VALUES (?, ?)", (habit, d))
                c.execute("UPDATE Habits SET current_streak = ?, best_streak = ? WHERE habit_id = ?", (*streaks(dates), habit))
            for key, value in settings.items():
                if key != "legacy_migrated":
                    self._set(key, value)
            if store.get("llm_context"):
                self._set("llm_context", store["llm_context"])
            grouped = {}
            for stamp, name, value in metrics:
                grouped.setdefault(name, []).append([stamp, value])
            for name, values in grouped.items():
                self._set("metric." + name, values[-METRIC_HISTORY:])
            self._set("migrated", {"from": source, "at": now()})
        if source:
            print(f"[Vault] Imported {len(talk)} messages, {len(notes)} notes and other data from {source}; "
                  "the old data was left in place")

    def _read_json(self, filename):
        path = os.path.join(self.dir, filename)
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as e:
            print(f"[Vault] Skipped {filename}: {e}")
            return None
