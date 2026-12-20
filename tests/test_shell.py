"""
The menus and game screen, driven headlessly through Soundstage Games.

A headless App has no window, sound card, or voice. It speaks through
Soundstage's silent RecordingSpeaker, whose history holds what the menus
and game said.
"""

import pytest
from soundstage_games import App, ContentNote, License, Menu
from soundstage_games.speech import RecordingSpeaker

from accessible_running_game import app as shell
from accessible_running_game import config, game


@pytest.fixture
def runner(monkeypatch, tmp_path):
    voice = RecordingSpeaker()
    app = App(
        shell.TITLE,
        headless=True,
        speaker=voice,
        sample_rate=config.SAMPLE_RATE,
        channels=config.MIXER_CHANNELS,
        license=License.MIT,
        content_notes=ContentNote.SUDDEN_LOUD_SOUNDS,
    )
    runner = shell.Runner(app, shell.SoundBank(app.sounds))
    app.start()
    app.push(shell.main_menu(runner))
    yield runner
    app.shutdown()


def said(runner):
    return runner.app.speaker.history[-1]


def test_main_menu_opens_with_its_intro(runner):
    assert said(runner) == (
        "Welcome to Accessible Running Game. Use up and down arrows, then Enter. "
        "Main menu. Start running. Menu item. One of six"
    )


def test_start_running_and_play(runner):
    app = runner.app
    app.press("enter")
    area = app.top
    assert isinstance(area, game.RunningArea)
    app.hold("w")
    for _ in range(120):
        app.step(1 / 60)
    app.release("w")
    assert area.game.speed > 1  # holding W kept speeding up
    for _ in range(120):
        app.step(1 / 60)
    assert area.game.distance > 0


def test_escape_pauses_and_freezes_the_game(runner):
    app = runner.app
    app.press("enter")
    area = app.top
    app.press("w")
    app.press("escape")
    assert app.top.title == "Pause"
    frozen = area.game.time
    app.step(1.0)
    assert area.game.time == frozen
    app.press("enter")  # Resume
    assert app.top is area
    assert said(runner) == "Resumed"


def test_escape_twice_goes_back_to_the_main_menu(runner):
    app = runner.app
    app.press("enter")
    app.press("escape")
    app.press("escape")
    assert isinstance(app.top, Menu) and app.top.title == "Main"


def test_game_over_enter_goes_back(runner):
    app = runner.app
    app.press("enter")
    app.top.game.over = True
    app.press("enter")
    assert app.top.title == "Main"


def test_sound_tutorial_plays_sequences_over_time(runner):
    app = runner.app
    app.press("down")
    app.press("down")
    app.press("enter")
    assert app.top.title == "Learn game sounds"
    app.mixer.history.clear()
    app.press("enter")  # Walking footsteps: three steps, spaced out
    app.step(0.05)
    assert app.mixer.history.count("footstep.walk.gravel") == 1
    for _ in range(4):
        app.step(1.0)
    assert app.mixer.history.count("footstep.walk.gravel") == 3


def test_leaving_the_tutorial_cuts_off_a_sequence(runner):
    app = runner.app
    for _ in range(2):
        app.press("down")
    app.press("enter")
    app.press("enter")
    app.step(0.05)
    app.press("escape")
    app.mixer.history.clear()
    for _ in range(4):
        app.step(1.0)
    assert "footstep.walk.gravel" not in app.mixer.history


def test_the_main_menu_has_no_speech_options(runner):
    names = [item.name for item in runner.app.top.items]
    assert "Speech options" not in names
    assert names == [
        "Start running",
        "How to play",
        "Learn game sounds",
        "About",
        "Settings",
        "Exit",
    ]


def test_speech_settings_live_in_soundstages_settings(runner):
    app = runner.app
    app.press("end")
    app.press("up")
    app.press("enter")
    names = [group.name for group in app.top.children]
    assert "Speech" in names
    speech = app.top.children[names.index("Speech")]
    speech_names = [c.name for c in speech.children]
    for name in ("Speech rate", "Speech volume", "Pitch"):
        assert name in speech_names


def test_about_speaks_the_game_info(runner):
    app = runner.app
    for _ in range(3):
        app.press("down")
    assert app.top.focused.name == "About"
    app.press("enter")
    spoken = said(runner)
    assert spoken == app.about_text()
    assert "Game license: MIT License." in spoken
    assert "sudden loud sounds" in spoken


def test_the_runner_speaks_through_the_apps_speaker(runner):
    assert runner.speech is runner.app.speaker


def test_exit_quits_after_saying_goodbye(runner):
    app = runner.app
    app.running = True
    app.press("end")
    app.press("enter")
    assert app.running
    app.step(1.5)
    assert not app.running


def test_leaving_the_tutorial_stops_a_looping_sound(runner):
    app = runner.app
    for _ in range(2):
        app.press("down")
    app.press("enter")
    tutorial = app.top
    cruise = next(item for item in tutorial.items if item.name == "Top speed")
    cruise.on_activate(cruise)
    playing = [h for h in app.mixer._playing_handles() if h.bus != "ui"]
    assert playing
    app.press("escape")
    assert not any(h.is_playing for h in playing)
