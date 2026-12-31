"""Tests for the vault, the command layer and the safety gates. Run: py -3.11 -m pytest tests -q
They use a temporary data folder and never touch real files, the mouse, or the PC's power state."""
import datetime
import json
import os
import sqlite3
import sys
import tempfile
import time

import pytest

os.environ["CHAOS_DATA_DIR"] = tempfile.mkdtemp(prefix="chaos_test_")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import CHAOS as E  # noqa: E402
import chaos_commands as C  # noqa: E402
import chaos_tools as T  # noqa: E402
import gesture_actions as GA  # noqa: E402
import gesture_control as G  # noqa: E402
from chaos_vault import Vault, streaks  # noqa: E402


@pytest.fixture(autouse=True)
def safe(monkeypatch):
    """Record what CHAOS would do instead of doing it."""
    log = {"said": [], "ran": [], "ui": []}

    def speak(text, *a, **k):
        log["said"].append(text)
        return False, None

    def note(name, result=True):
        def fn(*a, **k):
            log["ran"].append((name, *a))
            return result
        return fn
    monkeypatch.setattr(E, "speak", speak)
    monkeypatch.setattr(E, "ui_hook", lambda kind, data: log["ui"].append((kind, data)) or ("no_pin" if kind == "lock" else True))
    for name in ("shutdown_pc", "lock_pc", "manage_window", "set_volume", "play_audio"):
        monkeypatch.setattr(E, name, note(name))
    monkeypatch.setattr(E, "empty_recycle_bin", note("empty_recycle_bin", "Recycle Bin emptied."))
    monkeypatch.setattr(E, "clear_temp_files", note("clear_temp_files", "Cleared."))
    monkeypatch.setattr(E, "launch_app", note("launch_app", (True, "app")))
    monkeypatch.setattr(E, "close_app", note("close_app", (True, "app")))
    monkeypatch.setattr(E, "media_control", note("media", (True, "x")))
    monkeypatch.setattr(E, "scan_screen", note("scan", "I see text."))
    monkeypatch.setattr(E, "ask_ollama", lambda q, *a, **k: log["ran"].append(("ai", q)) or "An answer.")
    monkeypatch.setattr(E.webbrowser, "open", note("browser"))
    monkeypatch.setattr(E.os, "startfile", note("startfile"), raising=False)
    monkeypatch.setattr(E.pyautogui, "press", note("press"))
    monkeypatch.setattr(E.pyautogui, "hotkey", note("hotkey"))
    monkeypatch.setattr(T, "get_brightness", lambda: 50)
    monkeypatch.setattr(T, "set_brightness", lambda n: log["ran"].append(("brightness", n)) or n)
    monkeypatch.setattr(E, "voice_mode", False)
    monkeypatch.setattr(E, "OFFLINE_MODE", True)
    monkeypatch.setattr(E, "internet_prompt", None)
    C._pending = None
    E.stop_pomodoro()
    return log


def say(text):
    E.raw_query = text
    E.process_command(text.lower(), None, "en")


# ------------------------------------------------------------------ vault
def test_seven_tables_and_durability():
    names = {n for (n,) in E.vault().read("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    assert names == {"Sessions", "Messages", "NotesAndFacts", "TasksAndReminders", "Habits", "HabitLogs", "SettingsAndAudit"}
    assert E.vault().read("PRAGMA synchronous")[0][0] == 2 and E.vault().read("PRAGMA journal_mode")[0][0] == "wal"
    assert E.vault().read("PRAGMA foreign_keys")[0][0] == 1


def old_database(folder):
    db = sqlite3.connect(os.path.join(folder, "chaos_data.db"))
    db.executescript("""CREATE TABLE conversations (id INTEGER PRIMARY KEY, timestamp TEXT, role TEXT, content TEXT, language TEXT);
        CREATE TABLE notes (id INTEGER PRIMARY KEY, timestamp TEXT, content TEXT); CREATE TABLE store (name TEXT PRIMARY KEY, data TEXT, updated TEXT);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT); CREATE TABLE metrics (id INTEGER PRIMARY KEY, timestamp TEXT, name TEXT, value REAL);""")
    db.executemany("INSERT INTO conversations (timestamp, role, content) VALUES (?,?,?)",
                   [("2026-11-01T10:00:00", "user", "secretword one"), ("2026-11-01T10:00:01", "assistant", "hi"), ("2026-11-02T10:00:00", "user", "two")])
    db.execute("INSERT INTO notes (timestamp, content) VALUES ('2026-11-01T10:00:00', 'a note')")
    db.executemany("INSERT INTO store VALUES (?,?,'')", [
        ("memory", json.dumps({"Name": {"value": "Sam", "timestamp": "2026-11-01"}})), ("todos", json.dumps([{"task": "t", "done": True, "priority": "high"}])),
        ("reminders", json.dumps([{"message": "old", "time": "2020-01-01T00:00:00"}, {"message": "new", "time": "2099-01-01T00:00:00"}])),
        ("habits", json.dumps({"Read": {"streak": 2, "dates": ["2026-01-01", "2026-01-05"]}})), ("llm_context", json.dumps([{"role": "user", "content": "x"}]))])
    db.execute("INSERT INTO settings VALUES ('pin_hash', ?)", (json.dumps({"salt": "00", "hash": "h", "iter": 600000}),))
    db.execute("INSERT INTO metrics (timestamp, name, value) VALUES ('t', 'response_time_s', 1.5)")
    db.commit()
    db.close()


def test_import_from_old_version_and_erase(tmp_path):
    old_database(tmp_path)
    before = (tmp_path / "chaos_data.db").read_bytes()
    v = Vault(str(tmp_path))
    assert (tmp_path / "chaos_data.db").read_bytes() == before  # the old file is not changed
    assert len(v.messages()) == 3 and len(v.sessions()) == 2 and v.notes()[0]["content"] == "a note"
    assert v.facts()["name"]["value"] == "Sam" and v.items("task")[0]["done"] and v.items("task")[0]["priority"] == "high"
    assert [r["done"] for r in v.items("reminder")] == [True, False]
    assert v.get("pin_hash")["hash"] == "h" and v.metric_values("response_time_s") == [1.5]
    v.close()
    v = Vault(str(tmp_path))
    assert len(v.messages()) == 3  # not imported twice
    v.clear_history()
    assert not v.messages() and not v.sessions() and v.notes() and v.facts() and v.get("llm_context") == []
    v.close()
    assert not any(b"secretword" in f.read_bytes() for f in tmp_path.iterdir() if f.is_file())  # old copy erased too


def test_sessions(tmp_path):
    v = Vault(str(tmp_path))
    v.add_message("user", "first question")
    first = v.session_id
    v.add_message("assistant", "answer", latency_ms=120)
    v.new_session()
    v.add_message("user", "second")
    assert v.session_id != first and [s["title"] for s in v.sessions()] == ["second", "first question"]
    assert v.open_session(first) and not v.open_session(999)
    v.add_message("user", "again")
    assert [m["content"] for m in v.messages(first)] == ["first question", "answer", "again"]
    with pytest.raises(sqlite3.IntegrityError):
        v.write("INSERT INTO Messages (session_id, role, content, created_at) VALUES (999, 'user', 'x', 't')")


def test_streaks():
    day = datetime.date(2026, 12, 30)
    d = lambda n: (day - datetime.timedelta(days=n)).isoformat()  # noqa: E731
    assert streaks([d(0), d(1), d(2), d(5)], day) == (3, 3)
    assert streaks([d(1), d(2)], day) == (2, 2)
    assert streaks([d(3), d(4), d(5)], day) == (0, 3)
    assert streaks([], day) == (0, 0)


# ------------------------------------------------------------------ safety gate
@pytest.mark.parametrize("text,action", [
    ("shut down my pc", "shutdown_pc"), ("shutdown", "shutdown_pc"), ("Restart the computer", "shutdown_pc"), ("reboot now", "shutdown_pc"),
    ("empty recycle bin", "empty_recycle_bin"), ("clear temp files", "clear_temp_files"), ("delete temporary files", "clear_temp_files")])
def test_destructive_commands_wait_for_yes(safe, text, action):
    say(text)
    assert not safe["ran"] and any(k == "confirm" for k, _ in safe["ui"])
    say("no")
    assert not safe["ran"] and "Nothing was changed" in safe["said"][-1]
    say(text)
    say("yes")
    assert [r[0] for r in safe["ran"]] == [action]


def test_confirmation_expires(safe, monkeypatch):
    monkeypatch.setattr(C, "CONFIRM_SECONDS", 0.2)
    say("shutdown")
    time.sleep(0.5)
    say("yes")
    assert ("shutdown_pc", "shutdown", 60) not in safe["ran"]


def test_only_the_newest_confirmation_counts(safe):
    say("shutdown")
    first = safe["ui"][-1][1]["id"]
    say("empty recycle bin")
    assert C.resolve(True, first) is None and not safe["ran"]
    C.resolve(True)
    assert [r[0] for r in safe["ran"]] == ["empty_recycle_bin"]


@pytest.mark.parametrize("text", ["why does my pc restart by itself?", "how do i shut down a server", "what happens when windows restarts"])
def test_questions_never_trigger_power_actions(safe, text):
    say(text)
    assert not any(r[0] == "shutdown_pc" for r in safe["ran"]) and C._pending is None


def test_temp_cleanup_keeps_new_files(tmp_path):
    old, new = tmp_path / "old.txt", tmp_path / "new.txt"
    mixed = tmp_path / "folder"
    mixed.mkdir()
    for f in (old, new, mixed / "fresh"):
        f.write_text("x")
    for f in (old, mixed):
        os.utime(f, (1, 1))
    fn = REAL_CLEAR(str(tmp_path))
    assert fn.startswith("Cleared 1 ") and not old.exists() and new.exists() and mixed.exists()


REAL_CLEAR = E.clear_temp_files


# ------------------------------------------------------------------ honesty: what the user tests showed
def test_pin_in_chat_opens_the_real_screen(safe):
    say("Set a PIN, lock CHAOS and unlock it (US-15)")
    assert ("open", "pin") in safe["ui"] and "can't set" in safe["said"][-1] and not safe["ran"]
    assert E.setting_get("pin_hash") is None


def test_lock_uses_the_real_lock(safe):
    say("lock chaos")
    assert ("lock", None) in safe["ui"] and "no PIN yet" in safe["said"][-1]


def test_block_env_is_real(safe):
    E.setting_set("privacy_redlines", {".Environment-Variables": False})
    assert not E.is_redlined("x/.env")
    say("Block .env files")
    assert E.is_redlined("x/.env") and "now blocked" in safe["said"][-1]


def test_pomodoro_and_task_together(safe):
    say("Start a Pomodoro and add a high-priority task Finish the Report")
    assert E.pomodoro_active
    task = E.load_todos()[-1]
    assert task["task"] == "Finish the Report" and task["priority"] == "high"


@pytest.mark.parametrize("query,answer,changed", [
    ("set my alarm", "The alarm has been set for 7 am.", True), ("encrypt it", "I've enabled encryption for you.", True),
    ("book a flight", "Done! Your flight has been booked and scheduled.", True),
    ("why is the sky blue", "Blue light is scattered more by air.", False), ("who made python", "Python was created by Guido van Rossum.", False)])
def test_ai_cannot_claim_actions(query, answer, changed):
    assert (C.honest(query, answer) != answer) == changed


# ------------------------------------------------------------------ tasks, reminders, files, tools
@pytest.mark.parametrize("text,title,priority", [
    ("add task buy milk", "buy milk", "medium"), ("add a low priority task called Water Plants", "Water Plants", "low"),
    ("create a new task: email Dr. Khan, high priority", "email Dr. Khan", "high"), ("add eggs to my todo list", "eggs", "medium"),
    ("new task call the bank", "call the bank", "medium")])
def test_add_task(safe, text, title, priority):
    say(text)
    t = E.load_todos()[-1]
    assert (t["task"], t["priority"]) == (title, priority)


def test_reminders(safe):
    say("remind me to Call Ali in 20 minutes")
    r = E.vault().items("reminder")[-1]
    minutes = (datetime.datetime.fromisoformat(r["due_at"]) - datetime.datetime.now()).total_seconds() / 60
    assert r["title"] == "Call Ali" and 19 < minutes < 21
    say("remind me in 1 hour to stretch")
    assert E.vault().items("reminder")[-1]["title"] == "stretch"
    say("remind me tomorrow at 9:30 am to submit the form")
    r = E.vault().items("reminder")[-1]
    assert r["title"] == "submit the form" and r["due_at"].endswith("T09:30:00")
    count = len(E.vault().items("reminder"))
    say("remind me to do something")
    assert len(E.vault().items("reminder")) == count and "When?" in safe["said"][-1]


def test_facts_keep_capitals(safe):
    say("Remember that my supervisor is Dr. Sara Khan")
    assert E.recall_fact("supervisor") == "Dr. Sara Khan"
    say("what is my supervisor")
    assert "Dr. Sara Khan" in safe["said"][-1]


def test_workspace_files(safe):
    root = E.workspace()
    open(os.path.join(root, "a.txt"), "w").close()
    say("rename file a.txt to B Report.txt")
    assert os.path.exists(os.path.join(root, "B Report.txt"))
    for bad in ("rename file B Report.txt to ../out.txt", "rename file ../../secret.txt to x.txt", "delete file ..\\..\\x.txt", "read file .env"):
        say(bad)
        assert "workspace folder" in safe["said"][-1] or "red-line" in safe["said"][-1]
    say("delete file B Report.txt")
    assert os.path.exists(os.path.join(root, "B Report.txt"))
    say("yes")
    assert not os.path.exists(os.path.join(root, "B Report.txt"))


def test_brightness(safe):
    for text, level in (("set brightness to 70", 70), ("brightness up", 70), ("dim the screen", 30), ("brightness to 0", 5)):
        say(text)
        assert safe["ran"][-1] == ("brightness", level)


def test_pomodoro_pause(safe):
    say("start pomodoro 50 10")
    assert E.pomodoro_remaining() > 2990
    say("pause pomodoro")
    left = E.pomodoro_remaining()
    time.sleep(0.3)
    assert E.pomodoro_remaining() == left
    say("resume pomodoro")
    time.sleep(0.2)
    assert E.pomodoro_remaining() < left


def test_encrypted_export():
    blob = T.encrypt_text("سلام hello", "correct horse")
    assert b"hello" not in blob and T.decrypt_text(blob, "correct horse") == "سلام hello"
    for bad, phrase in ((blob, "wrong"), (blob[:-3] + b"abc", "correct horse"), (b"x", "correct horse")):
        with pytest.raises(ValueError):
            T.decrypt_text(bad, phrase)


# ------------------------------------------------------------------ internet, low RAM, routing
def test_internet_is_off_until_allowed(safe, monkeypatch):
    say("search for cats")
    say("play lofi on youtube")
    assert not safe["ran"]
    monkeypatch.setattr(E, "internet_prompt", lambda feature: "once")
    say("play lofi on youtube")
    assert safe["ran"][-1][0] == "browser" and E.OFFLINE_MODE
    monkeypatch.setattr(E, "internet_prompt", lambda feature: "enable")
    say("open youtube")
    assert not E.OFFLINE_MODE and E.setting_get("internet_access") is True
    say("turn off the internet")
    assert E.OFFLINE_MODE and E.setting_get("internet_access") is False
    say("turn on internet access")
    assert E.OFFLINE_MODE and ("open", "search") in safe["ui"]  # only the user can switch it on


def test_neural_voice_needs_both_switches(monkeypatch):
    monkeypatch.setattr(E, "neural_voices", True)
    assert not E.neural_active()
    monkeypatch.setattr(E, "OFFLINE_MODE", False)
    assert E.neural_active()


@pytest.mark.parametrize("free,loaded,installed,expected", [
    (1.0, [], ["llama3.2:latest", "llama3.2:1b"], "llama3.2:1b"), (8.0, [], ["llama3.2:1b"], "llama3.2"),
    (1.0, ["llama3.2:latest"], ["llama3.2:1b"], "llama3.2"), (1.0, [], ["llama3.2:latest"], "llama3.2")])
def test_low_ram_switch(monkeypatch, free, loaded, installed, expected):
    class Reply:
        def __init__(self, names):
            self.names = names

        def json(self):
            return {"models": [{"name": n} for n in self.names]}
    monkeypatch.setattr(E, "ollama_model", "llama3.2")
    monkeypatch.setattr(E, "free_ram_gb", lambda: free)
    monkeypatch.setattr(E.requests, "get", lambda url, **k: Reply(loaded if url.endswith("ps") else installed))
    assert E.choose_model() == expected


def test_small_model_is_not_mistaken_for_the_big_one(monkeypatch):
    class Reply:
        def json(self):
            return {"models": [{"name": "llama3.2:1b"}]}
    monkeypatch.setattr(E, "ollama_model", "llama3.2")
    monkeypatch.setattr(E.requests, "get", lambda url, **k: Reply())
    E.resolve_ollama_model()
    assert E.ollama_model == "llama3.2:1b"


@pytest.mark.parametrize("text,kind", [
    ("what is machine learning", "ai"), ("explain this concept: recursion", "ai"), ("who is Alan Turing", "ai"), ("open notepad", "launch_app"),
    ("scan my screen", "scan"), ("next song", "media"), ("set volume to 40", "set_volume")])
def test_routing(safe, text, kind):
    say(text)
    assert kind in [r[0] for r in safe["ran"]], safe


@pytest.mark.parametrize("text,part", [("hello", ""), ("what time is it", "It's"), ("calculate 5 + 3", "8"), ("my tasks", "todo"), ("what can you do", "I can")])
def test_simple_answers(safe, text, part):
    say(text)
    assert part in safe["said"][-1] and not any(r[0] == "ai" for r in safe["ran"])


# ------------------------------------------------------------------ gestures, without a camera
class P:
    def __init__(self, x, y):
        self.x, self.y, self.z = x, y, 0


def hand(up, pinch=None):
    """A right hand, fingers pointing up; 'up' as in fingers_up()."""
    pts = [None] * 21
    pts[0] = P(.5, .9)
    pts[1], pts[2], pts[3] = P(.42, .85), P(.37, .78), P(.35, .73)
    pts[4] = P(.24, .66) if up[0] == "1" else P(.47, .70)
    for n, x in enumerate((.42, .5, .57, .64)):
        base = 5 + 4 * n
        pts[base], pts[base + 1] = P(x, .6), P(x, .48)
        pts[base + 2], pts[base + 3] = (P(x, .4), P(x, .3)) if up[n + 1] == "1" else (P(x, .6), P(x, .68))
    if pinch:
        pts[pinch] = P(.4, .5)
        pts[4] = P(.41, .51)
    return pts


@pytest.mark.parametrize("up,pinch,name", [("11111", None, "palm"), ("01000", None, "point"), ("01100", None, "scroll"), ("00000", None, "Fist"),
                                           ("01111", None, "Four fingers"), ("01001", None, "Index and little finger"), ("01111", 8, "pinch"), ("01111", 12, "right_pinch")])
def test_poses(up, pinch, name):
    assert G.classify(hand(up, pinch)) == name


def test_gesture_controller():
    class Mouse(G.Mouse):
        def __init__(self):
            self.log = []

        def move(self, x, y):
            self.log.append("move")

        def event(self, flag, data=0):
            self.log.append((flag, data))

        def keys(self, codes):
            self.log.append(("keys", *codes))
    m = Mouse()
    c = G.Controller(m, {"Fist": "Mute"})
    t = [100.0]

    def show(points, frames=3):
        for _ in range(frames):
            t[0] += 0.05
            c.update(points, t[0])
    show(hand("01000"))
    assert "move" in m.log
    show(hand("01111", 8))
    assert (G.Mouse.LEFT_DOWN, 0) in m.log
    show(None)  # the hand leaves the picture: the button must not stay pressed
    assert m.log[-1] == (G.Mouse.LEFT_UP, 0)
    m.log.clear()
    show(hand("00000"), 20)
    assert m.log == [("keys", *GA.ACTIONS["Mute"])]  # once, not on every frame
    m.log.clear()
    show(hand("11111"), 10)
    assert m.log == []
