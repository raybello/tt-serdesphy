// Sends one 8-bit byte as two nibbles, low nibble first, matching
// serdesphy_word_assembler's assembly order (docs/info.md section 4.2).
// Set .byte_val before calling start().

class phy_send_byte_seq extends uvm_sequence #(phy_io_tr);

  `uvm_object_utils(phy_send_byte_seq)

  rand bit [7:0] byte_val;
  int unsigned   gap_cycles = 4;   // idle clk_ref_24m cycles after the byte (0: back-to-back at 12 MHz nibbles)

  function new(string name = "phy_send_byte_seq");
    super.new(name);
  endfunction

  task body();
    phy_io_tr item;

    item = phy_io_tr::type_id::create("low_nibble");
    start_item(item);
    item.kind   = PHY_IO_SEND_NIBBLE;
    item.nibble = byte_val[3:0];
    finish_item(item);

    item = phy_io_tr::type_id::create("high_nibble");
    start_item(item);
    item.kind   = PHY_IO_SEND_NIBBLE;
    item.nibble = byte_val[7:4];
    finish_item(item);

    // Each nibble item is one TX_VALID cycle followed by one idle cycle (12 MHz nibbles, the documented
    // rate); the word assembler takes nibbles back to back, so gap_cycles only spaces bytes out.
    if (gap_cycles != 0) #(gap_cycles * `SERDESPHY_REF_CLK_PERIOD_NS * 1ns);
    $display("[%0t] DEBUG seq: sent byte 0x%0h", $realtime, byte_val);
  endtask : body

endclass : phy_send_byte_seq
