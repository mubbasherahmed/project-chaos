"""
C.H.A.O.S. command layer: exact commands that run before the general keyword chain and the AI
(SRS P-FR-05, P-FR-12, SRS-FR-26, NFR-10).

To add a command, write a function and register it:

    @register_command(r"\\bhello world\\b", priority=50)
    def hello(q, raw):
        return "Hello, world."

q is the lower-case text, raw is what the user really wrote. Return the reply, or None to let the
next command try. Commands with a lower priority number are tried first.

Two safety rules live here:
  * ask_first(): shutdown, restart, deleting and erasing wait for a yes, for at most 30 seconds;
  * honest(): the AI only writes text, so it may not claim that it changed something on the PC.
"""
import datetime
import os
import re
import threading
import time
import urllib.parse

import chaos_tools as tools

E = None          # the engine (CHAOS.py), set by bind()
COMMANDS = []     # (priority, pattern, function)
CONFIRM_SECONDS = 30


def bind(engine):
    global E
    E = engine


def register_command(pattern, priority=50):
    def add(fn):
        COMMANDS.append((priority, re.compile(pattern, re.I), fn))
        COMMANDS.sort(key=lambda c: c[0])
        return fn
    return add


def dispatch(query):
    """Try the registered commands. Returns process_command()'s result tuple, or None if none fits."""
    raw = E.raw_query if E.raw_query and E.raw_query.lower().strip() == query.strip() else query
    q = query.strip()
    for _, pattern, fn in list(COMMANDS):
        if pattern.search(q):
            reply = fn(q, raw.strip())
            if reply is None:
                continue
            if isinstance(reply, tuple):
                return reply
            interrupted, text = E.speak(reply) if reply else (False, None)
            return None, False, interrupted, text
    return None


def is_question(q):
    return bool(re.match(r"(?:hey |ok |okay |so |but )?(?:chaos,? )?(why|how|what|when|who|which|explain|does|do|did|is|are|should|tell me (?:why|how|about))\b", q))


# ---------------------------------------------------------------- 30-second confirmation gate
_pending = None
_gate = threading.Lock()


def ask_first(title, detail, run):
    """Hold an action until the user says yes. Nothing happens on no, silence or a new request."""
    global _pending
    with _gate:
        replaced, _pending = _pending, {"id": time.time_ns(), "title": title, "run": run,
                                        "until": time.time() + CONFIRM_SECONDS}
        mine = _pending
    if replaced:
        E.ui("confirm_closed", str(replaced["id"]))
    threading.Timer(CONFIRM_SECONDS, _expire, args=(mine["id"],)).start()
    E.ui("confirm", {"id": str(mine["id"]), "title": title, "detail": detail, "seconds": CONFIRM_SECONDS})
    print(f"[Safety] Waiting for confirmation: {title}")
    return f"{title} {detail} Say yes or no. I'll cancel in {CONFIRM_SECONDS} seconds."


def _expire(pid):
    global _pending
    with _gate:
        if not _pending or _pending["id"] != pid:
            return
        title, _pending = _pending["title"], None
    E.ui("confirm_closed", str(pid))
    print(f"[Safety] No answer, cancelled: {title}")


def resolve(yes, pid=None):
    """Answer the open confirmation. Returns the reply, or None if nothing is waiting."""
    global _pending
    with _gate:
        if not _pending or (pid is not None and str(_pending["id"]) != str(pid)) or time.time() > _pending["until"]:
            return None
        action, _pending = _pending, None
    E.ui("confirm_closed", str(action["id"]))
    print(f"[Safety] {'Confirmed' if yes else 'Cancelled'}: {action['title']}")
    if not yes:
        return "Cancelled. Nothing was changed."
    try:
        return action["run"]()
    except Exception as e:
        return f"That didn't work: {e}"


@register_command(r"^(yes|yeah|yep|yes please|confirm|confirmed|do it|go ahead|proceed|no|nope|cancel|stop|never ?mind|don'?t)[.!]?$", 1)
def answer_confirmation(q, raw):
    return resolve(bool(re.match(r"y|confirm|do it|go|proceed", q)))


# ---------------------------------------------------------------- PIN and lock: never role-played by the AI
@register_command(r"\b(set|create|add|change|make|remove|delete|reset|setup|set up|disable)\b.*\bpin\b", 5)
def pin(q, raw):
    if is_question(q) or re.search(r"\bpin\b.{0,20}\b(tab|taskbar|message|post)\b|pinterest", q):
        return None
    if E.ui("open", "pin"):
        return "I can't set or change a PIN from the chat. I've opened the PIN screen for you: type the PIN there."
    return "The PIN can only be set in the desktop app, under Settings, System."


@register_command(r"^(please )?lock( (chaos|yourself|the app|app|this app|the session|session|it))?( now)?[.!]?$", 5)
def lock(q, raw):
    result = E.ui("lock", None)
    if result == "locked":
        return ""
    if result == "no_pin":
        E.ui("open", "pin")
        return "There is no PIN yet, so I can't lock. I've opened the PIN screen: set one first."
    return "The lock works in the desktop app only."


@register_command(r"^(please )?unlock\b", 5)
def unlock(q, raw):
    return None if re.search(r"\b(phone|door|file|bootloader)\b", q) else "I'm not locked. When I am, only the PIN screen can unlock me."


# ---------------------------------------------------------------- privacy red-lines
REDLINE_WORDS = ((r"\.env\b|\benv(ironment)?\b", ".Environment-Variables", ".env"),
                 (r"\bssh\b|\bpem\b", ".SSH-Keys", "id_rsa"),
                 (r"\bcredential", ".Local-Credentials", "credentials.json"),
                 (r"\bbrowser|\bcookies\b", ".Browser-History", "cookies"),
                 (r"\btemp(orary)?\b", ".Temporary-System-Files", "a.tmp"))


@register_command(r"\b(block|exclude|protect|red-?line|unblock|allow)\b.*(\.env\b|\benv\b|environment var|\bssh\b|\bpem\b|credential|browser|cookies|\btemp)", 6)
def redline(q, raw):
    if is_question(q):
        return None
    if re.search(r"\b(unblock|allow)\b", q):
        E.ui("open", "permissions")
        return "Red-lines can only be switched off by you, in Settings, Permissions. Nothing was changed."
    for pattern, group, sample in REDLINE_WORDS:
        if re.search(pattern, q):
            rules = E.setting_get("privacy_redlines") or {g: True for g in E.REDLINE_RULES}
            already = rules.get(group, True)
            rules[group] = True
            E.setting_set("privacy_redlines", rules)
            E.ui("redlines", rules)
            if not E.is_redlined(os.path.join(E.workspace(), sample)):
                return "That didn't work. Check Settings, Permissions."
            return f"{group.strip('.').replace('-', ' ')} files {'were already' if already else 'are now'} blocked. I tested it: {sample} is refused."
    return None


# ---------------------------------------------------------------- conversation history
@register_command(r"\b(clear|erase|wipe|delete)\b.*\b(conversations?|chats?|chat history|history)\b", 7)
def clear_history(q, raw):
    if is_question(q) or "clipboard" in q or "browser" in q:
        return None

    def run():
        E.clear_conversations()
        E.ui("history_cleared", None)
        return "Your conversation history is erased. Notes, tasks and facts are kept."
    return ask_first("Erase all conversation history?", "This can't be undone. Notes, facts and tasks are kept.", run)


@register_command(r"\b(export|save|download)\b.*\b(conversations?|chats?|history)\b", 7)
def export(q, raw):
    if is_question(q):
        return None
    if "encrypt" in q or "password" in q or "passphrase" in q:
        if E.ui("open", "export_encrypted"):
            return "Choose a passphrase in the window I opened. The export is saved after that."
        return "Encrypted export needs the desktop app."
    ok, result = E.export_conversation(E.workspace(), "json" if "json" in q else "md")
    return f"Exported to {result} in your workspace." if ok else result


# ---------------------------------------------------------------- destructive Windows commands (P-FR-12)
@register_command(r"\b(cancel|abort|stop)\b.*\b(shut ?down|restart|reboot)\b", 9)
def cancel_shutdown(q, raw):
    waiting = resolve(False)
    if waiting:
        return waiting
    return "The shutdown is cancelled." if E.shutdown_pc("cancel") else "No shutdown was running."


@register_command(r"\b(shut ?down|power off|turn off|restart|reboot)\b", 10)
def power_down(q, raw):
    if is_question(q):
        return None
    if re.search(r"\b(chaos|yourself|the app)\b", q):
        if re.search(r"restart|reboot", q):
            return "Close my window and open CHAOS again to restart me."
        return None  # 'exit' is handled by the general commands
    restart = bool(re.search(r"restart|reboot", q))
    plain = re.fullmatch(r"(please )?(shut ?down|power off|restart|reboot)( now| please| in .+| after .+)?[.!]?", q)
    if not plain and not re.search(r"\b(pc|computer|laptop|windows|machine|system)\b", q):
        return None if "turn off" in q else "I only shut down or restart the PC. Say 'shut down the PC' or 'restart the PC'."
    seconds = E.parse_time_duration(q) or 60
    word = "Restart" if restart else "Shut down"

    def run():
        if E.shutdown_pc("restart" if restart else "shutdown", seconds):
            return f"The PC will {word.lower()} in {seconds} seconds. Say 'cancel shutdown' to stop it."
        return f"Windows refused to {word.lower()}."
    return ask_first(f"{word} the PC?", "Unsaved work in other apps can be lost.", run)


@register_command(r"\b(empty|clear|clean)\b.*\b(recycle bin|trash|bin)\b", 10)
def recycle_bin(q, raw):
    return None if is_question(q) else ask_first("Empty the Recycle Bin?", "Everything in it is deleted permanently.", E.empty_recycle_bin)


@register_command(r"\b(clear|clean|delete|remove)\b.*\btemp(orary)?( files?)?\b", 10)
def temp_files(q, raw):
    return None if is_question(q) else ask_first(
        "Clear temporary files?", "Deletes items in your Windows temp folder that are older than a day.", E.clear_temp_files)


# ---------------------------------------------------------------- workspace files (P-FR-09)
def workspace_file(name):
    """Full path of an existing or new workspace file, or (None, reason)."""
    name = name.strip().strip("\"'")
    root = os.path.realpath(E.workspace())
    path = os.path.realpath(os.path.join(root, name))
    if not os.path.exists(path) and "." not in os.path.basename(name):
        path += ".txt"
    if path == root or not path.startswith(root + os.sep):
        print(f"[Security] Blocked a file outside the workspace: {name}")
        return None, "I can only work with files inside the workspace folder."
    if E.is_redlined(path):
        print(f"[Privacy] Blocked by a privacy red-line: {os.path.basename(path)}")
        return None, "That file is covered by a privacy red-line, so I won't touch it."
    return path, None


@register_command(r"\brename (?:the |my )?(?:file )?(.+?) (?:to|as|into) (.+)", 12)
def rename_file(q, raw):
    m = re.search(r"\brename (?:the |my )?(?:file )?(.+?) (?:to|as|into) (.+)", raw, re.I)
    old, why = workspace_file(m.group(1))
    if why:
        return why
    if not os.path.isfile(old):
        return f"I can't find {m.group(1).strip()} in your workspace."
    target = m.group(2).strip().rstrip(".")
    if not os.path.splitext(target)[1]:
        target += os.path.splitext(old)[1]
    new, why = workspace_file(target)
    if why:
        return why
    if os.path.exists(new):
        return f"{os.path.basename(new)} already exists, so I didn't rename anything."
    os.rename(old, new)
    return f"Renamed {os.path.basename(old)} to {os.path.basename(new)}."


@register_command(r"\b(delete|remove) (?:the |my )?file (.+)", 12)
def delete_file(q, raw):
    name = re.sub(r"^(called|named)\s+", "", re.search(r"file (.+)", raw, re.I).group(1), flags=re.I)
    path, why = workspace_file(name)
    if why:
        return why
    if not os.path.isfile(path):
        return f"I can't find {name} in your workspace."

    def run():
        os.remove(path)
        return f"{os.path.basename(path)} is deleted."
    return ask_first(f"Delete {os.path.basename(path)}?", "It is removed from your workspace permanently.", run)


@register_command(r"\bread (?:the |my )?file (.+)", 12)
def read_file(q, raw):
    path, why = workspace_file(re.search(r"file (.+)", raw, re.I).group(1))
    if why:
        return why
    if not os.path.isfile(path):
        return "I can't find that file in your workspace."
    with open(path, "rb") as f:
        text = tools.file_text(path, f.read(200_000), lambda *_: "")
    return f"{os.path.basename(path)} says: {text[:1500]}" if text else f"{os.path.basename(path)} is empty."


# ---------------------------------------------------------------- tasks, Pomodoro, reminders (P-FR-21, P-FR-22)
TASK = re.compile(r"\b(?:add|create|make|new)\b((?: \w+){0,3}?)(?: (high|medium|low|urgent)[ -]priority)? (?:task|to-?do)s?\b(?: (?:called|named|to|for|that says))?[:,]?\s*(.*)", re.I)


def add_task_from(text):
    """'add a high-priority task Buy milk' -> reply, or None if the text isn't about adding a task."""
    m = TASK.search(text)
    if not m:
        return None
    title, level = m.group(3).strip(" .\"'"), m.group(2) or ""
    tail = re.search(r"[,(]?\s*(?:with |as |at )?(high|medium|low|urgent)[ -]priority\)?$", title, re.I)
    if tail:
        level, title = tail.group(1), title[:tail.start()].strip(" ,")
    level = {"urgent": "high"}.get(level.lower(), level.lower()) or "medium"
    if not title or title.lower() in ("list", "to my list"):
        return "What should the task say? For example: add a high priority task finish the report."
    E.vault().add_item("task", title[:300], level)
    E.ui("refresh", None)
    return f"Added a {level}-priority task: {title}."


@register_command(r"\bpomodoro\b|\b(start|begin|stop|end|pause|resume)\b.*\b(focus|focus timer|focus session|focus mode)\b", 15)
def pomodoro(q, raw):
    if is_question(q):
        return E.pomodoro_status() if re.search(r"left|running|status|long|much", q) else None
    if re.search(r"\b(stop|end|cancel)\b", q):
        reply = E.stop_pomodoro()
    elif "pause" in q:
        reply = E.pause_pomodoro()
    elif re.search(r"\b(resume|continue|unpause)\b", q):
        reply = E.resume_pomodoro()
    else:
        numbers = [int(n) for n in re.findall(r"\b(\d{1,3})\b", re.split(r"\btask\b", q)[0])][:2]
        reply = E.start_pomodoro(max(1, min(numbers[0], 180)) if numbers else 25,
                                 max(1, min(numbers[1], 60)) if len(numbers) > 1 else 5)
    E.ui("refresh", None)
    task = add_task_from(raw)
    return f"{reply} {task}" if task else reply


@register_command(r"\b(add|create|make|new)\b.*\b(task|to-?do)s?\b", 16)
def task_add(q, raw):
    return None if is_question(q) else add_task_from(raw)


@register_command(r"\badd (.+) to (?:my |the )?(?:to-?do|task)?s? ?list\b", 15)
def task_add_list(q, raw):
    title = re.search(r"\badd (.+) to (?:my |the )?(?:to-?do|task)?s? ?list\b", raw, re.I).group(1)
    return add_task_from("add task " + title)


@register_command(r"\b(delete|remove) (?:task|to-?do)(?: number)? (\d+)", 16)
def task_delete(q, raw):
    n, items = int(re.search(r"(\d+)", q).group(1)), E.vault().items("task")
    if not 1 <= n <= len(items):
        return f"There is no task {n}."
    E.vault().delete_item(items[n - 1]["id"])
    E.ui("refresh", None)
    return f"Deleted task {n}: {items[n - 1]['title']}."


def reminder_time(q):
    """When a reminder is due, from 'in 20 minutes', 'at 5:30 pm' or 'tomorrow at 9'."""
    now = datetime.datetime.now()
    m = re.search(r"\bin (\d+|an?|half an)\s*(seconds?|secs?|minutes?|mins?|hours?|days?)\b", q)
    if m:
        n = {"a": 1, "an": 1, "half an": 0.5}.get(m.group(1)) or int(m.group(1))
        unit = {"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}[m.group(2)[0]]
        return now + datetime.timedelta(**{unit: n}), m.span()
    m = re.search(r"\b(tomorrow )?at (\d{1,2})(?::(\d\d))?\s*(am|pm|a\.m\.|p\.m\.)?( tomorrow)?", q)
    if m:
        hour, minute, half = int(m.group(2)), int(m.group(3) or 0), (m.group(4) or "")[:1]
        if hour > 23 or minute > 59:
            return None, None
        if half == "p" and hour < 12:
            hour += 12
        if half == "a" and hour == 12:
            hour = 0
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if m.group(1) or m.group(5):
            due += datetime.timedelta(days=1)
        elif due <= now:
            due += datetime.timedelta(hours=12) if not half and hour < 12 and due + datetime.timedelta(hours=12) > now else datetime.timedelta(days=1)
        return due, m.span()
    return None, None


@register_command(r"\bremind me\b|\bset (?:a )?reminder\b|\bnew reminder\b", 17)
def reminder_add(q, raw):
    due, span = reminder_time(q)
    if not due:
        return "When? Say, for example: remind me to call Ali in 20 minutes, or at 5 pm."
    text = raw[:span[0]] + " " + raw[span[1]:]
    text = re.sub(r"^.*?\b(?:remind me|reminder)\b", "", text, flags=re.I)
    text = re.sub(r"^\s*(?:to|about|that|for)\b", "", text.strip(), flags=re.I).strip(" .,") or "Reminder"
    E.add_reminder(text, due)
    E.ui("refresh", None)
    day = "" if due.date() == datetime.date.today() else due.strftime(" on %d %B")
    return f"Reminder set for {due.strftime('%I:%M %p').lstrip('0')}{day}: {text}."


@register_command(r"\b(list|show|what are)\b.*\breminders\b|^my reminders$", 17)
def reminder_list(q, raw):
    return E.list_reminders()


@register_command(r"\b(what|show|list)\b.*\b(tasks|to-?dos?|to-?do list)\b|^my (tasks|to-?dos)$|^(task|to-?do) list$", 17)
def task_list(q, raw):
    return E.list_todos()


# ---------------------------------------------------------------- facts, with the user's own capitals
@register_command(r"\bremember (?:that )?(.+?) (?:is|are) (.+)", 20)
def remember(q, raw):
    m = re.search(r"\bremember (?:that )?(?:my )?(.+?) (is|are) (.+)", raw, re.I)
    if not m or is_question(q):
        return None
    key, value = m.group(1).strip(), m.group(3).strip(" .")
    E.vault().set_fact(key, value)
    E.ui("refresh", None)
    return f"I'll remember that {key} {m.group(2).lower()} {value}."


# ---------------------------------------------------------------- brightness, power plan, RAM (P-FR-10, P-FR-12)
@register_command(r"\bbrightness\b|\b(dim|brighten)\b.*\b(screen|display)\b", 25)
def brightness(q, raw):
    now = tools.get_brightness()
    if now is None:
        return "Windows can't control the brightness of this screen. External monitors have their own buttons."
    number = re.search(r"(\d{1,3})", q)
    if number:
        level = int(number.group(1))
        if re.search(r"\bby\b", q):
            level = now + (-level if re.search(r"down|lower|decrease|reduce|dim", q) else level)
    elif re.search(r"\b(max|maximum|full)\b", q):
        level = 100
    elif re.search(r"\b(min|minimum|lowest)\b", q):
        level = 5
    elif re.search(r"down|lower|decrease|reduce|\bdim\b|less", q):
        level = now - 20
    elif re.search(r"\bup\b|increase|raise|brighten|more|higher", q):
        level = now + 20
    else:
        return f"Brightness is at {now} percent."
    result = tools.set_brightness(max(5, min(100, level)))  # never fully dark
    return f"Brightness set to {result} percent." if result is not None else "Windows refused to change the brightness."


@register_command(r"\b(performance|power sav\w+|battery sav\w+|balanced|eco)\b.*\b(mode|plan)\b", 25)
def power_plan(q, raw):
    if is_question(q):
        return None
    return tools.set_power_plan("performance" if "performance" in q else "balanced" if "balanced" in q else "saver")[1]


@register_command(r"\b(eating|using|hogging|taking)\b.*\b(ram|memory)\b|\bram (hogs?|usage by app)\b|^(top|running|show) processes$", 25)
def ram(q, raw):
    rows = tools.memory_by_app()
    return "Using the most RAM: " + ", ".join(
        f"{n} {mb / 1024:.1f} GB" if mb >= 1024 else f"{n} {mb} MB" for n, mb, _ in rows) + "."


# ---------------------------------------------------------------- internet: off unless the user allows it (SRS-FR-26)
@register_command(r"\b(turn|switch|enable|disable|allow|block|go)\b.*\b(internet|web access|online|offline)\b", 28)
def internet(q, raw):
    if is_question(q):
        return None
    off = bool(re.search(r"\b(off|disable|block|offline)\b", q))
    if off:
        E.set_internet(False)
        return "Internet access is off. I'll stay on this PC."
    if E.ui("open", "search"):
        return "Internet access is your decision: I've opened the setting. Nothing was changed."
    return "Internet access can be switched on in the desktop app's settings."


@register_command(r"\bplay (.+) on youtube\b|\byoutube (.+)", 30)
def youtube(q, raw):
    m = re.search(r"\bplay (.+) on youtube\b|\byoutube (?:for )?(.+)", raw, re.I)
    topic = (m.group(1) or m.group(2)).strip()
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(topic)
    return f"Searching YouTube for {topic}." if E.open_website(url, "YouTube search") else E.OFFLINE_BLOCK_MESSAGE


@register_command(r"\b(enable|disable|start|stop|turn (?:on|off)|switch (?:on|off))\b.*\b(gestures?|hand (?:control|tracking))\b", 30)
def gestures(q, raw):
    on = not re.search(r"\b(disable|stop|off)\b", q)
    result = E.ui("gestures", on)
    return result if isinstance(result, str) else "Gestures work in the desktop app only."


# ---------------------------------------------------------------- open questions go to the local AI
LOCAL_TOPICS = (r"\b(my|your|you|screen|clipboard|battery|cpu|ram|memory|processes|ip|weather|news|headlines|time|date|day is it|pc|computer|"
                r"laptop|copied|true sight|volume|habits?|tasks?|to-?dos?|reminders?|notes?|files?|wikipedia|chaos|pomodoro|this code|system)\b|\d")


@register_command(r"^(what|what's|whats|who|who's|why|how|when|where|which|explain|define|describe|tell me|compare|write|give me)\b", 90)
def open_question(q, raw):
    if re.search(LOCAL_TOPICS, q) and not re.match(r"^(why|explain|describe|compare|write)\b", q):
        return None
    if re.search(r"\b(joke|quote|motivat|random|password|this code|copied|clipboard|screen)\b", q):
        return None
    return E.ai_reply(raw)


# ---------------------------------------------------------------- honesty guard
_DONE = (r"set|locked|unlocked|blocked|deleted|removed|created|opened|closed|saved|added|started|enabled|disabled|sent|installed|"
         r"exported|scheduled|turned (?:on|off)|moved|renamed|updated|executed|activated|deactivated|bypassed|secured|cleared|emptied")
_FIRST_PERSON = re.compile(rf"\bI(?:'ve| have|'m| am)?\s+(?:now |just |successfully |already )*(?:{_DONE})\b|\bexecuting (?:the |your )?command", re.I)
_PASSIVE = re.compile(rf"\b(?:is|are|was|were|has been|have been)\s+(?:now |successfully |been )*(?:{_DONE})\b|\ball set\b|\bdone[.!]|"
                      rf"\b(?:pomodoro|timer|recording) started\b|\bsuccessfully (?:{_DONE})\b", re.I)
_REQUEST = re.compile(r"^(?:please |hey |chaos,? |can you |could you |would you |i want you to |now )*(set|lock|unlock|block|unblock|open|close|delete|"
                      r"remove|create|make|add|start|stop|send|install|export|save|turn|enable|disable|move|rename|clear|empty|schedule|run|execute|"
                      r"activate|deactivate|change|update|book|order|download|print|connect|protect)\b", re.I)
NOT_DONE = ("I didn't do that: the AI can only write text, and nothing was changed on this PC. "
            "Say 'what can you do' for the commands I can really run.")


def wants_action(query):
    return bool(_REQUEST.match(query.strip()))


def honest(query, answer):
    """Replace an AI reply that claims an action it can't have done."""
    if wants_action(query) and (_FIRST_PERSON.search(answer) or _PASSIVE.search(answer)):
        print("[Honesty] The AI claimed an action it can't do; the reply was replaced")
        return NOT_DONE
    if _FIRST_PERSON.search(answer):
        print("[Honesty] The AI claimed an action it can't do; a note was added")
        return answer.rstrip() + "\n\n(This is only the AI's text. Nothing was changed on this PC.)"
    return answer
