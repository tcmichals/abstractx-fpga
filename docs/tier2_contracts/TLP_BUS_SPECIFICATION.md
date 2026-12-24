# AbstractX Universal 64-Byte TLP Bus Specification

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

## 3. Physical Transport: Dual-SPI & Single-SPI Modes

* **Clock Speed**: Up to 50 MHz clocking.
* **Burst Commands**:
  * `0xA1 TLP_WRITE_BURST`: Followed by 64 bytes of outgoing TLP.
  * `0xA2 TLP_READ_BURST`: Followed by 64 bytes of incoming TLP clocked from FPGA FIFO.
* **Dual-SPI Pinout**: `MOSI` (IO0) and `MISO` (IO1) operate in parallel during data burst phases, doubling bus throughput to 100 Mbps at 50 MHz.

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
* **Requirement**: with `DUAL_TURNAROUND = 4`, the first byte of a dual read (`0xA0`, `0xA2`) is a dummy byte: nobody
  drives it and the host drops it. The FPGA must not drive before the end of that byte, because the host may still
  drive IO0 after the command. The default, 0, keeps the old frame without a dummy byte; there both ends can drive IO0.
* **Requirement**: the FPGA drives the last bits of a read until CS goes high.
* **Method**: `Test`
* **Verified by**: `cocotb-regression` (`test_asp_spi_pins_cocotb`: 108 MHz clock, 10 MHz SCLK, 15 ns delay). Not measured on a board.

### `[SPEC-TLP-CS-01]` Short spikes on CS
* **Requirement**: CS counts as released only after `CS_FILTER` more FPGA clocks high. The default, 0, has no filter.
  The host keeps CS high longer than that between transfers.
* **Why**: on the bench (Tang Nano 20K, jumper wires, 2026-12-24) IO0 and IO1 switching together at 8 mA put spikes on
  CS that the FPGA read as high, and every packet read stopped after its first `11` pair. One line alone did not.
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
