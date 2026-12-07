"""
Sound recipes built from pure mathematics.

There are no recorded audio files anywhere in this game. Every sound
is made at startup from sine waves, pitch sweeps, and seeded random
noise, then shaped with filters from scipy.signal and volume
envelopes from numpy. Seeding the noise means the game sounds exactly
the same every time it runs.

Most recipes return a mono float32 NumPy array between -1 and 1, and
sounds.py pans them at play time. A few long background sounds (wind,
engines, the inside of a car) are true stereo instead: a two-column
array of (left, right) built with _stereo, so they can wrap around
your head instead of sitting at one point.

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
    or "bandpass" (cutoff is then a (low, high) pair). Works on mono
    and stereo waves alike.
    """

    sos = signal.butter(order, cutoff, btype=kind, fs=SR, output="sos")
    return signal.sosfilt(sos, wave, axis=0)


def _stereo(left, right):
    """
    Two mono waves side by side as one stereo wave: (samples, 2).
    """

    n = min(len(left), len(right))
    return np.column_stack((left[:n], right[:n]))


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
        ramp = np.linspace(0.0, 1.0, fade)
        if wave.ndim == 2:
            ramp = ramp[:, None]
        wave[:fade] *= ramp
        wave[-fade:] *= ramp[::-1]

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
# Ground textures
# ==================================================================
#
# Every ground texture has three sounds: a walking step, a running
# step, and a jump landing. "default" is the original gravel path
# (footstep_walk, footstep_run, and jump_land). The others are built
# the same way, a body thud plus the texture's own character:
#
#     rocks     loose pebbles clicking against each other
#     wood      hollow, tonal knocks, like a boardwalk
#     metal     a ringing clank, like a steel grate
#     tile      sharp, glassy heel clicks
#     grass     soft swishes, almost no thud
#     concrete  a flat, dry slap with a gritty scrape
#
# Peak volumes match the default steps (walk 0.55, run 0.6, land
# 0.75 or less), so no ground ever jumps out of the mix.

STEP_PEAKS = {"walk": 0.55, "run": 0.6, "land": 0.7}


def _thud(start_hz, end_hz, decay, length=0.15):
    t = _time(length)
    return _sweep(start_hz, end_hz, t, curve=2.0) * _env(t, decay)


def _kind_shape(kind):
    """
    (pitch factor, total length) for a walking step, running step, or
    landing. Running steps are higher and shorter, landings lower and
    longer.
    """

    return {"walk": (1.0, 0.26), "run": (1.25, 0.18), "land": (0.8, 0.5)}[kind]


def _ground_rocks(kind, variant):
    pitch, total = _kind_shape(kind)
    pitch *= 1.0 - 0.04 * variant
    rng = np.random.default_rng(1100 + 10 * variant + len(kind))
    wave = _at(_thud(120 * pitch, 50 * pitch, 34), 0.0, total) * 0.8
    if kind == "land":
        wave += _at(_thud(110 * pitch, 45 * pitch, 26), 0.035, total) * 0.6
    count, spread = {"walk": (4, 0.12), "run": (6, 0.08), "land": (9, 0.2)}[kind]
    for i in range(count):
        t = _time(0.03)
        click = _filter(_noise(0.03, 1150 + 7 * i + variant), "bandpass", (1800, 6000))
        click = click * _env(t, 260, 0.0005)
        click += 0.5 * np.sin(2 * np.pi * rng.uniform(2200, 3800) * t) * _env(t, 140)
        when = 0.008 + rng.uniform(0, spread)
        wave += _at(click, when, total) * rng.uniform(0.35, 0.8) * 0.55
    return _finish(wave, STEP_PEAKS[kind])


def _ground_wood(kind, variant):
    pitch, total = _kind_shape(kind)
    pitch *= 1.0 - 0.04 * variant
    decay = {"walk": 22, "run": 34, "land": 14}[kind]
    t = _time(total)

    def knock(seed, f):
        body = (
            np.sin(2 * np.pi * f * t) + 0.55 * np.sin(2 * np.pi * f * 1.63 * t)
        ) * _env(t, decay)
        tap = _filter(_noise(total, seed), "bandpass", (400, 2000)) * _env(t, 70)
        return body + tap * 0.4

    wave = knock(1200 + variant, 190 * pitch)
    if kind == "walk":
        wave += _at(knock(1210 + variant, 230 * pitch), 0.1, total)[: len(t)] * 0.45
        tc = _time(0.1)
        creak = _filter(_noise(0.1, 1220 + variant), "bandpass", (800, 1200)) * _swell(
            tc
        )
        wave += _at(creak, 0.05, total)[: len(t)] * 0.12
    elif kind == "land":
        wave += _at(knock(1230, 170 * pitch), 0.035, total)[: len(t)] * 0.6
    return _finish(wave, STEP_PEAKS[kind])


def _ground_metal(kind, variant):
    pitch, total = _kind_shape(kind)
    pitch *= 1.0 - 0.03 * variant
    total += 0.12  # metal rings on a little
    t = _time(total)
    ring = sum(
        amp * np.sin(2 * np.pi * f * pitch * t) * _env(t, decay)
        for f, amp, decay in (
            (430, 1.0, 9),
            (1090, 0.6, 13),
            (1810, 0.4, 18),
            (2650, 0.25, 24),
        )
    )
    clank = _filter(_noise(total, 1300 + variant), "bandpass", (1500, 6000)) * _env(
        t, 90
    )
    wave = _at(_thud(140 * pitch, 60 * pitch, 40), 0.0, total) * 0.7
    wave += ring * {"walk": 0.3, "run": 0.4, "land": 0.4}[kind] + clank * 0.35
    if kind == "land":
        wave += _at(ring * 0.3, 0.035, total)
    return _finish(_filter(wave, "lowpass", 5000), STEP_PEAKS[kind] * 0.9)


def _ground_tile(kind, variant):
    pitch, total = _kind_shape(kind)
    pitch *= 1.0 - 0.04 * variant

    def click(seed, ring_hz, amp=1.0):
        t = _time(0.09)
        snap = _filter(_noise(0.09, seed), "highpass", 2500) * _env(t, 220, 0.0005)
        ring = 0.6 * np.sin(2 * np.pi * ring_hz * t) * _env(t, 60)
        thud = _thud(170 * pitch, 90 * pitch, 40, 0.09) * 1.0
        return (snap + ring + thud) * amp

    wave = _at(click(1400 + variant, 1900 * pitch), 0.0, total)
    if kind == "walk":
        wave += _at(click(1410 + variant, 2050 * pitch, 0.55), 0.1, total)
    elif kind == "land":
        wave += _at(click(1420, 1700 * pitch, 0.7), 0.035, total)
        wave += _at(_thud(110, 45, 22, 0.2), 0.0, total) * 0.6
    return _finish(wave, STEP_PEAKS[kind])


def _ground_grass(kind, variant):
    pitch, total = _kind_shape(kind)
    t = _time(total)
    low, high = 1400 * pitch, min(9000, 7000 * pitch)
    swish = _filter(_noise(total, 1500 + variant), "bandpass", (low, high))
    swish *= _env(t, {"walk": 16, "run": 24, "land": 9}[kind], 0.02)
    # Blades of grass brushing: a fast, uneven flutter in the swish.
    rng = np.random.default_rng(1510 + variant)
    flutter = _filter(rng.uniform(0.3, 1.0, len(t)), "lowpass", 60)
    wave = swish * flutter
    wave += _at(_thud(90 * pitch, 45 * pitch, 30), 0.0, total) * 0.35
    if kind == "walk":
        t2 = _time(0.12)
        second = _filter(_noise(0.12, 1520 + variant), "bandpass", (2000, 7000))
        wave += _at(second * _env(t2, 30, 0.015), 0.1, total) * 0.4
    return _finish(wave, STEP_PEAKS[kind] * 0.85)


def _ground_concrete(kind, variant):
    pitch, total = _kind_shape(kind)
    pitch *= 1.0 - 0.04 * variant
    t = _time(0.07)
    slap = _filter(_noise(0.07, 1600 + variant), "bandpass", (300, 5000))
    slap *= _env(t, {"walk": 70, "run": 95, "land": 50}[kind], 0.0008)
    wave = _at(slap, 0.0, total) * 0.8
    wave += _at(_thud(140 * pitch, 60 * pitch, 45), 0.0, total) * 0.8
    if kind == "walk":
        t2 = _time(0.12)
        scrape = _filter(_noise(0.12, 1610 + variant), "bandpass", (1000, 4000))
        wave += _at(scrape * _env(t2, 25, 0.01), 0.03, total) * 0.25
    elif kind == "land":
        wave += _at(_thud(110, 45, 22, 0.2), 0.035, total) * 0.6
    return _finish(wave, STEP_PEAKS[kind])


_GROUND_RECIPES = {
    "rocks": _ground_rocks,
    "wood": _ground_wood,
    "metal": _ground_metal,
    "tile": _ground_tile,
    "grass": _ground_grass,
    "concrete": _ground_concrete,
}


def ground_sound(texture, kind, variant=0):
    """
    The step or landing for a ground texture. kind is "walk", "run",
    or "land".
    """

    if texture == "default":
        if kind == "walk":
            return footstep_walk(variant)
        if kind == "run":
            return footstep_run(variant)
        return jump_land()
    return _GROUND_RECIPES[texture](kind, variant)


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


def _loopable(make, length, overlap=0.4):
    """
    Make a sound that loops without a click: build a little extra, then
    crossfade that extra tail back into the start.
    """

    wave = make(length + overlap)
    n, k = len(_time(length)), len(_time(overlap))
    out = wave[:n].copy()
    ramp = np.linspace(0.0, 1.0, k)
    if wave.ndim == 2:
        ramp = ramp[:, None]
    out[:k] = out[:k] * ramp + wave[n : n + k] * (1.0 - ramp)
    return out


def _engine_noise(duration, seed):
    t = _time(duration)
    rumble = _filter(_noise(duration, seed), "lowpass", 260)
    hiss = _filter(_noise(duration, seed + 1), "bandpass", (1200, 4000))
    throb = 0.8 + 0.2 * np.sin(2 * np.pi * 3.0 * t)
    return (rumble * 0.8 + hiss * 0.12) * throb


def rocket_engine():
    """
    The engine, looped for the whole flight: a steady rumbling roar
    with a slow throb. It loops seamlessly, so boosts can keep it
    going for as long as you fly.
    """

    wave = _loopable(lambda d: _engine_noise(d, 811), 6.0)
    return _finish(wave, 0.3)


def rocket_descent():
    """
    The last few seconds of a flight: the engine fades and a falling
    whistle plays, so you can hear yourself coming back down.
    """

    duration = config.ROCKET_WARNING_SECONDS
    t = _time(duration)
    fade_out = np.clip((duration - t) / 4.0, 0.25, 1)
    engine = _engine_noise(duration, 811) * fade_out

    fall = min(3.5, duration)
    tf = _time(fall)
    whistle = _sweep(1500, 350, tf) * np.clip(tf / 0.3, 0, 1) * 0.12
    wave = engine + _at(whistle, duration - fall, duration)
    return _finish(wave, 0.3)


def rocket_boost():
    """
    Space mid-flight: a surging whoosh that sweeps up fast, with a
    bright crackle on top, like hitting the afterburner.
    """

    total = 0.9
    t = _time(0.8)
    surge = _filter(_noise(0.8, 821), "bandpass", (300, 2500)) * _swell(t)
    rise = _sweep(250, 1400, t, curve=0.6) * _swell(t)
    t = _time(0.2)
    crackle = _filter(_noise(0.2, 822), "highpass", 3000) * _env(t, 15, 0.001)
    wave = (
        _at(surge, 0.0, total)
        + _at(rise, 0.0, total) * 0.4
        + _at(crackle, 0.0, total) * 0.5
    )
    return _finish(wave, 0.6)


# ==================================================================
# Levels, walls, and platforms
# ==================================================================


def level_up():
    """
    A new level: a quick sparkly bell arpeggio climbing four notes.
    """

    total = 1.0
    wave = sum(
        _at(_bell(f, 0.5, 7, 0.3), i * 0.09, total)
        for i, f in enumerate((523.3, 659.3, 784.0, 1046.5))
    )
    return _finish(wave, 0.45)


def wall_ping():
    """
    A wall: a deep, wide foghorn hum. Much lower and smoother than the
    obstacle buzz, because a wall is big. You can't steer around it,
    so wait for the jump beep.
    """

    duration = 0.4
    t = _time(duration)
    tone = (
        signal.square(2 * np.pi * 82.4 * t) * 0.5
        + np.sin(2 * np.pi * 123.5 * t)
        + 0.6 * np.sin(2 * np.pi * 164.8 * t)
    )
    tone = _filter(tone, "lowpass", 900)
    shape = np.clip(t / 0.03, 0, 1) * np.clip((duration - t) / 0.12, 0, 1)
    return _finish(tone * shape, 0.55)


def platform_ping():
    """
    The edge of a platform: two hollow wooden knocks, like rapping on
    a stage. Aim for it and jump on the beep.
    """

    total = 0.3

    def knock(seed):
        t = _time(0.12)
        body = (np.sin(2 * np.pi * 420 * t) + 0.6 * np.sin(2 * np.pi * 655 * t)) * _env(
            t, 40
        )
        tap = _filter(_noise(0.12, seed), "bandpass", (600, 2500)) * _env(t, 80)
        return body + tap * 0.4

    wave = _at(knock(901), 0.0, total) + _at(knock(902), 0.13, total) * 0.8
    return _finish(wave, 0.5)


def field_ping():
    """
    The big group of obstacles under a platform: a crowd of buzzes at
    different pitches all at once, like a swarm. Stay up on the
    platform and it stays below you.
    """

    total = 0.45
    wave = np.zeros(len(_time(total)))
    rng = np.random.default_rng(910)
    for i, freq in enumerate((131, 147, 175, 196, 233, 262)):
        length = 0.12
        t = _time(length)
        saw = signal.sawtooth(2 * np.pi * freq * t)
        flutter = 1.0 - 0.5 * (0.5 + 0.5 * np.sin(2 * np.pi * (30 + 4 * i) * t))
        shape = np.clip(t / 0.006, 0, 1) * np.clip((length - t) / 0.03, 0, 1)
        wave += _at(saw * flutter * shape, rng.uniform(0, total - length), total)
    return _finish(_filter(wave, "lowpass", 1800), 0.5)


def jump_cue():
    """
    Jump now! A quick, bright double beep leaping up, played once when
    a wall or platform comes into jumping range.
    """

    total = 0.22

    def pip(freq):
        t = _time(0.08)
        tone = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * 2 * freq * t)
        return tone * _env(t, 25, 0.003)

    wave = _at(pip(1174.7), 0.0, total) + _at(pip(1760.0), 0.1, total)
    return _finish(wave, 0.45)


def platform_land():
    """
    Landing on a platform: a hollow wooden boom instead of gravel.
    """

    total = 0.4
    t = _time(0.35)
    boom = (np.sin(2 * np.pi * 150 * t) + 0.7 * np.sin(2 * np.pi * 330 * t)) * _env(
        t, 12
    )
    t = _time(0.1)
    tap = _filter(_noise(0.1, 920), "bandpass", (500, 2500)) * _env(t, 50)
    wave = _at(boom, 0.0, total) + _at(tap, 0.0, total) * 0.5
    return _finish(wave, 0.7)


def platform_edge():
    """
    A dry wooden creak: you're near the edge of the platform. It plays
    in the ear of the edge you're drifting toward, so turn away from it.
    """

    t = _time(0.09)
    creak = _filter(_noise(0.09, 930), "bandpass", (900, 1600)) * _env(t, 30, 0.01)
    creak += 0.5 * np.sin(2 * np.pi * 1250 * t) * _env(t, 40)
    return _finish(creak, 0.4)


def platform_drop():
    """
    Hopping down off the far end of a platform, safe and sound: a
    little downward slide and a soft landing.
    """

    total = 0.45
    t = _time(0.2)
    slide = _sweep(700, 300, t) * _env(t, 10, 0.004)
    t = _time(0.18)
    thud = _sweep(120, 45, t, curve=2.0) * _env(t, 22)
    wave = _at(slide, 0.0, total) * 0.4 + _at(thud, 0.22, total)
    return _finish(wave, 0.6)


def platform_fall():
    """
    Slipping off the side of a platform: a quick falling whistle.
    """

    t = _time(0.6)
    whistle = _sweep(1100, 200, t, curve=0.8) * np.clip((0.6 - t) / 0.1, 0, 1)
    return _finish(whistle, 0.45)


# ==================================================================
# Staircases
# ==================================================================


def _stair_pitch(step):
    """
    Each step up is a minor third higher than the one below it.
    """

    return 2.0 ** (3 * step / 12.0)


def _wood_tap(freq, seed, length=0.08):
    """
    One short, dry knock on hollow wood.
    """

    t = _time(length)
    body = (
        np.sin(2 * np.pi * freq * t) + 0.5 * np.sin(2 * np.pi * freq * 1.58 * t)
    ) * _env(t, 55)
    tap = _filter(_noise(length, seed), "bandpass", (600, 3000)) * _env(t, 110)
    return body + tap * 0.35


def stair_ping(step):
    """
    The front of the next stair step: three quick wooden taps climbing
    upward, like feet running up stairs. The whole figure is pitched
    by how high the step is, so the next step always sounds higher
    than the one you're on. Platforms knock twice on one note, so the
    two can't be mixed up.
    """

    base = 300.0 * _stair_pitch(step)
    total = 0.3
    wave = sum(
        _at(_wood_tap(base * ratio, 940 + i), i * 0.075, total) * (0.8 + 0.1 * i)
        for i, ratio in enumerate((1.0, 1.122, 1.26))
    )
    return _finish(wave, 0.45)


def stair_land(step):
    """
    Landing on a stair step: a hollow wooden thunk with a soft bell
    note on top. Both rise with every step, so climbing sounds like
    walking up a scale.
    """

    pitch = _stair_pitch(step)
    total = 0.45
    t = _time(0.3)
    thunk = (
        np.sin(2 * np.pi * 140 * pitch * t) + 0.6 * np.sin(2 * np.pi * 300 * pitch * t)
    ) * _env(t, 16)
    t = _time(0.08)
    tap = _filter(_noise(0.08, 950 + step), "bandpass", (500, 2500)) * _env(t, 60)
    note = _bell(523.3 * pitch, 0.4, 8, 0.2)
    wave = (
        _at(thunk, 0.0, total)
        + _at(tap, 0.0, total) * 0.4
        + _at(note, 0.02, total) * 0.45
    )
    return _finish(wave, 0.6)


# ==================================================================
# Narrow bridges
# ==================================================================


def bridge_ping():
    """
    The start of a narrow bridge: a quick rattle of loose wooden planks,
    four uneven clacks, with a thin rope creak after them.
    """

    total = 0.4
    wave = np.zeros(len(_time(total)))
    for i, (offset, freq) in enumerate(
        ((0.0, 240), (0.05, 265), (0.085, 230), (0.13, 255))
    ):
        wave += _at(_wood_tap(freq, 960 + i, 0.06), offset, total) * (1.0 - 0.12 * i)
    t = _time(0.18)
    creak = _filter(_noise(0.18, 965), "bandpass", (700, 1100)) * _swell(t)
    creak += 0.3 * _sweep(820, 760, t) * _swell(t)
    wave += _at(creak, 0.2, total) * 0.4
    return _finish(wave, 0.45)


def gap_ping():
    """
    The gap under a bridge: a hollow, low moan of wind rising out of a
    deep drop. Smooth and airy, nothing like the swarm's buzz.
    """

    duration = 0.6
    t = _time(duration)
    moan = _filter(_noise(duration, 970), "bandpass", (140, 520)) * _swell(t)
    hum = _sweep(118, 96, t) * _swell(t)
    whistle = _filter(_noise(duration, 971), "bandpass", (900, 1300)) * _swell(t)
    wave = moan + 0.35 * hum + 0.15 * whistle
    return _finish(wave, 0.42)


def bridge_enter():
    """
    Stepping onto a bridge: a low, hollow plank thunk and a creak as
    the bridge takes your weight.
    """

    total = 0.5
    t = _time(0.3)
    thunk = (np.sin(2 * np.pi * 110 * t) + 0.6 * np.sin(2 * np.pi * 235 * t)) * _env(
        t, 15
    )
    t = _time(0.25)
    creak = _filter(_noise(0.25, 975), "bandpass", (650, 1050)) * _swell(t)
    creak += 0.3 * _sweep(700, 640, t) * _swell(t)
    wave = _at(thunk, 0.0, total) + _at(creak, 0.12, total) * 0.45
    return _finish(wave, 0.5)


def bridge_wind():
    """
    The wind while you're on a bridge, looped: wide and open, blowing
    on both sides of you. Left and right are built from different
    noise and gust at different rates, so the wind seems to wrap
    around your head rather than sit in the middle of it.
    """

    def side(duration, seed, gust_hz, phase):
        t = _time(duration)
        low = _filter(_noise(duration, seed), "bandpass", (220, 1300))
        high = _filter(_noise(duration, seed + 1), "bandpass", (1600, 4200))
        gust = 0.6 + 0.4 * np.sin(2 * np.pi * gust_hz * t + phase)
        return (low * 0.75 + high * 0.2) * gust

    def make(duration):
        return _stereo(side(duration, 980, 0.21, 0.0), side(duration, 990, 0.29, 2.1))

    return _finish(_loopable(make, 8.0, overlap=1.0), 0.3)


def bridge_edge():
    """
    You're drifting toward the edge of a bridge: a short, smooth
    warning tone falling from high to lower. It plays in the ear of
    the edge you're close to, so turn the other way.
    """

    t = _time(0.13)
    tone = _sweep(880, 660, t) + 0.25 * _sweep(1760, 1320, t)
    return _finish(tone * _env(t, 14, 0.004), 0.35)
