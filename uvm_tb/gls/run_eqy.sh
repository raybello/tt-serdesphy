#!/bin/bash
# Formal equivalence of the digital macro: RTL (the files LibreLane synthesizes) vs the post-PnR netlist
# (macros/serdesphy_digital/serdesphy_digital.nl.v), with yosys eqy. Cells are modelled from the liberty
# functions (sky130_fd_sc_hd tt). Run in the tools image:  tools/osic bash uvm_tb/gls/run_eqy.sh
# Exits 0 when every partition is proven equivalent.
set -eu
cd "$(dirname "$0")/../.."
B=build/eqy; rm -rf $B; mkdir -p $B
zcat $PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib.gz > $B/hd_tt.lib
RTL=$(python3 -c "
import sys; sys.path.insert(0, 'uvm_tb/scripts'); import rtl_hash, os
print(' '.join(os.path.relpath(f) for f in rtl_hash.rtl_files() if not f.endswith('_defines.v')))")
cat > $B/dig.eqy <<EQY
[options]
splitnets on

[gold]
read_liberty -ignore_miss_func -ignore_miss_dir $PWD/$B/hd_tt.lib
read_verilog -sv -DSYNTHESIS -I$PWD/src/digital/csr $(for f in $RTL; do printf '%s ' "$PWD/$f"; done)
prep -top serdesphy_digital
flatten
opt_clean

[gate]
read_liberty -ignore_miss_func -ignore_miss_dir $PWD/$B/hd_tt.lib
read_verilog $PWD/macros/serdesphy_digital/serdesphy_digital.nl.v
prep -top serdesphy_digital
flatten
opt_clean

[strategy sby]
use sby
depth 4
engine smtbmc yices
EQY
cd $B && eqy -j $(nproc) -f dig.eqy > eqy.log 2>&1 || true
tail -5 dig/logfile.txt 2>/dev/null || tail -20 eqy.log
grep -q "Successfully proved designs equivalent" eqy.log dig/logfile.txt 2>/dev/null
