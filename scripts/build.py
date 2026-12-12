"""
Build a stand-alone copy of the game with PyInstaller.

Run it with:

    uv run task build

It clears out the last build, runs PyInstaller on
"Accessible Running Game.spec", and tells you where the finished app
is. On macOS that's "dist/Accessible Running Game.app"; on Windows and
Linux it's the "dist/Accessible Running Game" folder.
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "Accessible Running Game"
SPEC = ROOT / f"{APP_NAME}.spec"


def main():
    for folder in ("build", "dist"):
        path = ROOT / folder
        if path.exists():
            print(f"Removing the old {folder} folder.")
            shutil.rmtree(path)

    print("Building with PyInstaller. This takes a minute or two.")
    result = subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", str(SPEC)],
        cwd=ROOT,
    )
    if result.returncode != 0:
        print("The build failed. The messages above say why.")
        return result.returncode

    if sys.platform == "darwin":
        built = ROOT / "dist" / f"{APP_NAME}.app"
    else:
        built = ROOT / "dist" / APP_NAME
    if not built.exists():
        print(f"PyInstaller finished, but {built} is missing.")
        return 1
    print(f"Done! The game is at: {built}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
