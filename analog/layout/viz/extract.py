"""magic R + C extraction of any GDS (a git revision's, or the working tree's) into build/viz/pex/<md5>/, the same
commands as analog/layout/pex.sh (magic 8.3.642), keeping magic's work files: the .res.ext holds every R-network
node with its coordinates (rnode name R C x y, in 0.005 um units), which the supply-integrity maps need.

    path = extract(block, gds)     -> dict(spice=<pexfix'd subckt>, resext=<.res.ext>, dir=<work dir>)
"""
import hashlib
import os
import shutil
import subprocess

import common as C

MAGIC = os.path.join(C.ANA, 'build', 'magic642', 'bin', 'magic')
RC = os.path.join(os.environ.get('PDK_ROOT', '/foss/pdks'), 'sky130A', 'libs.tech', 'magic', 'sky130A.magicrc')
UNIT = 0.005          # um per magic internal unit in the .ext / .res.ext coordinates (sky130A tech, scale 1 2)


def extract(block, gds, ref=None):
    md5 = hashlib.md5(open(gds, 'rb').read()).hexdigest()[:12]
    out = os.path.join(C.CACHE, 'pex', f'{block}_{md5}')
    spice = os.path.join(out, f'{block}_pex.spice')
    resext = os.path.join(out, f'{block}.res.ext')
    if os.path.exists(spice) and os.path.exists(resext):
        return dict(spice=spice, resext=resext, dir=out)
    os.makedirs(out, exist_ok=True)
    shutil.copy(gds, os.path.join(out, f'{block}.gds'))
    ref = ref or os.path.join(C.ANA, 'layout', 'ref', f'{block}.spice')
    tcl = f"""gds read {block}.gds
load {block}
flatten {block}_flat
load {block}_flat
cellname delete {block}
cellname rename {block}_flat {block}
select top cell
extract do local
extract all
ext2sim labels on
ext2sim
extresist tolerance 10
extresist
ext2spice lvs
ext2spice cthresh 0
ext2spice extresist on
ext2spice -o {block}_raw.spice
quit -noprompt
"""
    open(os.path.join(out, 'pex.tcl'), 'w').write(tcl)
    magic = MAGIC if os.path.exists(MAGIC) else 'magic'
    subprocess.run([magic, '-dnull', '-noconsole', '-rcfile', RC, 'pex.tcl'], cwd=out, capture_output=True)
    subprocess.run(['python3', os.path.join(C.ANA, 'layout', 'pexfix.py'), f'{block}_raw.spice', ref, spice],
                   cwd=out, capture_output=True)
    if not os.path.exists(spice):
        raise RuntimeError(f'extraction of {gds} failed (see {out})')
    return dict(spice=spice, resext=resext, dir=out)


def rnodes(resext):
    """{node name: (x, y) um} from a .res.ext."""
    out = {}
    for ln in open(resext):
        if ln.startswith('rnode'):
            t = ln.split()
            out[t[1].strip('"')] = (int(t[4]) * UNIT, int(t[5]) * UNIT)
    return out
