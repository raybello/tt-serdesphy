#!/bin/bash
# Regenerate block layouts and check each (magic + KLayout DRC, antenna, netgen LVS against the
# xschem schematic). Std-cell blocks (openlane/<block>/) are hardened with LibreLane, the rest come
# from layout/gen/<block>.py. Run from analog/ inside the tools image (tools/layout does that).
#   bash layout/all.sh                every block
#   bash layout/all.sh pll_cp tx_cml  the ones named
#   CHECK_ONLY=1 bash layout/all.sh   check the committed GDS without regenerating
set -u
ALL="dbg_tg bias_gen dbg_mux serdes_bias pll_vco pll_cp pll_lf pll_pfd pll_div pll rx_la rx_samplers tx_cml"
BLOCKS=${*:-$ALL}
mkdir -p build/lvs
SUM=build/lvs/summary.txt; : > $SUM
for b in $BLOCKS; do
  echo "== $b"
  if [ -z "${CHECK_ONLY:-}" ]; then
    if [ -d openlane/$b ]; then python3 openlane/mkmacro.py $b > build/lvs/$b.gen.log 2>&1
    else klayout -b -r layout/gen/$b.py > build/lvs/$b.gen.log 2>&1; fi
    grep -qE "ERROR|Traceback|failed" build/lvs/$b.gen.log && { echo "$b  GENERATE FAILED (build/lvs/$b.gen.log)" | tee -a $SUM; continue; }
  fi
  bash layout/check.sh $b > build/lvs/$b.check.log 2>&1
  L=build/lvs/$b.check.log
  md=$(awk '/== magic DRC/{getline; print $2}' $L); kd=$(awk '/== klayout DRC/{getline; print $2}' $L)
  an=$(awk '/== antenna/{getline; print $2}' $L); lvs=$(grep -oE "LVS (PASS|FAIL)" $L || echo "LVS -")
  bb=$(klayout -b -rd gds=layout/$b.gds -r layout/bbox.py 2>/dev/null)
  ok=FAIL; [ "$md" = 0 ] && [ "$kd" = 0 ] && [ "$an" = 0 ] && [ "$lvs" = "LVS PASS" ] && ok=PASS
  printf "%-12s %s  magic DRC %s  KLayout DRC %s  antenna %s  %s  %s\n" $b $ok "$md" "$kd" "$an" "$lvs" "$bb" | tee -a $SUM
done
echo; cat $SUM
! grep -q FAIL $SUM
