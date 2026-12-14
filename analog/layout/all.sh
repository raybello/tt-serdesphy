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
  # overwritten below when the run completes: a run that dies midway never shows an older PASS line
  echo "$b  FAIL  (run did not finish: see build/lvs/$b.gen.log / $b.check.log)" > build/lvs/$b.line
  if [ -z "${CHECK_ONLY:-}" ]; then
    # a generator that stops early must never leave the committed GDS to be checked as if it were new
    # (a missing build/pyold made layout/gen/*.py exit 1 without an ERROR line: the old GDS then passed)
    local t0=$(date +%s) rc=0
    if [ -d openlane/$b ]; then python3 openlane/mkmacro.py $b > build/lvs/$b.gen.log 2>&1 || rc=$?
    else klayout -b -r layout/gen/$b.py > build/lvs/$b.gen.log 2>&1 || rc=$?; fi
    local why=""
    [ $rc -ne 0 ] && why="exit status $rc"
    grep -qE "ERROR|Traceback|failed" build/lvs/$b.gen.log && why="${why:+$why, }error in the log"
    # (5 s of slack: the GDS mtime comes from the host through the mount)
    if [ ! -f layout/$b.gds ] || [ $(stat -c %Y layout/$b.gds) -lt $((t0 - 5)) ]; then why="${why:+$why, }layout/$b.gds not rewritten"; fi
    if [ -n "$why" ]; then
      echo "$b  GENERATE FAILED ($why: build/lvs/$b.gen.log)" > build/lvs/$b.line
      tail -3 build/lvs/$b.gen.log | sed "s/^/  $b: /" >> build/lvs/$b.line
      return
    fi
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
