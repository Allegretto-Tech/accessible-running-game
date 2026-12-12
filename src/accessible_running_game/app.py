"""
The application shell: the window, sound, speech, and menus.

Main menu items: Start running, How to play, Learn game sounds, Speech
options, and Exit. Up and Down arrows move (wrapping at the ends), Home
and End jump to the first and last item, Enter chooses, Escape goes
back (or exits from the main menu), and Control stops speech. On a
setting, like speech rate, Left and Right arrows change it.

The window draws a small text readout of the game for any sighted
helper sitting nearby, but nothing in it is needed to play.
"""

from dataclasses import dataclass, replace

import pygame

from . import config, game, sounds
from .speech import (
    HIGH,
    PITCH_RANGE,
    RATE_RANGE,
    VOLUME_RANGE,
    Speech,
    SpeechSettings,
)

FPS = 60
QUIT = "quit"


@dataclass
class MenuItem:
    label: str
    value: object = None
    description: str = ""
    action: object = None  # if set, run it and stay in the menu
    # If set, Left and Right arrows call adjust(-1 or 1), which updates
    # the label, and the new label is spoken.
    adjust: object = None

    def spoken(self, index, count):
        text = f"{self.label}, {index + 1} of {count}."
        if self.description:
            text += f" {self.description}"
        return text


class App:
    def __init__(self):
        sounds.init_mixer()
        pygame.init()

        self.screen = pygame.display.set_mode((640, 220))
        pygame.display.set_caption("Accessible Running Game")
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 30)
        self._lines = []

        self.speech = Speech(settings=SpeechSettings.load())
        self.speech.say("Loading sounds.", key="loading")
        self.speech.pump()
        self.sounds = sounds.SoundBank()

    # --------------------------------------------------------------
    # Frames
    # --------------------------------------------------------------

    def frame_dt(self):
        """
        Seconds since the last frame (also caps the frame rate). It
        also glides every playing sound's pan and volume along.
        """

        dt = self.clock.tick(FPS) / 1000.0
        self.sounds.update(dt)
        return dt

    def show_text(self, *lines):
        self._lines = list(lines)

    def draw_status(self, g):
        if g.over:
            self.show_text("Game over", f"Distance {round(g.distance)} squares")
            return
        flags = []
        if g.autopilot:
            flags.append("autopilot")
        if g.car is not None:
            flags.append(f"car: {g.car['phase']}")
        if g.rocketing:
            flags.append(f"rocket, {max(0, round(g.land_at - g.time))}s left")
        elif g.airborne:
            flags.append("in the air")
        elif g.on_platform is not None and g.on_platform.kind == "stair":
            flags.append(f"on step {g.on_platform.extra['step'] + 1}")
        elif g.on_platform is not None:
            flags.append("on a platform")
        elif g.on_bridge is not None:
            flags.append("on a bridge")
        if g.ground != "default":
            flags.append(f"{g.ground} ground")
        if g.multiplier_left:
            flags.append(f"x{g.multiplier} for {g.multiplier_left} more")
        if g.safe:
            flags.append("safe")
        self.show_text(
            f"Speed {g.speed} (top {g.cap})   Energy {round(g.energy)}%   "
            f"Lives {g.lives}   Rockets {g.rockets}   Cars {g.vehicles}",
            f"Distance {round(g.distance)} squares   Heading {round(g.heading)} deg   "
            f"Time {int(g.time) // 60}:{int(g.time) % 60:02d}   Level {g.level}",
            ", ".join(flags),
        )

    def end_frame(self):
        self.screen.fill((10, 10, 20))
        for i, line in enumerate(self._lines):
            if line:
                img = self.font.render(line, True, (230, 230, 230))
                self.screen.blit(img, (20, 20 + i * 36))
        pygame.display.flip()
        self.speech.pump()

    def close(self):
        self.speech.shutdown()
        pygame.quit()

    # --------------------------------------------------------------
    # Menus
    # --------------------------------------------------------------

    def run_menu(self, title, items, index=0, intro=""):
        """
        Returns the chosen item's value, None for Escape, or QUIT if
        the window was closed.
        """

        count = len(items)

        def announce(prefix=""):
            self.speech.say(prefix + items[index].spoken(index, count), interrupt=True)

        announce(f"{title}. {intro} " if intro else f"{title}. ")

        while True:
            self.frame_dt()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    return QUIT
                if event.type != pygame.KEYDOWN:
                    continue
                key = event.key

                if key in (pygame.K_LCTRL, pygame.K_RCTRL):
                    self.speech.stop()
                elif key == pygame.K_ESCAPE:
                    self.sounds.play("menu_back")
                    return None
                elif key in (pygame.K_UP, pygame.K_DOWN, pygame.K_w, pygame.K_s):
                    step = -1 if key in (pygame.K_UP, pygame.K_w) else 1
                    new = (index + step) % count
                    wrapped = (step < 0 and new > index) or (step > 0 and new < index)
                    index = new
                    self.sounds.play("menu_wrap" if wrapped else "menu_move")
                    announce()
                elif key in (pygame.K_HOME, pygame.K_END):
                    index = 0 if key == pygame.K_HOME else count - 1
                    self.sounds.play("menu_move")
                    announce()
                elif key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d):
                    item = items[index]
                    if item.adjust is None:
                        continue
                    step = -1 if key in (pygame.K_LEFT, pygame.K_a) else 1
                    changed = item.adjust(step)
                    # A blocked thud means it's already at the end.
                    self.sounds.play("menu_move" if changed else "speed_blocked")
                    self.speech.say(item.label, interrupt=True)
                elif key == pygame.K_F1:
                    announce(f"{title}. Use up and down arrows, then Enter. ")
                elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    item = items[index]
                    if item.adjust is not None and item.action is None:
                        announce()
                    elif item.action is not None:
                        item.action()
                    else:
                        self.sounds.play("menu_select")
                        return item.value

            self.show_text(title, items[index].label)
            self.end_frame()


# ==================================================================
# Learn game sounds
# ==================================================================


def _sound_items(app):
    s = app.sounds

    def obj(kind, pan, behind=False):
        return lambda: s.play_object(kind, pan, 0.9, behind)

    def steps(level, texture="default"):
        def play():
            s._step_count = 0
            for _ in range(3):
                s.play_footstep(level, texture)
                _wait(app, game.step_interval(level))

        return play

    def ground(texture):
        """
        Three walking steps, four running steps, then a jump landing.
        """

        def play():
            s._step_count = 0
            for level, count in ((6, 3), (22, 4)):
                for _ in range(count):
                    s.play_footstep(level, texture)
                    _wait(app, game.step_interval(level))
                _wait(app, 0.3)
            s.play_landing(texture)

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
            for level in levels:
                s.play_speed_change(level, up)
                _wait(app, 0.09)

        return play

    def fanfare(*names):
        def play():
            for name in names:
                s.play(name)
                _wait(app, 0.35)

        return play

    def car_start():
        def play():
            s.play("car_door_open", pan=-0.3)
            _wait(app, config.CAR_DOOR_SECONDS)
            s.play("car_door_close", pan=-0.3)
            _wait(app, config.CAR_KEY_SECONDS)
            s.play("car_ignition")

        return play

    def car_cruise():
        playing = []

        def play():
            if playing and playing[0] is not None and playing[0].get_busy():
                for channel in playing:
                    s.stop_channel(channel)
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
            for i in range(sounds.STAIR_PITCHES):
                s.play(f"stair_land_{i}")
                _wait(app, 0.5)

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

    playing = {"channel": None}

    def play():
        channel = playing["channel"]
        if channel is not None and channel.get_busy():
            s.stop_channel(channel)
            playing["channel"] = None
        else:
            playing["channel"] = s.play(name)

    return play


def _wait(app, seconds):
    """
    Pause briefly (for sound sequences) while keeping speech alive.
    """

    end = pygame.time.get_ticks() + int(seconds * 1000)
    while pygame.time.get_ticks() < end:
        pygame.event.pump()
        app.speech.pump()
        app.sounds.update(0.01)
        pygame.time.wait(10)


def run_sound_tutorial(app):
    items = []
    for label, description, play in _sound_items(app):
        items.append(MenuItem(label, description=description, action=play))
    return app.run_menu(
        "Learn game sounds",
        items,
        intro="Press Enter to hear each sound. Escape goes back.",
    )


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


def run_speech_options(app):
    """
    Voice, rate, pitch, and volume. Left and Right arrows change the
    one you're on, the change is heard right away, and it's saved to
    the settings file straight away so the game remembers it.
    """

    speech = app.speech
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
        voice_item.label = f"Voice: {voice_name()}"
        rate_item.label = f"Rate: {st.rate} words per minute"
        pitch_item.label = f"Pitch: {st.pitch} percent"
        volume_item.label = f"Volume: {st.volume} percent"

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

    def reset():
        change(**vars(SpeechSettings()))
        speech.say("Speech options reset to the defaults.", interrupt=True)

    if voices:
        voice_hint = f"{hint} There are {len(voices)} voices."
    else:
        voice_hint = "No voices found, so this can't be changed."
    voice_item = MenuItem("", description=voice_hint, adjust=adjust_voice)
    rate_item = MenuItem("", description=hint, adjust=adjuster("rate", RATE_RANGE))
    pitch_item = MenuItem("", description=hint, adjust=adjuster("pitch", PITCH_RANGE))
    volume_item = MenuItem(
        "", description=hint, adjust=adjuster("volume", VOLUME_RANGE)
    )
    labels()

    items = [
        voice_item,
        rate_item,
        pitch_item,
        volume_item,
        MenuItem(
            "Test speech",
            description="Press Enter to hear a sample.",
            action=lambda: speech.say(SPEECH_SAMPLE, interrupt=True),
        ),
        MenuItem(
            "Reset to defaults",
            description="Press Enter to go back to the normal voice settings.",
            action=reset,
        ),
        MenuItem("Back", "back"),
    ]
    return app.run_menu(
        "Speech options",
        items,
        intro="Changes are saved automatically. Escape goes back.",
    )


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
    "Press Escape to go back to the menu."
)


def main():
    app = App()
    try:
        _main_menu(app)
    finally:
        app.close()


def _main_menu(app):
    items = [
        MenuItem("Start running", "start"),
        MenuItem(
            "How to play",
            description="Press Enter to hear it.",
            action=lambda: app.speech.say(HOW_TO_PLAY, interrupt=True, priority=HIGH),
        ),
        MenuItem("Learn game sounds", "sounds"),
        MenuItem("Speech options", "speech"),
        MenuItem("Exit", "exit"),
    ]
    index = 0
    intro = "Welcome to Accessible Running Game. Use up and down arrows, then Enter."

    while True:
        choice = app.run_menu("Main menu", items, index, intro)
        intro = ""

        if choice == QUIT:
            return
        if choice in (None, "exit"):
            app.speech.say("Goodbye.", interrupt=True)
            _wait(app, 1.2)
            return

        index = next(i for i, item in enumerate(items) if item.value == choice)

        if choice == "start":
            result = game.run_game(app)
            if result == game.QUIT:
                return
            app.sounds.play("menu_back")
        elif choice == "sounds":
            if run_sound_tutorial(app) == QUIT:
                return
        elif choice == "speech":
            if run_speech_options(app) == QUIT:
                return
