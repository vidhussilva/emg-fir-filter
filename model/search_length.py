"""Find the shortest filter that meets the response targets with margin.

Run with:  uv run python -m model.search_length

For each odd length it tries a grid of Kaiser betas and cutoffs, quantises the result and
checks it against TARGETS tightened by MARGIN. Designing to the bare limits would leave the
filter one rounding change away from failing a requirement, so the margin is deliberate.
It prints the best candidate (largest stop-band attenuation) for the first few lengths that
pass. This takes about 20 seconds.
"""

import numpy as np

from model.design import design_float, quantise, response_metrics

# The response targets (the requirements in Phase 2 will use the same numbers).
TARGETS = {
    "max_ripple_30_400_db": 0.5,
    "lower_3db_hz": (18.0, 22.0),
    "upper_3db_hz": (450.0, 490.0),
    "max_gain_5hz_db": -20.0,
    "min_stopband_550_atten_db": 50.0,
}

# Extra room demanded of the design over the targets above.
MARGIN = {"ripple_db": 0.2, "lower_3db_hz": 0.5, "stopband_db": 5.0}


def passes(m: dict) -> bool:
    lo3 = TARGETS["lower_3db_hz"]
    up3 = TARGETS["upper_3db_hz"]
    return (
        m["ripple_30_400_db"] <= TARGETS["max_ripple_30_400_db"] - MARGIN["ripple_db"]
        and lo3[0] + MARGIN["lower_3db_hz"] <= m["lower_3db_hz"] <= lo3[1] - MARGIN["lower_3db_hz"]
        and up3[0] <= m["upper_3db_hz"] <= up3[1]
        and m["gain_5hz_db"] <= TARGETS["max_gain_5hz_db"]
        and m["stopband_550_atten_db"]
        >= TARGETS["min_stopband_550_atten_db"] + MARGIN["stopband_db"]
        and m["peak_gain_db"] < 0.1
    )


def main(lengths=range(91, 153, 2), show=4):
    found = 0
    for n in lengths:
        best = None
        for beta in np.arange(2.5, 6.01, 0.5):
            for lo in np.arange(8.0, 18.1, 1.0):
                for hi in (470.0, 480.0, 490.0):
                    q = quantise(design_float(n, float(beta), (float(lo), hi)))
                    m = response_metrics(q.values)
                    if passes(m) and (
                        best is None
                        or m["stopband_550_atten_db"] > best[1]["stopband_550_atten_db"]
                    ):
                        best = ((float(beta), float(lo), hi), m)
        if best:
            (beta, lo, hi), m = best
            print(
                f"{n} taps: beta {beta:g}, cutoffs {lo:g}/{hi:g} Hz -> "
                f"ripple {m['ripple_30_400_db']:.2f} dB, "
                f"-3 dB at {m['lower_3db_hz']:.1f}/{m['upper_3db_hz']:.1f} Hz, "
                f"5 Hz {m['gain_5hz_db']:.1f} dB, stop band {m['stopband_550_atten_db']:.1f} dB"
            )
            found += 1
            if found == show:
                return


if __name__ == "__main__":
    main()
