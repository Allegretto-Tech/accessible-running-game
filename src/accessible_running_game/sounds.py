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

import numpy as np
import pygame

from . import config, synth

FOOTSTEP_VARIANTS = 4
# Everything in the world that pings, and so needs a muffled copy for
# when it's behind (or below) you.
OBJECT_KINDS = (
    "obstacle",
    "energy",
    "life",
    "rocket",
    "multiplier",
    "wall",
    "platform",
    "field",
)


def init_mixer():
    """
    Set the mixer up before pygame.init() so it uses our sample rate.
    """

    pygame.mixer.pre_init(config.SAMPLE_RATE, -16, 2, 512)


def _to_sound(mono):
    """
    Turn a mono float wave into a stereo 16-bit pygame Sound. Both
    channels are identical; panning is done at play time.
    """

    pcm = np.clip(mono, -1.0, 1.0)
    pcm = (pcm * 32767).astype(np.int16)
    stereo = np.ascontiguousarray(np.column_stack((pcm, pcm)))
    return pygame.sndarray.make_sound(stereo)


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
            "platform_step": synth.platform_step,
            "platform_edge": synth.platform_edge,
            "platform_drop": synth.platform_drop,
            "platform_fall": synth.platform_fall,
            "jump_takeoff": synth.jump_takeoff,
            "jump_air": synth.jump_air,
            "jump_land": synth.jump_land,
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

        # Things behind you are heard through a muffled copy.
        for name in OBJECT_KINDS:
            waves[name + "_behind"] = synth.muffle(waves[name])

        for v in range(FOOTSTEP_VARIANTS):
            waves[f"walk_{v}"] = synth.footstep_walk(v)
            waves[f"run_{v}"] = synth.footstep_run(v)

        for level in range(1, config.MAX_SPEED + 1):
            waves[f"speed_up_{level}"] = synth.speed_change(level, up=True)
            waves[f"speed_down_{level}"] = synth.speed_change(level, up=False)

        self._sounds = {name: _to_sound(wave) for name, wave in waves.items()}
        self._step_count = 0

    # --------------------------------------------------------------
    # General
    # --------------------------------------------------------------

    def play(self, name, pan=0.0, volume=1.0, loops=0):
        """
        Play a sound once, or loop it until stopped with loops=-1.
        Returns the pygame Channel it is playing on
        (so its panning can be updated), or None.
        """

        sound = self._sounds.get(name)
        if sound is None:
            return None

        try:
            channel = sound.play(loops=loops)
        except Exception:
            return None

        if channel is not None:
            channel.set_volume(*pan_volumes(pan, volume))
        return channel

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

    def play_footstep(self, speed_level):
        """
        Left and right feet alternate, each nudged a little to its own
        side, and cycle through slightly different variants.
        """

        kind = "run" if speed_level >= config.RUN_SPEED else "walk"
        self._step_count += 1
        foot_pan = -0.15 if self._step_count % 2 else 0.15
        variant = self._step_count % FOOTSTEP_VARIANTS
        # Faster steps land harder.
        volume = 0.75 + 0.25 * speed_level / config.MAX_SPEED
        return self.play(f"{kind}_{variant}", foot_pan, volume)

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
