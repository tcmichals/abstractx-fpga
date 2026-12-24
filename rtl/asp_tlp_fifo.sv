// Copyright (C) 2026 Tim Michals
// SPDX-License-Identifier: GPL-3.0-or-later

`default_nettype none

// Queue of whole TLPs. The CRC footer (bits 31:0) is not stored: inside the FPGA it is zero.
// A packet offered at the output stays the same until it is taken.
// @impl [SPEC-FAB-14] docs/SPECIFICATION.md
// @rule LINK-3
module asp_tlp_fifo #(
    parameter int DEPTH_LOG2 = 4
) (
    input  wire          clk,
    input  wire          rst_n,
    input  wire  [511:0] s_tdata,
    input  wire          s_tvalid,
    output wire          s_tready,
    output wire  [511:0] m_tdata,
    output wire          m_tvalid,
    input  wire          m_tready,
    output wire  [7:0]   o_count
);
    logic [479:0] mem [0:(1 << DEPTH_LOG2) - 1];
    logic [DEPTH_LOG2:0] wr, rd;
    wire  [DEPTH_LOG2:0] used = wr - rd;

    assign s_tready = !used[DEPTH_LOG2];
    assign m_tvalid = (used != '0);
    assign m_tdata  = {mem[rd[DEPTH_LOG2-1:0]], 32'd0};
    assign o_count  = 8'(used);

    always_ff @(posedge clk) begin
        if (s_tvalid && s_tready) mem[wr[DEPTH_LOG2-1:0]] <= s_tdata[511:32];
    end
    always_ff @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wr <= '0;
            rd <= '0;
        end else begin
            if (s_tvalid && s_tready) wr <= wr + 1'b1;
            if (m_tvalid && m_tready) rd <= rd + 1'b1;
        end
    end

    logic _unused;
    assign _unused = &{1'b0, s_tdata[31:0]};
endmodule

`default_nettype wire
