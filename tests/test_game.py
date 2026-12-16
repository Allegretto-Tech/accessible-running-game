import math
import os

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest
from soundstage_games import AMBIENCES, INDOOR, OUTDOOR, URGENT

from accessible_running_game import config, game
from accessible_running_game.game import Game, Thing
from accessible_running_game.speech import Speech, SpeechSettings

DT = 1 / 60


class FakeSounds:
    def __init__(self):
        self.played = []
        self.pans = []
        self.steps = []
        self.step_zones = []

    def play(self, name, pan=0.0, volume=1.0, loops=0, fade_ms=0):
        self.played.append(name)
        self.pans.append((name, pan))
        return None

    def play_footstep(self, level, texture="default", zone=None):
        self.played.append("footstep")
        self.steps.append(texture)
        self.step_zones.append(zone)

    def play_landing(self, texture="default", zone=None):
        self.played.append(f"land_{texture}")

    def play_speed_change(self, level, up):
        self.played.append(f"speed_{level}")

    def play_object(self, kind, pan, volume, behind):
        self.played.append(("ping", kind, round(pan, 2), behind))

    def play_object_at(self, kind, listener, x, y, hearing, volume=1.0):
        from soundstage_games.positional import place

        spot = place(listener, x, y, hearing)
        self.played.append(("ping", kind, round(spot.pan, 2), round(spot.behind, 2)))

    def stop_channel(self, channel):
        pass

    def fade_channel(self, channel, ms):
        pass

    def set_pan(self, channel, pan, volume):
        pass

    def stop_all(self):
        pass

    def count(self, name):
        return self.played.count(name)


def make_game(seed=1):
    g = Game(FakeSounds(), Speech(enabled=False), seed=seed)
    g._spawn = lambda: None  # tests place things by hand unless noted
    return g


def run(g, seconds, turn=0):
    for _ in range(round(seconds / DT)):
        g.update(DT, turn)


def test_speed_table_endpoints():
    assert game.step_interval(1) == pytest.approx(1.0)
    assert game.squares_per_step(1) == pytest.approx(3.0)
    assert game.step_interval(30) == pytest.approx(0.3)
    assert game.squares_per_step(30) == pytest.approx(10.0)
    speeds = [game.velocity(level) for level in range(1, 31)]
    assert speeds == sorted(speeds)


def test_starts_still_and_only_w_works():
    g = make_game()
    g.jump()
    run(g, 2.0, turn=1)
    assert (g.x, g.y, g.heading, g.distance) == (0, 0, 0, 0)
    assert not g.airborne
    g.change_speed(-1)
    assert g.speed == 0
    assert g.energy == 100


def test_speed_one_moves_three_squares_per_footstep():
    g = make_game()
    g.change_speed(+1)
    run(g, 5.0)
    # One footstep right away, then one per second.
    assert g.sounds.count("footstep") == 6
    assert g.distance == pytest.approx(15.0, abs=0.1)


def test_speed_thirty_steps_every_point_three_seconds():
    g = make_game()
    for _ in range(30):
        g.change_speed(+1)
    g.sounds.played.clear()
    run(g, 3.0)
    assert 9 <= g.sounds.count("footstep") <= 11
    assert g.distance == pytest.approx(100.0, abs=0.5)


def test_energy_drain_at_top_speed_takes_two_minutes_to_half():
    g = make_game()
    g.speed = 30
    run(g, 119.0)
    assert g.energy > 50
    run(g, 2.0)
    assert g.energy < 50


def test_no_drain_when_stopped():
    g = make_game()
    run(g, 30.0)
    assert g.energy == 100


def test_tired_caps_speed():
    g = make_game()
    g.speed = 30
    g.energy = 25.0
    run(g, DT)
    assert g.speed == game.speed_cap(g.energy) < 30
    capped = g.speed
    g.change_speed(+1)
    assert g.speed == capped
    assert "speed_blocked" in g.sounds.played


def test_jump_doubles_distance_and_avoids_obstacles():
    g = make_game()
    g.speed = 10
    g._place("obstacle", 20, 0)
    g.jump()
    assert g.airborne
    steps_before = g.sounds.count("footstep")
    run(g, 2.0 + DT)
    assert not g.airborne
    assert g.sounds.count("footstep") == steps_before
    assert g.distance == pytest.approx(2 * 2 * game.velocity(10), rel=0.02)
    assert g.lives == 1 and not g.over
    assert g.obstacles_jumped == 1
    assert "jump_takeoff" in g.sounds.played
    assert f"land_{g.ground}" in g.sounds.played
    assert g.speed == 10


def test_space_ignored_in_air():
    g = make_game()
    g.speed = 5
    g.jump()
    land = g.land_at
    run(g, 0.5)
    g.jump()
    assert g.land_at == land


def test_obstacle_hit_with_one_life_is_game_over():
    g = make_game()
    g.speed = 10
    g._place("obstacle", 10, 0.5)
    run(g, 2.0)
    assert g.over
    assert g.lives == 0
    assert "game_over" in g.sounds.played


def test_obstacle_hit_with_spare_life_gives_safety():
    g = make_game()
    g.lives = 2
    g.speed = 10
    g.energy = 30
    hit = g._place("obstacle", 10, 0.5)
    run(g, 2.0)
    assert not g.over
    assert g.lives == 1
    assert hit not in g.things
    assert g.safe
    run(g, config.SAFETY_SECONDS)
    assert not g.safe and "safety_over" in g.sounds.played
    assert g.energy >= config.RECOVERY_ENERGY - 1


def test_side_obstacle_is_missed():
    g = make_game()
    g.speed = 10
    g._place("obstacle", 10, 4)
    run(g, 3.0)
    assert not g.over


def test_turning_changes_heading_and_avoids_obstacle():
    g = make_game()
    g.speed = 10
    g._place("obstacle", 40, 0)
    run(g, 1.5, turn=-1)  # turn left
    run(g, 3.0)
    assert not g.over
    assert g.heading > 180  # turned left, wrapped below 360


def test_collect_energy_capped():
    g = make_game()
    g.speed = 10
    g.energy = 95
    g._place("energy", 10, 1.0)
    run(g, 2.0)
    assert g.energy <= 100
    assert g.powerups_collected == 1
    assert "energy_collect" in g.sounds.played


def test_collect_extra_life():
    g = make_game()
    g.speed = 10
    g._place("life", 10, -2.0)
    run(g, 2.0)
    assert g.lives == 2


def test_extra_life_past_max_lives_gives_energy():
    g = make_game()
    g.lives = config.MAX_LIVES
    g.energy = 40.0
    g.speed = 10
    g._place("life", 10, -2.0)
    run(g, 2.0)
    assert g.lives == config.MAX_LIVES
    assert g.energy > 40.0 - 5  # gained energy, minus a little running drain
    assert "energy_collect" in g.sounds.played
    assert "life_collect" not in g.sounds.played
    assert any("energy instead" in text for text in g.speech.history)


def test_multiplied_lives_fill_up_then_spill_into_energy():
    g = make_game()
    g.lives = config.MAX_LIVES - 1
    g.energy = 30.0
    g.multiplier, g.multiplier_left = 3, 5
    text = g._collect_lives(3)
    assert g.lives == config.MAX_LIVES
    assert g.energy > 30.0
    assert "Extra life" in text and "energy instead" in text


def test_speech_settings_round_trip(tmp_path):
    path = tmp_path / "nested" / "speech.json"
    settings = SpeechSettings(voice="some.voice", rate=260, pitch=120, volume=70)
    assert settings.save(path)
    assert SpeechSettings.load(path) == settings


def test_speech_settings_survive_bad_files(tmp_path):
    missing = tmp_path / "missing.json"
    assert SpeechSettings.load(missing) == SpeechSettings()

    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert SpeechSettings.load(broken) == SpeechSettings()

    odd = tmp_path / "odd.json"
    odd.write_text('{"rate": 9999, "pitch": "high", "volume": 0, "extra": 1}')
    loaded = SpeechSettings.load(odd)
    assert loaded.rate == 500 and loaded.pitch == 100 and loaded.volume == 10


def test_disabled_speech_keeps_settings():
    s = Speech(enabled=False, settings=SpeechSettings(rate=300))
    assert s.settings.rate == 300 and s.voices() == []
    s.apply(SpeechSettings(volume=50))
    assert s.settings.volume == 50


def test_energy_out_loses_life():
    g = make_game()
    g.lives = 2
    g.speed = 30
    g.energy = 0.01
    run(g, 0.1)
    assert g.lives == 1 and not g.over
    assert g.energy >= config.RECOVERY_ENERGY - 1


def test_obstacle_pan_follows_side():
    g = make_game()
    g._place("obstacle", 20, 10)
    run(g, DT)
    pings = [p for p in g.sounds.played if isinstance(p, tuple)]
    assert pings and pings[0][2] > 0.3  # right ear


def test_obstacles_ping_while_stopped():
    g = make_game()
    g._place("obstacle", 20, 0)
    run(g, 5.0)
    pings = [p for p in g.sounds.played if isinstance(p, tuple)]
    assert len(pings) >= 3


def test_speed_speech_is_debounced():
    g = make_game()
    for _ in range(10):
        g.change_speed(+1)
        run(g, 0.05)
    run(g, 1.0)
    spoken = [t for t in g.speech.history if t.startswith("Speed")]
    assert spoken == ["Speed 10."]


def test_speech_dedupes_by_key():
    s = Speech(enabled=False)
    s._utterance = "busy"
    s.speak("Energy 50", interrupt=False, key="energy")
    s.speak("Energy 49", interrupt=False, key="energy")
    s.speak("Hurt", interrupt=False, key="life", priority=URGENT)
    assert [m.text for m in s.waiting] == ["Energy 49", "Hurt"]
    s._utterance = None
    s.update()
    assert s.history == ["Hurt", "Energy 49"]


def test_long_random_game_runs():
    import random

    rng = random.Random(4)
    for seed in range(5):
        g = Game(FakeSounds(), Speech(enabled=False), seed=seed)
        g.lives = 5
        for frame in range(60 * 240):
            if frame % 30 == 0:
                choice = rng.random()
                if choice < 0.5:
                    g.change_speed(+1)
                elif choice < 0.6:
                    g.change_speed(-1)
                elif choice < 0.7:
                    g.jump()
            g.update(DT, rng.choice((-1, 0, 0, 1)))
            if g.over:
                break
        assert g.distance > 0
        assert len(g.things) < 40


def test_sound_bank_builds():
    from soundstage_games import App

    from accessible_running_game import sounds

    app = App("Sound Bank Test", headless=True, sample_rate=config.SAMPLE_RATE)
    bank = sounds.SoundBank(app.sounds)
    app.start()
    try:
        assert bank.registry.has("obstacle")
        assert bank.mixer.has_muffled("obstacle")
        assert not bank.mixer.has_muffled("menu_move")
        bank.play_object("obstacle", -0.5, 0.5, False)
        bank.play_object("obstacle", -0.5, 0.5, True)
        bank.play_footstep(20)
        for texture in config.GROUND_TEXTURES:
            for level in (5, 25):
                bank.play_footstep(level, texture)
            name = sounds.surface(texture)
            for kind in ("walk", "run", "land"):
                assert bank.registry.has(f"footstep.{kind}.{name}")
        handle = bank.play("rocket_engine", loops=-1)
        bank.set_pan(handle, 0.5, 0.5)
        app.step(0.2)
        bank.fade_channel(handle, 100)
        assert bank.play("no_such_sound") is None
    finally:
        app.shutdown()


def test_format_duration():
    f = game.format_duration
    assert f(0) == "0 seconds"
    assert f(1) == "1 second"
    assert f(75) == "1 minute and 15 seconds"
    assert f(120) == "2 minutes"
    assert f(3600) == "1 hour"
    assert f(3605) == "1 hour and 5 seconds"
    assert f(77 * 60 + 14) == "1 hour, 17 minutes, and 14 seconds"


def test_t_speaks_time():
    g = make_game()
    run(g, 65.5)
    g.speak_time()
    for _ in range(5):
        g.speech.update()
    assert "Time 1 minute and 5 seconds." in g.speech.history


def test_multiplier_doubles_then_steps_up_and_caps():
    g = make_game()
    g.speed = 10
    g._place("multiplier", 10, 0)
    run(g, 2.0)
    assert (g.multiplier, g.multiplier_left) == (2, 10)
    assert "multiplier_collect" in g.sounds.played

    g._place("life", 10, 0)
    run(g, 2.0)
    assert g.lives == 3 and g.multiplier_left == 9

    for expected in (3, 4, 4):
        g._place("multiplier", 10, 0)
        run(g, 2.0)
        assert g.multiplier == expected and g.multiplier_left == 10

    g._place("rocket", 10, 0)
    run(g, 2.0)
    assert g.rockets == config.START_ROCKETS + 4


def test_multiplier_runs_out():
    g = make_game()
    g.multiplier, g.multiplier_left = 2, 1
    g.speed = 10
    g._place("life", 10, 0)
    run(g, 2.0)
    assert g.lives == 3
    assert (g.multiplier, g.multiplier_left) == (1, 0)
    g._place("life", 10, 0)
    run(g, 2.0)
    assert g.lives == 4


def test_rocket_r_on_ground_only_announces():
    g = make_game()
    g.speed = 30
    g.press_rocket()
    assert not g.rocketing and g.rockets == 1


def test_rocket_needs_speed_thirty():
    g = make_game()
    g.speed = 29
    g.jump()
    g.press_rocket()
    assert not g.rocketing and g.rockets == 1


def test_rocket_flight():
    g = make_game()
    g.speed = 30
    g.energy = 80
    g.jump()
    g.press_rocket()
    assert g.rocketing and g.rockets == 0
    assert "rocket_launch" in g.sounds.played
    start = g.distance
    g._place("obstacle", 50, 0)
    run(g, config.ROCKET_DURATION - 0.5)
    assert g.rocketing and g.airborne and not g.over
    assert g.energy == 80
    run(g, 1.0)
    assert not g.rocketing and not g.airborne
    flown = g.distance - start
    expected = (
        game.velocity(30) * config.ROCKET_SPEED_MULTIPLIER * config.ROCKET_DURATION
    )
    assert flown == pytest.approx(expected, rel=0.03)
    assert g.speed == 30


def test_no_rockets_left():
    g = make_game()
    g.rockets = 0
    g.speed = 30
    g.jump()
    g.press_rocket()
    assert not g.rocketing


def test_powerup_mix_includes_new_kinds():
    g = make_game()
    kinds = {g._pick_powerup() for _ in range(500)}
    assert kinds == {"energy", "life", "rocket", "multiplier", "vehicle"}


# ------------------------------------------------------------------
# Computer autopilot
# ------------------------------------------------------------------


def test_autopilot_toggles_and_leaves_speed_alone():
    g = make_game()
    g.toggle_autopilot()
    assert g.autopilot
    assert g.sounds.count("autopilot_on") == 1
    run(g, 1.0)
    assert g.speed == 0  # it never touches speed
    g.toggle_autopilot()
    assert not g.autopilot
    assert g.sounds.count("autopilot_off") == 1


def test_autopilot_steers_around_obstacle_in_path():
    g = make_game()
    for _ in range(10):
        g.change_speed(+1)
    g.things.append(Thing("obstacle", 0.0, 60.0, born=0.0))
    g.toggle_autopilot()
    run(g, 8.0)
    assert g.lives == config.START_LIVES
    assert not g.over
    assert g.heading != 0
    assert g.obstacles_jumped == 0  # it steered, it didn't need to jump


def test_autopilot_runs_into_powerup_off_to_the_side():
    g = make_game()
    for _ in range(10):
        g.change_speed(+1)
    g.energy = 40.0
    g.things.append(Thing("energy", 20.0, 80.0, born=0.0))
    g.toggle_autopilot()
    run(g, 15.0)
    assert g.powerups_collected == 1


def test_autopilot_jumps_when_too_close_to_steer():
    g = make_game()
    for _ in range(20):
        g.change_speed(+1)
    g.things.append(Thing("obstacle", 0.0, 5.0, born=0.0))
    g.toggle_autopilot()
    run(g, 3.0)
    assert not g.over
    assert g.obstacles_jumped == 1


def test_manual_turn_overrides_autopilot():
    g = make_game()
    g.change_speed(+1)
    g.toggle_autopilot()
    run(g, 1.0, turn=-1)
    assert 300 < g.heading < 360


# ------------------------------------------------------------------
# Rocket boosts
# ------------------------------------------------------------------


def launch(g):
    g.speed = 30
    g.jump()
    g.press_rocket()
    assert g.rocketing


def test_space_boosts_rocket_by_twenty_seconds():
    g = make_game()
    launch(g)
    before = g.land_at
    g.jump()
    assert g.land_at == pytest.approx(before + config.ROCKET_BOOST_SECONDS)
    assert g.sounds.count("rocket_boost") == 1


def test_rocket_boosts_cap_at_two_minutes():
    g = make_game()
    launch(g)
    for _ in range(10):
        g.jump()
    assert g.land_at - g.rocket_launched_at == pytest.approx(
        config.ROCKET_MAX_FLIGHT_SECONDS
    )
    assert g.rocket_boosts == 5
    assert g.sounds.count("speed_blocked") == 5
    run(g, config.ROCKET_MAX_FLIGHT_SECONDS - 1.0)
    assert g.rocketing
    run(g, 2.0)
    assert not g.rocketing and not g.airborne


def test_boost_during_descent_restarts_engine():
    g = make_game()
    launch(g)
    run(g, config.ROCKET_DURATION - config.ROCKET_WARNING_SECONDS + 0.5)
    assert g.rocket_warned and g.sounds.count("rocket_descent") == 1
    g.jump()
    assert not g.rocket_warned
    assert g.sounds.count("rocket_engine") == 2
    run(g, config.ROCKET_BOOST_SECONDS - config.ROCKET_WARNING_SECONDS - 1.0)
    assert g.rocketing


# ------------------------------------------------------------------
# Difficulty over time
# ------------------------------------------------------------------


def test_levels_are_announced_every_two_minutes():
    g = make_game()
    g.speed = 5  # levels only count time spent moving
    run(g, config.LEVEL_SECONDS + 0.1)
    assert g.level == 2
    assert g.sounds.count("level_up") == 1
    run(g, config.LEVEL_SECONDS)
    assert g.level == 3


def test_difficulty_grows_with_time_and_is_gentler_when_slow():
    g = make_game()
    g.speed = 30
    assert g._difficulty() == 0
    g.run_time = config.FULL_DIFFICULTY_SECONDS / 2
    levels_done = config.FULL_DIFFICULTY_SECONDS / 2 // config.LEVEL_SECONDS
    step = config.LEVEL_SECONDS / config.FULL_DIFFICULTY_SECONDS
    assert g._difficulty() == pytest.approx(levels_done * step)
    g.run_time = config.FULL_DIFFICULTY_SECONDS * 3
    assert g._difficulty() == pytest.approx(1.0)
    g.speed = 1
    assert g._difficulty() == pytest.approx(config.SLOW_SPEED_DIFFICULTY)


def spawning_game(seed=1):
    return Game(FakeSounds(), Speech(enabled=False), seed=seed)


def test_start_has_only_one_obstacle_in_earshot():
    g = spawning_game()
    g.lives = 99
    g.speed = 20
    worst = 0
    for _ in range(60 * 90):
        g.update(DT)
        worst = max(worst, g._obstacles_heard())
    assert worst == 1


def test_more_obstacles_in_earshot_later():
    g = spawning_game()
    g.lives = 999
    g.speed = 30
    g.run_time = config.FULL_DIFFICULTY_SECONDS
    g.level = 99
    worst = 0
    for _ in range(60 * 90):
        g.update(DT)
        worst = max(worst, g._obstacles_heard())
    assert worst >= 3


def test_difficulty_steps_up_once_per_level():
    g = make_game()
    g.speed = 30
    ramps = []
    for level in range(20):
        g.run_time = level * config.LEVEL_SECONDS
        start = g._difficulty()
        g.run_time += config.LEVEL_SECONDS - 0.01
        assert g._difficulty() == start  # flat within a level
        ramps.append(start)
    steps = [b - a for a, b in zip(ramps, ramps[1:], strict=False)]
    full = round(config.FULL_DIFFICULTY_SECONDS / config.LEVEL_SECONDS)
    # Every level up to full difficulty is a small, equal step harder...
    assert all(s == pytest.approx(1 / full) for s in steps[:full])
    # ...and after that it stays put.
    assert all(s == 0 for s in steps[full:])


def test_each_new_obstacle_unlocks_five_to_seven_minutes_after_the_last():
    low, high = config.SPECIAL_UNLOCK_SECONDS
    assert (low, high) == (300.0, 420.0)
    firsts = set()
    for seed in range(40):
        g = make_game(seed)
        previous = 0.0
        for kind in config.SPECIAL_ORDER:
            gap = g.unlock_at[kind] - previous
            assert low <= gap <= high, (seed, kind, gap)
            previous = g.unlock_at[kind]
        for kind in game.HURDLE_HOSTS:
            assert g.hurdles_at[kind] == g.unlock_at[kind] + 600.0
        firsts.add(round(g.unlock_at["wall"]))
    assert len(firsts) > 30  # random, not fixed


def test_walls_and_platforms_unlock_on_the_level_timer():
    g = spawning_game()
    g.lives = 999
    g.speed = 20
    g.toggle_autopilot()
    g.run_time = g.unlock_at["wall"] - 30
    for _ in range(60 * 20):
        g.update(DT)
    assert not g.walls_on and g.walls_met == 0

    for _ in range(60 * 60):
        g.update(DT)
    assert g.walls_on and g.walls_met > 0
    assert g.platforms_met == 0
    assert any(t.startswith("Walls!") for t in g.speech.history)

    g.run_time = g.unlock_at["platform"]
    for _ in range(60 * 60):
        g.update(DT)
    assert g.platforms_on and g.platforms_met > 0


# ------------------------------------------------------------------
# Walls
# ------------------------------------------------------------------


def run_until(g, sound, seconds=20.0):
    for _ in range(round(seconds / DT)):
        g.update(DT)
        if sound in g.sounds.played:
            return True
    return False


def test_walking_into_a_wall_costs_a_life():
    g = make_game()
    g.lives = 2
    g.speed = 10
    g._structure("wall", 30, config.WALL_HALF_LENGTH)
    run(g, 5.0)
    assert g.lives == 1
    assert not any(t.kind == "wall" for t in g.things)


def test_wall_is_too_wide_to_steer_around():
    g = make_game()
    g.speed = 10
    g._structure("wall", 60, config.WALL_HALF_LENGTH)
    run(g, 0.8, turn=1)  # veer off at about 45 degrees and keep going
    run(g, 20.0)
    assert g.over
    assert "wall" in g.game_over_reason


def test_jumping_on_the_beep_clears_a_wall():
    for speed in (1, 10, 30):
        g = make_game()
        g.speed = speed
        g._structure("wall", 150, config.WALL_HALF_LENGTH)
        assert run_until(g, "jump_cue", 120.0)
        g.jump()
        run(g, 3.0)
        assert not g.over, speed
        assert g.walls_jumped == 1


# ------------------------------------------------------------------
# Platforms
# ------------------------------------------------------------------


def test_jump_onto_platform_and_run_off_the_end():
    for speed in (1, 10, 30):
        g = make_game()
        g.speed = speed
        g._place_platform(game.velocity(speed), 150)
        assert run_until(g, "jump_cue", 120.0)
        g.jump()
        run(g, 2.5)
        assert g.on_platform is not None, speed
        assert "platform_land" in g.sounds.played
        assert run_until(g, "platform_drop", 60.0), speed
        assert g.on_platform is None
        assert not g.over and "obstacle_hit" not in g.sounds.played
        assert g.platforms_climbed == 1
        assert g.powerups_collected == 1  # the prize on top


def test_running_into_platform_on_foot_costs_a_life():
    g = make_game()
    g.lives = 2
    g.speed = 10
    g._place_platform(game.velocity(10), 40)
    run(g, 10.0)
    assert g.lives == 1
    assert not any(t.is_structure for t in g.things)


def test_walking_around_the_swarm_still_hits_it():
    g = make_game()
    g.speed = 10
    g._place_platform(game.velocity(10), 40)
    # Shift sideways off the platform line, into the swarm.
    g.x += config.PLATFORM_HALF_WIDTH + 8
    run(g, 10.0)
    assert g.over
    assert "swarm" in g.game_over_reason


def test_falling_off_the_side_of_a_platform():
    g = make_game()
    g.speed = 10
    g._place_platform(game.velocity(10), 15)
    g.jump()
    run(g, 2.2)
    assert g.on_platform is not None
    run(g, 6.0, turn=1)
    assert "platform_edge" in g.sounds.played
    assert "platform_fall" in g.sounds.played
    assert g.over


def test_platform_blocks_other_spawns():
    g = spawning_game()
    g.speed = 20
    g._place_platform(game.velocity(20), 100)
    g.next_obstacle_at = 0
    g.next_powerup_at = 0
    g.update(DT)
    kinds = [t.kind for t in g.things]
    assert kinds.count("obstacle") == 0
    assert len(kinds) == 3  # platform, swarm, and the prize


# ------------------------------------------------------------------
# Autopilot with walls and platforms
# ------------------------------------------------------------------


def test_autopilot_jumps_walls_and_climbs_platforms():
    g = make_game()
    g.speed = 15
    g._structure("wall", 100, config.WALL_HALF_LENGTH)
    g.toggle_autopilot()
    run(g, 12.0)
    assert g.walls_jumped == 1 and not g.over

    g._place_platform(game.velocity(15), 120)
    # Start off to one side so it has to line up.
    g.x += 3.0
    run(g, 30.0)
    assert g.platforms_climbed == 1
    assert not g.over


# ------------------------------------------------------------------
# Staircases
# ------------------------------------------------------------------


def climb_stairs(g, jumps=10, seconds=200.0):
    """
    Play like a careful player: jump on every double beep.
    """

    beeps = 0
    for _ in range(round(seconds / DT)):
        before = g.sounds.count("jump_cue")
        g.update(DT)
        if g.sounds.count("jump_cue") > before:
            g.jump()
            beeps += 1
        if g.over or beeps > jumps and g.on_platform is None:
            break
    return beeps


def test_climb_a_staircase_step_by_step():
    for speed in (1, 10, 30):
        g = make_game(seed=3)
        g.speed = speed
        g._place_stairs(game.velocity(speed), 150)
        steps = [t for t in g.things if t.kind == "stair"]
        count = len(steps)
        assert config.STAIR_STEPS[0] <= count <= config.STAIR_STEPS[1]
        climb_stairs(g, jumps=count, seconds=400.0)
        assert not g.over, speed
        lands = [n for n in g.sounds.played if str(n).startswith("stair_land_")]
        # One landing per step, each a step higher than the last.
        assert lands == [f"stair_land_{i}" for i in range(count)], speed
        assert run_until(g, "platform_drop", 120.0), speed
        assert g.stairs_climbed == 1
        assert g.powerups_collected == 1  # the prize on the top step


def test_not_jumping_the_next_step_costs_a_life():
    g = make_game()
    g.lives = 2
    g.speed = 10
    g._place_stairs(game.velocity(10), 15)
    g.jump()
    run(g, 2.2)
    assert g.on_platform is not None and g.on_platform.extra["step"] == 0
    run(g, 10.0)  # no more jumping
    assert g.lives == 1
    assert "riser" in [k for k, v in Game._CAUSES.items() if v in g.speech.history[-1]]


def test_only_the_next_step_up_knocks():
    g = make_game()
    g.speed = 10
    g._place_stairs(game.velocity(10), 40)
    run(g, 1.0)
    knocks = {p[1] for p in g.sounds.played if isinstance(p, tuple)}
    assert "stair_0" in knocks
    assert not any(k.startswith("stair_") and k != "stair_0" for k in knocks)


def test_stairs_unlock_on_time_and_are_introduced_once():
    g = spawning_game()
    g.lives = 999
    g.speed = 20
    g.toggle_autopilot()
    g.run_time = g.unlock_at["stairs"]
    for _ in range(60 * 240):
        g.update(DT)
    assert g.stairs_on and g.stairs_met > 0
    intros = [t for t in g.speech.history if t.startswith("New: staircases")]
    assert len(intros) == 1


# ------------------------------------------------------------------
# Narrow bridges
# ------------------------------------------------------------------


def test_walk_across_a_bridge_when_centered():
    for speed in (1, 10, 30):
        g = make_game()
        g.speed = speed
        g._place_bridge(game.velocity(speed), 30)
        run(g, 30 / game.velocity(speed) + config.BRIDGE_WALK_SECONDS + 3.0)
        assert not g.over, speed
        assert g.bridges_crossed == 1
        assert "bridge_enter" in g.sounds.played
        assert "bridge_wind" in g.sounds.played
        assert g.on_bridge is None


def test_drifting_toward_an_edge_warns_in_that_ear_then_falls():
    g = make_game()
    g.speed = 10
    g._place_bridge(game.velocity(10), 5)
    run(g, 1.5)
    assert g.on_bridge is not None
    run(g, 3.0, turn=1)  # drift right
    edges = [pan for name, pan in g.sounds.pans if name == "bridge_edge"]
    assert edges and all(pan > 0 for pan in edges)
    assert g.over
    assert "bridge" in g.game_over_reason


def test_gap_is_too_wide_to_walk_around():
    g = make_game()
    g.speed = 10
    g._place_bridge(game.velocity(10), 40)
    g.x += config.BRIDGE_HALF_WIDTH + 10
    run(g, 10.0)
    assert g.over and "bridge" in g.game_over_reason


def test_bridge_changes_are_never_spoken():
    g = make_game()
    g.speed = 10
    g._place_bridge(game.velocity(10), 30)
    said = len(g.speech.history)
    run(g, 30 / game.velocity(10) + config.BRIDGE_WALK_SECONDS + 3.0)
    assert g.bridges_crossed == 1
    assert len(g.speech.history) == said


def test_autopilot_crosses_bridges_and_climbs_stairs():
    for speed in (5, 15, 30):
        g = make_game(seed=speed)
        g.speed = speed
        g.toggle_autopilot()
        g._place_bridge(game.velocity(speed), 120)
        g.x += 4.0  # start off the bridge's line
        run(g, 120 / game.velocity(speed) + config.BRIDGE_WALK_SECONDS + 4.0)
        assert g.bridges_crossed == 1 and not g.over, speed

        g._place_stairs(game.velocity(speed), 120)
        g.x += 3.0
        run(g, 60.0)
        assert g.stairs_climbed == 1 and not g.over, speed


# ------------------------------------------------------------------
# Zones and ground textures
# ------------------------------------------------------------------


def test_zones_change_every_twenty_to_sixty_seconds_of_moving():
    g = make_game(seed=4)
    start = g.zone
    run(g, 120.0)  # standing still: the zone never changes
    assert g.zone == start

    g.speed = 5
    zones, changes, last = [start], [], 0.0
    for i in range(round(1200 / DT)):
        g.update(DT)
        if g.zone != zones[-1]:
            changes.append(i * DT - last)
            last = i * DT
            zones.append(g.zone)
    assert all(a != b for a, b in zip(zones, zones[1:], strict=False))
    assert set(zones) == set(OUTDOOR)  # every outdoor zone turns up
    low, high = config.GROUND_CHANGE_SECONDS
    assert all(low - 0.1 <= gap <= high + 0.1 for gap in changes[1:])


def test_the_tyres_follow_the_zones_main_ground():
    g = make_game(seed=4)
    for zone in OUTDOOR:
        g.zone = zone
        assert game.tire_texture(zone) in config.GROUND_TEXTURES
    assert game.tire_texture("forest") == "grass"
    assert game.tire_texture("city") == "concrete"
    assert game.tire_texture("snowy weather") == "default"


def test_a_zone_change_does_not_change_the_game():
    a, b = make_game(seed=5), make_game(seed=5)
    start = a.zone
    b.next_ground_change = 0.5  # b's zone changes early, a's doesn't
    for g in (a, b):
        g.speed = 8
        run(g, 3.0)
    assert a.zone == start and b.zone != start
    assert a.speech.history == b.speech.history
    assert a.rng.random() == b.rng.random()


def test_indoor_zones_can_be_chosen():
    g = Game(FakeSounds(), Speech(enabled=False), seed=2, zones=INDOOR)
    assert g.zone in INDOOR
    g.speed = 10
    run(g, 200.0)
    assert g.zone in INDOOR


def test_every_checkbox_on_runs_through_every_zone():
    every = dict.fromkeys(game.ZONE_SETTINGS, True)
    assert set(game.chosen_zones(every)) == set(AMBIENCES)
    outdoor_only = {"Outdoor zones": True, "Indoor zones": False}
    assert game.chosen_zones(outdoor_only) == OUTDOOR


def test_footsteps_follow_the_zone_on_the_ground():
    g = make_game()
    g.change_speed(+1)
    run(g, 2.0)
    assert set(g.sounds.step_zones) == {g.zone}


def test_footsteps_and_landings_use_the_ground():
    g = make_game()
    g.ground = "grass"
    g.change_speed(+1)
    run(g, 2.0)
    assert set(g.sounds.steps) == {"grass"}
    g.jump()
    run(g, 2.2)
    assert "land_grass" in g.sounds.played


def test_platforms_stairs_and_bridges_are_wooden():
    g = make_game()
    g.ground = "metal"
    g.speed = 10
    g._place_platform(game.velocity(10), 15)
    g.jump()
    run(g, 2.2)
    g.sounds.steps.clear()
    g.sounds.step_zones.clear()
    run(g, 2.0)
    assert g.on_platform is not None and set(g.sounds.steps) == {"wood"}
    assert set(g.sounds.step_zones) == {None}  # wood, not the zone's ground

    g = make_game()
    g.ground = "tile"
    g.speed = 10
    g._place_bridge(game.velocity(10), 5)
    run(g, 1.5)
    g.sounds.steps.clear()
    run(g, 2.0)
    assert g.on_bridge is not None and set(g.sounds.steps) == {"wood"}


# ------------------------------------------------------------------
# Cars
# ------------------------------------------------------------------


def ride_car(g, seconds=80.0):
    """
    Press V, then run until the ride is over (or seconds run out).
    """

    g.press_vehicle()
    for _ in range(round(seconds / DT)):
        g.update(DT)
        if g.car is None:
            return True
    return False


def test_start_with_one_car():
    g = make_game()
    assert g.vehicles == config.START_VEHICLES == 1


def test_car_only_comes_when_standing_still():
    g = make_game()
    g.speed = 5
    g.press_vehicle()
    assert g.car is None and g.vehicles == 1
    assert "Stop first" in g.speech.history[-1]
    g.speed = 0
    g.press_vehicle()
    assert g.car is not None and g.vehicles == 0


def test_car_ride_from_start_to_finish():
    g = make_game(seed=7)
    g.press_vehicle()
    car = g.car
    start = (g.x, g.y)
    assert math.hypot(car["x"] - g.x, car["y"] - g.y) == pytest.approx(30.0)
    assert "car_chirp" in g.sounds.played

    def until(phase, limit=60.0):
        for _ in range(round(limit / DT)):
            g.update(DT)
            if g.car is None or g.car["phase"] == phase:
                return g.time
        raise AssertionError(f"never reached {phase}")

    until("boarding")
    assert math.hypot(g.x - start[0], g.y - start[1]) == pytest.approx(30.0, abs=0.6)
    started = until("warmup")
    order = [
        n for n in g.sounds.played if str(n).startswith("car_") and n != "car_cabin"
    ]
    assert order[:4] == ["car_chirp", "car_door_open", "car_door_close", "car_ignition"]

    pulled = until("accelerating")
    assert pulled - started == pytest.approx(config.CAR_WARMUP_SECONDS, abs=0.05)
    ride = until("riding")
    assert ride - pulled == pytest.approx(config.CAR_ACCEL_SECONDS, abs=0.05)
    assert g.car["speed"] == pytest.approx(2 * game.velocity(30))
    braking = until("braking")
    assert braking - ride == pytest.approx(config.CAR_RIDE_SECONDS, abs=0.05)

    collected = g.car["collected"]
    until("idling")
    assert g.car["speed"] == 0
    until("shutoff")
    assert "car_shutoff" in g.sounds.played
    until(None)
    assert g.car is None and g.parked is not None
    assert g.speed == 0

    # Exactly five pickups, one inside each 6 second slot, never a
    # rocket or a car.
    assert len(collected) == config.CAR_PICKUPS
    slot = config.CAR_RIDE_SECONDS / config.CAR_PICKUPS
    assert [int(t // slot) for _, t in collected] == list(range(config.CAR_PICKUPS))
    assert {kind for kind, _ in collected} <= {"energy", "life", "multiplier"}


def test_car_is_invincible_and_obstacles_rush_past():
    g = spawning_game(seed=3)
    g.lives = 1
    g.run_time = config.FULL_DIFFICULTY_SECONDS
    assert ride_car(g)
    assert not g.over and g.lives >= 1
    assert g.sounds.count("car_passby") > 3


def test_car_pickups_turn_spare_lives_into_energy():
    for seed in range(20):
        g = make_game(seed=seed)
        g.lives = config.MAX_LIVES
        g.energy = 20.0
        assert ride_car(g)
        assert g.lives == config.MAX_LIVES
        if any("Lives full" in t for t in g.speech.history):
            assert g.energy > 20.0
            return
    raise AssertionError("no seed gave an extra life")


def test_tires_follow_the_ground():
    g = make_game()
    g.ground = "grass"
    g.press_vehicle()
    for _ in range(round(25 / DT)):
        g.update(DT)
        if g.car["phase"] == "riding":
            break
    assert "tire_grass" in g.sounds.played
    g.ground = "metal"
    g.update(DT)
    assert "tire_metal" in g.sounds.played


def test_parked_car_fades_away_as_you_run_off():
    g = make_game()
    assert ride_car(g)
    run(g, 5.0)
    assert "car_cooling_0" in g.sounds.played
    assert g.parked is not None  # standing still, it stays
    g.speed = 10
    run(g, 30.0)
    assert g.parked is None
    stages = [n for n in g.sounds.played if str(n).startswith("car_cooling_")]
    assert stages == sorted(stages) and len(stages) > 3


def test_collect_a_car_power_up():
    g = make_game()
    g.speed = 10
    g._place("vehicle", 15, 0)
    run(g, 3.0)
    assert g.vehicles == 2
    assert "vehicle_collect" in g.sounds.played


def test_car_stays_still_in_rocket_and_jump_keys():
    g = make_game()
    g.press_vehicle()
    run(g, 1.0)
    g.jump()
    g.press_rocket()
    assert not g.airborne and not g.rocketing
    assert "Not while you're in the car" in g.speech.history[-1]


# ------------------------------------------------------------------
# Locked controls and the level timer
# ------------------------------------------------------------------


def test_rocket_locks_speed_and_steering():
    g = make_game()
    launch(g)
    heading = g.heading
    g.change_speed(-1)
    run(g, 2.0, turn=1)
    assert g.speed == 30 and g.heading == heading
    assert g.controls_locked
    g.locked_key()
    assert "locked while you're in the rocket" in g.speech.history[-1]
    run(g, config.ROCKET_DURATION)
    assert not g.controls_locked
    g.change_speed(-1)
    assert g.speed == 29


def test_car_locks_speed_and_steering():
    g = make_game()
    g.press_vehicle()
    assert g.controls_locked
    for _ in range(round(40 / DT)):
        g.change_speed(+1)
        g.update(DT, turn=-1)
        if g.car is None:
            break
    assert g.speed == 0
    # Only autopilot steered the car; holding A did nothing on its own.
    g.locked_key()
    assert "locked while you're in the car" in g.speech.history[-1]


def test_level_timer_pauses_for_rockets_and_cars():
    g = make_game()
    g.speed = 10
    run(g, 10.0)
    before = g.run_time
    launch(g)
    while g.rocketing:
        g.update(DT)
    assert g.run_time == pytest.approx(before, abs=0.05)
    g.speed = 10
    run(g, 5.0)
    assert g.run_time == pytest.approx(before + 5.0, abs=0.1)

    while g.speed:
        g.speed -= 1
    before = g.run_time
    assert ride_car(g)
    assert g.run_time == pytest.approx(before, abs=0.01)
    g.speed = 5
    run(g, 2.0)
    assert g.run_time == pytest.approx(before + 2.0, abs=0.05)


def test_long_rocket_flight_does_not_skip_a_level():
    g = make_game()
    g.speed = 30
    g.run_time = config.LEVEL_SECONDS - 5.0
    run(g, 1.0)
    level = g.level
    launch(g)
    for _ in range(5):
        g.jump()  # boost to the full two minutes
    run(g, config.ROCKET_MAX_FLIGHT_SECONDS + 1.0)
    assert not g.rocketing and g.level == level


def test_car_and_rocket_backgrounds_are_true_stereo():
    import numpy as np

    from accessible_running_game import synth

    def correlation(wave):
        assert wave.ndim == 2 and wave.shape[1] == 2
        return np.corrcoef(wave[:, 0], wave[:, 1])[0, 1]

    # The engine sits in the middle, with just a little width.
    for recipe in (synth.car_idle, synth.car_cruise, synth.car_accelerate):
        assert 0.95 < correlation(recipe()) < 0.9999
    # The cabin's room tone and the tires are wide.
    assert correlation(synth.car_cabin()) < 0.3
    for texture in config.GROUND_TEXTURES:
        assert correlation(synth.tire_loop(texture)) < 0.6
    # So is the rocket's roar.
    for recipe in (synth.rocket_engine, synth.rocket_descent, synth.rocket_launch):
        assert correlation(recipe()) < 0.97


def test_running_footsteps_start_at_speed_twenty_one_and_pings_fade_behind():
    from soundstage_games import App, Listener

    from accessible_running_game import sounds

    app = App("Sound Bank Test", headless=True, sample_rate=config.SAMPLE_RATE)
    bank = sounds.SoundBank(app.sounds)
    app.start()
    try:
        assert config.RUN_SPEED == 21
        app.mixer.history.clear()
        bank.play_footstep(20, "grass")
        bank.play_footstep(21, "grass")
        bank.play_footstep(13)
        bank.play_landing("wood")
        assert app.mixer.history == [
            "footstep.walk.grass",
            "footstep.run.grass",
            "footstep.walk.gravel",
            "footstep.land.wood",
        ]
        # Feet alternate, left first.
        assert bank.footsteps.steps_taken == 3

        # Facing north from the middle: ahead is clear, straight behind
        # is all muffled, and behind your shoulder is a mix of both.
        def mix(x, y):
            ping = bank.play_object_at("obstacle", Listener(), x, y, 40)
            bright = sum(ping.bright.levels)
            muffled = sum(ping.muffled.levels)
            return muffled / (bright + muffled)

        assert mix(0, 10) == pytest.approx(0)
        assert mix(10, 0) == pytest.approx(0)
        assert 0.5 < mix(10, -10) < 0.9
        assert mix(0, -10) == pytest.approx(1)
        assert bank.play_object_at("no_such_sound", Listener(), 0, 0, 40) is None
    finally:
        app.shutdown()


# ------------------------------------------------------------------
# Mixing it up: ground obstacles between the big ones
# ------------------------------------------------------------------


def test_ground_obstacles_always_come_between_big_obstacles():
    for speed in (5, 30):
        g = spawning_game(seed=speed)
        g.lives = 999
        g.speed = speed
        g.toggle_autopilot()
        g.run_time = g.hurdles_at["bridge"] + 3600  # everything on, full difficulty
        g.level = 99
        log = []
        for _ in range(60 * 60 * 6):
            g.update(DT)
            for t in g.things:
                if t.extra.get("logged"):
                    continue
                t.extra["logged"] = True
                if t.kind == "obstacle":
                    log.append("o")
                elif t.kind in ("wall", "platform", "bridge") or (
                    t.kind == "stair" and t.extra["step"] == 0
                ):
                    log.append("S")
        specials = log.count("S")
        assert specials >= 4, speed
        assert "fell off" not in " ".join(g.speech.history), speed
        runs = "".join(log).split("S")[1:-1]
        assert all(len(run) >= config.SPECIAL_MIN_OBSTACLES for run in runs), (
            speed,
            runs,
        )
        # Most of what you meet is still on the ground.
        assert log.count("o") > 3 * specials, speed


# ------------------------------------------------------------------
# Hurdles on platforms and bridges
# ------------------------------------------------------------------


def test_no_hurdles_before_their_time():
    g = make_game()
    for kind in game.HURDLE_HOSTS:
        g.run_time = g.hurdles_at[kind] - 1
        assert not any(g._roll_hurdle(kind, 1.0) for _ in range(200))
        g.run_time = g.hurdles_at[kind]
        assert any(g._roll_hurdle(kind, 1.0) for _ in range(200))


def test_jumping_a_hurdle_on_a_platform_lands_back_on_it():
    for speed in (1, 10, 30):
        g = make_game()
        g.speed = speed
        g._place_platform(game.velocity(speed), 150, hurdle=True)
        assert any(t.kind == "hurdle" for t in g.things)
        assert run_until(g, "jump_cue", 120.0)
        g.jump()
        run(g, 2.5)
        assert g.on_platform is not None, speed
        g.sounds.played.clear()
        assert run_until(g, "jump_cue", 60.0), speed  # the hurdle's beep
        assert g.on_platform is not None, speed
        g.jump()
        run(g, 2.5)
        assert g.on_platform is not None, speed  # landed back on top
        assert g.hurdles_jumped == 1
        assert run_until(g, "platform_drop", 60.0), speed
        assert not g.over and "obstacle_hit" not in g.sounds.played, speed


def test_running_into_a_hurdle_costs_a_life_but_not_the_platform():
    g = make_game()
    g.lives = 2
    g.speed = 10
    g._place_platform(game.velocity(10), 150, hurdle=True)
    assert run_until(g, "jump_cue", 60.0)
    g.jump()
    run(g, 2.5)
    assert g.on_platform is not None
    run(g, 6.0)
    assert g.lives == 1
    assert "hurdle" in g.speech.history[-1]
    assert not any(t.kind == "hurdle" for t in g.things)
    assert any(t.kind == "platform" for t in g.things)


def test_hurdle_cannot_be_stepped_around_on_a_platform():
    g = make_game()
    g.speed = 10
    platform = g._structure("platform", 0, config.PLATFORM_HALF_WIDTH, length=999)
    hurdle = g._place_hurdle(platform, 30)
    assert hurdle.extra["half"] > platform.extra["half"]


def test_jumping_a_hurdle_on_a_bridge():
    for speed in (1, 10, 30):
        g = make_game()
        g.speed = speed
        g._place_bridge(game.velocity(speed), 30, hurdle=True)
        assert run_until(g, "jump_cue", 60.0), speed
        assert g.on_bridge is not None, speed  # the beep comes on the bridge
        g.jump()
        run(g, 30.0)
        assert not g.over, speed
        assert g.hurdles_jumped == 1 and g.bridges_crossed == 1, speed


def test_hurdle_intro_is_spoken_once_per_kind():
    g = make_game()
    g.speed = 10
    for _ in range(2):
        g._place_platform(game.velocity(10), 150, hurdle=True)
        g._place_bridge(game.velocity(10), 600, hurdle=True)
    intros = [t for t in g.speech.history if t.startswith("New: hurdles")]
    assert len(intros) == 2


def test_autopilot_jumps_hurdles():
    for speed in (5, 15, 30):
        g = make_game(seed=speed)
        g.speed = speed
        g.toggle_autopilot()
        g._place_platform(game.velocity(speed), 120, hurdle=True)
        run(g, 60.0)
        assert g.hurdles_jumped == 1 and g.platforms_climbed == 1, speed
        g._place_bridge(game.velocity(speed), 120, hurdle=True)
        run(g, 60.0)
        assert g.hurdles_jumped == 2 and g.bridges_crossed == 1, speed
        assert not g.over, speed
