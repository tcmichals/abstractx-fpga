# abstractx-fpga Engineering Log

## 2026-11-07: Extracted from AbstractX; no PIO

* **Category**: `process-gap`
* **What**: the FPGA files and their history were extracted from AbstractX `b3eb890` with `git-filter-repo` (65 commits), written from a throwaway clone. AbstractX was not written to.
* **Why PIO left**, measured with Gowin's compiler, one run each, 2026-11-07:

  | Design | Device | Logic | Registers | Fmax |
  | :--- | :--- | :--- | :--- | :--- |
  | Custom design, `8d80607` (constraints stripped, SVA disabled, not usable as a bitstream) | Tang Nano 9K | 3,202 | 3,832 | 42.6 MHz at 27 |
  | PIO tile, 16 pins, 4 SMs | Tang Nano 20K | 13,071 | 2,160 | 36.0 MHz, no realistic target set |
  | PIO tile, 8 pins | Tang Nano 9K | 11,436, does not fit | | |

* **Not verified**: anything on a board.

## 2026-11-07: The cocotb runner could not find the RTL

* **Category**: `tool-bug`
* **Symptom**: `tools/run_cocotb.py` reported 0 of 17 targets, each `DID NOT RUN`; `make` found no rule for the RTL files.
* **Cause**: `sim/cocotb/Makefile` built `RTL_DIR` from `$(PWD)`. The runner starts `make` with `cwd=` and passes the environment on, so `PWD` still named the directory the runner started in.
* **Fix**: `$(CURDIR)`, which `make` sets itself.
* **Which check should have caught it**: the runner did: it failed loudly instead of passing. AbstractX carries the same line; whether it fails there depends on how it is run, not tested.

## 2026-11-07: The AXI bridge expects TLP words in reverse order

* **Category**: `hardware-fact`
* **Found by**: the first Python test of `top_qmtech_zynq7020` under Verilator: a read timed out. Writing DW0 first gave egress count 0; DW15 first gave a correct completion.
* **Cause**: `asp_axi_lite_bridge` packs its first word into `[31:0]`; `asp_router` takes the channel from `[487:480]`.
* **Which check should have caught it**: none could: `test_asp_axi_lite_bridge_cocotb` tests the bridge alone, and `test_asp_router_cocotb` the router alone. Nothing tested the two joined. Now `tests/test_host.py` does.
* **Open**: the Zynq driver in AbstractX must use this order. Not checked, because this repo does not touch AbstractX.

## 2026-11-07: The Wishbone master sent every read completion twice

* **Category**: `product-bug`
* **Found by**: `tests/test_host.py` steady-state test, on both transports: a stray completion was left after a read.
* **Cause**: in `ST_EMIT_CPLD`, when `tready` was low on entry, the handshake clear and the state's `tvalid <= 1` hit the same clock; the later assignment won, so `tvalid` stayed high in idle and a second handshake happened.
* **Which check should have caught it**: `test_cpld_backpressure` stalls `tready` but only checks that `tvalid` holds, not how many are accepted. Host code matching on tags hid it. Now a test counts handshakes.
* **Shown**: the new cocotb test and the host test both fail on the old RTL and pass on the new.


## 2026-12-23: PWM decoder: channels 5 and 6 unreadable, a line stuck high kept its last value

* RC channels 5 and 6 could not be read by the host, and a line that stuck high kept reporting its last pulse. The signal-lost time was
  20 ms, which is one normal RC frame, so a good receiver could be called lost.
* Now every channel is readable, a line stuck high reads `0x8000` (no signal) at once, and the lost time is 50 ms (`[SPEC-FAB-12]`, to be
  confirmed by the owner).
* Evidence: new `sim/cocotb/test_asp_pwm_decoder_cocotb.py`: 4 of 6 tests failed on the old RTL, 6 of 6 pass; all 18 cocotb targets and
  the 19 whole-design tests pass (Verilator). Not fitted or loaded on a board.

## 2026-12-23: Motors kept the last throttle when the host stopped

* **Category**: `product-bug`
* **Found by**: reading `asp_dshot_core` for the A7Z board (flight `[SPEC-FLIGHT-13]`). The core sent the last throttle at 1 kHz for ever.
* **Which check should have caught it**: none; no requirement asked for a stop. Now `[SPEC-FAB-11]`, a timeout per channel.
* **Shown**: `test_asp_dshot_timeout_cocotb` fails with the timeout disabled ("ran past the timeout") and passes with it.
  `tests/test_host.py` checks the 20 ms default in the whole design, over SPI and AXI.

## 2026-12-23: First Tang Primer 25K build

* **Category**: `hardware-fact`
* **What**: `make -f hw/Makefile primer25k` gives a bitstream; sizes and Fmax are in `[SPEC-TP25K-03]`. No board has run it.
* **Sources disagree** on the dock buttons: Sipeed's examples use them active high, LiteX-Boards active low. The design uses a power-on reset instead.

## 2026-12-25: The NeoPixel strip showed the wrong colours: it is RGBW

* **Category**: `product-bug`
* **Symptom**: red, green, blue sent to pixels 0 to 2 showed as pinkish white, off, green (seen by the owner).
* **Cause**: the strip takes 32 bits per pixel (green, red, blue, white); the core sent 24, so every pixel took 8 bits of the next one. The core's header claimed RGBW; no requirement and no test did.
* **Fix**: `[SPEC-FAB-15]`: control bit 8 selects 32 bits per pixel.
* **Shown**: `test_rgbw_two_pixels_send_white_last` fails on the old RTL (the frame ends after 48 bits, not 64) and passes at 12, 27, 50 and 108 MHz.
* **Which check should have caught it**: none. The old test sent one pixel of one kind.

## 2026-12-25: Studio: a colour button did nothing after a click on a pixel

* **Category**: `product-bug`
* **Cause**: after one pixel was painted, a colour button only set the brush, and painting one pixel switched the others off.
* **Shown**: `tests/test_studio.py` now clicks through 14 steps and compares the strip and the squares; the old code fails at the second.

## 2026-12-25: Fmax of the Nano 20K link design: the CRC path is gone, the IMU block is next

* **Category**: `hardware-fact`
* nextpnr-himbaechel, GW2A-18C, `--freq 108`, default seed: 136.72 MHz before, 136.11 MHz after. 8,564 of 20,736 LUT4 (41 %), 7,101 of 15,552 DFF (45 %). The RGBW change is in the second build too.
* Before: the CRC compare enabled the 480-bit receive register and the queue behind it in the same clock (7.3 ns, 4.4 ns of it wires). Now only the valid flag waits for the CRC (`[SPEC-FAB-14]`).
* Now: the 32-bit SPI clock divider compare in `asp_imu_auto_dma` (4.07 ns logic, 3.28 ns wires). This design has no IMU: the E902 reads it.
* Bench, same day: the new design runs; 200 changes of 1 to 32 RGBW pixels, the pixel count read back right each time (the script still prints "of 300"). Colours on the strip not confirmed yet.

## 2026-12-25: RC channel 3 read "stuck high" with nothing connected

* **Category**: `product-bug`
* **Found by**: the owner, in the studio. Five channels read `0xC000` (no signal), channel 3 `0x8000` (stuck high), 950 of 950 reads each.
* **Cause**: channel 3 was on pin 85, an SD card line with 10k to 3.3 V on the board (R57). The FPGA's pull-down is weaker. The decoder was right.
* **Fix**: pin 74. **Which check should have caught it**: none compared the pin file with the schematic. Now `tests/test_board_pins.py` does, with the pull-ups in `hw/tang_nano20k/board.json`.

## 2026-12-25: Bidirectional DShot, in simulation

* `[SPEC-FAB-16]`: new `asp_dshot_answer`, tested against an ESC model on the same wire at 12, 27 and 108 MHz. With the command's checksum not inverted, without alignment to edges, or with the FPGA
  not letting go of the wire, the test fails (each fault put in once). The model and the RTL were written from the same reading of the protocol: a real ESC is still needed.

## 2026-12-25: Nano 20K with RGBW, bidirectional DShot and RC channel 3 on pin 74

* **Category**: `hardware-fact`
* nextpnr-himbaechel, GW2A-18C, `--freq 108`, default seed: 125.85 MHz (136.11 before bidirectional DShot); 9,327 of 20,736 LUT4 (44 %), 7,469 of 15,552 DFF (48 %). The slowest path still starts in `asp_imu_auto_dma`.
* All 23 cocotb targets and 67 host tests pass. Bitstream sha256 `086d14aed837bcf2`, loaded into temporary memory.
* Bench: all six RC channels read `0xC000` (no signal) with nothing connected, 829 of 829 reads each. 200 strip updates, the pixel count right each time. Motors stay disabled; no ESC or receiver was connected.

## 2026-12-25: Wrong register reads at 108 MHz, though nextpnr reported 126 MHz ([SPEC-TN20K-05])

* **Category**: `product-bug`, `process-gap`
* **Found by**: the owner ("something is still off on fpga"); then the E902's scratch test, whose wrong count rose only while the studio was open.
* **Symptom**: the first read after an access to certain addresses had extra bits, always from the same pattern (`de84....`, part of the `DEADBEEF` default), the second read was right.
  `tools/bus_test.py`: 46 of 160 wrong with bidirectional DShot (`086d14ae`), 2 and 4 of 160 with the RGBW build (`f19ab97d`), 0 in two runs with `960454b`.
* **Cause**: too fast a clock. The same placement with only the PLL changed made no error at 81 and 54 MHz (60 checks each). Why nextpnr's report is wrong is not known.
  A suspicion, not checked: many of the nets on this bus are "routed using segments".
* **Fix**: 81 MHz. 54 MHz failed the pin simulation: the data wires were released too late after a read ([TURN-2]). New build `933c96ad`, 122.84 MHz reported: 0 of 320 wrong, no damaged value in 1,866 mixed reads
  (9 were the E902's test using the same register).
* **Process**: the entry above this one called `086d14ae` good after checking only the pixel count and the RC inputs. The bus test now runs after each new bitstream.
* **Not shown**: whether colour writes were damaged as well; pixel registers cannot be read back.

## 2026-12-25: The Nano 20K link design without the IMU block, and how far off the timing report is ([SPEC-FAB-04], [SPEC-TN20K-05])

* **Category**: `hardware-fact`, `test-gap`
* `IMU_ENABLE = 0`: 137.49 MHz reported (122.84 with the block), 8,501 LUT4 (40 %), 6,817 DFF (43 %). The slowest path is now in the PWM decoder. Clock 81 MHz. Bitstream sha256 `a3e1aeef`.
* Bench: `tools/bus_test.py` 0 of 320 wrong; six RC channels `0xC000`; motors disabled, no ESC.
* How far off the report is: the placement of `086d14ae` (125.85 MHz reported) with other PLL settings, 160 checks each: 95 MHz 0 wrong, 101 MHz 20 wrong. One board, room temperature.
* `designs/tang_nano20k_link.json` still had 108 MHz, the old CS filter and no `DSHOT_BIDIR`, so the PC tests ran another design than the board. `tests/test_design.py` compares it with the top now.
* Why the design is slow for its size: packets move as 512 parallel bits, so single control nets drive 430 to 513 cells across the chip; the pixel colours are 1,024 flip-flops.
* The owner confirmed the RGBW strip works from the studio with this design (`a3e1aeef`).

## 2026-12-25: The README did not say what the project is

* **Category**: `process-gap`
* **Found by**: the owner. The README began with the parts, the specification with rules. Neither said what the FPGA is for, how an address finds a register or which blocks send by themselves.
* The owner also expected the RC inputs to send packets by themselves; they never did, and no rule or TODO said so. Now `[SPEC-FAB-17]`. Profiling and serial debug are `[SPEC-FAB-18]` and `[SPEC-TN20K-06]`, not built.
* Drawings are SVG from `*.diagram.yaml` with this repository's own `tools/render_diagrams.py`; its `--check` finds stale drawings and text drawings. The four charts of the Zynq specification are still to do.
