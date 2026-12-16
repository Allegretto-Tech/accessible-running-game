"""
The application shell: menus, speech, and sound, on Soundstage Games.

Main menu items: Start running, How to play, Learn game sounds, Speech
options, and Exit. These are Soundstage Games menus: Up and Down arrows
move (wrapping at the ends), Home and End jump to the first and last
item, a letter jumps to the next item starting with it, Enter chooses,
Escape or Left Arrow closes a submenu, and Control stops speech. Sit on
an item a moment to hear its hint. On a setting, like speech rate, Left
and Right arrows change it.

The game's Speech (speech.py) is a Soundstage Games Speaker, so menus and
the game share the framework's waiting line, keys and priorities. It
keeps the game's own voice, rate, pitch, and volume settings until
Soundstage Games grows its own speech settings.
"""

from dataclasses import replace

from soundstage_games import (
    HIGH,
    App,
    BoolSetting,
    Menu,
    MenuItem,
    register_ambiences,
)
from soundstage_games.game_area import GAME_BUSES
from soundstage_games.screens import joined

from . import config, game
from .sounds import STAIR_PITCHES, SoundBank
from .speech import (
    PITCH_RANGE,
    RATE_RANGE,
    VOLUME_RANGE,
    Speech,
    SpeechSettings,
)

TITLE = "Accessible Running Game"


class Runner:
    """
    Everything the menus share: the framework App, the game's Speech,
    and its SoundBank. later() runs something after a pause, for sound
    sequences in the tutorial, and remembers it so it can be cancelled.
    """

    def __init__(self, app, speech, sounds):
        self.app = app
        self.speech = speech
        self.sounds = sounds
        self.pending = []

    def later(self, seconds, action):
        self.pending.append(self.app.after(seconds, action))

    def cancel_pending(self):
        for timer in self.pending:
            timer.cancel()
        self.pending.clear()


class RunnerMenu(Menu):
    """
    A Soundstage Games menu that says a short intro each time it opens,
    like "Press Enter to hear each sound."
    """

    def __init__(self, title, intro=""):
        super().__init__(title)
        self.intro = intro
        self._fresh = False

    def on_pushed(self):
        super().on_pushed()
        self._fresh = True

    def announce(self, prefix=""):
        if self._fresh and self.intro:
            prefix = joined(prefix, self.intro)
        self._fresh = False
        super().announce(prefix)


class SoundsMenu(RunnerMenu):
    """
    The sound tutorial. Enter plays the item's sounds without the menu's
    select click, cutting off any sequence still playing, and leaving
    the menu stops one too, along with any sound still playing.
    """

    def __init__(self, runner, title, intro=""):
        super().__init__(title, intro)
        self.runner = runner

    def activate(self):
        item = self.focused
        if item is None or item.on_activate is None:
            return
        self.runner.cancel_pending()
        item.on_activate(item)

    def on_popped(self):
        # Cancel sequences still waiting, and stop anything still
        # sounding, like a looping car, so it can't follow you into a
        # game. Only the interface bus keeps going, for the back sound.
        self.runner.cancel_pending()
        self.app.mixer.stop_buses(GAME_BUSES)
        super().on_popped()


class AdjustableItem(MenuItem):
    """
    A menu item for a setting. adjust(step) is called with -1 for Left
    Arrow and 1 for Right Arrow, and returns False if it's already at
    that end.
    """

    def __init__(self, name, adjust, hint=""):
        super().__init__(name, hint=hint)
        self.adjust = adjust


class OptionsMenu(RunnerMenu):
    """
    A menu whose AdjustableItems change with Left and Right arrows,
    saying the new value. Left Arrow on any other item still closes the
    menu, like every submenu.
    """

    def __init__(self, runner, title, intro=""):
        super().__init__(title, intro)
        self.runner = runner

    def handle_key(self, event):
        item = self.focused
        if (
            event.key in ("left", "right")
            and not event.primary
            and isinstance(item, AdjustableItem)
        ):
            self._cancel_hint()
            changed = item.adjust(-1 if event.key == "left" else 1)
            # A blocked thud means it's already at the end.
            if changed:
                self.app.sounds.play("ui.menu.move")
            else:
                self.runner.sounds.play("speed_blocked")
            self.speak(item.name)
            return True
        return super().handle_key(event)


# ==================================================================
# Learn game sounds
# ==================================================================


def _sound_items(app):
    """
    Every tutorial entry as (name, description, play). app is the
    Runner; sequences of sounds are spaced out with app.later.
    """

    s = app.sounds

    def obj(kind, pan, behind=False):
        return lambda: s.play_object(kind, pan, 0.9, behind)

    def steps(level, texture="default"):
        def play():
            s.footsteps.steps_taken = 0
            for i in range(3):
                app.later(
                    i * game.step_interval(level),
                    lambda: s.play_footstep(level, texture),
                )

        return play

    def ground(texture):
        """
        Three walking steps, four running steps, then a jump landing.
        """

        def play():
            s.footsteps.steps_taken = 0
            at = 0.0
            for level, count in ((6, 3), (22, 4)):
                for _ in range(count):
                    app.later(at, lambda lv=level: s.play_footstep(lv, texture))
                    at += game.step_interval(level)
                at += 0.3
            app.later(at, lambda: s.play_landing(texture))

        return play

    grounds = [
        (
            f"Ground: {texture}",
            f"{description} Walking, then running, then a jump landing.",
            ground(texture),
        )
        for texture, description in (
            ("default", "The gravel path you start on."),
            ("rocks", "Stones crunching and grinding under your shoes."),
            (
                "wood",
                "Hollow wooden knocks, like a boardwalk. Platforms, stairs, "
                "and bridges are always wood.",
            ),
            ("metal", "A ringing clank, like a steel grate."),
            ("tile", "Sharp, glassy clicks."),
            ("grass", "Soft swishes."),
            ("concrete", "A flat, dry slap."),
        )
    ]

    def ticks(levels, up):
        def play():
            for i, level in enumerate(levels):
                app.later(i * 0.09, lambda lv=level: s.play_speed_change(lv, up))

        return play

    def fanfare(*names):
        def play():
            for i, name in enumerate(names):
                app.later(i * 0.35, lambda n=name: s.play(n))

        return play

    def car_start():
        def play():
            s.play("car_door_open", pan=-0.3)
            app.later(
                config.CAR_DOOR_SECONDS,
                lambda: s.play("car_door_close", pan=-0.3),
            )
            app.later(
                config.CAR_DOOR_SECONDS + config.CAR_KEY_SECONDS,
                lambda: s.play("car_ignition"),
            )

        return play

    def car_cruise():
        playing = []

        def play():
            if playing and playing[0] is not None and playing[0].is_playing:
                for handle in playing:
                    s.stop_channel(handle)
                playing.clear()
                return
            playing.clear()
            playing.extend(
                (
                    s.play("car_cruise", volume=0.9, loops=-1),
                    s.play("tire_default", volume=0.85, loops=-1),
                    s.play("car_cabin", volume=0.8, loops=-1),
                )
            )

        return play

    def stair_climb():
        def play():
            for i in range(STAIR_PITCHES):
                app.later(i * 0.5, lambda n=i: s.play(f"stair_land_{n}"))

        return play

    return [
        ("Walking footsteps", "Your feet at speeds 1 to 20.", steps(6)),
        ("Running footsteps", "Your feet at speeds 21 to 30.", steps(22)),
        *grounds,
        (
            "Speeding up",
            "W or Up Arrow. Each tick is one speed level, and the pitch rises "
            "with your speed.",
            ticks(range(1, 11), True),
        ),
        (
            "Slowing down",
            "S or Down Arrow. The pitch falls with your speed.",
            ticks(range(10, 0, -1), False),
        ),
        ("Stopped", "Your speed reached 0.", lambda: s.play("speed_stopped")),
        (
            "Can't change speed",
            "You are at top speed, too tired to go faster, or already stopped.",
            lambda: s.play("speed_blocked"),
        ),
        (
            "Turning",
            "A soft click every 15 degrees you turn, in the ear you are turning "
            "toward.",
            lambda: s.play("turn_tick", pan=0.6),
        ),
        (
            "Jump takeoff",
            "Space bar. You spring into the air.",
            lambda: s.play("jump_takeoff"),
        ),
        (
            "In the air",
            "Rushing wind for the whole 2 second jump. It fades just before you land.",
            lambda: s.play("jump_air"),
        ),
        (
            "Landing",
            "Your feet hit the ground again. Each ground texture has its own landing.",
            lambda: s.play_landing("default"),
        ),
        (
            "Jumped an obstacle",
            "A bright glint as you sail over an obstacle.",
            lambda: s.play("obstacle_cleared"),
        ),
        (
            "Obstacle straight ahead",
            "A rough, buzzing double pulse. It pings faster and louder as you "
            "get closer. Turn away or jump.",
            obj("obstacle", 0.0),
        ),
        (
            "Obstacle on your left",
            "Turn right to avoid it.",
            obj("obstacle", -0.8),
        ),
        (
            "Obstacle on your right",
            "Turn left to avoid it.",
            obj("obstacle", 0.8),
        ),
        (
            "Obstacle behind you",
            "Muffled and quieter. You already got past it.",
            obj("obstacle", 0.0, behind=True),
        ),
        (
            "Energy power-up",
            "Two bright, quick chimes leaping upward. Run into it for 10 to 20 "
            "percent energy.",
            obj("energy", 0.0),
        ),
        (
            "Energy power-up on your right",
            "Turn right toward it.",
            obj("energy", 0.8),
        ),
        (
            "Extra life power-up",
            "A warm, low heartbeat chime. Run into it for one more life. With 10 "
            "lives already, you get energy instead.",
            obj("life", 0.0),
        ),
        (
            "Extra life power-up on your left",
            "Turn left toward it.",
            obj("life", -0.8),
        ),
        (
            "Rocket power-up",
            "A smooth upward whoop with a tap at the top. Run into it for one more "
            "rocket.",
            obj("rocket", 0.0),
        ),
        (
            "Car power-up",
            "A friendly two-tone bell horn, bee-boo. Run into it for one more car.",
            obj("vehicle", 0.0),
        ),
        (
            "Car collected",
            "A quick engine rev and a bright chime. You got a car.",
            lambda: s.play("vehicle_collect"),
        ),
        (
            "Calling a car",
            "V while you're standing still. The key fob chirps from where the car is "
            "parked, 30 squares ahead. You walk up to it.",
            lambda: s.play("car_chirp"),
        ),
        (
            "Getting in",
            "The door opens, then closes, then the key turns, the starter chugs, and "
            "the engine catches.",
            car_start(),
        ),
        (
            "Engine idling",
            "The engine ticking over while you wait, before you pull away and after "
            "you stop. Press Enter again to stop it.",
            _toggle(s, "car_idle"),
        ),
        (
            "Pulling away",
            "The car revs up through three gears to top speed. Press Enter again to "
            "stop it early.",
            _toggle(s, "car_accelerate"),
        ),
        (
            "Top speed",
            "The engine at top speed, with the tires rolling over gravel and the "
            "muffled hum of the cabin. Press Enter again to stop it.",
            car_cruise(),
        ),
        (
            "Obstacle rushing past on your left",
            "In the car, obstacles whoosh past, dropping in pitch as they go by.",
            lambda: s.play("car_passby", pan=-0.7),
        ),
        (
            "Obstacle rushing past on your right",
            "The same whoosh on the other side.",
            lambda: s.play("car_passby", pan=0.7),
        ),
        (
            "Car pickups",
            "The car collects five pickups on every ride. In the car their pings "
            "ring higher, above the engine: energy, then an extra life, then a "
            "multiplier.",
            fanfare("car_energy", "car_life", "car_multiplier"),
        ),
        (
            "Car slowing down",
            "The ride is over and the car slows to a stop.",
            _toggle(s, "car_decelerate"),
        ),
        (
            "Engine off",
            "The engine shudders to a stop and the key clicks back.",
            lambda: s.play("car_shutoff"),
        ),
        (
            "Parked car",
            "Hot metal ticking as the engine cools, behind you after you get out. It "
            "fades away as you run off. Press Enter again to stop it.",
            _toggle(s, "car_cooling_0"),
        ),
        (
            "Multiplier power-up",
            "Three quick dings on the same note. Run into it and your next 10 "
            "power-ups count double. Grab another while it's running for triple, "
            "then quadruple.",
            obj("multiplier", 0.0),
        ),
        (
            "Energy collected",
            "You grabbed an energy power-up.",
            lambda: s.play("energy_collect"),
        ),
        (
            "Extra life collected",
            "You grabbed an extra life.",
            lambda: s.play("life_collect"),
        ),
        (
            "Rocket collected",
            "You grabbed a rocket.",
            lambda: s.play("rocket_collect"),
        ),
        (
            "Multiplier collected",
            "Your next power-ups are boosted.",
            lambda: s.play("multiplier_collect"),
        ),
        (
            "Rocket launch",
            "R in the middle of a jump at speed 30. You blast into the sky.",
            lambda: s.play("rocket_launch"),
        ),
        (
            "Rocket flight",
            "The engine roars for as long as you fly. Here's a few seconds of it. "
            "Press Enter again to stop it early.",
            _toggle(s, "rocket_engine"),
        ),
        (
            "Rocket boost",
            "Space while you fly. A surging whoosh adds 20 more seconds in the sky, "
            "up to 2 minutes for the whole flight.",
            lambda: s.play("rocket_boost"),
        ),
        (
            "Rocket coming down",
            "The last 5 seconds of a flight. The engine fades and a falling whistle "
            "plays. Boost now and the engine fires right back up.",
            _toggle(s, "rocket_descent"),
        ),
        (
            "New level",
            "A sparkly climbing arpeggio. Every 2 minutes the game gets a little "
            "harder.",
            lambda: s.play("level_up"),
        ),
        (
            "Wall ahead",
            "Arrives 5 to 7 minutes in. A deep, low foghorn hum. It's too wide to walk "
            "around, so you have to jump it.",
            obj("wall", 0.0),
        ),
        (
            "Jump now",
            "A quick double beep leaping up. A wall, platform, step, or hurdle is in "
            "jumping range. "
            "Press Space now and you'll clear it.",
            lambda: s.play("jump_cue"),
        ),
        (
            "Platform ahead",
            "Arrives 5 to 7 minutes after walls. Two hollow wooden knocks from "
            "the front edge of a platform. Turn toward them so you land in the "
            "middle.",
            obj("platform", 0.0),
        ),
        (
            "Swarm of obstacles",
            "A crowd of buzzes all at once. That's the big group of obstacles "
            "around and under a platform. Don't run into it on foot. When you're up "
            "on the platform you hear it muffled, below you.",
            obj("field", 0.0),
        ),
        (
            "Landing on a platform",
            "A hollow wooden boom. You made it up.",
            lambda: s.play("platform_land"),
        ),
        (
            "Walking on a platform",
            "Your footsteps are wooden while you're up top.",
            steps(6, "wood"),
        ),
        (
            "Platform edge on your right",
            "A dry wooden creak. You're drifting toward that edge, so turn the other "
            "way, left.",
            lambda: s.play("platform_edge", pan=0.8),
        ),
        (
            "Off the far end",
            "A little slide down and a soft landing. You got past the swarm.",
            lambda: s.play("platform_drop"),
        ),
        (
            "Fell off the side",
            "A quick falling whistle. You stepped off the edge into the swarm.",
            lambda: s.play("platform_fall"),
        ),
        (
            "Staircase ahead",
            "Arrives 5 to 7 minutes after platforms. Three quick wooden taps "
            "climbing upward mark the front of the next step. Each step up knocks "
            "a little higher. Jump on the double beep.",
            fanfare("stair_0", "stair_1", "stair_2"),
        ),
        (
            "Climbing a staircase",
            "Landing on each step. Every step lands on a higher note, like walking "
            "up a scale. Run into a step without jumping and you lose a life.",
            stair_climb(),
        ),
        (
            "Gap ahead",
            "Arrives 5 to 7 minutes after staircases. A hollow, low moan of wind. "
            "That's a gap far too wide to go around, with a narrow bridge across it.",
            obj("gap", 0.0),
        ),
        (
            "Bridge ahead",
            "A rattle of loose wooden planks marks the start of the bridge. Turn "
            "toward it so you walk on in the middle. No jump needed.",
            obj("bridge", 0.0),
        ),
        (
            "Stepping onto a bridge",
            "A low wooden thunk and a creak as the bridge takes your weight.",
            lambda: s.play("bridge_enter"),
        ),
        (
            "Wind on a bridge",
            "Wide wind blowing on both sides while you cross. Press Enter again to "
            "stop it.",
            _toggle(s, "bridge_wind"),
        ),
        (
            "Bridge edge on your left",
            "A falling warning tone in your left ear. You're drifting toward the left "
            "edge, so turn right.",
            lambda: s.play("bridge_edge", pan=-0.9),
        ),
        (
            "Bridge edge on your right",
            "The same tone in your right ear. Turn left.",
            lambda: s.play("bridge_edge", pan=0.9),
        ),
        (
            "Autopilot on",
            "C key. Three machine beeps climbing up. The computer is steering.",
            lambda: s.play("autopilot_on"),
        ),
        (
            "Autopilot off",
            "C key again. The beeps climb down. You're steering again.",
            lambda: s.play("autopilot_off"),
        ),
        (
            "Getting tired",
            "Low energy pulled your top speed down a level.",
            lambda: s.play("tired_slowdown"),
        ),
        (
            "Heavy breathing",
            "Your energy is below 25 percent. The lower it gets, the more often "
            "you hear it.",
            lambda: s.play("breath"),
        ),
        (
            "Low energy alarm",
            "Your energy fell below 25 or 10 percent.",
            lambda: s.play("energy_warning"),
        ),
        ("Hit an obstacle", "You crashed into an obstacle.", fanfare("obstacle_hit")),
        ("Out of energy", "Your energy reached 0.", fanfare("energy_out")),
        (
            "Life lost",
            "You lost a life but can keep going.",
            lambda: s.play("life_lost"),
        ),
        (
            "Safe",
            "Ticks while you are safe for 3 seconds after losing a life.",
            fanfare("safety_tick", "safety_tick", "safety_tick"),
        ),
        ("Safety over", "Obstacles can hurt you again.", lambda: s.play("safety_over")),
        ("Game over", "No lives left.", lambda: s.play("game_over")),
    ]


def _toggle(s, name):
    """
    For long sounds: Enter starts it, Enter again stops it.
    """

    playing = {"handle": None}

    def play():
        handle = playing["handle"]
        if handle is not None and handle.is_playing:
            s.stop_channel(handle)
            playing["handle"] = None
        else:
            playing["handle"] = s.play(name)

    return play


def sound_tutorial(runner):
    menu = SoundsMenu(
        runner,
        "Learn game sounds",
        intro="Press Enter to hear each sound. Escape goes back.",
    )
    for label, description, play in _sound_items(runner):
        menu.add_item(label, lambda item, play=play: play(), hint=description)
    return menu


# ==================================================================
# Speech options
# ==================================================================

SPEECH_SAMPLE = "This is how the game will sound. Speed 12. Energy 80 percent."


def _step_number(value, limits, step):
    """
    Move a number one step within (lowest, highest, step). Returns the
    new value, or None if it's already at that end.
    """

    low, high, size = limits
    new = max(low, min(high, value + step * size))
    return None if new == value else new


def speech_options(runner):
    """
    Voice, rate, pitch, and volume. Left and Right arrows change the
    one you're on, the change is heard right away, and it's saved to
    the settings file straight away so the game remembers it.
    """

    speech = runner.speech
    voices = speech.voices()
    hint = "Left and right arrows change it."

    def voice_name():
        wanted = speech.settings.voice
        for voice_id, name in voices:
            if voice_id == wanted:
                return name
        return "System default"

    def labels():
        st = speech.settings
        voice_item.name = f"Voice: {voice_name()}"
        rate_item.name = f"Rate: {st.rate} words per minute"
        pitch_item.name = f"Pitch: {st.pitch} percent"
        volume_item.name = f"Volume: {st.volume} percent"

    def change(**fields):
        settings = replace(speech.settings, **fields)
        speech.apply(settings)
        speech.settings.save()
        labels()

    def adjust_voice(step):
        if not voices:
            return False
        # Position -1 stands for "System default", just before the list.
        ids = [voice_id for voice_id, _ in voices]
        here = ids.index(speech.settings.voice) if speech.settings.voice in ids else -1
        new = (here + 1 + step) % (len(ids) + 1) - 1
        change(voice=None if new < 0 else ids[new])
        return True

    def adjuster(name, limits):
        def adjust(step):
            new = _step_number(getattr(speech.settings, name), limits, step)
            if new is None:
                return False
            change(**{name: new})
            return True

        return adjust

    def reset(item):
        change(**vars(SpeechSettings()))
        speech.speak("Speech options reset to the defaults.")

    if voices:
        voice_hint = f"{hint} There are {len(voices)} voices."
    else:
        voice_hint = "No voices found, so this can't be changed."
    voice_item = AdjustableItem("Voice", adjust_voice, hint=voice_hint)
    rate_item = AdjustableItem("Rate", adjuster("rate", RATE_RANGE), hint=hint)
    pitch_item = AdjustableItem("Pitch", adjuster("pitch", PITCH_RANGE), hint=hint)
    volume_item = AdjustableItem("Volume", adjuster("volume", VOLUME_RANGE), hint=hint)
    labels()

    menu = OptionsMenu(
        runner,
        "Speech options",
        intro="Changes are saved automatically. Escape goes back.",
    )
    for item in (voice_item, rate_item, pitch_item, volume_item):
        menu.add_child(item)
    menu.add_item(
        "Test speech",
        lambda item: speech.speak(SPEECH_SAMPLE),
        hint="Press Enter to hear a sample.",
    )
    menu.add_item(
        "Reset to defaults",
        reset,
        hint="Press Enter to go back to the normal voice settings.",
    )
    menu.add_item("Back", lambda item: menu.close())
    return menu


# ==================================================================
# Main menu
# ==================================================================

HOW_TO_PLAY = (
    "How to play. You are running across an endless open field. Your goal is to "
    "run as far as you can. You start standing still at speed 0. "
    "Speed works like a treadmill. W or Up Arrow speeds you up and S or Down "
    "Arrow slows you down, from speed 1, a slow walk, up to speed 30, a full "
    "sprint. Speed 0 works like a pause. "
    "A or Left Arrow and D or Right Arrow turn you while you move. "
    "Obstacles make a rough, buzzing sound, and they're placed in stereo. If one "
    "sounds to your right, turn left. If it sounds to your left, turn right. Or "
    "press Space to jump. You stay in the air for 2 seconds at double speed, and "
    "nothing can hit you while you're up there. "
    "Power-ups make smooth bell sounds. Turn toward them and run into them. "
    "Energy power-ups give back 10 to 20 percent energy, and extra-life power-ups "
    "give you one more life. You can hold up to 10 lives. Once you're full, "
    "extra lives turn into energy instead. "
    "Rocket power-ups give you a rocket, and you start with one. Press R on the "
    "ground to hear how many you have. To launch one, get to speed 30, press "
    "Space to jump, then press R while you're in the air. The rocket carries you "
    "through the sky for 20 seconds at high speed, high above every obstacle, "
    "without using any energy. It's the quickest way to rack up distance. "
    "While you fly, press Space for a boost of 20 more seconds, up to 2 minutes "
    "in all. "
    "Multiplier power-ups make your next 10 power-ups count double. Grab another "
    "while it's running and it goes up to triple, then quadruple at most. "
    "While you're in a car or a rocket, W, A, S, D, and the arrow keys are "
    "locked, and the level timer pauses until you're back on your feet. "
    "Moving uses energy, and sprinting uses it much faster. Below 50 percent you "
    "get tired and your top speed drops. If energy hits 0, or you hit an obstacle, "
    "you lose a life. You start with one life. "
    "The game starts gentle, with just one obstacle in earshot at a time, and gets "
    "harder the longer you play. Every 2 minutes you hear a new level. How hard it "
    "gets also depends on your speed, so walking slowly always stays playable. "
    "At 10 minutes, walls arrive. A wall hums low and deep, and it's too wide to "
    "walk around, so you have to jump it. "
    "At 20 minutes, platforms arrive. Hollow knocks mark the front of a raised "
    "platform sitting over a big buzzing swarm of obstacles. Turn toward the knocks, "
    "jump up onto the platform, keep to the middle, since a creak means you're near "
    "an edge, and run off the far end. There's a power-up waiting on top. "
    "Past 30 minutes, the game gets harder with new kinds of obstacle rather than "
    "more speed, and each one is introduced out loud the first time you meet it. "
    "At 30 minutes, staircases arrive. Three wooden taps climbing upward mark the "
    "front of the next step. Jump onto each step on the double beep, and listen to "
    "every landing ring a little higher as you climb. Run off the top step to get "
    "down. "
    "At 34 minutes, narrow bridges arrive. A hollow moan of wind is a gap too wide "
    "to go around, and rattling planks mark the start of the bridge across it. "
    "Walk on in the middle, no jump needed. Wind blows on both sides while you "
    "cross. If a warning tone plays in one ear, you're drifting toward that edge, "
    "so turn the other way. Step off and you fall. "
    "For walls, platforms, and stairs, a quick double beep means you're in range, "
    "so jump. "
    "The ground changes as you run. Every 20 to 60 seconds you'll cross onto a "
    "new texture, like rocks, wood, metal, tile, grass, or concrete, and back to "
    "the gravel path you started on. Nothing is said, but your footsteps change. "
    "Platforms, stairs, and bridges are always wooden. "
    "Car power-ups sound like a friendly two-tone bell horn, and you start with "
    "one car. To drive, stand still at speed 0 and press V. A key fob chirps "
    "from the car, parked 30 squares ahead, and you walk up to it. The door opens "
    "and closes, the engine starts, and 5 seconds later the car pulls away up to "
    "twice your top running speed. Then you get a 30 second ride where autopilot "
    "drives and nothing can hurt you. Obstacles rush past, and the car scoops up "
    "five pickups along the way: energy, extra lives, or multipliers. Then the car "
    "slows, idles, and shuts off, and you get out. It ticks behind you as its "
    "engine cools, fading away as you run off. "
    "Press C to turn on computer autopilot. The computer steers around obstacles "
    "and toward power-ups for you, while you keep control of your speed. It's "
    "great for hearing how the game plays before you try it yourself. Press C "
    "again to take back control. "
    "In the game, press E for energy, L for lives, T for time, R for rockets, "
    "V for cars, "
    "and F1 for help. "
    "As you run, you pass through zones like a forest, a gymnasium or a "
    "spaceship, each with its own sounds and ground underfoot. In Settings, "
    "check outdoor, indoor and special zones, in any mix. With none checked, "
    "there's no ambience, and the ground under your feet just changes now "
    "and then. "
    "If you can't hear left and right well, turn on mono assist in Settings. "
    "It calls out what's coming and where, and F2 tells you everything around you. "
    "Press Escape to go back to the menu."
)


def main():
    speech = Speech(settings=SpeechSettings.load())
    app = App(
        TITLE,
        artist="Lawrence",
        speaker=speech,
        sample_rate=config.SAMPLE_RATE,
        channels=config.MIXER_CHANNELS,
        settings=game_settings(),
    )
    # The checked zones' sounds are made at startup, so a new zone never
    # pauses the run. Zones checked later are made when the next run
    # starts.
    zones = game.chosen_zones(app.settings)
    if zones:
        register_ambiences(app.sounds, *zones)
    runner = Runner(app, speech, SoundBank(app.sounds))
    app.run(main_menu(runner))


def game_settings():
    """The running game's own settings, shown first in Settings."""
    hints = {
        "Outdoor zones": (
            "Run through outdoor places, like a forest, a busy street or a "
            "transit station."
        ),
        "Indoor zones": (
            "Run through indoor places, like a mansion, a gymnasium or a stadium."
        ),
        "Special zones": (
            "Run through special places, like a train, an airplane, a "
            "spaceship or a factory."
        ),
    }
    return [
        BoolSetting(name, default=default, hint=hints[name], group="Zones")
        for name, (_, default) in game.ZONE_SETTINGS.items()
    ]


def main_menu(runner):
    app, speech = runner.app, runner.speech

    def start(item):
        app.push(game.RunningArea(runner.sounds, speech))

    def exit_game(item):
        speech.speak("Goodbye.")
        app.after(1.2, app.quit)

    menu = RunnerMenu(
        "Main",
        intro="Welcome to Accessible Running Game. Use up and down arrows, then Enter.",
    )
    menu.add_item("Start running", start)
    menu.add_item(
        "How to play",
        lambda item: speech.speak(HOW_TO_PLAY, priority=HIGH),
        hint="Press Enter to hear it.",
    )
    menu.add_submenu("Learn game sounds", sound_tutorial(runner))
    menu.add_submenu("Speech options", speech_options(runner))
    menu.add_item(
        "Settings",
        lambda item: app.open_settings(),
        hint="Sound volumes, including footsteps, mono assist and captions.",
    )
    menu.add_item("Exit", exit_game)
    return menu
