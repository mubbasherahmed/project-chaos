# C.H.A.O.S. — Command Handling AI Operations Software

A privacy-first, offline-first voice assistant for Windows 10/11. CHAOS listens to spoken commands, controls the operating system, answers questions with a local AI model, reads the screen on demand ("True Sight"), and keeps its memory in a local database. Nothing is sent over the internet unless you allow it.

BSCS Final Year Project 2026, SCIT Lahore Campus.
Team: Muhammad Afzaal Akhtar, Muhammad Abdul Rehman Khan, Mubbasher Ahmed. Supervisor: Dr. Umar.

## What runs where

| Part | Technology | Runs on |
| --- | --- | --- |
| Speech-to-text | faster-whisper (`base` model, ~145 MB) | This PC (CPU) |
| Voice output | Windows SAPI voices | This PC |
| AI answers | Ollama with Llama 3.2 3B (1B when less than 1.5 GB of memory is free) | This PC (localhost:11434) |
| True Sight | Windows built-in OCR + the local model | This PC |
| Memory | SQLite (`chaos_vault.db`) | This PC |

Internet access is **off by default**. When a request needs the web (search, weather, news, Wikipedia, YouTube), CHAOS asks first: stay offline, allow once, or switch internet access on. The optional neural voices use Microsoft's online service, so they work only when both switches are on; otherwise, or if the service fails, the offline Windows voice speaks.

## Safety

- **Exact commands run in code, not in the AI.** The PIN, locking, red-lines, the Pomodoro timer, tasks and power actions never go to the language model.
- **Risky actions wait for a yes.** Shutdown, restart, emptying the Recycle Bin, clearing temporary files and deleting files ask first and cancel after 30 seconds.
- **The AI can't claim actions.** If a model's answer says it did something it can't do, CHAOS replaces it with "I can't do that".
- **Encrypted exports.** History can be exported as Markdown, JSON or a passphrase-protected `.chaos` file (Fernet: AES-128-CBC with HMAC-SHA256; the key comes from PBKDF2 with 600,000 rounds). The live database itself is not encrypted.

## Measured on the development PC

- CHAOS process RAM: about 245 MB with the web interface (limit 1 GB; Ollama runs separately)
- Basic voice command: about 1.1 s from end of speech to reply (target 2 s)
- True Sight: 4.5 to 4.8 s per scan with Llama 3.2 3B (target 5 s)

## Setup (needs internet once)

1. Install Python 3.11, then:
   ```powershell
   py -3.11 -m pip install -r requirements.txt
   ```
2. Install [Ollama](https://ollama.com) and pull the model:
   ```powershell
   ollama pull llama3.2
   ```
3. Cache the speech model and test your microphone:
   ```powershell
   py -3.11 test_mic.py --download
   ```

After this, CHAOS works with the network disabled.

## Run

**Desktop app:**

```powershell
py -3.11 chaos_app.py
```

This opens the interface designed in Deliverable 4 (Section 6, Screens 1 to 11) in its own window: boot splash, local PIN lock, landing hub, chat with True Sight, Command Hub, overlay modes, tasks, reminders, and Settings (voice persona, privacy red-lines, system scan). It also has Desktop View (live RAM and response-time targets), Search, Brain (remembered facts), Timeline, Calendar, Compare, Local Analysis, Library and Notes. On first run, Settings > Benchmark checks the hardware, starts Ollama if it is installed and offers a one-click download of Llama 3.2.

How it works: `chaos_app.py` runs a FastAPI server on `127.0.0.1` only, and shows `web/` in a Microsoft Edge app window (Edge ships with Windows 10/11). Every API call needs a random per-launch token and must come from the app's own origin, so other programs and websites can't drive CHAOS through the browser. While the PIN lock is on, the microphone is off and the server refuses everything except unlocking. Closing the window shuts CHAOS down.

For development, `$env:CHAOS_NO_WINDOW=1; py -3.11 chaos_app.py` prints the address to open in any browser instead of opening a window.

**Console version:**

```powershell
.\RUN_CHAOS.bat
```

See `CHAOS_MANUAL.txt` for every voice command.

## Hand gestures (optional)

Move the mouse with your hand in front of the webcam: point to move, pinch to click or drag, two fingers to scroll, and give your own actions to other poses in Settings > Gestures. The picture is processed in memory and never saved. It runs as a separate program with its own packages:

```powershell
py -3.11 -m venv .gesture-venv
.gesture-venv\Scripts\python -m pip install mediapipe==1.5.0 opencv-contrib-python==5.1.0.95
```

Then save Google's [hand landmarker model](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task) as `models\hand_landmarker.task`. Check the setup, without using the camera, with `.gesture-venv\Scripts\python gesture_control.py --selftest`.

## Tests

```powershell
py -3.11 -m pytest tests -q
```

The tests use a temporary data folder and stand-ins for every power, mouse and network action.

## Build CHAOS.exe

```powershell
py -3.11 -m pip install pyinstaller
py -3.11 -m PyInstaller CHAOS.spec --noconfirm
```

The result is `dist\CHAOS\CHAOS.exe`. Python is bundled, and so is the Whisper speech model, so the target PC needs only Windows 10/11 and [Ollama](https://ollama.com). Copy the whole `dist\CHAOS` folder, or build a setup program that contains it and the gesture helper:

```powershell
$env:PYTHONPATH=".gesture-venv\Lib\site-packages"; py -3.11 -m PyInstaller gestures.spec --noconfirm --distpath build\gestures-dist --workpath build\gestures; $env:PYTHONPATH=""
py -3.11 build_setup.py
```

`dist\C.H.A.O.S_setupfile.exe` checks the hardware, picks the 1B or 3B model, and installs for the current user without administrator rights. In the packaged app, user data is stored in `%LOCALAPPDATA%\CHAOS`.

## Files

| File | Purpose |
| --- | --- |
| `CHAOS.py` | The assistant engine (voice, OS control, AI, True Sight, database) |
| `chaos_app.py` | Desktop app: local FastAPI server, engine threads and the app window |
| `chaos_vault.py` | The database: 7 tables, and the import from older versions |
| `chaos_commands.py` | Exact commands, the 30-second confirmation and the honesty check |
| `chaos_tools.py` | Brightness, power plan, memory use, encryption and file reading |
| `gesture_control.py`, `gesture_actions.py` | Optional hand gestures (own process) |
| `installer.py`, `build_setup.py`, `gestures.spec` | Setup program and gesture helper builds |
| `tests/` | Automated tests |
| `web/` | The interface (HTML, CSS, JavaScript, logo), no external downloads |
| `CHAOS.spec` | PyInstaller build spec for CHAOS.exe |
| `launcher.py`, `CHAOS_Launcher.spec` | System-tray launcher and its PyInstaller build spec |
| `true_sight_ocr.ps1` | Windows OCR helper used by True Sight |
| `test_mic.py` | Microphone and speech-model check |
| `list_voices.py` | Lists the installed Windows voices |
| `CHAOS_MANUAL.txt` | User manual |

Runtime data (`chaos_vault.db`, `workspace/`) is created locally and is excluded from the repository.
