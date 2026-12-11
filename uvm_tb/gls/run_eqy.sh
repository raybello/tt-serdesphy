#!/bin/bash
# Formal equivalence of the digital macro: RTL (the files LibreLane synthesizes) vs the post-PnR netlist
# (macros/serdesphy_digital/serdesphy_digital.nl.v), with yosys eqy. Cells are modelled from the liberty
# functions (sky130_fd_sc_hd tt). Run in the tools image:  tools/osic bash uvm_tb/gls/run_eqy.sh
# Exits 0 when every partition is proven equivalent.
# Status (run_dig6 netlist vs its RTL): the combinational / matched partitions prove (168); about 60
# sequential partitions stay unproven because some registers are renamed through synthesis (e.g. a
# register merged with the output net it drives) and are left unmatched, so gold and gate start them from
# independent states. Not a sign-off gate: the gate-level UVM regression and uvm_tb/gls/run_gls.sh (4-state,
# SDF) are. Closing it needs [match] rules pairing those registers.
set -eu
cd "$(dirname "$0")/../.."
B=build/eqy; rm -rf $B; mkdir -p $B
zcat $PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib.gz > $B/hd_tt.lib
# physical-only cells (tap / fill / decap: no logical pins, not in the liberty) are dropped from a copy of
# the netlist
python3 - $B/hd_tt.lib macros/serdesphy_digital/serdesphy_digital.nl.v $B/gate.v <<'PY'
import re, sys
lib = set(re.findall(r"cell\s*\(\s*\"?(\w+)", open(sys.argv[1]).read()))
nl = open(sys.argv[2]).read()
phys = sorted(set(re.findall(r"^\s*(sky130_\w+)\s", nl, re.M)) - lib)
nl = re.sub(r"^\s*(%s)\s[^;]*;\n" % "|".join(phys), "", nl, flags=re.M)
open(sys.argv[3], "w").write(nl)
print("dropped:", " ".join(phys))
PY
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
hierarchy -top serdesphy_digital
opt_clean
rename -wire

[gate]
read_liberty -ignore_miss_func -ignore_miss_dir $PWD/$B/hd_tt.lib
read_verilog $PWD/$B/gate.v
prep -top serdesphy_digital
flatten
hierarchy -top serdesphy_digital
opt_clean
rename -wire

[match *]
# pin wires that flattening creates for the cells instantiated in the RTL (clock muxes, TX flop)
gold-nomatch u_top.u_clkmux_*.*
gate-nomatch u_top.u_clkmux_*.*
gold-nomatch u_top.u_txff.*
gate-nomatch u_top.u_txff.*

[strategy sby]
use sby
depth 4
engine smtbmc yices
EQY
cd $B && eqy -j $(nproc) -f dig.eqy > eqy.log 2>&1 || true
echo "proved: $(grep -c 'Proved equivalence' eqy.log)   unproven: $(grep -c 'Could not prove' eqy.log)"
tail -3 eqy.log
grep -q "Successfully proved designs equivalent" eqy.log dig/logfile.txt 2>/dev/null
