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
# model/search_length.py finds 119 as the shortest length that meets the response targets
# with margin. 121 costs one more multiplier and buys about 8 dB more stop-band attenuation
# (65.6 vs 57.8 dB), so that is the one used. With the pre-adder, a symmetric filter of
# N taps needs (N + 1) / 2 multipliers, so this is 61 of the 90 DSP48E1 slices on the
# xc7a35t.
NUM_TAPS = 121

# Kaiser-window design. The cutoffs are the -6 dB points of the windowed-sinc prototype.
# The low one is at 10 Hz, well below 20 Hz, because forcing the DC gain to zero (see
# design.py) steepens the low edge and pulls the -3 dB point up to about 20 Hz.
WINDOW_BETA = 4.5
CUTOFF_HZ = (10.0, 470.0)

# Fixed-point widths.
INPUT_WIDTH = 16  # Q1.15 samples, the usual ADC/word size
COEF_WIDTH = 18  # matches the DSP48E1 B port (18-bit signed)
OUTPUT_WIDTH = 16  # Q1.15 out, rounded and saturated

# Target device limit used as a design check.
DEVICE_DSP_SLICES = 90  # xc7a35t
