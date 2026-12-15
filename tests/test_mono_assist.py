"""
Soundstage's mono assist and footsteps volume in the running game,
driven headlessly. The player stands still at speed 0, so nothing
spawns on its own, and each test puts things where it wants them.
"""

import pytest
from soundstage_games import App, SettingsDialog
from soundstage_games.mono_sounds import SONAR, chime_name

from accessible_running_game import app as shell
from accessible_running_game import config, game, speech
from accessible_running_game.game import CALLOUTS, Thing

FRAME = 1 / 60


@pytest.fixture
def runner(monkeypatch, tmp_path):
    monkeypatch.setattr(speech, "SETTINGS_PATH", tmp_path / "speech.json")
    voice = speech.Speech(enabled=False)
    app = App(
        shell.TITLE,
        headless=True,
        speaker=voice,
        sample_rate=config.SAMPLE_RATE,
        channels=config.MIXER_CHANNELS,
        mono_assist="even",
    )
    runner = shell.Runner(app, voice, shell.SoundBank(app.sounds))
    app.start()
    app.push(shell.main_menu(runner))
    yield runner
    app.shutdown()


@pytest.fixture
def area(runner):
    app = runner.app
    app.press("enter")
    area = app.top
    assert isinstance(area, game.RunningArea)
    area.game.things.clear()
    return area


def run(app, seconds):
    for _ in range(round(seconds / FRAME)):
        app.step(FRAME)


def put(area, kind, ahead, side=0.0, **extra):
    thing = Thing(kind, area.game.x + side, area.game.y + ahead, born=area.game.time)
    thing.extra.update(extra)
    area.game.things.append(thing)
    return thing


def source_for(area, thing):
    return area.named[id(thing)][1]


# ---------- names and priorities ----------


@pytest.mark.parametrize(
    ("kind", "name", "priority"),
    [
        ("obstacle", "obstacle", 5),
        ("wall", "wall", 5),
        ("hurdle", "hurdle", 5),
        ("gap", "gap", 4),
        ("platform", "platform", 3),
        ("stair", "stairs", 3),
        ("bridge", "bridge", 3),
        ("life", "life", 2),
        ("energy", "energy", 1),
        ("rocket", "rocket", 1),
        ("multiplier", "multiplier", 1),
        ("vehicle", "car", 1),
    ],
)
def test_each_kind_has_its_name_and_priority(kind, name, priority):
    assert CALLOUTS[kind] == (name, priority)


def test_every_power_up_is_called_out():
    for kind in game.POWERUP_KINDS:
        assert kind in CALLOUTS


# ---------- tracking ----------


def test_the_listener_follows_the_player(runner, area):
    area.game.x, area.game.y, area.game.heading = 5.0, 7.0, 90.0
    area.update_mono()
    assert (area.listener.x, area.listener.y, area.listener.facing) == (5, 7, 90)


def test_a_thing_is_tracked_with_its_name_and_priority(runner, area):
    rock = put(area, "obstacle", 2)
    runner.app.step(FRAME)
    source = source_for(area, rock)
    assert (source.name, source.priority) == ("obstacle", 5)


def test_a_vehicle_is_called_a_car(runner, area):
    # Power-ups are collected within 2.5 squares, so this sits just past.
    car = put(area, "vehicle", 2.8)
    runner.app.step(FRAME)
    assert source_for(area, car).name == "car"


def test_a_thing_that_goes_is_removed(runner, area):
    rock = put(area, "obstacle", 2)
    runner.app.step(FRAME)
    source = source_for(area, rock)
    area.game.things.remove(rock)
    runner.app.step(FRAME)
    assert source.removed
    assert id(rock) not in area.named


def test_a_thing_is_heard_from_its_nearest_point(runner, area):
    rock = put(area, "obstacle", 2, side=1)
    runner.app.step(FRAME)
    source = source_for(area, rock)
    assert (source.x, source.y) == area.game.nearest_point(rock)


def test_car_pickups_are_not_called_out(runner, area):
    put(area, "energy", 2, car=True)
    runner.app.step(FRAME)
    assert area.named == {}


def test_cleared_things_are_not_called_out(runner, area):
    rock = put(area, "obstacle", 2)
    rock.cleared = True
    runner.app.step(FRAME)
    assert area.named == {}


def test_only_the_first_stair_is_called_out(runner, area):
    ahead = {"f": (0.0, 1.0), "r": (1.0, 0.0)}
    first = Thing("stair", 0, 5, born=0, extra={"step": 0, **ahead})
    second = Thing("stair", 0, 9, born=0, extra={"step": 1, **ahead})
    assert area.calls_out(first)
    assert not area.calls_out(second)


def test_the_swarm_under_a_platform_is_not_called_out(runner, area):
    assert "field" not in CALLOUTS


def test_nothing_is_called_out_in_a_rocket(runner, area):
    put(area, "obstacle", 2)
    area.game.rocketing = True
    runner.app.step(FRAME)
    assert area.named == {}


def test_nothing_is_called_out_once_the_game_is_over(runner, area):
    rock = put(area, "obstacle", 2)
    runner.app.step(FRAME)
    source = source_for(area, rock)
    area.game.over = True
    area.update_mono()
    assert source.removed


# ---------- what the player hears ----------


def test_an_obstacle_ahead_is_called_out(runner, area):
    put(area, "obstacle", 2)
    run(runner.app, 0.1)
    assert "obstacle front" in runner.app.speaker.history


def test_an_obstacle_ahead_chimes_and_pings(runner, area):
    put(area, "obstacle", 2)
    run(runner.app, 0.5)
    assert chime_name(5) in runner.app.mixer.history
    assert SONAR in runner.app.mixer.history


def test_the_obstacle_comes_before_a_power_up(runner, area):
    put(area, "energy", 2, side=-2)
    put(area, "obstacle", 1.2, side=1.2)
    run(runner.app, 0.1)
    assert "obstacle front right energy front left" in runner.app.speaker.history


def test_f2_says_what_is_around(runner, area):
    put(area, "life", 0, side=2.8)
    run(runner.app, 0.1)
    runner.app.press("f2")
    assert runner.app.speaker.last == "life right Running"


def test_nothing_is_said_with_mono_assist_off(runner, area):
    runner.app.soundstage_settings.get("Mono assist").set_value("off")
    put(area, "obstacle", 2)
    run(runner.app, 0.5)
    assert "obstacle front" not in runner.app.speaker.history
    assert SONAR not in runner.app.mixer.history


# ---------- settings and footsteps ----------


def test_the_main_menu_has_settings(runner):
    app = runner.app
    for _ in range(4):
        app.press("down")
    assert app.top.focused.name == "Settings"
    app.press("enter")
    assert isinstance(app.top, SettingsDialog)


def test_the_settings_have_footsteps_volume_and_mono_assist(runner):
    names = [setting.name for setting in runner.app.soundstage_settings]
    assert "Footsteps volume" in names
    assert "Mono assist" in names
    assert "Mono assist warning" in names


def test_footsteps_play_on_the_footsteps_bus(runner):
    runner.sounds.play_footstep(5)
    name = runner.app.mixer.last
    assert name.startswith("footstep.")
    assert runner.app.sounds.entry(name).bus == "footsteps"


def test_turning_footsteps_down_turns_the_bus_down(runner):
    runner.app.soundstage_settings.get("Footsteps volume").set_value(30)
    assert runner.app.mixer.bus_volume("footsteps") == pytest.approx(0.3)


def test_how_to_play_mentions_mono_assist():
    assert "mono assist" in shell.HOW_TO_PLAY
    assert "F2" in shell.HOW_TO_PLAY
