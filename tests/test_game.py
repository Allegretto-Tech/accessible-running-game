import os

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest

from accessible_running_game import config, game
from accessible_running_game.game import Game, Thing
from accessible_running_game.speech import Speech

DT = 1 / 60


class FakeSounds:
    def __init__(self):
        self.played = []

    def play(self, name, pan=0.0, volume=1.0):
        self.played.append(name)
        return None

    def play_footstep(self, level):
        self.played.append("footstep")

    def play_speed_change(self, level, up):
        self.played.append(f"speed_{level}")

    def play_object(self, kind, pan, volume, behind):
        self.played.append(("ping", kind, round(pan, 2), behind))

    def stop_channel(self, channel):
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
    assert "jump_takeoff" in g.sounds.played and "jump_land" in g.sounds.played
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
    s._current = ("busy", None)
    s._current_deadline = float("inf")
    s.say("Energy 50", key="energy")
    s.say("Energy 49", key="energy")
    s.say("Hurt", key="life", priority=3)
    assert [m.text for m in s._queue] == ["Energy 49", "Hurt"]
    s._current = None
    s.pump()
    s.pump()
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
    import pygame

    from accessible_running_game import sounds

    sounds.init_mixer()
    pygame.init()
    try:
        bank = sounds.SoundBank()
        if bank.enabled:
            assert len(bank._sounds) > 80
            bank.play_object("obstacle", -0.5, 0.5, False)
            bank.play_footstep(20)
    finally:
        pygame.quit()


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
        g.speech.pump()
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
    assert kinds == {"energy", "life", "rocket", "multiplier"}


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
