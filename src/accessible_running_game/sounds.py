"""
The sound bank: every synthesized sound, played through Soundstage
Games.

synth.py makes the raw waveforms. This module registers each one with
the Soundstage Games App's sound registry, which makes them all once
when the game starts (or reads them from its cache in ~/.soundstage, so
the next start is quick) and plays them through the framework's Mixer. It keeps
the small play_* methods the game, the menus, and the sound tutorial
all share, so the tutorial plays exactly what you hear in the game.

Footsteps come from the framework's built-in footsteps, which started
life in this game, played through its Footsteps class so left and right
feet alternate the same way in every Soundstage game. The game still
decides when each step lands, since one step is one stride of distance
covered. "default", the gravel path, is the framework's gravel surface.

Panning is the framework's equal-power curve: as a sound moves from
left to right, its total loudness stays even instead of dipping in the
middle. pan is -1 for hard left, 0 for centre, and +1 for hard right.
Pan and volume changes glide over a tenth of a second instead of
jumping, so the game's per-frame panning sounds smooth.

Things in the world that ping are registered as positional, so the
framework keeps a muffled copy of each for when it's behind (or below)
you. play_object_at places a ping with the framework's positional
maths: both copies play together, crossfading by how far behind you
the thing is, so a ping gets duller gradually as it swings past your
shoulder instead of switching all at once.
"""

from soundstage_games import AMBIENCES, Footsteps, register_footsteps

from . import config, synth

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


class SoundBank:
    def __init__(self, registry):
        """
        Register every sound with registry, the App's app.sounds. The
        App makes them all when the game starts.
        """

        self.registry = registry
        self.mixer = registry.mixer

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

        # The App already registers every surface in a real game; tests
        # make headless Apps, which don't, so make sure of ours.
        surfaces = sorted({surface(t) for t in config.GROUND_TEXTURES})
        register_footsteps(self.registry, *surfaces)
        # The game times its own steps, so nothing calls update; it
        # just asks for one step at a time.
        self.footsteps = Footsteps(
            self.registry, surface("default"), volume=config.MASTER_VOLUME
        )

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

    def play_footstep(self, speed_level, texture="default", zone=None):
        """
        One footstep through the framework's Footsteps: left and right
        feet alternate, each nudged a little to its own side, with a
        touch of random loudness, the way no two real footfalls land
        exactly alike. texture is the ground underfoot, one of
        config.GROUND_TEXTURES. zone, if given, is the Soundstage
        ambience whose ground the feet follow instead, with its patches
        (ice in the snow) and, indoors, the room's echo.
        """

        kind = "run" if speed_level >= config.RUN_SPEED else "walk"
        self._set_ground(texture, zone)
        # Faster steps land harder.
        self.footsteps.step(kind, 0.75 + 0.25 * speed_level / config.MAX_SPEED)

    def play_landing(self, texture="default", zone=None):
        """
        Both feet hitting the ground after a jump, on this texture, or
        on the zone's ground if one is given.
        """

        self._set_ground(texture, zone)
        self.footsteps.land()

    def _set_ground(self, texture, zone):
        """Point the footsteps at a texture, or at a zone's ground."""
        if zone is None:
            self.footsteps.set_surface(surface(texture))
        else:
            self.footsteps.follow(AMBIENCES[zone])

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

    def play_object_at(self, kind, listener, x, y, hearing, volume=1.0):
        """
        Play kind, one of OBJECT_KINDS, from the spot (x, y), placed for
        listener, a framework Listener standing where you are and
        facing your heading. The framework works out the pan, the
        distance fade out to hearing squares, and how much of the
        muffled copy to play from how far behind you it is. volume
        multiplies all that, like the fade in for something that's just
        appeared.
        """

        if not self.registry.has(kind):
            return None
        return self.registry.play_at(
            kind,
            listener,
            x,
            y,
            volume=volume * config.MASTER_VOLUME,
            hearing_distance=hearing,
        )
