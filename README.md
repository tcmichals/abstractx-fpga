# abstractx-fpga

The FPGA half of [AbstractX](https://github.com/tcmichals/AbstractX): a tested framework that carries 64-byte packets (TLPs, modelled on PCIe)
over SPI or AXI, and a library of small hardware blocks that attach to it. A Python host drives the real RTL under Verilator.

The framework stays fixed. New function arrives as a small block on a standard socket, so swapping or adding IP stays cheap.
There is no PIO here: on these FPGAs small custom Verilog is the better fit ([`[SPEC-FAB-02]`](docs/SPECIFICATION.md)).

> **Status: early.** The link, the board LEDs and the NeoPixels run on a Tang Nano 20K connected to a Radxa Cubie A7Z (2026-12-24, on the bench).
> Everything else, motors and RC inputs included, has run in simulation only.

**Where to read:** [all documents](#documents) | [how the host link works, with pictures](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md#3-the-dual-spi-link)
| [registers and blocks](docs/SPECIFICATION.md) | [wiring and pins of the Nano 20K](hw/tang_nano20k/SPECIFICATION.md)

## How it fits together

```
 host (MCU or Linux)             Zynq PS
        | SPI                       | AXI / AXI-Stream
        v                           v
 asp_spi_frontend           asp_axi_lite_bridge, asp_axi_dma     <- only the transport differs
        |                           |
        +------------+--------------+
                     | 64-byte TLPs on AXI-Stream
                     v
                 asp_router  <---- IMU stream, serial stream
                     |
                     v
              asp_wishbone_master
                     | Wishbone
   +--------+--------+-------+--------+---------+
   |        |        |       |        |         |
  sys    IMU DMA   DShot    PWM     UART    NeoPixel
                                decode
```

The way of a packet over dual SPI, with the queues and the interrupt. Commands, timing and draining are in
[chapter 3 of the bus specification](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md#3-the-dual-spi-link):

![Programs, send queue and link task on the A7Z; SPI frontend, two queues of 16, router, blocks and arbiter in the FPGA; INT_REQ wakes the link task](docs/tier2_contracts/assets/dual-spi-overview.svg)

Registers are on Wishbone, data is on AXI-Stream, and AXI appears only at the Zynq edge.

## Blocks

Addresses are offsets from `0x40000000`.

| Offset | Block | RTL | Own cocotb test | Through the Python host |
| :--- | :--- | :--- | :--- | :--- |
| `0x000` | System registers | `rtl/asp_sys_regs.sv` | yes | yes, SPI and AXI |
| `0x100` | IMU auto-DMA | `rtl/imu/asp_imu_auto_dma.sv` | yes | not yet |
| `0x200` | DShot motors | `rtl/motor/asp_dshot_core.sv` | yes | yes, frame decoded at the pin, stops 20 ms after the last command, SPI and AXI |
| `0x300` | PWM decoder | `rtl/pwm/asp_pwm_decoder.sv` | yes | not yet |
| `0x400` | DShot / serial pin mux | planned | | |
| `0x500` | UART | `rtl/serial/asp_uart_core.sv` | **no** | not yet |
| `0x600` | NeoPixel, RGB and RGBW | `rtl/led/asp_neopixel_core.sv` | yes, bits decoded at the pin | register writes from the studio |

See [TODO.md](TODO.md) for what is next.

## Getting started

You need [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) (Verilator, Icarus Verilog, cocotb) and [uv](https://docs.astral.sh/uv/).
The commands below expect OSS CAD Suite in `~/.tools/oss-cad-suite`.

```bash
git clone https://github.com/tcmichals/abstractx-fpga.git
cd abstractx-fpga
source ~/.tools/oss-cad-suite/environment

python3 tools/run_cocotb.py    # RTL tests, one block at a time
uv run pytest                  # the whole design under Verilator, over SPI and AXI
```

## Talk to the RTL from Python

Each design is a JSON file, so the same code runs on either transport. The first run builds the Verilator model into `build/sim/`.

```python
from axfpga.host import FpgaHost

host = FpgaHost.simulated("spi_fabric")     # or "axi_fabric"
print(hex(host.read("sys_regs.id_rev")))    # 0xabf10164
host.write("sys_regs.scratch", 0x12345678)
print(hex(host.read("sys_regs.scratch")))   # 0x12345678
host.close()
```

* `cores/*.json` describes a block: its RTL files, pins and registers.
* `designs/*.json` describes a build: the top, the transport, the clock, and which blocks sit at which address.

## Add a block

The block gets a Wishbone slave port, `clk`, `rst_n`, `CLK_FREQ_HZ`, its own pins and, if it needs one, a TLP stream.
Write the requirement, the RTL, a cocotb test and a core JSON file. The steps are in [docs/ADDING_A_BLOCK.md](docs/ADDING_A_BLOCK.md).

## Repository layout

| Path | Contents |
| :--- | :--- |
| `rtl/` | The framework and the blocks |
| `hw/` | Board tops, pin files and the build (`make -f hw/Makefile tang9k`) |
| `cores/`, `designs/` | JSON descriptions of blocks and builds |
| `src/axfpga/` | Python: TLP format, simulator wrapper, SPI and AXI transports, host API |
| `sim/cocotb/`, `tests/` | RTL tests and whole-design host tests |
| `include/` | The TLP format for C and C++ |
| `tools/` | Test runner and SpecTrace (requirement tracing) |
| `docs/` | Specifications |

Board tops exist for Tang Nano 9K and 20K, Tang Primer 20K and 25K, CYC1000 and QMTECH Zynq-7020.
[hw/primer25k/CARRIER.md](hw/primer25k/CARRIER.md) has the pin map for a carrier board with the Primer 25K core module.
`hw/tang9k/tang9k.cst` does not currently pass Gowin's checks, see [TODO.md](TODO.md).

## Documents

| Document | What is in it |
| :--- | :--- |
| **How it works** | |
| [docs/SPECIFICATION.md](docs/SPECIFICATION.md) | The framework, the block socket, the address map, the Python host and the studio |
| [docs/tier2_contracts/TLP_BUS_SPECIFICATION.md](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md) | The 64-byte packet, and the link to the host |
| - [Frames and commands](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md#spec-tlp-dspi-01-frames-and-commands) | Dual SPI commands and bytes |
| - [Timing](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md#spec-tlp-time-01-timing) | Every limit, and what sets the speed |
| - [Interrupt and draining](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md#spec-tlp-int-01-interrupt-and-draining) | How the interrupt works and how the host empties the queue |
| - [Rules for both sides](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md#spec-tlp-link-01-rules-between-the-host-and-the-fpga) | Ready, queues, errors, tags |
| **Boards** | |
| [hw/tang_nano20k/SPECIFICATION.md](hw/tang_nano20k/SPECIFICATION.md) | Tang Nano 20K, with the pins to the Cubie A7Z |
| [hw/primer25k/SPECIFICATION.md](hw/primer25k/SPECIFICATION.md), [CARRIER.md](hw/primer25k/CARRIER.md) | Tang Primer 25K and its carrier board |
| [hw/zynq7000/qmtech_zynq7020/SPECIFICATION.md](hw/zynq7000/qmtech_zynq7020/SPECIFICATION.md), [RTL](hw/zynq7000/qmtech_zynq7020/rtl/README.md) | QMTECH Zynq-7020 |
| **Working on it** | |
| [docs/ADDING_A_BLOCK.md](docs/ADDING_A_BLOCK.md) | Add a hardware block, step by step |
| [rtl/README.md](rtl/README.md), [sim/cocotb/README.md](sim/cocotb/README.md) | The RTL files and their tests |
| [AGENTS.md](AGENTS.md) | Development rules: spec first, tests as evidence, no unverified claims |
| [TODO.md](TODO.md), [engineering_log.md](engineering_log.md) | What is next; measurements and lessons with date and tool |

The host's side of the link is in [AbstractX](https://github.com/tcmichals/AbstractX), `targets/allwinner_e902/SPECIFICATION.md`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
