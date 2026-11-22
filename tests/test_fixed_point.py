"""Checks on the bit-accurate model: rounding, saturation, causality and error vs float."""

import numpy as np
import pytest

from model import signals, spec
from model.design import design_float, quantise
from model.fixed_point import (
    StreamingFilter,
    accumulator_width,
    filter_block,
    filter_float,
    round_shift,
    saturate,
)


@pytest.fixture(scope="module")
def h():
    return design_float()


@pytest.fixture(scope="module")
def q(h):
    return quantise(h)


def test_round_shift_rounds_half_up():
    vals = np.array([5, 6, 7, -5, -6, -7, 4, -4], dtype=np.int64)  # divide by 4
    # 1.25->1, 1.5->2, 1.75->2, -1.25->-1, -1.5->-1 (tie goes up), -1.75->-2, 1->1, -1->-1
    assert list(round_shift(vals, 2)) == [1, 2, 2, -1, -1, -2, 1, -1]


def test_saturate_clamps_instead_of_wrapping():
    vals = np.array([40000, -40000, 32767, -32768, 0], dtype=np.int64)
    assert list(saturate(vals, 16)) == [32767, -32768, 32767, -32768, 0]


def test_streaming_model_matches_block_model_bit_for_bit(q):
    x = signals.random_uniform(2000, seed=7)
    sf = StreamingFilter(q)
    streamed = np.array([sf.push(s) for s in x])
    assert np.array_equal(streamed, filter_block(x, q))


def test_output_depends_only_on_past_and_present_inputs(q):
    # Changing future samples must not change earlier outputs (no look-ahead).
    x = signals.random_uniform(600, seed=3)
    y = filter_block(x, q)
    x2 = x.copy()
    x2[400:] = signals.random_uniform(200, seed=4)
    assert np.array_equal(filter_block(x2, q)[:400], y[:400])


def test_impulse_response_is_the_rounded_coefficients(q):
    # A one-LSB-at-2**k impulse lines the output up with the coefficient integers.
    shift = 15 + q.frac_bits - 15
    amp = 2**14
    y = filter_block(signals.impulse(spec.NUM_TAPS + 5, amplitude=amp), q)
    expected = round_shift(q.ints * amp, shift)
    assert np.array_equal(y[: spec.NUM_TAPS], expected)
    assert np.all(y[spec.NUM_TAPS :] == 0)


def test_constant_input_settles_to_exactly_zero(q):
    for level in (signals.FULL_SCALE_POS, signals.FULL_SCALE_NEG, 1234):
        y = filter_block(np.full(400, level, dtype=np.int64), q)
        assert np.all(y[spec.NUM_TAPS - 1 :] == 0)


def test_reset_clears_the_history(q):
    x = signals.random_uniform(500, seed=5)
    sf = StreamingFilter(q)
    for s in x[:250]:
        sf.push(s)
    sf.reset()
    after = np.array([sf.push(s) for s in x[250:]])
    assert np.array_equal(after, filter_block(x[250:], q))


def test_accumulator_width_bound_holds_on_random_and_full_scale_input(q):
    width = accumulator_width(q)
    lo, hi = -(2 ** (width - 1)), 2 ** (width - 1) - 1
    for x in (
        signals.random_uniform(5000, seed=6),
        np.tile([signals.FULL_SCALE_POS, signals.FULL_SCALE_NEG], 300),
    ):
        acc = np.convolve(np.asarray(x, dtype=np.int64), q.ints)
        assert acc.min() >= lo and acc.max() <= hi


def test_accumulator_fits_the_dsp48_p_register(q):
    assert accumulator_width(q) <= 48


@pytest.mark.parametrize("name", ["sweep", "emg", "random_half_scale"])
def test_fixed_point_error_against_float_is_within_two_lsb(h, q, name):
    if name == "sweep":
        x = signals.log_sweep()
    elif name == "emg":
        x = signals.synthetic_emg()["emg"]
    else:
        x = signals.random_uniform(10000, seed=8) // 4  # small enough not to saturate
    err = filter_block(x, q) - filter_float(x, h)
    assert np.max(np.abs(err)) < 2.0
