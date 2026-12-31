"""
C.H.A.O.S. desktop application.

The interface designed in Deliverable 4 (Section 6, Screens 1 to 11) is an HTML front end
(web/) served by a small FastAPI server bound to 127.0.0.1 and shown in its own desktop
window (Microsoft Edge in app mode, which ships with Windows 10/11). The engine (CHAOS.py)
still does all the work: speech recognition, OS control, the local AI, True Sight and the
SQLite database (chaos_vault.py). chaos_commands.py holds the exact commands and safety gates.

    Screen 1  Splash / boot check        Screen 7  Tasks
    Screen 2  Local PIN lock             Screen 8  Reminders (empty state)
    Screen 3  Landing hub                Screen 9  Settings: voice persona
    Screen 4  Chat + True Sight          Screen 10 Settings: permissions (privacy red-lines)
    Screen 5  Command Hub                Screen 11 Settings: benchmark / system scan
    Screen 6  Overlay modes

Security (Deliverable 4, Section 5.2):
  * the server listens on 127.0.0.1 only, never on the network;
  * every /api call must carry a random per-launch token (X-Chaos-Token) and come from the
    app's own origin, so other websites can't drive CHAOS through the browser;
  * the Host header must be 127.0.0.1/localhost (blocks DNS-rebinding);
  * shutdown, restart, deleting and erasing wait up to 30 s for a yes, and nothing goes online
    until the user allows it;
  * the PIN is a salted PBKDF2-HMAC-SHA256 hash (600,000 iterations); while locked the
    microphone is off and the API refuses everything except unlocking.

Run:  py -3.11 chaos_app.py      (or the packaged CHAOS.exe)
"""
import asyncio
import collections
from contextlib import asynccontextmanager
import ctypes
import datetime
import hashlib
import json
import os
import platform
import queue
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser

# ---------------------------------------------------------------- console capture
# The engine prints status lines. A windowed .exe has no console, so keep them in memory
# for the Timeline and Desktop View activity log.
LOG_LINES = collections.deque(maxlen=600)


class _UIStream:
    def __init__(self, original):
        self.original = original
        self._buf = ""

    def write(self, text):
        if self.original is not None:
            try:
                self.original.write(text)
            except Exception:
                pass
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            if line.strip():
                LOG_LINES.append((time.time(), line.strip()))
        return len(text)

    def flush(self):
        if self.original is not None:
            try:
                self.original.flush()
            except Exception:
                pass

    def reconfigure(self, **kwargs):  # the engine calls this on Windows
        pass

    def isatty(self):
        return False


sys.stdout = _UIStream(sys.stdout)
sys.stderr = _UIStream(sys.stderr)

import CHAOS as E  # noqa: E402  (the engine)
import chaos_commands  # noqa: E402
import chaos_tools  # noqa: E402

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse, Response  # noqa: E402
import uvicorn  # noqa: E402

WEB_DIR = os.path.join(E.RES_DIR, "web")
HOST = "127.0.0.1"
PREFERRED_PORT = 8000
TOKEN = secrets.token_urlsafe(32)
SESSION_FILE = os.path.join(E.APP_DIR, ".chaos_session")
OLLAMA = E.ollama_api_url.replace("/api/chat", "")
DEFAULT_MODEL = "llama3.2"
PIN_ITERATIONS = 600_000
PERSONAS = ["butler", "jarvis", "friday", "alfred", "professional", "casual", "wizard", "narrator", "female", "male"]
DEFAULT_REDLINES = {".SSH-Keys": True, ".Environment-Variables": True, ".Local-Credentials": True,
                    ".Browser-History": True, ".Temporary-System-Files": True}
MODULES = ["search", "brain", "timeline", "reminders", "calendar", "compare", "analysis", "library",
           "notes", "tasks", "habits", "overlay", "sessions"]


# ---------------------------------------------------------------- helpers: Ollama, PIN, system
def ollama_models():
    """Installed model names, or None if Ollama is not reachable."""
    try:
        r = E.requests.get(OLLAMA + "/api/tags", timeout=2)
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return None


def find_ollama_exe():
    candidates = [shutil.which("ollama"),
                  os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"),
                  r"C:\Program Files\Ollama\ollama.exe"]
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def start_ollama(wait=20):
    exe = find_ollama_exe()
    if not exe:
        return False
    try:
        subprocess.Popen([exe, "serve"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        print(f"[Setup] Couldn't start Ollama: {e}")
        return False
    for _ in range(wait * 2):
        if ollama_models() is not None:
            return True
        time.sleep(0.5)
    return False


def has_model(models, name):
    return bool({name, name + ":latest"} & set(models or []))  # a bare name means the ":latest" tag


def pin_record(pin, salt=None, iterations=PIN_ITERATIONS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), iterations).hex()
    return {"salt": salt, "hash": digest, "iter": iterations}


def pin_matches(pin):
    rec = E.setting_get("pin_hash")
    if not rec:
        return False
    iterations = rec.get("iter", 200_000)  # PINs saved by v1.0.0 used 200,000 rounds
    ok = secrets.compare_digest(pin_record(pin, rec["salt"], iterations)["hash"], rec["hash"])
    if ok and iterations != PIN_ITERATIONS:
        E.setting_set("pin_hash", pin_record(pin))  # upgrade the stored hash to 600,000 rounds
    return ok


def fmt_mmss(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def display_name():
    name = E.setting_get("display_name")
    if name:
        return name
    try:
        return os.getlogin()
    except Exception:
        return os.environ.get("USERNAME", "Device Owner")


def battery():
    try:
        import psutil
        b = psutil.sensors_battery()
        if b:
            return {"percent": round(b.percent), "plugged": bool(b.power_plugged)}
    except Exception:
        pass
    return None


def gpu_info():
    """Name and VRAM of the main graphics card (NVIDIA via nvidia-smi, else Windows' report)."""
    smi = shutil.which("nvidia-smi") or r"C:\Windows\System32\nvidia-smi.exe"
    if os.path.isfile(smi):
        try:
            out = subprocess.run([smi, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=6,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
            if out:
                name, mem = [x.strip() for x in out.splitlines()[0].split(",")]
                return {"name": name, "vram_gb": round(float(mem) / 1024, 1)}
        except Exception:
            pass
    try:
        ps = ("Get-CimInstance Win32_VideoController | Sort-Object AdapterRAM -Descending | "
              "Select-Object -First 1 Name,AdapterRAM | ConvertTo-Json")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        d = json.loads(out)
        ram = (d.get("AdapterRAM") or 0) / 1024 ** 3  # Windows caps this at 4 GB on many cards
        return {"name": d.get("Name", "Unknown GPU"), "vram_gb": round(ram, 1)}
    except Exception:
        return {"name": "Unknown GPU", "vram_gb": 0}


_voice_names = {}


def sapi_voice_names():
    """Installed Windows SAPI voices by gender, e.g. {'Male': 'Microsoft David', ...}."""
    if _voice_names:
        return _voice_names
    try:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        for t in comtypes.client.CreateObject("SAPI.SpVoice").GetVoices():
            try:
                g = t.GetAttribute("Gender")
            except Exception:
                g = ""
            name = t.GetDescription().split(" - ")[0]
            _voice_names.setdefault(g or "Male", name)
            _voice_names.setdefault("all", [])
            _voice_names["all"].append(name)
    except Exception as e:
        print(f"[Voices] Couldn't list SAPI voices: {e}")
    return _voice_names


def persona_voice(key):
    style = E.VOICE_MAP.get(key, E.current_voice)
    gender, rate = E.resolve_local_voice(style)
    names = sapi_voice_names()
    return {"gender": gender, "rate": rate, "voice": names.get(gender) or names.get("Male") or "Default voice"}


# ---------------------------------------------------------------- event hub (server -> window)
PRIVATE_EVENTS = {"reply", "stream", "heard", "scan_done", "alert", "toast", "confirm", "internet_request"}


class Hub:
    """Fan-out of engine events to every open window over WebSockets."""

    def __init__(self):
        self.clients = set()
        self.loop = None
        self.ever_connected = False
        self.last_client_seen = time.time()

    def post(self, kind, data=None):
        if self.loop is None or (S.locked and kind in PRIVATE_EVENTS):
            return  # a locked window gets no content
        msg = json.dumps({"type": kind, "data": data}, default=str)
        for q in list(self.clients):
            try:
                self.loop.call_soon_threadsafe(q.put_nowait, msg)
            except RuntimeError:
                pass


hub = Hub()


# ---------------------------------------------------------------- app state
class State:
    locked = False
    ollama_ok = False
    models = []
    boot = {"stage": "Initializing Neural Core...", "progress": 0.05, "done": False}
    last_activity = time.time()
    attempts = 5
    lock_until = 0.0
    scanning = False
    pulling = False
    last_alert = None
    banners = {}


S = State()


def banner(kind, text, tone="bad", actions=()):
    S.banners[kind] = {"kind": kind, "text": text, "tone": tone, "actions": list(actions)}
    hub.post("banner", S.banners[kind])


def clear_banner(kind):
    if S.banners.pop(kind, None):
        hub.post("banner_clear", kind)


def toast(text):
    hub.post("toast", text)


# ---------------------------------------------------------------- window handling (Edge app window)
user32 = ctypes.windll.user32 if os.name == "nt" else None
WINDOW_TITLE = "C.H.A.O.S."


def find_window():
    if not user32:
        return None
    found = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        # Skip our own hidden windows (pygame, COM): asking them for a title blocks until
        # their thread answers, which never happens and froze True Sight scans.
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        if pid.value == os.getpid():
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value.startswith(WINDOW_TITLE):
                found.append(hwnd)
        return True

    user32.EnumWindows(proto(cb), 0)
    return found[0] if found else None


def hide_window():
    hwnd = find_window()
    if hwnd:
        user32.ShowWindow(hwnd, 0)  # SW_HIDE
    return hwnd


def show_window(hwnd=None):
    hwnd = hwnd or find_window()
    if hwnd:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.ShowWindow(hwnd, 5)  # SW_SHOW
        user32.SetForegroundWindow(hwnd)


# ---------------------------------------------------------------- engine bridge
class EngineBridge:
    """Runs commands and the microphone loop on background threads."""

    WAKE_PHRASES = ["chaos initiate", "chaos activate", "chaos wake up", "chaos awaken", "wake up chaos"]

    def __init__(self):
        self.q = queue.Queue()
        self.listening = False
        self.locked = False
        self.busy = False
        self.running = True
        self.mic_ok = True
        self.voice_state = "idle"
        E.ui_listeners.append(self._on_reply)
        threading.Thread(target=self._work, daemon=True, name="chaos-commands").start()
        threading.Thread(target=self._voice, daemon=True, name="chaos-voice").start()

    def _on_reply(self, text):
        started = E.command_started_at
        elapsed = time.time() - started if started else None
        hub.post("reply", {"text": text, "elapsed": elapsed, "time": time.strftime("%H:%M")})
        if "Ollama is not running" in text or "Ollama chal nahi raha" in text:
            ollama_down()
        if text.startswith("Heads up!"):
            S.last_alert = {"time": time.strftime("%H:%M"), "text": text}
            hub.post("alert", S.last_alert)

    def submit(self, text, lang="en", typed=True, mode="agent"):
        text = text.strip()
        if not text:
            return
        self.busy = True
        self.q.put((text, lang, typed, mode))

    def _work(self):
        while self.running:
            text, lang, typed, mode = self.q.get()
            self.busy = True
            hub.post("busy", True)
            try:
                query = text.lower()
                E.raw_query = text
                if typed:
                    E.command_started_at = time.time()
                E.log_conversation("user", text, lang)
                if mode == "chat":
                    # Chat mode: straight to the local model, no OS commands
                    E.current_language = lang
                    E.ai_reply(text, lang, commands=False)
                    continue
                if not E.is_awake:
                    if any(p in query for p in self.WAKE_PHRASES) or "chaos" in query:
                        E.is_awake = True
                        E.speak("Systems online. I am listening.", force_voice=True)
                    else:
                        E.speak("I'm in standby. Say 'CHAOS activate' to wake me.", allow_interrupt=False)
                    continue
                _, should_exit, interrupted, int_text = E.process_command(query, None, lang)
                E.save_preferences()
                if should_exit:
                    hub.post("exit", None)
                    threading.Timer(1.5, shutdown).start()
                if interrupted and int_text:
                    self.q.put((int_text, "en", False, "agent"))
            except Exception as e:
                print(f"[Command error: {e}]")
                hub.post("reply", {"text": f"Something went wrong running that command: {e}", "elapsed": None,
                                   "time": time.strftime("%H:%M")})
            finally:
                E.command_started_at = None
                self.busy = not self.q.empty()
                hub.post("busy", False)
                hub.post("refresh", None)

    def _voice(self):
        while self.running:
            if not self.listening or self.locked or self.busy or E.is_speaking:
                self._set_state("speaking" if E.is_speaking else ("busy" if self.busy else "idle"))
                time.sleep(0.2)
                continue
            started = time.time()
            self._set_state("listening")
            try:
                heard, lang = E.listen()
            except OSError as e:
                print(f"[Microphone error: {e}]")
                self.mic_ok = False
                self.listening = False
                no_mic()
                continue
            except Exception as e:
                print(f"[Voice loop error: {e}]")
                time.sleep(1)
                continue
            if not heard or not self.listening or self.locked:
                continue
            if E.is_speaking or E.last_speak_time > started:
                continue  # CHAOS heard its own voice
            S.last_activity = time.time()
            hub.post("heard", {"text": heard, "lang": lang, "time": time.strftime("%H:%M")})
            self.submit(heard, lang, typed=False)

    def _set_state(self, state):
        if state != self.voice_state:
            self.voice_state = state
            hub.post("voice_state", state)


engine = None  # created in main() once the database is open


def set_listening(on):
    if on and not engine.mic_ok:
        engine.mic_ok = True  # try again; the voice loop reports if it still fails
    engine.listening = on
    E.type_input_mode = not on
    E.save_preferences()
    hub.post("listening", on)


def no_mic():
    engine.mic_ok = False
    hub.post("listening", False)
    banner("mic", "No microphone found. CHAOS can't hear you right now. Plug in a microphone, or type instead.",
           "warn", [{"label": "Switch to type mode", "action": "type_mode"}])


def ollama_down():
    S.ollama_ok = False
    exe = find_ollama_exe()
    banner("ollama", "AI brain unavailable: Ollama is not running on this PC. Commands still work; questions and True Sight need it.",
           "bad", [{"label": "Start Ollama", "action": "start_ollama"}] if exe else
           [{"label": "Get Ollama", "action": "get_ollama"}, {"label": "Retry", "action": "start_ollama"}])
    hub.post("ollama", {"ok": False, "models": []})


def ollama_ok(models):
    S.ollama_ok = True
    S.models = models
    clear_banner("ollama")
    hub.post("ollama", {"ok": True, "models": models, "model": E.ollama_model})
    if not models:
        banner("model", "No AI model is installed yet. Download Llama 3.2 (2.0 GB) once to enable answers and True Sight.",
               "warn", [{"label": "Open system check", "action": "open_benchmark"}])


def lock():
    if not E.setting_get("pin_hash"):
        return False
    chaos_commands.resolve(False)
    S.locked = True
    engine.locked = True
    gestures.stop()
    hub.post("locked", True)
    return True


# ---------------------------------------------------------------- engine -> window requests
class InternetGate:
    """'Allow once', 'Switch on' or 'Stay offline' before anything goes online (SRS-FR-26)."""
    WAIT = 30

    def __init__(self):
        self.lock = threading.Lock()
        self.current = None

    def ask(self, feature):
        if not hub.clients or S.locked:
            return "offline"
        with self.lock:
            req = self.current = {"id": secrets.token_hex(8), "answer": "offline", "done": threading.Event()}
            hub.post("internet_request", {"id": req["id"], "feature": feature, "seconds": self.WAIT})
            req["done"].wait(self.WAIT)
            self.current = None
        hub.post("internet_closed", req["id"])
        return req["answer"]

    def answer(self, rid, choice):
        req = self.current
        if not req or req["id"] != rid or choice not in ("once", "enable", "offline"):
            return False
        req["answer"] = choice
        req["done"].set()
        return True


internet_gate = InternetGate()


def on_engine_request(kind, data):
    """The engine's ui() calls arrive here. The return value goes back to the engine."""
    if kind == "open":
        if not hub.clients:
            return None
        hub.post("open", data)
        return True
    if kind == "lock":
        return "locked" if lock() else "no_pin"
    if kind == "gestures":
        return gestures.start() if data else gestures.stop()
    if kind == "low_ram":
        if data["on"]:
            banner("low_ram", f"Only {data['free']} GB of memory is free. Answers come from the smaller {data['model']} model until there is more.", "info")
        else:
            clear_banner("low_ram")
        return True
    hub.post(kind, data)
    return True


# ---------------------------------------------------------------- hand gestures (SRS-FR-27, optional)
class Gestures:
    """Runs gesture_control.py as its own process, so the camera and MediaPipe use no memory while off."""

    def __init__(self):
        self.proc = None
        self.status = "off"

    def command(self):
        config = os.path.join(E.APP_DIR, "chaos_gestures.json")
        if getattr(sys, "frozen", False):
            exe = os.path.join(os.path.dirname(sys.executable), "gestures", "gestures.exe")
            return [exe, "--config", config] if os.path.isfile(exe) else None
        python = os.path.join(E.RES_DIR, ".gesture-venv", "Scripts", "python.exe")
        script = os.path.join(E.RES_DIR, "gesture_control.py")
        installed = os.path.isdir(os.path.join(E.RES_DIR, ".gesture-venv", "Lib", "site-packages", "mediapipe"))
        return [python, script, "--config", config] if installed and os.path.isfile(python) else None

    @property
    def available(self):
        return self.command() is not None

    def start(self):
        if self.proc and self.proc.poll() is None:
            return "Gestures are already on."
        command = self.command()
        if not command:
            return "Gestures aren't installed on this PC. See the README for the optional setup."
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, encoding="utf-8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self._set("starting")
        threading.Thread(target=self._watch, args=(self.proc,), daemon=True).start()
        return "Starting the camera for gestures. The picture stays on this PC and is never saved."

    def _watch(self, proc):
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if proc is not self.proc:
                return
            if event.get("event") == "ready":
                self._set("on")
                print("[Gestures] Camera on")
            elif event.get("event") == "error":
                print(f"[Gestures] {event.get('text')}")
                toast(event.get("text", "Gestures stopped"))
            elif event.get("event") == "gesture":
                hub.post("gesture", event.get("name"))
        if proc is self.proc:
            self.proc = None
            self._set("off")

    def stop(self):
        proc, self.proc = self.proc, None
        if not proc:
            return "Gestures are off."
        try:
            proc.stdin.close()  # the process ends when its input closes
            proc.wait(3)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
        self._set("off")
        print("[Gestures] Camera off")
        return "Gestures are off and the camera is released."

    def _set(self, status):
        self.status = status
        hub.post("toggle", {"name": "gestures", "on": status != "off"})


gestures = Gestures()


# ---------------------------------------------------------------- boot sequence (Screen 1)
def boot_step(stage, progress):
    S.boot = {"stage": stage, "progress": progress, "done": progress >= 1}
    hub.post("boot", S.boot)
    print(f"[Boot] {stage}")


def boot():
    boot_step("Initializing Neural Core...", 0.1)
    boot_step("Connecting to Ollama on localhost:11434...", 0.25)
    models = ollama_models()
    if models is None and find_ollama_exe():
        boot_step("Starting the Ollama runtime...", 0.3)
        start_ollama()
        models = ollama_models()
    if models is None:
        ollama_down()
    else:
        ollama_ok(models)
        if not has_model(models, E.ollama_model):
            E.resolve_ollama_model()
        if models:
            boot_step(f"Warming up {E.ollama_model}...", 0.45)
            threading.Thread(target=E.warmup_ollama, daemon=True).start()
    boot_step("Loading Faster-Whisper base (EN/UR)...", 0.6)
    try:
        E.get_whisper_model()
    except Exception as e:
        print(f"[Warning] {e}")
    boot_step("Checking Windows SAPI5 voices...", 0.75)
    sapi_voice_names()
    boot_step("Calibrating microphone...", 0.85)
    try:
        import speech_recognition as sr
        if sr.Microphone.list_microphone_names():
            E.calibrate_microphone()
        else:
            no_mic()
    except Exception as e:
        print(f"[Microphone] {e}")
        no_mic()
    E.start_reminder_loop()
    E.report_memory_usage()
    boot_step("Neural Core online", 1.0)


# ---------------------------------------------------------------- background loops
def stats_loop():
    import psutil
    psutil.cpu_percent(interval=None)
    while engine.running:
        try:
            mins = E.setting_get("auto_lock_minutes", 15)
            if (not S.locked and mins and E.setting_get("pin_hash")
                    and time.time() - S.last_activity > mins * 60):
                lock()
            pomo = pomo_state()
            hub.post("stats", {
                "cpu": round(psutil.cpu_percent(interval=None)),
                "ram": round(psutil.virtual_memory().percent),
                "battery": battery(),
                "chaos_mb": round(E.get_chaos_memory_mb()),
                "listening": engine.listening, "voice_state": engine.voice_state, "busy": engine.busy,
                "mic_ok": engine.mic_ok, "ollama_ok": S.ollama_ok, "pomodoro": pomo,
            })
        except Exception as e:
            print(f"[Stats] {e}")
        # The window was closed: no client for a while after one had connected
        if hub.ever_connected and not hub.clients and time.time() - hub.last_client_seen > 15:
            print("[CHAOS] Window closed; shutting down")
            shutdown()
        time.sleep(2)


def pomo_state():
    if not E.pomodoro_active:
        return {"active": False, "paused": False, "left": 0, "frac": 0, "phase": "Not running", "text": "Not running"}
    left, phase = E.pomodoro_remaining(), E.pomodoro_phase
    total = (E.pomodoro_work_minutes if phase == "Focus" else E.pomodoro_break_minutes) * 60
    return {"active": True, "paused": E.pomodoro_paused, "left": round(left), "frac": left / total, "phase": phase,
            "text": f"{fmt_mmss(left)} left · {'paused' if E.pomodoro_paused else phase.lower()}"}


def register_hotkey():
    try:
        import keyboard
        keyboard.add_hotkey("win+shift+c", on_hotkey)
        print("[Global hotkey registered: Win+Shift+C]")
    except Exception as e:
        print(f"[Hotkey not available: {e}]")


def on_hotkey():
    show_window()
    if not S.locked:
        set_listening(not engine.listening)


# ---------------------------------------------------------------- FastAPI app
@asynccontextmanager
async def lifespan(_app):
    hub.loop = asyncio.get_running_loop()  # engine threads post events through this loop
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
PORT = PREFERRED_PORT
UNLOCKED_PATHS = {"/api/state", "/api/unlock", "/api/activity"}


def allowed_hosts():
    return {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


def allowed_origins():
    return {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"}


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.headers.get("host", "") not in allowed_hosts():
        return JSONResponse({"error": "Forbidden host"}, status_code=403)
    path = request.url.path
    if path.startswith("/api/"):
        if not secrets.compare_digest(request.headers.get("x-chaos-token", ""), TOKEN):
            return JSONResponse({"error": "Missing or wrong session token"}, status_code=403)
        if request.method != "GET":
            origin = request.headers.get("origin")
            site = request.headers.get("sec-fetch-site")
            if (origin and origin not in allowed_origins()) or (site and site not in ("same-origin", "none")):
                return JSONResponse({"error": "Cross-site request refused"}, status_code=403)
        if S.locked and path not in UNLOCKED_PATHS:
            return JSONResponse({"error": "locked"}, status_code=423)
        if request.method != "GET" and path != "/api/activity":
            S.last_activity = time.time()
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
        f"connect-src 'self' ws://127.0.0.1:{PORT} ws://localhost:{PORT}; frame-ancestors 'none'; base-uri 'none'")
    return response


# ---------- static files
STATIC_TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png",
                ".svg": "image/svg+xml", ".ico": "image/x-icon", ".jpg": "image/jpeg"}


@app.get("/")
def index():
    return FileResponse(os.path.join(WEB_DIR, "index.html"), media_type="text/html")


@app.get("/static/{path:path}")
def static(path: str):
    full = os.path.realpath(os.path.join(WEB_DIR, path))
    if not full.startswith(os.path.realpath(WEB_DIR) + os.sep) or not os.path.isfile(full):
        return Response(status_code=404)
    return FileResponse(full, media_type=STATIC_TYPES.get(os.path.splitext(full)[1].lower(), "application/octet-stream"))


@app.get("/favicon.ico")
def favicon():
    return FileResponse(os.path.join(E.RES_DIR, "chaos_new.ico"), media_type="image/x-icon")


@app.get("/healthz")
def healthz():
    return {"app": "chaos"}


# ---------- websocket
@app.websocket("/ws")
async def ws(socket_: WebSocket):
    origin = socket_.headers.get("origin")
    if socket_.query_params.get("t") != TOKEN or (origin and origin not in allowed_origins()) \
            or socket_.headers.get("host", "") not in allowed_hosts():
        await socket_.close(code=4401)
        return
    await socket_.accept()
    q = asyncio.Queue()
    hub.clients.add(q)
    hub.ever_connected = True
    try:
        while True:
            msg = await q.get()
            await socket_.send_text(msg)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.clients.discard(q)
        hub.last_client_seen = time.time()


# ---------- state
def db_size_kb():
    try:
        return round(os.path.getsize(E.DB_PATH) / 1024)
    except OSError:
        return 0


def workspace_dir():
    path = os.path.join(E.APP_DIR, "workspace")
    os.makedirs(path, exist_ok=True)
    return path


@app.get("/api/state")
def api_state():
    base = {"locked": S.locked, "has_pin": bool(E.setting_get("pin_hash")), "boot": S.boot,
            "lock_wait": max(0, round(S.lock_until - time.time())), "user": display_name()}
    if S.locked:
        return base
    persona = E.setting_get("persona_key") or "butler"
    return {**base,
            "listening": engine.listening, "mic_ok": engine.mic_ok, "voice_state": engine.voice_state,
            "voice_mode": E.voice_mode, "ollama_enabled": E.ollama_enabled, "urdu_mode": E.urdu_mode,
            "watcher": bool(E.screen_watcher_enabled), "wake_word": bool(getattr(E, "wake_word_active", False)),
            "persona": persona, "personas": PERSONAS, "persona_voice": persona_voice(persona),
            "model": E.ollama_model, "models": S.models, "ollama_ok": S.ollama_ok,
            "whisper": f"{E.WHISPER_MODEL_SIZE} (EN/UR Offline)", "offline": E.OFFLINE_MODE, "internet": not E.OFFLINE_MODE, "neural_voices": E.neural_voices,
            "gestures": gestures.status != "off", "gestures_available": gestures.available, "session_id": E.vault().session_id,
            "autolock": E.setting_get("auto_lock_minutes", 15),
            "modules": E.setting_get("ui_modules") or {m: True for m in MODULES},
            "appearance": E.setting_get("ui_appearance") or {"accent": "violet", "text": "default", "motion": True},
            "redlines": E.setting_get("privacy_redlines") or DEFAULT_REDLINES,
            "workspace": workspace_dir(), "data_dir": E.APP_DIR, "db_path": E.DB_PATH, "db_kb": db_size_kb(),
            "setup_seen": bool(E.setting_get("setup_seen")), "banners": list(S.banners.values()),
            "last_alert": S.last_alert, "pomodoro": pomo_state(),
            "context_turns": len(E.conversation_context) // 2}


@app.post("/api/activity")
def api_activity():
    S.last_activity = time.time()
    return {"ok": True}


# ---------- lock / PIN (Screen 2, UC-13)
@app.post("/api/unlock")
async def api_unlock(request: Request):
    body = await request.json()
    wait = S.lock_until - time.time()
    if wait > 0:
        return {"ok": False, "error": f"Too many attempts. Try again in {int(wait) + 1} s.", "wait": int(wait) + 1}
    pin = str(body.get("pin", "")).strip()
    if pin_matches(pin):
        S.attempts = 5
        S.locked = False
        engine.locked = False
        S.last_activity = time.time()
        hub.post("locked", False)
        return {"ok": True}
    S.attempts -= 1
    E.record_metric("pin_failed", 1)
    print("[Security] Wrong PIN entered")
    if S.attempts <= 0:
        S.attempts = 5
        S.lock_until = time.time() + 60
        print("[Security] PIN input locked for 60 s after 5 failed attempts")
        return {"ok": False, "error": "Too many attempts. Input locked for 60 seconds.", "wait": 60}
    return {"ok": False, "error": f"Incorrect PIN. {S.attempts} attempt(s) remaining."}


@app.post("/api/lock")
def api_lock():
    return {"ok": lock()}


@app.post("/api/pin")
async def api_pin(request: Request):
    body = await request.json()
    has_pin = bool(E.setting_get("pin_hash"))
    if has_pin and not pin_matches(str(body.get("current", ""))):
        return {"ok": False, "error": "The current PIN is wrong."}
    if body.get("remove"):
        E.vault().delete_setting("pin_hash")
        print("[Security] PIN removed")
        return {"ok": True}
    new = str(body.get("new", ""))
    if not (new.isdigit() and 4 <= len(new) <= 6):
        return {"ok": False, "error": "Use 4 to 6 digits."}
    if new != str(body.get("again", "")):
        return {"ok": False, "error": "The two PINs don't match."}
    E.setting_set("pin_hash", pin_record(new))
    print("[Security] PIN saved (PBKDF2-HMAC-SHA256, 600,000 iterations)")
    return {"ok": True}


# ---------- chat (Screens 3 and 4)
UI_COMMANDS = {"settings": ["menu", "settings", "open menu", "show menu", "settings menu"]}


@app.post("/api/send")
async def api_send(request: Request):
    body = await request.json()
    text = str(body.get("text", "")).strip()
    if not text:
        return {"ok": False}
    q = text.lower()
    if q in UI_COMMANDS["settings"]:
        hub.post("open", "settings")
        return {"ok": True, "handled": "ui"}
    if any(x in q for x in ["type mode", "typing mode", "keyboard mode", "text input"]):
        set_listening(False)
        return {"ok": True, "handled": "ui"}
    if any(x in q for x in ["voice mode", "speaking mode", "speech mode", "talk mode"]):
        set_listening(True)
        return {"ok": True, "handled": "ui"}
    engine.submit(text, mode="chat" if body.get("mode") == "chat" else "agent")
    return {"ok": True}


@app.get("/api/history")
def api_history(session: int = 0, limit: int = 60):
    return E.vault().messages(session or None, None if session else min(max(limit, 1), 500))


@app.get("/api/sessions")
def api_sessions():
    return E.vault().sessions()


@app.post("/api/sessions/open")
async def api_session_open(request: Request):
    """Continue a stored conversation, or start a new one with id null."""
    body = await request.json()
    sid = body.get("id")
    ok = E.use_session_context(int(sid) if sid else None)
    return {"ok": ok, "messages": E.vault().messages(int(sid)) if ok and sid else []}


@app.post("/api/history/clear")
def api_history_clear():
    E.clear_conversations()
    return {"ok": True}


@app.post("/api/history/export")
async def api_history_export(request: Request):
    body = await request.json()
    fmt = "json" if body.get("format") == "json" else "md"
    passphrase = body.get("passphrase") or None
    if passphrase is not None and len(str(passphrase)) < 8:
        return {"ok": False, "error": "Use a passphrase of at least 8 characters."}
    ok, result = await asyncio.to_thread(E.export_conversation, E.workspace(), fmt, passphrase and str(passphrase))
    return {"ok": ok, "file": result if ok else None, "error": None if ok else result}


@app.post("/api/history/decrypt")
async def api_history_decrypt(request: Request):
    """Show an encrypted export from the workspace. Nothing is written to disk."""
    body = await request.json()
    path, why = chaos_commands.workspace_file(str(body.get("name", "")))
    if why or not path.endswith(".chaos") or not os.path.isfile(path):
        return {"ok": False, "error": why or "Choose an encrypted export."}

    def work():
        with open(path, "rb") as f:
            return chaos_tools.decrypt_text(f.read(), str(body.get("passphrase", "")))
    try:
        return {"ok": True, "text": await asyncio.to_thread(work)}
    except ValueError as e:
        return {"ok": False, "error": str(e)}


# ---------- safety gates (UC-04, SRS-FR-26)
@app.post("/api/confirm_task")
async def api_confirm_task(request: Request):
    body = await request.json()
    pid, yes = body.get("id"), bool(body.get("yes"))
    if not pid:
        return {"ok": False}

    def work():
        reply = chaos_commands.resolve(yes, pid)
        if reply:
            E.speak(reply, allow_interrupt=False)
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


@app.post("/api/internet_permission")
async def api_internet_permission(request: Request):
    body = await request.json()
    return {"ok": internet_gate.answer(body.get("id"), body.get("choice"))}


# ---------- file analysis (UC-07): the file is read in memory and not kept
@app.post("/api/analyze_file")
async def api_analyze_file(request: Request, name: str = "file.txt", question: str = ""):
    name = os.path.basename(name.replace("\\", "/"))[:120]
    if E.is_redlined(name):
        return {"ok": False, "error": f"{name} is covered by a privacy red-line, so I didn't read it."}
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > chaos_tools.MAX_FILE_BYTES:
            return {"ok": False, "error": "That file is over 10 MB."}

    def work():
        start = time.time()
        try:
            text = chaos_tools.file_text(name, bytes(data), E.ocr_bytes)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        except Exception as e:
            return {"ok": False, "error": f"I couldn't read that file: {type(e).__name__}"}
        if not text:
            return {"ok": False, "error": "I found no readable text in that file."}
        task = question.strip()[:500] or "Summarise what this is. If it shows an error, explain the cause and the fix."
        try:
            answer = E.ask_about_screen_text(text, f"{task} Answer in at most 5 short sentences.", 220, source=f"TEXT OF THE FILE {name}",
                                             system="You explain files for the user. Base your answer only on the text you are given.")
        except E.requests.exceptions.ConnectionError:
            ollama_down()
            return {"ok": False, "error": "Ollama is not running. Please start Ollama first."}
        except Exception as e:
            return {"ok": False, "error": f"The AI couldn't analyse it: {type(e).__name__}"}
        E.log_conversation("user", f"[File: {name}] {question}".strip(), "en")
        E.log_conversation("assistant", answer, "en", time.time() - start)
        E.remember_exchange(f"I gave you the file {name}. {question}", answer)
        cut_off = len(text) > E.TRUE_SIGHT_MAX_CHARS
        return {"ok": True, "answer": answer, "name": name, "seconds": round(time.time() - start, 1), "cut": cut_off}
    return await asyncio.to_thread(work)


# ---------- toggles and preferences
@app.post("/api/listening")
async def api_listening(request: Request):
    body = await request.json()
    set_listening(bool(body.get("on")))
    return {"ok": True, "listening": engine.listening}


@app.post("/api/toggle")
async def api_toggle(request: Request):
    body = await request.json()
    name, on = body.get("name"), bool(body.get("on"))
    if name == "voice_mode":
        E.voice_mode = on
    elif name == "ollama_enabled":
        E.ollama_enabled = on
    elif name == "urdu_mode":
        E.urdu_mode = on
    elif name == "watcher":
        print(f"[True Sight] {E.start_screen_watcher() if on else E.stop_screen_watcher()}")
        on = bool(E.screen_watcher_enabled)
    elif name == "gestures":
        toast(gestures.start() if on else gestures.stop())
        on = gestures.status != "off"
    elif name == "internet":
        E.set_internet(on)
    elif name == "neural_voices":
        E.neural_voices = on
        E.setting_set("neural_voices", on)
    elif name == "wake_word":
        print(E.start_wake_word_detection() if on else E.stop_wake_word_detection())
        on = bool(getattr(E, "wake_word_active", on))
    else:
        return JSONResponse({"error": "unknown toggle"}, status_code=400)
    E.save_preferences()
    hub.post("toggle", {"name": name, "on": on})
    return {"ok": True, "on": on}


@app.post("/api/persona")
async def api_persona(request: Request):
    body = await request.json()
    key = str(body.get("key", "")).lower()
    if key not in E.VOICE_MAP:
        return {"ok": False, "error": "Unknown persona"}
    E.current_voice = E.VOICE_MAP[key]
    E.setting_set("persona_key", key)
    E.save_preferences()
    hub.post("persona", {"key": key, "voice": persona_voice(key)})
    if body.get("sample", True):
        threading.Thread(target=lambda: E.speak(f"Voice changed to {key}. How do I sound?", allow_interrupt=False,
                                                force_voice=True), daemon=True).start()
    return {"ok": True, "voice": persona_voice(key)}


@app.post("/api/model")
async def api_model(request: Request):
    body = await request.json()
    name = str(body.get("name", ""))
    if S.models and name not in S.models:
        return {"ok": False, "error": "That model isn't installed."}
    E.ollama_model = name
    E.setting_set("ollama_model", name)
    threading.Thread(target=E.warmup_ollama, daemon=True).start()
    hub.post("ollama", {"ok": S.ollama_ok, "models": S.models, "model": name})
    return {"ok": True}


@app.post("/api/settings")
async def api_settings(request: Request):
    body = await request.json()
    key, value = body.get("key"), body.get("value")
    if key == "auto_lock_minutes" and value in (0, 5, 15, 30, 60):
        E.setting_set(key, value)
    elif key == "ui_modules" and isinstance(value, dict):
        E.setting_set(key, {m: bool(value.get(m, True)) for m in MODULES})
    elif key == "ui_appearance" and isinstance(value, dict):
        E.setting_set(key, {"accent": str(value.get("accent", "violet"))[:12], "text": str(value.get("text", "default"))[:12],
                            "motion": bool(value.get("motion", True))})
    elif key == "privacy_redlines" and isinstance(value, dict):
        E.setting_set(key, {k: bool(value.get(k, True)) for k in DEFAULT_REDLINES})
        print("[Privacy] Red-lines updated")
    elif key == "display_name" and isinstance(value, str):
        E.setting_set(key, value.strip()[:40])
    elif key == "setup_seen":
        E.setting_set(key, True)
    else:
        return JSONResponse({"error": "unknown setting"}, status_code=400)
    return {"ok": True}


# ---------- productivity: tasks, reminders, notes, pomodoro (Screens 7 and 8)
@app.get("/api/tasks")
def api_tasks():
    return [{**t, "i": n} for n, t in enumerate(E.load_todos())]


@app.post("/api/tasks")
async def api_tasks_add(request: Request):
    body = await request.json()
    task = str(body.get("task", "")).strip()
    if not task:
        return {"ok": False}
    return {"ok": True, "id": E.vault().add_item("task", task[:300], body.get("priority"))}


@app.put("/api/tasks/{task_id}")
async def api_task_edit(task_id: int, request: Request):
    body = await request.json()
    task, priority = str(body.get("task", "")).strip()[:300], body.get("priority")
    E.vault().update_item(task_id, title=task or None, priority=priority if priority in ("high", "medium", "low") else None,
                          done=body["done"] if isinstance(body.get("done"), bool) else None)
    return {"ok": True}


@app.delete("/api/tasks/{task_id}")
def api_task_delete(task_id: int):
    E.vault().delete_item(task_id)
    return {"ok": True}


@app.post("/api/tasks/clear_done")
def api_tasks_clear():
    E.clear_todos()
    return {"ok": True}


@app.get("/api/reminders")
def api_reminders():
    return sorted(({"id": r["id"], "message": r["title"], "time": r["due_at"], "due": r["done"]}
                   for r in E.vault().items("reminder")), key=lambda r: r["time"])


@app.post("/api/reminders")
async def api_reminders_add(request: Request):
    body = await request.json()
    msg = str(body.get("message", "")).strip()
    if not msg:
        return {"ok": False}
    try:
        if body.get("at"):
            due = datetime.datetime.fromisoformat(str(body["at"]))
        else:
            due = datetime.datetime.now() + datetime.timedelta(minutes=max(1, min(int(body.get("minutes", 15)), 60 * 24 * 7)))
    except (TypeError, ValueError):
        return {"ok": False, "error": "That time isn't valid."}
    if due.tzinfo or due <= datetime.datetime.now():
        return {"ok": False, "error": "Choose a time in the future."}
    E.add_reminder(msg[:200], due)
    return {"ok": True}


@app.delete("/api/reminders/{reminder_id}")
def api_reminder_delete(reminder_id: int):
    E.vault().delete_item(reminder_id)
    return {"ok": True}


@app.get("/api/habits")
def api_habits():
    today = datetime.date.today().isoformat()
    return [{**h, "today": today in h["dates"], "dates": h["dates"][-60:]} for h in E.vault().habits()]


@app.post("/api/habits")
async def api_habits_track(request: Request):
    body = await request.json()
    name = str(body.get("name", "")).strip()[:60]
    return {"ok": bool(name), "message": E.track_habit(name) if name else ""}


@app.delete("/api/habits/{habit_id}")
def api_habit_delete(habit_id: int):
    E.vault().delete_habit(habit_id)
    return {"ok": True}


@app.get("/api/notes")
def api_notes():
    return E.vault().notes()


@app.post("/api/notes")
async def api_notes_add(request: Request):
    body = await request.json()
    content = str(body.get("content", "")).strip()
    return {"ok": bool(content) and E.save_note(content[:5000])}


@app.put("/api/notes/{note_id}")
async def api_note_edit(note_id: int, request: Request):
    body = await request.json()
    content = str(body.get("content", "")).strip()
    if content:
        E.vault().update_note(note_id, content[:5000])
    return {"ok": bool(content)}


@app.delete("/api/notes/{note_id}")
def api_note_delete(note_id: int):
    E.vault().delete_note(note_id)
    return {"ok": True}


@app.post("/api/pomodoro")
async def api_pomodoro(request: Request):
    body = await request.json()
    action = body.get("action")
    if action == "start":
        try:
            work, rest = max(1, min(int(body.get("work", 25)), 180)), max(1, min(int(body.get("rest", 5)), 60))
        except (TypeError, ValueError):
            work, rest = 25, 5
        msg = E.start_pomodoro(work, rest)
    else:
        msg = {"pause": E.pause_pomodoro, "resume": E.resume_pomodoro}.get(action, E.stop_pomodoro)()
    print(f"[Pomodoro] {msg}")
    return {"ok": True, "message": msg, "pomodoro": pomo_state()}


# ---------- memory ("Brain")
@app.get("/api/memory")
def api_memory():
    return [{"key": k, "value": v.get("value", "") if isinstance(v, dict) else v,
             "updated": v.get("updated", v.get("timestamp", "")) if isinstance(v, dict) else ""}
            for k, v in E.load_memory().items()]


@app.post("/api/memory")
async def api_memory_add(request: Request):
    body = await request.json()
    key, value = str(body.get("key", "")).strip(), str(body.get("value", "")).strip()
    if not key or not value:
        return {"ok": False}
    E.remember_fact(key[:80], value[:500])
    return {"ok": True}


@app.delete("/api/memory/{key}")
def api_memory_forget(key: str):
    E.forget_fact(key)
    return {"ok": True}


# ---------- search
@app.get("/api/search")
def api_search(q: str = ""):
    q = q.strip()
    if len(q) < 2:
        return {"conversations": [], "notes": [], "tasks": [], "facts": []}
    like = f"%{q}%"
    ql = q.lower()
    conv = E.vault().read("SELECT role, content, created_at, session_id FROM Messages WHERE content LIKE ? ORDER BY msg_id DESC LIMIT 30", (like,))
    return {"conversations": [{"role": r, "content": c, "timestamp": t, "session": sid} for r, c, t, sid in conv],
            "notes": [n for n in E.vault().notes(5000) if ql in n["content"].lower()][:20],
            "tasks": [t for t in api_tasks() if ql in t["task"].lower()],
            "facts": [f for f in api_memory() if ql in f["key"].lower() or ql in str(f["value"]).lower()]}


# ---------- library (workspace files)
@app.get("/api/library")
def api_library():
    ws_dir = workspace_dir()
    files = []
    for name in os.listdir(ws_dir):
        p = os.path.join(ws_dir, name)
        if os.path.isfile(p):
            st = os.stat(p)
            files.append({"name": name, "kb": round(st.st_size / 1024, 1),
                          "modified": datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes")})
    return sorted(files, key=lambda f: f["modified"], reverse=True)


@app.post("/api/open")
async def api_open(request: Request):
    body = await request.json()
    target = body.get("target")
    if target == "data":
        os.startfile(E.APP_DIR)
    elif target == "workspace":
        os.startfile(workspace_dir())
    elif target == "file":
        ws_dir = os.path.realpath(workspace_dir())
        p = os.path.realpath(os.path.join(ws_dir, str(body.get("name", ""))))
        if not p.startswith(ws_dir + os.sep) or not os.path.isfile(p):
            return {"ok": False, "error": "Only files inside the workspace can be opened."}
        if E.is_redlined(p):
            return {"ok": False, "error": "That file is covered by a privacy red-line (Settings > Permissions)."}
        os.startfile(p)
    elif target == "ollama_download":
        webbrowser.open("https://ollama.com/download")
    else:
        return {"ok": False}
    return {"ok": True}


# ---------- True Sight / Local Analysis (UC-07, UC-08)
@app.post("/api/truesight/scan")
async def api_scan(request: Request):
    body = await request.json()
    if S.scanning:
        return {"ok": False, "error": "A scan is already running."}
    question = str(body.get("question", "")).strip() or "Describe what is on this screen."
    S.scanning = True
    threading.Thread(target=scan_worker, args=(question, bool(body.get("hide", True))), daemon=True).start()
    return {"ok": True}


def scan_worker(question, hide):
    hwnd = None
    try:
        hub.post("scan_stage", "Reading the screen with Windows.Media.Ocr...")
        if hide:
            time.sleep(0.15)
            hwnd = hide_window()
            time.sleep(0.45)  # let the window finish hiding so OCR reads the app behind it
        start = time.time()
        try:
            text = E.ocr_screen()
        except Exception as e:
            hub.post("scan_done", {"text": None, "answer": f"True Sight couldn't read the screen: {e}"})
            return
        finally:
            if hide:
                show_window(hwnd)
        ocr_time = time.time() - start
        if not text:
            hub.post("scan_done", {"text": "", "answer": "I couldn't find any readable text on your screen."})
            return
        model = E.choose_model()
        hub.post("scan_stage", f"Asking {model} about the screen text...")
        try:
            ans = E.ask_about_screen_text(text, f"{question} Answer in at most 3 short sentences, suitable for speaking aloud.",
                                          E.TRUE_SIGHT_MAX_REPLY_TOKENS)
        except E.requests.exceptions.ConnectionError:
            hub.post("scan_done", {"text": text, "answer": "Ollama is not running. Please start Ollama first."})
            ollama_down()
            return
        except Exception as e:
            hub.post("scan_done", {"text": text, "answer": f"True Sight couldn't analyse the screen: {e}"})
            return
        total = time.time() - start
        E.record_metric("true_sight_s", total)
        print(f"[True Sight] OCR {ocr_time:.1f} s + analysis {total - ocr_time:.1f} s = {total:.1f} s")
        hub.post("scan_done", {"text": text, "answer": ans, "total": round(total, 2), "ocr": round(ocr_time, 2),
                               "llm": round(total - ocr_time, 2), "model": model})
        if E.voice_mode:
            threading.Thread(target=lambda: E.speak(ans, allow_interrupt=False), daemon=True).start()
    finally:
        S.scanning = False


# ---------- metrics, timeline (Desktop View, Timeline)
@app.get("/api/metrics")
def api_metrics():
    import psutil
    times = E.vault().metric_values("response_time_s", 20)
    ts = E.vault().metric_values("true_sight_s", 1)
    mem = psutil.virtual_memory()
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    disk = psutil.disk_usage(drive)
    counts = {"messages": E.vault().read("SELECT COUNT(*) FROM Messages")[0][0],
              "notes": E.vault().read("SELECT COUNT(*) FROM NotesAndFacts WHERE kind = 'note'")[0][0],
              "tasks": len(E.load_todos()), "facts": len(E.load_memory())}
    return {"chaos_mb": round(E.get_chaos_memory_mb()), "ram_limit": E.RAM_LIMIT_MB,
            "response_times": [round(t, 2) for t in times],
            "avg_response": round(sum(times) / len(times), 2) if times else None,
            "true_sight": round(ts[0], 2) if ts else None,
            "cpu": round(psutil.cpu_percent(interval=None)), "ram_percent": round(mem.percent),
            "ram_total_gb": round(mem.total / 1024 ** 3, 1), "disk_percent": round(disk.percent),
            "battery": battery(), "counts": counts, "db_kb": db_size_kb(),
            "pomodoro": pomo_state(), "next_reminder": next((r for r in api_reminders() if not r["due"]), None)}


@app.get("/api/timeline")
def api_timeline(limit: int = 200):
    lines = list(LOG_LINES)[-min(limit, 600):]
    return [{"time": datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S"), "text": text} for t, text in reversed(lines)]


# ---------- custom gestures
@app.get("/api/gestures")
def api_gestures():
    import gesture_actions
    return {"available": gestures.available, "status": gestures.status, "builtin": gesture_actions.BUILTIN,
            "poses": gesture_actions.CUSTOM_POSES, "actions": sorted(gesture_actions.ACTIONS),
            "custom": gesture_actions.load(os.path.join(E.APP_DIR, "chaos_gestures.json"))}


@app.post("/api/gestures")
async def api_gestures_save(request: Request):
    import gesture_actions
    body = await request.json()
    pose, action = body.get("pose"), body.get("action") or None
    if pose not in gesture_actions.CUSTOM_POSES or (action and action not in gesture_actions.ACTIONS):
        return {"ok": False}
    gesture_actions.save(os.path.join(E.APP_DIR, "chaos_gestures.json"), pose, action)
    return {"ok": True}


# ---------- system scan / setup (Screen 11)
def system_scan():
    import psutil
    mem = psutil.virtual_memory()
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    disk = psutil.disk_usage(drive)
    gpu = gpu_info()
    models = ollama_models()
    if models is not None:
        ollama_ok(models)
    cores, threads = psutil.cpu_count(logical=False) or 0, psutil.cpu_count() or 0
    free_gb, total_gb = mem.available / 1024 ** 3, mem.total / 1024 ** 3
    win = platform.release()
    try:
        if int(platform.version().split(".")[2]) >= 22000:
            win = "11"
    except (IndexError, ValueError):
        pass
    checks = [
        {"name": "VRAM Capacity Check", "ok": gpu["vram_gb"] >= 4, "warn": 0 < gpu["vram_gb"] < 4,
         "status": "PASSED" if gpu["vram_gb"] >= 4 else ("LIMITED" if gpu["vram_gb"] else "CPU ONLY"),
         "detail": f"{gpu['name']}: {gpu['vram_gb']} GB. 4 GB+ keeps True Sight under 5 s."},
        {"name": "CPU Core Threads", "ok": threads >= 8, "warn": 4 <= threads < 8,
         "status": "OPTIMIZED" if threads >= 8 else ("MINIMUM" if threads >= 4 else "TOO SLOW"),
         "detail": f"{threads} threads ({cores} physical cores)."},
        {"name": "System Memory", "ok": total_gb >= 15, "warn": 7.5 <= total_gb < 15,
         "status": "RECOMMENDED" if total_gb >= 15 else ("MINIMUM" if total_gb >= 7.5 else "LOW"),
         "detail": f"{total_gb:.1f} GB total, {free_gb:.1f} GB free."},
        {"name": "Available Local Storage", "ok": disk.free / 1024 ** 3 >= 6, "warn": False,
         "status": "VALID" if disk.free / 1024 ** 3 >= 6 else "LOW",
         "detail": f"{disk.free / 1024 ** 3:.1f} GB free on {drive}"},
        {"name": "Ollama Runtime", "ok": models is not None, "warn": models is None and bool(find_ollama_exe()),
         "status": "ONLINE" if models is not None else "OFFLINE",
         "detail": "Running on localhost:11434" if models is not None else
         ("Installed but not running." if find_ollama_exe() else "Not installed (ollama.com)."),
         "action": None if models is not None else ("start_ollama" if find_ollama_exe() else "get_ollama")},
        {"name": f"AI Model ({DEFAULT_MODEL})", "ok": has_model(models, DEFAULT_MODEL), "warn": bool(models),
         "status": "INSTALLED" if has_model(models, DEFAULT_MODEL) else "MISSING",
         "detail": "2.0 GB on disk, ~2.9 GB loaded" if has_model(models, DEFAULT_MODEL) else
         (f"Using {models[0]} for now." if models else "Download once (2.0 GB)."),
         "action": None if has_model(models, DEFAULT_MODEL) or models is None else "pull_model"},
    ]
    try:
        E.get_whisper_model()
        checks.append({"name": "Faster-Whisper base", "ok": True, "warn": False, "status": "READY",
                       "detail": "~145 MB, English and Urdu, runs offline (int8)."})
    except Exception as e:
        checks.append({"name": "Faster-Whisper base", "ok": False, "warn": False, "status": "MISSING", "detail": str(e)[:120]})
    try:
        import speech_recognition as sr
        names = sr.Microphone.list_microphone_names()
        checks.append({"name": "Microphone", "ok": bool(names), "warn": False, "status": "READY" if names else "NONE",
                       "detail": f"{len(names)} audio devices detected" if names else "Type mode still works."})
    except Exception as e:
        checks.append({"name": "Microphone", "ok": False, "warn": False, "status": "ERROR", "detail": str(e)[:120]})
    voices = sapi_voice_names().get("all", [])
    checks.append({"name": "Windows SAPI5 Voices", "ok": bool(voices), "warn": False, "status": "READY" if voices else "NONE",
                   "detail": ", ".join(v.replace("Microsoft ", "") for v in voices)[:120] or "No voices installed."})
    checks.append({"name": "Windows.Media.Ocr", "ok": os.path.isfile(E.TRUE_SIGHT_OCR_SCRIPT), "warn": False,
                   "status": "READY" if os.path.isfile(E.TRUE_SIGHT_OCR_SCRIPT) else "MISSING",
                   "detail": "Built into Windows 10/11."})
    brightness = chaos_tools.get_brightness()
    return {"checks": checks,
            "runtime": {"CPU": f"{threads} Threads ({cores} physical)",
                        "RAM": f"{total_gb:.1f} GB Total ({free_gb:.1f} GB free)",
                        "VRAM": f"{gpu['vram_gb']} GB" if gpu["vram_gb"] else "Shared / unknown",
                        "GPU": gpu["name"],
                        "Storage": f"{disk.free / 1024 ** 3:.1f} GB free / {disk.total / 1024 ** 3:.1f} GB",
                        "OS": f"Windows {win} ({platform.architecture()[0]})",
                        "Brightness": f"{brightness}%" if brightness is not None else "Not controllable",
                        "Low-RAM model": "Installed" if any(m == E.LOW_RAM_MODEL for m in models or []) else "Not installed",
                        "Target Model": E.ollama_model.upper()}}


@app.get("/api/system_scan")
async def api_system_scan():
    return await asyncio.get_running_loop().run_in_executor(None, system_scan)


@app.post("/api/ollama/start")
def api_ollama_start():
    def work():
        clear_banner("ollama")
        toast("Starting Ollama...")
        models = ollama_models()
        if models is None:
            start_ollama()
            models = ollama_models()
        if models is None:
            ollama_down()
        else:
            ollama_ok(models)
            if models:
                E.resolve_ollama_model()
                toast("Ollama is running")
    threading.Thread(target=work, daemon=True).start()
    return {"ok": True}


@app.post("/api/ollama/pull")
async def api_ollama_pull(request: Request):
    body = await request.json()
    name = body.get("name") if body.get("name") in ("llama3.2", "llama3.2:1b", "llama3.2:3b") else DEFAULT_MODEL
    if S.pulling:
        return {"ok": False, "error": "A download is already running."}
    S.pulling = True
    threading.Thread(target=pull_worker, args=(name,), daemon=True).start()
    return {"ok": True}


def pull_worker(name):
    try:
        with E.requests.post(OLLAMA + "/api/pull", json={"name": name, "stream": True}, stream=True,
                             timeout=(5, None)) as r:
            for line in r.iter_lines():
                if not line:
                    continue
                d = json.loads(line)
                if d.get("error"):
                    raise RuntimeError(d["error"])
                total, done = d.get("total"), d.get("completed")
                frac = done / total if total and done else None
                text = d.get("status", "")
                if frac is not None:
                    text = f"Downloading {name}: {done / 1e9:.2f} of {total / 1e9:.2f} GB"
                hub.post("pull", {"frac": frac, "text": text, "done": False})
        E.ollama_model = name
        E.setting_set("ollama_model", name)
        models = ollama_models() or [name]
        ollama_ok(models)
        clear_banner("model")
        hub.post("pull", {"frac": 1, "text": f"{name} installed", "done": True, "ok": True})
        E.warmup_ollama()
    except Exception as e:
        hub.post("pull", {"frac": 0, "text": f"Download failed: {e}"[:160], "done": True, "ok": False})
    finally:
        S.pulling = False


# ---------------------------------------------------------------- server + window
def pick_port():
    for port in [PREFERRED_PORT] + list(range(8001, 8020)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((HOST, port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def find_edge():
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
            if os.path.isfile(p):
                return p
    return shutil.which("msedge")


def open_window(url):
    """Show the interface in its own app window (no tabs or address bar)."""
    edge = find_edge()
    if edge:
        profile = os.path.join(E.APP_DIR, "window")
        args = [edge, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1280,820",
                "--no-first-run", "--no-default-browser-check", "--disable-sync", "--disable-extensions",
                "--disable-features=Translate,msEdgeSidebarV2", "--disable-background-mode"]
        return subprocess.Popen(args, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    webbrowser.open(url)
    return None


def existing_session():
    """If CHAOS is already running, return its address so we just open another window."""
    try:
        with open(SESSION_FILE, encoding="utf-8") as f:
            d = json.load(f)
        r = E.requests.get(f"http://{HOST}:{d['port']}/healthz", timeout=1.5)
        if r.ok and r.json().get("app") == "chaos":
            return d
    except Exception:
        pass
    return None


_server = None


def shutdown():
    try:
        engine.running = False
        gestures.stop()
        E.stop_pomodoro()
        E.stop_screen_watcher()
        import keyboard
        keyboard.unhook_all()
    except Exception:
        pass
    try:
        os.remove(SESSION_FILE)
    except OSError:
        pass
    os._exit(0)


def main():
    global PORT, engine, _server
    other = existing_session()
    if other:
        open_window(f"http://{HOST}:{other['port']}/#t={other['token']}")
        return

    E.get_db()
    E.load_preferences()
    saved_model = E.setting_get("ollama_model")
    if saved_model:
        E.ollama_model = saved_model
    E.ui_hook = on_engine_request
    E.internet_prompt = internet_gate.ask
    engine = EngineBridge()
    engine.listening = not E.type_input_mode
    if E.setting_get("pin_hash"):
        S.locked = True
        engine.locked = True

    PORT = pick_port()
    config = uvicorn.Config(app, host=HOST, port=PORT, log_level="warning", access_log=False, ws="websockets",
                            log_config=None)
    _server = uvicorn.Server(config)
    threading.Thread(target=_server.run, daemon=True, name="chaos-server").start()
    for _ in range(100):
        if _server.started:
            break
        time.sleep(0.05)
    print(f"[CHAOS] Interface on http://{HOST}:{PORT} (localhost only)")
    try:
        with open(SESSION_FILE, "w", encoding="utf-8") as f:
            json.dump({"port": PORT, "token": TOKEN, "pid": os.getpid()}, f)
    except OSError:
        pass

    threading.Thread(target=boot, daemon=True, name="chaos-boot").start()
    threading.Thread(target=stats_loop, daemon=True, name="chaos-stats").start()
    register_hotkey()
    if os.environ.get("CHAOS_NO_WINDOW"):  # development: open the printed address in any browser
        print(f"[CHAOS] Open http://{HOST}:{PORT}/#t={TOKEN}")
    else:
        open_window(f"http://{HOST}:{PORT}/#t={TOKEN}")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    main()
