"""
Zones in the running game: Soundstage ambiences, the zone checkboxes,
footsteps that follow each zone's ground, and changing ground with no
zones at all, driven headlessly.
"""

import pytest
from soundstage_games import AMBIENCES, INDOOR, OUTDOOR, SPECIAL, App
from soundstage_games.footstep_sounds import SURFACES
from soundstage_games.footsteps import step_name

from accessible_running_game import app as shell
from accessible_running_game import config, game, speech


def make_runner(monkeypatch, tmp_path, checked=None):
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
    if checked is not None:
        for name in game.ZONE_SETTINGS:
            app.settings.get(name).set_value(name in checked)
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


def test_there_is_a_checkbox_for_each_category():
    settings = shell.game_settings()
    assert [setting.name for setting in settings] == [
        "Outdoor zones",
        "Indoor zones",
        "Special zones",
    ]
    assert all(type(setting).__name__ == "BoolSetting" for setting in settings)
    assert all(setting.group == "Zones" for setting in settings)


def test_only_outdoor_zones_are_checked_at_first():
    values = {setting.name: setting.value for setting in shell.game_settings()}
    assert values == {
        "Outdoor zones": True,
        "Indoor zones": False,
        "Special zones": False,
    }


def test_outdoor_runs_through_outdoor_zones(runner):
    area = start(runner)
    assert area.game.zones == OUTDOOR
    assert area.game.zone in OUTDOOR


@pytest.mark.parametrize(
    ("checked", "zones"),
    [
        ({"Indoor zones"}, INDOOR),
        ({"Special zones"}, SPECIAL),
        ({"Outdoor zones", "Indoor zones"}, OUTDOOR + INDOOR),
        ({"Indoor zones", "Special zones"}, INDOOR + SPECIAL),
        (
            {"Outdoor zones", "Indoor zones", "Special zones"},
            OUTDOOR + INDOOR + SPECIAL,
        ),
    ],
)
def test_the_checkboxes_pick_the_zones(monkeypatch, tmp_path, checked, zones):
    runner = make_runner(monkeypatch, tmp_path, checked)
    try:
        area = start(runner)
        assert area.game.zones == zones
        assert area.game.zone in zones
    finally:
        runner.app.shutdown()


def test_without_the_settings_it_is_outdoors(runner):
    runner.app.settings = type(runner.app.settings)([], None)
    assert game.chosen_zones(runner.app.settings) == OUTDOOR


def test_zones_checked_later_are_made_when_a_run_starts(monkeypatch, tmp_path):
    runner = make_runner(monkeypatch, tmp_path, {"Outdoor zones"})
    try:
        assert not runner.app.sounds.has("ambience.spaceship")
        runner.app.settings.get("Special zones").set_value(True)
        start(runner)
        assert runner.app.sounds.has("ambience.spaceship")
    finally:
        runner.app.shutdown()


# ---------- no zones at all ----------


@pytest.fixture
def unzoned(monkeypatch, tmp_path):
    runner = make_runner(monkeypatch, tmp_path, set())
    yield runner
    runner.app.shutdown()


def test_with_no_zones_there_is_no_ambience(unzoned):
    area = start(unzoned)
    assert area.game.zones == ()
    assert area.game.zone is None
    assert area.zone is None
    assert area.ambience.bed is None


def test_with_no_zones_no_ambience_is_made(unzoned):
    names = [entry.name for entry in unzoned.app.sounds.entries()]
    assert not [name for name in names if name.startswith("ambience.")]


def test_with_no_zones_your_feet_are_on_a_footstep_surface(unzoned):
    area = start(unzoned)
    assert area.game.underfoot in game.FREE_GROUNDS
    assert area.game.footing_zone is None


def test_every_footstep_surface_can_turn_up():
    assert {shell_surface(g) for g in game.FREE_GROUNDS} == set(SURFACES)


def shell_surface(ground):
    from accessible_running_game.sounds import surface

    return surface(ground)


def test_with_no_zones_the_ground_cycles_through_surfaces():
    g = game.Game(FakeSounds(), FakeSpeech(), seed=3, zones=())
    seen = [g.underfoot]
    for _ in range(80):
        g.next_ground_change = 0.0
        g.speed = 5
        g._tick_ground(0.1)
        assert g.underfoot != seen[-1]
        seen.append(g.underfoot)
    assert g.zone is None
    assert len(set(seen)) > 10


def test_the_tyres_only_take_ground_they_have_a_sound_for():
    g = game.Game(FakeSounds(), FakeSpeech(), seed=5, zones=())
    for _ in range(60):
        g.next_ground_change = 0.0
        g.speed = 5
        g._tick_ground(0.1)
        assert g.ground in config.GROUND_TEXTURES
        if g.underfoot in config.GROUND_TEXTURES:
            assert g.ground == g.underfoot
        else:
            assert g.ground == "default"


def test_with_no_zones_steps_land_on_the_changing_ground(unzoned):
    area = start(unzoned)
    area.game.underfoot = "snow"
    unzoned.sounds.play_footstep(5, area.game.surface, area.game.footing_zone)
    assert unzoned.app.mixer.last == step_name("walk", "snow")


class FakeSounds:
    """Swallows every sound call, for driving a Game without an App."""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class FakeSpeech(FakeSounds):
    """Swallows speech the same way."""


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
    runner.app.sounds.reverb.wait()
    runner.sounds.play_footstep(5, "default", "mansion")
    surface = runner.sounds.footsteps.surface
    assert runner.app.mixer.last == step_name("walk", surface)
    assert runner.app.sounds.reverb.is_ready(step_name("walk", surface))


def test_landings_follow_the_zone_too(runner):
    runner.sounds.play_landing("default", "forest")
    assert runner.sounds.footsteps.zone is AMBIENCES["forest"]


def test_every_zone_has_tyres():
    for zone in OUTDOOR + INDOOR + SPECIAL:
        assert game.tire_texture(zone) in config.GROUND_TEXTURES


def test_how_to_play_still_mentions_mono_assist():
    assert "mono assist" in shell.HOW_TO_PLAY
