# Sipeed Tang Primer 25K: motor and RC board of the Cubie A7Z

[All documents](../../README.md#documents)

The FPGA half of the A7Z flight controller (flight `[SPEC-FLIGHT-13]`). The A7Z's E902 core is the SPI master.
The IMU, GPS and compass are on the E902, not here.

### `[SPEC-TP25K-01]` Device and Toolchain
* **Requirement**: Gowin GW5A-LV25MG121NES (GW5A-25A), 50 MHz oscillator on ball E2, built with OSS CAD Suite by
  `make -f hw/Makefile primer25k` and loaded with `openFPGALoader -b tangprimer25k`.
* **Requirement**: yosys runs with `-family gw5a -nolutram`, and `gowin_pack` with `--sspi_as_gpio --cpu_as_gpio`, as Apicula's
  own Primer 25K builds do. `--ready_as_gpio` frees ball E8 for the heartbeat LED.
* **Verified by**: `fpga-fit`
* **Implementation Target**: `hw/Makefile`, `hw/common/gowin_synth.tcl`

### `[SPEC-TP25K-02]` Pins
* **Requirement**: all signals are 3.3 V, on the dock's three PMOD connectors:

  | PMOD pin | J4: A7Z link | A7Z header pin | J5: outputs | J6: RC PWM |
  | :--- | :--- | :--- | :--- | :--- |
  | 1 | `CS_N` (G11) | 7 (PB0) | motor 1 (A11) | channel 1 (F5) |
  | 2 | `IO0` / MOSI (D11) | 29 (PB2) | motor 2 (E11) | channel 2 (G7) |
  | 3 | `IO1` / MISO (B11) | 31 (PB3) | motor 3 (K11) | channel 3 (H8) |
  | 4 | `SCLK` (C11) | 11 (PB1) | motor 4 (L5) | channel 4 (H5) |
  | 5 | GND | any GND | GND | GND |
  | 7 | `INT_REQ` (G10) | not assigned yet | NeoPixel (A10) | channel 5 (G5) |
  | 8 | debug 0, chip select seen (D10) | | UART TX (E10) | channel 6 (G8) |
  | 9 | debug 1, IMU stream (B10) | | UART RX (L11) | |
  | 10 | debug 2, reply waiting (C10) | | | |

* **Source**: balls and clock from Sipeed's `TangPrimer-25K-example` (`27c1737`, `pmod_led.cst`); which ball is on which PMOD pin from
  LiteX-Boards' Primer 25K dock file. The board's schematic was not read. **Check pin 1 of each PMOD on the board before wiring.**
* **Requirement**: PMOD pins 6 and 12 are the FPGA board's 3.3 V supply and are never joined to the A7Z's.
* **Requirement (reset)**: the design resets itself at power-up and uses no button. The sources disagree on the buttons' polarity (Sipeed's
  examples: active high; LiteX: active low), and a wrong guess would hold the design in reset.
* **Open**: the level of the motor pins before the bitstream is loaded is not checked. A pull-down on each ESC signal is needed until it is.
* **Verified by**: `fpga-fit`, `board-bringup`
* **Implementation Target**: `hw/primer25k/primer25k.cst`, `hw/primer25k/top_primer25k.sv`

### `[SPEC-TP25K-03]` Feature Set and Fit
* **Requirement**: `asp_top` unchanged at `CLK_FREQ_HZ = 50_000_000`: Dual-SPI link, 4 DShot600 motors with the motor timeout
  (`[SPEC-FAB-11]`), 6 RC PWM inputs, 1 UART, 1 NeoPixel. The IMU block is present and its inputs are tied off.
* **Requirement**: LUT and FF use at most 80%, and routed Fmax above 50 MHz.
* **Measured 2026-12-23** (`make -f hw/Makefile primer25k`, OSS CAD Suite 20260614, default seed): LUT4 7,353 / 23,040 (31%), DFF 7,094 / 23,040
  (30%), ALU 1,346 (7%), BSRAM 1 / 56, routed Fmax 125.74 MHz. The build took about 9 minutes, most of it in nextpnr's placement. Not loaded on a board.
* **Verified by**: `fpga-fit`
* **Implementation Target**: `hw/primer25k/top_primer25k.sv`
