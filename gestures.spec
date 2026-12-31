# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the optional gesture helper (gestures.exe), started by CHAOS.exe.
# It uses the packages in .gesture-venv, which are kept apart from the main app's packages.
# Build:  $env:PYTHONPATH=".gesture-venv\Lib\site-packages"; py -3.11 -m PyInstaller gestures.spec --noconfirm --distpath build\gestures-dist --workpath build\gestures
import os
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

venv = os.path.join(os.path.abspath("."), ".gesture-venv", "Lib", "site-packages")
a = Analysis(
    ["gesture_control.py"],
    pathex=[venv],
    binaries=collect_dynamic_libs("mediapipe"),
    datas=[(os.path.join("models", "hand_landmarker.task"), "models")] + collect_data_files("mediapipe"),
    hiddenimports=["mediapipe.tasks.python.vision"],
    excludes=["torch", "tensorflow", "keras", "jax", "scipy", "pandas", "IPython", "notebook", "PyQt5", "PyQt6", "tkinter", "transformers", "sklearn"],
    noarchive=False,
)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="gestures", console=True, upx=False, icon=["chaos_new.ico"])
coll = COLLECT(exe, a.binaries, a.datas, name="gestures", upx=False)
