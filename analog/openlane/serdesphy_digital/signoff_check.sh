#!/bin/bash
# Extra sign-off checks of the hardened digital macro, per corner (OpenSTA on the final netlist + SPEF):
#   - TX bit pins: arrival of tx_d and tx_db for each transition (d rise / db fall, d fall / db rise), skew. The CML pre-driver is not
#     clocked: d / db must match (limit 0.25 ns) and arrive within the bit's cycle (the SDC's output delay)
#   - the ref <-> PLL clock crossings: worst slack of their one-PLL-period datapath bound (SDC max_delay)
#   - the worst slack of every path group, setup and hold (incl. recovery / removal and max_delay groups)
#   - DRVs: max slew / capacitance / fanout and min pulse width violators
#   - constraint audit (check_setup): unclocked registers, combinational loops, generated clocks, and
#     unconstrained endpoints other than the static analog controls the SDC false-paths on purpose
# Run in the tools image, from analog/:  tools/osic bash openlane/serdesphy_digital/signoff_check.sh [run]
# Exits 1 on any of: skew above the limit, negative slack, a DRV, a constraint-audit finding.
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
foreach d {max min} {
  foreach p [find_timing_paths -path_delay \$d -group_path_count 1 -sort_by_slack] {
    puts [format "SLACK %s %.3f %s" \$d [get_property \$p slack] [get_full_name [get_property \$p endpoint]]]
  }
}
with_output_to_variable drv { report_check_types -max_slew -max_capacitance -max_fanout -min_pulse_width -violators }
foreach line [split \$drv "\n"] { if {[string match "*VIOLATED*" \$line]} { puts "DRV [string trim \$line]" } }
set intended {bias_en cp_isel[0] cp_isel[1] cp_isel[2] dbg_en[0] dbg_en[1] dbg_en[2] dbg_en[3] dbg_en[4] pll_en
              pll_ref pll_rst_n rx_d rx_en tx_en tx_swing[0] tx_swing[1] vco_trim[0] vco_trim[1] vco_trim[2] vco_trim[3] vext_en}
# check_setup prints its headers as warnings; the captured text is the offending object list
foreach chk {-unconstrained_endpoints -no_clock -loops -generated_clocks} {
  with_output_to_variable cs [list check_setup -verbose \$chk]
  foreach n [split \$cs "\n"] {
    set n [string trim \$n]
    if {\$n == "" || [string match "Warning:*" \$n] || (\$chk == "-unconstrained_endpoints" && [lsearch -exact \$intended \$n] >= 0)} continue
    puts "AUDIT \$chk \$n"
  }
}
foreach {f t} {ref {pll pll_rx} {pll pll_rx} ref} {
  set p [lindex [find_timing_paths -from [get_clocks \$f] -to [get_clocks \$t] -path_delay max] 0]
  if {\$p == ""} { puts "CDC \$f -> \$t none" } else { puts [format "CDC %s -> %s slack=%.3f" \$f \$t [get_property \$p slack]] }
}
TCL
)
  echo "== $1 ($2 parasitics)"
  echo "$out" | grep -E "^(TXPIN|CDC|SLACK|DRV|AUDIT)" | sed 's/^/   /'
  echo "$out" | grep -qE "^(TXPIN|CDC)" || { echo "$out" | tail -5; fail=1; }
  echo "$out" | awk '/^TXPIN/ {split($4,a,"="); if (a[2] > 0.25) exit 1}' || { echo "   FAIL: tx_d / tx_db skew above 0.25 ns"; fail=1; }
  echo "$out" | awk '/^CDC/ && /slack=/ {split($NF,a,"="); if (a[2] < 0) exit 1}' || { echo "   FAIL: negative slack on a clock crossing bound"; fail=1; }
  echo "$out" | awk '/^SLACK/ {if ($3 < 0) exit 1}' || { echo "   FAIL: negative slack"; fail=1; }
  echo "$out" | grep -q "^DRV" && { echo "   FAIL: DRV violations"; fail=1; }
  # (-multiple_clock is not audited: it is topological for the bypass muxes, see the SDC)
  echo "$out" | grep -q "^AUDIT" && { echo "   FAIL: constraint audit"; fail=1; }
done
[ $fail = 0 ] && echo "SIGNOFF CHECK: PASS" || echo "SIGNOFF CHECK: FAILED"
exit $fail
