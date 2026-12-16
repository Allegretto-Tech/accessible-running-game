"""
The running game itself.

The Game class holds all the rules and knows nothing about the
keyboard: the loop at the bottom of this file turns key presses into
calls like game.change_speed(+1) or game.jump(), then calls
game.update(dt, turn) once per frame. Keeping the rules separate from
the keyboard means the whole game can be tested by a script.

The world
---------

You run across an endless, open field measured in grid squares. You
have a position and a heading (the way you are facing). W and S set
your speed like a treadmill, A and D turn you. Obstacles and power-ups
appear ahead of you, wherever you happen to be facing, and every
sound is placed relative to your heading: straight ahead is centred,
things to your right are in the right ear, and things behind you are
muffled and quieter.

Movement and footsteps
----------------------

Each speed level has a step interval (1 second at speed 1, down to
0.3 seconds at speed 30) and a step length (3 squares at speed 1, up
to 10 squares at speed 30). You glide forward smoothly at
step_length / step_interval squares per second, and one footstep
plays each time a full step's worth of time has passed. So one
footstep always equals one step of 3 to 10 squares, but the sounds of
the world move smoothly instead of jumping.
"""

import math
import random
from dataclasses import dataclass, field

from soundstage_games import (
    AMBIENCES,
    HIGH,
    INDOOR,
    NORMAL,
    OUTDOOR,
    SPECIAL,
    URGENT,
    GameArea,
    Listener,
    register_ambiences,
)
from soundstage_games.footstep_sounds import SURFACES
from soundstage_games.positional import place
from soundstage_games.screens import joined

from . import config

# Results returned by run_game.


# ==================================================================
# Speed tables
# ==================================================================


def _fraction(level):
    return (level - 1) / (config.MAX_SPEED - 1)


def step_interval(level):
    """
    Seconds between footsteps at a speed level (1 to 30).
    """

    f = _fraction(level)
    return config.SLOW_STEP_INTERVAL + f * (
        config.FAST_STEP_INTERVAL - config.SLOW_STEP_INTERVAL
    )


def squares_per_step(level):
    f = _fraction(level)
    return config.SLOW_SQUARES_PER_STEP + f * (
        config.FAST_SQUARES_PER_STEP - config.SLOW_SQUARES_PER_STEP
    )


def velocity(level):
    """
    Squares per second at a speed level. Speed 0 is standing still.
    """

    if level <= 0:
        return 0.0
    return squares_per_step(level) / step_interval(level)


def drain_per_second(level):
    """
    Energy (percent) lost per second at a speed level.
    """

    if level <= 0:
        return 0.0
    ratio = level / config.MAX_SPEED
    shape = config.DRAIN_FLOOR + (1 - config.DRAIN_FLOOR) * ratio**config.DRAIN_CURVE
    return config.MAX_SPEED_DRAIN_PER_SECOND * shape


def speed_cap(energy):
    """
    Your top speed. Full speed above 50% energy; below that it drops
    gradually, all the way down to speed 3 near empty.
    """

    if energy >= config.TIRED_ENERGY:
        return config.MAX_SPEED
    cap = math.ceil(config.MAX_SPEED * energy / config.TIRED_ENERGY)
    return max(config.MIN_TIRED_SPEED_CAP, min(config.MAX_SPEED, cap))


# ==================================================================
# Things in the world
# ==================================================================


POWERUP_KINDS = ("energy", "life", "rocket", "multiplier", "vehicle")
# Big things laid out along a line instead of sitting at one point.
STRUCTURE_KINDS = ("wall", "hurdle", "platform", "field", "stair", "bridge", "gap")
# Raised things you stand on top of (and jump up onto).
RAISED_KINDS = ("platform", "stair")
# The parked car's cooling ticks, from right beside you to far away.
PARKED_STAGES = tuple(f"car_cooling_{stage}" for stage in range(6))
# Car ride phases in which the car is moving.
CAR_MOVING_PHASES = ("accelerating", "riding", "braking")
# Things that get a "jump now" double beep.
JUMP_CUE_KINDS = ("wall", "hurdle", "platform", "stair")
# Lines across your path you have to jump: walls on the ground, and
# hurdles across the top of a platform or bridge.
BARRIER_KINDS = ("wall", "hurdle")
# Things that get cleared out of your way when you lose a life.
HAZARD_KINDS = ("obstacle", "wall", "hurdle")
# Whole sections: while one is around, nothing else appears.
SECTION_KINDS = ("platform", "stair", "bridge")
# The big special obstacles, in the order they unlock. They share one
# timer (see config.SPECIAL_GAP_SECONDS).
SPECIAL_KINDS = config.SPECIAL_ORDER
# The special obstacles that can carry a hurdle across their top.
HURDLE_HOSTS = ("platform", "bridge")
# Each zone checkbox in Settings, the zones it adds, and whether it's on
# to begin with.
ZONE_SETTINGS = {
    "Outdoor zones": (OUTDOOR, True),
    "Indoor zones": (INDOOR, False),
    "Special zones": (SPECIAL, False),
}

# With every zone checkbox off there's no ambience, and your feet move
# between every footstep surface instead. "default" is the gravel path.
FREE_GROUNDS = ("default", *(name for name in SURFACES if name != "gravel"))


def chosen_zones(settings):
    """
    Every zone the player's zone checkboxes turn on, outdoor first, then
    indoor, then special. A checkbox missing from settings counts as its
    default. With none on, it's empty: no ambience, just changing ground.
    """

    zones = ()
    for name, (category, default) in ZONE_SETTINGS.items():
        if settings[name] if name in settings else default:
            zones += category
    return zones


def tire_texture(zone):
    """
    The car tyres' texture for a zone: its main ground, if the tyres
    have a sound for it, otherwise the gravel path.
    """

    main = AMBIENCES[zone].footsteps.main
    return main if main in config.GROUND_TEXTURES else "default"


# What Soundstage's mono assist calls each kind of thing, and how
# serious it is, from 1 to 5: things that cost a life first, then the
# gap, then things to jump onto, then lives and the other power-ups.
CALLOUTS = {
    "obstacle": ("obstacle", 5),
    "wall": ("wall", 5),
    "hurdle": ("hurdle", 5),
    "gap": ("gap", 4),
    "platform": ("platform", 3),
    "stair": ("stairs", 3),
    "bridge": ("bridge", 3),
    "life": ("life", 2),
    "energy": ("energy", 1),
    "rocket": ("rocket", 1),
    "multiplier": ("multiplier", 1),
    "vehicle": ("car", 1),
}


@dataclass(eq=False)
class Thing:
    """
    Something in the world. Most things sit at one point (x, y).

    Walls, platforms, stairs, bridges, and the swarms and gaps under
    them are structures: (x, y) is their anchor point, and extra holds
    their own little map:
    "f" is the direction you were running when it appeared and "r" is
    to its right, both as (x, y) unit vectors. A wall runs along "r"
    for "half" squares either side of its anchor, and so does a hurdle,
    a short wall across the top of a platform or bridge ("host"). A
    platform and its
    field start at the anchor and run "length" squares along "f",
    "half" squares to either side. A staircase is a row of "stair"
    steps laid end to end, each one higher than the last, over one
    long field. A bridge is a thin strip over a wide "gap".

    Things compare by identity (eq=False): two obstacles in the same
    spot are still two different obstacles.
    """

    kind: str  # "obstacle", a power-up kind, or a structure kind
    x: float
    y: float
    born: float
    next_ping: float = 0.0
    cleared: bool = False  # jumped over (obstacles and walls)
    extra: dict = field(default_factory=dict)

    @property
    def is_obstacle(self):
        return self.kind == "obstacle"

    @property
    def is_powerup(self):
        return self.kind in POWERUP_KINDS

    @property
    def is_structure(self):
        return self.kind in STRUCTURE_KINDS

    def local(self, x, y):
        """
        A point in this structure's own map: (along, across). along is
        how far past the anchor it is in the direction "f"; across is
        how far to the right of the middle line it is.
        """

        fx, fy = self.extra["f"]
        rx, ry = self.extra["r"]
        dx, dy = x - self.x, y - self.y
        return dx * fx + dy * fy, dx * rx + dy * ry

    def world(self, along, across):
        fx, fy = self.extra["f"]
        rx, ry = self.extra["r"]
        return (
            self.x + fx * along + rx * across,
            self.y + fy * along + ry * across,
        )


def _segment_distance(px, py, ax, ay, bx, by):
    """
    Shortest distance from point P to the line segment A-B. Used so
    that even a big step can never skip straight through an obstacle.
    """

    abx, aby = bx - ax, by - ay
    length_sq = abx * abx + aby * aby
    if length_sq == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / length_sq))
    return math.hypot(px - (ax + t * abx), py - (ay + t * aby))


def _plural(n, word, plural=None):
    return f"{n} {word}" if n == 1 else f"{n} {plural or word + 's'}"


def format_duration(total_seconds):
    """
    Speakable time: 4634 seconds becomes "1 hour, 17 minutes, and 14
    seconds". Parts that are zero are left out, so 3600 is just
    "1 hour" and 75 is "1 minute and 15 seconds".
    """

    total = max(0, int(total_seconds))
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)

    parts = []
    if hours:
        parts.append(_plural(hours, "hour"))
    if minutes:
        parts.append(_plural(minutes, "minute"))
    if seconds or not parts:
        parts.append(_plural(seconds, "second"))

    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return f"{parts[0]}, {parts[1]}, and {parts[2]}"


def _times_word(n):
    return {2: "double", 3: "triple", 4: "quadruple"}.get(n, f"times {n}")


HELP_TEXT = (
    "W or Up Arrow speeds up, S or Down Arrow slows down. Hold them to change "
    "speed quickly. Speed goes from 0, standing still, to 30. "
    "A or Left Arrow and D or Right Arrow turn you while you move. "
    "Space jumps for 2 seconds, clearing anything beneath you. "
    "E speaks your energy and speed. L speaks your lives. T speaks your time. "
    "R speaks your rockets. To launch one, get to speed 30, press Space to jump, "
    "then press R while you're in the air. While you fly, press Space for a boost "
    "of 20 more seconds, up to 2 minutes in all. "
    "While you're in a car or a rocket, W, A, S, D, and the arrow keys are locked, "
    "and the level timer pauses until you're back on your feet. "
    "The game gets harder the longer you play, with a new level every 2 minutes, "
    "and obstacles a little closer together each level. Your speed is your real "
    "difficulty: the slower you go, the gentler it gets. "
    "Every 5 to 7 minutes a new kind of obstacle arrives, in this order. "
    "First, a deep hum is a wall too wide to walk around. "
    "Next, hollow knocks are a platform over a swarm of obstacles. "
    "Jump up onto it, stay in the middle, and run off the far end. "
    "Next, rising wooden taps are a staircase. Jump onto each "
    "step on the double beep; every step lands on a higher note. "
    "Last, a hollow moan is a gap with a narrow bridge across it. "
    "Rattling planks mark the start of the bridge. Walk on and stay centered: "
    "a warning tone in one ear means you're drifting toward that edge. "
    "10 minutes after platforms arrive, some platforms have a hurdle across the "
    "top, and 10 minutes after bridges arrive, so do some bridges. A hurdle buzzes "
    "like an obstacle, but there's no room to go around it, so jump it. "
    "Between all of these you'll still steer around obstacles on the ground. "
    "For walls, platforms, stairs, and hurdles, a quick double beep means jump now. "
    "Obstacles buzz roughly. If one sounds to your right, turn left, and if it "
    "sounds to your left, turn right, or jump over it. "
    "Power-ups chime like bells. Turn toward them and run into them. "
    "A high double chime is energy, a low heartbeat chime is an extra life, "
    "a rising whoop is a rocket, and three quick dings are a multiplier, which "
    "doubles your next 10 power-ups. "
    "V calls a car, but only while you're standing still at speed 0. You walk up "
    "to it, it starts, and it drives you at high speed for 30 seconds, steered by "
    "autopilot, collecting five pickups. A two-tone bell horn is a car power-up. "
    "C turns computer autopilot on or off. The computer steers for you, and "
    "you still control your speed with W and S. "
    "Control stops speech. Press Escape twice to return to the main menu."
)


# ==================================================================
# The game
# ==================================================================


class Game:
    def __init__(self, sounds, speech, seed=None, zones=OUTDOOR):
        self.sounds = sounds
        self.speech = speech
        self.rng = random.Random(seed)

        # Two clocks. time always ticks and drives timers like pings,
        # jumps, and safety. run_time only ticks while you're moving,
        # so standing at speed 0 really is a pause: levels, walls,
        # platforms, and difficulty all wait for you.
        self.time = 0.0
        self.run_time = 0.0
        self.over = False
        self.game_over_reason = ""

        # The player.
        self.x = 0.0
        self.y = 0.0
        self.heading = 0.0  # degrees; turning right makes it bigger
        self.speed = 0  # the chosen speed level, 0 to 30
        self.energy = config.START_ENERGY
        self.lives = config.START_LIVES
        self.distance = 0.0
        self.step_timer = 0.0

        # The zone you're running through, like "forest", which brings
        # its own ambience and footsteps, and the ground texture the car
        # tyres use there. The zone changes every so often, with its own
        # random numbers so the rest of the game plays out the same
        # whichever zone you're in. With no zones, zone is None and
        # underfoot moves between every footstep surface instead.
        self.zones = tuple(zones)
        self.ground_rng = random.Random(None if seed is None else f"ground{seed}")
        self.zone = None
        self.underfoot = None
        self._next_ground()
        self.ground_clock = 0.0
        self.next_ground_change = self._ground_interval()

        # Jumping.
        self.airborne = False
        self.land_at = 0.0
        self.jump_velocity = 0.0
        self.air_channel = None

        # Rockets. A rocket flight is a very long, very fast jump.
        self.rockets = config.START_ROCKETS
        self.rocketing = False
        self.rocket_warned = False
        self.rocket_channel = None
        self.rocket_start_distance = 0.0
        self.rocket_launched_at = 0.0
        self.rocket_flights = 0
        self.rocket_boosts = 0

        # Cars. A ride is a fixed run of phases, from walking up to the
        # car to getting back out (see _tick_car). car holds the ride
        # in progress; parked is the car you got out of, ticking as it
        # cools and fading away behind you as you run off.
        self.vehicles = config.START_VEHICLES
        self.car = None
        self.parked = None
        self.car_rides = 0

        # The multiplier power-up: power-ups collected while
        # multiplier_left > 0 count multiplier times over.
        self.multiplier = 1
        self.multiplier_left = 0

        # Computer autopilot: the computer steers (and jumps only when
        # it can't steer clear in time), while you keep the speed.
        self.autopilot = False
        self.autopilot_heading = None  # the heading it last aimed for

        # Safety after losing a life.
        self.safe_until = 0.0
        self.next_safety_tick = 0.0

        # Feedback bookkeeping.
        self.turn_progress = 0.0
        self.speed_changed_at = None
        self.warned = set()
        self.next_breath = 0.0
        self.smoothed_velocity = velocity(1)

        # Stats for the final score.
        self.obstacles_jumped = 0
        self.walls_jumped = 0
        self.hurdles_jumped = 0
        self.platforms_climbed = 0
        self.stairs_climbed = 0
        self.bridges_crossed = 0
        self.walls_met = 0
        self.platforms_met = 0
        self.stairs_met = 0
        self.bridges_met = 0
        self.hurdles_met = {kind: 0 for kind in HURDLE_HOSTS}
        self.powerups_collected = 0

        # Difficulty grows with time played, a little each level.
        # Walls, platforms, stairs, and bridges unlock one after
        # another, each a random 5 to 7 minutes of level timer after
        # the one before. Hurdles start 10 minutes after their platform
        # or bridge. Levels are announced so you can hear it grow.
        self.level = 1
        self.special_on = {kind: False for kind in SPECIAL_KINDS}
        self.unlock_at = {}
        when = 0.0
        for kind in SPECIAL_KINDS:
            when += self.rng.uniform(*config.SPECIAL_UNLOCK_SECONDS)
            self.unlock_at[kind] = when
        self.hurdles_at = {
            kind: self.unlock_at[kind] + config.HURDLE_DELAY_SECONDS
            for kind in HURDLE_HOSTS
        }

        # The platform or stair step you're standing on top of, if any.
        self.on_platform = None
        self.next_edge_creak = 0.0
        # The bridge you're on (or flying over), and its wind.
        self.on_bridge = None
        self.wind_channel = None

        # The world.
        self.things = []
        self.next_obstacle_at = 15.0
        self.next_powerup_at = 90.0
        # The special obstacles share one timer. When one is due it
        # waits until you've met enough ordinary obstacles and for a
        # clear stretch, so it never lands right on top of another
        # obstacle. A newly unlocked kind always comes next, so you
        # meet it soon after it's announced.
        self.next_special_at = 0.0
        self.special_new = []
        self.last_special = None
        self.obstacles_since_special = 0
        self.last_obstacle_spawn = 0.0

        self.speech.speak(
            "Get ready. You are standing still at speed 0. Press W or Up Arrow "
            "to start moving. Press F1 any time for help.",
            interrupt=False,
            key="intro",
            priority=HIGH,
        )

    # --------------------------------------------------------------
    # Handy geometry
    # --------------------------------------------------------------

    @property
    def forward(self):
        r = math.radians(self.heading)
        return math.sin(r), math.cos(r)

    @property
    def right(self):
        r = math.radians(self.heading)
        return math.cos(r), -math.sin(r)

    def relative(self, thing):
        """
        Where a thing is compared with you: (ahead, side, distance).
        ahead is negative when it is behind you; side is positive when
        it is to your right.
        """

        return self.relative_point(*self.nearest_point(thing))

    def relative_point(self, x, y):
        dx, dy = x - self.x, y - self.y
        fx, fy = self.forward
        rx, ry = self.right
        return dx * fx + dy * fy, dx * rx + dy * ry, math.hypot(dx, dy)

    def nearest_point(self, thing):
        """
        The spot on a thing that's closest to you, which is where you
        hear it from. For a wall that's the nearest bit of the wall.
        Before you reach a platform, that's the nearest bit of its
        front edge.
        """

        if not thing.is_structure:
            return thing.x, thing.y
        along, across = thing.local(self.x, self.y)
        half = thing.extra["half"]
        across = max(-half, min(half, across))
        # Walls are a line; platforms and swarms cover an area.
        along = max(0.0, min(thing.extra.get("length", 0.0), along))
        return thing.world(along, across)

    @property
    def hearing_distance(self):
        d = self.smoothed_velocity * config.HEARING_SECONDS
        return max(config.MIN_HEARING_DISTANCE, min(config.MAX_HEARING_DISTANCE, d))

    @property
    def safe(self):
        return self.time < self.safe_until

    @property
    def driving(self):
        """
        True while the car is moving under you: pulling away, riding,
        or slowing down.
        """

        return self.car is not None and self.car["phase"] in CAR_MOVING_PHASES

    @property
    def controls_locked(self):
        """
        True while a car or a rocket has you: W, A, S, D, and the arrow
        keys do nothing, and the level timer is paused.
        """

        return self.car is not None or self.rocketing

    @property
    def invincible(self):
        """
        Nothing can hurt you while you're safe after a crash, or at
        any point while you're with your car.
        """

        return self.safe or self.car is not None

    @property
    def cap(self):
        return speed_cap(self.energy)

    @property
    def surface(self):
        """
        What your feet are on right now: wood on any platform, stair
        step, or bridge, otherwise the ground texture.
        """

        if self.on_platform is not None or self._bridge_here() is not None:
            return config.RAISED_TEXTURE
        return self.underfoot

    @property
    def footing_zone(self):
        """
        The zone whose ground your feet follow, or None while you're up
        on a platform, stair step, or bridge, which are always wood.
        """

        if self.on_platform is not None or self._bridge_here() is not None:
            return None
        return self.zone

    @property
    def walls_on(self):
        return self.special_on["wall"]

    @property
    def platforms_on(self):
        return self.special_on["platform"]

    @property
    def stairs_on(self):
        return self.special_on["stairs"]

    @property
    def bridges_on(self):
        return self.special_on["bridge"]

    # --------------------------------------------------------------
    # Player actions (called by the keyboard loop)
    # --------------------------------------------------------------

    def change_speed(self, delta, repeat=False):
        """
        repeat is True when this comes from holding the key down. A
        held key that hits a limit stays quiet instead of bonking and
        talking thirty times a second.
        """

        if self.over or self.controls_locked:
            # The car or rocket moves you; your own legs are resting.
            return

        if delta > 0:
            if self.speed >= self.cap:
                if repeat:
                    return
                self.sounds.play("speed_blocked")
                if self.cap < config.MAX_SPEED:
                    text = f"Too tired to go faster. Top speed {self.cap}."
                else:
                    text = "Top speed."
                self.speech.speak(
                    text, interrupt=False, key="speed", replace=True, max_age=2.0
                )
                self.speed_changed_at = None
                return

            starting = self.speed == 0
            self.speed += 1
            self.sounds.play_speed_change(self.speed, up=True)
            if starting and not self.airborne:
                # Your first step happens the moment you set off.
                self.sounds.play_footstep(self.speed, self.surface, self.footing_zone)
                self.step_timer = 0.0
        else:
            if self.speed <= 0:
                if not repeat:
                    self.sounds.play("speed_blocked")
                return
            self.speed -= 1
            self.sounds.play_speed_change(self.speed, up=False)

        self.speed_changed_at = self.time

    def jump(self):
        if self.over or self.car is not None:
            return
        if self.rocketing:
            self._boost_rocket()
            return
        if self.airborne or self.speed <= 0:
            return
        # Jumping off a platform: where you land decides where you are.
        self.on_platform = None
        self.airborne = True
        self.land_at = self.time + config.JUMP_DURATION
        self.jump_velocity = velocity(self.speed) * config.JUMP_SPEED_MULTIPLIER
        self.sounds.play("jump_takeoff")
        self.air_channel = self.sounds.play("jump_air")

    def speak_energy(self):
        def text():
            words = f"Energy {round(self.energy)} percent. "
            words += "Stopped." if self.speed == 0 else f"Speed {self.speed}."
            if self.cap < config.MAX_SPEED:
                words += f" Tired, top speed {self.cap}."
            return words

        self.speech.speak(
            text, interrupt=False, key="energy", priority=HIGH, replace=True
        )

    def speak_lives(self):
        self.speech.speak(
            lambda: f"{_plural(self.lives, 'life', 'lives')} left.",
            interrupt=False,
            key="lives",
            priority=HIGH,
            replace=True,
        )

    def speak_time(self):
        self.speech.speak(
            lambda: f"Time {format_duration(self.time)}.",
            interrupt=False,
            key="time",
            priority=HIGH,
            replace=True,
        )

    def press_rocket(self):
        """
        The R key. On the ground it tells you how many rockets you
        have. Mid-jump at speed 30 it launches one.
        """

        if self.over:
            return

        if self.car is not None:
            text = "Not while you're in the car. " + self._rockets_text()
        elif self.rocketing:
            left = max(0, math.ceil(self.land_at - self.time))
            text = f"Rocket flying, {_plural(left, 'second')} left."
        elif not self.airborne:
            text = self._rockets_text()
            if self.rockets:
                text += (
                    f" To launch, reach speed {config.ROCKET_LAUNCH_SPEED}, "
                    "jump, then press R in the air."
                )
        elif self.speed < config.ROCKET_LAUNCH_SPEED:
            text = (
                f"Rockets only launch at speed {config.ROCKET_LAUNCH_SPEED}. "
                f"You're at speed {self.speed}."
            )
        elif self.rockets <= 0:
            self.sounds.play("speed_blocked")
            text = "No rockets left."
        else:
            self._launch_rocket()
            return

        self.speech.speak(
            text, interrupt=False, key="rocket", priority=HIGH, replace=True
        )

    def _rockets_text(self):
        if self.rockets <= 0:
            return "No rockets."
        return f"{_plural(self.rockets, 'rocket')}."

    def _launch_rocket(self):
        self.rockets -= 1
        self.rocketing = True
        self.rocket_warned = False
        self.rocket_flights += 1
        self.rocket_start_distance = self.distance
        self.rocket_launched_at = self.time
        self.land_at = self.time + config.ROCKET_DURATION
        self.jump_velocity = (
            velocity(config.ROCKET_LAUNCH_SPEED) * config.ROCKET_SPEED_MULTIPLIER
        )

        # Up in the sky nothing on the ground matters, so the field is
        # cleared and nothing new appears until you come back down.
        self.things.clear()
        self.on_platform = None

        self.sounds.stop_channel(self.air_channel)
        self.air_channel = None
        self.sounds.play("rocket_launch")
        self.rocket_channel = self.sounds.play("rocket_engine", loops=-1)
        self.speech.speak(
            f"Rocket launched! {round(config.ROCKET_DURATION)} seconds in the sky. "
            "Press Space to boost. "
            f"{_plural(self.rockets, 'rocket')} left.",
            interrupt=False,
            key="rocket",
            priority=HIGH,
            replace=True,
        )

    def _boost_rocket(self):
        """
        Space while flying: 20 more seconds in the sky, up to two
        minutes for the whole flight. Pure fun.
        """

        longest = self.rocket_launched_at + config.ROCKET_MAX_FLIGHT_SECONDS
        room = longest - self.land_at
        if room < 0.5:
            self.sounds.play("speed_blocked")
            left = max(0, math.ceil(self.land_at - self.time))
            self.speech.speak(
                "Full power already! A flight lasts 2 minutes at most. "
                f"{format_duration(left)} left.",
                interrupt=False,
                key="rocket",
                priority=HIGH,
                replace=True,
            )
            return

        self.land_at += min(config.ROCKET_BOOST_SECONDS, room)
        self.rocket_boosts += 1
        self.sounds.play("rocket_boost")

        # If the engine had started winding down, fire it back up.
        if self.rocket_warned:
            self.rocket_warned = False
            self.sounds.stop_channel(self.rocket_channel)
            self.rocket_channel = self.sounds.play("rocket_engine", loops=-1)

        left = max(0, math.ceil(self.land_at - self.time))
        text = f"Boost! {format_duration(left)} left."
        if longest - self.land_at < 0.5:
            text += " That's full power."
        self.speech.speak(
            text, interrupt=False, key="rocket", priority=HIGH, replace=True
        )

    def _land_rocket(self):
        self.rocketing = False
        self.sounds.stop_channel(self.rocket_channel)
        self.rocket_channel = None
        flown = round(self.distance - self.rocket_start_distance)
        self.speech.speak(
            f"Touchdown! The rocket carried you {_plural(flown, 'square')}.",
            interrupt=False,
            key="rocket",
            priority=HIGH,
            replace=True,
        )

    # --------------------------------------------------------------
    # Cars
    # --------------------------------------------------------------

    def _cars_text(self):
        if self.vehicles <= 0:
            return "No cars."
        return f"{_plural(self.vehicles, 'car')}."

    def press_vehicle(self):
        """
        The V key. Standing still with a car to spare, it calls one: the
        car parks 30 squares ahead and you walk up to it. Otherwise it
        tells you what you need.
        """

        if self.over:
            return

        if self.car is not None:
            text = "You're with your car. " + self._cars_text()
        elif self.vehicles <= 0:
            self.sounds.play("speed_blocked")
            text = "No cars left. Look for car power-ups."
        elif self.rocketing or self.airborne:
            text = "Not while you're in the air. " + self._cars_text()
        elif self.speed > 0:
            text = (
                "Stop first. A car only comes when you're standing still. "
                + self._cars_text()
            )
        elif self.on_platform is not None or self._bridge_here() is not None:
            text = "There's no room for a car up here. " + self._cars_text()
        else:
            self._call_car()
            return

        self.speech.speak(text, interrupt=False, key="car", priority=HIGH, replace=True)

    def _call_car(self):
        self.vehicles -= 1
        self.car_rides += 1
        self._stop_parked()

        # Like a rocket launch, the road is cleared for the ride.
        self.things.clear()
        self.on_platform = None

        fx, fy = self.forward
        self.car = {
            "phase": "walkup",
            "since": self.time,
            "x": self.x + fx * config.CAR_DISTANCE,
            "y": self.y + fy * config.CAR_DISTANCE,
            "speed": 0.0,
            "events": [],
            "engine": None,
            "tires": None,
            "tire_texture": None,
            "cabin": None,
            "pickups": [],
            "collected": [],
            "ride_start": None,
            "duck_until": 0.0,
        }
        self.step_timer = 0.0
        self.sounds.play_footstep(
            config.CAR_WALK_SPEED, self.surface, self.footing_zone
        )
        # The key fob chirps from the car, so you can hear where it is.
        self.sounds.play("car_chirp")
        self.speech.speak(
            f"Car! It's {round(config.CAR_DISTANCE)} squares ahead. Walking to it. "
            f"{_plural(self.vehicles, 'car')} left.",
            interrupt=False,
            key="car",
            priority=HIGH,
            replace=True,
        )

    def _car_top_speed(self):
        return velocity(config.MAX_SPEED) * config.CAR_SPEED_MULTIPLIER

    def _car_velocity(self):
        """
        How fast the car (or your walk up to it) moves you, in squares
        per second.
        """

        if self.car["phase"] == "walkup":
            return velocity(config.CAR_WALK_SPEED)
        return self.car["speed"]

    def _car_phase(self, phase):
        self.car["phase"] = phase
        self.car["since"] = self.time

    def _car_later(self, seconds, action):
        self.car["events"].append((self.time + seconds, action))

    def _car_engine(self, name, loop=False, fade_out=300, fade_in=0):
        """
        Swap the engine sound: fade the old one out, start the new one.
        """

        car = self.car
        self.sounds.fade_channel(car["engine"], fade_out)
        car["engine"] = self.sounds.play(
            name, volume=0.9, loops=-1 if loop else 0, fade_ms=fade_in
        )

    def _tick_car(self, dt):
        """
        Run the car ride, phase by phase:

            walkup        you walk up to the parked car
            boarding      door opens, door closes, the key turns
            warmup        the engine idles for 5 seconds
            accelerating  the car pulls away up to top speed
            riding        30 seconds at top speed, five pickups
            braking       the car slows to a stop
            idling        the engine idles for 5 seconds
            shutoff       the engine stops, then you get out
        """

        car = self.car
        if car is None:
            self._tick_parked()
            return

        due = [e for e in car["events"] if e[0] <= self.time]
        car["events"] = [e for e in car["events"] if e[0] > self.time]
        for _, action in due:
            action()
            if self.car is None:
                return

        phase = car["phase"]
        elapsed = self.time - car["since"]
        top = self._car_top_speed()

        if phase == "walkup":
            ahead, _, _ = self.relative_point(car["x"], car["y"])
            if ahead <= 0.3:
                self.x, self.y = car["x"], car["y"]
                self._car_board()
        elif phase == "accelerating":
            u = min(1.0, elapsed / config.CAR_ACCEL_SECONDS)
            car["speed"] = top * u * u * (3 - 2 * u)
            if u >= 1.0:
                self._car_ride()
        elif phase == "riding":
            if elapsed >= config.CAR_RIDE_SECONDS:
                self._car_brake()
            else:
                self._car_pickups()
        elif phase == "braking":
            u = min(1.0, elapsed / config.CAR_BRAKE_SECONDS)
            car["speed"] = top * (1 - u * u * (3 - 2 * u))
            self._car_pickups()
            if u >= 1.0:
                self._car_stop()

        self._car_audio()
        self._car_passbys()

    def _car_board(self):
        self._car_phase("boarding")
        self.sounds.play("car_door_open", pan=-0.3)
        self._car_later(config.CAR_DOOR_SECONDS, self._car_door_shut)
        key = config.CAR_DOOR_SECONDS + config.CAR_KEY_SECONDS
        self._car_later(key, lambda: self.sounds.play("car_ignition"))
        self._car_later(key + config.CAR_CRANK_SECONDS, self._car_started)

    def _car_door_shut(self):
        self.sounds.play("car_door_close", pan=-0.3)
        # Inside now: the cabin's quiet room tone.
        self.car["cabin"] = self.sounds.play(
            "car_cabin", volume=0.3, loops=-1, fade_ms=400
        )

    def _car_started(self):
        self._car_phase("warmup")
        # The ignition's own tail settles into idle; the loop takes over.
        self._car_engine("car_idle", loop=True, fade_in=600)
        self._car_later(config.CAR_WARMUP_SECONDS, self._car_pull_away)

    def _car_pull_away(self):
        self._car_phase("accelerating")
        self._car_engine("car_accelerate", fade_out=250)
        self._car_tires(self.ground)
        self.speech.speak(
            "Hold on!", interrupt=False, key="car", priority=HIGH, replace=True
        )

    def _car_ride(self):
        car = self.car
        self._car_phase("riding")
        car["speed"] = self._car_top_speed()
        car["ride_start"] = self.time
        self._car_engine("car_cruise", loop=True, fade_out=200, fade_in=150)

        # One pickup collected at a random moment inside each slot of
        # the ride. Each appears a moment before the car reaches it.
        slot = config.CAR_RIDE_SECONDS / config.CAR_PICKUPS
        car["pickups"] = []
        for k in range(config.CAR_PICKUPS):
            reach_at = self.time + slot * k + self.rng.uniform(0.3, slot - 0.3)
            show_at = max(self.time, reach_at - config.CAR_PICKUP_LEAD)
            car["pickups"].append((show_at, reach_at))

        self.speech.speak(
            f"Top speed! {round(config.CAR_RIDE_SECONDS)} second ride. Autopilot is "
            "driving, and nothing can hurt you.",
            interrupt=False,
            key="car",
            priority=HIGH,
            replace=True,
        )

    def _car_pickups(self):
        """
        Put each scheduled pickup on the road, straight ahead, exactly
        where the car will be when it's due. Anything the car somehow
        misses, it scoops up anyway as it passes: it's a wide car.
        """

        car = self.car
        waiting = []
        for show_at, reach_at in car["pickups"]:
            if self.time < show_at:
                waiting.append((show_at, reach_at))
                continue
            ahead = car["speed"] * max(0.0, reach_at - self.time)
            fx, fy = self.forward
            x, y = self.x + fx * ahead, self.y + fy * ahead
            # Clear any obstacle sitting on it.
            self.things = [
                t
                for t in self.things
                if not (t.is_obstacle and math.hypot(t.x - x, t.y - y) < 8.0)
            ]
            kinds, weights = zip(*config.CAR_PICKUP_KINDS, strict=True)
            kind = self.rng.choices(kinds, weights)[0]
            pickup = Thing(kind, x, y, born=self.time - config.FADE_IN_SECONDS)
            pickup.next_ping = self.time
            pickup.extra["car"] = True
            self.things.append(pickup)
        car["pickups"] = waiting

        for thing in list(self.things):
            if thing.extra.get("car") and self.relative(thing)[0] < 0:
                self._collect(thing)

    def _car_brake(self):
        self._car_phase("braking")
        self._car_engine("car_decelerate", fade_out=250)
        self.speech.speak(
            "Ride over. Slowing down.",
            interrupt=False,
            key="car",
            priority=HIGH,
            replace=True,
        )

    def _car_stop(self):
        car = self.car
        self._car_phase("idling")
        car["speed"] = 0.0
        self._car_engine("car_idle", loop=True, fade_out=300, fade_in=300)
        self.sounds.fade_channel(car["tires"], 400)
        car["tires"] = car["tire_texture"] = None
        self._car_later(config.CAR_IDLE_SECONDS, self._car_shutoff)

    def _car_shutoff(self):
        self._car_phase("shutoff")
        self._car_engine("car_shutoff", fade_out=150)
        self._car_later(config.CAR_SHUTOFF_SECONDS, self._car_open_to_leave)

    def _car_open_to_leave(self):
        self.sounds.play("car_door_open", pan=-0.3)
        self.sounds.fade_channel(self.car["cabin"], 500)
        self.car["cabin"] = None
        self._car_later(config.CAR_DOOR_SECONDS, self._car_leave)

    def _car_leave(self):
        """
        Out of the car. You're standing just in front of it, so it's
        behind you, ticking as its engine cools.
        """

        car, self.car = self.car, None
        self.sounds.play("car_door_close", pan=-0.2, volume=0.8)
        self.sounds.fade_channel(car["engine"], 200)
        fx, fy = self.forward
        self.parked = {"x": self.x - fx * 3.0, "y": self.y - fy * 3.0}
        self.parked.update(stage=None, channel=None)
        self.step_timer = 0.0
        self.speech.speak(
            "Engine off. The car is behind you. Press W to run.",
            interrupt=False,
            key="car",
            priority=HIGH,
            replace=True,
        )

    def _car_tires(self, texture):
        """
        Start the tyre noise for a ground texture, crossfading from the
        old one.
        """

        car = self.car
        self.sounds.fade_channel(car["tires"], 400)
        car["tires"] = self.sounds.play(
            f"tire_{texture}", volume=0.0, loops=-1, fade_ms=400
        )
        car["tire_texture"] = texture

    def _car_audio(self):
        """
        Engine, tyres, and cabin follow the car's speed. Collecting a
        pickup ducks them for a moment so its chime rings out.
        """

        car = self.car
        frac = car["speed"] / self._car_top_speed()
        duck = 0.55 if self.time < car["duck_until"] else 1.0
        self.sounds.set_pan(car["engine"], 0.0, 0.9 * duck)
        if car["tire_texture"] is not None:
            if self.ground != car["tire_texture"]:
                self._car_tires(self.ground)
            self.sounds.set_pan(car["tires"], 0.0, 0.85 * frac**0.8 * duck)
        self.sounds.set_pan(car["cabin"], 0.0, (0.3 + 0.5 * frac) * duck)

    def _car_passbys(self):
        """
        Obstacles rushing past: each one whooshes by with a Doppler
        drop, swinging from in front, past your side, to behind you.
        """

        if not self.driving:
            return
        lead = self.car["speed"] * 0.3
        for thing in self.things:
            if not thing.is_obstacle:
                continue
            ahead, side, dist = self.relative(thing)
            pan = side / dist if dist > 0.01 else 0.0
            channel = thing.extra.get("passby")
            if channel is None:
                if (
                    not thing.extra.get("passed")
                    and 0 < ahead <= lead
                    and abs(side) < 30
                ):
                    thing.extra["passed"] = True
                    volume = 1.0 / (1.0 + abs(side) / 8.0)
                    thing.extra["passby_volume"] = volume
                    thing.extra["passby"] = self.sounds.play("car_passby", pan, volume)
            else:
                self.sounds.set_pan(channel, pan, thing.extra["passby_volume"])

    def _tick_parked(self):
        """
        The car you left behind: its cooling engine ticks where it
        stands, and as you run off it fades into the distance, a little
        lower, duller, and quieter, until it's gone.
        """

        p = self.parked
        if p is None:
            return
        _, side, dist = self.relative_point(p["x"], p["y"])
        if dist >= config.CAR_FADE_DISTANCE:
            self._stop_parked()
            return
        stages = len(PARKED_STAGES)
        stage = min(stages - 1, int(dist / config.CAR_FADE_DISTANCE * stages))
        if stage != p["stage"]:
            self.sounds.fade_channel(p["channel"], 300)
            p["channel"] = self.sounds.play(
                PARKED_STAGES[stage], volume=0.0, loops=-1, fade_ms=300
            )
            p["stage"] = stage
        volume = 0.8 * (1.0 - dist / config.CAR_FADE_DISTANCE) ** 1.5
        pan = side / dist if dist > 0.01 else 0.0
        self.sounds.set_pan(p["channel"], pan, volume)

    def _stop_parked(self):
        if self.parked is not None:
            self.sounds.fade_channel(self.parked["channel"], 500)
            self.parked = None

    def locked_key(self):
        """
        A movement or steering key pressed while a car or rocket has
        you: a soft bonk, and a reminder that doesn't pile up.
        """

        if self.over:
            return
        self.sounds.play("speed_blocked", volume=0.6)
        what = "the car" if self.car is not None else "the rocket"
        self.speech.speak(
            f"Movement keys are locked while you're in {what}.",
            interrupt=False,
            key="locked",
            replace=True,
            max_age=2.0,
        )

    def speak_help(self):
        self.speech.speak(
            HELP_TEXT, interrupt=False, key="help", priority=NORMAL, replace=True
        )

    def toggle_autopilot(self):
        """
        The C key. The computer takes over steering, so you can sit
        back and listen to how the game plays. Speed stays yours.
        """

        if self.over:
            return
        self.autopilot = not self.autopilot
        self.autopilot_heading = None
        if self.autopilot:
            self.sounds.play("autopilot_on")
            text = (
                "Autopilot on. The computer is steering. "
                "You still control speed with W and S. Press C to take back control."
            )
            if self.speed == 0:
                text += " Press W to start moving."
        else:
            self.sounds.play("autopilot_off")
            text = "Autopilot off. You're steering."
        self.speech.speak(
            text, interrupt=False, key="autopilot", priority=HIGH, replace=True
        )

    # --------------------------------------------------------------
    # Autopilot brain
    # --------------------------------------------------------------

    def _autopilot_turn(self):
        """
        Pick the best direction to run in and return which way to turn
        (-1, 0, or +1) to face it.

        It tries lots of directions, from sharp left to sharp right,
        and scores each one like a straight line drawn out in front of
        you: obstacles on the line cost a lot (more when they're
        close), power-ups on the line earn points, and turning far off
        your current path costs a little so it doesn't zig-zag.
        """

        if (self.speed <= 0 and not self.driving) or self.rocketing:
            return 0

        lookahead = max(self.hearing_distance, 1.0)
        section = self._section_ahead()
        seen = []
        for thing in self.things:
            if thing.is_structure:
                continue
            ahead, side, dist = self.relative(thing)
            if ahead <= 0 or dist > lookahead:
                continue
            if thing.is_obstacle and thing.cleared:
                continue
            if thing.is_powerup and section is not None:
                # With a platform, staircase, or bridge coming up, only
                # go for power-ups on its strip: chasing one off to the
                # side would leave you off line and falling.
                _, across = section.local(thing.x, thing.y)
                if abs(across) > section.extra["half"]:
                    continue
            seen.append((thing, ahead, side, dist))

        # Candidate directions, in degrees relative to where you face,
        # plus the exact direction of every power-up so it can aim
        # straight at one.
        span = config.AUTOPILOT_MAX_ANGLE
        candidates = list(range(-span, span + 1, config.AUTOPILOT_ANGLE_STEP))
        for thing, ahead, side, _ in seen:
            if not thing.is_obstacle:
                angle = math.degrees(math.atan2(side, ahead))
                if abs(angle) <= span:
                    candidates.append(angle)

        # A platform ahead pulls it toward the platform's middle line.
        lineup = self._platform_lineup_angle()
        if lineup is not None and abs(lineup) <= span:
            candidates.append(lineup)

        best_angle, best_score = 0.0, -math.inf
        for angle in candidates:
            score = self._autopilot_score(angle, seen, lookahead)
            if lineup is not None:
                score -= 1.5 * abs(angle - lineup)
            if score > best_score:
                best_angle, best_score = angle, score

        self.autopilot_heading = (self.heading + best_angle) % 360.0

        self._autopilot_jump(seen)
        # Walls and platforms: jump on the beep, just like you would.
        if not self.airborne and self._structures_in_jump_range():
            self.jump()

        if abs(best_angle) < config.AUTOPILOT_DEADBAND:
            return 0
        return 1 if best_angle > 0 else -1

    def _platform_lineup_angle(self):
        """
        If a platform, staircase, or bridge is coming up (or you're on
        one), the turn in degrees that points you at a spot on its
        middle line a little way ahead. None if there's nothing to line
        up with.

        Bridges are narrow, so it aims at a closer spot there, which
        holds you much tighter to the middle line.
        """

        thing = self._section_ahead()
        if thing is not None:
            along, _ = thing.local(self.x, self.y)
            if thing.kind == "bridge":
                lead = max(8.0, 0.35 * velocity(max(1, self.speed)))
            else:
                lead = 25.0
            target = thing.world(max(along, 0.0) + lead, 0.0)
            ahead, side, _ = self.relative_point(*target)
            return math.degrees(math.atan2(side, ahead))
        return None

    def _section_ahead(self):
        """
        The platform, staircase step, or bridge coming up or underfoot,
        if any.
        """

        for thing in self.things:
            if thing.kind not in SECTION_KINDS:
                continue
            along, _ = thing.local(self.x, self.y)
            if along <= thing.extra["length"]:
                return thing
        return None

    def _autopilot_score(self, angle, seen, lookahead):
        r = math.radians(angle)
        cos_a, sin_a = math.cos(r), math.sin(r)
        score = 0.0

        for thing, ahead, side, _ in seen:
            along = ahead * cos_a + side * sin_a
            if along <= 0:
                continue
            off_line = abs(side * cos_a - ahead * sin_a)
            closeness = 1.0 - min(1.0, along / lookahead)

            if thing.is_obstacle:
                clear = config.AUTOPILOT_OBSTACLE_CLEARANCE
                if off_line < clear:
                    score -= 100.0 * (1.0 - off_line / clear) * (1.0 + 3.0 * closeness)
            elif off_line < config.POWERUP_COLLECT_RADIUS:
                value = 30.0
                if thing.kind == "energy" and self.energy < config.TIRED_ENERGY:
                    value = 60.0
                if thing.extra.get("car"):
                    value = 200.0  # the car's pickups are a sure thing
                score += value * (1.0 + closeness)

        # Prefer running straight, and prefer sticking with the last plan.
        score -= 0.15 * abs(angle)
        if self.autopilot_heading is not None:
            change = (self.heading + angle - self.autopilot_heading + 180.0) % 360.0
            score -= 0.1 * abs(change - 180.0)
        return score

    def _autopilot_jump(self, seen):
        """
        A last resort: jump when an obstacle is right on your path and
        too close to steer around.
        """

        if self.airborne or self.invincible:
            return
        reach = velocity(self.speed) * config.AUTOPILOT_JUMP_SECONDS + 2.0
        for thing, ahead, side, _ in seen:
            if (
                thing.is_obstacle
                and ahead < reach
                and abs(side) < config.OBSTACLE_HIT_RADIUS + 0.75
            ):
                self.jump()
                return

    # --------------------------------------------------------------
    # The frame update
    # --------------------------------------------------------------

    def update(self, dt, turn=0):
        """
        Advance the game by dt seconds. turn is -1 (turning left),
        0, or +1 (turning right).
        """

        if self.over:
            return

        self.time += dt
        # The level timer counts time spent moving on your own feet. It
        # pauses for car rides and rocket flights, and picks up where it
        # left off when they end.
        if (self.speed > 0 or self.airborne) and not self.controls_locked:
            self.run_time += dt
        self._check_level()

        # On autopilot the computer steers, but holding A or D still
        # nudges you yourself. In a car, autopilot always drives, and
        # in a car or a rocket your own steering is locked.
        if self.car is not None:
            turn = self._autopilot_turn() if self.driving else 0
        elif self.controls_locked:
            turn = 0
        elif self.autopilot and not turn:
            turn = self._autopilot_turn()

        self._announce_speed()
        self._tick_car(dt)
        self._turn(dt, turn)
        self._move(dt)
        if self.over:
            return
        self._drain_energy(dt)
        if self.over:
            return
        self._tick_safety()
        self._tick_ground(dt)
        self._tick_bridge()
        if self.over:
            return
        self._cue_jumps()
        self._spawn()
        self._despawn()
        self._ping_things()

    # --------------------------------------------------------------
    # Levels and difficulty
    # --------------------------------------------------------------

    def _check_level(self):
        """
        Announce each new level, and unlock walls and platforms when
        their time comes.
        """

        level = 1 + int(self.run_time // config.LEVEL_SECONDS)
        news = []
        if level > self.level:
            self.level = level
            news.append(f"Level {level}!")
        # Stairs and bridges are introduced when you first meet one
        # (see _place_stairs and _place_bridge), so they just switch on.
        for kind in SPECIAL_KINDS:
            if self.special_on[kind] or self.run_time < self.unlock_at[kind]:
                continue
            self.special_on[kind] = True
            self.special_new.append(kind)
            self.next_special_at = min(self.next_special_at, self.distance)
            if kind in self._UNLOCK_NEWS:
                news.append(self._UNLOCK_NEWS[kind])
        if not news:
            return
        if len(news) == 1 and level == self.level and news[0].startswith("Level"):
            news.append(self._level_flavor())
        self.sounds.play("level_up")
        self.speech.speak(
            " ".join(news), interrupt=False, key="level", priority=HIGH, replace=True
        )

    _UNLOCK_NEWS = {
        "wall": (
            "Walls! From now on you'll meet walls too wide to walk around. "
            "They hum low and deep. When you hear the quick double beep, jump."
        ),
        "platform": (
            "Platforms! Listen for hollow knocks in front of a buzzing swarm of "
            "obstacles. Line up with the knocks, jump on the double beep to land "
            "on the platform, stay in the middle away from the creaking edges, "
            "and run off the far end."
        ),
    }

    def _level_flavor(self):
        if self._time_ramp() >= 1.0:
            return "You're at full difficulty. Keep it going!"
        return self.rng.choice(
            (
                "More obstacles ahead.",
                "Things are speeding up.",
                "Obstacles are getting closer together.",
                "Stay sharp.",
            )
        )

    def _time_ramp(self):
        """
        How far through the difficulty ramp you are, 0 to 1. It steps
        up once per level, so every level brings obstacles a little
        closer together, until full difficulty.
        """

        levels_done = self.run_time // config.LEVEL_SECONDS
        reached = levels_done * config.LEVEL_SECONDS
        return min(1.0, reached / config.FULL_DIFFICULTY_SECONDS)

    def _difficulty(self):
        """
        0 is the gentle start, 1 is as hard as the game gets. It grows
        with time played, and is scaled down when you move slowly, so
        even a slow walk always stays playable.
        """

        slow = config.SLOW_SPEED_DIFFICULTY
        speed_scale = slow + (1.0 - slow) * _fraction(max(1, self.speed))
        return self._time_ramp() * speed_scale

    def jump_length(self, level=None):
        """
        How many squares one jump covers at a speed level.
        """

        level = self.speed if level is None else level
        return velocity(level) * config.JUMP_SPEED_MULTIPLIER * config.JUMP_DURATION

    def _structures_in_jump_range(self):
        """
        Walls, platform edges, and stair steps you'd clear if you
        jumped right now. On a staircase, that's the front of the next
        step up.
        """

        if self.speed <= 0:
            return []
        reach = self.jump_length() * config.JUMP_CUE_FRACTION
        fx, fy = self.forward
        found = []
        for thing in self.things:
            if thing.kind not in JUMP_CUE_KINDS or thing.cleared:
                continue
            if self.on_platform is thing:
                continue
            along, across = thing.local(self.x, self.y)
            # How squarely you're running at it (1 is head on).
            tfx, tfy = thing.extra["f"]
            facing = fx * tfx + fy * tfy
            if along > 0:
                facing = -facing  # coming at it from the far side
            if facing < 0.3:
                continue
            limit = thing.extra["half"]
            if thing.kind in RAISED_KINDS:
                if along > 0:
                    continue
                limit = config.FIELD_HALF_WIDTH
            if abs(across) > limit:
                continue
            distance = abs(along) / facing
            if 0 < distance <= reach:
                found.append(thing)
        return found

    def _cue_jumps(self):
        """
        The double beep: played once when a wall or platform comes into
        jumping range, so you know exactly when to press Space.
        """

        if self.airborne or self.rocketing:
            return
        in_range = self._structures_in_jump_range()
        for thing in self.things:
            if thing.kind not in JUMP_CUE_KINDS:
                continue
            now = thing in in_range
            if now and not thing.extra.get("cued"):
                _, side, dist = self.relative(thing)
                pan = side / dist if dist > 0.01 else 0.0
                self.sounds.play("jump_cue", pan=pan)
            thing.extra["cued"] = now

    def _announce_speed(self):
        """
        Speak the speed once it has settled, so holding W says one
        number at the end instead of every number on the way.
        """

        if self.speed_changed_at is None:
            return
        if self.time - self.speed_changed_at < config.SPEED_SPEECH_DELAY:
            return
        self.speed_changed_at = None
        if self.speed == 0:
            text = "Stopped. Press W to move again."
        else:
            text = f"Speed {self.speed}."
        self.speech.speak(text, interrupt=False, key="speed", replace=True, max_age=3.0)

    def _turn(self, dt, turn):
        if not turn or (self.speed <= 0 and not self.driving):
            return
        amount = config.TURN_RATE * dt
        self.heading = (self.heading + turn * amount) % 360.0
        self.turn_progress += amount
        if self.turn_progress >= config.TURN_TICK_DEGREES:
            self.turn_progress -= config.TURN_TICK_DEGREES
            self.sounds.play("turn_tick", pan=0.6 * turn)

    def _move(self, dt):
        if self.airborne:
            speed = self.jump_velocity
        elif self.car is not None:
            speed = self._car_velocity()
        else:
            speed = velocity(self.speed)

        # Hearing distance follows your speed smoothly, over about a
        # second, so the world doesn't lurch when you change speed.
        own = speed if self.car is not None else velocity(self.speed)
        target = max(velocity(1), own)
        self.smoothed_velocity += (target - self.smoothed_velocity) * min(1.0, dt)

        x0, y0 = self.x, self.y
        if speed > 0:
            fx, fy = self.forward
            self.x += fx * speed * dt
            self.y += fy * speed * dt
            self.distance += speed * dt

        # Rockets fly far above everything on the ground.
        if not self.rocketing:
            self._check_contacts(x0, y0)
            if self.over:
                return

        if self.rocketing and not self.rocket_warned:
            if self.land_at - self.time <= config.ROCKET_WARNING_SECONDS:
                self.rocket_warned = True
                self.sounds.stop_channel(self.rocket_channel)
                self.rocket_channel = self.sounds.play("rocket_descent")
                self.speech.speak(
                    f"Coming down in {round(config.ROCKET_WARNING_SECONDS)} seconds.",
                    interrupt=False,
                    key="rocket",
                    priority=HIGH,
                    replace=True,
                )

        if self.airborne:
            if self.time >= self.land_at:
                if self.rocketing:
                    self._land_rocket()
                self.airborne = False
                self.sounds.stop_channel(self.air_channel)
                self.air_channel = None
                self.step_timer = 0.0
                platform = self._platform_below()
                if platform is not None:
                    self._mount(platform)
                else:
                    self.sounds.play_landing(self.surface, self.footing_zone)
        elif self._step_level() > 0:
            level = self._step_level()
            self.step_timer += dt
            interval = step_interval(level)
            if self.step_timer >= interval:
                self.step_timer -= interval
                self.step_timer = min(self.step_timer, interval)
                self.sounds.play_footstep(level, self.surface, self.footing_zone)

        if not self.rocketing:
            self._stay_on_platform()

    def _step_level(self):
        """
        The speed your feet are going at: your own speed, the walk up
        to a car, or nothing while the car carries you.
        """

        if self.car is None:
            return self.speed
        return config.CAR_WALK_SPEED if self.car["phase"] == "walkup" else 0

    # --------------------------------------------------------------
    # Platforms
    # --------------------------------------------------------------

    def _platform_below(self):
        """
        The platform or stair step whose top you're over right now, if
        any.
        """

        for thing in self.things:
            if thing.kind not in RAISED_KINDS:
                continue
            along, across = thing.local(self.x, self.y)
            if (
                0 <= along <= thing.extra["length"]
                and abs(across) <= thing.extra["half"]
            ):
                return thing
        return None

    def _mount(self, platform):
        self.on_platform = platform
        self.next_edge_creak = self.time
        if platform.kind == "stair":
            # Each step up lands on a higher note, so you can hear
            # yourself climbing.
            self.sounds.play(f"stair_land_{platform.extra['step']}")
            if platform.extra["top"] and not platform.extra.get("climbed"):
                self.stairs_climbed += 1
        else:
            self.sounds.play("platform_land")
            if not platform.extra.get("climbed"):
                self.platforms_climbed += 1
        platform.extra["climbed"] = True

    def _next_step(self, step):
        """
        The stair step after this one, or None at the top.
        """

        steps = step.extra["steps"]
        i = step.extra["step"] + 1
        if i < len(steps) and steps[i] in self.things:
            return steps[i]
        return None

    def _stay_on_platform(self):
        """
        While you're up on a platform: hop down at the far end, fall
        if you wander off a side, and creak when you're near an edge.
        """

        p = self.on_platform
        if p is None or self.airborne:
            return
        if p not in self.things:
            self.on_platform = None
            return

        along, across = p.local(self.x, self.y)
        half = p.extra["half"]

        if along > p.extra["length"] and p.kind == "stair":
            step = self._next_step(p)
            if step is not None:
                # Ran into the front of the next step up.
                if self.safe:
                    self._mount(step)
                else:
                    self._lose_life("riser", step)
                return

        if along > p.extra["length"] or along < 0:
            self.on_platform = None
            self.sounds.play("platform_drop")
            return

        if abs(across) > half:
            self.on_platform = None
            self.sounds.play("platform_fall")
            what = "the stairs" if p.kind == "stair" else "the platform"
            self.speech.speak(
                f"You fell off {what}!", interrupt=False, key="platform", priority=HIGH
            )
            return

        if abs(across) > half - config.PLATFORM_EDGE_WARNING:
            if self.time >= self.next_edge_creak:
                edge = p.world(along, math.copysign(half, across))
                _, side, dist = self.relative_point(*edge)
                pan = side / dist if dist > 0.01 else 0.0
                self.sounds.play("platform_edge", pan=pan)
                self.next_edge_creak = self.time + 0.3

    # --------------------------------------------------------------
    # Ground textures
    # --------------------------------------------------------------

    def _ground_interval(self):
        return self.ground_rng.uniform(*config.GROUND_CHANGE_SECONDS)

    def _tick_ground(self, dt):
        """
        Every 20 to 60 seconds of moving, you run into a different zone.
        The RunningArea announces it and plays its ambience, and your
        feet and the car's tyres follow its ground.
        """

        if self.speed <= 0 and not self.airborne and not self.driving:
            return
        self.ground_clock += dt
        if self.ground_clock < self.next_ground_change:
            return
        self._next_ground()
        self.ground_clock = 0.0
        self.next_ground_change = self._ground_interval()

    def _next_ground(self):
        """
        Move on to new ground. With zones, that's a different zone, and
        your feet follow its ground. With none, it's a different footstep
        surface and no ambience. Either way the car tyres take the
        ground's texture when they have a sound for it, otherwise the
        gravel path's.
        """

        if self.zones:
            choices = [z for z in self.zones if z != self.zone] or [self.zone]
            self.zone = self.ground_rng.choice(choices)
            self.underfoot = tire_texture(self.zone)
        else:
            self.zone = None
            choices = [g for g in FREE_GROUNDS if g != self.underfoot]
            self.underfoot = self.ground_rng.choice(choices)
        if self.underfoot in config.GROUND_TEXTURES:
            self.ground = self.underfoot
        else:
            self.ground = "default"

    # --------------------------------------------------------------
    # Bridges
    # --------------------------------------------------------------

    def _bridge_here(self):
        """
        The bridge you're on or right above, if any.
        """

        for thing in self.things:
            if thing.kind != "bridge":
                continue
            along, across = thing.local(self.x, self.y)
            if (
                0 <= along <= thing.extra["length"]
                and abs(across) <= thing.extra["half"]
            ):
                return thing
        return None

    def _tick_bridge(self):
        """
        Wind on both sides while you're on a bridge, a wooden thunk as
        you step on, and a warning tone in the ear of the edge you're
        drifting toward. Nothing is spoken: stepping on and off is all
        heard, never announced.
        """

        bridge = None if self.rocketing else self._bridge_here()
        previous = self.on_bridge

        if bridge is not previous:
            if previous is not None:
                self.sounds.fade_channel(self.wind_channel, 600)
                self.wind_channel = None
                along, _ = previous.local(self.x, self.y)
                if along > previous.extra["length"] and not previous.extra.get(
                    "crossed"
                ):
                    previous.extra["crossed"] = True
                    self.bridges_crossed += 1
            if bridge is not None:
                if not self.airborne:
                    self.sounds.play("bridge_enter")
                self.wind_channel = self.sounds.play(
                    "bridge_wind", volume=0.8, loops=-1, fade_ms=500
                )
                self.next_edge_creak = self.time
            self.on_bridge = bridge

        if bridge is None or self.airborne:
            return

        _, across = bridge.local(self.x, self.y)
        half = bridge.extra["half"]
        room = half - abs(across)
        warning = config.BRIDGE_EDGE_WARNING
        if room < warning and self.time >= self.next_edge_creak:
            # Hard in the ear of that edge, quicker as you get closer.
            side = 1.0 if across > 0 else -1.0
            closeness = 1.0 - room / warning
            self.sounds.play(
                "bridge_edge", pan=0.9 * side, volume=0.6 + 0.3 * closeness
            )
            self.next_edge_creak = self.time + 0.35 - 0.2 * closeness

    def _check_contacts(self, x0, y0):
        for thing in list(self.things):
            if thing.is_structure:
                if self._check_structure(thing, x0, y0):
                    return
                continue

            gap = _segment_distance(thing.x, thing.y, x0, y0, self.x, self.y)

            if thing.is_obstacle:
                if gap > config.OBSTACLE_HIT_RADIUS:
                    continue
                if self.airborne:
                    if not thing.cleared:
                        thing.cleared = True
                        self.obstacles_jumped += 1
                        self.sounds.play("obstacle_cleared")
                elif not self.invincible and not thing.cleared:
                    self._lose_life("obstacle", thing)
                    return
            elif thing.is_powerup:
                reach = config.POWERUP_COLLECT_RADIUS
                if self.driving:
                    reach = config.CAR_COLLECT_RADIUS
                if gap <= reach:
                    self._collect(thing)

    def _check_structure(self, thing, x0, y0):
        """
        Walls, platform edges, and obstacle fields. Returns True if you
        lost a life (which can change the world under us).
        """

        before, _ = thing.local(x0, y0)
        along, across = thing.local(self.x, self.y)

        if thing.kind in BARRIER_KINDS:
            crossed = (before < 0) != (along < 0)
            if not crossed or abs(across) > thing.extra["half"]:
                return False
            if self.airborne:
                if not thing.cleared:
                    thing.cleared = True
                    if thing.kind == "wall":
                        self.walls_jumped += 1
                    else:
                        self.hurdles_jumped += 1
                    self.sounds.play("obstacle_cleared")
                return False
            if self.safe or thing.cleared:
                return False
            self._lose_life(thing.kind, thing)
            return True

        if self.airborne or self.on_platform is not None:
            return False

        if thing.kind in RAISED_KINDS:
            # Running into the front of a platform or step on foot.
            if before < 0 <= along and abs(across) <= thing.extra["half"]:
                if self.safe:
                    # Still safe from your last crash: you're lifted up.
                    self._mount(thing)
                    return False
                self._lose_life("ledge" if thing.kind == "platform" else "riser", thing)
                return True
            return False

        if thing.kind == "bridge":
            return False

        inside = (
            0 <= along <= thing.extra["length"] and abs(across) <= thing.extra["half"]
        )
        if self.safe or not inside:
            return False

        if thing.kind == "gap":
            # The bridge is the only safe ground across the gap.
            if abs(across) <= thing.extra["partner"].extra["half"]:
                return False
            self._lose_life("gap", thing)
            return True

        # The obstacle field under a platform or staircase.
        under_stairs = thing.extra["partner"].kind == "stair"
        self._lose_life("stair_field" if under_stairs else "field", thing)
        return True

    def _collect(self, thing):
        self.things.remove(thing)
        self.powerups_collected += 1
        if self.car is not None:
            # Duck the engine so the pickup's chime cuts through.
            self.car["duck_until"] = self.time + 0.6
            if thing.extra.get("car") and self.car["ride_start"] is not None:
                self.car["collected"].append(
                    (thing.kind, self.time - self.car["ride_start"])
                )

        if thing.kind == "multiplier":
            self._collect_multiplier()
            return

        # Every other power-up uses up one charge of an active multiplier.
        times = 1
        if self.multiplier_left > 0:
            times = self.multiplier
            self.multiplier_left -= 1
        boost = f"{_times_word(times).capitalize()}! " if times > 1 else ""

        if thing.kind == "energy":
            gained = self._gain_energy(times)
            self.sounds.play("energy_collect")
            text = f"{boost}Energy plus {gained}. Now {round(self.energy)} percent."
        elif thing.kind == "rocket":
            self.rockets += times
            self.sounds.play("rocket_collect")
            got = "A rocket" if times == 1 else f"{times} rockets"
            text = f"{boost}{got}! You have {_plural(self.rockets, 'rocket')}."
        elif thing.kind == "vehicle":
            self.vehicles += times
            self.sounds.play("vehicle_collect")
            got = "A car" if times == 1 else f"{times} cars"
            text = (
                f"{boost}{got}! You have {_plural(self.vehicles, 'car')}. "
                "Stop and press V to drive."
            )
        else:
            text = boost + self._collect_lives(times)

        if times > 1:
            if self.multiplier_left > 0:
                text += f" {self.multiplier_left} boosted left."
            else:
                self.multiplier = 1
                text += " Multiplier used up."

        self.speech.speak(text, interrupt=False, key="powerup", priority=HIGH)

    def _gain_energy(self, portions):
        """
        Add one energy power-up's worth of energy per portion, never
        above 100. Returns how many percent you actually gained.
        """

        amount = sum(self.rng.randint(*config.ENERGY_RESTORE) for _ in range(portions))
        before = self.energy
        self.energy = min(100.0, self.energy + amount)
        # You may be able to warn about these levels again later.
        self.warned = {w for w in self.warned if self.energy < w}
        return round(self.energy - before)

    def _collect_lives(self, count):
        """
        Add extra lives up to MAX_LIVES. Any lives that don't fit turn
        into energy instead, one energy power-up's worth each.
        """

        added = max(0, min(count, config.MAX_LIVES - self.lives))
        spare = count - added
        self.lives += added
        parts = []

        if added:
            self.sounds.play("life_collect")
            got = "Extra life" if added == 1 else f"{added} extra lives"
            parts.append(f"{got}! You have {_plural(self.lives, 'life', 'lives')}.")
        if spare:
            gained = self._gain_energy(spare)
            if not added:
                self.sounds.play("energy_collect")
            parts.append(
                f"Lives full at {config.MAX_LIVES}, so you get energy instead. "
                f"Energy plus {gained}. Now {round(self.energy)} percent."
            )
        return " ".join(parts)

    def _collect_multiplier(self):
        # A second multiplier while one is running steps it up.
        if self.multiplier_left > 0:
            self.multiplier = min(config.MAX_MULTIPLIER, self.multiplier + 1)
        else:
            self.multiplier = 2
        self.multiplier_left = config.MULTIPLIER_POWERUPS
        self.sounds.play("multiplier_collect")
        self.speech.speak(
            f"Multiplier! Your next {config.MULTIPLIER_POWERUPS} power-ups count "
            f"{_times_word(self.multiplier)}.",
            interrupt=False,
            key="powerup",
            priority=HIGH,
        )

    def _drain_energy(self, dt):
        # The rocket does the work, so flying costs no energy.
        if self.speed <= 0 or self.rocketing:
            return

        self.energy = max(0.0, self.energy - drain_per_second(self.speed) * dt)

        if self.energy <= 0:
            self._lose_life("energy")
            return

        for level in config.ENERGY_WARNINGS:
            if self.energy < level and level not in self.warned:
                self.warned.add(level)
                self._warn_energy(level)

        # Tiredness pulls your speed down to the cap.
        if self.speed > self.cap:
            self.speed = self.cap
            self.sounds.play("tired_slowdown")

        if self.energy < config.BREATHING_ENERGY and self.time >= self.next_breath:
            self.sounds.play("breath", volume=0.8)
            self.next_breath = self.time + 1.6 + 2.0 * self.energy / 25.0

    def _warn_energy(self, level):
        if level == config.TIRED_ENERGY:
            text = (
                "You're getting tired. Your top speed will drop as your energy "
                "falls. Look for energy power-ups."
            )
        elif level <= 10:
            self.sounds.play("energy_warning")
            text = f"Energy {level} percent! Find energy fast or slow down."
        else:
            self.sounds.play("energy_warning")
            text = f"Energy {level} percent."
        self.speech.speak(
            text, interrupt=False, key=f"warn{level}", priority=HIGH, max_age=8.0
        )

    def _tick_safety(self):
        if self.safe_until <= 0:
            return
        if self.safe:
            if self.time >= self.next_safety_tick:
                self.sounds.play("safety_tick")
                self.next_safety_tick = self.time + 0.5
        else:
            self.safe_until = 0.0
            self.sounds.play("safety_over")

    # --------------------------------------------------------------
    # Losing lives
    # --------------------------------------------------------------

    _CAUSES = {
        "obstacle": "You hit an obstacle!",
        "wall": "You ran into a wall! Walls are too wide to go around, so jump them.",
        "hurdle": "You ran into a hurdle! Jump hurdles on the double beep.",
        "ledge": "You ran into the side of a platform! Jump up onto it.",
        "field": "You ran into the swarm of obstacles under the platform!",
        "riser": "You ran into a step! Jump up each step on the double beep.",
        "stair_field": "You ran into the swarm of obstacles under the stairs!",
        "gap": "You fell off the bridge! Stay centered.",
        "energy": "You ran out of energy!",
    }

    def _lose_life(self, reason, obstacle=None):
        self.lives -= 1
        crashed = reason != "energy"
        cause = self._CAUSES[reason]
        self.sounds.play("obstacle_hit" if crashed else "energy_out")

        if self.lives <= 0:
            self._game_over(cause, crashed)
            return

        self.sounds.play("life_lost")

        # Clear what you hit (a platform goes with its field), and any
        # obstacles or walls right in front of you, so you aren't
        # knocked straight into the next one.
        gone = set()
        if obstacle is not None:
            gone.add(id(obstacle))
            partner = obstacle.extra.get("partner")
            if partner is not None:
                gone.add(id(partner))
        for thing in self.things:
            if thing.kind not in HAZARD_KINDS:
                continue
            ahead, _, dist = self.relative(thing)
            if ahead > -2 and dist < config.RECOVERY_CLEAR_DISTANCE:
                gone.add(id(thing))
        # A hurdle goes with the platform or bridge it's on.
        gone |= {id(t) for t in self.things if id(t.extra.get("host")) in gone}
        self.things = [t for t in self.things if id(t) not in gone]
        if self.on_platform is not None and id(self.on_platform) in gone:
            self.on_platform = None

        self.energy = max(self.energy, config.RECOVERY_ENERGY)
        self.warned = {w for w in self.warned if self.energy < w}
        self.safe_until = self.time + config.SAFETY_SECONDS
        self.next_safety_tick = self.time

        self.speech.clear_waiting()
        self.speech.speak(
            f"{cause} You lost a life. "
            f"{_plural(self.lives, 'life', 'lives')} left. "
            f"You're safe for {round(config.SAFETY_SECONDS)} seconds.",
            interrupt=False,
            key="life",
            priority=URGENT,
        )

    def _game_over(self, cause, crashed):
        self.over = True
        self.car = None
        self.parked = None
        self.game_over_reason = cause
        self.sounds.stop_all()
        self.sounds.play("obstacle_hit" if crashed else "energy_out")
        self.sounds.play("game_over")

        duration = format_duration(self.time)
        extras = ""
        if self.walls_jumped:
            extras += f"jumped {_plural(self.walls_jumped, 'wall')}, "
        if self.hurdles_jumped:
            extras += f"jumped {_plural(self.hurdles_jumped, 'hurdle')}, "
        if self.platforms_climbed:
            extras += f"climbed {_plural(self.platforms_climbed, 'platform')}, "
        if self.stairs_climbed:
            extras += f"climbed {_plural(self.stairs_climbed, 'staircase')}, "
        if self.bridges_crossed:
            extras += f"crossed {_plural(self.bridges_crossed, 'bridge')}, "

        self.speech.silence()
        self.speech.speak(
            f"{cause} Game over. You reached level {self.level} and ran "
            f"{_plural(round(self.distance), 'square')} "
            f"in {duration}, jumped over {_plural(self.obstacles_jumped, 'obstacle')}, "
            f"{extras}"
            f"and collected {_plural(self.powerups_collected, 'power-up')}. "
            "Press Enter to return to the main menu.",
            interrupt=False,
            key="over",
            priority=URGENT,
        )

    # --------------------------------------------------------------
    # The world: spawning, despawning, and sound
    # --------------------------------------------------------------

    def _place(self, kind, ahead, side):
        fx, fy = self.forward
        rx, ry = self.right
        x = self.x + fx * ahead + rx * side
        y = self.y + fy * ahead + ry * side

        # Don't stack things on top of each other.
        for other in self.things:
            if math.hypot(other.x - x, other.y - y) < 6.0:
                return None

        thing = Thing(kind, x, y, born=self.time, next_ping=self.time)
        self.things.append(thing)
        return thing

    def _spawn(self):
        if self.car is not None:
            # In the car, only plain obstacles appear, to rush past.
            if self.driving:
                self._spawn_car_obstacles()
            return
        if (self.speed <= 0 and not self.airborne) or self.rocketing:
            return

        v = velocity(max(1, self.speed))
        # Use your real speed, not the smoothed one, so speeding up fast
        # never makes things appear too close to react to.
        reach = max(self.smoothed_velocity, v) * config.HEARING_SECONDS
        reach = max(
            config.MIN_HEARING_DISTANCE, min(config.MAX_HEARING_DISTANCE, reach)
        )
        spawn_ahead = reach * config.SPAWN_FRACTION
        d = self._difficulty()

        # Nothing else appears while a platform, staircase, or bridge is
        # coming up or you're on it: that's obstacle enough.
        if any(t.kind in SECTION_KINDS for t in self.things):
            return

        due = self._special_due()
        if due and self._spawn_special(v, spawn_ahead, d):
            return

        # While a special is due, ordinary obstacles hold off so it
        # gets a clear stretch to land in.
        if self.distance >= self.next_obstacle_at and not due:
            if self._spawn_obstacle(v, spawn_ahead, d):
                self.obstacles_since_special += 1

        if self.distance >= self.next_powerup_at:
            gap = max(
                config.MIN_POWERUP_GAP,
                v * self.rng.uniform(*config.POWERUP_GAP_SECONDS),
            )
            self.next_powerup_at = self.distance + gap

            kind = self._pick_powerup()

            if self.rng.random() < config.POWERUP_AHEAD_CHANCE:
                side = self.rng.uniform(-0.8, 0.8)
            else:
                side = self.rng.uniform(*config.POWERUP_SIDE_OFFSET)
                side *= self.rng.choice((-1, 1))
            # Power-ups sit a little closer than obstacles, so the two
            # rarely arrive at the same moment.
            self._place(kind, spawn_ahead * 0.9, side)

    def _spawn_car_obstacles(self):
        v = max(velocity(1), self.car["speed"])
        reach = max(self.smoothed_velocity, v) * config.HEARING_SECONDS
        reach = max(
            config.MIN_HEARING_DISTANCE, min(config.MAX_HEARING_DISTANCE, reach)
        )
        if self.distance >= self.next_obstacle_at:
            self._spawn_obstacle(v, reach * config.SPAWN_FRACTION, self._difficulty())

    @staticmethod
    def _lerp_range(easy, hard, d):
        return (
            easy[0] + (hard[0] - easy[0]) * d,
            easy[1] + (hard[1] - easy[1]) * d,
        )

    def _spawn_obstacle(self, v, spawn_ahead, d):
        """
        One ordinary obstacle on the ground. Returns True if one was
        placed.
        """

        # Early on you only ever hear one obstacle at a time. That
        # grows with difficulty.
        low, high = config.OBSTACLES_HEARD
        if self._obstacles_heard() >= round(low + (high - low) * d):
            self.next_obstacle_at = self.distance + v * 0.5
            return False

        low, high = self._lerp_range(
            config.OBSTACLE_GAP_SECONDS, config.HARDEST_GAP_SECONDS, d
        )
        gap = max(config.MIN_OBSTACLE_GAP, v * self.rng.uniform(low, high))
        self.next_obstacle_at = self.distance + gap

        easy, hard = config.OBSTACLE_IN_PATH_CHANCE
        if self.rng.random() < easy + (hard - easy) * d:
            side = self.rng.uniform(-1.0, 1.0)
        else:
            side = self.rng.uniform(*config.OBSTACLE_SIDE_OFFSET)
            side *= self.rng.choice((-1, 1))
        if self._place("obstacle", spawn_ahead, side) is None:
            return False
        self.last_obstacle_spawn = self.distance
        return True

    def _obstacles_heard(self):
        hearing = self.hearing_distance
        count = 0
        for thing in self.things:
            if thing.kind not in HAZARD_KINDS or thing.cleared:
                continue
            ahead, _, dist = self.relative(thing)
            if ahead > 0 and dist <= hearing:
                count += 1
        return count

    def _clearance(self, v):
        """
        Squares of open ground needed either side of a wall or platform:
        the jump itself, plus time to get ready.
        """

        jump = v * config.JUMP_SPEED_MULTIPLIER * config.JUMP_DURATION
        return max(
            config.SPECIAL_MIN_CLEARANCE, jump + v * config.SPECIAL_REACTION_SECONDS
        )

    def _special_due(self):
        """
        True when it's time for a wall, platform, staircase, or bridge:
        at least one kind is unlocked, its shared timer has run out,
        and you've met enough ordinary obstacles on the ground since
        the last one.
        """

        if not any(self.special_on.values()):
            return False
        if self.distance < self.next_special_at:
            return False
        return self.obstacles_since_special >= config.SPECIAL_MIN_OBSTACLES

    def _pick_special(self):
        """
        Which special comes next: a newly unlocked kind first, so you
        meet it right after it's announced, otherwise a random one of
        the unlocked kinds, never the same kind twice in a row when
        there's a choice.
        """

        if self.special_new:
            return self.special_new.pop(0)
        unlocked = [k for k in SPECIAL_KINDS if self.special_on[k]]
        choices = [k for k in unlocked if k != self.last_special] or unlocked
        return self.rng.choice(choices)

    def _spawn_special(self, v, spawn_ahead, d):
        """
        Walls, platforms, staircases, and bridges. Returns True if one
        was placed this frame.
        """

        # Wait for a clear stretch since the last obstacle.
        clearance = self._clearance(v)
        if self.distance - self.last_obstacle_spawn < clearance:
            return False

        kind = self._pick_special()
        self.last_special = kind
        self.obstacles_since_special = 0
        low, high = self._lerp_range(*config.SPECIAL_GAP_SECONDS, d)
        self.next_special_at = self.distance + v * self.rng.uniform(low, high)
        if kind == "platform":
            self._place_platform(v, spawn_ahead, self._roll_hurdle("platform", d))
        elif kind == "stairs":
            self._place_stairs(v, spawn_ahead)
        elif kind == "bridge":
            self._place_bridge(v, spawn_ahead, self._roll_hurdle("bridge", d))
        else:
            self._place_wall(spawn_ahead)

        self.last_obstacle_spawn = self.distance
        self.next_obstacle_at = max(self.next_obstacle_at, self.distance + clearance)
        return True

    def _roll_hurdle(self, kind, d):
        """
        Whether this platform or bridge gets a hurdle across its top.
        Never before hurdles have started for that kind.
        """

        if self.run_time < self.hurdles_at[kind]:
            return False
        low, high = config.HURDLE_CHANCE
        return self.rng.random() < low + (high - low) * d

    def _structure(self, kind, ahead, half, **extra):
        fx, fy = self.forward
        x, y = self.x + fx * ahead, self.y + fy * ahead
        thing = Thing(kind, x, y, born=self.time, next_ping=self.time)
        thing.extra.update(f=self.forward, r=self.right, half=half, **extra)
        self.things.append(thing)
        return thing

    def _place_wall(self, ahead):
        self._structure("wall", ahead, config.WALL_HALF_LENGTH)
        self.walls_met += 1
        if self.walls_met == 1:
            self.speech.speak(
                "A wall is coming! Wait for the double beep, then jump.",
                interrupt=False,
                key="structure",
                priority=HIGH,
            )

    def _place_platform(self, v, ahead, hurdle=False):
        speed = max(1, self.speed)
        jump = self.jump_length(speed)
        length = jump + v * config.PLATFORM_WALK_SECONDS
        if hurdle:
            length += v * config.HURDLE_EXTRA_SECONDS
        platform = self._structure(
            "platform", ahead, config.PLATFORM_HALF_WIDTH, length=length
        )
        swarm = self._structure("field", ahead, config.FIELD_HALF_WIDTH, length=length)
        platform.extra["partner"] = swarm
        swarm.extra["partner"] = platform

        # A treat waiting up on top, for making the climb.
        prize = Thing(
            self._pick_powerup(), *platform.world(length * 0.7, 0.0), born=self.time
        )
        prize.next_ping = self.time
        # On a long, fast platform the prize can start out further
        # away than things normally last, so it stays until you pass.
        prize.extra["prize"] = True
        self.things.append(prize)

        self.platforms_met += 1
        if self.platforms_met == 1:
            self.speech.speak(
                "A platform is coming! Line up with the knocking, and jump on the "
                "double beep.",
                interrupt=False,
                key="structure",
                priority=HIGH,
            )
        if hurdle:
            # You land about (1 - JUMP_CUE_FRACTION) of a jump onto the
            # platform. From there: a short run-up, then the beep comes
            # a cue's distance before the hurdle.
            self._place_hurdle(platform, jump + v * config.HURDLE_RUNUP_SECONDS)

    def _place_stairs(self, v, ahead):
        """
        A staircase: steps laid end to end, each one higher than the
        last, over one long swarm of obstacles. Every step is long
        enough to land on, run for a moment, and hear the beep for the
        next one.
        """

        speed = max(1, self.speed)
        length = self.jump_length(speed) + v * config.STAIR_WALK_SECONDS
        count = self.rng.randint(*config.STAIR_STEPS)
        steps = [
            self._structure(
                "stair",
                ahead + i * length,
                config.STAIR_HALF_WIDTH,
                length=length,
                step=i,
                top=i == count - 1,
            )
            for i in range(count)
        ]
        swarm = self._structure(
            "field", ahead, config.FIELD_HALF_WIDTH, length=length * count
        )
        for step in steps:
            step.extra["steps"] = steps
            step.extra["partner"] = swarm
        # The swarm leaves with the top step, once you're past it all.
        swarm.extra["partner"] = steps[-1]

        prize = Thing(
            self._pick_powerup(), *steps[-1].world(length * 0.6, 0.0), born=self.time
        )
        prize.next_ping = self.time
        prize.extra["prize"] = True
        self.things.append(prize)

        self.stairs_met += 1
        if self.stairs_met == 1:
            self.speech.speak(
                "New: staircases. Jump onto each step on the double beep. "
                "The steps rise in pitch as you climb.",
                interrupt=False,
                key="structure",
                priority=HIGH,
            )

    def _place_bridge(self, v, ahead, hurdle=False):
        """
        A narrow wooden bridge over a gap far too wide to go around.
        """

        length = v * config.BRIDGE_WALK_SECONDS
        if hurdle:
            length += v * config.HURDLE_EXTRA_SECONDS
        bridge = self._structure(
            "bridge", ahead, config.BRIDGE_HALF_WIDTH, length=length
        )
        gap = self._structure("gap", ahead, config.GAP_HALF_WIDTH, length=length)
        bridge.extra["partner"] = gap
        gap.extra["partner"] = bridge

        self.bridges_met += 1
        if self.bridges_met == 1:
            self.speech.speak(
                "New: narrow bridges, stay centered. A tone in one ear means "
                "you're drifting toward that edge.",
                interrupt=False,
                key="structure",
                priority=HIGH,
            )
        if hurdle:
            # You walk on at the near end: a short run-up, then the beep
            # comes a cue's distance before the hurdle.
            jump = self.jump_length(max(1, self.speed))
            at = jump * config.JUMP_CUE_FRACTION + v * config.HURDLE_RUNUP_SECONDS
            self._place_hurdle(bridge, at)

    _HURDLE_NEWS = {
        "platform": (
            "New: hurdles on platforms! A buzz up on the platform is a hurdle "
            "right across it. There's no room to go around, so jump it on the "
            "double beep, and you'll land back on the platform."
        ),
        "bridge": (
            "New: hurdles on bridges! A buzz on the bridge is a hurdle right "
            "across it. Stay centered and jump it on the double beep."
        ),
    }

    def _place_hurdle(self, host, along):
        """
        A hurdle across the top of a platform or bridge, along squares
        from its near end. It's a little wider than the top, so there's
        no slipping past it at the edge.
        """

        x, y = host.world(along, 0.0)
        hurdle = Thing("hurdle", x, y, born=self.time, next_ping=self.time)
        hurdle.extra.update(
            f=host.extra["f"],
            r=host.extra["r"],
            half=host.extra["half"] + 1.0,
            host=host,
        )
        self.things.append(hurdle)
        self.hurdles_met[host.kind] += 1
        if self.hurdles_met[host.kind] == 1:
            self.speech.speak(
                self._HURDLE_NEWS[host.kind],
                interrupt=False,
                key="hurdle",
                priority=HIGH,
            )
        return hurdle

    def _pick_powerup(self):
        chances = [
            ("life", config.EXTRA_LIFE_CHANCE),
            ("rocket", config.ROCKET_CHANCE),
            ("multiplier", config.MULTIPLIER_CHANCE),
            ("vehicle", config.VEHICLE_CHANCE),
        ]
        if self.energy < 40:
            # You probably need energy more.
            chances = [(kind, chance / 2) for kind, chance in chances]

        roll = self.rng.random()
        for kind, chance in chances:
            if roll < chance:
                return kind
            roll -= chance
        return "energy"

    def _despawn(self):
        keep = []
        for thing in self.things:
            ahead, _, dist = self.relative(thing)
            if thing.kind == "stair":
                # Upper steps start far ahead; a staircase is as near
                # as the swarm that runs under all of it.
                _, _, dist = self.relative(thing.extra["partner"])
            # Prizes and hurdles on a long, fast platform or bridge can
            # start out further away than things normally last.
            far_ok = thing.extra.get("prize") or thing.kind == "hurdle"
            if dist > config.DESPAWN_DISTANCE and not far_ok:
                continue
            if thing.is_structure:
                # Gone once you're well past its far side.
                along, _ = thing.local(self.x, self.y)
                if along > thing.extra.get("length", 0.0) + config.DESPAWN_BEHIND:
                    continue
            elif ahead < -config.DESPAWN_BEHIND:
                continue
            keep.append(thing)
        # A platform and its swarm always leave together, and a hurdle
        # never outlasts the platform or bridge it's on.
        kept = {id(t) for t in keep}
        self.things = [
            t
            for t in keep
            if ("partner" not in t.extra or id(t.extra["partner"]) in kept)
            and ("host" not in t.extra or id(t.extra["host"]) in kept)
        ]
        if self.on_platform is not None and id(self.on_platform) not in kept:
            self.on_platform = None

    def _should_ping(self, thing):
        """
        Raised things and bridges are heard from their front edge, so
        they go quiet once you're past it. Only the next stair step up
        knocks, so you always know which one to jump for. While you're
        on a bridge, its wind takes over from the gap's moan.
        """

        if thing.kind in ("platform", "stair", "bridge"):
            along, _ = thing.local(self.x, self.y)
            if along >= 0 or self.on_platform is thing:
                return False
            if thing.kind == "stair" and thing.extra["step"] > 0:
                below = thing.extra["steps"][thing.extra["step"] - 1]
                if below.local(self.x, self.y)[0] < 0:
                    return False
        if thing.kind == "gap" and self.on_bridge is not None:
            return False
        return True

    def _ping_things(self):
        hearing = self.hearing_distance
        listener = Listener(self.x, self.y, self.heading)

        for thing in self.things:
            if self.time < thing.next_ping:
                continue

            if not self._should_ping(thing):
                thing.next_ping = self.time + 0.25
                continue

            _, _, dist = self.relative(thing)
            if dist > hearing:
                thing.next_ping = self.time + 0.25
                continue

            # Something that's just appeared fades in over its first
            # second, so it never pops in at full volume.
            fade = min(1.0, (self.time - thing.born) / config.FADE_IN_SECONDS)
            fade = 0.2 + 0.8 * fade

            # Each step's knock is pitched by how high it is.
            sound = thing.kind
            if thing.kind == "stair":
                sound = f"stair_{thing.extra['step']}"
            elif thing.kind == "hurdle":
                # A hurdle buzzes like any obstacle; the double beep
                # tells you it's one to jump.
                sound = "obstacle"

            # The framework places the ping: straight ahead is centre,
            # directly to your side is fully in that ear, closer is
            # louder, and the further behind you it is, the more of the
            # muffled copy plays, so it dulls gradually as it passes.
            x, y = self.nearest_point(thing)
            spot = place(listener, x, y, hearing)
            if thing.extra.get("car"):
                # Car pickups ring above the engine, dead centre.
                self.sounds.play_object(
                    f"car_{thing.kind}", 0.0, spot.volume * fade, False
                )
            elif (
                thing.kind == "field"
                and dist < 0.01
                and (self.on_platform is not None or self.airborne)
            ):
                # The swarm is below you while you're up on its platform
                # or flying over it: muffled and quieter.
                self.sounds.play_object(sound, 0.0, spot.volume * fade * 0.35, True)
            else:
                self.sounds.play_object_at(sound, listener, x, y, hearing, fade)

            if thing.kind in HAZARD_KINDS:
                near, far = config.PING_INTERVAL_NEAR, config.PING_INTERVAL_FAR
            elif thing.kind in ("field", "gap"):
                near, far = 0.6, 1.6
            else:
                near, far = (
                    config.POWERUP_PING_INTERVAL_NEAR,
                    config.POWERUP_PING_INTERVAL_FAR,
                )
            thing.next_ping = self.time + near + (far - near) * (dist / hearing)


# ==================================================================
# The game screen
# ==================================================================

_SPEED_KEYS = {"w": 1, "up": 1, "s": -1, "down": -1}
_LEFT_KEYS = ("a", "left")
_RIGHT_KEYS = ("d", "right")
# Everything that moves or steers you: locked in a car or a rocket.
_MOVEMENT_KEYS = (*_SPEED_KEYS, *_LEFT_KEYS, *_RIGHT_KEYS)


class RunningArea(GameArea):
    """
    One game, as a Soundstage Games GameArea. Keys go to the Game, and
    every frame moves it along. Escape opens the framework's pause
    menu (Resume, or Quit to main menu, and Escape again quits), which
    freezes the game and pauses its sounds. Once the game is over,
    Enter or Escape goes back to the main menu.

    W and S (or Up and Down) repeat on their own quick timer while held,
    like before, instead of the framework's slower key repeat.

    Every frame, the things in the world are handed to Soundstage's
    mono assist, so a player with it on hears them called out ("hurdle
    front left"), a chime as each comes into view, and the sonar for
    lining up. Each is heard from its nearest point, like its pings.
    Nothing is called out in a car or a rocket, since you can't steer.
    """

    def __init__(self, sounds, speech):
        super().__init__("Running", escape="game")
        self.bank = sounds
        self.speech = speech
        self.game = None
        self.held = None  # (key, delta, next_repeat_time) for W or S held
        self.clock_time = 0.0
        self.announced = False
        # Things mono assist is watching: id(thing) -> (thing, source).
        self.named = {}

    def on_pushed(self):
        # The game speaks its own "Get ready" intro when it starts.
        zones = chosen_zones(self.app.settings)
        # Zones turned on since startup are made now, before the run
        # starts, so a new zone never pauses the run.
        if zones:
            register_ambiences(self.app.sounds, *zones)
        self.game = Game(self.bank, self.speech, zones=zones)
        self.ambience.volume = config.AMBIENCE_VOLUME

    def announce(self, prefix=""):
        # Nothing extra when the game first starts, so the game's own
        # intro isn't cut off. Coming back from the pause menu says so.
        if self.announced:
            self.speak(joined(prefix, "Resumed"))
        self.announced = True

    def on_key(self, event):
        if event.repeat:
            return
        game, key = self.game, event.key

        if key == "escape":
            if game.over:
                self.leave()
            else:
                self.pause()
        elif game.over:
            if key == "enter":
                self.leave()
        elif key in _MOVEMENT_KEYS and game.controls_locked:
            self.held = None
            game.locked_key()
        elif key in _SPEED_KEYS:
            delta = _SPEED_KEYS[key]
            game.change_speed(delta)
            self.held = (key, delta, self.clock_time + config.SPEED_REPEAT_DELAY)
        elif key == "space":
            game.jump()
        elif key == "e":
            game.speak_energy()
        elif key == "l":
            game.speak_lives()
        elif key == "t":
            game.speak_time()
        elif key == "r":
            game.press_rocket()
        elif key == "c":
            game.toggle_autopilot()
        elif key == "v":
            game.press_vehicle()
        elif key == "f1":
            game.speak_help()

    def on_key_up(self, key):
        if self.held and key == self.held[0]:
            self.held = None

    def on_update(self, dt):
        dt = min(dt, 0.1)
        self.clock_time += dt
        game = self.game

        # Holding W or S repeats the speed change quickly.
        if game.controls_locked:
            self.held = None
        if self.held and self.clock_time >= self.held[2] and not game.over:
            game.change_speed(self.held[1], repeat=True)
            self.held = (
                self.held[0],
                self.held[1],
                self.clock_time + config.SPEED_REPEAT_INTERVAL,
            )

        turn = 0
        if not game.controls_locked:
            if any(self.is_held(k) for k in _RIGHT_KEYS):
                turn += 1
            if any(self.is_held(k) for k in _LEFT_KEYS):
                turn -= 1
        game.update(dt, turn)
        if not game.over and game.zone != self.zone:
            self.set_zone(game.zone)
        self.update_mono()

    def update_mono(self):
        """
        Keep mono assist up to date: the area's listener stands where
        you are, facing your heading, and every thing worth calling out
        is tracked at its nearest point. Things that are gone, or no
        longer worth calling out, are removed.
        """

        game = self.game
        self.listener.move_to(game.x, game.y)
        self.listener.facing = game.heading % 360
        wanted = {}
        if not game.over and not game.controls_locked:
            wanted = {id(t): t for t in game.things if self.calls_out(t)}
        for key in list(self.named):
            if key not in wanted:
                self.named.pop(key)[1].remove()
        for key, thing in wanted.items():
            x, y = game.nearest_point(thing)
            if key in self.named:
                self.named[key][1].move_to(x, y)
            else:
                name, priority = CALLOUTS[thing.kind]
                self.named[key] = (thing, self.track(name, x, y, priority))

    def calls_out(self, thing):
        """
        Whether mono assist should call a thing out: anything that
        still pings, except car pickups, things you've jumped over, the
        swarm under a platform, and any stair but the first.
        """

        if thing.kind not in CALLOUTS or thing.cleared or thing.extra.get("car"):
            return False
        if thing.kind == "stair" and thing.extra["step"] > 0:
            return False
        return self.game._should_ping(thing)

    def leave(self):
        """Stop every sound and the speech, and go back to the main menu."""
        self.named.clear()
        self.speech.silence()
        self.bank.stop_all()
        self.app.sounds.play("ui.menu.back")
        self.quit_game()
