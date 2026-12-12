# -*- mode: python ; coding: utf-8 -*-
#
# PyInstaller recipe for a stand-alone copy of the game. Don't run this
# directly: use `uv run task build` (see scripts/build.py), which
# cleans up first and tells you where the finished app ended up.
#
# On macOS this makes "Accessible Running Game.app" in dist/. On
# Windows and Linux it makes a folder in dist/ with the program inside.

import sys

APP_NAME = "Accessible Running Game"

a = Analysis(
    ["src/accessible_running_game/game_launcher.py"],
    pathex=["src"],
    binaries=[],
    datas=[],
    # pyttsx3 picks its speech driver at run time, so PyInstaller can't
    # see it being imported. Name them here so speech works when frozen.
    hiddenimports=["pyttsx3.drivers", "pyttsx3.drivers.nsss"]
    if sys.platform == "darwin"
    else ["pyttsx3.drivers", "pyttsx3.drivers.sapi5", "pyttsx3.drivers.espeak"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Test tools are installed alongside the game but never used by it.
    excludes=["pytest", "_pytest", "pluggy", "iniconfig", "taskipy"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=APP_NAME,
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=None,
        bundle_identifier="com.lawrenceper.accessiblerunninggame",
        info_plist={
            "CFBundleShortVersionString": "0.1.0",
            "NSHighResolutionCapable": True,
        },
    )
