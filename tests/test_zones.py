"""
Zones in the running game: Soundstage ambiences, the Zones setting and
footsteps that follow each zone's ground, driven headlessly.
"""

import pytest
from soundstage_games import AMBIENCES, INDOOR, OUTDOOR, App
from soundstage_games.footsteps import room_step_name

from accessible_running_game import app as shell
from accessible_running_game import config, game, speech


def make_runner(monkeypatch, tmp_path, choice=None):
    monkeypatch.setattr(speech, "SETTINGS_PATH", tmp_path / "speech.json")
    voice = speech.Speech(enabled=False)
    app = App(
        shell.TITLE,
        headless=True,
        speaker=voice,
        sample_rate=config.SAMPLE_RATE,
        channels=config.MIXER_CHANNELS,
        settings=shell.game_settings(),
    )
    if choice is not None:
        app.settings.get("Zones").set_value(choice)
    runner = shell.Runner(app, voice, shell.SoundBank(app.sounds))
    app.start()
    app.push(shell.main_menu(runner))
    return runner


@pytest.fixture
def runner(monkeypatch, tmp_path):
    runner = make_runner(monkeypatch, tmp_path)
    yield runner
    runner.app.shutdown()


def start(runner):
    runner.app.press("enter")
    area = runner.app.top
    runner.app.step(1 / 60)
    return area


# ---------- the setting ----------


def test_the_zones_setting_defaults_to_outdoors():
    setting = shell.game_settings()[0]
    assert setting.name == "Zones"
    assert setting.value == "outdoors"
    assert setting.options == ["outdoors", "indoors", "both"]


def test_outdoors_runs_through_outdoor_zones(runner):
    area = start(runner)
    assert area.game.zones == OUTDOOR
    assert area.game.zone in OUTDOOR


@pytest.mark.parametrize(
    ("choice", "zones"), [("indoors", INDOOR), ("both", OUTDOOR + INDOOR)]
)
def test_the_setting_picks_the_zones(monkeypatch, tmp_path, choice, zones):
    runner = make_runner(monkeypatch, tmp_path, choice)
    try:
        area = start(runner)
        assert area.game.zones == zones
    finally:
        runner.app.shutdown()


def test_without_the_setting_it_is_outdoors(runner):
    runner.app.settings = type(runner.app.settings)([], None)
    area = start(runner)
    assert area.zone_choice() == "outdoors"


# ---------- the ambience ----------


def test_starting_a_run_plays_and_announces_the_zone(runner):
    area = start(runner)
    zone = AMBIENCES[area.game.zone]
    assert area.zone == zone.name
    assert area.ambience.bed.is_playing
    assert zone.title in runner.app.speaker.history


def test_the_ambience_plays_quieter_than_the_pings(runner):
    area = start(runner)
    assert area.ambience.volume == config.AMBIENCE_VOLUME < 1


def test_a_new_zone_is_heard_and_announced(runner):
    area = start(runner)
    old = area.game.zone
    new = next(zone for zone in OUTDOOR if zone != old)
    area.game.zone = new
    runner.app.step(1 / 60)
    assert area.zone == new
    assert runner.app.speaker.history[-1] == AMBIENCES[new].title


def test_leaving_stops_the_ambience(runner):
    area = start(runner)
    bed = area.ambience.bed
    area.leave()
    assert not bed.is_playing


def test_pausing_pauses_the_ambience(runner):
    area = start(runner)
    runner.app.press("escape")
    assert area.ambience.bed.paused


# ---------- footsteps ----------


def test_footsteps_follow_a_zones_ground(runner):
    bank = runner.sounds
    bank.play_footstep(5, "default", "snowy weather")
    assert bank.footsteps.following
    assert bank.footsteps.zone is AMBIENCES["snowy weather"]
    assert bank.footsteps.surface in ("snow", "ice")


def test_following_the_same_zone_keeps_a_patch_going(runner):
    bank = runner.sounds
    bank.play_footstep(5, "default", "snowy weather")
    bank.footsteps._patch, bank.footsteps._patch_left = "ice", 3
    bank.play_footstep(5, "default", "snowy weather")
    assert bank.footsteps.surface == "ice"


def test_raised_ground_is_plain_wood(runner):
    bank = runner.sounds
    bank.play_footstep(5, "default", "forest")
    bank.play_footstep(5, config.RAISED_TEXTURE, None)
    assert not bank.footsteps.following
    assert runner.app.mixer.last == "footstep.walk.wood"


def test_indoor_zones_echo_your_steps(runner):
    area = start(runner)
    area.set_zone("mansion")
    runner.sounds.play_footstep(5, "default", "mansion")
    surface = runner.sounds.footsteps.surface
    assert runner.app.mixer.last == room_step_name("mansion", "walk", surface)


def test_landings_follow_the_zone_too(runner):
    runner.sounds.play_landing("default", "forest")
    assert runner.sounds.footsteps.zone is AMBIENCES["forest"]


def test_every_outdoor_zone_has_tyres():
    for zone in OUTDOOR + INDOOR:
        assert game.tire_texture(zone) in config.GROUND_TEXTURES


def test_how_to_play_still_mentions_mono_assist():
    assert "mono assist" in shell.HOW_TO_PLAY
