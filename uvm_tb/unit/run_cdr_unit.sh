#!/bin/bash
# CDR samplers + phase picker unit regression (iverilog, in the tools image):
#   tools/osic bash uvm_tb/unit/run_cdr_unit.sh
# Each case: continuous or bursty (16-chip words between idle-low gaps) Manchester PRBS-7 at an RX clock
# offset PPM with edge jitter; every chip (or word) must arrive intact. Exits 1 on any failure.
# Bursty limit: the phase cannot be corrected during an idle gap, so longest gap x offset must stay
# below ~0.25 UI (120 chips at 2000 ppm, 40 at 5000 ppm).
set -u
cd "$(dirname "$0")/../.."
SRC="src/analog/ana_rx/serdesphy_ana_cdr_samplers.v src/digital/rx/serdesphy_snap_retime.v src/digital/rx/serdesphy_cdr_picker.v"
mkdir -p build/unit
fail=0
run() {   # name, defines
  iverilog -g2012 $2 -o build/unit/case uvm_tb/unit/tb_cdr_picker.sv $SRC 2>build/unit/case.err || { echo "FAIL $1 (compile)"; cat build/unit/case.err; fail=1; return; }
  r=$(vvp -n build/unit/case | grep RESULT)
  errs=$(echo "$r" | sed -E 's/.* (errors|word_errors) ([0-9]+).*/\2/')
  lock=$(echo "$r" | sed -E 's/.*lock_ns (-?[0-9]+).*/\1/')
  if [ "$errs" = 0 ] && [ "$lock" != -1 ]; then echo "pass $1: ${r#RESULT }"; else echo "FAIL $1: ${r#RESULT }"; fail=1; fi
}
for p in 0 2000 -2000 5000 -5000; do run "continuous ${p}ppm jitter60" "-DPPM=$p -DJIT_PS=60"; done
for p in 0 2000 -2000; do run "bursty gaps<=120 ${p}ppm jitter60" "-DBURST -DPPM=$p -DJIT_PS=60"; done
run "bursty gaps<=40 5000ppm jitter60" "-DBURST -DPPM=5000 -DJIT_PS=60 -DGAP_MAX=40"
run "bursty gaps<=40 -5000ppm jitter60" "-DBURST -DPPM=-5000 -DJIT_PS=60 -DGAP_MAX=40"
# seed sweep (gap lengths and jitter): bursty re-acquisition across the phase wrap is data-dependent
for sd in 11 12 13 14 15; do
  for p in 2000 -2000; do run "bursty gaps<=120 ${p}ppm seed$sd" "-DBURST -DPPM=$p -DJIT_PS=60 -DSEED=$sd"; done
  for p in 5000 -5000; do run "bursty gaps<=40 ${p}ppm seed$sd" "-DBURST -DPPM=$p -DJIT_PS=60 -DGAP_MAX=40 -DSEED=$sd"; done
done
[ $fail = 0 ] && echo "CDR UNIT: ALL PASS" || echo "CDR UNIT: FAILED"
exit $fail
