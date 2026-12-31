"""
C.H.A.O.S. tools: small, self-contained actions used by the command layer and the desktop app.
Each one returns what really happened, so CHAOS never has to guess (or let the AI guess).
"""
import base64
import collections
import hashlib
import json
import os
import re
import secrets
import subprocess
import zipfile

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# ---------------------------------------------------------------- screen brightness (P-FR-10)

def _powershell(command, timeout=10):
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                          capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)


def get_brightness():
    """Brightness of the built-in display in percent, or None if Windows can't control it."""
    out = _powershell("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | "
                      "Select-Object -First 1).CurrentBrightness")
    text = out.stdout.strip()
    return int(text) if out.returncode == 0 and text.isdigit() else None


def set_brightness(percent):
    """Set the display brightness. Returns the level Windows reports afterwards, or None."""
    percent = max(0, min(100, int(percent)))
    out = _powershell(
        "$ErrorActionPreference='Stop'; $m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods; "
        f"$m | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={percent}}} | Out-Null; "
        "Start-Sleep -Milliseconds 150; "
        "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness")
    text = out.stdout.strip()
    return int(text) if out.returncode == 0 and text.isdigit() else None


# ---------------------------------------------------------------- power plans
POWER_PLANS = {"balanced": "381b4222-f694-41f0-9685-ff5bb260df2e",
               "performance": "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
               "saver": "a1841308-3541-4fab-bc81-f71556f20b4a"}


def set_power_plan(name):
    """Activate a Windows power plan. Returns (ok, message)."""
    guid = POWER_PLANS[name]
    label = {"balanced": "Balanced", "performance": "High performance", "saver": "Power saver"}[name]
    plans = subprocess.run(["powercfg", "/list"], capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW).stdout.lower()
    if guid not in plans:
        return False, f"This PC doesn't have the {label} power plan, so nothing was changed."
    subprocess.run(["powercfg", "/setactive", guid], capture_output=True, timeout=10, creationflags=NO_WINDOW)
    active = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=10, creationflags=NO_WINDOW).stdout.lower()
    if guid in active:
        return True, f"Power plan set to {label}."
    return False, f"Windows didn't switch to the {label} power plan."


# ---------------------------------------------------------------- what is eating my RAM (P-FR-12)
def memory_by_app(limit=5):
    """Biggest RAM users, all processes of one program added together: [(name, MB, processes)]."""
    import psutil
    total, count = collections.Counter(), collections.Counter()
    for p in psutil.process_iter(["name", "memory_info"]):
        info = p.info
        if info["memory_info"] is None or not info["name"] or info["name"] in ("System Idle Process", "Memory Compression", "MemCompression"):
            continue
        name = re.sub(r"\.exe$", "", info["name"], flags=re.I)
        total[name] += info["memory_info"].rss
        count[name] += 1
    return [(n, round(b / 1024 ** 2), count[n]) for n, b in total.most_common(limit)]


# ---------------------------------------------------------------- encrypted exports (P-FR-20)
MAGIC = b"CHAOS1"
ROUNDS = 600_000


def _fernet(passphrase, salt):
    from cryptography.fernet import Fernet  # AES-128-CBC + HMAC-SHA256
    key = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, ROUNDS)
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt_text(text, passphrase):
    salt = secrets.token_bytes(16)
    return MAGIC + salt + _fernet(passphrase, salt).encrypt(text.encode("utf-8"))


def decrypt_text(blob, passphrase):
    """Raises ValueError if the passphrase is wrong or the file was changed."""
    from cryptography.fernet import InvalidToken
    if not blob.startswith(MAGIC):
        raise ValueError("This isn't an encrypted CHAOS export.")
    salt = blob[len(MAGIC):len(MAGIC) + 16]
    try:
        return _fernet(passphrase, salt).decrypt(blob[len(MAGIC) + 16:]).decode("utf-8")
    except InvalidToken:
        raise ValueError("Wrong passphrase, or the file was changed.") from None


def transcript(messages, fmt, stamp):
    if fmt == "json":
        return json.dumps({"exported": stamp, "messages": messages}, ensure_ascii=False, indent=2)
    lines = ["# CHAOS Conversation Export", "", f"Exported: {stamp}", "", "---", ""]
    for m in messages:
        if m["role"] != "system":
            lines += [f"{'**You**' if m['role'] == 'user' else '**CHAOS**'} ({m['timestamp'].replace('T', ' ')}): {m['content']}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- file analysis (UC-07, /api/analyze_file)
MAX_FILE_BYTES = 10 * 1024 * 1024
IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff"}


def file_text(name, data, ocr):
    """Readable text of an uploaded file. 'ocr' reads an image file. Raises ValueError if unreadable."""
    ext = os.path.splitext(name.lower())[1]
    if ext in IMAGE_TYPES:
        return ocr(data, ext)
    if ext == ".docx":
        import io
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if z.getinfo("word/document.xml").file_size > 40 * 1024 * 1024:
                    raise ValueError("That Word file is too large to read.")
                xml = z.read("word/document.xml").decode("utf-8", "replace")
        except (zipfile.BadZipFile, KeyError):
            raise ValueError("That Word file can't be read.") from None
        import html
        xml = re.sub(r"</w:p>|<w:br/?>", "\n", xml)
        return html.unescape(re.sub(r"<[^>]+>", "", xml)).strip()
    if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ValueError("I can read images, Word files and text or code files, not this type.")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace").strip()
    return data.decode("utf-8-sig", "replace").strip()
