# RTL

[All documents](../README.md#documents)

The framework and the blocks. The requirements are in [docs/SPECIFICATION.md](../docs/SPECIFICATION.md) and the packet format is in
[TLP_BUS_SPECIFICATION.md](../docs/tier2_contracts/TLP_BUS_SPECIFICATION.md).

## Framework

| File | Role |
| :--- | :--- |
| [`asp_top.sv`](asp_top.sv) | SPI build: connects the framework and the blocks |
| [`spi/asp_spi_frontend.sv`](spi/asp_spi_frontend.sv) | SPI transport |
| [`spi/asp_spi_reg_bank.sv`](spi/asp_spi_reg_bank.sv) | SPI register bank |
| [`asp_axi_lite_bridge.sv`](asp_axi_lite_bridge.sv) | AXI-Lite transport (Zynq) |
| [`asp_axi_dma.sv`](asp_axi_dma.sv) | Writes TLPs into host memory (Zynq) |
| [`asp_router.sv`](asp_router.sv) | Routes 64-byte TLPs between the transport and the blocks |
| [`asp_axis_fifo.sv`](asp_axis_fifo.sv) | AXI-Stream FIFO |
| [`asp_wishbone_master.sv`](asp_wishbone_master.sv) | TLP to Wishbone, with completions for reads |
| [`asp_ila_trace.sv`](asp_ila_trace.sv) | Trace capture |

## Blocks

Offsets from `0x40000000`; the address map is `[SPEC-FAB-04]`.

| Offset | File | Function |
| :--- | :--- | :--- |
| `0x000` | [`asp_sys_regs.sv`](asp_sys_regs.sv) | ID, scratch and timebase registers |
| `0x100` | [`imu/asp_imu_auto_dma.sv`](imu/asp_imu_auto_dma.sv) | IMU SPI master that streams samples as TLPs |
| `0x200` | [`motor/asp_dshot_core.sv`](motor/asp_dshot_core.sv) | DShot motor output |
| `0x300` | [`pwm/asp_pwm_decoder.sv`](pwm/asp_pwm_decoder.sv) | RC PWM decoder |
| `0x500` | [`serial/asp_uart_core.sv`](serial/asp_uart_core.sv) | UART |
| `0x600` | [`led/asp_neopixel_core.sv`](led/asp_neopixel_core.sv) | NeoPixel driver |

To add a block, follow [docs/ADDING_A_BLOCK.md](../docs/ADDING_A_BLOCK.md).
