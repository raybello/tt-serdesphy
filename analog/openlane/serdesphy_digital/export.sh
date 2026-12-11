#!/bin/bash
# Copy the hardened macro's views into macros/serdesphy_digital/ (what the tile uses and LVS reads) and
# write its sign-off summary. Run from analog/ after the LibreLane run (openlane/serdesphy_digital):
#   bash openlane/serdesphy_digital/export.sh
set -eu
R=openlane/serdesphy_digital/runs/${RUN:-run}
F=$R/final
D=../macros/serdesphy_digital
mkdir -p $D
for v in gds/serdesphy_digital.gds lef/serdesphy_digital.lef nl/serdesphy_digital.nl.v pnl/serdesphy_digital.pnl.v def/serdesphy_digital.def; do
  cp $F/$v $D/
done
{
  echo "serdesphy_digital: LibreLane $(cat $R/resolved.json | python3 -c 'import json,sys; print(json.load(sys.stdin).get("meta", {}).get("librelane_version", "?"))' 2>/dev/null)"
  python3 - $F/metrics.json <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
keys = ['design__die__bbox', 'design__instance__count', 'design__instance__utilization',
        'route__drc_errors', 'magic__drc_error__count', 'klayout__drc_error__count', 'design__lvs_error__count',
        'antenna__violating__nets', 'timing__setup__ws', 'timing__hold__ws', 'timing__setup_vio__count',
        'timing__hold_vio__count']
for k in keys:
    print(f'{k:40s} {m.get(k)}')
for k, v in sorted(m.items()):
    if k.startswith('timing__setup__ws__corner:') or k.startswith('timing__hold__ws__corner:'):
        print(f'{k:70s} {v}')
PY
} > $D/signoff.txt
cat $D/signoff.txt
# the RTL this netlist was built from (uvm_tb/scripts/build.py --gate-level refuses a stale netlist)
python3 ../uvm_tb/scripts/rtl_hash.py --write
