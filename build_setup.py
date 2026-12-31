"""Build dist\\C.H.A.O.S_setupfile.exe from dist\\CHAOS and build\\gestures-dist\\gestures.
Run after the two PyInstaller builds:  py -3.11 build_setup.py"""
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(ROOT, "dist", "CHAOS")
GESTURES = os.path.join(ROOT, "build", "gestures-dist", "gestures")
STUB = os.path.join(ROOT, "build", "setup-dist", "setup.exe")
OUT = os.path.join(ROOT, "dist", "C.H.A.O.S_setupfile.exe")
STORED = (".bin", ".task", ".pyd")  # large or already dense files: storing them keeps Setup quick


def files(folder, prefix=""):
    for base, _, names in os.walk(folder):
        for n in names:
            path = os.path.join(base, n)
            yield path, prefix + os.path.relpath(path, folder).replace("\\", "/")


subprocess.run([sys.executable, "-m", "PyInstaller", "installer.py", "--onefile", "--windowed", "--noconfirm", "--log-level", "ERROR", "--name", "setup",
                "--icon", os.path.join(ROOT, "chaos_new.ico"), "--add-data", os.path.join(ROOT, "chaos_new.ico") + ";.", "--distpath", os.path.dirname(STUB),
                "--workpath", os.path.join(ROOT, "build", "setup"), "--specpath", os.path.join(ROOT, "build")], cwd=ROOT, check=True)
part = OUT + ".part"
shutil.copyfile(STUB, part)
with zipfile.ZipFile(part, "a", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
    entries = [*files(APP), *files(GESTURES, "gestures/"), (STUB, "uninstall.exe")]
    for path, name in entries:
        z.write(path, name, zipfile.ZIP_STORED if name.endswith(STORED) else zipfile.ZIP_DEFLATED)
os.replace(part, OUT)
print(f"{OUT}: {os.path.getsize(OUT) / 1024 ** 2:.0f} MB, {len(entries)} files")
