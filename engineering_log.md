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

