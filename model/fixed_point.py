"""Bit-accurate fixed-point model of the filter, plus the floating-point reference.

The hardware works on integers, so this model does too. Samples are 16-bit two's complement
integers that represent value / 2**15 (Q1.15). Coefficients are integers that represent
value / 2**frac_bits (see design.quantise).

Inside the filter nothing is rounded: every product and every partial sum is kept at full
width, which is why the accumulator needs guard bits. The only rounding happens once, at the
output, followed by saturation to 16 bits. Because the arithmetic before that point is exact
integer arithmetic, the order of the additions does not matter, and both hardware
architectures (parallel and time-multiplexed) must produce exactly the same output as this
model.
"""

import math

import numpy as np
from scipy import signal

from model import spec
from model.design import QuantisedCoefficients

INPUT_FRAC_BITS = spec.INPUT_WIDTH - 1  # Q1.15
OUTPUT_FRAC_BITS = spec.OUTPUT_WIDTH - 1


def saturate(values: np.ndarray, width: int) -> np.ndarray:
    """Clamp to the range of a `width`-bit signed integer instead of wrapping around."""
    lo, hi = -(2 ** (width - 1)), 2 ** (width - 1) - 1
    return np.clip(values, lo, hi)


def round_shift(acc: np.ndarray, shift: int) -> np.ndarray:
    """Divide by 2**shift, rounding to nearest with ties going up (towards +infinity).

    In hardware this is "add half an LSB, then drop the low bits", which costs one adder
    (or nothing, if the half-LSB constant is preloaded into the DSP48 accumulator).
    numpy's >> on signed integers is an arithmetic shift, the same as VHDL shift_right on
    a signed value, so it rounds towards -infinity before the +half correction.
    """
    if shift <= 0:
        return acc << -shift
    return (acc + (1 << (shift - 1))) >> shift


def accumulator_width(coefs: QuantisedCoefficients) -> int:
    """Smallest signed width that can hold any partial or final sum without overflow.

    The worst case is every sample at full scale with the sign of its coefficient, so
    |sum| <= sum(|c_k|) * 2**15. Any partial sum covers a subset of the taps, so it obeys the
    same bound. This is tighter than the naive bound (product width + log2(number of taps))
    because most coefficients are small.
    """
    max_abs_sample = 2 ** (spec.INPUT_WIDTH - 1)  # -32768 has the largest magnitude
    bound = int(np.sum(np.abs(coefs.ints))) * max_abs_sample
    # A signed integer of width w covers [-2**(w-1), 2**(w-1) - 1].
    return math.ceil(math.log2(bound + 1)) + 1


def filter_block(x: np.ndarray, coefs: QuantisedCoefficients) -> np.ndarray:
    """Filter a whole block of int16-range samples, starting from an all-zero history.

    Output sample n depends only on x[0..n], so this is causal, like the hardware.
    """
    x = np.asarray(x, dtype=np.int64)
    # np.convolve on int64 is exact integer arithmetic; the largest partial sum here is
    # around 2**36, far from the int64 limit.
    acc = np.convolve(x, coefs.ints)[: len(x)]
    shift = INPUT_FRAC_BITS + coefs.frac_bits - OUTPUT_FRAC_BITS
    return saturate(round_shift(acc, shift), spec.OUTPUT_WIDTH)


class StreamingFilter:
    """Sample-by-sample version of filter_block, shaped like the hardware.

    It keeps a delay line, accepts one sample per call and can be reset part-way through a
    stream. The cocotb tests will drive the VHDL the same way, which makes it easy to model
    gaps in tvalid (just don't call push) and mid-stream resets.

    It also uses the pre-adder structure: for a symmetric filter, x[n-k] and x[n-(N-1-k)]
    share a coefficient, so they are added first and multiplied once.
    """

    def __init__(self, coefs: QuantisedCoefficients):
        self.coefs = coefs
        self.num_taps = len(coefs.ints)
        self.shift = INPUT_FRAC_BITS + coefs.frac_bits - OUTPUT_FRAC_BITS
        self.reset()

    def reset(self) -> None:
        self.delay = [0] * self.num_taps  # delay[k] holds x[n-k]

    def push(self, sample: int) -> int:
        self.delay = [int(sample)] + self.delay[:-1]
        n = self.num_taps
        acc = 0
        for k in range(n // 2):
            pre_sum = self.delay[k] + self.delay[n - 1 - k]  # one bit wider than a sample
            acc += int(self.coefs.ints[k]) * pre_sum
        acc += int(self.coefs.ints[n // 2]) * self.delay[n // 2]  # centre tap
        out = round_shift(np.int64(acc), self.shift)
        return int(saturate(out, spec.OUTPUT_WIDTH))


def filter_float(x: np.ndarray, h: np.ndarray) -> np.ndarray:
    """Floating-point reference: same samples scaled to [-1, 1), unquantised coefficients.

    Returns the output in Q1.15 units (multiplied by 2**15) so it can be compared directly
    with the fixed-point output. No saturation, so only compare on inputs that don't clip.
    """
    xf = np.asarray(x, dtype=float) / 2**INPUT_FRAC_BITS
    return signal.lfilter(h, [1.0], xf) * 2**OUTPUT_FRAC_BITS
