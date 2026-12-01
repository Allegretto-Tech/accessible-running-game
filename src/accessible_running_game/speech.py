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
"""

import itertools
import sys
import time
from dataclasses import dataclass, field

try:
    import pyttsx3
except Exception:  # pragma: no cover - missing or broken install
    pyttsx3 = None

SPEECH_RATE = 200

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
    def __init__(self, enabled=True):
        self._engine = None
        self._queue = []
        self._counter = itertools.count()
        self._current = None  # (utterance name, key) being spoken
        self._current_deadline = 0.0
        self.history = []  # everything spoken, for tests and debugging

        if enabled and pyttsx3 is not None:
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", SPEECH_RATE)
                engine.connect("finished-utterance", self._on_finished)
                engine.startLoop(False)
                self._engine = engine
            except Exception as error:
                print(f"Speech unavailable ({error}); printing instead.")
                self._engine = None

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
        estimate = words / (SPEECH_RATE / 60.0) * 1.6 + 2.0
        self._current = (name, message.key)
        self._current_deadline = time.monotonic() + estimate

        try:
            self._engine.say(text, name)
        except Exception:
            self._current = None
