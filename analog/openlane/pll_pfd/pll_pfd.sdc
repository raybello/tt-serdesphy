create_clock -name ref -period 41.6 [get_ports ref]
create_clock -name fb -period 41.6 [get_ports fb]
set_clock_groups -asynchronous -group ref -group fb
set_false_path -from [get_ports rst_n]
