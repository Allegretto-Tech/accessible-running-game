"""
The sound bank: every synthesized sound, ready to play through
pygame's mixer with stereo panning.

synth.py makes the raw waveforms. This module renders each one once
at startup, turns it into a pygame Sound, and offers small play_*
methods the game, the menus, and the sound tutorial all share, so the
tutorial plays exactly what you hear in the game.

Panning uses an "equal power" curve: as a sound moves from left to
right, its total loudness stays even instead of dipping in the middle.
pan is -1 for hard left, 0 for centre, and +1 for hard right.
"""

import math
import random
from collections import deque

import numpy as np
import pygame

from . import config, synth

# How many versions of each step to make, and how many of the most
# recently played ones are kept out of the next random pick. With 10
# variants and the last 4 held back, a step is chosen from 6 options
# each time: never a repeat, and never a loop you can learn.
FOOTSTEP_VARIANTS = 10
FOOTSTEP_AVOID_RECENT = 4
# Everything in the world that pings, and so needs a muffled copy for
# when it's behind (or below) you.
# Stair steps each knock and land on their own note.
STAIR_PITCHES = config.STAIR_STEPS[1]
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


def init_mixer():
    """
    Set the mixer up before pygame.init() so it uses our sample rate.
    """

    pygame.mixer.pre_init(config.SAMPLE_RATE, -16, 2, 512)


def _to_sound(wave):
    """
    Turn a float wave into a stereo 16-bit pygame Sound. A mono wave
    (one column) goes to both ears identically, and panning is done at
    play time. A true stereo wave (two columns, left and right) keeps
    its own left and right, so it can sound wide; panning still works
    on top, like a balance knob.
    """

    pcm = np.clip(wave, -1.0, 1.0)
    pcm = (pcm * 32767).astype(np.int16)
    if pcm.ndim == 1:
        pcm = np.column_stack((pcm, pcm))
    return pygame.sndarray.make_sound(np.ascontiguousarray(pcm))


def pan_volumes(pan, volume):
    """
    Equal-power stereo panning: returns (left, right) volumes.
    """

    pan = max(-1.0, min(1.0, pan))
    angle = (pan + 1.0) * math.pi / 4.0
    v = max(0.0, min(1.0, volume * config.MASTER_VOLUME))
    return v * math.cos(angle), v * math.sin(angle)


class SoundBank:
    def __init__(self):
        self.enabled = pygame.mixer.get_init() is not None
        self._sounds = {}
        if not self.enabled:
            return

        pygame.mixer.set_num_channels(config.MIXER_CHANNELS)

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

        waves = {name: recipe() for name, recipe in recipes.items()}

        for texture in config.GROUND_TEXTURES:
            waves[f"tire_{texture}"] = synth.tire_loop(texture)
        for stage in range(synth.CAR_COOLING_STAGES):
            waves[f"car_cooling_{stage}"] = synth.car_cooling(stage)
        for kind, _ in config.CAR_PICKUP_KINDS:
            waves[f"car_{kind}"] = synth.car_pickup_ping(kind)

        for i in range(STAIR_PITCHES):
            waves[f"stair_{i}"] = synth.stair_ping(i)
            waves[f"stair_land_{i}"] = synth.stair_land(i)

        # Things behind you are heard through a muffled copy.
        for name in OBJECT_KINDS:
            waves[name + "_behind"] = synth.muffle(waves[name])

        # Every ground texture: several walking and running steps,
        # and a landing, named like "grass_walk_2" and "grass_land".
        for texture in config.GROUND_TEXTURES:
            for v in range(FOOTSTEP_VARIANTS):
                for kind in ("walk", "run"):
                    waves[f"{texture}_{kind}_{v}"] = synth.ground_sound(
                        texture, kind, v
                    )
            waves[f"{texture}_land"] = synth.ground_sound(texture, "land")

        for level in range(1, config.MAX_SPEED + 1):
            waves[f"speed_up_{level}"] = synth.speed_change(level, up=True)
            waves[f"speed_down_{level}"] = synth.speed_change(level, up=False)

        self._sounds = {name: _to_sound(wave) for name, wave in waves.items()}
        self._step_count = 0
        self._rng = random.Random()
        self._recent_steps = {}

    # --------------------------------------------------------------
    # General
    # --------------------------------------------------------------

    def play(self, name, pan=0.0, volume=1.0, loops=0, fade_ms=0):
        """
        Play a sound once, or loop it until stopped with loops=-1.
        fade_ms fades it in, so long background sounds never jump in
        at full volume. Returns the pygame Channel it is playing on
        (so its panning can be updated), or None.
        """

        sound = self._sounds.get(name)
        if sound is None:
            return None

        try:
            channel = sound.play(loops=loops, fade_ms=fade_ms)
        except Exception:
            return None

        if channel is not None:
            channel.set_volume(*pan_volumes(pan, volume))
        return channel

    @staticmethod
    def fade_channel(channel, ms):
        """
        Fade a channel out over ms milliseconds, then stop it.
        """

        if channel is not None:
            try:
                channel.fadeout(int(ms))
            except Exception:
                pass

    @staticmethod
    def set_pan(channel, pan, volume):
        if channel is not None:
            try:
                channel.set_volume(*pan_volumes(pan, volume))
            except Exception:
                pass

    @staticmethod
    def stop_channel(channel):
        if channel is not None:
            try:
                channel.stop()
            except Exception:
                pass

    def stop_all(self):
        if self.enabled:
            pygame.mixer.stop()

    # --------------------------------------------------------------
    # Named helpers
    # --------------------------------------------------------------

    def _pick_variant(self, key):
        """
        A random variant for this texture and stride, skipping the ones
        heard most recently, so the same step never plays twice in a row
        and there is no fixed order for the ear to latch onto.
        """

        recent = self._recent_steps.setdefault(
            key, deque(maxlen=FOOTSTEP_AVOID_RECENT)
        )
        choices = [v for v in range(FOOTSTEP_VARIANTS) if v not in recent]
        variant = self._rng.choice(choices)
        recent.append(variant)
        return variant

    def play_footstep(self, speed_level, texture="default"):
        """
        Left and right feet alternate, each nudged a little to its own
        side. Each step is a random variant (see _pick_variant) with a
        touch of random loudness and placement, the way no two real
        footfalls land exactly alike. texture is the ground underfoot,
        one of config.GROUND_TEXTURES.
        """

        kind = "run" if speed_level >= config.RUN_SPEED else "walk"
        self._step_count += 1
        foot_pan = -0.15 if self._step_count % 2 else 0.15
        foot_pan += self._rng.uniform(-0.04, 0.04)
        variant = self._pick_variant((texture, kind))
        # Faster steps land harder, and each one a little differently.
        volume = 0.75 + 0.25 * speed_level / config.MAX_SPEED
        volume *= self._rng.uniform(0.86, 1.0)
        return self.play(f"{texture}_{kind}_{variant}", foot_pan, volume)

    def play_landing(self, texture="default"):
        """
        Both feet hitting the ground after a jump, on this texture.
        """

        return self.play(f"{texture}_land")

    def play_speed_change(self, level, up):
        if level <= 0:
            return self.play("speed_stopped")
        return self.play(f"speed_{'up' if up else 'down'}_{level}")

    def play_object(self, kind, pan, volume, behind):
        """
        kind is one of OBJECT_KINDS.
        """

        name = kind + ("_behind" if behind else "")
        return self.play(name, pan, volume)
