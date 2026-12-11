#!/bin/bash
# Extra sign-off checks of the hardened digital macro, per corner (OpenSTA on the final netlist + SPEF):
#   - TX bit pins: arrival of tx_d and tx_db for each transition (d rise / db fall, d fall / db rise), skew. The CML pre-driver is not
#     clocked: d / db must match (limit 0.25 ns) and arrive within the bit's cycle (the SDC's output delay)
#   - the ref <-> PLL clock crossings: worst slack of their one-PLL-period datapath bound (SDC max_delay)
# Run in the tools image, from analog/:  tools/osic bash openlane/serdesphy_digital/signoff_check.sh [run]
# Exits 1 on a skew above the limit or a negative crossing slack.
set -u
cd "$(dirname "$0")"
RUN=${1:-${RUN:-run}}
F=runs/$RUN/final
L=$PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/lib
fail=0
for c in "ss_100C_1v60 max" "tt_025C_1v80 nom" "ff_n40C_1v95 min"; do
  set -- $c
  out=$(sta -exit /dev/stdin <<TCL 2>&1
read_liberty $L/sky130_fd_sc_hd__$1.lib.gz
read_verilog $F/nl/serdesphy_digital.nl.v
link_design serdesphy_digital
read_spef $F/spef/$2/serdesphy_digital.$2.spef
read_sdc serdesphy_digital.sdc
set_propagated_clock [all_clocks]
proc arr {pin rf} {
  if {\$rf == "r"} { set p [lindex [find_timing_paths -rise_to [get_ports \$pin] -path_delay max] 0] } \
  else              { set p [lindex [find_timing_paths -fall_to [get_ports \$pin] -path_delay max] 0] }
  return [get_property [lindex [get_property \$p points] end] arrival]
}
# one transition moves d and db in opposite directions: d rise with db fall, d fall with db rise
foreach {rd rdb} {r f f r} {
  set a [arr tx_d \$rd]; set b [arr tx_db \$rdb]
  puts [format "TXPIN d_%s=%.3f db_%s=%.3f skew=%.3f" \$rd \$a \$rdb \$b [expr {abs(\$a - \$b)}]]
}
foreach {f t} {ref {pll pll_rx} {pll pll_rx} ref} {
  set p [lindex [find_timing_paths -from [get_clocks \$f] -to [get_clocks \$t] -path_delay max] 0]
  if {\$p == ""} { puts "CDC \$f -> \$t none" } else { puts [format "CDC %s -> %s slack=%.3f" \$f \$t [get_property \$p slack]] }
}
TCL
)
  echo "== $1 ($2 parasitics)"
  echo "$out" | grep -E "^(TXPIN|CDC)" | sed 's/^/   /'
  echo "$out" | grep -qE "^(TXPIN|CDC)" || { echo "$out" | tail -5; fail=1; }
  echo "$out" | awk '/^TXPIN/ {split($4,a,"="); if (a[2] > 0.25) exit 1}' || { echo "   FAIL: tx_d / tx_db skew above 0.25 ns"; fail=1; }
  echo "$out" | awk '/^CDC/ && /slack=/ {split($NF,a,"="); if (a[2] < 0) exit 1}' || { echo "   FAIL: negative slack on a clock crossing bound"; fail=1; }
done
[ $fail = 0 ] && echo "SIGNOFF CHECK: PASS" || echo "SIGNOFF CHECK: FAILED"
exit $fail
