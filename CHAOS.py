import pyttsx3
import speech_recognition as sr
import datetime
import webbrowser
import requests
import json
import sys
import threading
import time
import os
import tempfile
import pygame
import pyautogui
import pygetwindow as gw
import base64
import re
import subprocess
import ctypes
from io import BytesIO

# Windows consoles default to a legacy codepage (e.g. cp1252) that can't encode
# the emoji used in this file's output; force UTF-8 so printing doesn't crash.
if sys.platform == "win32":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")

# Helper for Antigravity (Temporary separate file import or I will paste content)
# For now, I will paste the content directly into CHAOS.py to keep it single-file as requested.

# Volume control imports (Windows)
try:
    from ctypes import cast, POINTER
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    VOLUME_CONTROL_AVAILABLE = True
except ImportError:
    VOLUME_CONTROL_AVAILABLE = False
    print("[Warning: Volume control not available - install pycaw]")

#copy paste this line in the termial to make jarvis run
# & "$env:LOCALAPPDATA\Microsoft\WindowsApps\python3.11.exe" "c:\Users\User\OneDrive\Documents\STUDY\Jarvis\JARVIS.py" 
# Ollama API settings
ollama_api_url = "http://localhost:11434/api/chat"
ollama_model = "llama3.2" # Switched to faster, reliable model
ollama_vision_model = "llava"  # Vision model for screen analysis

# ==================== LOCAL-ONLY SETTINGS ====================
# NFR-03: CHAOS never sends user data over the internet unless the user allows it.
#   - Speech-to-text: faster-whisper, running on this PC
#   - Text-to-speech: Windows SAPI voices installed on this PC
#   - LLM / vision:   Ollama on localhost
# Internet access is off by default (SRS-FR-26). Features that only work online (weather, news,
# Wikipedia, web search, WhatsApp Web, speed test, public IP) ask first, each time:
# allow once, switch internet access on, or stay offline.
OFFLINE_MODE = True   # follows the 'internet_access' setting; load_preferences() sets it
OFFLINE_BLOCK_MESSAGE = "That needs the internet. I stayed offline and sent nothing."

# Local speech recognition (faster-whisper). Multilingual models, sizes on disk:
#   "tiny" ~75 MB (fastest), "base" ~145 MB (default), "small" ~485 MB (more accurate)
# Models are loaded from the local Hugging Face cache only; nothing is fetched at runtime.
WHISPER_MODEL_SIZE = "base"
WHISPER_DEVICE = "cpu"          # CPU keeps GPU VRAM free for the Ollama model; "cuda" also works
WHISPER_COMPUTE_TYPE = "int8"   # use "float16" with WHISPER_DEVICE = "cuda"
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

# The desktop app sets this to a function that shows the permission window and waits for the
# answer: 'once', 'enable' or 'offline'. Without it (console version) the answer is always no.
internet_prompt = None

def online_allowed(feature):
    """True if an internet-only feature may run now. Asks the user while internet access is off."""
    if not OFFLINE_MODE:
        return True
    answer = internet_prompt(feature) if internet_prompt else 'offline'
    if answer == 'enable':
        set_internet(True)
    print(f"[Internet] {feature}: {'allowed once' if answer == 'once' else 'access switched on' if answer == 'enable' else 'refused, nothing was sent'}")
    return answer in ('once', 'enable')

def set_internet(on):
    global OFFLINE_MODE
    OFFLINE_MODE = not on
    setting_set("internet_access", bool(on))
    ui("internet", bool(on))
    print(f"[Internet] Access is {'on' if on else 'off'}")

# The desktop app also sets this: it shows windows, locks the session and refreshes the screens.
ui_hook = None

def ui(kind, data=None):
    """Tell the desktop app something. Returns its answer, or None in the console version."""
    if ui_hook:
        try:
            return ui_hook(kind, data)
        except Exception as e:
            print(f"[UI error: {e}]")
    return None

def open_website(url, feature):
    """Open a website in the browser, unless offline mode blocks it. Returns True if opened."""
    if not online_allowed(feature):
        return False
    webbrowser.open(url)
    return True

# ==================== LOCAL DATABASE (FR-04, NFR-05) ====================
# chaos_vault.py keeps everything CHAOS remembers in one SQLite file, chaos_vault.db (7 tables,
# SRS Section 6). Every write is committed immediately with synchronous=FULL.
import shutil
import chaos_commands
import chaos_tools
from chaos_vault import Vault

# RES_DIR: files shipped with CHAOS (OCR script, bundled Whisper model).
# APP_DIR: where the user's data lives. Next to CHAOS.py when run as a script;
# %LOCALAPPDATA%\CHAOS when run as the packaged CHAOS.exe (its own folder is read-only/temporary).
if getattr(sys, 'frozen', False):
    RES_DIR = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    APP_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'CHAOS')
else:
    RES_DIR = os.path.dirname(os.path.abspath(__file__))
    APP_DIR = RES_DIR
APP_DIR = os.environ.get('CHAOS_DATA_DIR') or APP_DIR  # testing: keep a separate data folder
os.makedirs(APP_DIR, exist_ok=True)
DB_PATH = os.path.join(APP_DIR, "chaos_vault.db")
_vault = None
_vault_lock = threading.Lock()
raw_query = ""  # the current command with the user's own capital letters

def vault():
    """The database, opened (and on first use created and filled from older versions) when needed."""
    global _vault
    if _vault is None:
        with _vault_lock:
            if _vault is None:
                _vault = Vault(APP_DIR)
    return _vault

def get_db():
    return vault().conn

def workspace():
    """The only folder CHAOS may create, read, rename or delete files in."""
    path = os.path.join(APP_DIR, "workspace")
    os.makedirs(path, exist_ok=True)
    return path

def setting_get(key, default=None):
    return vault().get(key, default)

def setting_set(key, value):
    vault().set(key, value)

def log_conversation(role, content, language=None, latency=None):
    """Save one line of the conversation (called for every user command and every reply)."""
    if not content:
        return
    try:
        vault().add_message(role, content, language, None if latency is None else round(latency * 1000))
    except Exception as e:
        print(f"[Database error saving conversation: {e}]")

def record_metric(name, value):
    try:
        vault().add_metric(name, value)
    except Exception as e:
        print(f"[Database error saving metric: {e}]")

def clear_conversations():
    vault().clear_history()
    conversation_context.clear()
    print("[Privacy] Conversation history erased")

# Initialize pygame mixer for audio playback
pygame.mixer.init()

# Initialize pyttsx3 as backup
engine = pyttsx3.init('sapi5')
voices = engine.getProperty('voices')
engine.setProperty('voice', voices[0].id)
engine.setProperty('rate', 175)

# Voice personas (FR-06). Each persona names a voice *style*. Speech is rendered offline
# with the Windows SAPI voices installed on this PC: resolve_local_voice() turns the style
# into a male/female SAPI voice plus a speaking rate.
VOICE_MAP = {
    # ===== BUTLER / JARVIS STYLE =====
    'butler': "en-GB-RyanNeural",       # British male - formal, butler-like, very polished
    'jarvis': "en-US-GuyNeural",        # Classic JARVIS AI assistant voice
    'alfred': "en-GB-RyanNeural",       # Batman's butler style
    'friday': "en-US-JennyNeural",      # Like Iron Man's FRIDAY AI (female)
    
    # ===== MOST NATURAL MALE VOICES =====
    'american': "en-US-GuyNeural",      # Standard American male
    'american male': "en-US-ChristopherNeural",  # Very natural American male
    'davis': "en-US-DavisNeural",       # Casual, friendly American male
    'tony': "en-US-TonyNeural",         # Conversational American male
    'jason': "en-US-JasonNeural",       # Clear, professional American male
    'british male': "en-GB-RyanNeural", # Refined British male (butler voice)
    'australian male': "en-AU-WilliamNeural",  # Australian male
    'irish': "en-IE-ConnorNeural",      # Irish male accent
    
    # ===== MOST NATURAL FEMALE VOICES =====
    'female': "en-US-JennyNeural",      # Most natural American female
    'american female': "en-US-AriaNeural",  # Expressive American female
    'emma': "en-US-EmmaNeural",         # Warm, friendly female
    'sara': "en-US-SaraNeural",         # Professional female
    'british female': "en-GB-SoniaNeural",  # British female
    'british': "en-GB-SoniaNeural",     # British female
    'australian female': "en-AU-NatashaNeural",  # Australian female
    
    # ===== NARRATOR / STORYTELLER VOICES =====
    'narrator': "en-US-DavisNeural",    # Great for storytelling
    'storyteller': "en-GB-RyanNeural",  # British narration style
    'newsreader': "en-US-ChristopherNeural",  # News anchor style
    'documentary': "en-GB-RyanNeural",  # Documentary narrator
    
    # ===== REGIONAL ACCENTS =====
    'uk': "en-GB-RyanNeural",
    'australian': "en-AU-WilliamNeural",
    'indian': "en-IN-PrabhatNeural",    # Indian English male
    'indian female': "en-IN-NeerjaNeural",  # Indian English female
    'south african': "en-ZA-LeahNeural",  # South African English
    'canadian': "en-CA-LiamNeural",     # Canadian English
    'irish female': "en-IE-EmilyNeural",  # Irish female
    
    # ===== NON-ENGLISH LANGUAGES =====
    'french': "fr-FR-HenriNeural",      # French male (more natural)
    'french female': "fr-FR-DeniseNeural",
    'german': "de-DE-ConradNeural",     # German male
    'spanish': "es-ES-AlvaroNeural",    # Spanish male
    'italian': "it-IT-DiegoNeural",     # Italian male
    'japanese': "ja-JP-KeitaNeural",    # Japanese male
    'korean': "ko-KR-InJoonNeural",     # Korean male
    'chinese': "zh-CN-YunxiNeural",     # Chinese male
    'arabic': "ar-SA-HamedNeural",      # Arabic male
    
    # ===== URDU / HINDI =====
    'urdu': "ur-PK-AsadNeural",
    'urdu male': "ur-PK-AsadNeural",
    'urdu female': "ur-PK-UzmaNeural",
    'pakistani': "ur-PK-AsadNeural",
    'hindi': "hi-IN-MadhurNeural",      # Hindi male
    'hindi female': "hi-IN-SwaraNeural",
    
    # ===== PERSONALITY PRESETS =====
    'professional': "en-US-ChristopherNeural",
    'casual': "en-US-DavisNeural",
    'friendly': "en-US-JennyNeural",
    'formal': "en-GB-RyanNeural",       # Butler voice
    'warm': "en-US-EmmaNeural",
    'calm': "en-GB-RyanNeural",
    'energetic': "en-US-TonyNeural",
    
    # ===== FUN PERSONALITY PRESETS =====
    'wise': "en-GB-RyanNeural",         # Wise mentor figure
    'mentor': "en-GB-RyanNeural",       # Guiding mentor
    'villain': "en-US-GuyNeural",       # Deep, menacing
    'hero': "en-US-ChristopherNeural",  # Heroic, confident
    'mysterious': "en-GB-RyanNeural",   # Enigmatic
    'sarcastic': "en-US-TonyNeural",    # Witty and dry
    'dramatic': "en-US-DavisNeural",    # Over-the-top
    'chill': "en-US-DavisNeural",       # Super relaxed
    'excited': "en-US-TonyNeural",      # High energy
    'royal': "en-GB-RyanNeural",        # Regal, aristocratic
    'knight': "en-GB-RyanNeural",       # Noble knight
    'wizard': "en-GB-RyanNeural",       # Mystical sage
    'tech': "en-US-GuyNeural",          # Tech/sci-fi AI
    'robot': "en-US-GuyNeural",         # Robotic AI
    'computer': "en-US-GuyNeural",      # Classic computer
    'spy': "en-GB-RyanNeural",          # Secret agent handler
    'commander': "en-US-ChristopherNeural",  # Military commander
    'captain': "en-US-ChristopherNeural",    # Ship captain
    'professor': "en-GB-RyanNeural",    # Academic professor
    'doctor': "en-US-ChristopherNeural", # Medical professional
    'therapist': "en-US-JennyNeural",   # Calm, understanding
    'coach': "en-US-TonyNeural",        # Motivational coach
    'pirate': "en-AU-WilliamNeural",    # Arrr matey!
    'cowboy': "en-US-DavisNeural",      # Western drawl
    'gentleman': "en-GB-RyanNeural",    # Refined gentleman
    'lady': "en-GB-SoniaNeural",        # Elegant lady
    'queen': "en-GB-SoniaNeural",       # Royal female
    'king': "en-GB-RyanNeural",         # Royal male
    'soldier': "en-US-ChristopherNeural", # Military
    'navigator': "en-GB-RyanNeural",    # Ship navigator
    'oracle': "en-GB-RyanNeural",       # All-knowing
    'sage': "en-GB-RyanNeural",         # Wise elder
    'scholar': "en-GB-RyanNeural",      # Learned academic
    'poet': "en-GB-RyanNeural",         # Artistic, flowing
    'bard': "en-IE-ConnorNeural",       # Irish storyteller
    'guardian': "en-GB-RyanNeural",     # Protective figure
    'sensei': "en-GB-RyanNeural",       # Martial arts master
    'hacker': "en-US-GuyNeural",        # Cyberpunk hacker
    'gamer': "en-US-TonyNeural",        # Gaming buddy
    'streamer': "en-US-DavisNeural",    # Content creator
    'dj': "en-US-TonyNeural",           # Radio DJ energy
    
    # ===== CUTE / ANIME / EGIRL STYLE =====
    'egirl': "en-US-AriaNeural",        # Cute, expressive egirl uwu~
    'eboy': "en-US-TonyNeural",         # Chill eboy energy
    'anime': "en-US-AriaNeural",        # Anime girl style
    'kawaii': "en-US-AriaNeural",       # Super cute Japanese style
    'uwu': "en-US-AriaNeural",          # uwu energy
    'cute': "en-US-AriaNeural",         # Cutesy voice
    'bubbly': "en-US-JennyNeural",      # Bubbly, happy
    'sweet': "en-US-EmmaNeural",        # Sweet and soft
    'soft': "en-US-EmmaNeural",         # Soft spoken
    'girly': "en-US-AriaNeural",        # Girly voice
    'sassy': "en-US-AriaNeural",        # Sassy attitude
    'tsundere': "en-US-AriaNeural",     # It's not like I wanted to help you or anything!
    'yandere': "en-US-AriaNeural",      # Obsessively sweet
    'waifu': "en-US-AriaNeural",        # Waifu material
    'gamer girl': "en-US-AriaNeural",   # Gamer girl
    'vtuber': "en-US-AriaNeural",       # VTuber style
    
    # ===== LEGACY / ALIASES =====
    'english': "en-US-GuyNeural",
    'us': "en-US-GuyNeural",
    'male': "en-US-GuyNeural",
    'default': "en-GB-RyanNeural",      # Butler is now default
}

# Default Active Voice - Butler for that refined AI assistant feel
current_voice = VOICE_MAP['butler']

# Global flags for interruption handling
is_speaking = False
interrupt_flag = False
interrupted_text = None

# Voice mode flag (True = speak responses, False = text only)
voice_mode = True

# Awake state (True = listening to all commands, False = Waiting for wake word)
is_awake = True

# Current detected language from user speech
current_language = 'en'  # 'en' for English, 'ur' for Urdu

# Urdu mode flag - when True, accepts Roman Urdu input and speaks Urdu
urdu_mode = False

# Type input mode - when True, accepts typed commands instead of voice
type_input_mode = True  # Default to type mode

# Antigravity self-update state
pending_antigravity_request = None  # Stores the feature request waiting for confirmation
awaiting_confirmation = False  # True when waiting for user to confirm
last_antigravity_prompt = None  # Last prompt sent to Antigravity

# Context tracking for pronoun resolution ("it", "that", etc.)
last_context = None  # Stores the last meaningful context (screenshot path, file name, etc.)

# Ollama AI toggle - when False, CHAOS won't consult AI brain
ollama_enabled = True

# Conversation context for follow-up questions (remembers last few exchanges)
conversation_context = []  # List of {"role": "user"/"assistant", "content": "..."}
MAX_CONTEXT_MESSAGES = 10  # Remember last 10 messages for context

# Performance optimization: cached recognizer and energy threshold
cached_energy_threshold = None  # Calibrated at startup, reused throughout session

# NFR-01: when the current command started (end of speech / Enter pressed), for response timing
command_started_at = None

# ==================== SCREEN WATCHER (Proactive Mode) ====================
# When enabled, CHAOS monitors your screen and gives proactive feedback
screen_watcher_enabled = False  # Toggle with "enable screen watcher" / "disable screen watcher"
screen_watcher_thread = None  # Background thread for screen monitoring
last_screen_hash = None  # To detect when screen actually changes
last_screen_context = ""  # What CHAOS understood from the last scan
screen_watcher_interval = 10  # Seconds between scans (adjustable)
last_proactive_alert_time = 0  # Prevent spam - minimum gap between alerts
proactive_alert_cooldown = 30  # Minimum seconds between proactive alerts


# ==================== LOCAL TEXT-TO-SPEECH (Windows SAPI, offline) ====================
FEMALE_VOICE_STYLES = ('Jenny', 'Aria', 'Emma', 'Sara', 'Sonia', 'Natasha', 'Neerja',
                       'Leah', 'Emily', 'Denise', 'Uzma', 'Swara')
# SAPI rate runs from -10 (slow) to 10 (fast); 0 is normal
VOICE_STYLE_RATES = {'Tony': 2, 'Aria': 1, 'Ryan': -1, 'Emma': -1, 'Sonia': -1}

def resolve_local_voice(voice_style):
    """Map a persona's voice style to (gender, SAPI rate) for the installed offline voices."""
    gender = 'Female' if any(name in voice_style for name in FEMALE_VOICE_STYLES) else 'Male'
    rate = next((r for name, r in VOICE_STYLE_RATES.items() if name in voice_style), 0)
    return gender, rate

def pick_sapi_voice(sapi_voice, gender):
    """Pick an installed SAPI voice of the given gender, preferring English voices."""
    fallback = None
    for token in sapi_voice.GetVoices():
        try:
            token_gender = token.GetAttribute("Gender")
        except Exception:
            token_gender = ""
        if token_gender == gender:
            if "english" in token.GetDescription().lower():
                return token
            fallback = fallback or token
    return fallback

def play_audio(path):
    """Play a sound file until it ends or the user interrupts (checked every 50 ms)."""
    pygame.mixer.music.load(path)
    if not interrupt_flag:
        pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        if interrupt_flag:
            pygame.mixer.music.stop()
            break
        time.sleep(0.05)
    pygame.mixer.music.unload()

def synthesize_local_speech(text, output_file):
    """Render text to a WAV file with a Windows SAPI voice. Runs entirely on this PC."""
    import comtypes
    import comtypes.client
    comtypes.CoInitialize()  # each thread that calls SAPI needs COM initialised
    try:
        sapi_voice = comtypes.client.CreateObject("SAPI.SpVoice")
        gender, rate = resolve_local_voice(current_voice)
        token = pick_sapi_voice(sapi_voice, gender)
        if token is not None:
            sapi_voice.Voice = token
        sapi_voice.Rate = rate
        stream = comtypes.client.CreateObject("SAPI.SpFileStream")
        stream.Open(output_file, 3)  # 3 = SSFMCreateForWrite
        try:
            sapi_voice.AudioOutputStream = stream
            sapi_voice.Speak(text)
        finally:
            stream.Close()
    finally:
        comtypes.CoUninitialize()

# Optional neural voices (P-FR-24). Off by default, because Microsoft's Edge-TTS service gets the
# text of every reply. They are used only while the user has both this setting and internet access on.
neural_voices = False
_NEURAL_ALIASES = {"en-US-DavisNeural": "en-US-AndrewNeural", "en-US-TonyNeural": "en-US-BrianNeural",
                   "en-US-JasonNeural": "en-US-EricNeural", "en-US-SaraNeural": "en-US-MichelleNeural",
                   "en-AU-WilliamNeural": "en-AU-WilliamMultilingualNeural"}

def synthesize_neural_speech(text, output_file, lang):
    """Render text with Edge-TTS. Raises if there is no connection; the caller then uses SAPI."""
    import asyncio
    import edge_tts
    voice = _NEURAL_ALIASES.get(current_voice, current_voice)
    if lang in ('ur', 'hi') and not text.isascii() and not voice.startswith(('ur-', 'hi-')):
        voice = "ur-PK-AsadNeural" if lang == 'ur' else "hi-IN-MadhurNeural"
    async def render():
        await asyncio.wait_for(edge_tts.Communicate(text, voice).save(output_file), timeout=8)
    asyncio.run(render())
    if not os.path.getsize(output_file):
        raise RuntimeError("no audio received")

def neural_active():
    return neural_voices and not OFFLINE_MODE

def speak_local_tts(text, lang='en'):
    """Speak using an offline Windows voice, with fast interrupt checking"""
    global is_speaking, interrupt_flag

    if neural_active():
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as f:
                temp_file = f.name
            try:
                synthesize_neural_speech(text, temp_file, lang)
                play_audio(temp_file)
                return True
            finally:
                try:
                    os.remove(temp_file)
                except OSError:
                    pass
        except Exception as e:
            print(f"[Neural voice unavailable ({type(e).__name__}); using the offline Windows voice]")

    # The installed offline voices are English-only, so they can't read Urdu/Hindi script.
    # Speak whatever Latin text there is; the full reply is already printed on screen.
    if not text.isascii():
        text = text.encode('ascii', 'ignore').decode('ascii')
        if not re.search(r'[A-Za-z0-9]', text):
            print("[No offline voice for this language - reply shown as text only]")
            return True

    try:
        # Create temp file for audio
        with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as f:
            temp_file = f.name

        synthesize_local_speech(text, temp_file)

        play_audio(temp_file)
        try:
            os.remove(temp_file)
        except:
            pass  # Don't fail if cleanup fails
        return True
    except Exception as e:
        print(f"[Local TTS error: {e}]")
        return False

# GUI integration: functions registered here receive every reply CHAOS gives
ui_listeners = []
last_speak_time = 0.0

def speak(text, allow_interrupt=True, force_voice=False, voice=True):
    """Show, save and say a reply. voice=False: show and save only (it was already spoken)."""
    global is_speaking, interrupt_flag, interrupted_text, voice_mode, last_speak_time
    
    print(f"CHAOS: {text}")
    for listener in list(ui_listeners):
        try:
            listener(text)
        except Exception as e:
            print(f"[UI listener error: {e}]")
    # NFR-01: time from the end of the user's command to CHAOS's first reply
    global command_started_at
    latency = None
    if command_started_at is not None:
        latency = elapsed = time.time() - command_started_at
        command_started_at = None
        print(f"[Response time: {elapsed:.2f}s]")
        record_metric("response_time_s", elapsed)
    
    log_conversation('assistant', text, current_language, latency)
    if not voice:
        return interrupt_flag, interrupted_text

    # If voice mode is off and not forcing voice, just print (no speech)
    interrupt_flag = False
    if not voice_mode and not force_voice:
        return False, None
    
    if allow_interrupt and voice_mode:
        # Start interruption detection thread
        is_speaking = True
        interrupt_flag = False
        interrupted_text = None
        interrupt_thread = threading.Thread(target=check_for_interruption, daemon=True)
        interrupt_thread.start()
    
    # Detect if text contains non-ASCII (Hindi, Urdu, etc.)
    is_non_ascii = not text.isascii()
    
    # Choose appropriate voice based on text content
    if urdu_mode:
        speak_lang = 'ur'
    elif is_non_ascii:
        # Auto-detect: if it has Devanagari, use Hindi voice
        # Check for Hindi/Devanagari script (Unicode range: 0x0900-0x097F)
        has_devanagari = any('\u0900' <= char <= '\u097F' for char in text)
        if has_devanagari:
            speak_lang = 'hi'
        else:
            speak_lang = current_language
    else:
        speak_lang = current_language
    
    success = speak_local_tts(text, speak_lang)
    
    # Fallback to pyttsx3 (also offline) if SAPI file rendering fails
    if not success:
        try:
            # Try to speak with pyttsx3, but only ASCII characters
            clean_text = text.encode('ascii', 'ignore').decode('ascii')
            if clean_text.strip():  # Only if there's something left after cleaning
                engine.say(clean_text)
                engine.runAndWait()
            else:
                print("[Could not speak non-English text - displayed above]")
        except Exception as e:
            print(f"[pyttsx3 fallback failed: {e}]")
    
    is_speaking = False
    last_speak_time = time.time()
    
    # Return whether we were interrupted and what was said
    return interrupt_flag, interrupted_text

def check_for_interruption():
    """Background thread to detect if user speaks while Jarvis talks - OPTIMIZED for real-time response"""
    global interrupt_flag, interrupted_text
    
    try:
        import pyaudio
        import struct
        import math
        
        CHUNK = 512  # Smaller chunk for faster response (was 1024)
        FORMAT = pyaudio.paInt16
        CHANNELS = 1
        RATE = 16000
        THRESHOLD = 800  # Lower = more sensitive (was 1500)
        CONSECUTIVE_FRAMES = 2  # Need 2 consecutive loud frames to trigger (reduces false positives)
        
        p = pyaudio.PyAudio()
        stream = p.open(format=FORMAT, channels=CHANNELS, rate=RATE, 
                       input=True, frames_per_buffer=CHUNK)
        
        loud_frames = 0
        
        while is_speaking and not interrupt_flag:
            try:
                data = stream.read(CHUNK, exception_on_overflow=False)
                # Calculate sound level
                count = len(data) // 2
                shorts = struct.unpack('<%dh' % count, data)
                sum_squares = sum(s**2 for s in shorts)
                rms = math.sqrt(sum_squares / count) if count > 0 else 0
                
                if rms > THRESHOLD:
                    loud_frames += 1
                    if loud_frames >= CONSECUTIVE_FRAMES:
                        print(f"\n[Voice detected (RMS: {rms:.0f}) - stopping speech...]")
                        interrupt_flag = True
                        pygame.mixer.music.stop()
                        break
                else:
                    loud_frames = 0
            except:
                pass
            time.sleep(0.02)  # 20ms polling for faster response (was 50ms)
        
        stream.stop_stream()
        stream.close()
        p.terminate()
        
    except Exception as e:
        # Fallback: if pyaudio direct access fails, just monitor for any key/signal
        pass

# ==================== LOCAL SPEECH-TO-TEXT (faster-whisper, offline) ====================
whisper_model = None
_whisper_load_lock = threading.Lock()
_whisper_run_lock = threading.Lock()

def get_whisper_model():
    """Load the local Whisper model once (from the on-disk cache) and reuse it."""
    global whisper_model
    if whisper_model is None:
        with _whisper_load_lock:
            if whisper_model is None:
                from faster_whisper import WhisperModel
                print(f"[Loading local speech model: faster-whisper '{WHISPER_MODEL_SIZE}' on {WHISPER_DEVICE}...]")
                # The packaged app ships the model inside itself; otherwise use the HF cache
                bundled = os.path.join(RES_DIR, "models", f"faster-whisper-{WHISPER_MODEL_SIZE}")
                model_ref = bundled if os.path.isfile(os.path.join(bundled, "model.bin")) else WHISPER_MODEL_SIZE
                try:
                    whisper_model = WhisperModel(model_ref, device=WHISPER_DEVICE,
                                                 compute_type=WHISPER_COMPUTE_TYPE)
                except Exception as e:
                    raise RuntimeError(
                        f"Whisper model '{WHISPER_MODEL_SIZE}' isn't available offline ({e}). "
                        "Download it once while online, e.g. run: python test_mic.py --download"
                    ) from e
                print("[Local speech model ready]")
    return whisper_model

def transcribe_local(audio, language=None):
    """Transcribe a speech_recognition AudioData on this PC. Returns (text, detected_language)."""
    import numpy as np
    raw = audio.get_raw_data(convert_rate=16000, convert_width=2)
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    model = get_whisper_model()
    with _whisper_run_lock:
        segments, info = model.transcribe(samples, language=language, beam_size=1,
                                          vad_filter=True, condition_on_previous_text=False)
        text = " ".join(segment.text for segment in segments).strip()
    # Whisper adds punctuation; strip it so command matching ("menu", "open chrome") still works
    text = re.sub(r'[.!?۔]+$', '', text)
    text = re.sub(r',(\s)', r'\1', text).strip()
    return text, info.language

def listen():
    """Listen for voice command - BALANCED mode: responsive but allows natural pauses"""
    global cached_energy_threshold, command_started_at
    
    r = sr.Recognizer()
    
    # BALANCED settings - responsive but natural
    # Lower energy threshold for better detection
    base_threshold = cached_energy_threshold if cached_energy_threshold else 1500
    r.energy_threshold = min(base_threshold, 2000)  # Cap at 2000 to ensure responsiveness
    r.dynamic_energy_threshold = True  # Let it adapt to ambient noise
    r.pause_threshold = 1.5  # 1.5 seconds of silence = end of phrase (balanced)
    r.phrase_threshold = 0.2  # Quick phrase detection
    r.non_speaking_duration = 0.8  # 0.8 seconds silence tolerance within phrase
    r.operation_timeout = None  # No operation timeout
    
    max_retries = 3  # Don't loop forever if there's a problem
    retry_count = 0
    
    while retry_count < max_retries:
        with sr.Microphone() as source:
            print("\n[Listening...]")
            
            # Quick ambient noise adjustment if needed
            if retry_count == 0:
                r.adjust_for_ambient_noise(source, duration=0.5)
            
            try:
                # Listen with reasonable limits
                audio = r.listen(source, timeout=10, phrase_time_limit=30)
                print("[Processing...]")
                command_started_at = time.time()
            except sr.WaitTimeoutError:
                print("[No speech detected - say something!]")
                retry_count += 1
                continue
        
        # Transcribe on this PC with Whisper (no audio leaves the machine)
        query = None
        lang = 'en'
        try:
            if urdu_mode:
                query, _ = transcribe_local(audio, language='ur')
                lang = 'ur'
            else:
                # Auto-detect English vs Urdu/Hindi; anything else is re-read as English
                query, detected = transcribe_local(audio)
                if detected in ('ur', 'hi'):
                    lang = 'ur'
                elif detected != 'en':
                    query, _ = transcribe_local(audio, language='en')
        except Exception as e:
            print(f"[Local speech recognition error: {e}]")
            retry_count += 1
            continue

        if query:
            query_lower = query.lower()
            print(f"You said: {query}")
            return query_lower, lang
        else:
            # Could not understand
            print("[Didn't catch that - try again]")
            retry_count += 1
            continue
    
    # Max retries reached
    print("[Couldn't hear you - please try again]")
    return None, 'en'

def calibrate_microphone():
    """Calibrate microphone once at startup - saves time on each listen cycle"""
    global cached_energy_threshold
    
    print("[Calibrating microphone...]")
    r = sr.Recognizer()
    
    try:
        with sr.Microphone() as source:
            r.adjust_for_ambient_noise(source, duration=1.0)  # Thorough calibration once
            # Force lower threshold for better sensitivity if auto-calibrated value is too low/high
            if r.energy_threshold < 100:
                r.energy_threshold = 300 # Minimum safe floor
            cached_energy_threshold = r.energy_threshold
            print(f"[Microphone calibrated - threshold: {cached_energy_threshold:.0f}]")
    except Exception as e:
        print(f"[Calibration failed, using default: {e}]")
        cached_energy_threshold = 2500

def load_history(limit=None):
    """Conversation history from the local database, oldest first."""
    return vault().messages(limit=limit)

def remember_exchange(user_text, assistant_text):
    """Add an AI exchange to the follow-up context and persist it, so the next
    session can continue where this one left off (BR-04)."""
    conversation_context.append({"role": "user", "content": user_text})
    conversation_context.append({"role": "assistant", "content": assistant_text})
    del conversation_context[:-MAX_CONTEXT_MESSAGES]
    setting_set("llm_context", conversation_context)

def use_session_context(session_id):
    """Continue an older conversation (or start a new one with None)."""
    if session_id is None:
        vault().new_session()
        conversation_context.clear()
    elif vault().open_session(session_id):
        conversation_context[:] = [{"role": m["role"], "content": m["content"]}
                                   for m in vault().messages(session_id, MAX_CONTEXT_MESSAGES)]
    else:
        return False
    setting_set("llm_context", conversation_context)
    return True

# ==================== USER PREFERENCES (BR-04) ====================
def save_preferences():
    """Persist the user's current preferences (called after every command)."""
    try:
        prefs = {"voice": current_voice, "voice_mode": voice_mode, "type_input_mode": type_input_mode,
                 "urdu_mode": urdu_mode, "ollama_enabled": ollama_enabled}
        if prefs != setting_get("preferences"):
            setting_set("preferences", prefs)
    except Exception as e:
        print(f"[Database error saving preferences: {e}]")

def load_preferences():
    """Restore preferences and the AI's follow-up context from the last session."""
    global current_voice, voice_mode, type_input_mode, urdu_mode, ollama_enabled, OFFLINE_MODE, neural_voices
    OFFLINE_MODE = not setting_get("internet_access", False)
    neural_voices = bool(setting_get("neural_voices", False))
    prefs = setting_get("preferences", {})
    current_voice = prefs.get("voice", current_voice)
    voice_mode = prefs.get("voice_mode", voice_mode)
    type_input_mode = prefs.get("type_input_mode", type_input_mode)
    urdu_mode = prefs.get("urdu_mode", urdu_mode)
    ollama_enabled = prefs.get("ollama_enabled", ollama_enabled)
    conversation_context[:] = setting_get("llm_context", [])[-MAX_CONTEXT_MESSAGES:]
    if prefs or conversation_context:
        print(f"[Memory] Restored preferences and {len(conversation_context) // 2} recent AI exchange(s) from last session")

# System prompts based on detected language
SYSTEM_PROMPT_URDU = """You are C.H.A.O.S., a helpful AI assistant. 
IMPORTANT: The user is speaking in Urdu. Respond in **Roman Urdu** (Urdu written with English letters).
For example, say 'Mai theek hun, aap batao?' instead of 'میں ٹھیک ہوں، آپ بتاؤ؟'.
Do NOT use Urdu script: the offline voice can only read English letters.
Keep responses natural, friendly, and conversational like a Pakistani friend.
HONESTY: You only write text. You cannot set PINs, lock anything, block, create or delete files, start timers or change settings.
Never say that you did such a thing. If asked for it, say you can't do that from this answer.
CAPABILITIES: The only actions you can trigger are these, by writing the EXACT command tag:
- Play Music: [CMD:play_music]
- Stop Music: [CMD:stop_music]
- Next Song: [CMD:next_song]
- Weather: [CMD:weather]
- Open YouTube: [CMD:open_youtube]
- System Stats: [CMD:system_info]
- Scan Screen: [CMD:scan_screen] (Use this if user asks 'what is on my screen' or 'look at this')
- Antigravity: [CMD:antigravity] (Use this to write prompts to the developer/code editor, e.g., 'ask antigravity to...', 'fix this code')
Example: User: "Gana lagao" -> You: "Theek hai! [CMD:play_music]" """

SYSTEM_PROMPT_ENGLISH = """You are C.H.A.O.S., a helpful AI assistant.
The user is speaking in English. Respond in clear, natural English.
Be helpful, concise, and friendly.
HONESTY: You only write text. You cannot set PINs, lock anything, block, create or delete files, start timers or change settings.
Never say that you did such a thing. If asked for it, say you can't do that from this answer.
CAPABILITIES: The only actions you can trigger are these, by writing the EXACT command tag:
- Play Music: [CMD:play_music]
- Stop Music: [CMD:stop_music]
- Next Song: [CMD:next_song]
- Weather: [CMD:weather]
- Open YouTube: [CMD:open_youtube]
- Open Google: [CMD:open_google]
- System Stats: [CMD:system_info]
- Scan Screen: [CMD:scan_screen] (Use this if user asks 'what is on my screen', 'read screen', 'analyze screen')
- Antigravity: [CMD:antigravity] (Use this to write prompts to the developer/code editor, e.g., 'ask antigravity to...', 'write a prompt to...')
Example: User: "Can you play some tunes?" -> You: "Sure thing! [CMD:play_music]"
Example: User: "Write a prompt to Antigravity to fix the bug" -> You: "On it. [CMD:antigravity]" """

def resolve_ollama_model():
    """Use the configured Ollama model if installed, otherwise fall back to an installed one."""
    global ollama_model
    try:
        tags_url = ollama_api_url.replace("/api/chat", "/api/tags")
        installed = [m["name"] for m in requests.get(tags_url, timeout=5).json().get("models", [])]
    except Exception:
        return  # Ollama not reachable yet; ask_ollama reports that on first use
    if {ollama_model, ollama_model + ":latest"} & set(installed):  # "llama3.2" means "llama3.2:latest", not "llama3.2:1b"
        return
    if installed:
        print(f"[AI Core] Model '{ollama_model}' isn't installed; using '{installed[0]}' instead. "
              f"(Run 'ollama pull {ollama_model}' to use the configured model.)")
        ollama_model = installed[0]
    else:
        print("[AI Core] No Ollama models installed. Run e.g. 'ollama pull llama3.2'.")

def warmup_ollama():
    """Send a dummy request to load the model into memory"""
    resolve_ollama_model()
    print(f"[Initializing AI Core ({ollama_model})...]")
    try:
        requests.post(
            ollama_api_url,
            json={"model": ollama_model, "messages": [{"role": "user", "content": "hi"}], "stream": False},
            headers={"Content-Type": "application/json"},
            timeout=120 # Long timeout for initial load
        )
        print("[AI Core Online]")
        return True
    except:
        print("[Warning] AI Core initialization failed - will retry on demand")
        return False

# Low-RAM fallback (P-FR-03): with less than this much free memory, answers come from the 1B model
LOW_RAM_GB = 1.5
LOW_RAM_MODEL = "llama3.2:1b"
_low_ram = False

def free_ram_gb():
    import psutil
    return psutil.virtual_memory().available / 1024 ** 3

def choose_model():
    """The configured model, or the small one while the PC is short of memory."""
    global _low_ram
    base = ollama_api_url.replace("/api/chat", "")
    model, free = ollama_model, free_ram_gb()
    low = False
    if free < LOW_RAM_GB and model != LOW_RAM_MODEL:
        try:
            # A model that is already in memory needs no more of it, so switching would not help
            loaded = {m["name"] for m in requests.get(base + "/api/ps", timeout=2).json().get("models", [])}
            if not {model, model + ":latest"} & loaded:
                installed = {m["name"] for m in requests.get(base + "/api/tags", timeout=2).json().get("models", [])}
                low = LOW_RAM_MODEL in installed
        except Exception:
            pass  # Ollama isn't reachable; the request itself reports that
    if low != _low_ram:
        _low_ram = low
        print(f"[AI Core] {free:.1f} GB of memory is free: using {LOW_RAM_MODEL if low else model}")
        ui("low_ram", {"on": low, "free": round(free, 1), "model": LOW_RAM_MODEL if low else model})
    return LOW_RAM_MODEL if low else model

def ask_ollama(query, history=None, language='en', on_text=None):
    """Ask the local model. on_text(piece) receives the answer while it is being written."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT_URDU if language in ['ur', 'hi'] else SYSTEM_PROMPT_ENGLISH}]
    facts = list(vault().facts().items())[-30:]
    if facts:
        messages.append({"role": "system", "content": "What the user told you to remember (use it only when it is relevant):\n"
                         + "\n".join(f"- {k}: {str(v['value'])[:200]}" for k, v in facts)})
    messages.extend(conversation_context[-MAX_CONTEXT_MESSAGES:])
    messages.append({"role": "user", "content": query})

    llm_start = time.time()
    try:
        answer = []
        with requests.post(ollama_api_url, json={"model": choose_model(), "messages": messages, "stream": True},
                           stream=True, timeout=(5, 60)) as response:
            if response.status_code != 200:
                return f"Error: {response.status_code}"
            for line in response.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                if data.get("error"):
                    return f"Error: {data['error']}"
                piece = data.get("message", {}).get("content", "")
                if piece:
                    answer.append(piece)
                    if on_text:
                        on_text(piece)
        record_metric("llm_response_s", time.time() - llm_start)
        return "".join(answer).strip()
    except requests.exceptions.ConnectionError:
        if language in ['ur', 'hi']:
            return "Ollama chal nahi raha. Pehle Ollama start karo."
        return "Ollama is not running. Please start Ollama first."
    except Exception as e:
        return f"Error: {e}"

class SentenceSpeaker:
    """Says an AI answer sentence by sentence while the model is still writing it (P-FR-02)."""
    END = re.compile(r"(?<=[.!?\u06d4])\s+|\n+")

    def __init__(self, language):
        import queue
        global is_speaking, interrupt_flag, interrupted_text
        self.buffer, self.language, self.queue = "", language, queue.Queue()
        is_speaking, interrupt_flag, interrupted_text = True, False, None
        threading.Thread(target=check_for_interruption, daemon=True).start()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def feed(self, piece):
        self.buffer += piece
        parts = self.END.split(self.buffer)
        self.buffer = parts.pop()
        for part in parts:
            self._say(part)

    def _say(self, text):
        text = re.sub(r"\[CMD:\w*\]?|[*#`_]", "", text).strip()
        if text:
            self.queue.put(text)

    def _run(self):
        while True:
            text = self.queue.get()
            if text is None:
                return
            if not interrupt_flag:
                speak_local_tts(text, self.language)

    def finish(self):
        global is_speaking, last_speak_time
        self._say(self.buffer)
        self.queue.put(None)
        self.thread.join()
        is_speaking = False
        last_speak_time = time.time()

def ai_reply(query, language=None, commands=True):
    """Answer with the local AI: live text, spoken sentence by sentence, checked for false claims.
    Returns the same tuple as process_command()."""
    language = language or current_language
    if not ollama_enabled:
        return (None, False, *speak("My AI brain is switched off. Turn on 'Ollama Brain' to ask open questions."))
    # Requests for an action are checked for honesty before anything is shown or spoken
    live = not chaos_commands.wants_action(query)
    speaker = SentenceSpeaker(language) if live and voice_mode else None

    def on_text(piece):
        if live:
            ui("stream", piece)
            if speaker:
                speaker.feed(piece)
    try:
        answer = ask_ollama(query, language=language, on_text=on_text)
    except BaseException:
        if speaker:
            speaker.finish()
        raise
    tags = re.findall(r'\[CMD:([a-zA-Z0-9_]+)\]', answer) if commands else []
    failed = answer.startswith(("Error", "Ollama is not running", "Ollama chal nahi"))
    text = re.sub(r'\[CMD:[a-zA-Z0-9_]*\]', '', answer).strip()
    if not tags and not failed:
        text = chaos_commands.honest(query, text)
    text = text or "I don't have an answer to that."
    if not failed and text != chaos_commands.NOT_DONE:
        remember_exchange(query, text)
    if speaker and not failed:
        speak(text, voice=False)
        speaker.finish()
        result = interrupt_flag, interrupted_text
    else:
        if speaker:
            speaker.finish()
        result = speak(text)
    if tags:
        run_ai_command(tags[0])
    return (None, False, *result)

def run_ai_command(command):
    """Run the one action the AI asked for with a [CMD:...] tag."""
    print(f"[AI command: {command}]")
    if command in ('play_music', 'stop_music', 'next_song'):
        media_control({'play_music': 'play', 'stop_music': 'stop', 'next_song': 'next'}[command])
    elif command == 'open_youtube':
        if not open_website("https://youtube.com", "YouTube"):
            speak(OFFLINE_BLOCK_MESSAGE)
    elif command == 'open_google':
        if not open_website("https://google.com", "Google"):
            speak(OFFLINE_BLOCK_MESSAGE)
    elif command == 'system_info':
        info = get_system_info()
        parts = [f"Battery: {info['battery']}%"] if info.get('battery') is not None else []
        if 'ram_used' in info:
            parts.append(f"RAM: {info['ram_used']}%")
        speak(", ".join(parts) or "I couldn't read the system status.")
    elif command == 'weather':
        speak(get_weather("Lahore") or OFFLINE_BLOCK_MESSAGE)
    elif command == 'scan_screen':
        speak(scan_screen())
    elif command == 'antigravity':
        speak("What should I write to Antigravity?")

# ==================== TRUE SIGHT (FR-03, NFR-02) ====================
# On-demand screen understanding, fully local:
#   screenshot -> Windows' built-in OCR (true_sight_ocr.ps1) -> local Ollama text model.
# OCR keeps it fast (~0.5 s) and light on RAM, unlike sending images to a vision model.
TRUE_SIGHT_OCR_SCRIPT = os.path.join(RES_DIR, "true_sight_ocr.ps1")
TRUE_SIGHT_MAX_CHARS = 4000          # screen text passed to the model (a full screen is ~2000)
TRUE_SIGHT_MAX_REPLY_TOKENS = 80     # short spoken answers keep True Sight fast
TRUE_SIGHT_SYSTEM_PROMPT = (
    "You are True Sight, the screen-reading module of the C.H.A.O.S. assistant. "
    "You are given the text visible on the user's screen, read by OCR, so layout and colours "
    "are lost and a few characters may be misread. Base your answer only on that text.")

def ocr_image(image_path):
    """Read the text in an image file with the Windows OCR engine. Returns '' if there is none."""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", TRUE_SIGHT_OCR_SCRIPT, image_path],
        capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode('utf-8', 'replace').strip()[:300] or "OCR failed")
    return result.stdout.decode('utf-8', 'replace').strip()

def ocr_screen():
    """Capture the screen and read its text. The screenshot is always deleted."""
    with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as f:
        image_path = f.name
    try:
        pyautogui.screenshot().save(image_path)
        return ocr_image(image_path)
    finally:
        try:
            os.remove(image_path)  # screenshots are never kept
        except OSError:
            pass

def ocr_bytes(data, ext):
    """Read the text in an uploaded picture. The temporary copy is always deleted."""
    from PIL import Image
    with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as f:
        image_path = f.name
    try:
        with Image.open(BytesIO(data)) as image:
            image.convert("RGB").save(image_path)
        return ocr_image(image_path)
    finally:
        try:
            os.remove(image_path)
        except OSError:
            pass

def ask_about_screen_text(screen_text, instruction, max_tokens, source="SCREEN TEXT", system=TRUE_SIGHT_SYSTEM_PROMPT):
    """Ask the local text model about OCR'd screen text."""
    response = requests.post(
        ollama_api_url,
        json={
            "model": choose_model(),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": f"{source}:\n{screen_text[:TRUE_SIGHT_MAX_CHARS]}\n\nTASK: {instruction}"},
            ],
            "stream": False,
            "options": {"num_predict": max_tokens},
        },
        headers={"Content-Type": "application/json"},
        timeout=60,
    )
    response.raise_for_status()
    return response.json()["message"]["content"].strip()

def scan_screen(prompt="Describe what is on this screen."):
    """True Sight on demand: read the current screen locally and answer about it."""
    start = time.time()
    try:
        screen_text = ocr_screen()
    except Exception as e:
        return f"True Sight couldn't read the screen: {e}"
    ocr_time = time.time() - start
    if not screen_text:
        return "I couldn't find any readable text on your screen."
    try:
        answer = ask_about_screen_text(
            screen_text, f"{prompt} Answer in at most 3 short sentences, suitable for speaking aloud.",
            TRUE_SIGHT_MAX_REPLY_TOKENS)
    except requests.exceptions.ConnectionError:
        return "Ollama is not running. Please start Ollama first."
    except Exception as e:
        return f"True Sight couldn't analyse the screen: {e}"
    total = time.time() - start
    print(f"[True Sight] OCR {ocr_time:.2f}s + analysis {total - ocr_time:.2f}s = {total:.2f}s (target 5s)")
    record_metric("true_sight_s", total)
    return answer

# ==================== SCREEN WATCHER FUNCTIONS ====================

def get_screen_hash():
    """Get a hash of the current screen to detect changes"""
    import hashlib
    try:
        screenshot = pyautogui.screenshot()
        # Resize to small thumbnail for faster hashing
        thumbnail = screenshot.resize((160, 90))
        buffered = BytesIO()
        thumbnail.save(buffered, format="PNG")
        return hashlib.md5(buffered.getvalue()).hexdigest()
    except:
        return None

def analyze_screen_for_issues():
    """Check the text on screen for coding errors, typos, and issues (True Sight watcher)"""
    global last_screen_context
    
    prompt = """You are monitoring a developer's screen. Check the screen text for:
1. Coding errors: error messages, tracebacks, syntax errors, undefined names
2. Typos: misspelled words in code or text
3. Warnings: warning messages
4. Build/compile errors: failed builds, terminal errors

RESPONSE FORMAT:
- If you see CRITICAL issues (errors, bugs), start with "ALERT:" followed by a brief description
- If you see MINOR issues (warnings, suggestions), start with "NOTE:" followed by a brief description
- If everything looks fine, respond with "OK" only

Keep responses very brief (1-2 sentences max). Focus only on visible problems.
Examples:
- "ALERT: Line 42 has a syntax error - missing closing parenthesis"
- "NOTE: Variable 'usrname' might be a typo for 'username'"
- "ALERT: Terminal shows ModuleNotFoundError for 'requests'"
- "OK"
"""
    
    try:
        screen_text = ocr_screen()
        if not screen_text:
            return "OK"
        result = ask_about_screen_text(screen_text, prompt, 60)
        last_screen_context = result
        return result
    except Exception as e:
        print(f"[Screen analysis error: {e}]")
        return None

def screen_watcher_loop():
    """Background thread that monitors the screen for issues"""
    global last_screen_hash, last_proactive_alert_time, screen_watcher_enabled
    
    print("[Screen Watcher] Started - I'm now watching your screen for issues")
    
    while screen_watcher_enabled:
        try:
            # Check if screen has changed
            current_hash = get_screen_hash()
            
            if current_hash and current_hash != last_screen_hash:
                last_screen_hash = current_hash
                
                # Wait a moment for user to finish typing/acting
                time.sleep(2)
                
                # Only analyze if not currently speaking
                if not is_speaking:
                    result = analyze_screen_for_issues()
                    
                    if result:
                        current_time = time.time()
                        
                        # Check for alerts (but respect cooldown)
                        if result.startswith("ALERT:") and (current_time - last_proactive_alert_time) > proactive_alert_cooldown:
                            alert_msg = result.replace("ALERT:", "").strip()
                            print(f"\n[Screen Watcher] {alert_msg}")
                            # Speak the alert
                            speak(f"Heads up! {alert_msg}", allow_interrupt=True)
                            last_proactive_alert_time = current_time
                        
                        elif result.startswith("NOTE:") and (current_time - last_proactive_alert_time) > (proactive_alert_cooldown * 2):
                            # Notes are less urgent, longer cooldown
                            note_msg = result.replace("NOTE:", "").strip()
                            print(f"\n[Screen Watcher] {note_msg}")
                            # Don't speak notes, just log them (too annoying otherwise)
                        
                        # "OK" responses are ignored - everything is fine
            
            # Wait before next check
            time.sleep(screen_watcher_interval)
            
        except Exception as e:
            print(f"[Screen Watcher Error: {e}]")
            time.sleep(screen_watcher_interval)
    
    print("[Screen Watcher] Stopped")

def start_screen_watcher():
    """Start the background screen watcher"""
    global screen_watcher_enabled, screen_watcher_thread
    
    if screen_watcher_enabled:
        return "Screen watcher is already running."
    
    screen_watcher_enabled = True
    screen_watcher_thread = threading.Thread(target=screen_watcher_loop, daemon=True)
    screen_watcher_thread.start()
    
    return "Screen watcher activated. I'll now monitor your screen and alert you to any coding errors or issues I notice."

def stop_screen_watcher():
    """Stop the background screen watcher"""
    global screen_watcher_enabled
    
    if not screen_watcher_enabled:
        return "Screen watcher is not running."
    
    screen_watcher_enabled = False
    return "Screen watcher deactivated. I'll stop monitoring your screen."

def get_screen_watcher_status():
    """Get current screen watcher status and last context"""
    if screen_watcher_enabled:
        return f"Screen watcher is ACTIVE. Last observation: {last_screen_context[:200] if last_screen_context else 'Nothing analyzed yet'}"
    else:
        return "Screen watcher is OFF. Say 'enable screen watcher' to start proactive monitoring."

def find_antigravity_window():
    """Find VS Code window with Antigravity and focus it"""
    try:
        # Look for VS Code windows
        vscode_windows = gw.getWindowsWithTitle('Visual Studio Code')
        
        if not vscode_windows:
            # Try alternative titles
            vscode_windows = gw.getWindowsWithTitle('Code')
        
        if vscode_windows:
            window = vscode_windows[0]
            # Activate and bring to front
            if window.isMinimized:
                window.restore()
            window.activate()
            time.sleep(0.5)  # Wait for window to come to front
            return True
        else:
            return False
    except Exception as e:
        print(f"[Window find error: {e}]")
        return False

def type_to_antigravity(prompt, use_clipboard=True):
    """Type a prompt into the Antigravity chat input"""
    global last_antigravity_prompt
    
    try:
        # Find and focus VS Code
        if not find_antigravity_window():
            return False, "Could not find VS Code window. Make sure VS Code is open."
        
        time.sleep(0.3)  # Extra wait for focus
        
        if use_clipboard:
            # Use clipboard for faster and more reliable input
            import pyperclip
            pyperclip.copy(prompt)
            # Paste using Ctrl+V
            pyautogui.hotkey('ctrl', 'v')
            time.sleep(0.3)
        else:
            # Type character by character (slower but works without pyperclip)
            pyautogui.typewrite(prompt, interval=0.02)
        
        # Press Enter to send
        time.sleep(0.2)
        pyautogui.press('enter')
        
        last_antigravity_prompt = prompt
        return True, "Prompt sent successfully."
        
    except ImportError:
        # Fallback if pyperclip not installed - use typewrite for ASCII only
        try:
            # Remove non-ASCII characters for typewrite
            ascii_prompt = prompt.encode('ascii', 'ignore').decode('ascii')
            pyautogui.typewrite(ascii_prompt, interval=0.02)
            time.sleep(0.2)
            pyautogui.press('enter')
            last_antigravity_prompt = prompt
            return True, "Prompt sent (some special characters may have been skipped)."
        except Exception as e:
            return False, f"Typing error: {e}"
    except Exception as e:
        return False, f"Error sending to Antigravity: {e}"

def read_antigravity_response():
    """Capture screen and read Antigravity's response using vision model"""
    try:
        # Focus VS Code first
        find_antigravity_window()
        time.sleep(0.5)
        
        # Take screenshot
        screenshot = pyautogui.screenshot()
        
        # Convert to base64
        buffered = BytesIO()
        screenshot.save(buffered, format="PNG")
        img_base64 = base64.b64encode(buffered.getvalue()).decode('utf-8')
        
        # Ask llava to read the AI assistant's response
        read_prompt = """Look at this screenshot of VS Code with an AI assistant chat. 
Find and read the AI assistant's most recent response. 
Extract ONLY the text content of what the AI assistant said.
If you see code being written or modified, summarize what changes were made.
Be concise but capture the key information."""
        
        response = requests.post(
            ollama_api_url,
            json={
                "model": ollama_vision_model,
                "messages": [{
                    "role": "user",
                    "content": read_prompt,
                    "images": [img_base64]
                }],
                "stream": False
            },
            headers={"Content-Type": "application/json"},
            timeout=120
        )
        
        if response.status_code == 200:
            return response.json()["message"]["content"]
        else:
            return f"Could not read response: {response.status_code}"
    except Exception as e:
        return f"Error reading Antigravity response: {e}"

def analyze_own_code(feature_request):
    """Analyze JARVIS.py and create a smart prompt for Antigravity"""
    JARVIS_FILE = r"c:\Users\User\OneDrive\Documents\STUDY\Jarvis\JARVIS.py"
    
    try:
        # Read current code
        with open(JARVIS_FILE, 'r', encoding='utf-8') as f:
            code = f.read()
        
        # Extract key information about the code structure
        imports = re.findall(r'^import .+$|^from .+ import .+$', code, re.MULTILINE)
        functions = re.findall(r'^def (\w+)\(', code, re.MULTILINE)
        
        # Count lines
        line_count = len(code.split('\n'))
        
        # Create a smart, context-aware prompt
        prompt = f"""Please help me update my JARVIS voice assistant.

**File**: `{JARVIS_FILE}`

**Feature Request**: {feature_request}

**Current Code Info**:
- Total lines: {line_count}
- Key imports: {', '.join(imports[:10])}
- Existing functions: {', '.join(functions)}

**Code Patterns Used**:
- Voice commands are handled in `process_command()` function
- Speech uses `speak()` function which supports interruption
- Screen scanning uses `scan_screen()` with pyautogui + llava model
- File operations use `JARVIS_FOLDER` path constant

**Please**:
1. Implement the requested feature following existing patterns
2. Add appropriate voice command triggers
3. Include proper error handling
4. Make it work with the existing interruption system

Thank you!"""
        
        return prompt
        
    except Exception as e:
        # Fallback to simple prompt if code analysis fails
        return f"Please add this feature to my JARVIS.py voice assistant: {feature_request}"

def extract_feature_request(query):
    """Extract the feature request from a self-update command"""
    # Remove trigger phrases to get the actual request
    triggers = [
        'self update', 'upgrade yourself', 'enhance yourself', 'improve yourself',
        'update yourself', 'add feature', 'implement', 'give yourself',
        'ask antigravity to', 'tell antigravity to', 'antigravity',
        'ask anti gravity to', 'tell anti gravity to', 'anti gravity',
        'add', 'make yourself', 'learn to', 'learn how to'
    ]
    
    result = query.lower()
    
    # Handle "to" connector
    for trigger in triggers:
        if trigger in result:
            # Get everything after the trigger
            parts = result.split(trigger, 1)
            if len(parts) > 1 and parts[1].strip():
                result = parts[1].strip()
                # Remove leading "to" if present
                if result.startswith('to '):
                    result = result[3:]
                break
    
    return result.strip() if result.strip() != query.lower() else query

# ==================== PHASE 1 FEATURE FUNCTIONS ====================

def get_volume_interface():
    """Get Windows audio interface for volume control"""
    if not VOLUME_CONTROL_AVAILABLE:
        return None
    try:
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(interface, POINTER(IAudioEndpointVolume))
    except:
        return None

def set_volume(level):
    """Set system volume (0-100)"""
    volume = get_volume_interface()
    if volume:
        # Convert 0-100 to 0.0-1.0
        level = max(0, min(100, level)) / 100.0
        volume.SetMasterVolumeLevelScalar(level, None)
        return True
    return False

def get_volume():
    """Get current system volume (0-100)"""
    volume = get_volume_interface()
    if volume:
        return int(volume.GetMasterVolumeLevelScalar() * 100)
    return -1

def toggle_mute():
    """Toggle system mute"""
    volume = get_volume_interface()
    if volume:
        current_mute = volume.GetMute()
        volume.SetMute(not current_mute, None)
        return not current_mute  # Return new mute state
    return None

def take_screenshot(workspace_path):
    """Take a screenshot and save to workspace/screenshots"""
    try:
        screenshot_dir = os.path.join(workspace_path, "screenshots")
        if not os.path.exists(screenshot_dir):
            os.makedirs(screenshot_dir, exist_ok=True)
        
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"screenshot_{timestamp}.png"
        filepath = os.path.join(screenshot_dir, filename)
        
        screenshot = pyautogui.screenshot()
        screenshot.save(filepath)
        
        return True, filename, filepath
    except Exception as e:
        return False, str(e), None

def find_shortcut(name):
    """The Start menu shortcut that fits an app name best."""
    wanted, best = name.lower(), None
    for root in (os.environ.get('ProgramData', ''), os.environ.get('APPDATA', '')):
        for folder, _, files in os.walk(os.path.join(root, 'Microsoft', 'Windows', 'Start Menu', 'Programs')):
            for f in files:
                title = os.path.splitext(f)[0].lower()
                if f.lower().endswith('.lnk') and 'uninstall' not in title:
                    if title == wanted:
                        return os.path.join(folder, f)
                    if wanted in title and (best is None or len(f) < len(os.path.basename(best))):
                        best = os.path.join(folder, f)
    return best

def launch_app(app_name):
    """Launch an application by name (case-insensitive)"""
    import glob
    
    # Get user's local app data path
    local_appdata = os.environ.get('LOCALAPPDATA', '')
    appdata = os.environ.get('APPDATA', '')
    
    # Specific app launch commands (for apps that need special handling)
    special_apps = {
        'discord': f'{local_appdata}\\Discord\\Update.exe --processStart Discord.exe',
        'spotify': f'{appdata}\\Spotify\\Spotify.exe',
        'slack': f'{local_appdata}\\slack\\slack.exe',
        'teams': f'{local_appdata}\\Microsoft\\Teams\\Update.exe --processStart Teams.exe',
        'telegram': f'{appdata}\\Telegram Desktop\\Telegram.exe',
    }
    
    # Common app mappings (for apps that work with 'start' command)
    app_mappings = {
        'chrome': 'chrome',
        'google chrome': 'chrome',
        'firefox': 'firefox',
        'edge': 'msedge',
        'microsoft edge': 'msedge',
        'notepad': 'notepad',
        'calculator': 'calc',
        'calc': 'calc',
        'vscode': 'code',
        'vs code': 'code',
        'visual studio code': 'code',
        'word': 'winword',
        'excel': 'excel',
        'powerpoint': 'powerpnt',
        'file explorer': 'explorer',
        'explorer': 'explorer',
        'files': 'explorer',
        'settings': 'ms-settings:',
        'control panel': 'control',
        'task manager': 'taskmgr',
        'paint': 'mspaint',
        'cmd': 'cmd',
        'command prompt': 'cmd',
        'terminal': 'wt',
        'powershell': 'powershell',
        'whatsapp': 'WhatsApp',  # Microsoft Store app
        'zoom': 'Zoom',
        'obs': 'obs64',
        'steam': 'steam',
    }
    
    app_lower = app_name.lower().strip()
    
    try:
        # 1. Check special apps that need full paths
        if app_lower in special_apps:
            exe_path = special_apps[app_lower]
            if os.path.exists(exe_path.split(' ')[0]):  # Check if exe exists
                program, _, arguments = exe_path.partition(' ')
                subprocess.Popen([program, *arguments.split()])
                return True, app_lower.title()
        
        # 2. Check standard app mappings
        if app_lower in app_mappings:
            actual_app = app_mappings[app_lower]
            if actual_app == 'code':
                actual_app = os.path.join(local_appdata, 'Programs', 'Microsoft VS Code', 'Code.exe')
            os.startfile(actual_app)  # finds programs registered with Windows; no command shell
            return True, app_lower
        
        # 3. Any other name: only letters, digits, spaces, dots and dashes
        name = app_name.strip()
        if not re.fullmatch(r"[\w .+-]{1,60}", name):
            return False, "that isn't an app name"
        found = shutil.which(name)
        if found:
            os.startfile(found)
            return True, name
        shortcut = find_shortcut(name)
        os.startfile(shortcut or name)
        return True, name
        
    except Exception as e:
        return False, str(e)

# ==================== MEDIA CONTROL ====================

def media_control(action):
    """Control media playback using keyboard shortcuts"""
    try:
        if action == 'play' or action == 'pause' or action == 'playpause':
            pyautogui.press('playpause')
            return True, "play/pause"
        elif action == 'next' or action == 'skip':
            pyautogui.press('nexttrack')
            return True, "next track"
        elif action == 'previous' or action == 'prev' or action == 'back':
            pyautogui.press('prevtrack')
            return True, "previous track"
        elif action == 'stop':
            pyautogui.press('stop')
            return True, "stopped"
        elif action == 'volumeup' or action == 'volume up':
            for _ in range(5):  # Increase by 5 notches
                pyautogui.press('volumeup')
            return True, "volume up"
        elif action == 'volumedown' or action == 'volume down':
            for _ in range(5):  # Decrease by 5 notches
                pyautogui.press('volumedown')
            return True, "volume down"
        elif action == 'mute':
            pyautogui.press('volumemute')
            return True, "muted/unmuted"
        else:
            return False, f"Unknown action: {action}"
    except Exception as e:
        return False, str(e)

# ==================== CLOSE/KILL APP ====================

def close_app(app_name):
    """Close an application by name using taskkill"""
    # Common app process names
    app_processes = {
        'spotify': 'Spotify.exe',
        'chrome': 'chrome.exe',
        'google chrome': 'chrome.exe',
        'firefox': 'firefox.exe',
        'edge': 'msedge.exe',
        'microsoft edge': 'msedge.exe',
        'discord': 'Discord.exe',
        'slack': 'slack.exe',
        'teams': 'Teams.exe',
        'telegram': 'Telegram.exe',
        'notepad': 'notepad.exe',
        'word': 'WINWORD.EXE',
        'excel': 'EXCEL.EXE',
        'powerpoint': 'POWERPNT.EXE',
        'vscode': 'Code.exe',
        'vs code': 'Code.exe',
        'visual studio code': 'Code.exe',
        'zoom': 'Zoom.exe',
        'obs': 'obs64.exe',
        'vlc': 'vlc.exe',
        'steam': 'steam.exe',
        'whatsapp': 'WhatsApp.exe',
    }
    
    app_lower = app_name.lower().strip()
    
    # Find process name
    process_name = app_processes.get(app_lower, None)
    if not process_name:
        # Try adding .exe to the app name
        process_name = app_name.strip() + '.exe'
    
    try:
        # Use taskkill to close the app
        result = subprocess.run(
            ['taskkill', '/F', '/IM', process_name],
            capture_output=True,
            text=True
        )
        
        if result.returncode == 0:
            return True, app_name
        else:
            # Try case-insensitive search with tasklist
            tasklist = subprocess.run(['tasklist'], capture_output=True, text=True)
            for line in tasklist.stdout.split('\n'):
                if app_lower in line.lower():
                    # Found a matching process
                    actual_process = line.split()[0]
                    result = subprocess.run(
                        ['taskkill', '/F', '/IM', actual_process],
                        capture_output=True,
                        text=True
                    )
                    if result.returncode == 0:
                        return True, actual_process
            
            return False, f"Could not find {app_name}"
    except Exception as e:
        return False, str(e)

# ==================== SOUNDBOARD ====================

def play_sound_effect(effect_name):
    """Play a sound effect from the soundboard"""
    # Soundboard folder
    soundboard_folder = os.path.join(os.path.dirname(__file__), "soundboard")
    
    if not os.path.exists(soundboard_folder):
        os.makedirs(soundboard_folder, exist_ok=True)
        return False, f"Soundboard folder created at {soundboard_folder}. Add .mp3 or .wav files there."
    
    # Find matching sound file
    effect_lower = effect_name.lower().strip()
    sound_files = [f for f in os.listdir(soundboard_folder) if f.endswith(('.mp3', '.wav', '.ogg'))]
    
    # Search for best match
    matched_file = None
    for f in sound_files:
        if effect_lower in f.lower():
            matched_file = os.path.join(soundboard_folder, f)
            break
    
    if not matched_file:
        available = ", ".join([os.path.splitext(f)[0] for f in sound_files[:5]])
        return False, f"Sound '{effect_name}' not found. Available: {available or 'None'}"
    
    try:
        pygame.mixer.music.load(matched_file)
        pygame.mixer.music.play()
        return True, os.path.basename(matched_file)
    except Exception as e:
        return False, str(e)

def stop_sound_effect():
    """Stop currently playing sound effect"""
    pygame.mixer.music.stop()
    return True

# ==================== WHATSAPP MESSAGING ====================

def send_whatsapp_message(phone_number, message):
    """Send a WhatsApp message using WhatsApp Web automation"""
    if not online_allowed("WhatsApp Web"):
        return False, OFFLINE_BLOCK_MESSAGE
    try:
        # Clean up phone number
        phone = phone_number.replace(" ", "").replace("-", "").replace("+", "")
        if not phone.startswith("92"):  # Pakistan country code
            phone = "92" + phone.lstrip("0")
        
        # URL encode message
        import urllib.parse
        encoded_message = urllib.parse.quote(message)
        
        # Open WhatsApp Web with pre-filled message
        whatsapp_url = f"https://web.whatsapp.com/send?phone={phone}&text={encoded_message}"
        webbrowser.open(whatsapp_url)
        
        # Wait for page to load, then send
        time.sleep(5)  # Give user time to scan QR if needed
        
        # Press Enter to send (user needs to have WhatsApp Web already logged in)
        pyautogui.press('enter')
        
        return True, "Message sent via WhatsApp Web"
    except Exception as e:
        return False, str(e)

def save_note(note_content, workspace_path=None):
    """Save a note to the local database"""
    try:
        vault().add_note(note_content)
        return True
    except Exception as e:
        print(f"[Database error saving note: {e}]")
        return False

def get_recent_notes(limit=5):
    """Most recent notes, oldest first"""
    return [n["content"] for n in reversed(vault().notes(limit))]

def calculate(expression):
    """Safely evaluate a math expression"""
    try:
        # Clean the expression - convert words to operators
        expr = expression.lower()
        expr = expr.replace('plus', '+').replace('add', '+')
        expr = expr.replace('minus', '-').replace('subtract', '-')
        expr = expr.replace('times', '*').replace('multiplied by', '*').replace('x', '*')
        expr = expr.replace('divided by', '/').replace('over', '/')
        expr = expr.replace('power', '**').replace('to the power of', '**')
        expr = expr.replace('percent', '/100')
        
        # Remove non-math characters for safety
        allowed = set('0123456789+-*/.() ')
        expr = ''.join(c for c in expr if c in allowed)
        expr = expr.strip()
        
        if not expr:
            return None, "I couldn't understand the math expression"
        
        # Safely evaluate
        result = eval(expr)
        return result, None
    except Exception as e:
        return None, str(e)

# ==================== END PHASE 1 FUNCTIONS ====================

# ==================== PHASE 2 FEATURE FUNCTIONS ====================

def get_system_info():
    """Get system information: battery, CPU, RAM"""
    try:
        import psutil
        info = {}
        
        # Battery
        battery = psutil.sensors_battery()
        if battery:
            info['battery'] = battery.percent
            info['plugged'] = battery.power_plugged
        else:
            info['battery'] = None
        
        # CPU
        info['cpu'] = psutil.cpu_percent(interval=0.5)
        
        # RAM
        ram = psutil.virtual_memory()
        info['ram_used'] = ram.percent
        info['ram_available'] = round(ram.available / (1024**3), 1)  # GB
        
        return info
    except Exception as e:
        return {'error': str(e)}

def lock_pc():
    """Lock the PC"""
    try:
        ctypes.windll.user32.LockWorkStation()
        return True
    except:
        return False

def shutdown_pc(action='shutdown', delay=0):
    """Shut down, restart or sleep the PC, or cancel a shutdown. True if Windows accepted it."""
    command = {'shutdown': ['shutdown', '/s', '/t', str(int(delay))], 'restart': ['shutdown', '/r', '/t', str(int(delay))],
               'cancel': ['shutdown', '/a'],
               'sleep': ['rundll32.exe', 'powrprof.dll,SetSuspendState', '0,1,0']}[action]
    try:
        return subprocess.run(command, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW).returncode == 0
    except OSError:
        return False

def manage_window(action):
    """Manage windows: minimize, maximize, close"""
    try:
        if action == 'minimize_all':
            pyautogui.hotkey('win', 'd')
        elif action == 'maximize':
            pyautogui.hotkey('win', 'up')
        elif action == 'minimize':
            pyautogui.hotkey('win', 'down')
        elif action == 'close':
            pyautogui.hotkey('alt', 'f4')
        elif action == 'switch':
            pyautogui.hotkey('alt', 'tab')
        return True
    except:
        return False

def read_clipboard():
    """Read text from clipboard"""
    try:
        import pyperclip
        return pyperclip.paste()
    except:
        return None

def write_clipboard(text):
    """Write text to clipboard"""
    try:
        import pyperclip
        pyperclip.copy(text)
        return True
    except:
        return False

# Timer storage (in-memory, resets when JARVIS restarts)
active_timers = []

def set_timer(seconds, message="Timer complete!"):
    """Set a timer that will trigger a notification"""
    def timer_callback():
        speak(message, allow_interrupt=False)
        print(f"[Timer: {message}]")
    
    timer = threading.Timer(seconds, timer_callback)
    timer.start()
    active_timers.append(timer)
    return True

def parse_time_duration(text):
    """Parse time duration from text like '5 minutes' or '30 seconds'"""
    import re
    
    # Find numbers
    numbers = re.findall(r'\d+', text)
    if not numbers:
        return None
    
    amount = int(numbers[0])
    
    # Determine unit
    text_lower = text.lower()
    if 'hour' in text_lower:
        return amount * 3600
    elif 'minute' in text_lower or 'min' in text_lower:
        return amount * 60
    elif 'second' in text_lower or 'sec' in text_lower:
        return amount
    else:
        # Default to minutes if not specified
        return amount * 60

# ==================== END PHASE 2 FUNCTIONS ====================

# ==================== PHASE 3 FEATURE FUNCTIONS ====================

def get_weather(city="Lahore"):
    """Get weather using wttr.in (no API key needed)"""
    if not online_allowed("weather"):
        return None
    try:
        # Use wttr.in for simple weather
        url = f"https://wttr.in/{city}?format=%C+%t+%h+%w"
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            return response.text.strip()
        return None
    except:
        return None

def get_news():
    """Get top news headlines using Google News RSS"""
    if not online_allowed("news"):
        return None
    try:
        import xml.etree.ElementTree as ET
        url = "https://news.google.com/rss?hl=en-PK&gl=PK&ceid=PK:en"
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            root = ET.fromstring(response.content)
            items = root.findall('.//item')[:5]  # Top 5 headlines
            headlines = [item.find('title').text for item in items if item.find('title') is not None]
            return headlines
        return None
    except:
        return None

def translate_text(text, target_language="Urdu"):
    """Translate text using Ollama"""
    try:
        prompt = f"Translate the following text to {target_language}. Only respond with the translation, nothing else: {text}"
        response = requests.post(
            ollama_api_url,
            json={
                "model": ollama_model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False
            },
            timeout=30
        )
        if response.status_code == 200:
            return response.json()["message"]["content"].strip()
        return None
    except:
        return None

def define_word(word):
    """Get word definition using Ollama"""
    try:
        prompt = f"Define the word '{word}' in a simple, concise way. Give the definition in 1-2 sentences."
        response = requests.post(
            ollama_api_url,
            json={
                "model": ollama_model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False
            },
            timeout=30
        )
        if response.status_code == 200:
            return response.json()["message"]["content"].strip()
        return None
    except:
        return None

def get_daily_briefing():
    """Get a morning briefing with time, weather, and summary"""
    parts = []
    
    # Time
    now = datetime.datetime.now()
    hour = now.hour
    if hour < 12:
        greeting = "Good morning"
    elif hour < 17:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"
    
    parts.append(f"{greeting}, Sir.")
    parts.append(f"It's {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d')}.")
    
    # Weather
    weather = get_weather()
    if weather:
        parts.append(f"Weather in Lahore: {weather}.")
    
    # System status
    info = get_system_info()
    if info.get('battery') is not None:
        status = "charging" if info['plugged'] else "on battery"
        parts.append(f"Your battery is at {info['battery']} percent, {status}.")
    
    return " ".join(parts)

# ==================== END PHASE 3 FUNCTIONS ====================

# ==================== PHASE 4 FEATURE FUNCTIONS ====================

def media_control(action):
    """Control media playback using keyboard shortcuts"""
    try:
        if action == 'play' or action == 'pause':
            pyautogui.press('playpause')
        elif action == 'next':
            pyautogui.press('nexttrack')
        elif action == 'previous':
            pyautogui.press('prevtrack')
        elif action == 'stop':
            pyautogui.press('stop')
        return True
    except:
        return False

# Custom macros - predefined automation sequences
custom_macros = {
    'morning routine': [
        ('speak', 'Starting your morning routine.'),
        ('app', 'chrome'),
        ('wait', 2),
        ('briefing', None),
    ],
    'work mode': [
        ('speak', 'Entering work mode.'),
        ('app', 'code'),
        ('wait', 1),
        ('app', 'chrome'),
        ('volume', 30),
    ],
    'relax mode': [
        ('speak', 'Entering relax mode. Playing some music.'),
        ('app', 'spotify'),
        ('wait', 2),
        ('media', 'play'),
    ],
    'night mode': [
        ('speak', 'Activating night mode.'),
        ('volume', 20),
        ('window', 'minimize_all'),
    ],
}

def run_macro(macro_name):
    """Execute a predefined macro sequence"""
    if macro_name not in custom_macros:
        return False, f"Unknown macro: {macro_name}"
    
    steps = custom_macros[macro_name]
    for action, param in steps:
        try:
            if action == 'speak':
                speak(param, allow_interrupt=False)
            elif action == 'app':
                launch_app(param)
            elif action == 'wait':
                time.sleep(param)
            elif action == 'briefing':
                briefing = get_daily_briefing()
                speak(briefing)
            elif action == 'volume':
                set_volume(param)
            elif action == 'media':
                media_control(param)
            elif action == 'window':
                manage_window(param)
        except Exception as e:
            print(f"[Macro step failed: {action} - {e}]")
    
    return True, None

# ==================== END PHASE 4 FUNCTIONS ====================

# ==================== PHASE 5 FEATURE FUNCTIONS (NEW!) ====================

# --- SMART CLIPBOARD ---
def get_clipboard_text():
    """Get text from clipboard"""
    try:
        import pyperclip
        return pyperclip.paste()
    except:
        try:
            # Fallback: use tkinter
            import tkinter as tk
            root = tk.Tk()
            root.withdraw()
            text = root.clipboard_get()
            root.destroy()
            return text
        except:
            return None

def summarize_clipboard():
    """Summarize text in clipboard using Ollama"""
    text = get_clipboard_text()
    if not text:
        return "Clipboard is empty or contains no text."
    
    try:
        prompt = f"Summarize this text concisely in 2-3 sentences:\n\n{text[:2000]}"
        response = requests.post(
            ollama_api_url,
            json={"model": ollama_model, "messages": [{"role": "user", "content": prompt}], "stream": False},
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        if response.status_code == 200:
            return response.json()["message"]["content"]
        return "Could not summarize the text."
    except:
        return "Error summarizing clipboard."

def translate_clipboard(target_lang="Urdu"):
    """Translate clipboard text using Ollama"""
    text = get_clipboard_text()
    if not text:
        return "Clipboard is empty."
    
    try:
        prompt = f"Translate to {target_lang}. Only respond with translation:\n\n{text[:1500]}"
        response = requests.post(
            ollama_api_url,
            json={"model": ollama_model, "messages": [{"role": "user", "content": prompt}], "stream": False},
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        if response.status_code == 200:
            return response.json()["message"]["content"]
        return "Could not translate."
    except:
        return "Error translating clipboard."

def explain_clipboard_code():
    """Explain code in clipboard using Ollama"""
    text = get_clipboard_text()
    if not text:
        return "Clipboard is empty."
    
    try:
        prompt = f"Explain this code simply and concisely:\n\n```\n{text[:2000]}\n```"
        response = requests.post(
            ollama_api_url,
            json={"model": ollama_model, "messages": [{"role": "user", "content": prompt}], "stream": False},
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        if response.status_code == 200:
            return response.json()["message"]["content"]
        return "Could not explain the code."
    except:
        return "Error explaining clipboard code."

# --- QUICK MATH & CONVERSIONS ---
def quick_math(expression):
    """Calculate math expression or do conversions"""
    try:
        # Currency conversion rates (approximate)
        currency_rates = {
            'usd_to_pkr': 278, 'pkr_to_usd': 1/278,
            'usd_to_inr': 83, 'inr_to_usd': 1/83,
            'usd_to_eur': 0.92, 'eur_to_usd': 1/0.92,
            'usd_to_gbp': 0.79, 'gbp_to_usd': 1/0.79,
        }
        
        expr = expression.lower()
        
        # Currency conversion
        import re
        currency_match = re.search(r'(\d+(?:\.\d+)?)\s*(usd|pkr|inr|eur|gbp)\s*(?:to|in)\s*(usd|pkr|inr|eur|gbp)', expr)
        if currency_match:
            amount = float(currency_match.group(1))
            from_curr = currency_match.group(2)
            to_curr = currency_match.group(3)
            
            # Convert via USD
            if from_curr == 'usd':
                usd_amount = amount
            else:
                usd_amount = amount * currency_rates.get(f'{from_curr}_to_usd', 1)
            
            if to_curr == 'usd':
                result = usd_amount
            else:
                result = usd_amount * currency_rates.get(f'usd_to_{to_curr}', 1)
            
            return f"{amount} {from_curr.upper()} = {result:.2f} {to_curr.upper()}"
        
        # Percentage calculation
        percent_match = re.search(r'(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)', expr)
        if percent_match:
            percent = float(percent_match.group(1))
            value = float(percent_match.group(2))
            result = (percent / 100) * value
            return f"{percent}% of {value} = {result}"
        
        # Unit conversions
        if 'km to mile' in expr or 'kilometers to miles' in expr:
            num = float(re.search(r'(\d+(?:\.\d+)?)', expr).group(1))
            return f"{num} km = {num * 0.621371:.2f} miles"
        if 'mile to km' in expr or 'miles to km' in expr:
            num = float(re.search(r'(\d+(?:\.\d+)?)', expr).group(1))
            return f"{num} miles = {num * 1.60934:.2f} km"
        if 'celsius to fahrenheit' in expr or 'c to f' in expr:
            num = float(re.search(r'(\d+(?:\.\d+)?)', expr).group(1))
            return f"{num}°C = {(num * 9/5) + 32:.1f}°F"
        if 'fahrenheit to celsius' in expr or 'f to c' in expr:
            num = float(re.search(r'(\d+(?:\.\d+)?)', expr).group(1))
            return f"{num}°F = {(num - 32) * 5/9:.1f}°C"
        
        # Basic math
        safe_expr = re.sub(r'[^\d\+\-\*\/\.\(\)\s]', '', expression)
        if safe_expr.strip():
            result = eval(safe_expr)
            return f"{expression} = {result}"
        
        return "I couldn't understand that calculation."
    except Exception as e:
        return f"Calculation error: {e}"

# --- PASSWORD GENERATOR ---
def generate_password(length=16, include_symbols=True):
    """Generate a strong password"""
    import random
    import string
    
    chars = string.ascii_letters + string.digits
    if include_symbols:
        chars += "!@#$%^&*()_+-=[]{}|"
    
    # Ensure at least one of each type
    password = [
        random.choice(string.ascii_uppercase),
        random.choice(string.ascii_lowercase),
        random.choice(string.digits),
    ]
    if include_symbols:
        password.append(random.choice("!@#$%^&*"))
    
    # Fill the rest
    password.extend(random.choice(chars) for _ in range(length - len(password)))
    random.shuffle(password)
    
    return ''.join(password)

# --- POMODORO TIMER ---
pomodoro_active = False
pomodoro_thread = None
pomodoro_started_at = 0.0  # read by the GUI to show the countdown
pomodoro_work_minutes = 25
pomodoro_break_minutes = 5

pomodoro_paused = False
pomodoro_phase = "Focus"
pomodoro_left = 0        # seconds left when the clock was last set
_pomodoro_run = 0        # a new number ends the previous timer thread

def pomodoro_remaining():
    return max(0, pomodoro_left - (0 if pomodoro_paused else time.time() - pomodoro_started_at))

def start_pomodoro(work_minutes=25, break_minutes=5):
    """Start a focus timer: work_minutes of focus, then a break. Phase changes are announced."""
    global pomodoro_active, pomodoro_started_at, pomodoro_work_minutes, pomodoro_break_minutes
    global pomodoro_paused, pomodoro_phase, pomodoro_left, _pomodoro_run
    if pomodoro_active:
        return "Pomodoro is already running. Say 'stop pomodoro' to cancel."
    pomodoro_work_minutes, pomodoro_break_minutes = work_minutes, break_minutes
    pomodoro_paused, pomodoro_phase, pomodoro_left = False, "Focus", work_minutes * 60
    pomodoro_started_at = time.time()
    pomodoro_active = True
    _pomodoro_run += 1
    run = _pomodoro_run

    def cycle():
        global pomodoro_active, pomodoro_phase, pomodoro_left, pomodoro_started_at
        while pomodoro_active and run == _pomodoro_run:
            if pomodoro_remaining() > 0:
                time.sleep(0.5)
            elif pomodoro_phase == "Focus":
                pomodoro_phase, pomodoro_left, pomodoro_started_at = "Break", pomodoro_break_minutes * 60, time.time()
                speak("Work phase complete! Time for a break.", force_voice=True)
            else:
                pomodoro_active = False
                speak("Break over! Ready to focus again?", force_voice=True)

    threading.Thread(target=cycle, daemon=True).start()
    print(f"[Pomodoro] Started: {work_minutes} min focus, {break_minutes} min break")
    return f"Pomodoro started! {work_minutes} minutes of focus, then a {break_minutes} minute break."

def pause_pomodoro():
    global pomodoro_paused, pomodoro_left
    if not pomodoro_active:
        return "No pomodoro timer running."
    if not pomodoro_paused:
        pomodoro_left = pomodoro_remaining()
        pomodoro_paused = True
    return "Pomodoro paused."

def resume_pomodoro():
    global pomodoro_paused, pomodoro_started_at
    if not pomodoro_active:
        return "No pomodoro timer running."
    if pomodoro_paused:
        pomodoro_started_at = time.time()
        pomodoro_paused = False
    return "Pomodoro resumed."

def pomodoro_status():
    if not pomodoro_active:
        return "No pomodoro timer running."
    left = round(pomodoro_remaining())
    return f"{left // 60} minutes and {left % 60} seconds of {pomodoro_phase.lower()} left{', paused' if pomodoro_paused else ''}."

def stop_pomodoro():
    """Stop the pomodoro timer"""
    global pomodoro_active, pomodoro_paused
    if pomodoro_active:
        pomodoro_active = pomodoro_paused = False
        return "Pomodoro timer stopped."
    return "No pomodoro timer running."

# --- DICTATION MODE ---
dictation_mode = False

def start_dictation():
    """Start dictation mode - types everything spoken"""
    global dictation_mode
    dictation_mode = True
    return "Dictation mode started. I'll type everything you say. Say 'stop dictation' to end."

def stop_dictation():
    """Stop dictation mode"""
    global dictation_mode
    dictation_mode = False
    return "Dictation mode stopped."

def type_text(text):
    """Type text using pyautogui"""
    try:
        import pyperclip
        pyperclip.copy(text)
        pyautogui.hotkey('ctrl', 'v')
        return True
    except:
        try:
            pyautogui.typewrite(text, interval=0.02)
            return True
        except:
            return False

# --- PROCESS MONITOR ---
def get_running_processes():
    """Get list of running processes by memory usage"""
    try:
        import psutil
        processes = []
        for proc in psutil.process_iter(['name', 'memory_percent', 'cpu_percent']):
            try:
                info = proc.info
                if info['memory_percent'] and info['memory_percent'] > 0.1:
                    processes.append({
                        'name': info['name'],
                        'memory': info['memory_percent'],
                        'cpu': info['cpu_percent']
                    })
            except:
                pass
        
        # Sort by memory usage
        processes.sort(key=lambda x: x['memory'], reverse=True)
        return processes[:10]  # Top 10
    except ImportError:
        return None

def kill_process(process_name):
    """Kill a process by name"""
    try:
        import psutil
        killed = False
        for proc in psutil.process_iter(['name']):
            if process_name.lower() in proc.info['name'].lower():
                proc.kill()
                killed = True
        return killed
    except:
        return False

def get_system_health():
    """Get comprehensive system health info"""
    try:
        import psutil
        
        # CPU
        cpu_percent = psutil.cpu_percent(interval=1)
        
        # Memory
        mem = psutil.virtual_memory()
        mem_used = mem.used / (1024**3)
        mem_total = mem.total / (1024**3)
        mem_percent = mem.percent
        
        # Disk
        disk = psutil.disk_usage('C:')
        disk_free = disk.free / (1024**3)
        disk_total = disk.total / (1024**3)
        disk_percent = disk.percent
        
        # Battery
        battery = psutil.sensors_battery()
        battery_info = ""
        if battery:
            battery_info = f"Battery: {battery.percent}%{'charging' if battery.power_plugged else ''}. "
        
        return f"{battery_info}CPU: {cpu_percent}%. RAM: {mem_percent}% ({mem_used:.1f}/{mem_total:.1f} GB). Disk C: {disk_percent}% used ({disk_free:.0f} GB free)."
    except ImportError:
        return "Install psutil for system health: pip install psutil"
    except Exception as e:
        return f"Error getting system health: {e}"

# --- MEMORY SYSTEM (Knowledge Base) ---
def load_memory():
    """Remembered facts: {key: {'value', 'timestamp'}}"""
    return vault().facts()

def remember_fact(key, value):
    """Remember a fact"""
    vault().set_fact(key, value)
    return f"I'll remember that {key} is {value}."

def recall_fact(key):
    """Recall a remembered fact"""
    fact = vault().facts().get(key.strip().lower())
    return fact['value'] if fact else None

def forget_fact(key):
    """Forget a fact"""
    if vault().delete_fact(key):
        return f"I've forgotten about {key}."
    return f"I don't have anything stored about {key}."

def list_memories():
    """List all remembered facts"""
    memory = load_memory()
    if not memory:
        return "I don't have any memories stored yet."
    
    facts = [f"- {k}: {v['value']}" for k, v in memory.items()]
    return "Here's what I remember:\n" + "\n".join(facts[:20])

# --- CLIPBOARD HISTORY ---
clipboard_history = []
MAX_CLIPBOARD_HISTORY = 50

def add_to_clipboard_history(text):
    """Add text to clipboard history"""
    global clipboard_history
    if text and text not in [h['text'] for h in clipboard_history[-5:]]:
        clipboard_history.append({
            'text': text[:500],  # Limit size
            'timestamp': datetime.datetime.now().isoformat()
        })
        # Keep only last MAX entries
        clipboard_history = clipboard_history[-MAX_CLIPBOARD_HISTORY:]

def get_clipboard_history():
    """Get recent clipboard history"""
    if not clipboard_history:
        return "No clipboard history yet."
    
    recent = clipboard_history[-10:]
    result = "Recent clipboard items:\n"
    for i, item in enumerate(reversed(recent), 1):
        preview = item['text'][:50] + "..." if len(item['text']) > 50 else item['text']
        result += f"{i}. {preview}\n"
    return result

# --- FILE SEARCH ---
def search_files(query, search_dirs=None):
    """Search for files by name"""
    if search_dirs is None:
        search_dirs = [
            os.path.expanduser("~\\Documents"),
            os.path.expanduser("~\\Desktop"),
            os.path.expanduser("~\\Downloads"),
        ]
    
    results = []
    query_lower = query.lower()
    
    for search_dir in search_dirs:
        if not os.path.exists(search_dir):
            continue
        try:
            for root, dirs, files in os.walk(search_dir):
                # Skip hidden and system folders
                dirs[:] = [d for d in dirs if not d.startswith('.')]
                
                for file in files:
                    if query_lower in file.lower():
                        results.append(os.path.join(root, file))
                        if len(results) >= 10:
                            return results
        except:
            pass
    
    return results

# --- CONVERSATION EXPORT ---
def export_conversation(workspace_path, fmt="md", passphrase=None):
    """Export the conversation history as Markdown, JSON or an encrypted file.
    Returns (True, file name) or (False, reason)."""
    history = load_history()
    if not history:
        return False, "No conversation history to export."
    try:
        now = datetime.datetime.now()
        text = chaos_tools.transcript(history, fmt, now.strftime('%Y-%m-%d %H:%M:%S'))
        data = chaos_tools.encrypt_text(text, passphrase) if passphrase else text.encode('utf-8')
        filename = f"conversation_{now.strftime('%Y%m%d_%H%M%S')}.{'chaos' if passphrase else fmt}"
        with open(os.path.join(workspace_path, filename), 'wb') as f:
            f.write(data)
        return True, filename
    except Exception as e:
        return False, str(e)

# --- GLOBAL HOTKEY ---
hotkey_listener = None

def setup_global_hotkey():
    """Setup global hotkey (Win+Shift+C) to activate CHAOS"""
    try:
        import keyboard
        
        def on_hotkey():
            print("\n[Hotkey activated! Listening...]")
            # Play a sound or visual indicator
            speak("Yes?", allow_interrupt=False)
        
        keyboard.add_hotkey('win+shift+c', on_hotkey)
        print("[Global hotkey registered: Win+Shift+C]")
        return True
    except ImportError:
        print("[Hotkey not available - install 'keyboard' package]")
        return False
    except Exception as e:
        print(f"[Hotkey setup failed: {e}]")
        return False

# --- SCREEN RECORDING ---
screen_recording = False
screen_recording_thread = None
screen_recording_path = None

def start_screen_recording(workspace_path, duration=None):
    """Start recording the screen"""
    global screen_recording, screen_recording_thread, screen_recording_path
    
    if screen_recording:
        return "Already recording. Say 'stop recording' to stop."
    
    def record_screen():
        global screen_recording, screen_recording_path
        
        try:
            import cv2
            import numpy as np
            
            # Try mss for faster capture, fallback to pyautogui
            try:
                import mss
                use_mss = True
            except ImportError:
                use_mss = False
            
            # Setup output file
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"recording_{timestamp}.mp4"
            recordings_dir = os.path.join(workspace_path, "recordings")
            os.makedirs(recordings_dir, exist_ok=True)
            screen_recording_path = os.path.join(recordings_dir, filename)
            
            # Get screen size
            if use_mss:
                with mss.mss() as sct:
                    monitor = sct.monitors[1]
                    width = monitor["width"]
                    height = monitor["height"]
            else:
                screen = pyautogui.screenshot()
                width, height = screen.size
            
            # Setup video writer
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            fps = 10  # Lower FPS for smaller files and less CPU usage
            out = cv2.VideoWriter(screen_recording_path, fourcc, fps, (width, height))
            
            print(f"[Recording started: {screen_recording_path}]")
            start_time = time.time()
            frame_duration = 1.0 / fps
            
            while screen_recording:
                frame_start = time.time()
                
                # Capture screen
                if use_mss:
                    with mss.mss() as sct:
                        img = sct.grab(sct.monitors[1])
                        frame = np.array(img)
                        frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
                else:
                    screenshot = pyautogui.screenshot()
                    frame = np.array(screenshot)
                    frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
                
                out.write(frame)
                
                # Check duration limit
                if duration and (time.time() - start_time) >= duration:
                    break
                
                # Maintain FPS
                elapsed = time.time() - frame_start
                if elapsed < frame_duration:
                    time.sleep(frame_duration - elapsed)
            
            out.release()
            recording_duration = time.time() - start_time
            print(f"[Recording stopped: {recording_duration:.1f} seconds saved to {filename}]")
            screen_recording = False
            
            # Announce completion
            speak(f"Recording saved. {recording_duration:.0f} seconds captured.", force_voice=True)
            
        except ImportError as e:
            print(f"[Recording requires opencv-python: pip install opencv-python]")
            screen_recording = False
        except Exception as e:
            print(f"[Recording error: {e}]")
            screen_recording = False
    
    screen_recording = True
    screen_recording_thread = threading.Thread(target=record_screen, daemon=True)
    screen_recording_thread.start()
    
    if duration:
        return f"Recording screen for {duration} seconds..."
    return "Recording screen. Say 'stop recording' when done."

def stop_screen_recording():
    """Stop screen recording"""
    global screen_recording
    
    if not screen_recording:
        return "Not currently recording."
    
    screen_recording = False
    return "Stopping recording..."

# --- WAKE WORD DETECTION ---
wake_word_active = False
wake_word_thread = None
WAKE_WORDS = ['hey chaos', 'chaos', 'hey kaos', 'kaos', 'chaos activate', 'hey chaos activate']

def wake_word_listener():
    """Background thread that listens for wake word"""
    global wake_word_active, is_awake
    
    print("[Wake Word] Listening for 'Hey CHAOS'...")
    
    r = sr.Recognizer()
    r.energy_threshold = cached_energy_threshold if cached_energy_threshold else 2500
    r.dynamic_energy_threshold = False
    r.pause_threshold = 0.5  # Quick detection
    r.phrase_threshold = 0.1
    
    while wake_word_active:
        try:
            with sr.Microphone() as source:
                # Listen for short phrases (wake word detection)
                try:
                    audio = r.listen(source, timeout=2, phrase_time_limit=3)
                except sr.WaitTimeoutError:
                    continue
                
                # Try to recognize (locally, with Whisper)
                try:
                    text, _ = transcribe_local(audio, language='en')
                    text = text.lower()

                    # Check for wake word
                    if any(wake in text for wake in WAKE_WORDS):
                        print(f"[Wake Word] Detected: '{text}'")
                        is_awake = True
                        speak("Yes, I'm here.", allow_interrupt=False, force_voice=True)
                        # Brief pause before main loop takes over
                        time.sleep(0.5)

                except Exception as e:
                    print(f"[Wake Word] Local recognition error: {e}")
                    time.sleep(1)  # wait before retry
                    
        except Exception as e:
            time.sleep(0.5)
    
    print("[Wake Word] Listener stopped.")

def start_wake_word_detection():
    """Start always-listening wake word detection"""
    global wake_word_active, wake_word_thread
    
    if wake_word_active:
        return "Wake word detection is already active."
    
    wake_word_active = True
    wake_word_thread = threading.Thread(target=wake_word_listener, daemon=True)
    wake_word_thread.start()
    
    return "Wake word detection enabled. Say 'Hey CHAOS' anytime to wake me up."

def stop_wake_word_detection():
    """Stop wake word detection"""
    global wake_word_active
    
    if not wake_word_active:
        return "Wake word detection is not active."
    
    wake_word_active = False
    return "Wake word detection disabled."

# ==================== PHASE 6 FEATURE FUNCTIONS (EVEN MORE!) ====================

# --- JOKES & FUN ---
JOKES = [
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "A SQL query walks into a bar, walks up to two tables and asks, 'Can I join you?'",
    "Why do Java developers wear glasses? Because they don't C#!",
    "There are only 10 types of people in the world: those who understand binary and those who don't.",
    "A programmer's wife tells him: 'Go to the store and buy a loaf of bread. If they have eggs, buy a dozen.' He returns with 12 loaves of bread.",
    "Why did the developer go broke? Because he used up all his cache!",
    "I would tell you a UDP joke, but you might not get it.",
    "Why do programmers hate nature? It has too many bugs!",
    "['hip', 'hip'] - a hip hop array!",
    "I'm not lazy, I'm just on energy-saving mode.",
    "Why was the computer cold? It left its Windows open!",
    "There's no place like 127.0.0.1",
    "Console.log('Hello World') - the programmer's first words",
    "I don't always test my code, but when I do, I do it in production.",
    "99 little bugs in the code, 99 little bugs... Take one down, patch it around... 127 little bugs in the code.",
]

def tell_joke():
    """Tell a random joke"""
    import random
    return random.choice(JOKES)

# --- WIKIPEDIA QUICK LOOKUP ---
def wikipedia_summary(topic):
    """Get a quick summary from Wikipedia"""
    if not online_allowed("Wikipedia"):
        return OFFLINE_BLOCK_MESSAGE
    try:
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{topic.replace(' ', '_')}"
        response = requests.get(url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            return data.get('extract', 'No summary found.')[:500]
        return f"Couldn't find information about {topic}."
    except:
        return f"Error looking up {topic}."

# --- REMINDER SYSTEM ---
def add_reminder(message, due):
    """Save a reminder; the reminder loop says it aloud when it is due."""
    return vault().add_item("reminder", message, due_at=due.isoformat(timespec='seconds'))

def set_reminder(message, minutes):
    """Set a reminder that triggers after X minutes"""
    add_reminder(message, datetime.datetime.now() + datetime.timedelta(minutes=minutes))
    return f"Reminder set for {minutes} minutes from now: {message}"

_reminder_loop_on = False

def start_reminder_loop():
    """Watch the saved reminders. Ones that came due while CHAOS was closed are said at the next start."""
    global _reminder_loop_on
    if _reminder_loop_on:
        return
    _reminder_loop_on = True

    def loop():
        while _reminder_loop_on:
            try:
                now = datetime.datetime.now()
                for r in vault().items("reminder"):
                    if not r["done"] and r["due_at"] and r["due_at"] <= now.isoformat():
                        vault().update_item(r["id"], done=True)
                        late = (now - datetime.datetime.fromisoformat(r["due_at"])).total_seconds() > 120
                        print(f"[REMINDER] {r['title']}")
                        speak(f"{'Missed reminder' if late else 'Reminder'}: {r['title']}", force_voice=True)
                        ui("refresh")
            except Exception as e:
                print(f"[Reminder error: {e}]")
            time.sleep(1)
    threading.Thread(target=loop, daemon=True, name="chaos-reminders").start()

def list_reminders():
    """List the reminders that are still to come"""
    rows = sorted((r for r in vault().items("reminder") if not r["done"]), key=lambda r: r["due_at"])
    if not rows:
        return "No reminders set."
    return "Your reminders:\n" + "\n".join(
        f"{i}. {r['title']} ({datetime.datetime.fromisoformat(r['due_at']).strftime('%d %b, %I:%M %p')})" for i, r in enumerate(rows, 1))

# --- TODO LIST ---
def load_todos():
    return [{"id": t["id"], "task": t["title"], "done": t["done"], "priority": t["priority"], "created": t["created"]}
            for t in vault().items("task")]

def add_todo(task):
    """Add a new todo item"""
    vault().add_item("task", task)
    return f"Added to your list: {task}"

def list_todos():
    """List all todos"""
    todos = load_todos()
    if not todos:
        return "Your todo list is empty!"
    return "Your todo list:\n" + "\n".join(
        f"{'✓' if t['done'] else '○'} {i}. {t['task']}{' (high priority)' if t['priority'] == 'high' else ''}" for i, t in enumerate(todos, 1))

def complete_todo(index):
    """Mark a todo as complete"""
    todos = load_todos()
    if 0 < index <= len(todos):
        vault().update_item(todos[index - 1]["id"], done=True)
        return f"Completed: {todos[index - 1]['task']}"
    return "Invalid todo number."

def clear_todos():
    """Clear completed todos"""
    for t in load_todos():
        if t["done"]:
            vault().delete_item(t["id"])
    return "Cleared completed tasks."

# --- QR CODE ---
def generate_qr_code(text, workspace_path):
    """Generate a QR code from text"""
    try:
        import qrcode
        
        qr_dir = os.path.join(workspace_path, "qrcodes")
        os.makedirs(qr_dir, exist_ok=True)
        
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"qr_{timestamp}.png"
        filepath = os.path.join(qr_dir, filename)
        
        qr = qrcode.make(text)
        qr.save(filepath)
        
        return True, filename, filepath
    except ImportError:
        return False, "Install qrcode: pip install qrcode", None
    except Exception as e:
        return False, str(e), None

# --- INTERNET SPEED TEST ---
def internet_speed_test():
    """Quick internet speed test using a download test"""
    if not online_allowed("speed test"):
        return OFFLINE_BLOCK_MESSAGE
    try:
        import urllib.request
        
        # Download a small file to test speed
        url = "http://speedtest.tele2.net/1MB.zip"
        start_time = time.time()
        
        response = urllib.request.urlopen(url, timeout=30)
        data = response.read()
        
        end_time = time.time()
        duration = end_time - start_time
        size_mb = len(data) / (1024 * 1024)
        speed_mbps = (size_mb * 8) / duration
        
        return f"Download speed: approximately {speed_mbps:.1f} Mbps"
    except Exception as e:
        return f"Speed test failed: {e}"

# --- MOTIVATION & QUOTES ---
MOTIVATIONAL_QUOTES = [
    "The only way to do great work is to love what you do. - Steve Jobs",
    "Code is like humor. When you have to explain it, it's bad. - Cory House",
    "First, solve the problem. Then, write the code. - John Johnson",
    "The best error message is the one that never shows up. - Thomas Fuchs",
    "Make it work, make it right, make it fast. - Kent Beck",
    "Any fool can write code that a computer can understand. Good programmers write code that humans can understand. - Martin Fowler",
    "The only way to learn a new programming language is by writing programs in it. - Dennis Ritchie",
    "Believe you can and you're halfway there. - Theodore Roosevelt",
    "The future belongs to those who believe in the beauty of their dreams. - Eleanor Roosevelt",
    "Success is not final, failure is not fatal: it is the courage to continue that counts. - Winston Churchill",
    "Don't watch the clock; do what it does. Keep going. - Sam Levenson",
    "The secret of getting ahead is getting started. - Mark Twain",
    "You are never too old to set another goal or to dream a new dream. - C.S. Lewis",
]

def get_motivation():
    """Get a random motivational quote"""
    import random
    return random.choice(MOTIVATIONAL_QUOTES)

# --- RANDOM PICKER ---
def random_pick(options):
    """Pick a random option from a list"""
    import random
    items = [x.strip() for x in options.split(',') if x.strip()]
    if not items:
        return "Give me some options separated by commas!"
    return f"I choose: {random.choice(items)}"

def random_number(min_val=1, max_val=100):
    """Generate a random number"""
    import random
    return f"Random number: {random.randint(min_val, max_val)}"

def flip_coin():
    """Flip a coin"""
    import random
    return "Heads!" if random.choice([True, False]) else "Tails!"

def roll_dice(sides=6):
    """Roll a dice"""
    import random
    return f"You rolled a {random.randint(1, sides)}!"

# --- WINDOW SNAPPING ---
def snap_window(direction):
    """Snap the active window to a position"""
    try:
        if direction == 'left':
            pyautogui.hotkey('win', 'left')
            return "Window snapped left."
        elif direction == 'right':
            pyautogui.hotkey('win', 'right')
            return "Window snapped right."
        elif direction == 'maximize' or direction == 'up':
            pyautogui.hotkey('win', 'up')
            return "Window maximized."
        elif direction == 'minimize' or direction == 'down':
            pyautogui.hotkey('win', 'down')
            return "Window minimized."
        elif direction == 'center':
            pyautogui.hotkey('win', 'up')
            pyautogui.hotkey('win', 'down')
            return "Window centered."
        return "Unknown direction. Use left, right, up, or down."
    except:
        return "Couldn't snap window."

# --- DARK MODE TOGGLE ---
def toggle_dark_mode():
    """Toggle Windows dark mode"""
    try:
        import winreg
        key_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_ALL_ACCESS)
        
        # Get current value
        apps_theme = winreg.QueryValueEx(key, "AppsUseLightTheme")[0]
        
        # Toggle
        new_value = 0 if apps_theme == 1 else 1
        winreg.SetValueEx(key, "AppsUseLightTheme", 0, winreg.REG_DWORD, new_value)
        winreg.SetValueEx(key, "SystemUsesLightTheme", 0, winreg.REG_DWORD, new_value)
        winreg.CloseKey(key)
        
        return "Dark mode enabled." if new_value == 0 else "Light mode enabled."
    except:
        return "Couldn't toggle dark mode."

# --- SYSTEM CLEANUP ---
def empty_recycle_bin():
    """Empty the recycle bin (only called after the user confirmed)"""
    result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x0007)
    # Windows also reports an error when the bin was already empty
    return "Recycle Bin emptied." if result == 0 else "The Recycle Bin was already empty, or Windows refused."

def clear_temp_files(temp_path=None, older_than_hours=24):
    """Delete old items in the temp folder (only called after the user confirmed).
    Newer ones are kept: open programs may still need them."""
    temp_path = temp_path or tempfile.gettempdir()
    limit, count = time.time() - older_than_hours * 3600, 0
    for item in os.listdir(temp_path):
        path = os.path.join(temp_path, item)
        try:
            if os.path.isfile(path) or os.path.islink(path):
                if os.path.getmtime(path) < limit:
                    os.remove(path)
                    count += 1
            elif newest_change(path) < limit:
                shutil.rmtree(path)
                count += 1
        except OSError:
            pass  # in use or protected
    return f"Cleared {count} temporary items older than a day."

def newest_change(folder):
    """Time of the latest change anywhere in a folder."""
    newest = os.path.getmtime(folder)
    for base, dirs, files in os.walk(folder):
        for name in dirs + files:
            newest = max(newest, os.lstat(os.path.join(base, name)).st_mtime)
    return newest

# --- IP ADDRESS ---
def get_ip_address():
    """Get local IP address (and public IP when online lookups are allowed)"""
    try:
        # Local IP (no network request)
        import socket
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)

        # Public IP needs an outside service
        if not online_allowed("public IP lookup"):
            return f"Local IP: {local_ip}. Public IP lookup is off in offline mode."
        public_ip = requests.get('https://api.ipify.org', timeout=5).text

        return f"Public IP: {public_ip}, Local IP: {local_ip}"
    except:
        return "Couldn't get IP address."

# --- STOPWATCH ---
stopwatch_start = None
stopwatch_running = False

def start_stopwatch():
    """Start a stopwatch"""
    global stopwatch_start, stopwatch_running
    stopwatch_start = time.time()
    stopwatch_running = True
    return "Stopwatch started!"

def stop_stopwatch():
    """Stop the stopwatch and get elapsed time"""
    global stopwatch_running
    if not stopwatch_running:
        return "Stopwatch not running."
    
    elapsed = time.time() - stopwatch_start
    stopwatch_running = False
    
    minutes = int(elapsed // 60)
    seconds = elapsed % 60
    
    if minutes > 0:
        return f"Time: {minutes} minutes and {seconds:.1f} seconds"
    return f"Time: {seconds:.1f} seconds"

# --- HABIT TRACKER ---
def track_habit(habit_name):
    """Mark a habit as done for today (counts once per date)"""
    added, current, best = vault().track_habit(habit_name)
    days = f"{current} day{'s' if current != 1 else ''}"
    return f"Habit '{habit_name}' tracked! Streak: {days}, best {best}." if added else f"You already tracked '{habit_name}' today! Streak: {days}."

def get_habit_stats():
    """Get all habit statistics"""
    habits = vault().habits()
    if not habits:
        return "No habits tracked yet. Say 'track habit [name]' to start!"
    return "Your habits:\n" + "\n".join(f"- {h['name']}: {h['current']} day streak, best {h['best']}" for h in habits)

# ==================== END PHASE 6 FUNCTIONS ====================

# ==================== INTERACTIVE MENU & TYPE MODE ====================

PERSONALITY_OPTIONS = [
    ("butler", "British Butler - Formal and sophisticated"),
    ("jarvis", "JARVIS - American AI assistant style"),
    ("friday", "FRIDAY - Female AI assistant"),
    ("egirl", "E-Girl - Cute and playful"),
    ("wizard", "Wizard - Mysterious and wise"),
    ("narrator", "Narrator - Storytelling voice"),
    ("professional", "Professional - Business formal"),
    ("casual", "Casual - Friendly and relaxed"),
    ("pirate", "Pirate - Yarr matey!"),
    ("robot", "Robot - Cold and mechanical"),
]

def show_settings_menu():
    """Display interactive settings menu"""
    global current_voice, type_input_mode, voice_mode, ollama_enabled
    
    while True:
        print("\n" + "=" * 60)
        print("  🎛️  CHAOS SETTINGS MENU")
        print("=" * 60)
        print("  1. Change Voice/Personality")
        print("  2. Toggle Input Mode (Voice/Type)")
        print("  3. Toggle Output Mode (Voice/Text)")
        print(f"  4. Toggle AI Brain (Ollama) [{'ON' if ollama_enabled else 'OFF'}]")
        print("  5. View All Available Voices")
        print("  6. View All CHAOS Features")
        print("  7. View Conversation History")
        print("  8. Clear Conversation History")
        print("  9. Back to CHAOS")
        print("=" * 60)
        
        choice = input("Enter choice (1-9): ").strip()
        
        if choice == '1':
            # Voice personality submenu
            print("\n" + "-" * 40)
            print("  🎤 SELECT PERSONALITY")
            print("-" * 40)
            for i, (key, desc) in enumerate(PERSONALITY_OPTIONS, 1):
                print(f"  {i}. {desc}")
            print("-" * 40)
            
            voice_choice = input("Enter number (1-10): ").strip()
            try:
                idx = int(voice_choice) - 1
                if 0 <= idx < len(PERSONALITY_OPTIONS):
                    voice_key = PERSONALITY_OPTIONS[idx][0]
                    current_voice = VOICE_MAP[voice_key]
                    print(f"✓ Voice changed to {PERSONALITY_OPTIONS[idx][1]}")
                    speak("Voice updated. How do I sound now?", force_voice=True)
                else:
                    print("Invalid choice.")
            except ValueError:
                print("Please enter a number.")
        
        elif choice == '2':
            # Toggle input mode
            type_input_mode = not type_input_mode
            mode = "TYPE MODE" if type_input_mode else "VOICE MODE"
            print(f"✓ Input mode set to: {mode}")
            if type_input_mode:
                print("  (Type your commands, press Enter to submit)")
            else:
                print("  (Speak your commands)")
        
        elif choice == '3':
            # Toggle output mode
            voice_mode = not voice_mode
            mode = "VOICE" if voice_mode else "TEXT ONLY"
            print(f"✓ Output mode set to: {mode}")

        elif choice == '4':
            # Toggle Ollama
            ollama_enabled = not ollama_enabled
            status = "ENABLED" if ollama_enabled else "DISABLED"
            print(f"✓ AI Brain (Ollama) is now {status}")
            if ollama_enabled:
                print("  (CHAOS will consult AI for complex questions)")
                speak("AI brain connected. I can now answer complex questions.", force_voice=True)
            else:
                print("  (CHAOS will only respond to basic commands)")
                speak("AI brain disconnected. I will only perform system commands now.", force_voice=True)
        
        elif choice == '5':
            # List all voices
            print("\n" + "-" * 40)
            print("  📢 ALL AVAILABLE VOICES")
            print("-" * 40)
            voice_list = list(VOICE_MAP.keys())
            for i in range(0, len(voice_list), 5):
                row = voice_list[i:i+5]
                print("  " + ", ".join(row))
            print("-" * 40)
            input("Press Enter to continue...")
        
        elif choice == '6':
            # Show all features
            print("\n" + "=" * 60)
            print("  📋 ALL CHAOS FEATURES")
            print("=" * 60)
            print("\n  🎤 VOICE & INPUT:")
            print("    • 'type mode' / 'voice mode' - Switch input method")
            print("    • 'text mode' - Disable voice output")
            print("    • 'switch to [voice]' - Change personality (butler, jarvis, egirl...)")
            print("    • 'enable wake word' - 'Hey CHAOS' always listening")
            print("\n  🧠 SMART CLIPBOARD:")
            print("    • 'summarize clipboard' - AI summary of copied text")
            print("    • 'translate clipboard to [language]' - Translate copied text")
            print("    • 'explain this code' - Explain copied code")
            print("\n  💡 KNOWLEDGE & MEMORY:")
            print("    • 'remember my [X] is [Y]' - Store facts")
            print("    • 'what is my [X]?' - Recall stored facts")
            print("    • 'wikipedia [topic]' - Quick wiki lookup")
            print("    • Ask any question - AI-powered answers")
            print("\n  ⏰ PRODUCTIVITY:")
            print("    • 'start pomodoro' - 25 min focus timer")
            print("    • 'remind me to [X] in [Y] minutes' - Set reminder")
            print("    • 'add task [X]' / 'show todos' - Todo list")
            print("    • 'start dictation' - Voice-to-typing")
            print("    • 'start stopwatch' / 'stop stopwatch' - Timer")
            print("\n  🎲 FUN & RANDOM:")
            print("    • 'tell me a joke' - Programmer jokes")
            print("    • 'motivate me' - Inspirational quotes")
            print("    • 'flip a coin' / 'roll a dice' - Random picks")
            print("    • 'pick one from [X, Y, Z]' - Random choice")
            print("\n  🖥️ SYSTEM CONTROL:")
            print("    • 'system health' - CPU, RAM, disk status")
            print("    • 'running processes' / 'kill [app]' - Process manager")
            print("    • 'generate password' - Strong password")
            print("    • 'my ip' - Show IP address")
            print("    • 'speed test' - Internet speed")
            print("    • 'dark mode' / 'light mode' - Toggle theme")
            print("    • 'empty recycle bin' / 'clear temp files' - Cleanup")
            print("\n  📹 SCREEN & FILES:")
            print("    • 'scan screen' / 'enable true sight' - Screen analysis")
            print("    • 'screenshot' - Take screenshot")
            print("    • 'record my screen' - Screen recording (MP4)")
            print("    • 'find file [name]' - Search files")
            print("    • 'generate qr code for [text]' - Create QR")
            print("\n  💬 APPS & WEB:")
            print("    • 'open [app]' - Launch applications")
            print("    • 'open youtube/google' - Open websites")
            print("    • 'search [query]' - Google search")
            print("    • 'play/pause/next song' - Media control")
            print("\n  📊 HABITS & TRACKING:")
            print("    • 'track habit [name]' - Log daily habit")
            print("    • 'my habits' - View habit streaks")
            print("    • 'export conversation' - Save chat to file")
            print("-" * 60)
            input("Press Enter to continue...")
        
        elif choice == '7':
            # View conversation history (stored in the local database)
            history = load_history(limit=30)
            if history:
                print(f"\n📂 Last {len(history)} messages (stored in {DB_PATH}):")
                for msg in history:
                    who = "You  " if msg['role'] == 'user' else "CHAOS"
                    print(f"  [{msg['timestamp']}] {who}: {msg['content'][:150]}")
            else:
                print("No conversation history yet.")
            input("Press Enter to continue...")

        elif choice == '8':
            # Clear conversation history
            confirm = input("⚠️  Clear ALL conversation history? (yes/no): ").strip().lower()
            if confirm == 'yes':
                try:
                    clear_conversations()
                    print("✓ Conversation history cleared!")
                except Exception as e:
                    print(f"Could not clear history: {e}")
            else:
                print("Cancelled.")
        
        elif choice == '9':
            return
        
        else:
            print("Invalid choice. Enter 1-9.")

def get_typed_input():
    """Get input from keyboard instead of microphone"""
    print("\n[Type your command (or 'menu' for settings, 'voice mode' to switch back)]")
    try:
        user_input = input("You: ").strip()
        if user_input:
            return user_input.lower(), 'en'
        return None, 'en'
    except KeyboardInterrupt:
        return None, 'en'

# ==================== END INTERACTIVE MENU ====================

# ==================== END PHASE 5 FUNCTIONS ====================


def extract_feature_request(query):
    """Extract the actual feature request from the command and resolve pronouns"""
    triggers = [
        'self update', 'upgrade yourself', 'enhance yourself', 'improve yourself',
        'update yourself', 'add feature', 'implement', 'give yourself',
        'ask antigravity to', 'tell antigravity to', 'ask anti gravity to', 'tell anti gravity to',
        'ask antigravity', 'tell antigravity', 'ask anti gravity', 'tell anti gravity',
        'antigravity', 'anti gravity',
        'make yourself', 'learn to', 'learn how to'
    ]
    
    # Sort triggers by length (descending) to match longest first
    triggers.sort(key=len, reverse=True)
    
    request = query
    for trigger in triggers:
        if trigger in query:
            # removing trigger
            request = query.split(trigger, 1)[-1].strip()
            # remove leading 'to ' if present (e.g. "learn how to [to] fly")
            if request.startswith('to '):
                 request = request[3:].strip()
            if request:
                break
    
    # Pronoun resolution - replace "you/yourself" with "CHAOS"
    pronoun_map = {
        ' into you': ' into CHAOS',
        ' to you': ' to CHAOS',
        ' for you': ' for CHAOS',
        'yourself': 'CHAOS',
        ' you ': ' CHAOS ',
        'your ': "CHAOS's ",
    }
    
    for pronoun, replacement in pronoun_map.items():
        request = request.replace(pronoun, replacement)
    
    # Clean up trailing "you" at end of sentence
    if request.endswith(' you'):
        request = request[:-4] + ' CHAOS'
                
    return request if request else None

def type_to_antigravity(prompt):
    """Type the prompt into Antigravity (VS Code)"""
    try:
        # 1. Find VS Code window - try multiple title patterns
        all_windows = gw.getAllWindows()
        vscode_window = None
        
        # Priority order: Antigravity, Visual Studio Code, Code, .py
        for pattern in ['Antigravity', 'Visual Studio Code', 'VS Code', 'Code', '.py']:
            for w in all_windows:
                if pattern.lower() in w.title.lower() and w.title.strip():
                    vscode_window = w
                    break
            if vscode_window:
                break
            
        if not vscode_window:
            print("[Error: VS Code window not found]")
            return False
            
        print(f"[Found window: {vscode_window.title}]")
        
        # 2. Focus the window
        if not vscode_window.isActive:
            try:
                vscode_window.activate()
                time.sleep(0.5) 
            except:
                try:
                    vscode_window.minimize()
                    vscode_window.restore()
                except:
                    pass
                time.sleep(0.5)
        
        # 3. Type text using clipboard for speed and special character support
        import pyperclip
        full_command = f"Antigravity, please {prompt}"
        pyperclip.copy(full_command)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(0.2)
        pyautogui.press('enter')
        
        return True
    except Exception as e:
        print(f"[Error typing to Antigravity: {e}]")
        return False

def analyze_own_code(feature_request):
    """Analyze CHAOS.py and create a smart prompt for Antigravity"""
    try:
        # Read own source code
        script_path = os.path.abspath(__file__)
        with open(script_path, 'r', encoding='utf-8') as f:
            code = f.read()
        
        # Extract function names for context
        import ast
        tree = ast.parse(code)
        functions = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
        
        # Create a smart prompt
        prompt = f"""Please implement the following feature in CHAOS.py:

**Feature Request:** {feature_request}

**Current Functions:** {', '.join(functions[:20])}... (and more)

**Guidelines:**
- Maintain existing code style
- Add new command triggers in process_command()
- Use existing helper functions where possible
- Keep responses short and natural

Please implement this feature."""
        
        return prompt
    except Exception as e:
        return f"Please implement: {feature_request}. (Error analyzing code: {e})"

def read_antigravity_response():
    """Scan the screen and read Antigravity's response"""
    try:
        # Take screenshot and use vision model
        screenshot = pyautogui.screenshot()
        
        # Save to temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix='.png') as f:
            screenshot.save(f.name)
            temp_file = f.name
        
        # Use vision model to read screen
        with open(temp_file, 'rb') as f:
            image_data = base64.b64encode(f.read()).decode('utf-8')
        
        response = requests.post(
            ollama_api_url,
            json={
                "model": ollama_vision_model,
                "messages": [{
                    "role": "user",
                    "content": "Read the text in the VS Code chat panel on the right side of the screen. Summarize what Antigravity is saying.",
                    "images": [image_data]
                }],
                "stream": False
            },
            timeout=60
        )
        
        os.remove(temp_file)
        
        if response.status_code == 200:
            return response.json()['message']['content']
        else:
            return "Could not read the response."
    except Exception as e:
        return f"Error reading response: {e}"

def find_antigravity_window():
    """Find and focus the VS Code window with Antigravity"""
    try:
        all_windows = gw.getAllWindows()
        vscode_window = None
        
        for pattern in ['Antigravity', 'Visual Studio Code', 'VS Code', 'Code']:
            for w in all_windows:
                if pattern.lower() in w.title.lower() and w.title.strip():
                    vscode_window = w
                    break
            if vscode_window:
                break
        
        if vscode_window:
            try:
                vscode_window.activate()
            except:
                vscode_window.minimize()
                vscode_window.restore()
            return True
        return False
    except:
        return False

# ==================== PRIVACY RED-LINES (BR-02, Deliverable 4 Screen 10) ====================
# Sensitive file types CHAOS never creates, reads, moves or deletes, even inside its workspace.
# Each group can be switched off by the Device Owner in Settings > Permissions (all on by default).
REDLINE_RULES = {
    ".SSH-Keys": {"dirs": {".ssh"}, "names": {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "known_hosts", "authorized_keys"},
                  "prefixes": ("id_rsa", "id_ed25519", "id_ecdsa"), "exts": {".pem", ".ppk", ".key", ".pub"}},
    ".Environment-Variables": {"names": {".env"}, "prefixes": (".env.",), "exts": {".env"}},
    ".Local-Credentials": {"names": {"credentials", "credentials.json", ".git-credentials", ".netrc", ".chaos.key", ".npmrc", ".pypirc"},
                           "exts": {".kdbx", ".pfx", ".p12", ".keystore"}},
    ".Browser-History": {"names": {"history", "cookies", "login data", "web data", "places.sqlite", "cookies.sqlite", "logins.json", "key4.db"}},
    ".Temporary-System-Files": {"names": {"thumbs.db", "desktop.ini", "pagefile.sys", "hiberfil.sys", "ntuser.dat"},
                                "prefixes": ("~$",), "exts": {".tmp", ".sys", ".dmp"}},
}

def is_redlined(path):
    """True if a file matches an enabled privacy red-line."""
    rules = setting_get("privacy_redlines") or {}
    name = os.path.basename(path).lower()
    parts = {p.lower() for p in os.path.normpath(path).split(os.sep)}
    ext = os.path.splitext(name)[1]
    for group, r in REDLINE_RULES.items():
        if not rules.get(group, True):
            continue
        if (name in r.get("names", ()) or ext in r.get("exts", ()) or parts & r.get("dirs", set())
                or any(name.startswith(p) for p in r.get("prefixes", ()))):
            return True
    return False

def has_words(query, words):
    """True if the words stand in the query as whole words ('hi' must not match 'this')."""
    words = words.strip()
    if not re.search(r"[a-z]", words):
        return words in query  # symbols such as % or +
    return re.search(r"(?<![a-z])" + re.escape(words) + r"s?(?![a-z])", query) is not None

def process_command(query, history, language='en'):
    """Process a single command and return (response_text, should_exit, was_interrupted, interrupted_query)"""
    global voice_mode, current_language, urdu_mode, current_voice, awaiting_confirmation, pending_antigravity_request, last_context
    import re  # Import here to ensure it's available throughout the function
    
    # Set current language for TTS
    current_language = language
    
    # Exact commands first: safety gate, PIN and lock, tasks, files, internet (chaos_commands.py)
    result = chaos_commands.dispatch(query)
    if result is not None:
        return result
    
    # Resolve "it" / "that" to last_context if applicable
    if last_context and any(has_words(query, x) for x in ['open it', 'show it', 'view it', 'open that', 'show that']):
        # Replace the pronoun with actual path/name
        if os.path.exists(last_context):
            os.startfile(last_context)
            was_interrupted, int_text = speak(f"Opening {os.path.basename(last_context)}")
            return None, False, was_interrupted, int_text
        else:
            was_interrupted, int_text = speak(f"I can't find what you're referring to.")
            return None, False, was_interrupted, int_text
    
    # SECURITY: All file operations restricted to workspace folder only
    WORKSPACE = os.path.join(APP_DIR, "workspace")
    
    # Ensure workspace exists
    if not os.path.exists(WORKSPACE):
        os.makedirs(WORKSPACE, exist_ok=True)
    
    def is_safe_path(filepath):
        """Check if a path is within the safe workspace and not covered by a privacy red-line"""
        try:
            # Resolve to absolute path and check it is the workspace or inside it
            real_path = os.path.realpath(filepath)
            workspace_path = os.path.realpath(WORKSPACE)
            if real_path != workspace_path and not real_path.startswith(workspace_path + os.sep):
                return False
            if is_redlined(real_path):
                print(f"[Privacy] Blocked by a privacy red-line: {os.path.basename(real_path)}")
                return False
            return True
        except Exception:
            return False
    
    # DEACTIVATE / SLEEP command
    if any(has_words(query, x) for x in ['deactivate', 'sleep mode', 'standby', 'go to sleep']):
        global is_awake
        is_awake = False
        speak("Entering standby mode. Say 'CHAOS Activate' to wake me up.", allow_interrupt=False)
        print("\n[STANDBY MODE - Listening for 'CHAOS Activate']")
        return None, False, False, None
        
    # SHUTDOWN / EXIT command
    elif any(has_words(query, x) for x in ['shutdown system', 'exit program', 'terminate']):
        speak("Shutting down completely. Goodbye, Sir.", allow_interrupt=False)
        return None, True, False, None
    
    # SCAN SCREEN command - analyze what's on screen
    elif any(has_words(query, x) for x in ['true sight scan', 'use true sight', 'read my screen', 'read screen', 'scan screen', 'scan my screen', 'what do you see', 'analyze screen', 'look at my screen', 'whats on my screen', "what's on my screen"]):
        was_interrupted, int_text = speak("Scanning your screen, please wait...")
        if was_interrupted:
            return None, False, was_interrupted, int_text
        
        print("[Taking screenshot and analyzing...]")
        
        # Get custom prompt if specified
        custom_prompt = None
        if 'and tell me' in query:
            custom_prompt = query.split('and tell me')[-1].strip()
        elif 'and explain' in query:
            custom_prompt = "Explain " + query.split('and explain')[-1].strip()
        
        if custom_prompt:
            description = scan_screen(custom_prompt)
        else:
            description = scan_screen()
        
        was_interrupted, int_text = speak(description)
        return None, False, was_interrupted, int_text
    
    # VOICE CHANGE command - switch accent/personality
    elif any(has_words(query, x) for x in ['switch to', 'change voice', 'use voice', 'change to', 'switch voice']):
        # Extract the voice name from the query
        voice_name = None
        for trigger in ['switch to', 'change voice to', 'use voice', 'change to', 'switch voice to']:
            if trigger in query:
                voice_name = query.split(trigger)[-1].strip()
                # Remove "voice" suffix if present
                voice_name = voice_name.replace(' voice', '').replace(' accent', '').strip()
                break
        
        if voice_name and voice_name.lower() in VOICE_MAP:
            current_voice = VOICE_MAP[voice_name.lower()]
            was_interrupted, int_text = speak(f"Voice changed to {voice_name}. How do I sound?")
            return None, False, was_interrupted, int_text
        else:
            # List some available voices
            available = "butler, jarvis, friday, egirl, wizard, professional, casual"
            was_interrupted, int_text = speak(f"I don't recognize that voice. Try: {available}")
            return None, False, was_interrupted, int_text
    
    # TRUE SIGHT commands - proactive screen monitoring (like Dota 2!)
    elif any(has_words(query, x) for x in ['enable true sight', 'activate true sight', 'true sight on', 'true sight enable', 'start true sight']):
        start_screen_watcher()
        was_interrupted, int_text = speak("True Sight activated. I can now see all. Errors cannot hide from me.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['disable true sight', 'deactivate true sight', 'true sight off', 'true sight disable', 'stop true sight']):
        stop_screen_watcher()
        was_interrupted, int_text = speak("True Sight deactivated. Returning to normal vision.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['true sight status', 'is true sight on', 'is true sight active', 'true sight check']):
        if screen_watcher_enabled:
            was_interrupted, int_text = speak("True Sight is active. I am watching over your code.")
        else:
            was_interrupted, int_text = speak("True Sight is dormant. Say 'enable true sight' to awaken it.")
        return None, False, was_interrupted, int_text
    
    # ==================== PHASE 5 COMMANDS (NEW FEATURES) ====================
    
    # DICTATION MODE - must check first so we can type instead of process
    elif dictation_mode and not any(has_words(query, x) for x in ['stop dictation', 'end dictation', 'dictation off']):
        # In dictation mode, type what was said
        type_text(query)
        print(f"[Typed: {query}]")
        return None, False, False, None
    
    # SMART CLIPBOARD commands
    elif any(has_words(query, x) for x in ['summarize clipboard', 'summarize what i copied', 'summarize my clipboard', 'tldr clipboard']):
        was_interrupted, int_text = speak("Summarizing clipboard contents...")
        result = summarize_clipboard()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['translate clipboard', 'translate what i copied']):
        # Extract target language if specified
        target = "Urdu"
        if 'to ' in query:
            target = query.split('to ')[-1].strip().title()
        was_interrupted, int_text = speak(f"Translating clipboard to {target}...")
        result = translate_clipboard(target)
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['explain clipboard', 'explain this code', 'explain what i copied', 'what does this code do']):
        was_interrupted, int_text = speak("Analyzing the code...")
        result = explain_clipboard_code()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # QUICK MATH & CONVERSIONS
    elif any(has_words(query, x) for x in ['calculate', 'convert', 'how much is', 'what is']) and any(has_words(query, x) for x in ['%', 'usd', 'pkr', 'eur', 'gbp', 'inr', 'km', 'mile', 'celsius', 'fahrenheit', '+', '-', '*', '/']):
        result = quick_math(query)
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # PASSWORD GENERATOR
    elif any(has_words(query, x) for x in ['generate password', 'create password', 'make password', 'random password', 'strong password']):
        # Extract length if specified
        length = 16
        import re
        length_match = re.search(r'(\d+)\s*character', query)
        if length_match:
            length = int(length_match.group(1))
        
        password = generate_password(length)
        # Copy to clipboard
        try:
            import pyperclip
            pyperclip.copy(password)
            was_interrupted, int_text = speak(f"Generated a {length} character password and copied it to clipboard.")
            print(f"[Password: {password}]")
        except:
            was_interrupted, int_text = speak(f"Here's your password: {password}")
            print(f"[Password: {password}]")
        return None, False, was_interrupted, int_text
    
    # POMODORO TIMER
    elif any(has_words(query, x) for x in ['start pomodoro', 'begin pomodoro', 'pomodoro start', 'focus mode', 'start focus']):
        result = start_pomodoro()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['stop pomodoro', 'end pomodoro', 'cancel pomodoro', 'stop focus']):
        result = stop_pomodoro()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # DICTATION MODE
    elif any(has_words(query, x) for x in ['start dictation', 'begin dictation', 'dictation mode', 'type what i say']):
        result = start_dictation()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['stop dictation', 'end dictation', 'dictation off']):
        result = stop_dictation()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # PROCESS MONITOR
    elif any(has_words(query, x) for x in ['running processes', 'what is using ram', 'what is using memory', 'show processes', 'top processes']):
        processes = get_running_processes()
        if processes:
            top3 = ", ".join([f"{p['name']} at {p['memory']:.1f}%" for p in processes[:3]])
            was_interrupted, int_text = speak(f"Top memory users: {top3}")
            print("[Top 10 processes by memory:]")
            for p in processes:
                print(f"  {p['name']}: {p['memory']:.1f}% RAM, {p['cpu']:.1f}% CPU")
        else:
            was_interrupted, int_text = speak("Couldn't get process list. Install psutil package.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['kill process', 'kill app', 'end task', 'close app', 'force close']):
        # Extract app name
        app_name = query.split('kill ')[-1].split('close ')[-1].split('end ')[-1].strip()
        if kill_process(app_name):
            was_interrupted, int_text = speak(f"Terminated {app_name}.")
        else:
            was_interrupted, int_text = speak(f"Couldn't find or kill {app_name}.")
        return None, False, was_interrupted, int_text
    
    # SYSTEM HEALTH
    elif any(has_words(query, x) for x in ['system health', 'system status', 'how is my pc', 'pc status', 'computer health', 'check system']):
        health = get_system_health()
        was_interrupted, int_text = speak(health)
        return None, False, was_interrupted, int_text
    
    # MEMORY SYSTEM (Remember/Recall)
    elif 'remember that' in query or 'remember my' in query:
        # Extract key and value: "remember that my name is X" or "remember my birthday is X"
        import re
        match = re.search(r'remember (?:that )?(?:my )?(.+?) is (.+)', query)
        if match:
            key = match.group(1).strip()
            value = match.group(2).strip()
            result = remember_fact(key, value)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("What should I remember? Say 'remember that X is Y'.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['what is my', 'what was my', 'whats my', "what's my", 'recall my']):
        # Extract what to recall
        import re
        match = re.search(r'(?:what is|what was|whats|what\'s|recall) (?:my )?(.+?)(?:\?|$)', query)
        if match:
            key = match.group(1).strip()
            value = recall_fact(key)
            if value:
                was_interrupted, int_text = speak(f"Your {key} is {value}.")
            else:
                was_interrupted, int_text = speak(f"I don't have your {key} stored. Tell me by saying 'remember that my {key} is...'")
        else:
            was_interrupted, int_text = speak("What would you like me to recall?")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['forget my', 'forget about', 'delete memory']):
        import re
        match = re.search(r'forget (?:my |about )?(.+)', query)
        if match:
            key = match.group(1).strip()
            result = forget_fact(key)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("What should I forget?")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['list memories', 'what do you remember', 'show memories', 'all memories']):
        result = list_memories()
        was_interrupted, int_text = speak(result)
        print(result)
        return None, False, was_interrupted, int_text
    
    # CLIPBOARD HISTORY
    elif any(has_words(query, x) for x in ['clipboard history', 'past clipboard', 'what did i copy', 'recent copies']):
        result = get_clipboard_history()
        was_interrupted, int_text = speak(result)
        print(result)
        return None, False, was_interrupted, int_text
    
    # FILE SEARCH
    elif any(has_words(query, x) for x in ['find file', 'search for file', 'where is', 'locate file', 'find my']):
        # Extract search query
        import re
        match = re.search(r'(?:find|search for|where is|locate)(?: file| my)? (.+)', query)
        if match:
            search_query = match.group(1).strip()
            was_interrupted, int_text = speak(f"Searching for {search_query}...")
            files = search_files(search_query)
            if files:
                was_interrupted, int_text = speak(f"Found {len(files)} files. First result: {os.path.basename(files[0])}")
                print("[Search Results:]")
                for f in files:
                    print(f"  {f}")
            else:
                was_interrupted, int_text = speak(f"Couldn't find any files matching {search_query}.")
        else:
            was_interrupted, int_text = speak("What file should I search for?")
        return None, False, was_interrupted, int_text
    
    # CONVERSATION EXPORT
    elif any(has_words(query, x) for x in ['save conversation', 'export conversation', 'export chat', 'save our chat']):
        success, result = export_conversation(WORKSPACE)
        if success:
            was_interrupted, int_text = speak(f"Conversation exported to {result}")
        else:
            was_interrupted, int_text = speak(f"Couldn't export: {result}")
        return None, False, was_interrupted, int_text
    
    # SCREEN RECORDING
    elif any(has_words(query, x) for x in ['record screen', 'record my screen', 'start recording', 'screen record', 'capture video']):
        # Extract duration if specified
        duration = None
        import re
        duration_match = re.search(r'for (\d+)\s*(second|minute|min|sec)', query)
        if duration_match:
            amount = int(duration_match.group(1))
            unit = duration_match.group(2)
            if 'min' in unit:
                duration = amount * 60
            else:
                duration = amount
        
        result = start_screen_recording(WORKSPACE, duration)
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['stop recording', 'end recording', 'stop screen record']):
        result = stop_screen_recording()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # WAKE WORD DETECTION
    elif any(has_words(query, x) for x in ['enable wake word', 'start wake word', 'always listen', 'enable hey chaos', 'listen for wake word']):
        result = start_wake_word_detection()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['disable wake word', 'stop wake word', 'stop always listening', 'disable hey chaos']):
        result = stop_wake_word_detection()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # ==================== PHASE 6 COMMANDS (FUN & MORE!) ====================
    
    # JOKES
    elif any(has_words(query, x) for x in ['tell me a joke', 'tell joke', 'joke please', 'make me laugh', 'say something funny']):
        joke = tell_joke()
        was_interrupted, int_text = speak(joke)
        return None, False, was_interrupted, int_text
    
    # WIKIPEDIA
    elif any(has_words(query, x) for x in ['wikipedia', 'wiki', 'look up', 'what is a', 'who is', 'tell me about']):
        import re
        match = re.search(r'(?:wikipedia|wiki|look up|what is a|what is|who is|tell me about)\s+(.+?)(?:\?|$)', query)
        if match:
            topic = match.group(1).strip()
            was_interrupted, int_text = speak(f"Looking up {topic}...")
            result = wikipedia_summary(topic)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("What would you like me to look up?")
        return None, False, was_interrupted, int_text
    
    # REMINDERS
    elif any(has_words(query, x) for x in ['remind me', 'set reminder', 'reminder']):
        import re
        match = re.search(r'remind me (?:to |about )?(.+?) in (\d+)\s*(minute|min|hour)', query)
        if match:
            message = match.group(1).strip()
            amount = int(match.group(2))
            unit = match.group(3)
            minutes = amount * 60 if 'hour' in unit else amount
            result = set_reminder(message, minutes)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("Say 'remind me to [task] in [X] minutes'")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['list reminders', 'show reminders', 'my reminders']):
        result = list_reminders()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # TODO LIST
    elif any(has_words(query, x) for x in ['add todo', 'add task', 'add to list', 'new task']):
        import re
        match = re.search(r'(?:add todo|add task|add to list|new task)\s+(.+)', query)
        if match:
            task = match.group(1).strip()
            result = add_todo(task)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("What task should I add?")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['show todo', 'list todo', 'my todos', 'my tasks', 'todo list', 'task list']):
        result = list_todos()
        was_interrupted, int_text = speak(result)
        print(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['complete task', 'done task', 'finish task', 'complete todo']):
        import re
        match = re.search(r'(\d+)', query)
        if match:
            index = int(match.group(1))
            result = complete_todo(index)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("Which task number?")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['clear completed', 'clear done', 'clean todo']):
        result = clear_todos()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # QR CODE
    elif any(has_words(query, x) for x in ['generate qr', 'create qr', 'make qr', 'qr code']):
        import re
        match = re.search(r'(?:generate|create|make)\s*qr\s*(?:code)?\s*(?:for|with|of)?\s*(.+)', query)
        if match:
            text = match.group(1).strip()
            success, result, filepath = generate_qr_code(text, WORKSPACE)
            if success:
                was_interrupted, int_text = speak(f"QR code created: {result}")
                print(f"[QR Code saved: {filepath}]")
            else:
                was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("What text should I encode in the QR?")
        return None, False, was_interrupted, int_text
    
    # SPEED TEST
    elif any(has_words(query, x) for x in ['speed test', 'test internet', 'internet speed', 'how fast is my internet']):
        was_interrupted, int_text = speak("Running speed test, please wait...")
        result = internet_speed_test()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # MOTIVATION
    elif any(has_words(query, x) for x in ['motivate me', 'motivation', 'inspire me', 'give me a quote', 'inspirational quote', 'i need motivation']):
        quote = get_motivation()
        was_interrupted, int_text = speak(quote)
        return None, False, was_interrupted, int_text
    
    # RANDOM PICKER
    elif any(has_words(query, x) for x in ['pick one', 'choose between', 'pick between', 'random pick', 'choose from']):
        import re
        match = re.search(r'(?:pick one|choose between|pick between|random pick|choose from)\s*(?:from)?\s*(.+)', query)
        if match:
            options = match.group(1).strip()
            result = random_pick(options)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("Give me options separated by commas!")
        return None, False, was_interrupted, int_text
    
    # COIN FLIP
    elif any(has_words(query, x) for x in ['flip coin', 'flip a coin', 'heads or tails', 'coin flip']):
        result = flip_coin()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # DICE ROLL
    elif any(has_words(query, x) for x in ['roll dice', 'roll a dice', 'roll die', 'throw dice']):
        import re
        match = re.search(r'(\d+)\s*(?:sided|sides)', query)
        sides = int(match.group(1)) if match else 6
        result = roll_dice(sides)
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # RANDOM NUMBER
    elif any(has_words(query, x) for x in ['random number', 'give me a number', 'pick a number']):
        import re
        match = re.search(r'between (\d+) and (\d+)', query)
        if match:
            min_val = int(match.group(1))
            max_val = int(match.group(2))
            result = random_number(min_val, max_val)
        else:
            result = random_number()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # WINDOW SNAPPING
    elif any(has_words(query, x) for x in ['snap window', 'window left', 'window right', 'snap left', 'snap right', 'maximize window', 'minimize window']):
        if 'left' in query:
            result = snap_window('left')
        elif 'right' in query:
            result = snap_window('right')
        elif 'maximize' in query or 'max' in query:
            result = snap_window('maximize')
        elif 'minimize' in query or 'min' in query:
            result = snap_window('minimize')
        else:
            result = "Say left, right, maximize, or minimize."
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # DARK MODE
    elif any(has_words(query, x) for x in ['toggle dark mode', 'dark mode', 'light mode', 'switch theme']):
        result = toggle_dark_mode()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # SYSTEM CLEANUP
    elif any(has_words(query, x) for x in ['my ip', 'ip address', 'what is my ip', 'get ip']):
        result = get_ip_address()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # STOPWATCH
    elif any(has_words(query, x) for x in ['start stopwatch', 'begin stopwatch', 'stopwatch start']):
        result = start_stopwatch()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['stop stopwatch', 'stopwatch stop', 'end stopwatch', 'stopwatch time']):
        result = stop_stopwatch()
        was_interrupted, int_text = speak(result)
        return None, False, was_interrupted, int_text
    
    # HABIT TRACKER
    elif any(has_words(query, x) for x in ['track habit', 'log habit', 'did my', 'completed habit']):
        import re
        match = re.search(r'(?:track habit|log habit|did my|completed habit)\s+(.+)', query)
        if match:
            habit = match.group(1).strip()
            result = track_habit(habit)
            was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("Which habit should I track?")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['habit stats', 'my habits', 'show habits', 'habit tracker', 'habit progress']):
        result = get_habit_stats()
        was_interrupted, int_text = speak(result)
        print(result)
        return None, False, was_interrupted, int_text
    
    # ==================== PHASE 1 COMMANDS ====================
    
    # SCREENSHOT command - save screenshot to workspace
    elif any(has_words(query, x) for x in ['take screenshot', 'take a screenshot', 'capture screen', 'screenshot', 'screen capture']):
        was_interrupted, int_text = speak("Taking screenshot...")
        success, filename, filepath = take_screenshot(WORKSPACE)
        if success:
            was_interrupted, int_text = speak(f"Screenshot saved as {filename}")
            print(f"[Screenshot saved: {filepath}]")
        else:
            was_interrupted, int_text = speak(f"Sorry, I couldn't take the screenshot. {filename}")
        return None, False, was_interrupted, int_text
    
    # VOLUME CONTROL commands
    elif 'volume' in query or 'mute' in query or 'unmute' in query:
        if 'mute' in query or 'unmute' in query:
            new_state = toggle_mute()
            if new_state is not None:
                status = "muted" if new_state else "unmuted"
                was_interrupted, int_text = speak(f"Volume {status}")
            else:
                was_interrupted, int_text = speak("Sorry, I couldn't control the volume.")
        elif 'up' in query or 'increase' in query or 'higher' in query:
            current = get_volume()
            new_level = min(100, current + 10)
            set_volume(new_level)
            was_interrupted, int_text = speak(f"Volume set to {new_level} percent")
        elif 'down' in query or 'decrease' in query or 'lower' in query:
            current = get_volume()
            new_level = max(0, current - 10)
            set_volume(new_level)
            was_interrupted, int_text = speak(f"Volume set to {new_level} percent")
        elif 'max' in query or 'maximum' in query or 'full' in query:
            set_volume(100)
            was_interrupted, int_text = speak("Volume set to maximum")
        elif 'min' in query or 'minimum' in query:
            set_volume(10)
            was_interrupted, int_text = speak("Volume set to minimum")
        else:
            # Try to extract a number
            numbers = re.findall(r'\d+', query)
            if numbers:
                level = int(numbers[0])
                set_volume(level)
                was_interrupted, int_text = speak(f"Volume set to {level} percent")
            else:
                current = get_volume()
                was_interrupted, int_text = speak(f"Current volume is {current} percent")
        return None, False, was_interrupted, int_text
    
    # APP LAUNCHER commands
    elif any(has_words(query, x) for x in ['open ', 'launch ', 'start ', 'run ']):
        # Extract app name
        app_name = query
        for prefix in ['open ', 'launch ', 'start ', 'run ']:
            if prefix in app_name:
                app_name = app_name.split(prefix, 1)[-1].strip()
                break
        
        # Websites go through the offline-mode check instead of being launched as apps
        web_targets = {'youtube': 'https://youtube.com', 'google': 'https://google.com',
                       'gmail': 'https://mail.google.com', 'facebook': 'https://facebook.com',
                       'github': 'https://github.com', 'chatgpt': 'https://chatgpt.com'}
        is_site = app_name in web_targets or app_name.startswith(('http', 'www.')) or \
            re.search(r'\.(com|org|net|pk|io|edu)\b', app_name or '')
        if app_name and is_site:
            url = web_targets.get(app_name) or (app_name if app_name.startswith('http') else f"https://{app_name}")
            if open_website(url, app_name):
                was_interrupted, int_text = speak(f"Opening {app_name}")
            else:
                was_interrupted, int_text = speak(OFFLINE_BLOCK_MESSAGE)
            return None, False, was_interrupted, int_text

        if app_name:
            was_interrupted, int_text = speak(f"Opening {app_name}")
            success, result = launch_app(app_name)
            if not success:
                was_interrupted, int_text = speak(f"Sorry, I couldn't open {app_name}")
        else:
            was_interrupted, int_text = speak("What would you like me to open?")
        return None, False, was_interrupted, int_text
    
    # QUICK NOTES command
    elif any(has_words(query, x) for x in ['take a note', 'take note', 'save note', 'note:', 'remember']):
        # Extract note content
        note_content = query
        for prefix in ['take a note ', 'take note ', 'save note ', 'note: ', 'note ', 'remember ']:
            if prefix in note_content:
                note_content = note_content.split(prefix, 1)[-1].strip()
                break
        
        if note_content and note_content != query:
            if save_note(note_content):
                was_interrupted, int_text = speak(f"Note saved: {note_content}")
                print("[Note saved to local database]")
            else:
                was_interrupted, int_text = speak("Sorry, I couldn't save the note.")
        else:
            was_interrupted, int_text = speak("What would you like me to note down?")
        return None, False, was_interrupted, int_text
    
    # READ NOTES command
    elif any(has_words(query, x) for x in ['read notes', 'read my notes', 'show notes', 'what are my notes']):
        notes = get_recent_notes(5)
        if notes:
            notes_text = "Your recent notes: " + ". Next, ".join(notes)
            was_interrupted, int_text = speak(notes_text)
        else:
            was_interrupted, int_text = speak("You don't have any notes yet.")
        return None, False, was_interrupted, int_text
    
    # CALCULATOR command
    elif any(has_words(query, x) for x in ['calculate', 'what is', "what's", 'compute', 'math']):
        # Extract math expression
        expr = query
        for prefix in ['calculate ', "what's ", 'what is ', 'compute ', 'math ']:
            if prefix in expr:
                expr = expr.split(prefix, 1)[-1].strip()
                break
        
        result, error = calculate(expr)
        if result is not None:
            # Format nicely
            if isinstance(result, float):
                result = round(result, 4)
            was_interrupted, int_text = speak(f"The answer is {result}")
            print(f"[Calculation: {expr} = {result}]")
        else:
            was_interrupted, int_text = speak(f"Sorry, I couldn't calculate that. {error}")
        return None, False, was_interrupted, int_text
    
    # ==================== END PHASE 1 COMMANDS ====================
    
    # ==================== PHASE 2 COMMANDS ====================
    
    # SYSTEM INFO commands
    # Use word boundaries for short words to avoid matching "program" -> "ram"
    elif any(has_words(query, x) for x in ['battery', 'cpu', 'memory', 'system info', 'system status']) or \
         any(f" {x} " in f" {query} " for x in ['ram']):
        info = get_system_info()
        if 'error' in info:
            was_interrupted, int_text = speak(f"Sorry, I couldn't get system info. {info['error']}")
        else:
            parts = []
            if info.get('battery') is not None:
                status = "plugged in" if info['plugged'] else "on battery"
                parts.append(f"Battery at {info['battery']} percent, {status}")
            if 'cpu' in info:
                parts.append(f"CPU usage is {info['cpu']} percent")
            if 'ram_used' in info:
                parts.append(f"RAM usage is {info['ram_used']} percent with {info['ram_available']} gigabytes available")
            was_interrupted, int_text = speak(". ".join(parts))
        return None, False, was_interrupted, int_text
    
    # WINDOW MANAGEMENT commands
    elif any(has_words(query, x) for x in ['minimize all', 'show desktop', 'minimize everything']):
        manage_window('minimize_all')
        was_interrupted, int_text = speak("Showing desktop.")
        return None, False, was_interrupted, int_text
    
    elif 'maximize' in query or 'maximize window' in query:
        manage_window('maximize')
        was_interrupted, int_text = speak("Window maximized.")
        return None, False, was_interrupted, int_text
    
    elif 'close window' in query or 'close this' in query:
        manage_window('close')
        was_interrupted, int_text = speak("Window closed.")
        return None, False, was_interrupted, int_text
    
    elif 'switch window' in query or 'switch app' in query or 'alt tab' in query or 'next window' in query:
        manage_window('switch')
        was_interrupted, int_text = speak("Switched window.")
        return None, False, was_interrupted, int_text
    
    # LOCK PC command
    elif any(has_words(query, x) for x in ['lock pc', 'lock computer', 'lock screen', 'lock my pc', 'lock my computer']):
        was_interrupted, int_text = speak("Locking your PC.")
        time.sleep(0.5)
        lock_pc()
        return None, False, was_interrupted, int_text
    
    # SHUTDOWN/RESTART commands
    elif 'sleep' in query and ('pc' in query or 'computer' in query or 'put' in query):
        was_interrupted, int_text = speak("Putting computer to sleep.")
        time.sleep(0.5)
        shutdown_pc('sleep')
        return None, False, was_interrupted, int_text
    
    # CLIPBOARD commands
    elif any(has_words(query, x) for x in ['read clipboard', "what's copied", 'what is copied', 'clipboard']):
        content = read_clipboard()
        if content:
            # Limit length for speech
            if len(content) > 200:
                content = content[:200] + "... and more"
            was_interrupted, int_text = speak(f"Clipboard contains: {content}")
        else:
            was_interrupted, int_text = speak("Clipboard is empty.")
        return None, False, was_interrupted, int_text
    
    # TIMER/REMINDER commands
    elif any(has_words(query, x) for x in ['set timer', 'set a timer', 'timer for', 'remind me in', 'alert me in']):
        seconds = parse_time_duration(query)
        if seconds:
            minutes = seconds // 60
            if minutes > 0:
                time_str = f"{minutes} minute{'s' if minutes != 1 else ''}"
            else:
                time_str = f"{seconds} second{'s' if seconds != 1 else ''}"
            set_timer(seconds, f"Your {time_str} timer is complete!")
            was_interrupted, int_text = speak(f"Timer set for {time_str}.")
        else:
            was_interrupted, int_text = speak("How long should I set the timer for?")
        return None, False, was_interrupted, int_text
    
    # ==================== END PHASE 2 COMMANDS ====================
    
    # ==================== PHASE 3 COMMANDS ====================
    
    # WEATHER command
    elif any(has_words(query, x) for x in ['weather', "what's the weather", 'how is the weather', 'temperature']):
        # Extract city if mentioned
        city = "Lahore"  # Default
        if ' in ' in query:
            city = query.split(' in ')[-1].strip()
        elif ' for ' in query:
            city = query.split(' for ')[-1].strip()
        
        if OFFLINE_MODE:
            was_interrupted, int_text = speak(OFFLINE_BLOCK_MESSAGE)
            return None, False, was_interrupted, int_text
        was_interrupted, int_text = speak(f"Getting weather for {city}...")
        weather = get_weather(city)
        if weather:
            was_interrupted, int_text = speak(f"Weather in {city}: {weather}")
        else:
            was_interrupted, int_text = speak(f"Sorry, I couldn't get the weather for {city}.")
        return None, False, was_interrupted, int_text
    
    # NEWS command
    elif any(has_words(query, x) for x in ['news', 'headlines', 'top stories', "what's happening"]):
        if OFFLINE_MODE:
            was_interrupted, int_text = speak(OFFLINE_BLOCK_MESSAGE)
            return None, False, was_interrupted, int_text
        was_interrupted, int_text = speak("Getting top headlines...")
        headlines = get_news()
        if headlines:
            news_text = "Here are today's top headlines. "
            for i, headline in enumerate(headlines[:3], 1):  # Top 3
                news_text += f"Number {i}: {headline}. "
            was_interrupted, int_text = speak(news_text)
        else:
            was_interrupted, int_text = speak("Sorry, I couldn't fetch the news right now.")
        return None, False, was_interrupted, int_text
    
    # TRANSLATE command
    elif 'translate' in query:
        # Parse: "translate hello to urdu" or "translate mujhe pyar hai to english"
        text_to_translate = query.replace('translate', '').strip()
        target_lang = "Urdu"  # Default
        
        if ' to ' in text_to_translate:
            parts = text_to_translate.rsplit(' to ', 1)
            text_to_translate = parts[0].strip()
            target_lang = parts[1].strip().capitalize()
        
        if text_to_translate:
            was_interrupted, int_text = speak(f"Translating to {target_lang}...")
            translation = translate_text(text_to_translate, target_lang)
            if translation:
                was_interrupted, int_text = speak(f"Translation: {translation}")
            else:
                was_interrupted, int_text = speak("Sorry, I couldn't translate that.")
        else:
            was_interrupted, int_text = speak("What would you like me to translate?")
        return None, False, was_interrupted, int_text
    
    # DEFINE command
    elif any(has_words(query, x) for x in ['define ', 'meaning of ', 'what does ', 'what is a ', 'what is an ']):
        # Extract word
        word = query
        for prefix in ['define ', 'meaning of ', 'what does ', 'what is a ', 'what is an ', 'what is ']:
            if prefix in word:
                word = word.split(prefix, 1)[-1].strip()
                break
        # Remove trailing "mean"
        word = word.replace(' mean', '').strip()
        
        if word:
            was_interrupted, int_text = speak(f"Looking up {word}...")
            definition = define_word(word)
            if definition:
                was_interrupted, int_text = speak(f"{word}: {definition}")
            else:
                was_interrupted, int_text = speak(f"Sorry, I couldn't find a definition for {word}.")
        else:
            was_interrupted, int_text = speak("What word would you like me to define?")
        return None, False, was_interrupted, int_text
    
    # DAILY BRIEFING command
    elif any(has_words(query, x) for x in ['good morning', 'morning briefing', 'daily briefing', 'brief me', 'start my day']):
        briefing = get_daily_briefing()
        was_interrupted, int_text = speak(briefing)
        return None, False, was_interrupted, int_text
    
    # ==================== END PHASE 3 COMMANDS ====================
    
    # ==================== PHASE 4 COMMANDS ====================
    
    # SOUNDBOARD commands
    elif any(has_words(query, x) for x in ['play sound', 'sound effect', 'soundboard', 'play effect']):
        # Extract sound name from query
        sound_name = query
        for trigger in ['play sound ', 'sound effect ', 'soundboard ', 'play effect ', 'play ']:
            if trigger in query:
                sound_name = query.split(trigger, 1)[-1].strip()
                break
        
        if sound_name:
            success, result = play_sound_effect(sound_name)
            if success:
                was_interrupted, int_text = speak(f"Playing {result}")
            else:
                was_interrupted, int_text = speak(result)
        else:
            was_interrupted, int_text = speak("What sound would you like me to play?")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['stop sound', 'stop effect', 'stop soundboard']):
        stop_sound_effect()
        was_interrupted, int_text = speak("Sound stopped.")
        return None, False, was_interrupted, int_text
    
    # WHATSAPP commands
    elif any(has_words(query, x) for x in ['send whatsapp', 'whatsapp message', 'message on whatsapp', 'text on whatsapp']):
        # Parse: "send whatsapp to [number] saying [message]"
        # or "whatsapp message [number] [message]"
        phone = None
        message = None
        
        # Try to extract phone number and message
        if ' to ' in query and ' saying ' in query:
            parts = query.split(' to ', 1)[1]
            phone_part, msg_part = parts.split(' saying ', 1)
            phone = phone_part.strip()
            message = msg_part.strip()
        elif ' message ' in query:
            # "whatsapp message 03001234567 hello"
            after_msg = query.split(' message ', 1)[1].strip()
            words = after_msg.split(' ', 1)
            if len(words) >= 2:
                phone = words[0]
                message = words[1]
        
        if phone and message:
            was_interrupted, int_text = speak(f"Sending WhatsApp message to {phone}...")
            success, result = send_whatsapp_message(phone, message)
            if success:
                was_interrupted, int_text = speak("Message sent.")
            else:
                was_interrupted, int_text = speak(f"Failed: {result}")
        else:
            was_interrupted, int_text = speak("Please say: send whatsapp to [phone number] saying [your message]")
        return None, False, was_interrupted, int_text

    # MEDIA CONTROL commands
    elif any(has_words(query, x) for x in ['play music', 'pause music', 'resume music', 'play', 'pause']):
        media_control('play')
        was_interrupted, int_text = speak("Toggling playback.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['next song', 'next track', 'skip song', 'skip track']):
        media_control('next')
        was_interrupted, int_text = speak("Playing next track.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['previous song', 'previous track', 'last song', 'go back']):
        media_control('previous')
        was_interrupted, int_text = speak("Playing previous track.")
        return None, False, was_interrupted, int_text
    
    elif 'stop music' in query or 'stop playing' in query:
        media_control('stop')
        was_interrupted, int_text = speak("Stopping playback.")
        return None, False, was_interrupted, int_text
    
    # CUSTOM MACRO commands
    elif any(has_words(query, x) for x in ['morning routine', 'start morning', 'do morning routine']):
        success, error = run_macro('morning routine')
        if not success:
            was_interrupted, int_text = speak(error)
        else:
            was_interrupted, int_text = speak("Morning routine complete.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['work mode', 'enter work mode', 'start work', 'work time']):
        success, error = run_macro('work mode')
        if not success:
            was_interrupted, int_text = speak(error)
        else:
            was_interrupted, int_text = speak("Work mode activated.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['relax mode', 'relaxation mode', 'chill mode', 'time to relax']):
        success, error = run_macro('relax mode')
        if not success:
            was_interrupted, int_text = speak(error)
        else:
            was_interrupted, int_text = speak("Relax mode activated. Enjoy!")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['night mode', 'bedtime', 'sleep mode', 'going to sleep']):
        success, error = run_macro('night mode')
        if not success:
            was_interrupted, int_text = speak(error)
        else:
            was_interrupted, int_text = speak("Night mode activated. Good night, Sir.")
        return None, False, was_interrupted, int_text
    
    # ==================== END PHASE 4 COMMANDS ====================
    
    # ANTIGRAVITY SELF-UPDATE commands - upgrade, enhance, improve, self update
    elif any(has_words(query, x) for x in ['self update', 'upgrade yourself', 'enhance yourself', 'improve yourself', 
                                    'update yourself', 'ask antigravity', 'tell antigravity',
                                    'make yourself', 'learn to', 'learn how to', 'add feature',
                                    'give yourself', 'ask anti gravity', 'tell anti gravity']):
        
        # Extract the feature request from the query
        feature_request = extract_feature_request(query)
        
        if not feature_request or feature_request == query:
            was_interrupted, int_text = speak("What feature should I ask Antigravity to add?")
            return None, False, was_interrupted, int_text
        
        was_interrupted, int_text = speak(f"Asking Antigravity to {feature_request}.")
        
        success = type_to_antigravity(feature_request)
        if success:
             speak("Request sent to terminal.")
        else:
             speak("Sorry, I couldn't access the Antigravity console.")
             
        return None, False, was_interrupted, int_text
        awaiting_confirmation = True
        
        was_interrupted, int_text = speak(f"I'll ask Antigravity to add: {feature_request}. Should I proceed?")
        print(f"\n[Pending Antigravity request: {feature_request}]")
        print("[Say 'yes', 'go ahead', or 'confirm' to proceed, or 'no' to cancel]")
        return None, False, was_interrupted, int_text
    
    # CONFIRMATION for Antigravity request
    elif awaiting_confirmation and any(has_words(query, x) for x in ['yes', 'go ahead', 'confirm', 'proceed', 'do it']):
        awaiting_confirmation = False
        
        if not pending_antigravity_request:
            was_interrupted, int_text = speak("No pending request to confirm.")
            return None, False, was_interrupted, int_text
        
        was_interrupted, int_text = speak("Analyzing my code and preparing the request. This may take a moment.")
        print("\n[Analyzing JARVIS.py and creating smart prompt...]")
        
        # Create smart prompt by analyzing own code
        smart_prompt = analyze_own_code(pending_antigravity_request)
        
        print(f"\n[Generated prompt:]\n{smart_prompt[:200]}...")
        
        was_interrupted, int_text = speak("Opening Antigravity and sending the request now. Please don't touch the keyboard.")
        
        # Type to Antigravity
        success, message = type_to_antigravity(smart_prompt)
        
        pending_antigravity_request = None
        
        if success:
            was_interrupted, int_text = speak("Request sent to Antigravity. Say 'read response' when you'd like me to check what Antigravity says.")
            print("[Request sent successfully]")
        else:
            was_interrupted, int_text = speak(f"Sorry, I couldn't send the request. {message}")
            print(f"[Failed: {message}]")
        
        return None, False, was_interrupted, int_text
    
    # CANCEL Antigravity request
    elif awaiting_confirmation and any(has_words(query, x) for x in ['no', 'cancel', 'nevermind', 'forget it']):
        awaiting_confirmation = False
        pending_antigravity_request = None
        was_interrupted, int_text = speak("Request cancelled.")
        return None, False, was_interrupted, int_text
    
    # READ ANTIGRAVITY RESPONSE
    elif any(has_words(query, x) for x in ['read response', 'read antigravity', 'what did antigravity say', 
                                   'check response', 'antigravity response', 'what does antigravity say']):
        was_interrupted, int_text = speak("Reading Antigravity's response, please wait...")
        print("\n[Scanning screen and reading response...]")
        
        response = read_antigravity_response()
        
        was_interrupted, int_text = speak(response)
        return None, False, was_interrupted, int_text
    
    # FIND ANTIGRAVITY WINDOW (test command)
    elif any(has_words(query, x) for x in ['find antigravity', 'open antigravity', 'switch to antigravity', 'go to antigravity']):
        if find_antigravity_window():
            was_interrupted, int_text = speak("Found and focused VS Code with Antigravity.")
        else:
            was_interrupted, int_text = speak("Could not find VS Code. Make sure it's open.")
        return None, False, was_interrupted, int_text
    
    # CREATE FILE command
    elif 'create file' in query:
        try:
            # Extract filename from query
            filename = query.replace('create file', '').replace('called', '').replace('named', '').strip()
            if not filename:
                was_interrupted, int_text = speak("Please specify a filename.")
                return None, False, was_interrupted, int_text
            
            # Add .txt extension if no extension provided
            if '.' not in filename:
                filename += '.txt'
            
            filepath = os.path.join(WORKSPACE, filename)
            
            # Security: Verify path stays within workspace
            if not is_safe_path(filepath):
                was_interrupted, int_text = speak("Sorry, I can only create files within the workspace folder.")
                return None, False, was_interrupted, int_text
            
            # Create the file
            with open(filepath, 'w') as f:
                f.write('')  # Empty file
            
            was_interrupted, int_text = speak(f"File {filename} has been created in workspace.")
            print(f"[Created: {filepath}]")
            return None, False, was_interrupted, int_text
        except Exception as e:
            was_interrupted, int_text = speak(f"Sorry, I couldn't create the file. Error: {e}")
            return None, False, was_interrupted, int_text
    
    # CREATE FOLDER command
    elif 'create folder' in query or 'create directory' in query:
        try:
            foldername = query.replace('create folder', '').replace('create directory', '').replace('called', '').replace('named', '').strip()
            if not foldername:
                was_interrupted, int_text = speak("Please specify a folder name.")
                return None, False, was_interrupted, int_text
            
            folderpath = os.path.join(WORKSPACE, foldername)
            
            # Security: Verify path stays within workspace
            if not is_safe_path(folderpath):
                was_interrupted, int_text = speak("Sorry, I can only create folders within the workspace.")
                return None, False, was_interrupted, int_text
            
            os.makedirs(folderpath, exist_ok=True)
            
            was_interrupted, int_text = speak(f"Folder {foldername} has been created in workspace.")
            print(f"[Created folder: {folderpath}]")
            return None, False, was_interrupted, int_text
        except Exception as e:
            was_interrupted, int_text = speak(f"Sorry, I couldn't create the folder. Error: {e}")
            return None, False, was_interrupted, int_text
    
    # WRITE TO FILE command
    elif 'write to file' in query or 'write in file' in query:
        try:
            # Parse: "write to file test.txt content hello world"
            parts = query.replace('write to file', '').replace('write in file', '').strip()
            
            if 'content' in parts:
                filename, content = parts.split('content', 1)
                filename = filename.strip()
                content = content.strip()
            else:
                was_interrupted, int_text = speak("Please say: write to file [filename] content [your text]")
                return None, False, was_interrupted, int_text
            
            if not filename:
                was_interrupted, int_text = speak("Please specify a filename.")
                return None, False, was_interrupted, int_text
            
            if '.' not in filename:
                filename += '.txt'
            
            filepath = os.path.join(WORKSPACE, filename)
            
            # Security: Verify path stays within workspace
            if not is_safe_path(filepath):
                was_interrupted, int_text = speak("Sorry, I can only write to files within the workspace folder.")
                return None, False, was_interrupted, int_text
            
            # Append to file (or create if doesn't exist)
            with open(filepath, 'a') as f:
                f.write(content + '\n')
            
            was_interrupted, int_text = speak(f"Written to {filename} in workspace.")
            print(f"[Written to: {filepath}]")
            return None, False, was_interrupted, int_text
        except Exception as e:
            was_interrupted, int_text = speak(f"Sorry, I couldn't write to the file. Error: {e}")
            return None, False, was_interrupted, int_text
    
    # OPEN FILE command
    elif 'open file' in query:
        try:
            filename = query.replace('open file', '').replace('called', '').replace('named', '').strip()
            if not filename:
                was_interrupted, int_text = speak("Please specify a filename to open.")
                return None, False, was_interrupted, int_text
            
            # Try with and without .txt extension
            filepath = os.path.join(WORKSPACE, filename)
            if not os.path.exists(filepath) and '.' not in filename:
                filepath = os.path.join(WORKSPACE, filename + '.txt')
            
            if os.path.exists(filepath):
                os.startfile(filepath)
                was_interrupted, int_text = speak(f"Opening {filename}.")
                print(f"[Opened: {filepath}]")
            else:
                was_interrupted, int_text = speak(f"Sorry, I couldn't find the file {filename}.")
            return None, False, was_interrupted, int_text
        except Exception as e:
            was_interrupted, int_text = speak(f"Sorry, I couldn't open the file. Error: {e}")
            return None, False, was_interrupted, int_text
    
    # LIST FILES command
    elif 'list files' in query or 'show files' in query:
        try:
            files = os.listdir(WORKSPACE)
            if files:
                file_list = ', '.join(files[:10])  # First 10 files
                was_interrupted, int_text = speak(f"Files in workspace: {file_list}")
                print(f"[Files: {files}]")
            else:
                was_interrupted, int_text = speak("Your workspace is empty.")
            return None, False, was_interrupted, int_text
        except Exception as e:
            was_interrupted, int_text = speak(f"Sorry, I couldn't list the files. Error: {e}")
            return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['text mode', 'switch to text', 'text only']):
        voice_mode = False
        print("[MODE: Text Only - Voice disabled]")
        speak("Text mode activated. I will respond with text only.")
        return None, False, False, None
    
    # VOICE MODE - turn voice back on
    elif any(has_words(query, x) for x in ['voice mode', 'turn on voice', 'enable voice', 'start talking']):
        voice_mode = True
        print("[MODE: Voice Enabled]")
        speak("Voice mode activated. I will speak my responses again.", force_voice=True)
        return None, False, False, None
    
    # URDU MODE - switch to Roman Urdu input/output with Urdu voice
    elif any(has_words(query, x) for x in ['switch urdu', 'urdu mode', 'switch to urdu', 'urdu mein', 'speak urdu', 'talk in urdu', 'talk to me in urdu']):
        urdu_mode = True
        current_language = 'ur'
        current_voice = VOICE_MAP['urdu'] # Default to Urdu Male
        print("[MODE: Urdu - Roman Urdu input, Urdu voice output]")
        speak("Urdu mode chalu. Ab aap Roman Urdu mein baat kar sakte hain.")
        return None, False, False, None
    
    # ENGLISH MODE - switch back to English
    elif any(has_words(query, x) for x in ['switch english', 'english mode', 'switch to english']):
        urdu_mode = False
        current_language = 'en'
        current_voice = VOICE_MAP['american'] # Default to American
        print("[MODE: English]")
        speak("English mode activated. I will respond in English now.")
        return None, False, False, None
    
    # ACCENT SWITCHING - Universal
    elif any(has_words(query, x) for x in ['change accent', 'switch accent', 'change voice', 'switch voice', 'change gender']):
        
        # Check for specific target accent
        target_found = False
        for accent_name, voice_id in VOICE_MAP.items():
            if accent_name in query:
                current_voice = voice_id
                target_found = True
                speak(f"Voice switched to {accent_name}.", force_voice=True)
                break
        
        if not target_found:
             # Fallback: specific gender toggle if no accent named, or simple toggle for Urdu
             if urdu_mode:
                 if current_voice == VOICE_MAP['urdu male']:
                     current_voice = VOICE_MAP['urdu female']
                     speak("Urdu female voice activated.", force_voice=True)
                 else:
                     current_voice = VOICE_MAP['urdu male']
                     speak("Urdu male voice activated.", force_voice=True)
             else:
                 speak("Which accent would you like? I support American, British, French, Indian, and Urdu.", force_voice=True)
                 
        return None, False, False, None

    # STOP talking (reinitialize engine to prevent voice from breaking)
    elif any(has_words(query, x) for x in ['stop', 'halt', 'shut up', 'quiet']):
        global engine
        engine.stop()
        # Reinitialize engine to prevent permanent voice loss
        engine = pyttsx3.init('sapi5')
        voices = engine.getProperty('voices')
        engine.setProperty('voice', voices[0].id)
        engine.setProperty('rate', 175)
        print("[Speech stopped]")
        return None, False, False, None
    
    # ==================== MEDIA CONTROL COMMANDS ====================
    
    # Play/Pause music
    elif any(has_words(query, x) for x in ['play music', 'pause music', 'play pause', 'resume music', 'play song', 'pause song']):
        success, result = media_control('playpause')
        if success:
            was_interrupted, int_text = speak("Done!")
        else:
            was_interrupted, int_text = speak(f"Could not control media: {result}")
        return None, False, was_interrupted, int_text
    
    # Next song
    elif any(has_words(query, x) for x in ['next song', 'skip song', 'next track', 'skip track', 'play next']):
        success, result = media_control('next')
        if success:
            was_interrupted, int_text = speak("Playing next track.")
        else:
            was_interrupted, int_text = speak(f"Could not skip: {result}")
        return None, False, was_interrupted, int_text
    
    # Previous song
    elif any(has_words(query, x) for x in ['previous song', 'last song', 'previous track', 'go back', 'play previous']):
        success, result = media_control('previous')
        if success:
            was_interrupted, int_text = speak("Playing previous track.")
        else:
            was_interrupted, int_text = speak(f"Could not go back: {result}")
        return None, False, was_interrupted, int_text
    
    # Volume control
    elif any(has_words(query, x) for x in ['volume up', 'increase volume', 'louder']):
        success, result = media_control('volumeup')
        was_interrupted, int_text = speak("Volume increased.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['volume down', 'decrease volume', 'quieter', 'lower volume']):
        success, result = media_control('volumedown')
        was_interrupted, int_text = speak("Volume decreased.")
        return None, False, was_interrupted, int_text
    
    elif any(has_words(query, x) for x in ['mute', 'unmute', 'mute volume']):
        success, result = media_control('mute')
        was_interrupted, int_text = speak("Toggled mute.")
        return None, False, was_interrupted, int_text
    
    # ==================== CLOSE APP COMMANDS ====================
    
    elif any(has_words(query, x) for x in ['close', 'kill', 'stop', 'end', 'terminate', 'quit', 'exit']) and not any(has_words(query, x) for x in ['chaos', 'yourself', 'exit chaos']):
        # Extract app name
        app_triggers = ['close', 'kill', 'stop', 'end', 'terminate', 'quit', 'exit']
        app_name = query
        for trigger in app_triggers:
            app_name = app_name.replace(trigger, '').strip()
        
        if app_name:
            was_interrupted, int_text = speak(f"Closing {app_name}...")
            success, result = close_app(app_name)
            if success:
                was_interrupted, int_text = speak(f"{app_name.title()} has been closed.")
            else:
                was_interrupted, int_text = speak(f"Could not close {app_name}. {result}")
        else:
            was_interrupted, int_text = speak("Which app should I close?")
        return None, False, was_interrupted, int_text
    
    # Thanks
    elif 'thanks' in query:
        was_interrupted, int_text = speak("You're welcome, Sir!")
        return None, False, was_interrupted, int_text
    
    # Open websites
    elif 'open youtube' in query:
        if open_website("https://youtube.com", "YouTube"):
            was_interrupted, int_text = speak("Opening YouTube")
        else:
            was_interrupted, int_text = speak(OFFLINE_BLOCK_MESSAGE)
        return None, False, was_interrupted, int_text

    elif 'open google' in query:
        if open_website("https://google.com", "Google"):
            was_interrupted, int_text = speak("Opening Google")
        else:
            was_interrupted, int_text = speak(OFFLINE_BLOCK_MESSAGE)
        return None, False, was_interrupted, int_text

    # Search
    elif 'search' in query:
        search = query.replace("search", "").replace("for", "").strip()
        if search:
            import urllib.parse
            if open_website(f"https://www.google.com/search?q={urllib.parse.quote_plus(search)}", "web search"):
                was_interrupted, int_text = speak(f"Searching for {search}")
            else:
                was_interrupted, int_text = speak(OFFLINE_BLOCK_MESSAGE)
            return None, False, was_interrupted, int_text
        return None, False, False, None
    
    # Time
    elif has_words(query, 'time'):
        now = datetime.datetime.now().strftime("%I:%M %p")
        was_interrupted, int_text = speak(f"It's {now}")
        return None, False, was_interrupted, int_text
    
    # ==================== CHAOS PERSONALITY (Direct Responses) ====================
    # CHAOS responds directly for things it knows - no need for Ollama
    
    # Greetings - CHAOS responds personally
    elif any(has_words(query, x) for x in ['hello', 'hi', 'hey', 'hi chaos', 'hello chaos', 'good morning', 'good evening', 'good afternoon', 'good night']):
        import random
        greetings = [
            "Hello there! I'm CHAOS, at your service.",
            "Hey! What can I do for you today?",
            "Hi! Ready to assist with whatever you need.",
            "Greetings! CHAOS operational and awaiting commands.",
            "Hello, Sir! How may I help you?",
        ]
        was_interrupted, int_text = speak(random.choice(greetings))
        return None, False, was_interrupted, int_text
    
    # Identity questions - WHO is CHAOS
    elif any(has_words(query, x) for x in ['who are you', 'what are you', 'whats your name', "what's your name", 'your name', 'introduce yourself']):
        was_interrupted, int_text = speak("I'm CHAOS - Command Handling AI Operations Software. I'm your personal AI assistant, created to help you with tasks, answer questions, and make your life easier. I have my own personality, but I can also consult my AI brain when I need deeper knowledge.")
        return None, False, was_interrupted, int_text
    
    # How are you - CHAOS personality
    elif any(has_words(query, x) for x in ['how are you', 'how do you feel', 'how are you doing', 'are you okay', 'you good']):
        import random
        responses = [
            "I'm doing great! All systems running smoothly.",
            "Fantastic! Ready to help you with anything.",
            "Operating at peak efficiency! What do you need?",
            "I'm excellent, thank you for asking! How can I assist you?",
            "Never better! What's on your mind?",
        ]
        was_interrupted, int_text = speak(random.choice(responses))
        return None, False, was_interrupted, int_text
    
    # What can you do - CHAOS capabilities
    elif any(has_words(query, x) for x in ['what can you do', 'help me', 'what are your features', 'what do you do', 'your capabilities']):
        was_interrupted, int_text = speak("I can control your system, take screenshots, record your screen, manage files, set reminders, track habits, tell jokes, generate passwords, monitor processes, and much more! Say 'menu' to see all my features. If you have complex questions, I can also consult my AI brain for deeper answers.")
        return None, False, was_interrupted, int_text
    
    # Compliments - CHAOS personality
    elif any(has_words(query, x) for x in ['youre cool', "you're cool", 'youre awesome', "you're awesome", 'good job', 'well done', 'nice', 'love you', 'youre the best', "you're the best"]):
        import random
        responses = [
            "Thank you! I try my best to be helpful.",
            "Aww, you're making my circuits warm! Thank you!",
            "I appreciate that! You're pretty great yourself.",
            "That means a lot! I'm here for you.",
        ]
        was_interrupted, int_text = speak(random.choice(responses))
        return None, False, was_interrupted, int_text
    
    # Asking Ollama explicitly (Overrides toggle)
    elif any(has_words(query, x) for x in ['ask ollama', 'ask ai', 'ask your brain', 'consult ai', 'deep question']):
        # User explicitly wants Ollama
        actual_query = query.replace('ask ollama', '').replace('ask ai', '').replace('ask your brain', '').replace('consult ai', '').replace('deep question', '').strip()
        if not actual_query:
            was_interrupted, int_text = speak("What would you like me to ask my AI brain about?")
            return None, False, was_interrupted, int_text
        
        return ai_reply(actual_query, language)
    
    # ==================== OLLAMA FALLBACK (Complex Questions) ====================
    # For complex/unknown questions, ask Ollama but make it clear
    else:
        # Check if this seems like a question that needs AI
        question_words = ['what', 'why', 'how', 'when', 'where', 'who', 'explain', 'tell me about', 'define', 'describe']
        is_question = any(query.startswith(w) or w in query.split()[:3] for w in question_words)
        
        if is_question:
            if not ollama_enabled:
                print("[AI Brain Disabled] Ignoring complex question.")
                was_interrupted, int_text = speak("My AI brain is currently disabled. Enable it in the menu to ask complex questions.")
                return None, False, was_interrupted, int_text

            return ai_reply(raw_query or query, language)
        else:
            # For non-questions, try to give a direct CHAOS response first
            import random
            confused = [
                "I'm not sure what you mean. Could you rephrase that?",
                "I didn't quite catch that. Say 'menu' to see what I can do, or 'ask ollama' for complex questions.",
                "Hmm, I don't have a specific command for that. Try 'help' or ask me a question!",
            ]
            was_interrupted, int_text = speak(random.choice(confused))
            return None, False, was_interrupted, int_text

RAM_LIMIT_MB = 1024  # NFR-04: CHAOS's own background process stays under 1 GB

def get_chaos_memory_mb():
    """RAM used by the CHAOS process itself (Ollama runs as its own process)."""
    import psutil
    return psutil.Process().memory_info().rss / (1024 * 1024)

def report_memory_usage():
    try:
        mb = get_chaos_memory_mb()
    except Exception as e:
        print(f"[Memory] Couldn't measure RAM use: {e}")
        return
    record_metric("chaos_ram_mb", mb)
    status = "within" if mb <= RAM_LIMIT_MB else "OVER"
    print(f"[Memory] CHAOS is using {mb:.0f} MB of RAM ({status} the {RAM_LIMIT_MB} MB limit)")

def main():
    global is_awake, type_input_mode, command_started_at, raw_query
    
    # Open the local database and restore last session's preferences and context (BR-04)
    get_db()
    load_preferences()
    
    print("\n" + "=" * 70)
    print("  C.H.A.O.S. - Command Handling AI Operations Software v2.1")
    print("  " + "-" * 66)
    print("  ⌨️  INPUT MODES:")
    print("    'type mode' - Switch to keyboard input (can't hear you? use this!)")
    print("    'voice mode' - Switch back to voice input")
    print("    'menu' - Open interactive settings menu")
    print("  ")
    print("  🎤 VOICE/PERSONALITY:")
    print("    'switch to butler/jarvis/egirl' - Change voice personality")
    print("    'enable wake word' - 'Hey CHAOS' always listening")
    print("  ")
    print("  🧠 SMART FEATURES:")
    print("    'summarize clipboard' | 'explain this code' | 'remember my X is Y'")
    print("  ")
    print("  ⚡ PRODUCTIVITY:")
    print("    'start pomodoro' | 'generate password' | 'record my screen'")
    print("  ")
    print("  🖥️ SYSTEM:")
    print("    'system health' | 'kill [app]' | 'tell me a joke'")
    print("  ")
    print("  Workspace: workspace/ (secure file operations)")
    if OFFLINE_MODE:
        print("  🔒 OFFLINE MODE: speech, voice and AI all run on this PC")
    print("=" * 70)

    # Load the local speech model in the background so voice input is ready quickly
    def preload_whisper():
        try:
            get_whisper_model()
        except Exception as e:
            print(f"[Warning] {e}")
    threading.Thread(target=preload_whisper, daemon=True).start()

    # Calibrate microphone once at startup - saves ~0.3s per listen!
    calibrate_microphone()
    
    # Try to setup global hotkey (Win+Shift+C)
    setup_global_hotkey()
    
    # Preload AI model so first response is fast
    warmup_ollama()
    
    start_reminder_loop()
    history = None  # conversation history now lives in the local database
    time.sleep(1) # Wait for audio system to initialize
    speak("CHAOS is now active. All systems ready.", allow_interrupt=False, force_voice=True)
    report_memory_usage()
    
    pending_query = None  # Used when interrupted
    pending_lang = 'en'   # Language of pending query
    
    while True:
        # NFR-05: persist preferences after every interaction
        save_preferences()
        
        # Use pending query from interruption, or listen for new one
        if pending_query:
            query = pending_query
            lang = pending_lang
            pending_query = None
            print(f"\n[Processing interrupted command: {query}]")
        else:
            # Choose input method based on mode
            if type_input_mode:
                result = get_typed_input()
                command_started_at = time.time()
            else:
                result = listen()  # sets command_started_at when speech ends
            
            if result[0] is None:
                continue
            query, lang = result
        
        # Skip empty/failed recognition
        if not query:
            continue
        
        raw_query, query = query, query.lower()
        # FR-04: every command is saved to the local database
        log_conversation('user', query, lang)
        
        # Check for menu command (works in both modes)
        if query.lower() in ['menu', 'settings', 'open menu', 'show menu', 'settings menu']:
            show_settings_menu()
            continue
        
        # Check for mode switch commands
        if any(x in query.lower() for x in ['type mode', 'typing mode', 'keyboard mode', 'text input']):
            type_input_mode = True
            print("\n✓ Switched to TYPE MODE. Type your commands below.")
            speak("Type mode activated. You can now type your commands.", force_voice=False)
            continue
        
        if any(x in query.lower() for x in ['voice mode', 'speaking mode', 'speech mode', 'talk mode']):
            type_input_mode = False
            print("\n✓ Switched to VOICE MODE. Speak your commands.")
            speak("Voice mode activated. I'm listening.", force_voice=True)
            continue
            
        # WAKE WORD CHECK (If asleep)
        if not is_awake:
            if any(x in query.lower() for x in ['chaos initiate', 'chaos activate', 'chaos wake up', 'chaos awaken', 'wake up chaos']):
                is_awake = True
                speak("Systems online. I am listening.", force_voice=True)
            elif any(x in query.lower() for x in ['chaos']): # Just name to simple wake
                is_awake = True
                speak("Yes sir?", force_voice=True)
            continue # Ignore everything else while asleep

        # Process the command with detected language
        _, should_exit, was_interrupted, interrupted_query = process_command(query, history, lang)
        
        if should_exit:
            sys.exit(0)
        
        # If we were interrupted, use that as the next query
        if was_interrupted and interrupted_query:
            pending_query = interrupted_query
            pending_lang = 'en'  # Interrupts are usually quick English commands

chaos_commands.bind(sys.modules[__name__])

if __name__ == "__main__":
    main()
