"""
Spoken messages, with a polite queue so speech never gets cut off
mid-word or piles up into a backlog.

How it works
------------

pyttsx3 runs in its "external loop" mode: startLoop(False) once on the
main thread, then pump() once per frame from the game loop. macOS's
voice talks to the app through the main thread's run loop, so this
avoids the hangs and silence you get from driving it with
runAndWait() on a background thread. (Borrowed from Accessible
Survival Game.)

The waiting line, with keys, priorities, replace, max_age and text
that's a function called at the moment of speaking, now lives in
Soundstage Games: Speech is a framework Speaker, so the game speaks
with speak(text, interrupt=False, key=..., priority=...) and the
framework hands this class one sentence at a time. Priorities (LOW,
NORMAL, HIGH and URGENT) come from soundstage_games too. A higher
priority cuts off lower speech that's talking.

Every public method swallows errors: if speech breaks, the game keeps
running and messages are printed to the terminal instead.

Speech settings
---------------

The voice, rate, pitch, and volume live in a SpeechSettings object and
are saved to a small JSON file (SETTINGS_PATH), so the game remembers
them between runs. A missing or broken file just means the defaults.
"""

import itertools
import json
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from soundstage_games import Speaker

try:
    import pyttsx3
except Exception:  # pragma: no cover - missing or broken install
    pyttsx3 = None

SPEECH_RATE = 200

# Where speech settings are saved. Set ACCESSIBLE_RUNNING_GAME_SETTINGS
# to use a different file.
SETTINGS_PATH = Path(
    os.environ.get(
        "ACCESSIBLE_RUNNING_GAME_SETTINGS",
        Path.home() / ".accessible-running-game" / "speech.json",
    )
)

# (lowest, highest, step) for each adjustable setting.
RATE_RANGE = (80, 500, 20)  # words per minute
PITCH_RANGE = (50, 150, 10)  # percent of the voice's normal pitch
VOLUME_RANGE = (10, 100, 10)  # percent


@dataclass
class SpeechSettings:
    voice: object = None  # voice id; None means the system default
    rate: int = SPEECH_RATE
    pitch: int = 100
    volume: int = 100

    def clamped(self):
        def clamp(value, limits, default):
            low, high, _ = limits
            try:
                return max(low, min(high, int(value)))
            except TypeError, ValueError:
                return default

        voice = self.voice if isinstance(self.voice, str) and self.voice else None
        return SpeechSettings(
            voice,
            clamp(self.rate, RATE_RANGE, SPEECH_RATE),
            clamp(self.pitch, PITCH_RANGE, 100),
            clamp(self.volume, VOLUME_RANGE, 100),
        )

    @classmethod
    def load(cls, path=None):
        """
        Read settings from the JSON file. Anything missing, unreadable,
        or out of range falls back to the default.
        """

        try:
            data = json.loads(Path(path or SETTINGS_PATH).read_text("utf-8"))
        except OSError, ValueError:
            return cls()
        if not isinstance(data, dict):
            return cls()
        known = {k: data[k] for k in ("voice", "rate", "pitch", "volume") if k in data}
        return cls(**known).clamped()

    def save(self, path=None):
        """
        Write settings to the JSON file. Returns False if it couldn't.
        """

        path = Path(path or SETTINGS_PATH)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(self), indent=2) + "\n", "utf-8")
            return True
        except OSError as error:
            print(f"Couldn't save speech settings ({error}).")
            return False


try:
    from AppKit import NSSpeechPitchBaseProperty as _PITCH_BASE
except Exception:  # not on macOS
    _PITCH_BASE = None


def _pump_macos_run_loop():
    """
    Give the Cocoa run loop a tiny, non-blocking turn so the macOS
    voice can report "I finished that sentence" promptly.
    """

    try:
        from Foundation import NSDate, NSDefaultRunLoopMode, NSRunLoop

        NSRunLoop.currentRunLoop().runMode_beforeDate_(
            NSDefaultRunLoopMode, NSDate.dateWithTimeIntervalSinceNow_(0)
        )
    except Exception:
        pass


class Speech(Speaker):
    """
    The game's voice: pyttsx3 with the player's voice, rate, pitch and
    volume, as a Soundstage Games Speaker. The framework's line hands it
    one sentence at a time, and pyttsx3's finished-utterance event says
    when each one is done.
    """

    def __init__(self, enabled=True, settings=None):
        super().__init__()
        self._engine = None
        self._names = itertools.count()
        self._utterance = None  # the name of the sentence being spoken
        self._deadline = 0.0
        self._base_pitch = None  # the current voice's normal pitch (macOS)
        self._applied_voice = None
        self.settings = (settings or SpeechSettings()).clamped()

        if enabled and pyttsx3 is not None:
            try:
                engine = pyttsx3.init()
                engine.connect("finished-utterance", self._on_finished)
                engine.startLoop(False)
                self._engine = engine
                self._base_pitch = self._read_base_pitch()
            except Exception as error:
                print(f"Speech unavailable ({error}); printing instead.")
                self._engine = None
        self.apply(self.settings)

    # --------------------------------------------------------------
    # Voice settings
    # --------------------------------------------------------------

    def voices(self):
        """
        Every installed voice as (id, spoken name), sorted by name.
        """

        if self._engine is None:
            return []
        try:
            found = self._engine.getProperty("voices") or []
        except Exception:
            return []
        result = []
        for voice in found:
            name = voice.name or str(voice.id)
            languages = [str(lang) for lang in (voice.languages or []) if lang]
            if languages:
                name += ", " + languages[0].replace("_", " ")
            result.append((voice.id, name))
        return sorted(result, key=lambda pair: pair[1].lower())

    def apply(self, settings):
        """
        Switch to these settings right away. Never raises.
        """

        self.settings = settings.clamped()
        engine = self._engine
        if engine is None:
            return
        # On macOS, set things on the driver directly. pyttsx3 would
        # otherwise queue them until the next frame, and a queued voice
        # change would wipe out the pitch we set right after it.
        driver = self._mac_driver()
        target = driver if driver is not None else engine

        wanted = self.settings.voice
        if wanted and wanted != self._applied_voice:
            try:
                target.setProperty("voice", wanted)
                self._applied_voice = wanted
                self._base_pitch = self._read_base_pitch()
            except Exception:
                pass
        for name, value in (
            ("rate", self.settings.rate),
            ("volume", self.settings.volume / 100.0),
        ):
            try:
                target.setProperty(name, value)
            except Exception:
                pass
        self._apply_pitch(self.settings.pitch)

    def _mac_driver(self):
        driver = getattr(getattr(self._engine, "proxy", None), "_driver", None)
        tts = getattr(driver, "_tts", None)
        if (
            _PITCH_BASE is not None
            and tts is not None
            and hasattr(tts, "setObject_forProperty_error_")
        ):
            return driver
        return None

    def _mac_synth(self):
        driver = self._mac_driver()
        return driver._tts if driver is not None else None

    def _read_base_pitch(self):
        # pyttsx3 can't change pitch on macOS, so we talk to the
        # NSSpeechSynthesizer underneath it directly.
        tts = self._mac_synth()
        if tts is None:
            return None
        try:
            value = tts.objectForProperty_error_(_PITCH_BASE, None)
            if isinstance(value, tuple):
                value = value[0]
            return float(value) if value else None
        except Exception:
            return None

    def _apply_pitch(self, percent):
        tts = self._mac_synth()
        try:
            if tts is not None:
                if self._base_pitch:
                    tts.setObject_forProperty_error_(
                        self._base_pitch * percent / 100.0, _PITCH_BASE, None
                    )
            elif sys.platform != "darwin":
                # eSpeak uses 0 to 99, with 50 as normal.
                self._engine.setProperty("pitch", round(min(99, 50 * percent / 100)))
        except Exception:
            pass

    # --------------------------------------------------------------
    # The Speaker's backend parts
    # --------------------------------------------------------------

    @property
    def is_speaking(self):
        return self._utterance is not None

    def pump(self):
        """
        Let the engine work. The framework calls this once per frame,
        then hands over the next waiting sentence when this one is done.
        """

        if self._engine is not None:
            if sys.platform == "darwin":
                _pump_macos_run_loop()
            try:
                self._engine.iterate()
            except Exception:
                pass

        # Safety net in case the engine never reports "finished".
        if self._utterance and time.monotonic() > self._deadline:
            self._utterance = None

    def shutdown(self):
        engine, self._engine = self._engine, None
        if engine is None:
            return
        try:
            engine.stop()
        except Exception:
            pass
        try:
            engine.endLoop()
        except Exception:
            pass

    def _say(self, text):
        if self._engine is None:
            print(f"[speech] {text}")
            return

        # Generous estimate of how long this takes to say.
        words = max(1, len(text.split()))
        estimate = words / (self.settings.rate / 60.0) * 1.6 + 2.0
        name = f"u{next(self._names)}"
        self._utterance = name
        self._deadline = time.monotonic() + estimate

        try:
            self._engine.say(text, name)
        except Exception:
            self._utterance = None

    def _stop(self):
        self._utterance = None
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:
                pass

    def _on_finished(self, name, completed):
        if self._utterance == name:
            self._utterance = None
