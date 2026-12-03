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

On top of that sits our own queue. Only one sentence is handed to the
engine at a time, and the next one waits until the engine says it
finished. That lets us be smart about what is waiting:

    key        Messages about the same thing share a key, like
               "speed" or "energy". A new message replaces any older
               one with the same key that hasn't been spoken yet, so
               holding W never stacks up "speed 3, speed 4, speed 5".

    priority   Urgent news (you got hurt, game over) jumps ahead of
               chit-chat waiting in line, without cutting off the
               sentence currently being spoken.

    replace    If the sentence being spoken right now has the same key
               (you pressed E twice), it is fine to cut it short and
               say the fresh answer, because it's the same topic.

    max_age    Some news goes stale. "Speed 12" that waited four
               seconds is probably wrong by now, so it is dropped.

    text       Can be a function instead of a string. It is called at
               the moment of speaking, so "Energy 63 percent" is always
               the current number, not the number when you pressed E.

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
from dataclasses import asdict, dataclass, field
from pathlib import Path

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
            except (TypeError, ValueError):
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
        except (OSError, ValueError):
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

LOW = 0
NORMAL = 1
HIGH = 2
URGENT = 3


@dataclass
class _Message:
    text: object
    key: object
    priority: int
    created: float
    max_age: object
    order: int = field(default=0)

    def resolve(self):
        return self.text() if callable(self.text) else self.text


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


class Speech:
    def __init__(self, enabled=True, settings=None):
        self._engine = None
        self._queue = []
        self._counter = itertools.count()
        self._current = None  # (utterance name, key) being spoken
        self._current_deadline = 0.0
        self._base_pitch = None  # the current voice's normal pitch (macOS)
        self._applied_voice = None
        self.settings = (settings or SpeechSettings()).clamped()
        self.history = []  # everything spoken, for tests and debugging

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
    # Public API
    # --------------------------------------------------------------

    def say(
        self,
        text,
        key=None,
        priority=NORMAL,
        interrupt=False,
        replace=False,
        max_age=None,
    ):
        """
        Queue something to say. Never blocks.

        interrupt=True stops everything (current sentence and queue)
        and says this right away. Menus use it so arrowing quickly
        always speaks the item you are on now.
        """

        if not text:
            return

        now = time.monotonic()

        if interrupt:
            self.stop()
        else:
            if key is not None:
                self._queue = [m for m in self._queue if m.key != key]
                if replace and self._current and self._current[1] == key:
                    self._stop_engine()

        self._queue.append(
            _Message(text, key, priority, now, max_age, next(self._counter))
        )
        self._feed()

    def stop(self):
        """
        Silence speech right now and forget everything waiting.
        """

        self._queue.clear()
        self._stop_engine()

    def clear_pending(self):
        """
        Forget what is waiting, but let the current sentence finish.
        """

        self._queue.clear()

    @property
    def busy(self):
        return self._current is not None or bool(self._queue)

    def pump(self):
        """
        Let the engine work and hand it the next message when it is
        free. Call once per frame from the main thread.
        """

        if self._engine is not None:
            if sys.platform == "darwin":
                _pump_macos_run_loop()
            try:
                self._engine.iterate()
            except Exception:
                pass

        # Safety net in case the engine never reports "finished".
        if self._current and time.monotonic() > self._current_deadline:
            self._current = None

        self._feed()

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

    # --------------------------------------------------------------
    # Internals
    # --------------------------------------------------------------

    def _stop_engine(self):
        self._current = None
        if self._engine is not None:
            try:
                self._engine.stop()
            except Exception:
                pass

    def _on_finished(self, name, completed):
        if self._current and self._current[0] == name:
            self._current = None

    def _next_message(self):
        """
        Highest priority first; oldest first within a priority. Stale
        messages are thrown away.
        """

        now = time.monotonic()
        self._queue = [
            m for m in self._queue if m.max_age is None or now - m.created <= m.max_age
        ]
        if not self._queue:
            return None
        best = max(self._queue, key=lambda m: (m.priority, -m.order))
        self._queue.remove(best)
        return best

    def _feed(self):
        if self._current is not None:
            return

        message = self._next_message()
        if message is None:
            return

        try:
            text = message.resolve()
        except Exception:
            text = None
        if not text:
            return

        self.history.append(text)
        name = f"u{message.order}"

        if self._engine is None:
            print(f"[speech] {text}")
            return

        # Generous estimate of how long this takes to say.
        words = max(1, len(text.split()))
        estimate = words / (self.settings.rate / 60.0) * 1.6 + 2.0
        self._current = (name, message.key)
        self._current_deadline = time.monotonic() + estimate

        try:
            self._engine.say(text, name)
        except Exception:
            self._current = None
