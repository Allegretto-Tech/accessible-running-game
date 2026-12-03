"""
Sound recipes built from pure mathematics.

There are no recorded audio files anywhere in this game. Every sound
is made at startup from sine waves, pitch sweeps, and seeded random
noise, then shaped with filters from scipy.signal and volume
envelopes from numpy. Seeding the noise means the game sounds exactly
the same every time it runs.

Each recipe returns a mono float32 NumPy array between -1 and 1.
sounds.py turns these into pygame Sound objects and handles stereo.

A quick vocabulary, for anyone tweaking these:

    envelope  how loud a sound is over time. "decay" means it starts
              loud and fades away, like a struck bell.
    noise     random samples. Raw noise sounds like static; filtered
              noise sounds like wind, scuffs, crunches, or breath.
    lowpass   keep the low frequencies: dull, muffled, thuddy.
    highpass  keep the high frequencies: thin, crisp, hissy.
    bandpass  keep a middle range: like hearing through a tube.
    sweep     a tone whose pitch slides, like a "boing" or a "whoosh".
"""

import numpy as np
from scipy import signal

from . import config

SR = config.SAMPLE_RATE


# ==================================================================
# Building blocks
# ==================================================================


def _time(duration):
    return np.arange(max(1, int(SR * duration))) / SR


def _noise(duration, seed):
    rng = np.random.default_rng(seed)
    return rng.uniform(-1.0, 1.0, len(_time(duration)))


def _filter(wave, kind, cutoff, order=4):
    """
    A Butterworth filter from scipy. kind is "lowpass", "highpass",
    or "bandpass" (cutoff is then a (low, high) pair).
    """

    sos = signal.butter(order, cutoff, btype=kind, fs=SR, output="sos")
    return signal.sosfilt(sos, wave)


def _env(t, decay, attack=0.002):
    """
    A quick fade in (the attack), then an exponential fade out.
    """

    rise = np.clip(t / attack, 0.0, 1.0) if attack > 0 else 1.0
    return rise * np.exp(-decay * t)


def _swell(t):
    """
    Rises from silence and falls back, like a breath or a gust.
    """

    return np.sin(np.pi * t / t[-1]) ** 2


def _sweep(start_hz, end_hz, t, curve=1.0):
    """
    A sine that glides from start_hz to end_hz. curve > 1 makes most
    of the glide happen early, like a drum head settling.
    """

    progress = (t / t[-1]) ** (1.0 / curve) if len(t) > 1 else t
    freqs = start_hz + (end_hz - start_hz) * progress
    return np.sin(2.0 * np.pi * np.cumsum(freqs) / SR)


def _bell(freq, duration, decay, brightness=0.35):
    """
    A soft bell or chime: a sine plus a quieter, slightly inharmonic
    overtone that dies away faster. That stretched overtone is what
    makes the ear hear "metal bar" instead of "beep".
    """

    t = _time(duration)
    tone = np.sin(2 * np.pi * freq * t) * _env(t, decay, 0.003)
    tone += (
        brightness * np.sin(2 * np.pi * freq * 2.76 * t) * _env(t, decay * 2.2, 0.002)
    )
    return tone


def _at(wave, offset, total):
    """
    Place a wave at a time offset inside a silent buffer.
    """

    out = np.zeros(len(_time(total)))
    start = int(SR * offset)
    end = min(len(out), start + len(wave))
    if end > start:
        out[start:end] += wave[: end - start]
    return out


def _finish(wave, volume):
    """
    Normalize to a target peak volume, add a tiny click-free fade at
    both ends, and convert to float32.
    """

    wave = np.asarray(wave, dtype=np.float64)
    peak = np.max(np.abs(wave))
    if peak > 0:
        wave = wave / peak * volume

    fade = min(int(SR * 0.004), len(wave) // 2)
    if fade > 0:
        wave[:fade] *= np.linspace(0.0, 1.0, fade)
        wave[-fade:] *= np.linspace(1.0, 0.0, fade)

    return wave.astype(np.float32)


def muffle(wave):
    """
    How a sound behind you is heard: the head shadows the high
    frequencies, so it comes out duller and darker.
    """

    return _finish(_filter(wave, "lowpass", 700, order=2), np.max(np.abs(wave)))


# ==================================================================
# Footsteps
# ==================================================================


def footstep_walk(variant):
    """
    A relaxed walking step: a low heel thud, the sole scuffing the
    path, then a lighter toe tap as the foot rolls forward. The
    variant number nudges the pitch and texture, so no two steps in a
    row sound perfectly identical, just like real feet.
    """

    total = 0.24
    pitch = 1.0 - 0.04 * (variant % 4)
    seed = 100 + variant

    t = _time(0.13)
    heel = _sweep(125 * pitch, 55 * pitch, t, curve=2.0) * _env(t, 36)

    t = _time(0.11)
    scuff = _filter(_noise(0.11, seed), "bandpass", (250, 1900)) * _env(t, 38, 0.004)

    t = _time(0.07)
    toe = _filter(_noise(0.07, seed + 50), "bandpass", (450, 3000)) * _env(t, 65)

    wave = (
        _at(heel, 0.0, total) * 0.9
        + _at(scuff, 0.006, total) * 0.5
        + _at(toe, 0.09, total) * 0.32
    )
    return _finish(wave, 0.55)


def footstep_run(variant):
    """
    A running step: one quick, punchy forefoot strike with gravel
    crunch on top. Runners land on the ball of the foot, so there is
    no slow heel-to-toe roll, just one sharp contact.
    """

    total = 0.14
    pitch = 1.0 - 0.04 * (variant % 4)
    seed = 200 + variant

    t = _time(0.08)
    strike = _sweep(175 * pitch, 80 * pitch, t, curve=2.5) * _env(t, 55)

    t = _time(0.09)
    crunch = _filter(_noise(0.09, seed), "bandpass", (800, 5000)) * _env(t, 55, 0.001)

    t = _time(0.14)
    rush = _filter(_noise(0.14, seed + 50), "highpass", 2000) * _swell(t)

    wave = (
        _at(strike, 0.0, total) * 0.8
        + _at(crunch, 0.0, total) * 0.6
        + _at(rush, 0.0, total) * 0.08
    )
    return _finish(wave, 0.6)


# ==================================================================
# Things in the world
# ==================================================================


def obstacle_ping():
    """
    The obstacle warning: a gritty, buzzing double pulse, low and
    rough like a hazard alarm. It is built from a sawtooth (lots of
    harmonics, so it sounds harsh) with a fast flutter in the volume,
    which the ear hears as a growl. The second pulse is a little
    lower, so it sounds like "uh-oh".

    Power-ups use smooth bell tones instead, so the two can never be
    mixed up: rough means danger, smooth means reward.
    """

    total = 0.24

    def pulse(freq, length):
        t = _time(length)
        saw = signal.sawtooth(2 * np.pi * freq * t)
        flutter = 1.0 - 0.5 * (0.5 + 0.5 * np.sin(2 * np.pi * 38 * t))
        shape = np.clip(t / 0.006, 0, 1) * np.clip((length - t) / 0.03, 0, 1)
        return _filter(saw * flutter, "lowpass", 2200) * shape

    wave = _at(pulse(196, 0.1), 0.0, total) + _at(pulse(156, 0.11), 0.12, total) * 0.9
    return _finish(wave, 0.5)


def energy_ping():
    """
    The energy power-up: two bright, quick bell notes leaping upward,
    like a little sparkle. Smooth and high, the opposite of the
    obstacle buzz.
    """

    total = 0.3
    wave = (
        _at(_bell(1318.5, 0.2, 14), 0.0, total)  # E6
        + _at(_bell(1975.5, 0.2, 14), 0.08, total) * 0.8  # B6
    )
    return _finish(wave, 0.42)


def life_ping():
    """
    The extra-life power-up: a warm, low "lub-dub" heartbeat of two
    soft bell notes a fifth apart, with a gentle shimmer on top.
    """

    total = 0.42
    lub = _bell(392.0, 0.25, 9, brightness=0.2) + 0.4 * _bell(587.3, 0.25, 9, 0.1)
    dub = _bell(523.3, 0.25, 9, brightness=0.2) + 0.4 * _bell(784.0, 0.25, 9, 0.1)
    wave = _at(lub, 0.0, total) + _at(dub, 0.16, total) * 0.85
    return _finish(wave, 0.45)


def rocket_ping():
    """
    The rocket power-up: a smooth upward "whoop", a pure tone gliding
    up more than an octave, with a soft bell tap at the top. It sounds
    like something taking off.
    """

    total = 0.4
    t = _time(0.22)
    whoop = _sweep(500, 1400, t, curve=0.7) * _env(t, 6, 0.01) * _swell(t) ** 0.3
    tap = _bell(1568.0, 0.18, 16, 0.2)  # G6
    wave = _at(whoop, 0.0, total) + _at(tap, 0.19, total) * 0.7
    return _finish(wave, 0.42)


def multiplier_ping():
    """
    The multiplier power-up: three quick, identical bell dings, like
    counting "one, two, three". Same pitch every time, so it never
    gets mixed up with the leaping energy chime.
    """

    total = 0.38
    ding = _bell(1174.7, 0.14, 20, 0.3)  # D6
    wave = sum(_at(ding, i * 0.09, total) for i in range(3))
    return _finish(wave, 0.4)


# ==================================================================
# Power-up collected
# ==================================================================


def energy_collect():
    """
    Grabbing an energy power-up: a quick, bright run of four rising
    notes (a major arpeggio), like a battery filling up.
    """

    notes = (523.3, 659.3, 784.0, 1046.5)  # C5 E5 G5 C6
    total = 0.55
    wave = np.zeros(len(_time(total)))
    for i, f in enumerate(notes):
        wave += _at(_bell(f, 0.3, 10, 0.25), i * 0.065, total)
    return _finish(wave, 0.6)


def life_collect():
    """
    Grabbing an extra life: a short fanfare, a low note and then a
    full, warm major chord that rings out.
    """

    total = 1.1
    pickup = _bell(392.0, 0.18, 14, 0.2)
    chord = sum(_bell(f, 0.9, 3.5, 0.18) for f in (523.3, 659.3, 784.0, 1046.5))
    wave = _at(pickup, 0.0, total) * 0.8 + _at(chord, 0.12, total)
    return _finish(wave, 0.65)


def rocket_collect():
    """
    Grabbing a rocket: a long rising whoosh of air with a bright tone
    climbing inside it, ending on a high chime.
    """

    total = 0.9
    t = _time(0.6)
    tone = _sweep(300, 1800, t, curve=0.8) * _swell(t)
    air = _filter(_noise(0.6, 701), "bandpass", (800, 5000)) * _swell(t)
    chime = _bell(2093.0, 0.4, 7, 0.25)  # C7
    wave = (
        _at(tone, 0.0, total) * 0.5
        + _at(air, 0.0, total) * 0.35
        + _at(chime, 0.5, total) * 0.8
    )
    return _finish(wave, 0.6)


def multiplier_collect():
    """
    Grabbing a multiplier: the same note struck twice, then an octave
    higher twice, like something doubling.
    """

    notes = (587.3, 587.3, 1174.7, 1174.7)  # D5 D5 D6 D6
    total = 0.7
    wave = np.zeros(len(_time(total)))
    for i, f in enumerate(notes):
        wave += _at(_bell(f, 0.3, 9, 0.3), i * 0.1, total)
    return _finish(wave, 0.6)


# ==================================================================
# Jumping
# ==================================================================


def jump_takeoff():
    """
    The push-off: a springy upward "boing" with a puff of air.
    """

    total = 0.3
    t = _time(0.16)
    spring = _sweep(200, 700, t) * _env(t, 14, 0.004)
    t = _time(0.25)
    puff = _filter(_noise(0.25, 301), "bandpass", (600, 3500)) * _swell(t)
    wave = _at(spring, 0.0, total) * 0.6 + _at(puff, 0.02, total) * 0.5
    return _finish(wave, 0.55)


def jump_air():
    """
    The rush of air while you fly. It lasts the whole jump, swelling
    up and fading out just before you land, so you can hear how much
    air time is left.
    """

    duration = config.JUMP_DURATION
    t = _time(duration)
    low = _filter(_noise(duration, 302), "bandpass", (300, 1200))
    high = _filter(_noise(duration, 303), "bandpass", (1500, 4500))
    shape = np.clip(t / 0.25, 0, 1) * np.clip((duration - t) / 0.6, 0, 1)
    # A slow wobble makes it sound like moving air, not static.
    gust = 0.75 + 0.25 * np.sin(2 * np.pi * 1.7 * t)
    wave = (low * 0.7 + high * 0.3) * shape * gust
    return _finish(wave, 0.22)


def jump_land():
    """
    The landing: a cushioned double thud (both feet) with gravel
    crunching underneath.
    """

    total = 0.3
    t = _time(0.18)
    thud = _sweep(120, 45, t, curve=2.0) * _env(t, 22)
    t = _time(0.15)
    crunch = _filter(_noise(0.15, 304), "bandpass", (500, 4000)) * _env(t, 30)
    wave = (
        _at(thud, 0.0, total)
        + _at(thud, 0.035, total) * 0.6
        + _at(crunch, 0.0, total) * 0.45
    )
    return _finish(wave, 0.75)


def obstacle_cleared():
    """
    You sailed over an obstacle: a quick, bright upward glint.
    """

    total = 0.22
    wave = _at(_bell(1568.0, 0.15, 20, 0.2), 0.0, total) * 0.7 + _at(
        _bell(2093.0, 0.15, 20, 0.2), 0.05, total
    )
    return _finish(wave, 0.3)


# ==================================================================
# Getting hurt
# ==================================================================


def obstacle_hit():
    """
    Crashing into an obstacle: a heavy body thud, a burst of crunching
    noise, and a harsh, clashing metallic clang. Deliberately the
    nastiest sound in the game.
    """

    total = 0.8
    t = _time(0.5)
    thud = _sweep(110, 35, t, curve=2.5) * _env(t, 9)
    t = _time(0.35)
    crash = _filter(_noise(0.35, 401), "lowpass", 3500) * _env(t, 12, 0.001)
    t = _time(0.8)
    clang = (
        np.sin(2 * np.pi * 311 * t)
        + 0.8 * np.sin(2 * np.pi * 329.6 * t)  # a clashing semitone
        + 0.5 * np.sin(2 * np.pi * 871 * t)
    ) * _env(t, 6)
    wave = _at(thud, 0.0, total) + _at(crash, 0.0, total) * 0.7 + clang * 0.35
    return _finish(wave, 0.85)


def life_lost():
    """
    Losing a life: three falling notes on a soft, hollow tone.
    """

    notes = (523.3, 440.0, 349.2)
    total = 1.0
    wave = np.zeros(len(_time(total)))
    for i, f in enumerate(notes):
        t = _time(0.4)
        tone = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(2 * np.pi * 3 * f * t)) * _env(
            t, 6, 0.01
        )
        wave += _at(tone, i * 0.2, total)
    return _finish(wave, 0.55)


def energy_out():
    """
    Running completely out of energy: a long, wilting downward slide,
    like a balloon running out of air.
    """

    duration = 1.0
    t = _time(duration)
    slide = _sweep(500, 90, t, curve=0.7)
    wobble = 1 + 0.2 * np.sin(2 * np.pi * 6 * t)
    breath = _filter(_noise(duration, 402), "bandpass", (400, 2000)) * 0.25
    wave = (slide * wobble + breath) * np.clip((duration - t) / 0.3, 0, 1)
    return _finish(wave, 0.55)


def game_over():
    """
    Game over: a slow, low, descending minor phrase that rings out.
    """

    notes = (392.0, 349.2, 311.1, 261.6)
    total = 2.4
    wave = np.zeros(len(_time(total)))
    for i, f in enumerate(notes):
        length = 1.2 if i == len(notes) - 1 else 0.5
        wave += _at(_bell(f, length, 2.5, 0.15), i * 0.38, total)
        wave += _at(_bell(f / 2, length, 2.5, 0.0), i * 0.38, total) * 0.5
    return _finish(wave, 0.65)


def safety_tick():
    """
    A soft, glassy tick that repeats while you are safe after losing a
    life, so you know the protection is still on.
    """

    return _finish(_bell(2637.0, 0.12, 30, 0.1), 0.18)


def safety_over():
    """
    The safety window has ended: two quick notes stepping down.
    """

    total = 0.3
    wave = _at(_bell(1760.0, 0.15, 18, 0.1), 0.0, total) + _at(
        _bell(1318.5, 0.2, 14, 0.1), 0.1, total
    )
    return _finish(wave, 0.35)


# ==================================================================
# Speed, energy, and turning feedback
# ==================================================================


def speed_pitch(level):
    """
    Speed is mapped to pitch: speed 1 is low, speed 30 is two octaves
    higher, so you can hear roughly how fast you are going.
    """

    return 260.0 * 2 ** (level / 15.0)


def speed_change(level, up):
    """
    The tick when your speed goes up or down. Pitch says the new speed;
    a tiny slide upward means faster, downward means slower.
    """

    f = speed_pitch(level)
    t = _time(0.07)
    start, end = (f * 0.94, f) if up else (f * 1.06, f)
    tone = _sweep(start, end, t) * _env(t, 35, 0.002)
    return _finish(tone, 0.32)


def speed_stopped():
    """
    Speed 0: two low notes stepping down, like setting something down.
    """

    total = 0.3
    t = _time(0.15)
    a = np.sin(2 * np.pi * 330 * t) * _env(t, 22)
    b = np.sin(2 * np.pi * 247 * t) * _env(t, 18)
    wave = _at(a, 0, total) + _at(b, 0.11, total)
    return _finish(wave, 0.4)


def speed_blocked():
    """
    You pressed for more speed but can't go faster: a dull, short bonk,
    like knocking on a wooden door.
    """

    t = _time(0.12)
    tone = (np.sin(2 * np.pi * 180 * t) + 0.5 * np.sin(2 * np.pi * 287 * t)) * _env(
        t, 40
    )
    return _finish(tone, 0.4)


def tired_slowdown():
    """
    Tiredness has forced your speed down a notch: a soft, sighing
    downward slide in a breathy tone.
    """

    duration = 0.35
    t = _time(duration)
    slide = _sweep(420, 300, t)
    breath = _filter(_noise(duration, 501), "bandpass", (500, 1800))
    wave = (slide * 0.6 + breath * 0.4) * _swell(t)
    return _finish(wave, 0.3)


def breath():
    """
    One heavy breath, in and out, for when energy is running low.
    Filtered noise shaped like air through a mouth: the in-breath is
    higher and shorter, the out-breath lower and longer.
    """

    total = 1.1
    t_in = _time(0.4)
    inhale = _filter(_noise(0.4, 502), "bandpass", (900, 3200)) * _swell(t_in)
    t_out = _time(0.6)
    exhale = _filter(_noise(0.6, 503), "bandpass", (400, 1800)) * _swell(t_out)
    wave = _at(inhale, 0, total) * 0.7 + _at(exhale, 0.45, total)
    return _finish(wave, 0.3)


def energy_warning():
    """
    Low energy alarm: three short, high, pulsing beeps.
    """

    total = 0.45
    t = _time(0.09)
    beep = (np.sin(2 * np.pi * 1200 * t) + 0.3 * np.sin(2 * np.pi * 2400 * t)) * _env(
        t, 12, 0.003
    )
    wave = sum(_at(beep, i * 0.14, total) for i in range(3))
    return _finish(wave, 0.38)


def turn_tick():
    """
    A tiny, soft click every few degrees you turn, like a dial
    clicking, so you can count how far you have turned.
    """

    t = _time(0.03)
    tick = _filter(_noise(0.03, 601), "bandpass", (2000, 6000)) * _env(t, 160, 0.0005)
    return _finish(tick, 0.16)


# ==================================================================
# Menus
# ==================================================================


def _menu_blip(freq, duration, decay):
    t = _time(duration)
    tone = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * 2 * freq * t)
    return tone * _env(t, decay, 0.001)


def menu_move():
    return _finish(_menu_blip(800.0, 0.06, 55), 0.3)


def menu_wrap():
    total = 0.12
    tick = _menu_blip(660.0, 0.05, 60)
    return _finish(_at(tick, 0, total) + _at(tick, 0.06, total) * 0.8, 0.3)


def menu_select():
    total = 0.18
    wave = _at(_menu_blip(660.0, 0.08, 30), 0, total) + _at(
        _menu_blip(990.0, 0.12, 25), 0.06, total
    )
    return _finish(wave, 0.4)


def menu_back():
    total = 0.18
    wave = _at(_menu_blip(990.0, 0.08, 30), 0, total) + _at(
        _menu_blip(660.0, 0.12, 25), 0.06, total
    )
    return _finish(wave, 0.4)


# ==================================================================
# Autopilot
# ==================================================================


def _robot_blip(freq, duration):
    """
    A square-ish, slightly buzzy tone, so autopilot sounds like a
    machine instead of a bell or a menu click.
    """

    t = _time(duration)
    tone = np.sign(np.sin(2 * np.pi * freq * t)) * 0.5 + np.sin(2 * np.pi * freq * t)
    tone = _filter(tone, "lowpass", 3000.0)
    return tone * _env(t, 18, 0.004)


def autopilot_on():
    """
    The computer takes the wheel: three quick machine beeps climbing up.
    """

    total = 0.4
    wave = sum(
        _at(_robot_blip(freq, 0.12), i * 0.1, total)
        for i, freq in enumerate((523.3, 659.3, 784.0))
    )
    return _finish(wave, 0.4)


def autopilot_off():
    """
    You take the wheel back: the same beeps climbing down.
    """

    total = 0.4
    wave = sum(
        _at(_robot_blip(freq, 0.12), i * 0.1, total)
        for i, freq in enumerate((784.0, 659.3, 523.3))
    )
    return _finish(wave, 0.4)


# ==================================================================
# Rockets
# ==================================================================


def rocket_launch():
    """
    Ignition: a crackling burst, then a deep roar sweeping upward as
    you blast off.
    """

    total = 1.6
    t = _time(0.25)
    crackle = _filter(_noise(0.25, 801), "highpass", 2000) * _env(t, 12, 0.001)
    t = _time(1.5)
    roar = _filter(_noise(1.5, 802), "lowpass", 900) * _swell(t)
    rise = _sweep(80, 600, t, curve=0.8) * _swell(t)
    wave = (
        _at(crackle, 0.0, total) * 0.6
        + _at(roar, 0.05, total)
        + _at(rise, 0.05, total) * 0.35
    )
    return _finish(wave, 0.7)


def rocket_engine():
    """
    The engine for the whole flight: a steady rumbling roar with a
    slow throb. In the last few seconds it fades and a falling
    whistle plays, so you can hear yourself coming back down.
    """

    duration = config.ROCKET_DURATION
    t = _time(duration)
    rumble = _filter(_noise(duration, 811), "lowpass", 260)
    hiss = _filter(_noise(duration, 812), "bandpass", (1200, 4000))
    throb = 0.8 + 0.2 * np.sin(2 * np.pi * 3.0 * t)
    fade_in = np.clip(t / 0.8, 0, 1)
    fade_out = np.clip((duration - t) / 4.0, 0.25, 1)
    engine = (rumble * 0.8 + hiss * 0.12) * throb * fade_in * fade_out

    fall = 3.5
    tf = _time(fall)
    whistle = _sweep(1500, 350, tf) * np.clip(tf / 0.3, 0, 1) * 0.12
    wave = engine + _at(whistle, duration - fall, duration)
    return _finish(wave, 0.3)
