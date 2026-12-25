# AbstractX Universal 64-Byte TLP Bus Specification

[All documents](../../README.md#documents)

**Document:** `docs/tier2_contracts/TLP_BUS_SPECIFICATION.md`  
**Status:** Authoritative Foundation (Tier 2 SSOT)  
**Consolidates:** `ASP_PROTOCOL.md`, `ASP_SPEC_DIRECTION.md`, `ASP_SPI_REGISTER_MAP.md`, `ASP_SPI_TRANSPORT.md`

---

## 1. Universal Data Plane: The 64-Byte TLP

AbstractX establishes a universal, symmetrical data plane across FPGAs, microcontrollers, and Linux hosts using fixed **64-byte Transaction Layer Packets (TLP)**:

```
 0                   1                   2                   3
 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|  Packet Type  |     Flags     |      Tag       |    Channel    |  Byte 0..3 (Header)
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                      Target Address                           |  Byte 4..7 (Header)
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|      Payload Length (DWORDs)  |          Sequence ID          |  Byte 8..11 (Header)
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|               Hardware Timestamp Low (Nanoseconds)            |  Byte 12..15 (Header)
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|               Hardware Timestamp High (Nanoseconds)           |  Byte 16..19 (Header)
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                                                               |  Byte 20..59 (Payload)
|               Binary CTF 1.8 Payload (40 Bytes)               |
|                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|              Transport Integrity / Reserved Footer           |  Byte 60..63 (Footer)
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
```

### 1.1 Transport integrity profiles

The 64-byte shape and field offsets never change: 20-byte header, 40-byte
payload, and a 4-byte footer. Footer semantics depend on the physical trust
boundary:

| Transport | Footer policy |
| :--- | :--- |
| Processor-local SPSC | Reserved and written as zero; no CRC calculation is required. |
| Processor-to-processor IPC in shared SRAM/DDR | Reserved and written as zero; IPC ownership/barrier rules are target-specific. |
| Processor-to-FPGA AXI, BRAM, HP/ACP DDR | Reserved and written as zero; FPGA memory/coherency rules are target-specific. |
| External SPI/Dual-SPI or UART/serial link | IEEE 802.3 CRC32 over bytes 0..59; receivers MUST reject a bad CRC before executing a request. |
| UDP/network export | Transport-profile decision; a sender claiming CRC protection MUST populate and verify the footer. |

Internal ownership barriers, FIFO handshakes, and DMA cache maintenance are
mandatory and are not replaced by CRC. The C ABI retains the member name
`crc32` for layout compatibility even when the trusted-internal profile writes
zero to that footer.

This table shares only the integrity-footer policy. It does not merge target
architectures: Allwinner E906 remoteproc IPC and Zynq PS↔PL AXI/BRAM transport
have separate memory maps, cache rules, drivers, and specifications.

### 1.2 TLP Packet Operations (`PacketType`)
The values are those in `include/asp_tlp64.h`, which the RTL uses.
* `0x01 MemRd`: Memory-Mapped Register Read Request.
* `0x02 MemWr`: Memory-Mapped Register Write Request.
* `0x03 CplD`: Completion with Data (Response to `MemRd`).
* `0x04 Cpl`: Completion status.
* `0x10 DMA_Stream`: Autonomous streaming data packet (e.g. IMU Auto-DMA sample).
* `0x11 DMA_Cfg`: Configuration packet for Auto-DMA hardware engines.

### 1.3 Channel Identifiers (`Channel`)
The values are those in `include/asp_tlp64.h`. `asp_router` routes `0x01`, `0x02` and `0x05` on the way in and drops others.
* `0x01`: Control, the Wishbone gateway.
* `0x02`: Telemetry, the IMU Auto-DMA stream.
* `0x03`: Flight log stream.
* `0x04`: Debug trace.
* `0x05`: ESC serial tunnel.
* `0x06` / `0x07` / `0x08`: SPI, I2C and GPIO bridges (defined in the header, no RTL here).

---

## 2. Wishbone Gateway & Register Address Map

The address map is `[SPEC-FAB-04]` in `docs/SPECIFICATION.md`.

---

## 3. The dual SPI link

### 3.1 Scope and conventions

This chapter specifies the link between a host processor and the FPGA: signals, frames, timing, interrupt, and the behaviour required of both
ends. It is the only specification of that link. The host implementation is `hal::FpgaLink` in `AbstractX` (`[SPEC-E902-FPGA-01]`); the FPGA
implementation is `asp_spi_frontend`, `asp_tlp_fifo` and `asp_top` in this repository.

* **Shall** marks a requirement. Each one has a number, such as INT-3. The code that keeps it and the test that checks it carry the tag `@rule INT-3`, and
  `tests/test_rule_tags.py` fails if one is missing. Section 3.7 has an overview.
* **T** is one period of the FPGA clock `clk`.
* **Reference configuration**: Tang Nano 20K and Cubie A7Z, `clk` = 108 MHz (T = 9.26 ns), SCLK = 10 MHz, `DUAL_TURNAROUND = 4`, `CS_FILTER = 6`.
* Hexadecimal values are written `0xA0`. Bit 7 is the most significant bit of a byte.

| To find | Section |
|---|---|
| Signals and pins | [3.2](#32-signals) |
| Commands and bytes | [3.3](#spec-tlp-dspi-01-frames-and-commands) |
| Timing parameters and the speed limit | [3.4](#spec-tlp-time-01-timing) |
| Interrupt and emptying the queue | [3.5](#spec-tlp-int-01-interrupt-and-draining) |
| Errors and recovery | [3.6](#36-errors-and-recovery) |
| Verification, and what is not verified | [3.7](#37-verification) |

![Programs put packets in the send queue; the link task sends them over dual SPI to the FPGA's frontend, queue, router and blocks; answers and sensor packets go through the arbiter and the second queue, whose INT_REQ wakes the link task to read them](assets/dual-spi-overview.svg)

*Figure 1. Path of a packet from a program to an FPGA register, and of the answer back.*

### 3.2 Signals

![CS and SCLK from the A7Z to the FPGA, IO0 and IO1 both ways, INT_REQ from the FPGA, and ground, with the pin numbers on both boards](assets/dual-spi-wires.svg)

*Figure 2. Connections in the reference configuration.*

| Signal | Driver | Idle level | Function |
|---|---|---|---|
| `CS` | host | high | Frame select. Low for exactly one command |
| `SCLK` | host | low | Clock, SPI mode 0: both ends sample on the rising edge. The host changes its data after the falling edge, the FPGA after the rising edge (TURN-4) |
| `IO0` | host; FPGA in read data | not driven | Command, and the even bit of each data pair |
| `IO1` | host in write data; FPGA in read data | not driven | The odd bit of each data pair |
| `INT_REQ` | FPGA | low | High while a packet waits for the host |
| `GND` | - | - | Common reference. The link does not work reliably without it |

All signals are 3.3 V LVCMOS.

### `[SPEC-TLP-DSPI-01]` Frames and commands

| Code | Command | Data phase | SCLK periods | Duration at 10 MHz |
|---|---|---|---:|---:|
| `0xA0` | Status | 1 dummy byte, then 4 bytes from the FPGA | 28 | 2.8 µs |
| `0xA1` | Write packet | 64 bytes from the host | 264 | 26.4 µs |
| `0xA2` | Read packet | 1 dummy byte, then 64 bytes from the FPGA | 268 | 26.8 µs |

| Status byte | Name | Value |
|---:|---|---|
| 0 | Version | `0x64` |
| 1 | Flags | bit 7 overflow, bit 6 CRC error, bit 5 ready, bit 4 packet waiting, bits 3 to 0 zero |
| 2 | Waiting | Packets in the queue to the host, 0 to 16 |
| 3 | End mark | `0x08` |

* **DSPI-1** A frame shall be: `CS` low, one command byte, the data phase, `CS` high. Bytes go in ascending order, most significant bit first.
* **DSPI-2** The command byte shall use `IO0` only, one bit per clock. The data phase shall use both wires, two bits per clock: bits 7 and 6, 5 and 4,
  3 and 2, 1 and 0, with the odd bit on `IO1`.
* **DSPI-3** The FPGA shall take all status values at the last rising edge of the command byte.
* **DSPI-4** After an unknown command, and after the last bit of a frame, the FPGA shall ignore the wires until `CS` goes high.
* **DSPI-5** With no packet waiting, a packet read shall return 64 zero bytes. Their CRC is not valid, so the host cannot take them for a packet.
* **DSPI-6** A write that `CS` ends early shall have no effect and set no flag. A packet whose read is ended early shall stay in the queue, and the next
  read shall start again at its byte 0.
* **DSPI-7** The FPGA shall not drive `IO0` or `IO1` during the command and the dummy byte. Details: `[SPEC-TLP-TURN-01]`.

![Status read: the host sends A0 on IO0, nobody drives for one dummy byte, the FPGA drives both wires for 64 30 01 08 and releases them before CS goes high](assets/dual-spi-read.svg)

*Figure 3. Status read with one packet waiting, recorded from the simulated FPGA. A packet read has 64 bytes in place of 4.*

* **Method**: `Test`
* **Verified by**: `host-tests` (`tests/test_dual_spi.py`), `cocotb-regression` (`test_asp_spi_pins_cocotb`)

### `[SPEC-TLP-TIME-01]` Timing

The FPGA has no clock domain for SCLK. It samples every input with `clk`, so its limits are multiples of T.

| Symbol | Parameter | Min | Max | Reference limit | Reference link |
|---|---|---:|---:|---:|---:|
| t<sub>CSS</sub> | `CS` low to the first SCLK rising edge | 5 T | - | 46.3 ns | ≥ 50 ns |
| t<sub>CSH</sub> | Last SCLK falling edge to `CS` high | 1 T | - | 9.3 ns | > 100 ns |
| t<sub>CSW</sub> | `CS` high between frames | (`CS_FILTER` + 2) T | - | 74.1 ns | > 100 ns |
| t<sub>CH</sub>, t<sub>CL</sub> | SCLK high, SCLK low | 2 T | - | 18.5 ns | 50 ns |
| t<sub>CYC</sub> | SCLK period, in read data | t<sub>V</sub> + t<sub>PD</sub> + t<sub>SU</sub> | - | see below | 100 ns |
| t<sub>DS</sub>, t<sub>DH</sub> | Write data stable before and after the rising edge | 1 T | - | 9.3 ns | about 50 ns |
| t<sub>V</sub> | SCLK rising edge to the next valid read data at the FPGA | - | 3 T | 27.8 ns | - |
| t<sub>HO</sub> | Read data held at the FPGA after the rising edge that samples it | 2 T | - | 18.5 ns | - |
| t<sub>PD</sub> | Delay of pins and wires, SCLK out and data back | - | - | - | about 15 ns |
| t<sub>SU</sub> | Setup time of the host's data input | - | - | - | not known |
| t<sub>GAP</sub> | Pause between the command and the data phase | 0 | no limit | - | about 1 µs |
| t<sub>PAUSE</sub> | Pause inside read data | - | 0 | 0 | 0 |
| t<sub>INT</sub> | Last rising edge of a register read request to `INT_REQ` high, queues empty | - | 12 T | 111 ns | - |

* **TIME-1** The host shall keep every minimum and maximum in the table.
* **TIME-2** The FPGA shall work at each of its limits.

![After the rising edge the FPGA needs up to 27.8 ns and the wires about 15 ns; about 57 ns are left before the host samples at the next rising edge, 100 ns](assets/dual-spi-timing.svg)

*Figure 4. t<sub>CYC</sub> limits the clock.*

**Maximum clock.** SCLK is limited by t<sub>CYC</sub> ≥ 3 T + t<sub>PD</sub> + t<sub>SU</sub>. In the reference configuration 57 ns remain for t<sub>SU</sub> at
10 MHz, and 7 ns at 20 MHz. A clock above 10 MHz has not been tried. If long wires cause errors, a slower clock is the first change to make.

> The values under *Reference link* come from register settings and estimates. They have not been measured with an oscilloscope.

* **Method**: `Test`
* **Verified by**: `host-tests` (`tests/test_dual_spi.py`: each limit of the FPGA, in simulation)

### `[SPEC-TLP-INT-01]` Interrupt and draining

![INT_REQ rises with the first packet and wakes the task, gives no edge for the second, and falls with the last bits; the task sleeps only after a status with 0 waiting](assets/dual-spi-drain.svg)

*Figure 5. Two packets fetched after one edge, then a third.*

* **INT-1** `INT_REQ` shall be high exactly while the number of waiting packets is not 0. It is a level, not a pulse per packet.
* **INT-2** The host shall interrupt on the rising edge. The handler shall not wait for the bus: it may start one status read, and nothing else.
* **INT-3** When woken, or when it has a packet to send, the link shall read the status and act on the first matching row, then repeat:

  | Status | Action |
  |---|---|
  | Not valid | Read the status again. After 3 in a row: stop, and look again after 10 ms |
  | Packets waiting | Read as many packets as the status says, check each CRC, pass them on |
  | Ready, and a packet to send | Write one packet |
  | Not ready, and a packet to send | Read the status again, up to 100 times |
  | None of these | Stop, and sleep |

  A host without room for a packet shall leave it in the FPGA, and start again when it has room.

* **INT-4** The link shall sleep only if its last status said 0 waiting and no edge came since that status began. It may write one packet in between. After any
  other status `INT_REQ` can still be high, and no edge would follow.
* **INT-5** The host's pin sampler shall detect a low level of 1 µs.
* **INT-6** A wake-up that the host cannot queue shall be kept and repeated.
* **INT-7** The link shall read the status once at its start, because `INT_REQ` can be high already.

**Why no packet is missed.** A status with 0 waiting proves that `INT_REQ` was low at the end of its command byte, and had been since the previous
packet, about 1 µs. By INT-5 the host has seen that low level. A later packet therefore causes a new edge. An edge while the link is
awake causes one more status read and nothing else.

**Time to drain.** A full queue of 16 takes 0.43 ms of SCLK: a status, 16 reads of 26.8 µs, and a status.

> **Open issue.** Reading has priority over sending, so a motor command can wait more than 0.43 ms behind a full queue. To be decided before the first flight.

* **Method**: `Test`
* **Verified by**: `host-tests` (`tests/test_dual_spi.py`, `tests/test_link_stress.py`)

### 3.6 Errors and recovery

| Event | FPGA | Host |
|---|---|---|
| Wrong CRC, host to FPGA | Drops the packet, sets the CRC error flag | Counts it; the request has no answer |
| Wrong CRC, FPGA to host | - | Drops the packet, counts it |
| Write while not ready | Can drop the packet, sets the overflow flag | Shall not happen (INT-3) |
| Address without a block | Answers a read with `0xFFFFFFFF` and flag bit 0; ignores a write | Passes the answer on |
| Block does not answer | Same, after 256 clocks | Passes the answer on |
| No FPGA, or not configured | - | Drops packets to send, counts them, looks again every 10 ms |
| Host restarts | Keeps waiting packets | Fetches them (INT-7) |
| Spike on `CS` | Ignores up to 38 ns (`[SPEC-TLP-CS-01]`) | - |

The error flags are cleared by the status read that reports them.

### 3.7 Verification

| Requirement | Test |
|---|---|
| DSPI-1 to DSPI-3 | `tests/test_dual_spi.py`: status and `INT_REQ` follow the queue |
| DSPI-4 to DSPI-6 | `tests/test_dual_spi.py`: unknown commands, nothing waiting, short write, read cut short |
| DSPI-7 | `test_asp_spi_pins_cocotb`; `AbstractX` `sim/test_e902_fpga_cosim.cpp` counts wires driven from both ends |
| TIME-1 | Not verified. The host's edges have not been measured |
| TIME-2 | `tests/test_dual_spi.py`: each time at its limit, and one case just beyond |
| INT-1 | `tests/test_dual_spi.py` |
| INT-2 to INT-4, INT-6, INT-7 | `AbstractX` `sim/test_e902_fpga_cosim.cpp`: the E902's driver and link code against this RTL. The limit of 100 status reads (INT-3) is not tested |
| INT-5 | Inspection: the E902 samples the pin at 24 MHz (42 ns). Its 32 kHz reset default would not be enough |
| TURN-4 | `tests/test_dual_spi.py`: the shortest period, and the hold time |
| TURN-1 to TURN-3, CS-1 | `test_asp_spi_pins_cocotb`; `sim/test_e902_fpga_cosim.cpp` |
| LINK-1 to LINK-8 | `tests/test_link_stress.py`, `tests/test_dual_spi.py`, `tests/test_host.py`; `sim/test_e902_fpga_cosim.cpp` |
| Section 3.6 | `tests/test_link_stress.py`; `sim/test_e902_fpga_cosim.cpp` |

`tools/render_spi_waves.py` writes figures 3 to 5, and a test compares them with the RTL. Figures 1 and 2 come from their `*.diagram.yaml` files
(`AbstractX/tools/render_diagrams.py`).

## 4. Requirement Traceability

### `[SPEC-TLP-CRC-01]` External SPI CRC and Internal Footer
* SPI/Dual-SPI ingress frames MUST carry the IEEE 802.3 CRC32 of wire bytes 0–59 in little-endian byte order at bytes 60–63 (byte 60 = CRC bits 7:0). The receiver MUST validate the CRC before asserting the internal TLP valid signal.
* After successful validation, the receiver MUST pass bytes 0–59 unchanged and replace bytes 60–63 with zeroes, because CRC is limited to the external transport boundary and the internal TLP footer is reserved.
* SPI/Dual-SPI egress MUST compute the wire CRC over internal bytes 0–59 and transmit it in bytes 60–63, regardless of the internal reserved-footer value.
* The CRC MUST be computed incrementally, at most one byte (8 bit-steps) per clock: on ingress each received byte updates a running CRC register; on egress each byte updates it as it leaves, and bytes 60–63 come from that register. A single-cycle CRC over all 60 bytes is not allowed: it unrolls 480 bit-steps into one combinational path (measured 2026-10-14 on GW2A-18: Fmax 13.7 MHz, below the Tang Nano 20K's 27 MHz clock).
* An egress read with no TLP pending returns 64 zero bytes (no CRC), as before.
* **Refines**: `[SPEC-TLP-01]`
* **Method**: `Test`
* **Verified by**: `cocotb-regression` (`test_asp_spi_frontend_cocotb`, `test_asp_tlp_64b_cocotb`: CRC checked against `zlib.crc32`), `fpga-fit` (Fmax)

### `[SPEC-TLP-ORDER-01]` Byte order: as AbstractX
* **Requirement**: header fields, register values in the payload and the CRC are little-endian, as in AbstractX's
  `TLP_BUS_SPECIFICATION.md` 1.0 (owner decisions 2026-11-05 and 2026-11-06). Sensor and stream bytes keep the sensor's order.
  Address `0x40000008` is `08 00 00 40` at bytes 4 to 7. Until 2026-12-24 this repository was big-endian, so AbstractX's packets
  would have failed the CRC check.
* **Requirement**: inside the RTL, byte 0 of a packet is at `[511:504]`; only the values are swapped.
* **Method**: `Test`
* **Verified by**: `cocotb-regression` (`test_asp_wishbone_master_cocotb`, `test_asp_tlp_64b_cocotb`, `test_asp_spi_frontend_cocotb`), `host-tests`

### `[SPEC-TLP-TURN-01]` Who drives the data wires in a dual read
* **TURN-1** With `DUAL_TURNAROUND = 4`, the first byte of a dual read (`0xA0`, `0xA2`) shall be a dummy byte: neither end drives it, and the host drops
  it. The FPGA shall not drive before the last rising edge of the dummy byte, because the host can still drive `IO0` after the command.
* **TURN-2** The FPGA shall drive the last bits until the rising edge that samples them, and shall release both wires within 3 T after it. The host's
  controller takes `IO0` back when its clock stops, before `CS` goes high.
* **TURN-3** The host shall not drive a data wire, and shall not pause the clock, from the first clock of the dummy byte to the last of the data.
* **TURN-4** With `DUAL_TURNAROUND = 4`, the FPGA shall put the first bit pair on the wires after the last rising edge of the dummy byte, and each next pair
  after the rising edge that samples the one before. The data then has a whole SCLK period to reach the host, not half of one.
* **Configuration**: the default, `DUAL_TURNAROUND = 0`, has no dummy byte, and the FPGA changes its data after the falling edge. Both ends can then drive `IO0`; do not use it with an E902 host.
* **Method**: `Test`
* **Verified by**: `cocotb-regression` (`test_asp_spi_pins_cocotb`: 108 MHz clock, 10 MHz SCLK, 15 ns delay). In use on a Tang Nano 20K since 2026-12-24.

### `[SPEC-TLP-LINK-01]` Rules between the host and the FPGA
* **LINK-1** The host shall read the status before each packet it writes. A status without `0x64` and `0x08` in their places means there is no FPGA.
* **LINK-2** The host shall write only when the status says ready. Ready means room for at least one packet. The FPGA can drop a packet written without
  it, and then shall set the overflow flag.
* **LINK-3** The FPGA shall hold up to 16 packets in each direction, and shall keep the order of the packets on one channel.
* **LINK-4** A packet shall leave the queue to the host only when all its 64 bytes were put on the wires. The packet being read shall not change, whatever
  arrives meanwhile.
* **LINK-5** A packet with a wrong CRC shall have no effect at either end.
* **LINK-6** Each error flag shall be reported in one status read and then cleared.
* **LINK-7** Every register read shall be answered exactly once. An address without a block, or a block that does not answer within 256 clocks, shall give
  the data `0xFFFFFFFF` and flag bit 0 in the answer. A write there shall have no effect. The link shall go on.
* **LINK-8** Tags `0x00` to `0xFD` shall belong to programs on Linux and the PC, `0xFE` to the PC's transport, and `0xFF` to the E902 firmware.
* **Method**: `Test`
* **Verified by**: `host-tests` (`tests/test_link_stress.py`, `tests/test_dual_spi.py`), and in `AbstractX` `sim/test_e902_fpga_cosim.cpp`

### `[SPEC-TLP-CS-01]` Short spikes on CS
* **CS-1** The FPGA shall take `CS` as released only after `CS_FILTER` more clocks high. The default, 0, has no filter.
* **Rationale**: on the bench (Tang Nano 20K, jumper wires, 2026-12-24) `IO0` and `IO1` switching together at 8 mA put spikes on `CS` that the FPGA read
  as high, and every packet read stopped after its first `11` pair. One wire alone did not.
* **Method**: `Test`
* **Verified by**: `cocotb-regression` (`test_asp_spi_pins_cocotb`: spikes of 5 to 38 ns after every bit pair, `CS_FILTER = 6` at 108 MHz).

```mermaid
flowchart LR
  SPI[External SPI frame<br/>60-byte payload + CRC32] --> Verify{CRC valid?}
  Verify -->|No| Reject[Drop frame]
  Verify -->|Yes| Normalize[Preserve bytes 0-59<br/>zero internal footer]
  Normalize --> TLP[Trusted internal 64-byte TLP]
  TLP --> Egress[Compute CRC32 for SPI wire frame]
```
