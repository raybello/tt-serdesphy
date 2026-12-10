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
JOBS=${LAYOUT_JOBS:-3}
mkdir -p build/lvs
SUM=build/lvs/summary.txt; : > $SUM

run_one() {
  local b=$1
  echo "== $b"
  if [ -z "${CHECK_ONLY:-}" ]; then
    if [ -d openlane/$b ]; then python3 openlane/mkmacro.py $b > build/lvs/$b.gen.log 2>&1
    else klayout -b -r layout/gen/$b.py > build/lvs/$b.gen.log 2>&1; fi
    grep -qE "ERROR|Traceback|failed" build/lvs/$b.gen.log && { echo "$b  GENERATE FAILED (build/lvs/$b.gen.log)" > build/lvs/$b.line; return; }
  fi
  bash layout/check.sh $b > build/lvs/$b.check.log 2>&1
  local L=build/lvs/$b.check.log
  local md=$(awk '/== magic DRC/{getline; print $2}' $L)
  local kd=$(awk '/== klayout DRC/{getline; print $2}' $L)
  local an=$(awk '/== antenna/{getline; print $2}' $L)
  local lvs=$(grep -oE "LVS (PASS|FAIL)" $L || echo "LVS -")
  local bb=$(klayout -b -rd gds=layout/$b.gds -r layout/bbox.py 2>/dev/null)
  local ok=FAIL; [ "$md" = 0 ] && [ "$kd" = 0 ] && [ "$an" = 0 ] && [ "$lvs" = "LVS PASS" ] && ok=PASS
  printf "%-12s %s  magic DRC %s  KLayout DRC %s  antenna %s  %s  %s\n" $b $ok "$md" "$kd" "$an" "$lvs" "$bb" > build/lvs/$b.line
}

# If regenerating pll alongside its children, run pll after the first wave.
WAVE1=""
WAVE2=""
for b in $BLOCKS; do
  if [ "$b" = "pll" ] && [ -z "${CHECK_ONLY:-}" ] && [ "$(echo $BLOCKS | wc -w)" -gt 1 ]; then
    WAVE2="$WAVE2 $b"
  else
    WAVE1="$WAVE1 $b"
  fi
done

run_wave() {
  local pids=()
  for b in $1; do
    run_one "$b" &
    pids+=($!)
    while [ "${#pids[@]}" -ge "$JOBS" ]; do
      wait "${pids[0]}" || true
      pids=("${pids[@]:1}")
    done
  done
  for p in "${pids[@]}"; do wait "$p" || true; done
}

run_wave "$WAVE1"
[ -n "$WAVE2" ] && run_wave "$WAVE2"

for b in $BLOCKS; do
  [ -f "build/lvs/$b.line" ] && cat "build/lvs/$b.line" | tee -a $SUM
done
echo; cat $SUM
! grep -q FAIL $SUM
