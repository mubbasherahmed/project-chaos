"""Setup program for C.H.A.O.S. (C.H.A.O.S_setupfile.exe). Built by build_setup.py, which adds the app as a zip at the end of the exe.

It checks the PC, picks the AI model, copies the app to the user's own program folder (no administrator rights),
adds shortcuts and an uninstall entry. Conversations and settings live in %LOCALAPPDATA%\\CHAOS and are never touched.

Command line:  --binary-selftest            check the packed files, exit code 0 when they are intact
               --silent [--dir FOLDER] [--no-shortcuts]
               --uninstall [--silent]"""
import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import zipfile

NAME = "C.H.A.O.S."
VERSION = "2.1"
LOCAL = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
DEFAULT_DIR = os.path.join(LOCAL, "Programs", "CHAOS")
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\CHAOS"
MANIFEST = "installed_files.json"
NO_WINDOW = 0x08000000


# ------------------------------------------------------------------ hardware
def ram_gb():
    class Status(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in "abcdefg"]
    s = Status()
    s.size = ctypes.sizeof(s)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return s.a / 1024 ** 3


def gpu():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW).stdout.strip().splitlines()[0]
        name, mb = out.rsplit(",", 1)
        return f"{name.strip()}, {int(mb) / 1024:.1f} GB"
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return "No NVIDIA GPU found (the AI runs on the processor)"


def ollama():
    path = shutil.which("ollama") or os.path.join(LOCAL, "Programs", "Ollama", "ollama.exe")
    return path if os.path.isfile(path) else None


def scan(folder):
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    return {"cores": os.cpu_count(), "ram": ram_gb(), "gpu": gpu(), "free": shutil.disk_usage(folder).free / 1024 ** 3, "ollama": ollama()}


def pick_model(ram):
    return ("llama3.2:1b", "1.3 GB") if ram < 7.5 else ("llama3.2", "2.0 GB")


# ------------------------------------------------------------------ install and remove
def payload():
    return zipfile.ZipFile(sys.executable)


def in_use(folder):
    exe = os.path.join(folder, "CHAOS.exe")
    if not os.path.exists(exe):
        return False
    try:
        with open(exe, "r+b"):
            return False
    except OSError:
        return True


def remove_files(folder):
    """Delete only the files that Setup installed, then the folders that are empty."""
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
            names = json.load(f)
    except (OSError, ValueError):
        return False
    root = os.path.realpath(folder)
    parents = set()
    for name in names + [MANIFEST]:
        path = os.path.realpath(os.path.join(root, name))
        if not path.startswith(root + os.sep):
            continue
        try:
            os.remove(path)
        except OSError:
            pass
        while len(path := os.path.dirname(path)) > len(root):
            parents.add(path)
    for path in sorted(parents, key=len, reverse=True):
        try:
            os.rmdir(path)
        except OSError:
            pass
    return True


def install(folder, shortcuts=True, progress=lambda part: None):
    folder = os.path.abspath(folder)
    if in_use(folder):
        raise RuntimeError("C.H.A.O.S. is running. Close it, then try again.")
    if os.path.isdir(folder) and os.listdir(folder) and not os.path.exists(os.path.join(folder, MANIFEST)):
        raise RuntimeError("That folder has other files in it. Choose an empty or new folder.")
    with payload() as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        total = sum(i.file_size for i in infos)
        parent = folder
        while not os.path.isdir(parent):
            parent = os.path.dirname(parent)
        if shutil.disk_usage(parent).free < total + 200 * 1024 ** 2:
            raise RuntimeError(f"Not enough disk space. {total / 1024 ** 3:.1f} GB is needed.")
        remove_files(folder)  # an earlier version
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, MANIFEST), "w", encoding="utf-8") as f:
            json.dump([i.filename for i in infos], f)
        done = 0
        for i in infos:
            z.extract(i, folder)
            done += i.file_size
            progress(done / total)
    if shortcuts:
        add_shortcuts(folder, total)


def shortcut_paths():
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
        return [os.path.join(os.path.expandvars(winreg.QueryValueEx(k, n)[0]), "CHAOS.lnk") for n in ("Desktop", "Programs")]


def add_shortcuts(folder, size):
    import winreg
    exe = os.path.join(folder, "CHAOS.exe")
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:CH_LNK);$s.TargetPath=$env:CH_EXE;"
              "$s.WorkingDirectory=$env:CH_DIR;$s.Description='Offline AI assistant';$s.Save()")
    for link in shortcut_paths():
        subprocess.run(["powershell", "-NoProfile", "-Command", script], creationflags=NO_WINDOW, timeout=30,
                       env={**os.environ, "CH_LNK": link, "CH_EXE": exe, "CH_DIR": folder})
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
        for name, value in (("DisplayName", "C.H.A.O.S."), ("DisplayVersion", VERSION), ("DisplayIcon", exe), ("InstallLocation", folder),
                            ("Publisher", "C.H.A.O.S. FYP team"), ("UninstallString", f'"{os.path.join(folder, "uninstall.exe")}" --uninstall')):
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, size // 1024)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)


def uninstall(folder):
    import winreg
    if in_use(folder):
        raise RuntimeError("C.H.A.O.S. is running. Close it, then try again.")
    if not remove_files(folder):
        raise RuntimeError("This is not an installed copy of C.H.A.O.S.")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as k:
            ours = os.path.normcase(winreg.QueryValueEx(k, "InstallLocation")[0]) == os.path.normcase(folder)
        if ours:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
            for link in shortcut_paths():
                if os.path.exists(link):
                    os.remove(link)
    except OSError:
        pass
    # This program can't delete itself while it runs: a hidden shell does it a moment later, and the folder if it is empty
    subprocess.Popen('ping -n 4 127.0.0.1 >nul & del "%CH_SELF%" & rmdir "%CH_DIR%"', shell=True, cwd=os.environ.get("SystemRoot"),
                     creationflags=NO_WINDOW, env={**os.environ, "CH_SELF": sys.executable, "CH_DIR": folder})


# ------------------------------------------------------------------ window
def window():
    import tkinter as tk
    from tkinter import filedialog, ttk
    import webbrowser
    bg, fg, dim, accent = "#0f0f10", "#f2f2f2", "#a0a0a8", "#8b5cf6"
    root = tk.Tk()
    root.title("C.H.A.O.S. Setup")
    root.configure(bg=bg, padx=28, pady=22)
    root.resizable(False, False)
    try:
        root.iconbitmap(os.path.join(sys._MEIPASS, "chaos_new.ico"))
    except (AttributeError, tk.TclError):
        pass

    def label(text="", color=fg, size=10, weight="normal", **k):
        w = tk.Label(root, text=text, bg=bg, fg=color, font=("Segoe UI", size, weight), justify="left", anchor="w", wraplength=500, **k)
        w.pack(fill="x", pady=2)
        return w

    def button(parent, text, command, primary=False):
        return tk.Button(parent, text=text, command=command, bg=accent if primary else "#242428", fg="white", activebackground="#7c4df0", activeforeground="white",
                         disabledforeground="#777", relief="flat", padx=16, pady=6, font=("Segoe UI", 10), cursor="hand2")
    label("C.H.A.O.S.", size=22, weight="bold")
    label("Command Handling AI Operations Software", dim)
    s = scan(DEFAULT_DIR)
    model, size = pick_model(s["ram"])
    label(f"\nYour PC\nProcessor: {s['cores']} threads\nMemory: {s['ram']:.1f} GB\nGraphics: {s['gpu']}\nFree disk space: {s['free']:.0f} GB")
    label(f"AI model for this PC: {model} ({size})", accent, weight="bold")
    pull = tk.BooleanVar(value=False)
    if s["ollama"]:
        tk.Checkbutton(root, text=f"Download {model} now if it is missing (needs internet, {size})", variable=pull, bg=bg, fg=fg, selectcolor="#242428",
                       activebackground=bg, activeforeground=fg, font=("Segoe UI", 10), anchor="w").pack(fill="x")
    else:
        label("Ollama is not installed. C.H.A.O.S. needs it for AI answers; commands work without it.", "#fbbf24")
        row = tk.Frame(root, bg=bg)
        row.pack(fill="x", pady=4)
        button(row, "Open ollama.com", lambda: webbrowser.open("https://ollama.com/download")).pack(side="left")
    label("\nInstall to")
    row = tk.Frame(root, bg=bg)
    row.pack(fill="x")
    folder = tk.StringVar(value=DEFAULT_DIR)
    tk.Entry(row, textvariable=folder, width=52, bg="#1b1b1e", fg=fg, insertbackground=fg, relief="flat", font=("Segoe UI", 10)).pack(side="left", ipady=6, padx=(0, 8))

    def browse():
        d = filedialog.askdirectory()
        if d:
            folder.set(os.path.join(os.path.normpath(d), "CHAOS"))
    button(row, "Browse", browse).pack(side="left")
    bar = ttk.Progressbar(root, length=500, maximum=1.0)
    bar.pack(fill="x", pady=(18, 4))
    status = label("Conversations and settings from earlier versions are kept.", dim)
    row = tk.Frame(root, bg=bg)
    row.pack(fill="x", pady=(12, 0))
    ui = lambda fn: root.after(0, fn)  # noqa: E731

    def work():
        target = folder.get().strip()
        last = [0.0]

        def progress(part):
            if part - last[0] > .01 or part >= 1:
                last[0] = part
                ui(lambda: bar.configure(value=part))
        try:
            install(target, True, progress)
            note = "Installed."
            if pull.get():
                ui(lambda: status.configure(text=f"Downloading {model} with Ollama. This can take several minutes."))
                ok = subprocess.run([s["ollama"], "pull", model], capture_output=True, creationflags=NO_WINDOW).returncode == 0
                note = "Installed, with the AI model." if ok else f"Installed. The model download failed: run 'ollama pull {model}' later."
        except (OSError, RuntimeError, zipfile.BadZipFile, subprocess.SubprocessError) as e:
            message = str(e)
            ui(lambda: (status.configure(text=message, fg="#f87171"), go.configure(state="normal")))
            return

        def finished():
            status.configure(text=note, fg="#4ade80")
            go.configure(text="Start C.H.A.O.S.", state="normal", command=lambda: (os.startfile(os.path.join(target, "CHAOS.exe")), root.destroy()))
        ui(finished)

    def start():
        go.configure(state="disabled")
        status.configure(text="Copying files...", fg=dim)
        threading.Thread(target=work, daemon=True).start()
    go = button(row, "Install", start, True)
    go.pack(side="right")
    button(row, "Close", root.destroy).pack(side="right", padx=8)
    return root


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--binary-selftest", action="store_true")
    p.add_argument("--window-selftest", action="store_true")
    p.add_argument("--silent", action="store_true")
    p.add_argument("--no-shortcuts", action="store_true")
    p.add_argument("--uninstall", action="store_true")
    p.add_argument("--dir", default=DEFAULT_DIR)
    a = p.parse_args()
    if a.binary_selftest:
        with payload() as z:
            names = set(z.namelist())
            return 0 if z.testzip() is None and {"CHAOS.exe", "uninstall.exe", "gestures/gestures.exe"} <= names else 1
    if a.uninstall:
        folder = os.path.dirname(os.path.abspath(sys.executable))
        ask = lambda text, kind: ctypes.windll.user32.MessageBoxW(None, text, "C.H.A.O.S. Setup", kind)  # noqa: E731
        if not a.silent and ask("Remove C.H.A.O.S. from this PC?\n\nYour conversations and settings stay in\n" + os.path.join(LOCAL, "CHAOS"), 0x24) != 6:
            return 0
        try:
            uninstall(folder)
        except RuntimeError as e:
            if not a.silent:
                ask(str(e), 0x10)
            return 1
        return 0
    if a.silent:
        try:
            install(a.dir, not a.no_shortcuts)
        except (OSError, RuntimeError, zipfile.BadZipFile):
            return 1
        return 0
    root = window()
    if a.window_selftest:  # draw the window once, then close
        root.after(1500, root.destroy)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
