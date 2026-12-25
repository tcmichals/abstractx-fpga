# abstractx-fpga Specification

[All documents](../README.md#documents)

This document says what the FPGA has to do. For what the project is and what works today, read the [README](../README.md) first.

## 1. What this repository is

An FPGA design that gives a processor registers for exact-timing work: motors, RC inputs, LEDs, serial ports. It has two halves:

* **The framework** carries packets of 64 bytes between the processor and a register bus. It is the same on every board; only the way in differs, SPI or AXI.
* **The blocks** each do one job. A block has registers on the bus and its own pins, and knows nothing about packets or boards.

It is the FPGA half of AbstractX, and builds and tests on its own, with no AbstractX software.

![A host sends packets over SPI or AXI; router, Wishbone master and bus bring them to the blocks](assets/architecture.svg)

| Word | Meaning here |
| :--- | :--- |
| Host | The processor that sends the packets: a microcontroller, or Linux |
| TLP | A packet of 64 bytes (transaction layer packet, a name from PCIe) |
| Block | A hardware function with registers, such as the motor outputs |
| Wishbone | The open standard for the register bus between the framework and the blocks |
| AXI-Stream | The open standard for data that flows one way, with "valid" and "ready" |
| Board top | The file that connects one board's pins and clock to the design |

| Question | Where it is answered |
| :--- | :--- |
| What is in a packet, and how does the link behave? | [TLP_BUS_SPECIFICATION.md](tier2_contracts/TLP_BUS_SPECIFICATION.md) |
| Which address does a block have? | `[SPEC-FAB-04]` below |
| What must each block do? | `[SPEC-FAB-11]`, `-12`, `-15`, `-16` below; registers in `cores/*.json` |
| How does data get from a block to the host? | `[SPEC-FAB-17]` below |
| How can I see what happens inside? | `[SPEC-FAB-18]` below, [DEBUGGING.md](DEBUGGING.md) |
| What is in the FPGA, part by part? | [The Nano 20K design](../hw/tang_nano20k/SPECIFICATION.md) |
| How do I add a block? | [ADDING_A_BLOCK.md](ADDING_A_BLOCK.md) |
| Which pins and clock does a board use? | `hw/<board>/SPECIFICATION.md` |
| What has been measured, and when? | [engineering_log.md](../engineering_log.md) |

Each rule has a number like `[SPEC-FAB-11]`. **Requirement** is what must hold, **Why** the reason, **Verified by** the check that proves it, and **Status** what is not proven yet.

### `[SPEC-FAB-01]` Common Framework, Different Transport
* **Requirement**: every board design uses the same router, Wishbone master and blocks. Only the transport differs: SPI on the small
  boards, AXI on the Zynq. A block never depends on which transport is present.
* **Why**: AbstractX carries 64-byte TLPs as its one standard transport on every processor, modelled on PCIe.
* **Verified by**: `cocotb-regression`, `fpga-fit`
* **Implementation Target**: `rtl/asp_top.sv`, `hw/zynq7000/qmtech_zynq7020/rtl/top_qmtech_zynq7020.sv`
* **Open**: the two tops are separate copies, and have drifted (`TODO.md`). Merging them moves tested code, so it is a separate decision.

### `[SPEC-FAB-02]` No PIO on These Boards
* **Requirement**: the framework has no PIO block and no dependency on pio2. Hardware functions are custom RTL blocks.
* **Why (decision 2026-11-07, replaces `[SPEC-ZYNQ-07]`'s 100% PIO)**: measured on Gowin, the whole earlier custom design was 3,202 logic cells on the
  Tang Nano 9K (`8d80607`), and a 4-state-machine PIO tile alone was 13,071 at 16 pins on the 20K and did not fit the 9K at 8 pins (11,436). See `engineering_log.md`.
  A block written for one job, with AI help, costs little to write and is smaller and faster than a programmable engine.
* **Requirement**: the router's `s_pio_stream_*` port stays, tied off, as a spare stream port. It is part of the tested router.
* **Verified by**: `cocotb-regression`, `rtl-lint`
* **Implementation Target**: `rtl/asp_top.sv`, `sim/cocotb/Makefile`, `hw/common/gowin_synth.tcl`

### `[SPEC-FAB-03]` The Block Socket
* **Requirement**: a block is one module with: a Wishbone classic slave (`wb_cyc_i wb_stb_i wb_we_i wb_adr_i wb_dat_i wb_dat_o wb_ack_o`);
  `clk` and active-low `rst_n`; a `CLK_FREQ_HZ` parameter if it has timing; its own pins; and, if it streams, a TLP stream port to the router.
  It knows nothing about SPI, AXI or the board. New blocks use these port names; existing blocks keep theirs.
* **Requirement**: adding a block changes only: the block and its test, one address decode entry and one instance per top that uses it, and
  one line in `sim/CMakeLists.txt`. A change beyond that is a framework change and needs its own reason.
* **Verified by**: `cocotb-regression`, `rtl-synth-check`
* **Implementation Target**: `rtl/asp_top.sv`, `docs/ADDING_A_BLOCK.md`

### `[SPEC-FAB-04]` Address Map
* **Requirement**: all blocks share one map, each with a 256-byte page at `0x400000xx`. A design that leaves a block out reads 0 there, and
  a write has no effect. `IMU_ENABLE = 0` of `asp_top` leaves the IMU block out, for boards whose processor reads the IMU itself.
* **Requirement**: bits 31:8 of the address select the block, bits 7:0 the register in it. A write packet with a length of up to 9 writes that many registers in a row, 4 bytes apart.
* **Requirement**: an address that belongs to no block ends after at most 256 clocks. A read is then answered with flag bit 0 set and the value `0xFFFFFFFF` (`[SPEC-FAB-14]`).

  ![The upper 24 bits of 0x40000210 select the motor block, the lower 8 bits the speed of motor 1](assets/address-map.svg)

  | Page | Block | Module | Status |
  | :--- | :--- | :--- | :--- |
  | `0x000` | System registers | `asp_sys_regs` | present |
  | `0x100` | IMU auto-DMA | `asp_imu_auto_dma` | present |
  | `0x200` | DShot | `asp_dshot_core` | present |
  | `0x300` | PWM decoder | `asp_pwm_decoder` | present (`asp_top`) |
  | `0x400` | DShot / serial pin mux | not yet here | reserved |
  | `0x500` | UART | `asp_uart_core` | present |
  | `0x600` | NeoPixel | `asp_neopixel_core` | present |

* **Open**: `include/asp_tlp64.h` lists other addresses (`ASP_ADDR_DSHOT_BASE` `0x300`, among others) that do not match this map. AbstractX `TODO.md` already
  records this. The header is software-facing, so it is corrected with its users, not silently here.
* **Verified by**: `cocotb-regression`
* **Implementation Target**: `rtl/asp_top.sv`

### `[SPEC-FAB-17]` How Data Moves Between Host and Block
* **Requirement**: there are three ways, and each block states which it uses:

  ![Host writes a register; host asks and the block answers; the block sends a packet by itself](assets/data-paths.svg)

  | Block | Way | What starts a packet to the host |
  | :--- | :--- | :--- |
  | System, motors, NeoPixel | host writes, host asks | a read |
  | RC inputs | host asks | a read; the register holds the last pulse width in microseconds, or an error code |
  | IMU | block sends (host can also ask) | the sensor's "data ready" pin: the block reads 14 bytes over its own SPI and fills one packet, channel `0x02`, with two time stamps |
  | UART | block sends, if switched on (host can also ask) | enough received bytes, or a quiet line; channel `0x05` |

  A packet a block sends by itself has type `0x10`. This is what "auto-DMA" means here: the block fills the packet and the host only collects it.
* **Requirement (owner, 2026-12-25; not built yet)**: the RC block sends by itself, as the IMU block does: one packet with the pulse widths and error codes of all channels and a time stamp, once for each receiver frame and at once when a signal is
  lost. Then the host does not have to ask, and knows how old a value is. Details are to be settled with the bus (`TODO.md`).
* **Verified by**: `cocotb-regression` (IMU, RC registers, router). **Status**: the UART's packets have no test. The RC block does not send by itself; not built.
* **Implementation Target**: `rtl/imu/asp_imu_auto_dma.sv`, `rtl/serial/asp_uart_core.sv`, `rtl/pwm/asp_pwm_decoder.sv`

### `[SPEC-FAB-18]` Profiling: What Happened When (planned)
* **Requirement**: chosen events in the FPGA are recorded with the clock counter's value: a packet in or out, a bus access, an RC pulse measured, a motor frame sent.
* **Requirement**: events are kept in a memory of their own and sent on channel `0x04` only when no other packet waits. Recording never delays a motor command. Lost events are counted.
* **Requirement**: the host shows them on one time line with the processor's events. For that the clock counter is converted with the clock frequency, and both clocks are compared regularly.

  ![Events and the clock counter lead to the trace block, then the arbiter, then the studio](assets/profiling-planned.svg)
* **Status**: not built. `rtl/asp_ila_trace.sv` exists, but no design contains it, it has no test, and the router has no way for channel `0x04`. The counter `sys_timestamp` counts clocks, not
  nanoseconds as some texts say. What can be seen today is in [DEBUGGING.md](DEBUGGING.md).

### `[SPEC-FAB-05]` Stand-Alone Regression
* **Requirement**: `tools/run_cocotb.py` runs every target in `sim/CMakeLists.txt` from any directory. A target that does not build or prints no result fails.
* **Verified by**: `cocotb-regression`
* **Implementation Target**: `tools/run_cocotb.py`, `sim/cocotb/Makefile`, `sim/CMakeLists.txt`

### `[SPEC-FAB-11]` Motors Stop When Commands Stop
* **Requirement**: each DShot channel has its own timeout, `TIMEOUT_MS`, 20 ms by default. A channel whose throttle register was not written for
  that long gets throttle 0. The last frame with the old throttle starts at most `TIMEOUT_MS` after the last write; frames of 0 follow
  while the channel is enabled, so the ESC keeps its signal.
* **Requirement**: only a write to that channel's throttle register counts. Reads, writes to other channels and other link traffic do not. The host
  cannot turn the timeout off or change it.
* **Requirement**: register `0x08` (read only) has one bit per channel, 1 while the channel is timed out. The next throttle write clears it, and the
  channel runs again. A timed-out channel never returns to its old throttle by itself.
* **Why**: the core repeated the last throttle at 1 kHz for ever, so a host that crashed left the motors running (found by reading, 2026-12-23;
  flight `[SPEC-FLIGHT-13]` requires the stop). 20 ms is 20 missed cycles of a 1 kHz loop. The value is a proposal, not yet confirmed by the owner.
* **Verified by**: `cocotb-regression`, `host-tests`
* **Implementation Target**: `rtl/motor/asp_dshot_core.sv`

### `[SPEC-FAB-12]` RC PWM Decoder
* **Requirement**: register `0x04 * n` holds channel n, for every n from 1 to `NUM_CHANNELS`: pulse width in microseconds in the low half, error in the
  high half, 0 when valid. A channel the build does not have reads 0.
* **Requirement**: a dead signal never reads as valid. No signal since reset, or the line low for 50 ms: `0xC000`. The line high for more than 2,600 us:
  `0x8000`, set while it is still high. A pulse under 750 us: `0x4000`. The next good pulse clears the error.
* **Why**: channels 5 and 6 (arm and mode) read 0; a line stuck high kept the last good value for ever; and 20 ms low counted as lost, which a receiver
  with 22 ms frames reaches in every frame (tests written first, all failed, 2026-12-23). 50 ms is a proposal, not yet confirmed by the owner.
* **Verified by**: `cocotb-regression`
* **Implementation Target**: `rtl/pwm/asp_pwm_decoder.sv`

## 2. Simulator and Studio

![Studio, tests and scripts use FpgaHost, which talks to a Verilator model of the real RTL over SPI or AXI-Lite, or to a real FPGA through a board](assets/host-stack.svg)

### `[SPEC-FAB-06]` One Host API Over Any Transport
* **Requirement**: `FpgaHost` reads and writes registers and sends and receives TLPs through a `Transport`. It does not know which transport
  it has. `SpiTransport` drives the Dual-SPI pins bit by bit, with CRC32; `AxiTransport` drives the AXI-Lite signals of the bridge, without CRC.
  The same test runs on both.
* **Requirement**: the simulator runs the unmodified RTL under Verilator (`asp_top` for SPI, `top_qmtech_zynq7020` for AXI), loaded from Python
  through a C library, one clock at a time. Nothing in it models the RTL's behaviour in Python.
* **Requirement**: a board transport can replace a simulated one with no change to code above it. Not built yet.
* **Verified by**: `host-tests`
* **Implementation Target**: `src/axfpga/sim.py`, `src/axfpga/transport.py`, `src/axfpga/host.py`, `src/axfpga/tlp.py`

### `[SPEC-FAB-07]` Studio
* **Requirement**: it talks through `FpgaHost` over SPI or AXI/AXIS, chosen by the design's JSON file, on the simulator now and a board later.
* **Requirement**: `abstractx-fpga-studio` is a desktop tool in the same style as AbstractX Studio (Dear ImGui through `imgui-bundle`), and works on any `FpgaHost`:
  choose a design, run, pause and step clocks; a register view built from the cores' JSON files, with reads and writes; a TLP log for both directions;
  and a pin view showing motors, NeoPixel, PWM and SPI as a timeline. A test drives the real GUI headless.
* **Requirement**: it has controls for the board LEDs and the NeoPixels (one colour, an effect, or a colour for each pixel), and shows the RC inputs. It shows the motor registers but never writes them.
* **Requirement**: every click on the NeoPixel controls is seen on the strip. Picking a colour changes the pixel clicked last, or all pixels when none was clicked since the last effect
  or "Paint all"; it never only sets a brush. A click on a pixel lights it in the current colour, and switches it off when it already has that colour. The other pixels keep their colour.
  The pixel squares show what the strip shows, in every effect.
* **Status**: built: lights, RC inputs and the register view, on the simulator and on a Cubie A7Z over ssh. Not built: choosing a design, clock control, TLP log, pin view.
* **Verified by**: `host-tests` (`tests/test_studio.py` clicks the real window)
* **Implementation Target**: `src/axfpga/studio.py`

### `[SPEC-FAB-08]` Designs and Cores Are Described in JSON
* **Requirement**: `cores/<name>.json` describes one block: its module, RTL files, registers, pins, parameters and any stream. `designs/<name>.json` describes one
  buildable design: its top, transport, clock and which cores sit at which base address. The simulator's RTL list and all register names come from these files, so trying a new
  IP is: write the RTL and test, add its core file, and add it to a design.
* **Requirement**: a design's base addresses must match its top's address decode. A check reads the RTL, so the files cannot drift apart unnoticed.
* **Open**: the tops are still hand-written. Generating them from JSON is a later decision, once a few new blocks have shown what it needs.
* **Verified by**: `host-tests`
* **Implementation Target**: `cores/`, `designs/`, `src/axfpga/design.py`

### `[SPEC-FAB-09]` AXI Port Word Order
* **Requirement**: on `asp_axi_lite_bridge`'s packet ports the words of a TLP are in reverse order: the host writes DW15 first and DW0 last, and reads the same way, the header arriving
  last. The bridge packs its first word into the low end of the 512-bit vector, and the router reads the header from the high end. A packet written DW0 first has a wrong channel and
  is dropped without any error.
* **Why it is written down**: `[SPEC-ZYNQ-01]` says only "16 writes commit one packet". This was found by the first run of the real RTL from Python. The RTL is left as it is.
* **Verified by**: `host-tests`
* **Implementation Target**: `src/axfpga/transport.py`

### `[SPEC-FAB-10]` One Completion per Read
* **Requirement**: `asp_wishbone_master` gives exactly one completion for each `MemRd`, whether or not the router is ready when it is offered. It keeps `tvalid` and data stable until accepted, then drops `tvalid`.
* **Why**: it sent two when `tready` was low on entry. Software matching tags hid it, but each read used two egress slots.
* **Verified by**: `cocotb-regression` (`test_asp_wishbone_master_cocotb`) and the steady-state test in `tests/test_host.py`
* **Implementation Target**: `rtl/asp_wishbone_master.sv`

### `[SPEC-FAB-13]` The FPGA Behind a Cubie A7Z
* **Requirement**: `BoardTransport` carries whole TLPs over ssh to the A7Z, through RPMsg to the E902 (`fpga_link_app`) and over Dual-SPI to the FPGA. The E902 adds and
  checks the CRC. Nothing has to be installed on the A7Z.
* **Requirement**: `Lights` drives the six board LEDs and up to 32 NeoPixels and never writes a motor register. One colour is limited to 64 of 255.
* **Requirement**: after every 4 packets `BoardTransport` waits for the answer to a read of its own (tag `0xFE`), because the E902 queues only 8 and drops the rest.
  `FpgaHost` uses tags 0 to `0xFD`; `0xFF` is the E902 firmware's. On the bench, 2026-12-24: 2,184 of 2,184 reads answered in bursts of 8 reads and 8 writes.
* **Verified by**: `host-tests` (`Lights` on the simulator); on the bench, 2026-12-24: Tang Nano 20K, 9 pixels, seen by the owner.
* **Implementation Target**: `src/axfpga/board.py`, `src/axfpga/lights.py`, `tools/led_test.py`

### `[SPEC-FAB-15]` NeoPixel Strips with 24 or 32 Bits per Pixel
* **Requirement**: `asp_neopixel_core` drives both kinds of strip. Control register `0x600`: bits 5:0 are the number of pixels, bit 8 selects 32 bits per pixel (RGBW, SK6812); after reset it is 24 (RGB, WS2812B).
* **Requirement**: pixel register `0x604 + 4 * n`: bits 23:16 green, 15:8 red, 7:0 blue, 31:24 white. The wire order is green, red, blue, then white if selected, each from its highest bit.
* **Requirement**: the kind of strip is a setting of the host (`--rgbw` in the studio and in `tools/led_test.py`), since the strip cannot be asked. In RGBW the part common to red, green and blue goes to the white LED.
* **Why**: found on the bench on 2026-12-25. An RGBW strip took the 24-bit data for red, green, blue as pinkish white, off, green: every pixel took 8 bits of the next one.
* **Verified by**: `cocotb-regression` (`test_asp_neopixel_core_cocotb`, two pixels of each kind decoded from the pin), `host-tests` (`tests/test_studio.py`)
* **Implementation Target**: `rtl/led/asp_neopixel_core.sv`, `src/axfpga/lights.py`

### `[SPEC-FAB-16]` Bidirectional DShot
* **Requirement**: control register `0x00` bit 8 selects bidirectional DShot600 for all channels (owner, 2026-12-25: needed for the RPM filter). The
  line is inverted and rests high, and the 4-bit checksum of the command is inverted. That is how an ESC recognises the mode.
* **Requirement**: bit 8 changes only while no channel is enabled; otherwise the write leaves it as it was. An ESC never sees the polarity change under a running motor.
* **Requirement**: after a command the FPGA stops driving the line, and does not drive it again before the next command. A disabled channel is not driven.
* **Requirement**: the ESC answers about 30 us later with 21 bits at 5/4 of the command's bit rate (750 kbit/s). The receiver aligns itself to every edge, so an ESC clock
  5 % off is read correctly. An answer must start within 60 us.
* **Requirement**: register `0x30 + 4 * n` (read only) holds channel n's answer: bits 11:0 the value of the last good answer; bit 16 the last command was answered well;
  bit 17 its answer had a wrong code or checksum; bit 18 there was no answer; bits 31:24 count the good answers. A bad answer never changes the value.
  The value is the electrical period: `(value & 0x1FF) << (value >> 9)` microseconds, `0xFFF` when the motor stands still.
* **Requirement**: only a design whose motor pins can be released has the mode (`DSHOT_BIDIR = 1`); elsewhere bit 8 reads 0 and has no effect.
* **Requirement (board)**: the motor lines need a pull-up to 3.3 V, not a pull-down: nobody drives them between the command and the answer. The ESC's
  answer must not be above 3.3 V. A steady level is no command, so a line that is high before the design loads does not start a motor; to be confirmed on the bench without propellers.
* **Status**: in simulation, against an ESC model written from the published protocol. No ESC has been connected.
* **Verified by**: `cocotb-regression` (`test_asp_dshot_bidir_cocotb`)
* **Implementation Target**: `rtl/motor/asp_dshot_core.sv`

### `[SPEC-FAB-14]` The FPGA's Side of the Link Rules
* **Requirement**: only a packet's valid flag depends on the CRC result. The data register loads without waiting for it, because the result would otherwise have to reach 480 flip-flops in one clock.
* **Requirement**: the FPGA keeps `[SPEC-TLP-LINK-01]`: a queue of 16 packets each way (`asp_tlp_fifo`), errors reported once, and an end to every register access after at most 256 clocks.
* **Why**: found on the bench on 2026-12-24. There was room for one packet each way, so overlapping requests were lost; a read of an address no block has stopped the link until the FPGA was
  loaded again; the error flags never cleared; and a packet of higher priority could take the place of the one being read.
* **Verified by**: `host-tests` (`tests/test_link_stress.py`), `cocotb-regression` (`test_asp_router_cocotb`)
* **Implementation Target**: `rtl/asp_tlp_fifo.sv`, `rtl/asp_router.sv`, `rtl/asp_wishbone_master.sv`, `rtl/spi/asp_spi_frontend.sv`
