# abstractx-fpga

**Extra hardware for a small computer, in an FPGA.** A processor is good at decisions and poor at doing six things at the same microsecond. This project puts the
exact-timing work into a cheap FPGA: motor signals, RC receiver pulses, LED strips, serial ports. The processor only reads and writes registers.

The first use is a 250-class quadcopter: [INAV](https://github.com/iNavFlight/inav) runs on a Radxa Cubie A7Z, and a Tang Nano 20K drives its motors, reads its RC receiver and lights
its LED strip. Nothing here is special to a quadcopter. It is the FPGA half of [AbstractX](https://github.com/tcmichals/AbstractX), and builds and tests without it.

> **Status: early, not ready to fly.** See [what works today](#what-works-today).

## What it does

![A host sends packets over SPI or AXI; router, Wishbone master and bus bring them to the blocks for system registers, IMU, motors, RC inputs, UART and NeoPixels](docs/assets/architecture.svg)

The same in detail, with every module and pin of the Tang Nano 20K design:

![All parts of the Nano 20K design with their modules and pins](hw/tang_nano20k/assets/inside.svg)

What happens when a program sets the speed of motor 1:

1. The program writes a number to register `0x40000210`. The host software puts address and number into a **packet** of 64 bytes.
2. The packet goes over the SPI wires, with a checksum. The **SPI frontend** collects the bits and throws the packet away if the checksum is wrong.
3. The **router** looks at the packet's channel and passes it on. The **Wishbone master** turns it into a write on the register bus.
4. The address selects the **motor block**, which keeps the number.
5. From then on the motor block sends that speed to the motor controller 1,000 times a second by itself. If no new number comes for 20 ms, it stops the motor.

How the address finds the register, and which blocks can send packets by themselves: [`[SPEC-FAB-04]` and `[SPEC-FAB-17]`](docs/SPECIFICATION.md).

A read works the same way, and the answer comes back as a packet. The `INT_REQ` wire tells the host that one is waiting.

On a Zynq chip the processor sits next to the FPGA and uses AXI instead of SPI. Everything behind the first step is the same.

## What works today

| Block | Offset | What it is for | Simulation | On a real board |
| :--- | :--- | :--- | :--- | :--- |
| Dual SPI link | | Packets to and from the host | tested | Nano 20K |
| System registers | `0x000` | Identity, test register, board LEDs | tested | Nano 20K |
| IMU | `0x100` | Reads a motion sensor by itself | tested | no; left out on the Nano 20K |
| Motors | `0x200` | DShot600, one-way and with speed answers | tested | not yet with a motor controller |
| RC inputs | `0x300` | Pulse widths from a receiver | tested | reads "no signal"; not yet with a receiver |
| UART | `0x500` | Serial port | **no test of its own** | no |
| NeoPixel | `0x600` | LED strips, RGB and RGBW | tested | Nano 20K |

Offsets are from `0x40000000`. Offset `0x400` is kept for a planned switch between motor and serial pins.

## Where it is going

The parts between the link and the blocks are being replaced. Packets now cross the chip 512 bits at a time, which limits the clock, and the bus logic is spread over the top module.
The plan, step by step in [TODO.md](TODO.md):

![Planned: SPI link or AXI DMA, register stages, packet queues, router, one bus controller, then Wishbone or AXI-Lite to the blocks; answers and streams return through an arbiter](docs/assets/architecture-planned.svg)

* Packets travel as a 32-bit **AXI-Stream**, registers stay on a simple bus, and one **bus controller** connects the two.
* The controller is the only part that knows the bus, so Wishbone can be exchanged for AXI-Lite.
* Register stages, queues, arbiter and bridge become a **library** of small parts that can be used elsewhere.

## How specification, code and tests belong together

Each behaviour is first written down as a rule with a number, then tested, then built. The number is in all three places, so a search for it finds them:

| Step | Example |
| :--- | :--- |
| Rule | [`[SPEC-FAB-11]`](docs/SPECIFICATION.md): motors stop when commands stop |
| Code | `// @impl [SPEC-FAB-11]` in `rtl/motor/asp_dshot_core.sv` |
| Test | `@verifies [SPEC-FAB-11]` in `sim/cocotb/test_asp_dshot_timeout_cocotb.py` |

**Where to start reading:** [how the host link works, with pictures](docs/tier2_contracts/TLP_BUS_SPECIFICATION.md#3-the-dual-spi-link)
| [registers and blocks](docs/SPECIFICATION.md) | [how we find faults](docs/DEBUGGING.md) | [wiring of the Nano 20K](hw/tang_nano20k/SPECIFICATION.md) | [all documents](#documents)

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
| [docs/DEBUGGING.md](docs/DEBUGGING.md) | How to look inside a running board, and four real faults with their clues |
| [docs/ADDING_A_BLOCK.md](docs/ADDING_A_BLOCK.md) | Add a hardware block, step by step |
| [rtl/README.md](rtl/README.md), [sim/cocotb/README.md](sim/cocotb/README.md) | The RTL files and their tests |
| [AGENTS.md](AGENTS.md) | Development rules: spec first, tests as evidence, no unverified claims |
| [TODO.md](TODO.md), [engineering_log.md](engineering_log.md) | What is next; measurements and lessons with date and tool |

The host's side of the link is in [AbstractX](https://github.com/tcmichals/AbstractX), `targets/allwinner_e902/SPECIFICATION.md`.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
