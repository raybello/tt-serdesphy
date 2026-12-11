// ----------------------- serdesphy_i2c_defines.v --------------------
// I2C slave constants, included by serdesphy_i2c_slave.v and serdesphy_serialInterface.v.
// (Debounce / delay lengths are localparams in serdesphy_i2c_slave.v.)

// start stop detection states
`define NULL_DET 2'b00
`define START_DET 2'b01
`define STOP_DET 2'b10

// i2c ack and nak
`define I2C_NAK 1'b1
`define I2C_ACK 1'b0

// I2C device address - SerDes PHY uses 0x42
`define I2C_ADDRESS 7'h42
