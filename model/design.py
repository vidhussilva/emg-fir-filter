"""Coefficient design and quantisation.

The filter is a windowed-sinc band-pass (scipy.signal.firwin with a Kaiser window). A
window design was chosen over Parks-McClellan (remez) and least squares (firls) because both
behaved badly at this length. The 20 Hz edge is a very narrow transition relative to the
sample rate; remez did not converge for several band layouts, and firls put a large gain
peak in the unconstrained 450-550 Hz transition band, which would eat fixed-point headroom.
docs/design-proposal.md has the numbers. A window design is also easy to explain: an ideal
brick-wall response, truncated and smoothed.
"""

from dataclasses import dataclass

import numpy as np
from scipy import signal

from model import spec


def design_float(
    num_taps: int = spec.NUM_TAPS,
    beta: float = spec.WINDOW_BETA,
    cutoffs_hz: tuple[float, float] = spec.CUTOFF_HZ,
) -> np.ndarray:
    """Return the floating-point coefficients: symmetric, zero DC gain.

    The arguments default to the chosen design in spec.py; search_length.py overrides them.
    """
    h = signal.firwin(
        num_taps,
        cutoffs_hz,
        pass_zero=False,
        window=("kaiser", beta),
        fs=spec.SAMPLE_RATE_HZ,
    )
    # At this length the windowed design only attenuates DC by about 18 dB, which lets
    # electrode offset and slow drift leak through. Subtracting a scaled copy of the window
    # forces the coefficient sum (the DC gain) to zero. The window is symmetric, so the
    # result is still linear phase. The cost is a slightly steeper roll-off below 20 Hz.
    win = signal.windows.kaiser(num_taps, beta)
    return h - h.sum() * win / win.sum()


@dataclass(frozen=True)
class QuantisedCoefficients:
    """Integer coefficients. The real value of tap k is ints[k] / 2**frac_bits."""

    ints: np.ndarray  # int64 array, each value fits in spec.COEF_WIDTH signed bits
    frac_bits: int

    @property
    def values(self) -> np.ndarray:
        return self.ints / 2.0**self.frac_bits


def coef_frac_bits(h: np.ndarray, width: int = spec.COEF_WIDTH) -> int:
    """Pick the most fractional bits that still fit the largest coefficient in `width` bits.

    Q1.17 (17 fractional bits) would cover [-1, 1). Our largest tap is about 0.46, so the top
    bit would never be used; shifting the scale by one gives an extra bit of precision. This
    is the same as saying the coefficients are stored as Q0.18 with the sign bit included.
    """
    max_int = 2 ** (width - 1) - 1
    frac = width - 1
    while np.max(np.abs(np.round(h * 2.0 ** (frac + 1)))) <= max_int:
        frac += 1
    while np.max(np.abs(np.round(h * 2.0**frac))) > max_int:
        frac -= 1
    return frac


def quantise(h: np.ndarray, width: int = spec.COEF_WIDTH) -> QuantisedCoefficients:
    """Round to `width`-bit integers, keeping symmetry and an exact zero DC gain."""
    frac = coef_frac_bits(h, width)
    ints = np.round(h * 2.0**frac).astype(np.int64)
    # Rounding each tap separately leaves the integer sum a few counts away from zero.
    # Absorbing that into the centre tap restores an exact zero at DC in hardware without
    # breaking symmetry (the centre tap has no mirror partner).
    mid = len(ints) // 2
    ints[mid] -= ints.sum()
    limit = 2 ** (width - 1)
    if np.any(ints >= limit) or np.any(ints < -limit):
        raise ValueError("centre-tap correction pushed a coefficient out of range")
    return QuantisedCoefficients(ints=ints, frac_bits=frac)


def frequency_response(h: np.ndarray, num_points: int = 20001):
    """Return (freq_hz, magnitude_db) on a uniform grid from 0 to Nyquist."""
    freqs = np.linspace(0.0, spec.SAMPLE_RATE_HZ / 2, num_points)
    _, resp = signal.freqz(h, worN=freqs, fs=spec.SAMPLE_RATE_HZ)
    return freqs, 20 * np.log10(np.abs(resp) + 1e-15)


def response_metrics(h: np.ndarray) -> dict:
    """Headline numbers used in the design proposal, the report and the tests."""
    freqs, mag = frequency_response(h)

    def gain_at(f):
        return float(mag[np.argmin(np.abs(freqs - f))])

    # Ripple is measured over 30-400 Hz, where the response should be flat. The -3 dB
    # points describe what happens at the 20 Hz and 450 Hz edges.
    flat = (freqs >= 30) & (freqs <= 400)
    above_3db = mag >= -3.0
    lower_3db = float(freqs[above_3db & (freqs < 200)][0])
    upper_3db = float(freqs[above_3db & (freqs > 200)][-1])
    return {
        "ripple_30_400_db": float(np.ptp(mag[flat])),
        "lower_3db_hz": lower_3db,
        "upper_3db_hz": upper_3db,
        "gain_5hz_db": gain_at(5.0),
        "gain_10hz_db": gain_at(10.0),
        "gain_20hz_db": gain_at(20.0),
        "gain_450hz_db": gain_at(450.0),
        "stopband_550_atten_db": float(-mag[freqs >= 550].max()),
        "peak_gain_db": float(mag.max()),
        "dc_gain": float(np.sum(h)),
        "sum_abs": float(np.sum(np.abs(h))),
    }
