#!/bin/bash
# 4-state system smoke test (iverilog) of the tile model: uvm_tb/gls/tb_gls.v.
#   uvm_tb/gls/run_gls.sh rtl       digital macro as RTL
#   uvm_tb/gls/run_gls.sh gl        post-PnR netlist, functional cell models (zero delay, 4-state)
#   uvm_tb/gls/run_gls.sh gl_sdf    post-PnR netlist, timing cell models annotated with the nom tt SDF cell delays
# The cell models come from the PDK (copied once into uvm_tb/build/pdk_models by build.py --gate-level, or
# from $PDK_ROOT). Exits 1 unless the bench prints GLS SMOKE: PASS.
set -u
cd "$(dirname "$0")/../.."
mode=${1:-rtl}
B=build/gls; mkdir -p $B
ANA=$(grep -E "^@@REPO_ROOT@@/src/(analog/.*|serdesphy_tile_model)\.v$" uvm_tb/filelist.f | sed 's#@@REPO_ROOT@@/##')
PDKV=uvm_tb/build/pdk_models
if [ ! -f $PDKV/sky130_fd_sc_hd.v ] && [ -n "${PDK_ROOT:-}" ]; then PDKV=$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/verilog; fi
NL=macros/serdesphy_digital/serdesphy_digital.nl.v
case $mode in
  rtl)
    DIG=$(grep -E "^@@REPO_ROOT@@/src/(digital/.*|serdesphy_top)\.v$" uvm_tb/filelist.f | sed 's#@@REPO_ROOT@@/##')
    iverilog -g2012 -Isrc/digital/csr -DSERDESPHY_ANALOG_TILE -s tb_gls -o $B/sim_$mode uvm_tb/gls/tb_gls.v $DIG $ANA ;;
  gl)
    python3 uvm_tb/scripts/rtl_hash.py --check || exit 1
    iverilog -g2012 -DFUNCTIONAL -DUNIT_DELAY=#0.01 -DSERDESPHY_ANALOG_TILE -s tb_gls -o $B/sim_$mode \
      uvm_tb/gls/tb_gls.v $PDKV/primitives.v $PDKV/sky130_fd_sc_hd.v $NL $ANA ;;
  gl_sdf)
    python3 uvm_tb/scripts/rtl_hash.py --check || exit 1
    SDF=$(ls analog/openlane/serdesphy_digital/runs/${RUN:-run}/final/sdf/nom_tt_025C_1v80/*.sdf 2>/dev/null | head -1)
    [ -n "$SDF" ] || { echo "no nom tt SDF under runs/${RUN:-run}/final/sdf"; exit 1; }
    # Icarus' SDF reader: cell (IOPATH) delays only (it cannot annotate INTERCONNECT on escaped
    # hierarchical nets: the design-level CELL, which holds only the interconnect, is dropped), and
    # "min::max" triplets get their typ value filled in (Icarus selects typ)
    python3 - "$SDF" $B/dig.sdf <<'PY'
import re, sys
s = open(sys.argv[1]).read()
def block_end(t, i):                  # index after the ')' matching the '(' at i
    d = 0
    for j in range(i, len(t)):
        d += {"(": 1, ")": -1}.get(t[j], 0)
        if d == 0:
            return j + 1
i = s.index("(CELL")
j = block_end(s, i)
if 'CELLTYPE "serdesphy_digital"' in s[i:j]:
    s = s[:i] + s[j:]
s = re.sub(r"(-?[0-9.]+)::(-?[0-9.]+)", r"\1:\1:\2", s)
s = s.replace("\\.", "__")      # escaped hierarchy dots in instance names (u_top\.u_clkmux_tx -> u_top__u_clkmux_tx)
open(sys.argv[2], "w").write(s)
PY
    # the same rename in a copy of the netlist: '.' -> '__' inside every escaped identifier
    python3 - $NL $B/nl_sdf.v <<'PY'
import re, sys
s = open(sys.argv[1]).read()
s = re.sub(r"\\(\S+)", lambda m: "\\" + m.group(1).replace(".", "__"), s)
open(sys.argv[2], "w").write(s)
PY
    NL=$B/nl_sdf.v
    cat > $B/sdf_annotate.v <<'V'
module sdf_annotate; initial $sdf_annotate("build/gls/dig.sdf", tb_gls.dut.u_dig); endmodule
V
    iverilog -g2012 -gspecify -DUNIT_DELAY= -DSERDESPHY_ANALOG_TILE -s tb_gls -s sdf_annotate -o $B/sim_$mode \
      uvm_tb/gls/tb_gls.v $B/sdf_annotate.v $PDKV/primitives.v $PDKV/sky130_fd_sc_hd.v $NL $ANA ;;
  *) echo "usage: $0 rtl | gl | gl_sdf"; exit 2 ;;
esac || { echo "GLS SMOKE: compile failed ($mode)"; exit 1; }
vvp -n $B/sim_$mode | tee $B/$mode.log | grep -vE "^VCD|sdf"
grep -q "GLS SMOKE: PASS" $B/$mode.log
