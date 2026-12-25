// Copyright (C) 2026 Tim Michals
// SPDX-License-Identifier: GPL-3.0-or-later
//
// Tang Nano 20K on the Cubie A7Z: Dual-SPI and INT_REQ to the E902, 4 DShot motors,
// 6 RC PWM inputs, NeoPixel strip, board LEDs.
// @impl [SPEC-TN20K-04] hw/tang_nano20k/SPECIFICATION.md

`default_nettype none

module top_tang_nano20k_link (
    input  wire       i_clk,        // 27 MHz
    input  wire       i_spi_sclk,
    input  wire       i_spi_cs_n,
    inout  wire       io_spi_io0,
    inout  wire       io_spi_io1,
    output wire       o_int_req,
    output wire       o_neopixel_pin,    // strip
    output wire       o_neopixel_board,  // on-board WS2812, same data
    inout  wire [3:0] io_motor_pins,     // the ESC answers on the same wire
    input  wire [5:0] i_pwm_pins,
    output wire [5:0] o_led_n       // SYS_LED_CTRL 0x4000000C bits 0..5; 0 = on
);
    // @impl [SPEC-TN20K-05] hw/tang_nano20k/SPECIFICATION.md
    localparam int CLK_HZ = 81_000_000;

    // 27 MHz x 3. A read bit leaves up to 3 of these clocks (37 ns) after the rising edge of SCLK; the host
    // samples 100 ns after it at 10 MHz ([TURN-4]).
    // Not 54 MHz: the wires would be released too late after a read ([TURN-2]).
    // Not 108 MHz: nextpnr reported 126 MHz, but on the board register reads came back damaged (2026-12-25).
    wire clk;
    wire locked;
    rPLL #(
        .FCLKIN("27.0"), .IDIV_SEL(0), .FBDIV_SEL(2), .ODIV_SEL(8)
    ) u_pll (
        .CLKIN(i_clk), .CLKOUT(clk), .LOCK(locked),
        .CLKOUTP(), .CLKOUTD(), .CLKOUTD3(),
        .RESET(1'b0), .RESET_P(1'b0), .CLKFB(1'b0),
        .FBDSEL(6'b0), .IDSEL(6'b0), .ODSEL(6'b0),
        .PSDA(4'b0), .DUTYDA(4'b0), .FDLY(4'b0)
    );

    // Power-on reset: 0.8 ms of locked clock
    logic [1:0]  lock_sync = 2'b00;
    logic [15:0] por_cnt   = 16'd0;
    logic        rst_n     = 1'b0;
    always_ff @(posedge clk) begin
        lock_sync <= {lock_sync[0], locked};
        if (!lock_sync[1]) begin
            por_cnt <= 16'd0;
            rst_n   <= 1'b0;
        end else if (&por_cnt) rst_n <= 1'b1;
        else por_cnt <= por_cnt + 16'd1;
    end

    assign o_neopixel_board = o_neopixel_pin;

    // @impl [SPEC-FAB-16] docs/SPECIFICATION.md
    wire [3:0] motor, motor_oe;
    for (genvar m = 0; m < 4; m++) begin : gen_motor
        assign io_motor_pins[m] = motor_oe[m] ? motor[m] : 1'bz;
    end

    asp_top #(
        .IMU_ENABLE     (1'b0),       // the A7Z's E902 reads the IMU
        .DSHOT_BIDIR    (1'b1),
        .DUAL_SPI_ENABLE(1'b1),
        .DUAL_TURNAROUND(4),          // one dummy byte before read data
        .CS_FILTER      (5),          // CS spikes up to 55 ns
        .CLK_FREQ_HZ    (CLK_HZ),
        .NUM_PWM_INPUTS (6)
    ) u_asp_top (
        .clk           (clk),
        .rst_n         (rst_n),
        .spi_sclk      (i_spi_sclk),
        .spi_cs_n      (i_spi_cs_n),
        .spi_io0       (io_spi_io0),
        .spi_io1       (io_spi_io1),
        .imu_sclk      (),
        .imu_cs_n      (),
        .imu_mosi      (),
        .imu_miso      (1'b1),
        .imu_int_i     (1'b0),
        .o_motor_pins  (motor),
        .o_motor_oe    (motor_oe),
        .i_motor_pins  (io_motor_pins),
        .o_neopixel_pin(o_neopixel_pin),
        .i_pwm_pins    (i_pwm_pins),
        .i_uart_rx     (1'b1),
        .o_uart_tx     (),
        .o_led         (o_led_n),
        .o_debug_pins  (),
        .o_int_req     (o_int_req)
    );
endmodule

`default_nettype wire
