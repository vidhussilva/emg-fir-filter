# Phase 1: defaults and filter design proposal

This is the proposal to review before any VHDL is written. The numbers quoted here come from
`reports/phase1/summary.md`, which `uv run python -m model.report` regenerates.

## The defaults from the brief

| Default | Verdict | Notes |
|---|---|---|
| 2 kHz sample rate | Keep | Nyquist is 1 kHz, which leaves room for the upper transition band above 450 Hz. |
| 20-450 Hz pass band | Keep, but as -3 dB points | A response that is flat all the way down to 20 Hz is not possible at a length the device can fit. See below. |
| 16-bit Q1.15 input | Keep | |
| 18-bit coefficients | Keep | Stored with 18 fractional bits, not 17, because every coefficient is below 0.5. That gains one bit of precision for free. |
| Accumulator with guard bits | Keep | 36 bits is provably enough. The DSP48E1 accumulator is 48 bits, so there is plenty of margin. |
| Round and saturate to 16 bits | Keep | Round half up (add half an LSB, then truncate). Saturation is needed because the worst-case gain is 2.45x full scale. |
| 100 MHz clock, one-cycle sample strobe | Keep | The strobe is simply `tvalid` being high for one cycle per sample. |
| AXI4-Stream style interface | Keep | The parallel filter can hold `tready` high permanently. The time-multiplexed one has to drop it while it is busy. |
| Symmetric filter with pre-adder | Keep | The 17-bit sum of two samples goes into the DSP48E1's 25-bit A/D pre-adder path and the coefficient into the 18-bit B port. |
| xc7a35tcpg236-1 | Keep | Listed for the free Standard edition in AMD's UG973 release notes (checked against the 2025.2 version). It has 90 DSP48E1 slices. |

## The filter

151 taps, Kaiser window with beta 5, cutoffs at 14 and 480 Hz, with the DC gain forced to
exactly zero.

| Measure | Value |
|---|---|
| -3 dB points | 19.7 Hz and 474.7 Hz |
| Ripple, 30-400 Hz | 0.331 dB |
| Gain at 5 / 10 / 20 Hz | -22.9 / -11.7 / -2.84 dB |
| Attenuation above 550 Hz | 63.5 dB |
| DC gain | exactly 0 |
| Group delay | 75 samples (37.5 ms) |
| Multipliers with pre-adder | 76 of the 90 DSP slices |

### Why the low edge decides everything

The 20 Hz edge is only 1% of the sample rate. A linear-phase FIR's transition width shrinks
roughly in proportion to 1/N, so a sharp edge there needs a very long filter. Getting a flat
pass band from 20 Hz with 40 dB of rejection below 10 Hz would take about 450 taps
(`scipy.signal.kaiserord(40, 10 / 1000)` gives 448).

The parallel architecture caps the length. With the pre-adder, N taps need (N + 1) / 2
multipliers, and the device has 90. So N is at most 179, and 151 leaves some headroom for
anything else the synthesis tool decides to put in a DSP slice. At that length the
realistic choice is to treat 20 Hz as the -3 dB point, which is how analogue EMG filters
are usually specified anyway (a Butterworth 20-450 Hz band-pass is -3 dB at both edges).

### Forcing DC to zero

The plain windowed design only attenuates DC by about 18 dB, so an electrode offset would
leak straight through. Subtracting a scaled copy of the window from the coefficients makes
their sum exactly zero, which is the same as a zero at DC. After quantisation the integer
coefficients are re-balanced by adjusting the centre tap. That keeps the coefficients
symmetric and gives a hardware filter whose output is exactly zero for any constant input.
There is a test for this.

### What I tried and rejected

- **Parks-McClellan (`remez`)** gave unusable results. With some band layouts the
  coefficients came out in the hundreds or thousands, a sign it had not converged. The
  layouts that did behave only reached 30-46 dB of stop-band rejection with 2-5 dB of
  pass-band ripple at 151-201 taps.
- **Least squares (`firls`)** ran, but at 151 taps its response peaked at +37.5 dB near
  498 Hz, inside the unconstrained 450-550 Hz transition band. Least squares only controls
  the bands you give it. A peak like that means huge intermediate values in fixed point,
  and some coefficients came out larger than 3.
- **An IIR filter** (for example a 4th-order Butterworth band-pass, which is four biquad
  sections) would need around 20 multipliers, not 76. It was ruled out because the brief asks for linear phase, and because feedback
  makes fixed-point stability and limit cycles a real concern. This is worth being ready to
  discuss in an interview, because it is the obvious question.

## Fixed point, stage by stage

| Stage | Format | Width |
|---|---|---|
| Input sample | Q1.15 | 16 |
| Pre-adder output (x[n-k] + x[n-150+k]) | Q2.15 | 17 |
| Coefficient | 18 fractional bits, signed | 18 |
| Product | 33 fractional bits | 35 |
| Accumulator | 33 fractional bits | 36 needed, 48 available in the DSP48E1 |
| Output | Q1.15, rounded and saturated | 16 |

The accumulator bound uses the sum of absolute coefficient values: no partial sum can exceed
`sum(|c|) * 32768`, about 2.1 x 10^10. That is below 2^35, so 36 signed bits (sign plus
35) are enough. The naive bound
(one product's width plus log2 of 76 products) gives 42 bits. The difference comes from most
coefficients being small.

## Error against floating point

The largest difference between the fixed-point model and the floating-point filter is 1.07
output LSBs on the log sweep, with an RMS of 0.34 LSB. Splitting it up on the same sweep:
output rounding contributes at most 0.5 LSB and coefficient quantisation at most 0.68 LSB.

## Things the design does not do

- 50 Hz mains interference sits inside the pass band, so it passes straight through. You can
  see it in `reports/phase1/synthetic_emg.png` between the bursts. A notch filter is a
  separate stage and a good candidate for the "next steps" list.
- The synthetic EMG is a stand-in for real recordings. If we want a public dataset later, its
  licence needs checking before any of it goes in the repo.
