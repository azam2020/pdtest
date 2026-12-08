`timescale 1ns/1ps

// Self-checking testbench for rv32i_core
// Exercises arithmetic, forwarding, load-use stall, store/load, and branches/jumps.
module rv32i_core_tb;
    reg         clk;
    reg         rst_n;
    wire [31:0] imem_addr;
    reg  [31:0] imem_rdata;
    wire        dmem_re;
    wire        dmem_we;
    wire [3:0]  dmem_wstrb;
    wire [31:0] dmem_addr;
    wire [31:0] dmem_wdata;
    reg  [31:0] dmem_rdata;
    wire        wb_valid_out;
    wire [31:0] wb_pc_out;
    wire [31:0] wb_data_out;

    reg [31:0] imem [0:63];
    reg [31:0] dmem [0:63];
    integer i;

    rv32i_core dut (
        .clk          (clk),
        .rst_n        (rst_n),
        .imem_addr    (imem_addr),
        .imem_rdata   (imem_rdata),
        .dmem_re      (dmem_re),
        .dmem_we      (dmem_we),
        .dmem_wstrb   (dmem_wstrb),
        .dmem_addr    (dmem_addr),
        .dmem_wdata   (dmem_wdata),
        .dmem_rdata   (dmem_rdata),
        .wb_valid_out (wb_valid_out),
        .wb_pc_out    (wb_pc_out),
        .wb_data_out  (wb_data_out)
    );

    initial clk = 1'b0;
    always #5 clk = ~clk;

    // Combinational IMEM read
    always @(*) begin
        imem_rdata = imem[imem_addr[7:2]];
    end

    // Synchronous DMEM read/write
    always @(posedge clk) begin
        if (dmem_we) begin
            if (dmem_wstrb[0]) dmem[dmem_addr[7:2]][7:0]   <= dmem_wdata[7:0];
            if (dmem_wstrb[1]) dmem[dmem_addr[7:2]][15:8]  <= dmem_wdata[15:8];
            if (dmem_wstrb[2]) dmem[dmem_addr[7:2]][23:16] <= dmem_wdata[23:16];
            if (dmem_wstrb[3]) dmem[dmem_addr[7:2]][31:24] <= dmem_wdata[31:24];
        end
        if (dmem_re) begin
            dmem_rdata <= dmem[dmem_addr[7:2]];
        end
    end

    initial begin
        for (i = 0; i < 64; i = i + 1) begin
            imem[i] = 32'h0000_0013; // NOP
            dmem[i] = 32'd0;
        end

        // Program: sum 1..5 in a loop, store result (15) to dmem[0], load it back + add 27 = 42 -> dmem[1]
        // 0x00: addi x1, x0, 5      (counter = 5)
        imem[0]  = 32'h0050_0093;
        // 0x04: addi x2, x0, 0      (acc = 0)
        imem[1]  = 32'h0000_0113;
        // 0x08: add  x2, x2, x1     (acc += counter) -- tests forwarding
        imem[2]  = 32'h0011_0133;
        // 0x0C: addi x1, x1, -1     (counter--)
        imem[3]  = 32'hfff0_8093;
        // 0x10: bne  x1, x0, -8     (loop to 0x08)
        imem[4]  = 32'hfe00_9ce3;
        // 0x14: sw   x2, 0(x0)      (dmem[0] = 15)
        imem[5]  = 32'h0020_2023;
        // 0x18: lw   x3, 0(x0)      (x3 = 15)
        imem[6]  = 32'h0000_2183;
        // 0x1C: addi x4, x3, 27     (x4 = 42) -- tests load-use stall
        imem[7]  = 32'h01b1_8213;
        // 0x20: sw   x4, 4(x0)      (dmem[1] = 42)
        imem[8]  = 32'h0040_2223;
        // 0x24: jal  x0, 0          (halt loop)
        imem[9]  = 32'h0000_006f;

        rst_n = 1'b0;
        repeat (3) @(posedge clk);
        rst_n = 1'b1;

        repeat (80) @(posedge clk);

        if (dmem[0] !== 32'd15) begin
            $display("FAIL: expected dmem[0] == 15, got %0d", dmem[0]);
            $finish_and_return(1);
        end
        if (dmem[1] !== 32'd42) begin
            $display("FAIL: expected dmem[1] == 42, got %0d", dmem[1]);
            $finish_and_return(1);
        end

        $display("PASS: rv32i_core_tb verified sum=15 and load-use result=42");
        $finish;
    end
endmodule
