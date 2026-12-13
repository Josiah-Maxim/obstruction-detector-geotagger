#!/usr/bin/env python3
"""
One-click setup for detect_video.py

Run:   python install_requirements.py

It will:
  1. Check your Python version
  2. Install the Python libraries (ultralytics/YOLO, OpenCV, requests, yt-dlp, numpy)
  3. Try to install ExifTool (reads GPS stored inside videos)
  4. Check that everything works and that best.pt is next to the script
"""

import importlib
import platform
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# (pip package name, import name)
PACKAGES = [
    ("numpy", "numpy"),
    ("opencv-python<5", "cv2"),
    ("requests", "requests"),
    ("ultralytics", "ultralytics"),  # also installs PyTorch
    ("yt-dlp", "yt_dlp"),
    ("streamlit", "streamlit"),  # the simple app (app.py)
    ("pandas", "pandas"),
    ("pytesseract", "pytesseract"),
]


def step(msg):
    print(f"\n=== {msg} ===")


def run(cmd, **kw):
    print("  $", " ".join(cmd))
    return subprocess.run(cmd, **kw)


def check_python():
    step("Checking Python")
    v = sys.version_info
    print(f"  Python {v.major}.{v.minor}.{v.micro} ({platform.system()})")
    if v < (3, 8):
        sys.exit("  Python 3.8 or newer is required. Download it from python.org")
    if v >= (3, 13):
        print("  Note: if PyTorch fails to install, use Python 3.10-3.12.")


def install_python_packages():
    step("Installing Python libraries (this can take a few minutes)")
    run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])
    # The "headless" OpenCV build has no window support and breaks the preview
    run([sys.executable, "-m", "pip", "uninstall", "-y", "opencv-python-headless"])
    failed = []
    for pkg, _ in PACKAGES:
        print(f"\n-> {pkg}")
        if run([sys.executable, "-m", "pip", "install", "--upgrade", pkg]).returncode != 0:
            failed.append(pkg)
    return failed


def install_exiftool():
    step("ExifTool (reads GPS stored inside videos)")
    if shutil.which("exiftool"):
        print("  Already installed.")
        return True

    system = platform.system()
    try:
        if system == "Windows" and shutil.which("winget"):
            run(["winget", "install", "--id", "OliverBetz.ExifTool", "-e",
                 "--accept-package-agreements", "--accept-source-agreements"])
        elif system == "Darwin" and shutil.which("brew"):
            run(["brew", "install", "exiftool"])
        elif system == "Linux" and shutil.which("apt-get"):
            prefix = [] if _is_root() else ["sudo"]
            run(prefix + ["apt-get", "install", "-y", "libimage-exiftool-perl"])
        elif system == "Linux" and shutil.which("dnf"):
            prefix = [] if _is_root() else ["sudo"]
            run(prefix + ["dnf", "install", "-y", "perl-Image-ExifTool"])
    except Exception as e:
        print(f"  Automatic install failed: {e}")

    if shutil.which("exiftool"):
        print("  ExifTool installed.")
        return True

    print("  Could not install ExifTool automatically (or you need to reopen the terminal).")
    print("  Manual install:")
    print("    Windows: download from https://exiftool.org, rename 'exiftool(-k).exe'")
    print("             to 'exiftool.exe' and put it in this folder or on your PATH.")
    print("    Mac    : brew install exiftool")
    print("    Linux  : sudo apt install libimage-exiftool-perl")
    print("  (Optional: only needed for automatic GPS from videos. --gpx and --route work without it.)")
    return False


def _is_root():
    import os
    return hasattr(os, "geteuid") and os.geteuid() == 0


def verify():
    step("Verifying installation")
    ok = True
    for pkg, mod in PACKAGES:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "")
            print(f"  OK       {pkg} {ver}")
        except Exception as e:
            ok = False
            print(f"  MISSING  {pkg}  ({e})")

    try:
        import tkinter  # noqa: F401
        print("  OK       tkinter (file browser window)")
    except Exception:
        print("  MISSING  tkinter - the file browser won't open, but pasting a path works.")
        if platform.system() == "Linux":
            print("           Fix: sudo apt install python3-tk")

    if shutil.which("exiftool"):
        print("  OK       exiftool")
    else:
        print("  MISSING  exiftool (optional)")

    weights = HERE / "best.pt"
    if weights.exists():
        print(f"  OK       best.pt found at {weights}")
    else:
        print(f"  MISSING  best.pt - copy your trained model into: {HERE}")

    for name in ("detect_video.py", "app.py"):
        if not (HERE / name).exists():
            print(f"  MISSING  {name} - put it in: {HERE}")
    return ok


def main():
    check_python()
    failed = install_python_packages()
    install_exiftool()
    ok = verify() and not failed

    step("Done" if ok else "Finished with problems")
    if ok:
        print("  Everything is ready. Start the app by double-clicking:\n")
        print("      start_app.bat        (or: python -m streamlit run app.py)\n")
        print("  Command-line version:  python detect_video.py\n")
    else:
        print("  Some libraries failed to install:", ", ".join(failed) or "see MISSING above")
        print("  Try running again, or install them manually, e.g.:")
        print("      python -m pip install -r requirements.txt")
        sys.exit(1)


if __name__ == "__main__":
    main()