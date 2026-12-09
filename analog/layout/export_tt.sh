#!/bin/bash
# Copy the routed tile into gds/ and write its LEF into lef/ (the TT custom_gds / precheck action reads both).
# Run inside the tools image from analog/, after layout/gen/tile.py (and layout/check_tile.sh):
#   tools/osic bash layout/export_tt.sh
set -eu
B=tt_um_raybello_serdesphy_top
G=../gds; L=../lef
mkdir -p $G $L build/tile
cp build/tile/$B.gds $G/$B.gds
cat > build/tile/lef.tcl <<TCL
gds read $G/$B.gds
load $B
lef write $L/$B.lef -pinonly -hide
quit -noprompt
TCL
magic -dnull -noconsole -rcfile $PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc build/tile/lef.tcl > build/tile/lef.log 2>&1
# magic leaves USE off the supplies read from GDS; precheck wants USE POWER / GROUND
python3 - $L/$B.lef <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
for n, u in (('VDPWR', 'POWER'), ('VAPWR', 'POWER'), ('VGND', 'GROUND')):
    s = re.sub(r'(  PIN %s\n)(?!    USE)' % n, r'\1    USE %s ;\n' % u, s)
open(p, 'w').write(s)
PY
grep -A1 -E "PIN (VDPWR|VAPWR|VGND)$" $L/$B.lef
