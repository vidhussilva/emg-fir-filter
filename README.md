# EMG FIR filter

A streaming, fixed-point band-pass FIR filter for surface EMG, written in VHDL-2008 and
checked against a Python reference model. The target is an AMD Artix-7 (xc7a35tcpg236-1),
synthesised with the free Standard edition of Vivado. There is no board, so everything here
is simulation, verification and synthesis.

Work in progress. The Python model comes first; the VHDL follows once the design is fixed.
