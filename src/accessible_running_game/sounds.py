"""
The sound bank: every synthesized sound, played through Soundstage
Games.

synth.py makes the raw waveforms. This module registers each one with
the Soundstage Games sound registry, which makes them all once at
startup (or reads them from its cache in ~/.soundstage, so the next
start is quick) and plays them through the framework's Mixer. It keeps
the small play_* methods the game, the menus, and the sound tutorial
all share, so the tutorial plays exactly what you hear in the game.

Footsteps come from the framework's built-in footsteps, which started
life in this game. "default", the gravel path, is the framework's
gravel surface.

Panning is the framework's equal-power curve: as a sound moves from
left to right, its total loudness stays even instead of dipping in the
middle. pan is -1 for hard left, 0 for centre, and +1 for hard right.
Pan and volume changes glide over a tenth of a second instead of
jumping, so the game's per-frame panning sounds smooth.

Things in the world that ping are registered as positional, so the
framework keeps a muffled copy of each for when it's behind (or below)
you.
"""

import random

import pygame
from soundstage_games import Mixer, SoundRegistry, Synth, register_footsteps
from soundstage_games.cache import SoundCache

from . import config, synth

GAME_NAME = "Accessible Running Game"

# Stair steps each knock and land on their own note.
STAIR_PITCHES = config.STAIR_STEPS[1]
# Everything in the world that pings, and so needs a muffled copy for
# when it's behind (or below) you.
OBJECT_KINDS = (
    "obstacle",
    "energy",
    "life",
    "rocket",
    "multiplier",
    "vehicle",
    "wall",
    "platform",
    "field",
    "bridge",
    "gap",
) + tuple(f"stair_{i}" for i in range(STAIR_PITCHES))

# The menu sounds go on the framework's ui bus; everything else is an
# effect.
UI_SOUNDS = ("menu_move", "menu_wrap", "menu_select", "menu_back")


def surface(texture):
    """
    The framework footstep surface for one of config.GROUND_TEXTURES.
    The running game's "default" gravel path is the framework's gravel.
    """

    return "gravel" if texture == "default" else texture


def init_mixer():
    """
    Set the mixer up before pygame.init() so it uses our sample rate,
    exactly, in the same format Soundstage Games starts it in.
    """

    pygame.mixer.pre_init(config.SAMPLE_RATE, -16, 2, 512, allowedchanges=0)


class SoundBank:
    def __init__(self, cache_folder=None):
        """
        Register every sound, start the framework's Mixer, and make (or
        load from the cache) every sound. cache_folder is where made
        sounds are kept, ~/.soundstage/cache if left out.
        """

        self.mixer = Mixer(config.SAMPLE_RATE, channels=config.MIXER_CHANNELS)
        self.synth = Synth(config.SAMPLE_RATE)
        self.registry = SoundRegistry(
            self.mixer, self.synth, SoundCache(cache_folder), game_name=GAME_NAME
        )
        self._step_count = 0
        self._rng = random.Random()

        recipes = {
            "obstacle": synth.obstacle_ping,
            "energy": synth.energy_ping,
            "life": synth.life_ping,
            "rocket": synth.rocket_ping,
            "multiplier": synth.multiplier_ping,
            "energy_collect": synth.energy_collect,
            "life_collect": synth.life_collect,
            "rocket_collect": synth.rocket_collect,
            "multiplier_collect": synth.multiplier_collect,
            "rocket_launch": synth.rocket_launch,
            "rocket_engine": synth.rocket_engine,
            "rocket_descent": synth.rocket_descent,
            "rocket_boost": synth.rocket_boost,
            "level_up": synth.level_up,
            "wall": synth.wall_ping,
            "platform": synth.platform_ping,
            "field": synth.field_ping,
            "jump_cue": synth.jump_cue,
            "platform_land": synth.platform_land,
            "platform_edge": synth.platform_edge,
            "platform_drop": synth.platform_drop,
            "platform_fall": synth.platform_fall,
            "vehicle": synth.vehicle_ping,
            "vehicle_collect": synth.vehicle_collect,
            "car_chirp": synth.car_chirp,
            "car_door_open": synth.car_door_open,
            "car_door_close": synth.car_door_close,
            "car_ignition": synth.car_ignition,
            "car_idle": synth.car_idle,
            "car_accelerate": synth.car_accelerate,
            "car_cruise": synth.car_cruise,
            "car_decelerate": synth.car_decelerate,
            "car_shutoff": synth.car_shutoff,
            "car_cabin": synth.car_cabin,
            "car_passby": synth.car_passby,
            "bridge": synth.bridge_ping,
            "gap": synth.gap_ping,
            "bridge_enter": synth.bridge_enter,
            "bridge_wind": synth.bridge_wind,
            "bridge_edge": synth.bridge_edge,
            "jump_takeoff": synth.jump_takeoff,
            "jump_air": synth.jump_air,
            "obstacle_cleared": synth.obstacle_cleared,
            "obstacle_hit": synth.obstacle_hit,
            "life_lost": synth.life_lost,
            "energy_out": synth.energy_out,
            "game_over": synth.game_over,
            "safety_tick": synth.safety_tick,
            "safety_over": synth.safety_over,
            "speed_stopped": synth.speed_stopped,
            "speed_blocked": synth.speed_blocked,
            "tired_slowdown": synth.tired_slowdown,
            "breath": synth.breath,
            "energy_warning": synth.energy_warning,
            "turn_tick": synth.turn_tick,
            "autopilot_on": synth.autopilot_on,
            "autopilot_off": synth.autopilot_off,
            "menu_move": synth.menu_move,
            "menu_wrap": synth.menu_wrap,
            "menu_select": synth.menu_select,
            "menu_back": synth.menu_back,
        }

        for texture in config.GROUND_TEXTURES:
            recipes[f"tire_{texture}"] = lambda t=texture: synth.tire_loop(t)
        for stage in range(synth.CAR_COOLING_STAGES):
            recipes[f"car_cooling_{stage}"] = lambda n=stage: synth.car_cooling(n)
        for kind, _ in config.CAR_PICKUP_KINDS:
            recipes[f"car_{kind}"] = lambda k=kind: synth.car_pickup_ping(k)
        for i in range(STAIR_PITCHES):
            recipes[f"stair_{i}"] = lambda n=i: synth.stair_ping(n)
            recipes[f"stair_land_{i}"] = lambda n=i: synth.stair_land(n)
        for level in range(1, config.MAX_SPEED + 1):
            recipes[f"speed_up_{level}"] = lambda n=level: synth.speed_change(n, True)
            recipes[f"speed_down_{level}"] = lambda n=level: synth.speed_change(
                n, False
            )

        for name, make in recipes.items():
            # The registry hands recipes the Synth and a seed. These
            # recipes are the game's own, made at the same sample rate,
            # so they just ignore both.
            self.registry.register(
                name,
                lambda _synth, _seed, make=make: make(),
                bus="ui" if name in UI_SOUNDS else "effects",
                positional=name in OBJECT_KINDS,
            )

        register_footsteps(self.registry, *{surface(t) for t in config.GROUND_TEXTURES})

        self.mixer.start()
        self.registry.load_all()
        self.enabled = self.mixer.enabled

    # --------------------------------------------------------------
    # General
    # --------------------------------------------------------------

    def play(self, name, pan=0.0, volume=1.0, loops=0, fade_ms=0):
        """
        Play a sound once, or loop it until stopped with loops=-1.
        fade_ms fades it in, so long background sounds never jump in
        at full volume. Returns the framework Handle it is playing on
        (so its panning can be updated), or None for an unknown sound.
        """

        if not self.registry.has(name):
            return None
        return self.registry.play(
            name,
            pan=pan,
            volume=volume * config.MASTER_VOLUME,
            loop=loops == -1,
            fade_in=fade_ms / 1000.0,
        )

    def update(self, dt):
        """
        Glide every playing sound's pan and volume along. Call once a
        frame with the seconds since the last one.
        """

        self.mixer.update(dt)

    @staticmethod
    def fade_channel(handle, ms):
        """
        Fade a sound out over ms milliseconds, then stop it.
        """

        if handle is not None:
            handle.stop(fade_out=ms / 1000.0)

    @staticmethod
    def set_pan(handle, pan, volume):
        if handle is not None:
            handle.set_pan(pan)
            handle.set_volume(volume * config.MASTER_VOLUME)

    @staticmethod
    def stop_channel(handle):
        if handle is not None:
            handle.stop()

    def stop_all(self):
        self.mixer.stop_all()

    # --------------------------------------------------------------
    # Named helpers
    # --------------------------------------------------------------

    def play_footstep(self, speed_level, texture="default"):
        """
        Left and right feet alternate, each nudged a little to its own
        side. The framework picks a random variant of the step that
        wasn't heard recently, and each one gets a touch of random
        loudness and placement, the way no two real footfalls land
        exactly alike. texture is the ground underfoot, one of
        config.GROUND_TEXTURES.
        """

        kind = "run" if speed_level >= config.RUN_SPEED else "walk"
        self._step_count += 1
        foot_pan = -0.15 if self._step_count % 2 else 0.15
        foot_pan += self._rng.uniform(-0.04, 0.04)
        # Faster steps land harder, and each one a little differently.
        volume = 0.75 + 0.25 * speed_level / config.MAX_SPEED
        volume *= self._rng.uniform(0.86, 1.0)
        return self.play(f"footstep.{kind}.{surface(texture)}", foot_pan, volume)

    def play_landing(self, texture="default"):
        """
        Both feet hitting the ground after a jump, on this texture.
        """

        return self.play(f"footstep.land.{surface(texture)}")

    def play_speed_change(self, level, up):
        if level <= 0:
            return self.play("speed_stopped")
        return self.play(f"speed_{'up' if up else 'down'}_{level}")

    def play_object(self, kind, pan, volume, behind):
        """
        kind is one of OBJECT_KINDS. Behind you, it plays the muffled
        copy the framework made for it.
        """

        if not self.registry.has(kind):
            return None
        return self.registry.play(
            kind, pan=pan, volume=volume * config.MASTER_VOLUME, muffled=behind
        )
