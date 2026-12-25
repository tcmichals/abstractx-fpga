# Cubie A5E + Sipeed Tang Nano 20K — FPGA Test Target Specification

[All documents](../../README.md#documents)

**Role.** The Tang Nano 20K is the small FPGA used to test the AbstractX FPGA path
with the Radxa Cubie A5E on the bench. The **QMTech Zynq-7020 is the full
AbstractX platform** ([`hw/zynq7000/qmtech_zynq7020/SPECIFICATION.md`](../zynq7000/qmtech_zynq7020/SPECIFICATION.md));
this target runs the same `asp_top` fabric over a serial link instead of AXI.

Section 1 is the A5E ↔ FPGA link and does not depend on the FPGA board (it also
applies to the Trenz CYC1000 in
[`docs/tier3_targets/hardware/CUBIE_A5E_CYC1000_INTEGRATION.md`](https://github.com/tcmichals/AbstractX/blob/main/docs/tier3_targets/hardware/CUBIE_A5E_CYC1000_INTEGRATION.md) in AbstractX
and the cubie-a5e Tang Primer 25K carrier). Section 2 is the Tang Nano 20K board.

Each requirement lists how it is verified (a skill in `.agents/skills/`) and its
status. **Open** items need a fact that is not in the repository yet; they are
not guessed.

---

## 1. A5E ↔ FPGA Link (board-independent)

### `[SPEC-A5E-LINK-01]` Physical Link
* **Requirement**: 5 signals plus ground between the Cubie A5E 40-pin header and the
  FPGA, 3.3 V LVCMOS on both sides, FPGA powered from its own USB:

  | Signal | A5E header pin (per CYC1000 guide) | Direction |
  | :--- | :--- | :--- |
  | `SPI_SCLK` | 23 | A5E → FPGA |
  | `SPI_CS_N` | 24 | A5E → FPGA |
  | `SPI_IO0` | 19 | bidirectional (Dual-SPI) |
  | `SPI_IO1` | 21 | bidirectional (Dual-SPI) |
  | `INT_REQ` | 22 | FPGA → A5E (doorbell, GPIO interrupt) |
  | `GND` | 6, 9 or 14 | — |
* **Open**: the A5E pin numbers come from the CYC1000 guide, not from a Radxa
  pinout or the A5E device tree; confirm which SPI controller (SPI0 or SPI1) and
  which GPIO bank drive these pins before wiring.
* **Verified by**: `board-bringup` (link test below). **Status**: specified, not built.

### `[SPEC-A5E-LINK-02]` Protocol
* **Requirement**: the link carries 64-byte TLPs (`[SPEC-TLP-01]`) through
  `rtl/spi/asp_spi_frontend.sv` in Dual-SPI mode. It is an external serial
  profile, so the CRC32 footer is computed and checked (`[SPEC-TLP-01]`).
* **Requirement**: the RTL above the board top (`asp_top` and everything below it)
  is identical on every board; a board top only maps pins and clocks.
* **Verified by**: `cocotb-regression` (`test_asp_tlp_64b_cocotb` on `asp_top`).
  **Status**: implemented in RTL; simulation passes.

### `[SPEC-A5E-LINK-03]` Linux Host Side
* **Requirement**: A5E Linux reaches the FPGA through `spidev` on the header SPI
  controller and receives `INT_REQ` as a GPIO edge interrupt (libgpiod); no
  blocking poll of the FPGA in the AbstractX loop (`[SPEC-ARCH-01]`).
* **Requirement**: bring-up starts at SCLK ≤ 10 MHz. The highest SCLK that
  passes the link test with jumper wires is measured and recorded as evidence
  before it is used (target up to 50 MHz).
* **Verified by**: `board-bringup`. **Status**: specified, not built.

### `[SPEC-FPGA-CLK-01]` Timing Cores Derive Timing from the Real Fabric Clock
* **Requirement**: `asp_top` takes `CLK_FREQ_HZ` (the actual `clk` frequency) and
  passes it to every core whose output timing is protocol-defined:
  `asp_dshot_core`, `asp_neopixel_core`, `asp_pwm_decoder`. Every board top sets it
  explicitly (Tang 9K 27 MHz, Primer 20K 27 MHz, Nano 20K 27 MHz, CYC1000 12 MHz).
* **Requirement**: those cores compute every clock count from `CLK_FREQ_HZ`,
  rounded to the nearest clock; no count is hard-coded for one frequency:
  DShot600 bit 1/600 kHz, T0H 0.625 µs, T1H 1.25 µs, 1 kHz frame rate;
  WS2812 bit 1.25 µs, T0H 0.35 µs, T1H 0.70 µs, reset latch ≥ 50 µs.
* **Why**: until 2026-10-14 the DShot and NeoPixel cores hard-coded 50 MHz counts
  and `asp_top` did not pass a clock, so on the 27 MHz boards DShot600 ran at
  ~324 kHz and WS2812 bits were ~2.3 µs: neither motors nor LED would respond.
* **Verified by**: `cocotb-regression` (`test_asp_dshot_core_cocotb`,
  `test_asp_neopixel_core_cocotb` measure pin timing at 27 MHz and 50 MHz)

---

## 2. Tang Nano 20K Board

### `[SPEC-TN20K-01]` Device and Toolchain
* **Device**: Gowin GW2AR-LV18QN88C8/I7 (GW2A-18C family; GW2A-18 die plus
  64 Mbit SDRAM), 27 MHz on-board oscillator.
* **Toolchain** (open source, `~/.tools/oss-cad-suite`): `yosys synth_gowin`,
  `nextpnr-himbaechel --device GW2AR-LV18QN88C8/I7 --vopt family=GW2A-18C`
  (chip database `chipdb-GW2A-18C.bin` is installed), `gowin_pack`,
  `openFPGALoader -b tangnano20k`.
* **Requirement**: built by a `tang_nano20k` target in `hw/Makefile`, like the
  existing `tang9k` and `primer20k` targets.
* **Verified by**: `fpga-build` (bitstream produced). **Status**: not built.

### `[SPEC-TN20K-02]` Board Top and Constraints
* **Requirement**: `hw/tang_nano20k/top_tang_nano20k.sv` instantiates `asp_top`
  unchanged and maps the link (`[SPEC-A5E-LINK-01]`), the IMU, the DShot outputs
  and the on-board WS2812 LED; `hw/tang_nano20k/tang_nano20k.cst` assigns pins.
  Every pin in the `.cst` cites the Sipeed schematic pin it comes from.
* **Requirement**: `rst_n` passes through a reset synchronizer (async assert,
  sync de-assert) before reaching `asp_top` (TODO.md RTL item).
* **Open (deferred by decision, 2026-10-14)**: FPGA header pin numbers for the
  link, IMU, 4 DShot outputs, 6 PWM inputs and the NeoPixel line.
  `tang_nano20k.cst` assigns only the clock, so `make tang_nano20k` stops with
  "Unconstrained IO" until they are added (nextpnr's Gowin back end requires
  every pin). For fit and timing, `make tang_nano20k_fit` uses
  `tang_nano20k_fitonly.cst`, generated from the package's plain I/O pins by
  `gen_fitonly_cst.py`; that bitstream must never be wired to hardware.
* **Verified by**: `fpga-build`, `rtl-lint`. **Status**: not written.

### `[SPEC-TN20K-04]` Design for the Cubie A7Z
* **Requirement**: `make -f hw/Makefile tang_nano20k_link` builds a design with the SPI link, `INT_REQ`, 4 DShot motors,
  6 RC PWM inputs, the NeoPixel strip and the board LEDs (owner, 2026-12-24), without the IMU block (owner, 2026-12-25: the E902 reads the IMU). Clock 81 MHz from the PLL ([SPEC-TN20K-05]), power-on reset, one dummy byte ([SPEC-TLP-TURN-01]).

  ![All parts of the design with their modules and pins: clock, SPI frontend, queues, router, Wishbone master, address decoder and five blocks](assets/inside.svg)

  | Signal | FPGA pin | A7Z header pin |
  | :--- | :--- | :--- |
  | CS | 27 | 7 (PB0) |
  | SCLK | 28 | 11 (PB1) |
  | IO0 | 25 | 29 (PB2) |
  | IO1 | 26 | 31 (PB3) |
  | `INT_REQ` | 29 | 37 (PM4) |
  | NeoPixel strip DIN | 80 | none; the SD slot stays empty |
  | On-board WS2812, same data | 79 | none |
  | Motors 1 to 4 | 42, 41, 56, 54 | none |
  | RC channels 1 to 6 | 48, 55, 74, 77, 30, 31 | none; 3.3 V only |

  IO0 and IO1 use 4 mA and slow edges, and `CS_FILTER = 5` ([SPEC-TLP-CS-01]). The boards need a ground wire between them.

  The five link wires are in a row, 8th to 12th position of the left row from USB. Pins 54 to 56 are also configuration
  pins: the build needs `sspi_as_gpio`.

  Each motor pin needs 10k to 3.3 V, not to GND: bidirectional DShot rests high ([SPEC-FAB-16]). The FPGA's own weak pull-ups are on as well.
  The pins' level before the design loads is not known; it is to be measured before an ESC is connected.

  An RC input has a pull-down, so that an open one reads "no signal". Pins 80 to 85 cannot be used for that: the SD card's 10k pull-ups are
  stronger. Channel 3 was on pin 85 and read "stuck high" with nothing connected (950 of 950 reads, found by the owner, 2026-12-25); it is on 74 now.

  The six board LEDs (pins 15 to 20) are for debugging: `SYS_LED_CTRL` (`0x4000000C`) bits 0 to 5, 0 = on. After reset only
  LED 0 is on.

  Sources: Sipeed schematics 3921 and 3923 (LCD nets; the LCD connector stays empty), Radxa A7Z v2.00 sheet 14.
* **Verified by**: `fpga-build` (2026-12-24: 128 MHz) and on the bench the same day: 20,001 of 20,001 round trips at 10 MHz, twice; board LEDs and NeoPixels seen by the owner. Motors and RC inputs not tested on a board yet.

### `[SPEC-TN20K-05]` The clock leaves room for what the timing report does not know
* **Requirement**: The clock is at most two thirds of the "Max frequency" nextpnr reports, and `tools/bus_test.py` finds no error on the board after each new
  bitstream. Reason: on 2026-12-25 a design reported at 126 MHz read registers wrongly at 108 MHz; the same placement was right at 81 and 54 MHz.
  Two thirds is a chosen margin, to be tightened once the cause in the report is known.
* **Verified by**: `fpga-build`. **Status**: see `engineering_log.md`.

### `[SPEC-TN20K-06]` Serial Debug Output Over USB (planned)
* **Requirement**: the design reports the state of the SPI link as text over the Nano's USB serial port (FPGA pins 69 and 70, 115,200 baud), without using the SPI link and without
  changing its behaviour: frames, good packets, CRC errors, frames that ended early and after how many bits, and the first error since the last report.
* **Why**: when the link does not work, nothing that needs the link can say why (owner, 2026-12-24). 11,520 bytes a second are enough for counts, not for every packet.
* **Status**: not built. See [DEBUGGING.md](../../docs/DEBUGGING.md).

  ![A debug block listens to the SPI frontend and sends text over the serial pins and the USB chip to the PC](assets/serial-debug.svg)

### `[SPEC-TN20K-03]` Feature Set and Resource Budget
* **Feature set** (decided 2026-10-14):

  | Function | Count | Core | `asp_top` parameter |
  | :--- | :--- | :--- | :--- |
  | A5E link | Dual-SPI (`SPI_IO0`, `SPI_IO1`) | `asp_spi_frontend` | `DUAL_SPI_ENABLE = 1` |
  | Motor outputs | 4 (DShot600) | `asp_dshot_core` | 4 channels |
  | RC PWM inputs | 6 | `asp_pwm_decoder` | `NUM_PWM_INPUTS = 6` |
  | NeoPixel (WS2812) | 1 data pin | `asp_neopixel_core` | — |
  | Fabric clock | 27 MHz | all timing cores | `CLK_FREQ_HZ = 27_000_000` |

  Also included: `asp_router`, `asp_sys_regs`, `asp_wishbone_master`,
  `asp_imu_auto_dma` (all of `asp_top`). PWM channels 1–6 read at
  `0x40000304`–`0x40000318`.
* **Excluded** (Zynq only): `asp_axi_lite_bridge`, `asp_axi_dma`, `asp_ila_trace`.
* **Requirement**: the design fits with at least 20% LUT and FF headroom and
  meets timing at its system clock (27 MHz, or a PLL clock stated in the top),
  per the nextpnr report.
* **Verified by**: `fpga-fit`. Proxy evidence: the existing Tang Primer 20K
  build (`make -f hw/Makefile primer20k`) uses the same GW2A-18 die.
* **Measured 2026-10-14 (GW2A-18, Primer 20K top, nextpnr-himbaechel)**:
  LUT4 4 505 / 20 736 (21%), DFF 4 669 / 15 552 (30%), ALU 1 068 (6%),
  IOB 29 (7%), routed Fmax 126.7 MHz. Fits with headroom and clears the
  Nano 20K's 27 MHz clock. (Before the incremental-CRC change,
  `[SPEC-TLP-CRC-01]`: LUT4 50%, Fmax 13.7 MHz, which would fail at 27 MHz.)
* **Measured 2026-10-15 on the real part** (GW2AR-LV18QN88C8/I7, `make -f
  hw/Makefile tang_nano20k_fit`, 6 PWM inputs, arbitrary plain pins from
  `gen_fitonly_cst.py`): LUT4 4 747 (22%), DFF 4 759 (30%), ALU 1 230 (7%),
  IOB 27 (7%), routed Fmax 121.85 MHz against the 27 MHz constraint (110.2 MHz
  is nextpnr's post-placement estimate, recorded here by mistake until 2026-10-15).
  **Status**: met. Re-measure once real pins are assigned.

### `[SPEC-TN20K-04]` Bench Bring-up Test
* **Requirement**: from A5E Linux, (1) read the `asp_sys_regs` ID register over the
  link and get `0xABF10164`, (2) write and read back the scratch register,
  (3) see `INT_REQ` fire on IMU DRDY and read an IMU auto-DMA TLP, (4) run 10 000
  TLP round trips with zero CRC errors at the chosen SCLK.
* **Evidence**: the test log is stored under `docs/verification/evidence/` with
  the bitstream hash, SCLK and A5E kernel version.
* **Verified by**: `board-bringup`. **Status**: not run.
