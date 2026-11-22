"""Test signals, as int64 arrays of Q1.15 samples in the int16 range.

All generators are deterministic (fixed seeds) so the expected outputs are reproducible.
"""

import numpy as np
from scipy import signal

from model import spec

FULL_SCALE_POS = 2 ** (spec.INPUT_WIDTH - 1) - 1  # 32767
FULL_SCALE_NEG = -(2 ** (spec.INPUT_WIDTH - 1))  # -32768


def _to_q15(x: np.ndarray) -> np.ndarray:
    """Convert floats in [-1, 1) to Q1.15 integers, clamping anything out of range."""
    return np.clip(np.round(x * 2**15), FULL_SCALE_NEG, FULL_SCALE_POS).astype(np.int64)


def impulse(length: int, amplitude: int = FULL_SCALE_POS) -> np.ndarray:
    x = np.zeros(length, dtype=np.int64)
    x[0] = amplitude
    return x


def step(length: int, amplitude: int = FULL_SCALE_POS // 2) -> np.ndarray:
    return np.full(length, amplitude, dtype=np.int64)


def sine(freq_hz: float, length: int, amplitude: float = 0.5) -> np.ndarray:
    t = np.arange(length) / spec.SAMPLE_RATE_HZ
    return _to_q15(amplitude * np.sin(2 * np.pi * freq_hz * t))


def log_sweep(
    f_start: float = 1.0, f_end: float = 950.0, seconds: float = 10.0, amplitude: float = 0.5
) -> np.ndarray:
    """Logarithmic chirp, so each octave gets the same time (the low band is the hard part)."""
    t = np.arange(int(seconds * spec.SAMPLE_RATE_HZ)) / spec.SAMPLE_RATE_HZ
    return _to_q15(amplitude * signal.chirp(t, f_start, seconds, f_end, method="logarithmic"))


def random_uniform(length: int, seed: int = 1) -> np.ndarray:
    """Every 16-bit code equally likely, including both full-scale values."""
    rng = np.random.default_rng(seed)
    return rng.integers(FULL_SCALE_NEG, FULL_SCALE_POS + 1, size=length, dtype=np.int64)


def synthetic_emg(seconds: float = 6.0, seed: int = 2) -> dict[str, np.ndarray]:
    """A rough surface-EMG recording with the usual contaminants.

    Muscle activity is modelled as Gaussian noise band-limited to 20-450 Hz, switched on in
    bursts (contractions) with smooth on/off ramps. On top of that: 50 Hz mains pickup and a
    slow baseline wander with an electrode offset. This is not physiologically exact, but it
    has the features that matter for testing the filter.

    Returns the composite signal and each component separately (all Q1.15).
    """
    fs = spec.SAMPLE_RATE_HZ
    n = int(seconds * fs)
    t = np.arange(n) / fs
    rng = np.random.default_rng(seed)

    # Band-limited noise. sosfiltfilt is zero-phase and non-causal, which is fine here:
    # it only shapes the stimulus offline, it is not part of the filter under test.
    sos = signal.butter(4, spec.PASS_BAND_HZ, btype="bandpass", fs=fs, output="sos")
    noise = signal.sosfiltfilt(sos, rng.standard_normal(n))
    noise /= np.std(noise)

    # Three contractions of different lengths, each with 100 ms raised-cosine ramps.
    envelope = np.zeros(n)
    ramp = int(0.1 * fs)
    for start_s, length_s in [(0.5, 1.0), (2.2, 1.5), (4.3, 0.8)]:
        a, b = int(start_s * fs), int((start_s + length_s) * fs)
        envelope[a:b] = 1.0
        rise = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, ramp))
        envelope[a : a + ramp] = rise
        envelope[b - ramp : b] = rise[::-1]

    muscle = 0.12 * noise * (0.05 + 0.95 * envelope)  # small resting activity between bursts
    mains = 0.05 * np.sin(2 * np.pi * 50.0 * t)
    drift = 0.15 + 0.2 * np.sin(2 * np.pi * 0.3 * t)  # offset plus slow wander

    return {
        "emg": _to_q15(muscle + mains + drift),
        "muscle": _to_q15(muscle),
        "mains": _to_q15(mains),
        "drift": _to_q15(drift),
    }


def worst_case_input(coef_ints: np.ndarray) -> np.ndarray:
    """Input that drives the accumulator to its largest possible magnitude.

    TODO (Vidhu): write this one yourself. Return an int64 array the same length as
    coef_ints. Once the whole array has been shifted into the filter, the output sample
    should be the largest positive value the accumulator can ever reach.

    Hints: the output at time n is sum over k of c[k] * x[n - k]. Think about which sample
    lines up with which coefficient at the moment the last sample arrives, and what value
    each sample should take to make every term in the sum positive. Use FULL_SCALE_POS and
    FULL_SCALE_NEG. tests/test_signals.py checks your answer.
    """
    raise NotImplementedError
