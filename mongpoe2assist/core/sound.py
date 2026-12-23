"""A short chime for valuable finds. It is made here, so no sound file has to be shipped."""
import io
import wave
import winsound

import numpy as np

from . import paths

RATE = 44100


def _make():
    t = np.arange(int(.55 * RATE)) / RATE
    out = np.zeros(len(t))
    for start, high in (0, 988), (.11, 1319):
        n = np.clip(t - start, 0, None)
        out += (t >= start) * np.exp(-9 * n) * np.minimum(1, 200 * n) * (np.sin(2 * np.pi * high * n) + .3 * np.sin(4 * np.pi * high * n))
    raw = (out / np.abs(out).max() * .35 * 32767).astype('<i2')
    f = io.BytesIO()
    with wave.open(f, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(raw.tobytes())
    return f.getvalue()


def chime():
    """Play it without waiting for the end. A computer without sound is no reason to fail."""
    f = paths.data('chime.wav')
    try:
        if not f.exists():
            paths.save(f, _make())
        winsound.PlaySound(str(f), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except (OSError, RuntimeError):
        pass
