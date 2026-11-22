"""Design parameters for the EMG band-pass filter.

Everything else (the coefficient design, the fixed-point model, the tests and later the
generated VHDL package) reads its numbers from here, so there is one place to change them.
"""

# Sampling. Surface EMG has almost no energy above ~500 Hz, so 2 kHz gives a Nyquist
# frequency of 1 kHz with room for the filter's upper transition band.
SAMPLE_RATE_HZ = 2000.0

# The usual surface-EMG band. Below ~20 Hz is mostly motion artefact and baseline drift;
# above ~450 Hz is mostly noise.
PASS_BAND_HZ = (20.0, 450.0)

# Number of taps. Odd length with symmetric coefficients is a "type I" linear-phase FIR:
# constant group delay of (N - 1) / 2 samples and a single centre tap.
#
# The length is capped by the parallel architecture. With the pre-adder, a symmetric filter
# of N taps needs (N + 1) / 2 multipliers, and the xc7a35t has 90 DSP48E1 slices. 151 taps
# needs 76, which leaves some headroom. See docs/design-proposal.md for the trade-off.
NUM_TAPS = 151

# Kaiser-window design. The cutoffs are the -6 dB points of the windowed-sinc prototype,
# placed below and above the pass band so the band edges sit near -3 dB.
WINDOW_BETA = 5.0
CUTOFF_HZ = (14.0, 480.0)

# Fixed-point widths.
INPUT_WIDTH = 16  # Q1.15 samples, the usual ADC/word size
COEF_WIDTH = 18  # matches the DSP48E1 B port (18-bit signed)
OUTPUT_WIDTH = 16  # Q1.15 out, rounded and saturated

# Target device limit used as a design check.
DEVICE_DSP_SLICES = 90  # xc7a35t
