"""Checks on the coefficient design: structure, quantisation and frequency response."""

import numpy as np
import pytest

from model import spec
from model.design import design_float, quantise, response_metrics


@pytest.fixture(scope="module")
def h():
    return design_float()


@pytest.fixture(scope="module")
def q(h):
    return quantise(h)


def test_length_is_odd_and_coefficients_symmetric(h, q):
    assert len(h) == spec.NUM_TAPS and spec.NUM_TAPS % 2 == 1
    np.testing.assert_allclose(h, h[::-1], atol=1e-15)
    assert np.array_equal(q.ints, q.ints[::-1])


def test_quantised_coefficients_fit_the_dsp_port(q):
    limit = 2 ** (spec.COEF_WIDTH - 1)
    assert q.ints.max() < limit and q.ints.min() >= -limit


def test_frac_bits_use_the_full_coefficient_range(q):
    # One more fractional bit would make the largest coefficient overflow.
    assert np.abs(q.ints).max() >= 2 ** (spec.COEF_WIDTH - 2)


def test_dc_gain_is_exactly_zero_after_quantisation(q):
    assert q.ints.sum() == 0


def test_parallel_version_fits_the_device_dsp_budget():
    multipliers = (spec.NUM_TAPS + 1) // 2  # pre-adder halves the count
    assert multipliers <= spec.DEVICE_DSP_SLICES


@pytest.mark.parametrize("which", ["float", "quantised"])
def test_frequency_response_meets_proposed_targets(h, q, which):
    # These limits are the proposal in docs/design-proposal.md, set a little looser than
    # the measured values so a small design tweak doesn't immediately break the test.
    # Phase 2 turns them into numbered requirements.
    m = response_metrics(h if which == "float" else q.values)
    assert m["ripple_30_400_db"] < 0.5
    assert 17.0 < m["lower_3db_hz"] < 23.0
    assert 450.0 < m["upper_3db_hz"] < 490.0
    assert m["gain_5hz_db"] < -20.0
    assert m["stopband_550_atten_db"] > 60.0
    assert m["peak_gain_db"] < 0.1


def test_quantisation_barely_moves_the_response(h, q):
    a, b = response_metrics(h), response_metrics(q.values)
    assert abs(a["ripple_30_400_db"] - b["ripple_30_400_db"]) < 0.01
    assert abs(a["stopband_550_atten_db"] - b["stopband_550_atten_db"]) < 1.0
