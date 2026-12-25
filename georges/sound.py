"""All audio, synthesised at run time with the standard library only.

Effects are rendered when Sound() is created (a few tens of milliseconds); the
looping tune is rendered in a background thread and starts when it is ready.
Nothing here ever raises: with no audio device every call is a silent no-op.
"""
import array
import math
import random
import threading
import time

import pygame

RATE = 22050            # synthesis rate; converted if the mixer runs at another
MUSIC_PEAK = 0.17
_TAU = 2 * math.pi

try:                    # so that a later pygame.init() opens the mixer our way
    pygame.mixer.pre_init(RATE, -16, 2, 512)
except Exception:
    pass


# ---------------------------------------------------------------- effects
def _tone(buf, start, dur, freq, amp=1.0, decay=6.0, end=None, partials=((1, 1.0),)):
    """Add a decaying tone; `end` glides the pitch, `partials` = (ratio, level)."""
    first, n = int(start * RATE), int(dur * RATE)
    if len(buf) < first + n:
        buf.extend([0.0] * (first + n - len(buf)))
    glide = ((end or freq) - freq) / n
    sin, attack = math.sin, int(0.004 * RATE)
    for ratio, level in partials:
        phase, env = 0.0, amp * level
        fall = math.exp(-decay * (1 + 0.25 * (ratio - 1)) / RATE)
        step, dstep = _TAU * freq * ratio / RATE, _TAU * glide * ratio / RATE
        for i in range(n):
            s = env * sin(phase)
            buf[first + i] += s * i / attack if i < attack else s
            phase += step
            step += dstep
            env *= fall


def _noise(buf, start, dur, amp, decay, smooth, rng, rough=0.0):
    """Add decaying noise. smooth 0..1 = low-pass; rough = crackle amount."""
    first, n = int(start * RATE), int(dur * RATE)
    if len(buf) < first + n:
        buf.extend([0.0] * (first + n - len(buf)))
    low, env, crackle = 0.0, amp, 1.0
    fall, rand = math.exp(-decay / RATE), rng.random
    for i in range(first, first + n):
        r = rand()
        low += (r * 2 - 1 - low) * (1 - smooth)
        if rough:
            crackle += (0.6 - crackle) * 0.004
            if r < rough:
                crackle = 1.0 + 60 * r / rough * 0.05
            buf[i] += low * env * crackle
        else:
            buf[i] += low * env
        env *= fall


_BELL = ((1, 1.0), (2.76, 0.35), (5.4, 0.12))
_SOFT = ((1, 1.0), (2, 0.25), (3, 0.08))
_BUZZ = ((1, 1.0), (2, 0.5), (3, 0.45), (5, 0.2))


def _effects():
    """Yield (name, peak level, mono float samples)."""
    rng = random.Random(3215)

    b = []
    _tone(b, 0, 0.09, 420, 1, 25, 700, _SOFT)
    yield "pickup", 0.28, b

    b = []
    _tone(b, 0, 0.12, 230, 1, 32, 130, _SOFT)
    _noise(b, 0, 0.04, 0.6, 90, 0.6, rng)
    yield "place", 0.38, b

    b = []
    _noise(b, 0, 0.75, 1, 3.5, 0.25, rng, 0.002)
    yield "sizzle", 0.26, b

    b = []
    _tone(b, 0, 0.6, 1568, 1, 7, None, _BELL)
    yield "ding", 0.32, b

    b = []
    _noise(b, 0, 0.45, 1, 6, 0.75, rng, 0.004)
    _tone(b, 0, 0.35, 240, 0.35, 7, 110, _BUZZ)
    yield "burn", 0.38, b

    b = []
    for i, f in enumerate((587.3, 740.0, 880.0)):
        _tone(b, i * 0.07, 0.3, f, 1, 10, None, _SOFT)
    yield "serve", 0.36, b

    b = []
    _noise(b, 0, 0.05, 0.5, 60, 0.3, rng)
    _tone(b, 0.05, 0.12, 1319, 0.8, 14, None, _BELL)
    _tone(b, 0.12, 0.45, 1760, 1, 8, None, _BELL)
    yield "cash", 0.34, b

    b = []
    _tone(b, 0, 0.16, 220, 1, 8, 185, _BUZZ)
    _tone(b, 0.18, 0.26, 185, 1, 8, 130, _BUZZ)
    yield "angry", 0.34, b

    b = []
    _tone(b, 0, 0.09, 196, 1, 12, None, _BUZZ)
    _tone(b, 0.1, 0.12, 165, 1, 14, None, _BUZZ)
    yield "error", 0.28, b

    b = []
    _noise(b, 0, 0.18, 1, 18, 0.5, rng, 0.006)
    _tone(b, 0.06, 0.16, 150, 0.8, 22, 80, _SOFT)
    yield "trash", 0.38, b

    b = []
    _tone(b, 0, 0.35, 1175, 1, 9, None, _BELL)
    _tone(b, 0.13, 0.55, 932, 0.9, 7, None, _BELL)
    yield "bell", 0.28, b

    b = []
    for i, f in enumerate((440.0, 587.3, 740.0, 880.0)):
        _tone(b, i * 0.12, 0.4, f, 1, 7, None, _SOFT)
    yield "day_start", 0.36, b

    b = []
    for i, f in enumerate((587.3, 740.0, 880.0, 740.0, 880.0)):
        _tone(b, i * 0.11, 0.25, f, 0.8, 9, None, _SOFT)
    for f in (587.3, 740.0, 1174.7):
        _tone(b, 0.58, 0.8, f, 0.6, 4, None, _SOFT)
    yield "day_win", 0.42, b

    b = []
    for i, f in enumerate((440.0, 392.0, 349.2, 293.7)):
        _tone(b, i * 0.2, 0.5, f, 1, 6, None, _SOFT)
    yield "day_lose", 0.36, b

    b = []
    _tone(b, 0, 0.035, 900, 1, 90, 600)
    yield "click", 0.26, b


def _finish(buf, peak):
    """Remove clicks at the end and scale to an exact peak."""
    fade = min(len(buf), int(0.012 * RATE))
    for i in range(fade):
        buf[-1 - i] *= i / fade
    top = max(max(buf), -min(buf)) or 1.0
    k = peak / top
    return [s * k for s in buf]


# ------------------------------------------------------------------ music
# An original 12-bar tune in D: (midi note or 0 for a rest, length in eighths).
_EIGHTH = 0.3125        # seconds, 96 beats a minute; 96 eighths = 30 s
_MELODY = (
    (69, 1), (74, 1), (78, 2), (76, 1), (74, 1), (78, 2),
    (79, 1), (78, 1), (76, 1), (74, 1), (71, 3), (0, 1),
    (69, 1), (74, 1), (78, 1), (81, 1), (78, 2), (74, 2),
    (76, 3), (78, 1), (76, 1), (73, 1), (69, 2),
    (71, 1), (74, 1), (78, 2), (78, 1), (76, 1), (74, 2),
    (74, 1), (79, 1), (83, 2), (81, 1), (79, 1), (74, 2),
    (73, 1), (76, 1), (79, 1), (81, 1), (79, 1), (78, 1), (76, 2),
    (74, 4), (0, 2), (78, 1), (79, 1),
    (83, 2), (81, 1), (79, 1), (74, 2), (79, 2),
    (81, 2), (79, 1), (78, 1), (74, 4),
    (79, 1), (78, 1), (76, 1), (74, 1), (73, 1), (70, 1), (69, 1), (73, 1),
    (74, 5), (0, 3),
)
_D, _G, _A, _BM = (38, 57, 62, 66), (43, 59, 62, 67), (45, 57, 61, 67), (47, 59, 62, 66)
_CHORDS = (_D, _G, _D, _A, _BM, _G, _A, _D, _G, _D, _A, _D)


def _pluck(midi, dur, soft, rng):
    """Karplus-Strong string, computed one period at a time."""
    period = RATE / (440.0 * 2 ** ((midi - 69) / 12))
    size = max(2, int(period))
    ring = [rng.random() * 2 - 1 for _ in range(size)]
    for _ in range(soft):             # soften the pick
        ring = [(ring[i - 1] + ring[i]) * 0.5 for i in range(size)]
    mean = sum(ring) / size
    ring = [s - mean for s in ring]
    keep = 0.5 * 0.001 ** (period / RATE / (dur * 1.3))
    step = (size + 0.5) / period        # the averaging adds half a sample
    n = int(dur * RATE)
    need, raw, last = int(n * step) + 2, [], 0.0
    while len(raw) < need:
        raw += ring
        shifted = [last] + ring[:-1]
        last = ring[-1]
        ring = [(a + b) * keep for a, b in zip(ring, shifted)]
        if len(raw) % 4096 < size:
            time.sleep(0.0005)
    out = []
    for i in range(n):                  # resample to the exact pitch
        x = i * step
        j = int(x)
        a = raw[j]
        out.append(a + (raw[j + 1] - a) * (x - j))
    top = max(max(out), -min(out)) or 1.0
    attack, fade = 50, int(0.08 * RATE)
    out = [s / top for s in out]
    for i in range(attack):
        out[i] *= i / attack
    for i in range(fade):
        out[-1 - i] *= i / fade
    return out


def _score():
    """Yield (time in eighths, midi, seconds, softness, level)."""
    at = 0
    for note, length in _MELODY:
        if note:
            late = 0.04 if at % 2 else 0.0      # a slight lilt
            level = 0.62 if at % 8 == 0 else 0.52
            yield at + late, note, 1.3, 5, level
            yield at + late + 0.05, note - 12, 1.3, 5, level * 0.4
            if length >= 3:                     # gentle bouzouki tremolo
                for k in range(2, length * 2):
                    yield at + k * 0.5, note, 1.3, 5, 0.3 * (1 - k / (length * 2.6))
        at += length
    for bar, (bass, *chord) in enumerate(_CHORDS):
        yield bar * 8, bass, 1.8, 40, 0.6
        yield bar * 8 + 4, bass + 7 if bass < 43 else bass - 5, 1.6, 40, 0.45
        for beat in (2, 6, 7):
            for i, note in enumerate(chord):
                yield bar * 8 + beat + i * 0.06, note, 0.9, 14, 0.2 if beat != 7 else 0.12


def _render_music():
    """Mono float samples; note tails wrap round, so the loop is seamless."""
    rng = random.Random(1978)
    total = int(sum(length for _, length in _MELODY) * _EIGHTH * RATE)
    mix, cache = [0.0] * total, {}
    for at, midi, dur, soft, level in _score():
        key = midi, dur, soft
        if key not in cache:
            cache[key] = _pluck(midi, dur, soft, rng)
        note, pos, i = cache[key], int(at * _EIGHTH * RATE) % total, 0
        while i < len(note):
            n = min(2048, len(note) - i, total - pos)
            mix[pos:pos + n] = [a + b * level for a, b in
                                zip(mix[pos:pos + n], note[i:i + n])]
            i += n
            pos = (pos + n) % total
            time.sleep(0.0002)          # let the game draw its frames
    # Faint waves: soft noise swelling to and from silence, so it loops too.
    low = low2 = 0.0
    swell = 4 * math.pi / total         # four swells in the loop
    for i in range(total):
        low += (rng.random() * 2 - 1 - low) * 0.09
        low2 += (low - low2) * 0.2
        mix[i] += low2 * 0.45 * math.sin(i * swell) ** 2
        if not i % 2048:
            time.sleep(0.0002)
    # Round off the pick attacks so the tune is even at a low volume.
    drive = 1.8 / (max(max(mix), -min(mix)) or 1.0)
    for start in range(0, total, 2048):
        mix[start:start + 2048] = [math.tanh(s * drive) for s in mix[start:start + 2048]]
        time.sleep(0.0002)
    return mix, MUSIC_PEAK


# ----------------------------------------------------------------- output
_FORMATS = {                            # mixer size -> typecode, scale, offset
    -16: ("h", 32767, 0), 16: ("H", 32767, 32768),
    -8: ("b", 127, 0), 8: ("B", 127, 128),
    32: ("f", 1.0, None), -32: ("f", 1.0, None),    # pygame reports float as -32
}


def _encode(samples, fmt, gain=1.0, loop=False, polite=False):
    """Mono floats at RATE -> bytes in the mixer's own format."""
    rate, size, channels = fmt
    code, scale, offset = _FORMATS[size]
    scale *= gain
    count = len(samples)
    out_n = int(count * rate / RATE)
    step = count / max(1, out_n)
    padded = samples + [samples[0] if loop else 0.0]
    mono = array.array(code)
    for start in range(0, out_n, 2048):
        stop = min(out_n, start + 2048)
        if rate == RATE:
            part = padded[start:stop]
        else:
            part = []
            for i in range(start, stop):
                x = i * step
                j = int(x)
                part.append(padded[j] + (padded[j + 1] - padded[j]) * (x - j))
        if offset is None:
            mono.extend([s * scale for s in part])
        else:
            mono.extend([round(s * scale) + offset for s in part])
        if polite:
            time.sleep(0.0002)
    if channels == 1:
        return mono.tobytes()
    frames = array.array(code, bytes(mono.itemsize * len(mono) * channels))
    for c in range(channels):
        frames[c::channels] = mono
    return frames.tobytes()


def _mixer_open():
    """Using a Sound after mixer.quit() can crash SDL_mixer outright."""
    return bool(pygame.mixer.get_init())


class Sound:
    def __init__(self):
        self.muted = False
        self._sounds = {}
        self._last = {}
        self._fmt = None
        self._music = None
        self._channel = None
        self._want_music = False
        self._playing = False
        self._thread = None
        self._lock = threading.RLock()
        try:
            mixer = pygame.mixer
            if not mixer.get_init():
                # allowedchanges=0: SDL converts if the device differs.
                mixer.init(RATE, -16, 2, 512, allowedchanges=0)
            fmt = mixer.get_init()
            if not fmt or fmt[1] not in _FORMATS:
                return
            mixer.set_num_channels(max(16, mixer.get_num_channels()))
            mixer.set_reserved(1)       # channel 0 belongs to the music
            self._channel = mixer.Channel(0)
            for name, peak, buf in _effects():
                self._sounds[name] = mixer.Sound(
                    buffer=_encode(_finish(buf, peak), fmt))
            self._fmt = fmt
        except Exception:
            pass

    def play(self, name):
        try:
            sound = self._sounds.get(name)
            now = time.monotonic()
            # Identical sounds in one frame would only stack up and distort.
            if self.muted or sound is None or not _mixer_open():
                return
            if now - self._last.get(name, -1) < 0.04:
                return
            self._last[name] = now
            sound.play()
        except Exception:
            pass

    def set_muted(self, muted):
        with self._lock:
            self.muted = bool(muted)
            try:
                if not _mixer_open():
                    return
                if self.muted:
                    for sound in self._sounds.values():
                        sound.stop()
                if self._music:
                    self._music.set_volume(0.0 if self.muted else 1.0)
            except Exception:
                pass

    def start_music(self):
        with self._lock:
            self._want_music = True
            try:
                if self._fmt is None or not _mixer_open():
                    return
                if self._music:
                    self._begin()
                elif self._thread is None:
                    self._thread = threading.Thread(
                        target=self._prepare, name="music", daemon=True)
                    self._thread.start()
            except Exception:
                pass

    def stop_music(self):
        with self._lock:
            self._want_music = False
            self._playing = False
            try:
                if self._music and _mixer_open():
                    self._music.fadeout(300)
            except Exception:
                pass

    def _begin(self):
        # Called with the lock held. Replaces a tune that is still fading out.
        if self._playing:
            return
        self._music.set_volume(0.0 if self.muted else 1.0)
        self._channel.play(self._music, loops=-1, fade_ms=600)
        self._playing = True

    def _prepare(self):
        try:
            mix, gain = _render_music()
            data = _encode(mix, self._fmt, gain, loop=True, polite=True)
            with self._lock:
                if not _mixer_open():
                    return
                self._music = pygame.mixer.Sound(buffer=data)
                if self._want_music:
                    self._begin()
        except Exception:
            pass
