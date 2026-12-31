"""Gesture names and the actions they can run. Shared by the app (settings) and gesture_control.py."""
import json
import os

# Always on while gestures run (SRS-FR-27: seven built-in gestures)
BUILTIN = {
    "Point (index finger)": "Move the mouse",
    "Pinch thumb and index": "Left click; keep pinching to drag",
    "Pinch thumb and middle": "Right click",
    "Two quick pinches": "Double click",
    "Index and middle, hand up": "Scroll up",
    "Index and middle, hand down": "Scroll down",
    "Open palm": "Pause (the mouse stays still)",
}

# Extra poses the user can assign: which fingers are up (thumb, index, middle, ring, little)
CUSTOM_POSES = {"Fist": "00000", "Thumb up": "10000", "Little finger": "00001", "Thumb and little finger": "10001",
                "Three fingers": "01110", "Four fingers": "01111", "Index and little finger": "01001", "Thumb and index": "11000"}

# Windows virtual keys. No action here can delete files, shut down or close the session.
_K = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "tab": 9, "enter": 13, "esc": 27, "space": 32, "left": 0x25,
      "up": 0x26, "right": 0x27, "down": 0x28, "home": 0x24, "end": 0x23, "pgup": 0x21, "pgdn": 0x22, "f5": 0x74, "f11": 0x7A,
      "mute": 0xAD, "voldown": 0xAE, "volup": 0xAF, "next": 0xB0, "prev": 0xB1, "play": 0xB3, "back": 0xA6, "forward": 0xA7,
      "plus": 0xBB, "minus": 0xBD, "0": 0x30, "a": 0x41, "c": 0x43, "d": 0x44, "e": 0x45, "f": 0x46, "n": 0x4E, "s": 0x53,
      "t": 0x54, "v": 0x56, "y": 0x59, "z": 0x5A}
_COMBOS = {
    "Play or pause": "play", "Next track": "next", "Previous track": "prev", "Volume up": "volup", "Volume down": "voldown", "Mute": "mute",
    "Copy": "ctrl+c", "Paste": "ctrl+v", "Undo": "ctrl+z", "Redo": "ctrl+y", "Select all": "ctrl+a", "Save": "ctrl+s", "Find": "ctrl+f",
    "New tab": "ctrl+t", "Next tab": "ctrl+tab", "Previous tab": "ctrl+shift+tab", "Go back": "back", "Go forward": "forward", "Refresh": "f5",
    "Zoom in": "ctrl+plus", "Zoom out": "ctrl+minus", "Reset zoom": "ctrl+0", "Full screen": "f11", "Switch window": "alt+tab",
    "Show desktop": "win+d", "Task view": "win+tab", "File Explorer": "win+e", "Snap left": "win+left", "Snap right": "win+right",
    "Maximise window": "win+up", "Minimise window": "win+down", "Page up": "pgup", "Page down": "pgdn", "Next slide": "right",
    "Previous slide": "left", "Escape": "esc", "Enter": "enter", "C.H.A.O.S. voice mode": "win+shift+c",
}
ACTIONS = {name: [_K[k] for k in combo.split("+")] for name, combo in _COMBOS.items()}


def load(path):
    """The user's own assignments: {pose: action}. Unknown entries are ignored."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return {p: a for p, a in data.items() if p in CUSTOM_POSES and a in ACTIONS}
    except (OSError, ValueError, AttributeError):
        return {}


def save(path, pose, action):
    data = load(path)
    data.pop(pose, None)
    if action:
        data[pose] = action
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(path + ".new", path)
