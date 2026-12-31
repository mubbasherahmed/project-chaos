"""
Optional hand-gesture control (SRS-FR-27). Runs as its own process, started by the desktop app.

The webcam picture is analysed in memory by MediaPipe (21 hand landmarks) and never saved or sent.
Events are printed as JSON lines. The process ends when its input closes, so the camera is always
released when CHAOS stops.
"""
import argparse
import collections
import ctypes
import json
import math
import os
import sys
import threading
import time

import gesture_actions as ga

HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
HOLD = 0.35       # a pose must be held this long before it acts
COOLDOWN = 1.2    # pause between two custom actions
MARGIN = 0.15     # edge of the camera picture that maps to the edge of the screen


def dist(a, b):
    return math.dist((a.x, a.y), (b.x, b.y))


def fingers_up(p):
    """Which fingers are stretched: '01000' = only the index finger (thumb, index, middle, ring, little)."""
    palm = dist(p[0], p[9]) or 1e-6
    thumb = dist(p[4], p[17]) > dist(p[3], p[17]) + 0.12 * palm and dist(p[4], p[5]) > 0.55 * palm
    rest = [dist(p[tip], p[0]) > dist(p[tip - 2], p[0]) + 0.12 * palm for tip in (8, 12, 16, 20)]
    return "".join("1" if up else "0" for up in (thumb, *rest))


def classify(p):
    """One hand (21 landmarks) -> pose name."""
    palm = dist(p[0], p[9]) or 1e-6
    up = fingers_up(p)
    if dist(p[4], p[8]) < 0.28 * palm and up[2:] != "000":
        return "pinch"
    if dist(p[4], p[8]) < 0.28 * palm and dist(p[8], p[0]) > 1.1 * palm:
        return "pinch"
    if dist(p[4], p[12]) < 0.28 * palm and dist(p[12], p[0]) > 1.1 * palm:
        return "right_pinch"
    if up == "11111":
        return "palm"
    if up == "01000":
        return "point"
    if up in ("01100", "11100"):
        return "scroll"
    return next((name for name, code in ga.CUSTOM_POSES.items() if code == up), "none")


class Mouse:
    """Windows mouse and keyboard, through user32."""
    LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP, WHEEL = 2, 4, 8, 16, 0x800

    def __init__(self):
        self.u = ctypes.windll.user32
        self.u.SetProcessDPIAware()
        self.w, self.h = self.u.GetSystemMetrics(0), self.u.GetSystemMetrics(1)

    def move(self, x, y):
        self.u.SetCursorPos(int(x * (self.w - 1)), int(y * (self.h - 1)))

    def event(self, flag, data=0):
        self.u.mouse_event(flag, 0, 0, data, 0)

    def keys(self, codes):
        for k in codes:
            self.u.keybd_event(k, 0, 0, 0)
        for k in reversed(codes):
            self.u.keybd_event(k, 0, 2, 0)


class Controller:
    """Turns poses into actions. Kept apart from the camera so it can be tested without one."""

    def __init__(self, mouse, custom, emit=lambda name: None):
        self.mouse, self.custom, self.emit = mouse, custom, emit
        self.pose, self.since, self.fired, self.last_action = "none", 0.0, False, 0.0
        self.x = self.y = None
        self.dragging = False
        self.recent = collections.deque(maxlen=3)

    def update(self, points, now):
        raw = classify(points) if points else "none"
        self.recent.append(raw)
        pose = raw if self.recent.count(raw) >= 2 else self.pose  # one odd frame changes nothing
        if pose != self.pose:
            if self.dragging:
                self.mouse.event(self.mouse.LEFT_UP)
                self.dragging = False
            self.pose, self.since, self.fired = pose, now, False
            if pose == "pinch":  # press at once and hold: a short pinch is a click, two are a double click
                self.mouse.event(self.mouse.LEFT_DOWN)
                self.dragging = True
                self.emit("Pinch")
            elif pose == "right_pinch":
                self.mouse.event(self.mouse.RIGHT_DOWN)
                self.mouse.event(self.mouse.RIGHT_UP)
                self.emit("Right click")
        if not points:
            self.x = self.y = None
            return
        if pose in ("point", "pinch"):
            knuckle = points[5]  # steadier than the finger tip, and it doesn't jump when pinching
            x = min(1, max(0, (1 - knuckle.x - MARGIN) / (1 - 2 * MARGIN)))  # mirrored, like a mirror
            y = min(1, max(0, (knuckle.y - MARGIN) / (1 - 2 * MARGIN)))
            if self.x is None:
                self.x, self.y = x, y
            speed = min(1, 0.18 + 6 * math.dist((x, y), (self.x, self.y)))  # smooth when slow, quick when fast
            self.x += (x - self.x) * speed
            self.y += (y - self.y) * speed
            self.mouse.move(self.x, self.y)
        elif pose == "scroll" and now - self.since > HOLD:
            offset = 0.5 - points[9].y
            if abs(offset) > 0.1:
                self.mouse.event(self.mouse.WHEEL, int(offset * 120))
        elif pose in self.custom and not self.fired and now - self.since > HOLD and now - self.last_action > COOLDOWN:
            self.mouse.keys(ga.ACTIONS[self.custom[pose]])
            self.fired, self.last_action = True, now
            self.emit(f"{pose}: {self.custom[pose]}")

    def release(self):
        if self.dragging:
            self.mouse.event(self.mouse.LEFT_UP)
            self.dragging = False


def say(**event):
    print(json.dumps(event), flush=True)


def make_detector():
    from mediapipe.tasks.python import BaseOptions, vision
    with open(os.path.join(HERE, "models", "hand_landmarker.task"), "rb") as f:
        model = f.read()
    return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_buffer=model), running_mode=vision.RunningMode.VIDEO, num_hands=1,
        min_hand_detection_confidence=0.6, min_tracking_confidence=0.6))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="chaos_gestures.json")
    parser.add_argument("--selftest", action="store_true", help="load the hand model without opening the camera")
    args = parser.parse_args()
    import cv2
    import mediapipe as mp
    if args.selftest:
        import numpy as np
        with make_detector() as detector:
            detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480, 640, 3), np.uint8)), 1)
        say(event="selftest", ok=True)
        return
    stop = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.read(), stop.set()), daemon=True).start()
    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        if not camera.isOpened():
            say(event="error", text="No camera found, or another app is using it. Gestures are off.")
            return
        control = Controller(Mouse(), ga.load(args.config), lambda name: say(event="gesture", name=name))
        started, stamp, misses, config_time, checked = time.time(), 0, 0, 0, 0
        with make_detector() as detector:
            say(event="ready")
            while not stop.is_set():
                ok, frame = camera.read()
                if not ok:
                    misses += 1
                    if misses > 30:
                        say(event="error", text="The camera stopped sending pictures. Gestures are off.")
                        break
                    time.sleep(0.05)
                    continue
                misses = 0
                now = time.time()
                if now - checked > 2:  # pick up changes made in Settings
                    checked = now
                    changed = os.path.getmtime(args.config) if os.path.exists(args.config) else 0
                    if changed != config_time:
                        config_time, control.custom = changed, ga.load(args.config)
                stamp = max(stamp + 1, int((now - started) * 1000))
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                hands = detector.detect_for_video(image, stamp).hand_landmarks
                control.update(hands[0] if hands else None, now)
        control.release()
    finally:
        camera.release()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        say(event="error", text=f"Gestures stopped: {type(e).__name__}: {e}"[:200])
        sys.exit(1)
