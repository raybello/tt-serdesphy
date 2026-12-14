#!/bin/bash
# Checks of the tile GDS (layout/gen/tile.py; from ook-asic-radio's layout/check_top.sh). Run inside the
# tools image from analog/:
#   tools/osic bash layout/check_tile.sh [stage ...]     stages: stale klayout magic antenna lvs precheck
# (default: all; the last line is TILE CHECK PASS / FAIL over every stage run, exit 1 on FAIL). stale: every
# block / macro copy in the tile XOR its current GDS (a block PR that skipped tools/tile). precheck: the TT pin rules the GitHub precheck applies (power pins full height and >= 1.2 um,
# ua[] metal only on the pins in use, no met5). LVS against layout/tile_src.py. Results in build/tile/lvs/.
set -u
REPO=$(pwd)
B=tt_um_raybello_serdesphy_top
GDS=${GDS:-$REPO/build/tile/$B.gds}      # GDS=../gds/... to check the exported tile (the CI does)
GDS=$(realpath "$GDS")                    # (absolute: the stages below run from $OUT)
OUT=$REPO/build/tile/lvs
mkdir -p "$OUT"; cd "$OUT"
RC=$PDK_ROOT/$PDK/libs.tech/magic/sky130A.magicrc
STAGES=${*:-stale klayout magic antenna lvs precheck}
FAILS=""                                    # every failed stage: the summary at the end (TILE CHECK PASS / FAIL)
fail() { FAILS="$FAILS $1"; }
has() { [[ " $STAGES " == *" $1 "* ]]; }

if has precheck; then
  # TT analog rules we can check here: no met5; power pins met4, >= 1.2 um wide, within 10 um of
  # the bottom and the top edges, not touching each other; and TT's analog pin check (tt-support-tools
  # precheck.py analog_pin_check): ua[i] has met4 in the 0.1-0.5 um ring round its pin (or via3 on the
  # pin) exactly when i < analog_pins, and then only with a description in info.yaml
  cat > precheck.py <<'PYEOF'
import os, re
import pya
assert os.path.isfile(gds), 'no GDS: ' + gds
ly = pya.Layout(); ly.read(gds); top = ly.top_cell(); H = top.dbbox().height()
bad = 0
for dt in (20, 16, 5, 44):
    li = ly.find_layer(72, dt)
    if li is not None and not pya.Region(top.begin_shapes_rec(li)).is_empty():
        print('FAIL met5 shapes on 72/%d' % dt); bad += 1
pins = {}
li, lt = ly.find_layer(71, 16), ly.find_layer(71, 5)
texts = [s.dtext for s in top.shapes(lt).each() if s.is_text()]
for s in top.shapes(li).each():
    b = s.dbbox()
    n = [t.string for t in texts if b.contains(t.trans.disp.to_p())]
    if n and n[0] in ('VDPWR', 'VGND', 'VAPWR'):
        ok = b.width() >= 1.2 - 1e-6 and b.bottom <= 10 and b.top >= H - 10
        print('%-5s %-6s x %.2f-%.2f y %.2f-%.2f' % ('ok' if ok else 'FAIL', n[0], b.left, b.right, b.bottom, b.top))
        bad += not ok
        pins.setdefault(n[0], []).append(b)
allp = [b for v in pins.values() for b in v]
for i in range(len(allp)):
    for j in range(i + 1, len(allp)):
        if allp[i].enlarged(0.001, 0.001).overlaps(allp[j]):
            print('FAIL power pins touch', allp[i], allp[j]); bad += 1
info = open(os.path.join(repo, '..', 'info.yaml')).read()
npins = int(re.search(r'^\s*analog_pins:\s*(\d+)', info, re.M).group(1))
desc = dict(re.findall(r'^\s*(ua\[\d\])\s*:\s*"(.*)"', info, re.M))
m4 = pya.Region(top.begin_shapes_rec(ly.find_layer(71, 20)))
v3 = pya.Region(top.begin_shapes_rec(ly.find_layer(70, 44)))
um = lambda v: int(round(v / ly.dbu))
for s in top.shapes(li).each():
    b = s.dbbox()
    n = [t.string for t in texts if b.contains(t.trans.disp.to_p())]
    if not n or not re.fullmatch(r'ua\[\d\]', n[0]):
        continue
    i = int(n[0][3])
    pr = pya.Region(b.to_itype(ly.dbu))
    ring = pr.sized(um(0.5)) - pr.sized(um(0.1))
    conn = not (m4 & ring).is_empty() or not (v3 & pr).is_empty()
    want, d = i < npins, bool(desc.get(n[0], ''))
    ok = conn == want and (d if conn else not d)
    print('%-5s %s metal %s, analog_pins %d, description %s' % ('ok' if ok else 'FAIL', n[0], 'yes' if conn else 'no',
                                                              npins, 'yes' if d else 'no'))
    bad += not ok
# every shape on the 5 nm grid (TT precheck: KLayout offgrid), nothing outside the tile (boundary / LEF read)
bnd = ly.find_layer(235, 4)
area = pya.Region(top.begin_shapes_rec(bnd)).bbox()       # the tile outline (prBoundary)
off = out = 0
for li in ly.layer_indexes():
    for it in top.begin_shapes_rec(li):
        if it.shape().is_text():
            continue
        bx = it.shape().bbox().transformed(it.trans())
        off += any(v % 5 for v in (bx.left, bx.bottom, bx.right, bx.top))
        out += not (area.contains(bx.p1) and area.contains(bx.p2))
print('%-5s off-grid shapes %d, shapes outside the tile %d' % ('ok' if not off and not out else 'FAIL', off, out))
bad += off + out
print('precheck', 'PASS' if not bad else 'FAIL %d' % bad)
PYEOF
  echo "== precheck"; klayout -b -rd gds=$GDS -rd repo=$REPO -r precheck.py 2>&1 | grep -v "^Loaded" | tee precheck.txt
  grep -q "^precheck PASS" precheck.txt || fail precheck
fi

if has stale; then
  # the tile embeds copies of the blocks (layout/<cell>.gds, nested ones too: pll_cp inside pll) and the digital
  # macro: every copy must be geometrically identical (flattened XOR per layer) to the current block GDS. Read
  # with the plain klayout.db module: no PCell library, so stored shapes only (what magic / netgen / the fab see)
  cat > stale.py <<'PYEOF'
import glob, json, os, sys
import klayout.db as db
gds, repo = sys.argv[1], sys.argv[2]
fp = json.load(open(os.path.join(repo, 'layout', 'floorplan', 'floorplan.json')))
need = {b['cell'] for b in fp['blocks']} | {'serdesphy_digital'}
srcs = {os.path.splitext(os.path.basename(p))[0]: p for p in glob.glob(os.path.join(repo, 'layout', '*.gds'))}
srcs['serdesphy_digital'] = os.path.join(repo, '..', 'macros', 'serdesphy_digital', 'serdesphy_digital.gds')
tile = db.Layout(); tile.read(gds)
bad = 0
for name in sorted(n for n in srcs if tile.has_cell(n) or n in need):
    if not tile.has_cell(name):
        print('FAIL  %-18s not in the tile' % name); bad += 1; continue
    src = db.Layout(); src.read(srcs[name])
    a, b = tile.cell(name), src.top_cell()
    diff = 0
    for li in src.layer_indexes():
        lt = tile.find_layer(src.get_info(li))
        ra = db.Region(a.begin_shapes_rec(lt)) if lt is not None else db.Region()
        diff += (ra ^ db.Region(b.begin_shapes_rec(li))).count()
    print('%-5s %-18s %s' % ('ok' if not diff else 'FAIL', name, 'identical' if not diff else '%d shapes differ' % diff))
    bad += bool(diff)
print('stale', 'PASS' if not bad else 'FAIL %d (rebuild what holds them: tools/layout pll / tools/tile)' % bad)
PYEOF
  echo "== stale blocks"; python3 stale.py "$GDS" "$REPO" 2>&1 | tee stale.txt
  grep -q "^stale PASS" stale.txt || fail stale
fi

if has klayout; then
  klayout -b -rd input=$GDS -rd topcell=$B -rd report=$OUT/klayout_drc.lyrdb -rd feol=true -rd beol=true \
    -rd thr=8 -r $PDK_ROOT/$PDK/libs.tech/klayout/drc/sky130A_mr.drc > klayout_drc.log 2>&1
  echo "== klayout DRC"
  python3 - <<EOF
import xml.etree.ElementTree as ET, collections
r = ET.parse('$OUT/klayout_drc.lyrdb').getroot()
c = collections.Counter(i.findtext('category') for i in r.iter('item'))
print('count', sum(c.values()))
for k, v in c.most_common(): print(v, k)
EOF
  python3 -c "import xml.etree.ElementTree as E,sys;sys.exit(1 if list(E.parse('$OUT/klayout_drc.lyrdb').getroot().iter('item')) else 0)" \
    || fail klayout_drc
fi

if has magic || has lvs; then
  # magic: DRC (full) and the LVS extraction, from the GDS
  DO_DRC=0; has magic && DO_DRC=1
  DO_EXT=0; has lvs && DO_EXT=1
  cat > magic.tcl <<EOF
gds maskhints yes
gds read $GDS
load $B
select top cell
if {$DO_DRC} {
  drc euclidean on
  drc style drc(full)
  drc check
  drc catchup
  set n [drc list count total]
  set fp [open magic_drc.txt w]
  puts \$fp "count \$n"
  set sc [cif scale out]
  foreach {why boxes} [drc listall why] {
    set loc {}
    foreach b [lrange \$boxes 0 2] { lappend loc [lmap v \$b {format %.2f [expr {\$v * \$sc}]}] }
    puts \$fp "[llength \$boxes]  \$why   at \$loc"
  }
  close \$fp
}
if {$DO_EXT} {
  extract do local
  extract all
  ext2spice lvs
  ext2spice -o ${B}_lay.spice
}
quit -noprompt
EOF
  magic -dnull -noconsole -rcfile $RC magic.tcl > magic.log 2>&1
  has magic && { echo "== magic DRC"; cat magic_drc.txt; [ "$(awk '/^count/{print $2}' magic_drc.txt)" = 0 ] || fail magic_drc; }
fi

if has antenna; then
  mkdir -p ant
  cat > ant/ant.tcl <<EOF
gds maskhints yes
gds read $GDS
load $B
flatten ${B}_flat
load ${B}_flat
select top cell
extract do local
extract all
puts "ANTENNA_BEGIN"
antennacheck debug
antennacheck
puts "FEEDBACK [feedback count]"
puts "ANTENNA_END"
quit -noprompt
EOF
  (cd ant && magic -dnull -noconsole -rcfile $RC ant.tcl > ../antenna.log 2>&1)
  sed -n '/ANTENNA_BEGIN/,/ANTENNA_END/p' antenna.log > antenna.txt
  echo "== antenna (magic): count $(grep -c 'Antenna violation' antenna.txt)"
  grep -A1 'Antenna violation' antenna.txt | head -12
  grep -q 'Antenna violation' antenna.txt && fail antenna
fi

if has lvs; then
  (cd "$REPO" && python3 layout/tile_src.py)
  SETUP=$PDK_ROOT/$PDK/libs.tech/netgen/sky130A_setup.tcl
  cat > lvs.tcl <<EOF
set lay [readnet spice ${B}_lay.spice]
set sch [readnet spice $PDK_ROOT/$PDK/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice]
readnet verilog $REPO/../macros/serdesphy_digital/serdesphy_digital.pnl.v \$sch
readnet spice ${B}_src.spice \$sch
lvs "\$lay $B" "\$sch $B" $SETUP lvs.report
EOF
  netgen -batch source lvs.tcl > netgen.log 2>&1
  echo "== LVS"; grep -E "Circuits match|do not match|Netlists match|Final result|roperty errors" lvs.report | tail -4
  # netgen still says "Circuits match uniquely" when device properties (W, L, m) differ, and words
  # it as "Property errors were found" (top cell) or "had property errors" (a subcell)
  if grep -q "Final result: Circuits match uniquely" lvs.report && ! grep -qi "property errors" lvs.report
  then echo "LVS PASS"; else echo "LVS FAIL"; fail lvs; fi
fi

# one verdict over every stage that ran (CI requires it): DRC and antenna errors fail the tile too
echo
if [ -z "$FAILS" ]; then echo "TILE CHECK PASS ($STAGES)"; else echo "TILE CHECK FAIL:$FAILS"; exit 1; fi
