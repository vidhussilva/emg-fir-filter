"""Checks on the stimulus generators."""

import numpy as np
import pytest

from model import signals, spec
from model.design import design_float, quantise


def test_generators_stay_in_int16_range():
    for x in (
        signals.log_sweep(),
        signals.random_uniform(1000),
        signals.synthetic_emg()["emg"],
        signals.step(10),
        signals.impulse(10),
    ):
        assert x.min() >= signals.FULL_SCALE_NEG and x.max() <= signals.FULL_SCALE_POS


def test_synthetic_emg_is_reproducible():
    a, b = signals.synthetic_emg(), signals.synthetic_emg()
    assert np.array_equal(a["emg"], b["emg"])


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="Vidhu to write")
def test_worst_case_input_reaches_the_accumulator_bound():
    # When worst_case_input is written, this test starts passing and strict=True turns
    # that into a failure, as a reminder to delete the xfail marker above.
    q = quantise(design_float())
    x = signals.worst_case_input(q.ints)
    assert len(x) == spec.NUM_TAPS
    acc = np.convolve(x, q.ints)[spec.NUM_TAPS - 1]
    pos, neg = q.ints[q.ints > 0].sum(), -q.ints[q.ints < 0].sum()
    assert acc == pos * signals.FULL_SCALE_POS + neg * -signals.FULL_SCALE_NEG
