// Copyright (C) 2026 Tim Michals
// SPDX-License-Identifier: GPL-3.0-or-later
//
// Sipeed Tang Primer 25K with its dock: motor and RC board of the Cubie A7Z.
// @impl [SPEC-TP25K-02] [SPEC-TP25K-03] hw/primer25k/SPECIFICATION.md

`default_nettype none

module top_primer25k (
    input  wire       i_clk,        // 50 MHz

    // Link to the A7Z's E902
    input  wire       i_spi_sclk,
    input  wire       i_spi_cs_n,
    inout  wire       io_spi_io0,
    inout  wire       io_spi_io1,
    output wire       o_int_req,

    output wire [3:0] o_motor_pins,
    output wire       o_neopixel_pin,
    output wire       o_uart_tx,
    input  wire       i_uart_rx,
    input  wire [5:0] i_pwm_pins,

    output wire       o_led,
    output wire [2:0] o_debug_pins
);
    localparam int CLK_HZ = 50_000_000;

    // Power-on reset, 1.3 ms. No button: see the spec.
    logic [15:0] por_cnt = 16'd0;
    logic        rst_n   = 1'b0;
    always_ff @(posedge i_clk) begin
        if (&por_cnt) rst_n   <= 1'b1;
        else          por_cnt <= por_cnt + 16'd1;
    end

    // Heartbeat, 1 Hz
    logic [24:0] hb_cnt = 25'd0;
    logic        hb_led = 1'b0;
    always_ff @(posedge i_clk) begin
        if (hb_cnt == 25'(CLK_HZ / 2 - 1)) begin
            hb_cnt <= 25'd0;
            hb_led <= ~hb_led;
        end else begin
            hb_cnt <= hb_cnt + 25'd1;
        end
    end
    assign o_led = hb_led;

    wire [3:0] debug;
    assign o_debug_pins = debug[2:0];

    asp_top #(
        .DUAL_SPI_ENABLE(1'b1),
        .CLK_FREQ_HZ    (CLK_HZ),
        .NUM_PWM_INPUTS (6)
    ) u_asp_top (
        .clk           (i_clk),
        .rst_n         (rst_n),
        .spi_sclk      (i_spi_sclk),
        .spi_cs_n      (i_spi_cs_n),
        .spi_io0       (io_spi_io0),
        .spi_io1       (io_spi_io1),
        .imu_sclk      (),              // the IMU is on the E902
        .imu_cs_n      (),
        .imu_mosi      (),
        .imu_miso      (1'b1),
        .imu_int_i     (1'b0),
        .o_motor_pins  (o_motor_pins),
        .o_neopixel_pin(o_neopixel_pin),
        .i_pwm_pins    (i_pwm_pins),
        .i_uart_rx     (i_uart_rx),
        .o_uart_tx     (o_uart_tx),
        .o_led         (),
        .o_debug_pins  (debug),
        .o_int_req     (o_int_req)
    );
endmodule

`default_nettype wire
