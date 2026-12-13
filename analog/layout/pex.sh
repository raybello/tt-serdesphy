#!/bin/bash
# Parasitic extraction (R + C) of one block's GDS with magic, for simulation.
# Run inside the tools image from the repo root:
#   tools/osic bash layout/pex.sh tx_drv
# Writes layout/pex/<block>.spice: .subckt <block> with the schematic's port
# order (instances connect by position), the substrate tied to VSS.
# Work files in build/pex/<block>/.
set -eu
B=$1
REPO=$(pwd)
PEX_CTHRESH=${PEX_CTHRESH:-0}   # fF: coupling caps below this are dropped (0 keeps all)
GDS=$REPO/layout/$B.gds
OUT=$REPO/build/pex/$B
# Work in local /tmp inside the container (avoids thousands of .ext/.sim/.res.ext writes over sshfs).
WORK="${PEX_TMP:-/tmp/tt_pex}/${B}_$$"
rm -rf "$WORK"
mkdir -p "$OUT" "$WORK" "$REPO/layout/pex"
trap 'rm -rf "$WORK"' EXIT
cd "$WORK"
RC=$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc
# magic 8.3.642 for extraction when built (tools/magic642_setup.sh): newer magic drops
# node-to-substrate C. MAGIC=magic forces the image's.
MAGIC=${MAGIC:-$REPO/build/magic642/bin/magic}
[ -x "$MAGIC" ] || { echo "pex.sh: WARNING using the image's magic ($(magic --version)): substrate C will be low" >&2; MAGIC=magic; }

# schematic netlist, for the port order
if [ -f "$REPO/layout/ref/$B.spice" ]; then cp "$REPO/layout/ref/$B.spice" "$WORK/$B.spice"
else (cd "$REPO" && xschem -n -s -q --tcl "set top_subckt 1; set lvs_netlist 1" -o "$WORK" xschem/$B.sch >/dev/null 2>&1); fi

cat > pex.tcl <<EOF
gds read $GDS
load $B
flatten ${B}_flat
load ${B}_flat
cellname delete $B
cellname rename ${B}_flat $B
select top cell
extract do local
extract all
ext2sim labels on
ext2sim
extresist tolerance 10
extresist
ext2spice lvs
ext2spice cthresh ${PEX_CTHRESH}
ext2spice extresist on
ext2spice -o ${B}_raw.spice
quit -noprompt
EOF
"$MAGIC" -dnull -noconsole -rcfile "$RC" pex.tcl > magic.log 2>&1
python3 "$REPO/layout/pexfix.py" "${B}_raw.spice" "$B.spice" "$REPO/layout/pex/$B.spice"
cp magic.log "$OUT/magic.log"
