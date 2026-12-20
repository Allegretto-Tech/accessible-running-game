"""
Balance tests: whole games played for a long time, with spawning on.

test_game.py checks that each feature works on its own. These check
that the features still make a fair game when they're all running
together for a long stretch, which is where problems like lives piling
up hide.

The long autopilot games are played once per test session and shared
between tests (see the long_games fixture), so the file stays quick.
"""

import os

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest
from soundstage_games.speech import RecordingSpeaker
from test_game import FakeSounds

from accessible_running_game import config
from accessible_running_game.game import Game

DT = 1 / 60

# The most lives a strong player should be sitting on. Past this, losing
# a life stops mattering and the game loses its tension.
MAX_REASONABLE_LIVES = 10

LONG_GAME_MINUTES = 40
LONG_GAME_SEEDS = (0, 1, 2)
LONG_GAME_SPEEDS = (15, 30)


def new_game(seed):
    return Game(FakeSounds(), RecordingSpeaker(), seed=seed)


def hold_speed(g, target):
    """
    Press W like a player who wants to stay at target speed, climbing
    back up whenever tiredness lets them.
    """

    while g.speed < min(target, g.cap):
        g.change_speed(+1)


def play(g, seconds, target_speed, step=None):
    """
    Run the game for seconds of game time at target_speed. step, if
    given, is called every frame with the game (for recording stats).
    Stops early on game over.
    """

    for _ in range(round(seconds / DT)):
        hold_speed(g, target_speed)
        g.update(DT)
        if step is not None:
            step(g)
        if g.over:
            break


# ------------------------------------------------------------------
# Speed 0 is a pause
# ------------------------------------------------------------------


def test_standing_still_is_a_pause():
    g = new_game(seed=1)
    play(g, 15 * 60, target_speed=0)

    assert g.level == 1
    assert g.run_time == 0
    assert not g.walls_on and not g.platforms_on
    assert g.energy == config.START_ENERGY
    assert g.things == []
    assert g.speech.history[-1].startswith("Get ready")  # no level news

    # Once you set off, levels count from where you started moving.
    g.autopilot = True
    g.lives = 99
    play(g, config.LEVEL_SECONDS + 1, target_speed=20)
    assert g.level == 2


def test_pausing_mid_game_freezes_difficulty():
    g = new_game(seed=2)
    g.autopilot = True
    g.lives = 99  # this test is about the clock, not survival
    play(g, 5 * 60, target_speed=20)
    assert not g.over
    level, ramp, run_time = g.level, g._time_ramp(), g.run_time

    while g.speed > 0:
        g.change_speed(-1)
    play(g, 10 * 60, target_speed=0)

    assert g.level == level
    assert g._time_ramp() == ramp
    assert g.run_time == run_time
    assert not g.walls_on


# ------------------------------------------------------------------
# The game punishes a player who ignores it
# ------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(5))
def test_ignoring_obstacles_ends_the_game_quickly(seed):
    g = new_game(seed)
    play(g, 60.0, target_speed=15)
    assert g.over, "running straight without listening should not survive a minute"
    assert "obstacle" in g.game_over_reason


# ------------------------------------------------------------------
# Long games
# ------------------------------------------------------------------


@pytest.fixture(scope="module")
def long_games():
    """
    Autopilot games of LONG_GAME_MINUTES at each speed and seed, with
    the stats the tests below need. Played once and shared.
    """

    results = []
    for speed in LONG_GAME_SPEEDS:
        for seed in LONG_GAME_SEEDS:
            g = new_game(seed)
            g.autopilot = True
            stats = {"max_lives": g.lives, "max_things": 0}

            def record(game, stats=stats):
                stats["max_lives"] = max(stats["max_lives"], game.lives)
                stats["max_things"] = max(stats["max_things"], len(game.things))

            play(g, LONG_GAME_MINUTES * 60, speed, step=record)
            stats.update(speed=speed, seed=seed, game=g)
            results.append(stats)
    return results


def _label(stats):
    return f"speed {stats['speed']}, seed {stats['seed']}"


def test_autopilot_reaches_walls_and_platforms(long_games):
    for stats in long_games:
        g = stats["game"]
        assert g.walls_met > 0 and g.platforms_met > 0, _label(stats)
        assert g.walls_jumped > 0, _label(stats)
        assert g.platforms_climbed > 0, _label(stats)
        # Platform hurdles start 10 minutes after platforms, which is
        # well inside a long game.
        assert g.hurdles_met["platform"] > 0, _label(stats)
        assert g.hurdles_jumped > 0, _label(stats)


def test_autopilot_handles_stairs_and_bridges(long_games):
    for stats in long_games:
        g = stats["game"]
        assert g.stairs_met > 0 and g.bridges_met > 0, _label(stats)
        # Every one met is climbed or crossed, bar one still underway.
        assert g.stairs_climbed >= g.stairs_met - 1, _label(stats)
        assert g.bridges_crossed >= g.bridges_met - 1, _label(stats)
        falls = [t for t in g.speech.history if "fell off the bridge" in t]
        assert not falls, _label(stats)


def test_world_stays_small_in_long_games(long_games):
    for stats in long_games:
        assert stats["max_things"] < 40, _label(stats)


def test_lives_stay_scarce(long_games):
    worst = max(long_games, key=lambda s: s["max_lives"])
    assert worst["max_lives"] <= MAX_REASONABLE_LIVES, (
        f"{_label(worst)} reached {worst['max_lives']} lives"
    )
