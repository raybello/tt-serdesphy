"""simkit: the analog test framework (runs inside the IIC-OSIC-TOOLS image).

Every analog module has a test file analog/sim/<module>/test_<module>.py with

    TITLE = '...'; SUMMARY = '...'          # shown in docs
    def run(r: Report): ...                  # sims -> r.metric(...), r.figure(...), r.text(...)

`tools/regress [module ...]` (= analog/sim/regress.py) runs them, writes
docs/modules/<module>.md (+ figures, metrics JSON) and refreshes the analog status
table in docs/info.md. Nothing in docs/modules/ is hand-edited.

Pieces here:
  netlist(cell)            xschem -> .subckt text of a generated schematic (analog/xschem/<cell>.sch)
  Deck / run_decks(...)    ngspice batch runs in parallel, each in its own dir with .spiceinit
  results(log)             'RESULT key value' lines -> dict (decks print them with echo)
  wrdata(path)             ngspice wrdata text -> numpy columns
  CORNERS, PVT             process / temperature / supply sets (plan D8)
  style(), annotate(), spec_band()   one plot style for every figure
  Report                   metrics with spec limits + figures + text -> markdown
"""
import concurrent.futures as cf
import datetime
import json
import os
import re
import subprocess

import numpy as np

ANA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # analog/
REPO = os.path.dirname(ANA)
# Inside the container, keep ngspice scratch files (decks, wrdata, logs) on local /tmp instead of sshfs
# (orders of magnitude faster I/O and no sshfs cache lag). Override with SIM_BUILD if needed.
BUILD = os.environ.get('SIM_BUILD') or ('/tmp/tt_sim' if os.path.isdir('/foss/designs') else os.path.join(ANA, 'build', 'sim'))
DOCS = os.path.join(REPO, 'docs', 'modules')
# Deck reuse (tools/regress --reuse, or SIM_REUSE=1): a deck whose deck.spice and .spiceinit (bar num_threads) are
# byte-identical to a previous run's in the same BUILD dir, and that run finished (its 'done' stamp), is not
# simulated again; its log and output files are used as they are. For resuming a long run that died (OOM, a VM
# restart) or re-analysing finished decks after a test-code fix: BUILD must persist (regress --reuse puts it
# under analog/build/sim_reuse/). REUSED counts the decks taken over in this process.
REUSE = bool(os.environ.get('SIM_REUSE'))
REUSED = [0]
PDK_ROOT = os.environ.get('PDK_ROOT', '/foss/pdks')
PDK = os.path.join(PDK_ROOT, 'sky130A')
MODELS = f'.lib {PDK}/libs.tech/combined/sky130.lib.spice {{corner}}'
STDCELLS = f'.include {PDK}/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice'
STDCELLS += f'\n.include {os.path.join(ANA, "xschem", "tcells.spice")}'   # tc_* gates as transistors
WORKERS = int(os.environ.get('SIM_WORKERS', os.cpu_count() or 4))
# ngspice threads per deck, at least (SIM_THREADS): when memory caps the parallel decks (regress.py PEX_WORKERS),
# each deck gets threads so the run still occupies >= 8 CPUs
THREADS = int(os.environ.get('SIM_THREADS', 1))
# PEX mode (tools/regress --pex): every block with an extracted netlist (analog/layout/pex/<cell>.spice, from
# layout/pex.sh) is simulated as extracted, R + C, in place of its schematic. SIMKIT_PEX=all, or a comma list.
_pex = os.environ.get('SIMKIT_PEX', '')
PEX_DIR = os.path.join(ANA, 'layout', 'pex')
PEX = (None if not _pex else
       {f[:-6] for f in os.listdir(PEX_DIR) if f.endswith('.spice')} if _pex == 'all' else set(_pex.split(',')))

# --- PVT (plan D8). Corner = (process, temp C, VDD V)
PROCESSES = ['tt', 'ss', 'ff', 'sf', 'fs']
TEMPS = [-40, 27, 85]
SUPPLIES = [1.62, 1.80, 1.98]
NOMINAL = ('tt', 27, 1.80)
# Bias current range every block is verified over, as a fraction of the nominal 10 uA iref: serdes_bias's
# outputs track VDD/3 / R_poly, 6.1 .. 13.3 uA over PVT incl. resistor corners (docs/modules/bias.md).
IREF_RANGE = (0.6, 1.4)
# full grid for range-type specs; 'edges' = every process at the temp/supply extremes that matter
PVT_FULL = [(p, t, v) for p in PROCESSES for t in TEMPS for v in SUPPLIES]
# corner set for the extracted-layout re-runs (tools/regress --pex replaces PVT_FULL / PVT_EDGES with it):
# nominal and the four extremes of process x temperature x supply
PVT_PEX = [NOMINAL, ('ss', 85, 1.62), ('ss', -40, 1.62), ('ff', -40, 1.98), ('ff', 85, 1.98)]
PVT_EDGES = [NOMINAL] + [(p, t, v) for p in PROCESSES for (t, v) in ((-40, 1.98), (85, 1.62), (27, 1.80))
                         if (p, t, v) != NOMINAL]
# fast iteration mode (tools/regress --fast, or SIM_FAST=1): every corner list is the nominal corner only. For layout
# loops: check the nominal specs in minutes, then sign off with a full run. A fast run never writes docs/
FAST = bool(os.environ.get('SIM_FAST'))


def corners(cs):
    """A test's own corner list, or only the nominal corner in fast mode."""
    return [NOMINAL] if FAST else list(cs)


def set_fast():
    global FAST, PVT_FULL, PVT_EDGES, PVT_PEX
    FAST = True
    PVT_FULL = PVT_EDGES = PVT_PEX = [NOMINAL]


if FAST:
    set_fast()


def ctag(c):
    p, t, v = c
    return f'{p}_{"m" if t < 0 else ""}{abs(t)}C_{v:.2f}V'.replace('.', 'p')


def clabel(c):
    return f'{c[0]} {c[1]}°C {c[2]:.2f} V'


# --- netlisting
_netlist_cache = {}
_schematic_cache = {}   # the same before pex_swap (instance -> cell names for node())


def netlist(cell, params=None):
    """.subckt text of analog/xschem/<cell>.sch (xschem, top as subckt). params: {name: value}
    appended to the .subckt line as defaults (the top-level netlist drops them)."""
    if cell not in _netlist_cache:
        out = os.path.join(BUILD, '_netlist')
        os.makedirs(out, exist_ok=True)
        p = subprocess.run(['xschem', '-n', '-s', '-q', '--tcl', 'set top_subckt 1', '-o', out,
                            f'xschem/{cell}.sch'], cwd=ANA, capture_output=True, text=True)
        path = os.path.join(out, f'{cell}.spice')
        if not os.path.exists(path):
            raise RuntimeError(f'xschem netlist of {cell} failed:\n{p.stdout}\n{p.stderr}')
        s = open(path).read()
        if 'IS MISSING' in s:
            raise RuntimeError(f'{cell}: symbol missing in netlist ({path})')
        # the top cell (commented out by xschem's top_subckt mode) plus every child subckt
        blocks = re.findall(r'^\**\.subckt .*?^\**\.ends', s, re.S | re.M)
        top = [b for b in blocks if re.match(rf'^\**\.subckt {cell} ', b)]
        kids = [b for b in blocks if b not in top]
        s = '\n\n'.join(re.sub(r'^\**\.(subckt|ends)', r'.\1', b, flags=re.M) for b in top + kids)
        _schematic_cache[cell] = s
        if PEX:
            s = pex_swap(s)
        _netlist_cache[cell] = s
    s = _netlist_cache[cell]
    if params:
        extra = ' '.join(f'{k}={v}' for k, v in params.items())
        s = re.sub(rf'^(\.subckt {cell} [^\n]*)', rf'\1 {extra}', s, count=1, flags=re.M)
    return s + '\n'


def _subckts(text):
    """{cell (lower case): (port tokens, body lines with continuations joined)} of a netlist text."""
    text = re.sub(r'\n\+', ' ', text)
    out = {}
    for m in re.finditer(r'^\.subckt\s+(\S+)([^\n]*)\n(.*?)^\.ends', text, re.S | re.M | re.I):
        out[m.group(1).lower()] = (m.group(2).split(), m.group(3).splitlines())
    return out


def node(cell, path):
    """Name, inside an instance of `cell`, of the node the schematic calls `path` (e.g. 'xvco.n0'), in the
    netlist this run actually simulates: the hierarchical path through schematics, or the flat extraction's
    name ('pll_vco_0.n0': magic prefixes each cell instance <cell>_<k>) when a block on the way is extracted
    (tools/regress --pex). Raises if the node is not there or is ambiguous -- ngspice only warns about an .ic
    or .save on a non-existent node and runs on without it (SERDESPHY-17)."""
    netlist(cell)
    sim, sch = _subckts(_netlist_cache[cell]), _subckts(_schematic_cache[cell])
    comps = path.split('.')

    def nodes(c):
        ports, lines = sim[c]
        return {t.lower(): t for t in ports + [t for ln in lines if ln[:1] not in ('*', '.') for t in ln.split()[1:]]
                if '=' not in t}

    def child_of(c, inst, table):
        for ln in table[c][1]:
            toks = ln.split()
            if toks and toks[0].lower() == inst.lower():
                return [t for t in toks if '=' not in t][-1].lower()

    cur, out = cell.lower(), []
    for i, comp in enumerate(comps[:-1]):
        child = child_of(cur, comp, sim)
        if child in sim:                       # hierarchical: descend into the instance's subckt
            out.append(comp)
            cur = child
            continue
        # cur is a flat extraction: map the remaining instances to magic's <cell>_<k> prefixes
        pre, sc = '', cur
        for inst in comps[i:-1]:
            ch = child_of(sc, inst, sch)
            if ch is None:
                raise ValueError(f'{cell}: no instance {inst} in {sc} (path {path})')
            pre += rf'{re.escape(ch)}_\d+\.'
            sc = ch
        hits = sorted(n for k, n in nodes(cur).items() if re.fullmatch(pre + re.escape(comps[-1].lower()), k))
        if len(hits) != 1:
            raise ValueError(f'{cell} (extracted): node {path} -> {hits or "not found"}')
        return '.'.join(out + [hits[0]])
    if comps[-1].lower() not in nodes(cur):
        raise ValueError(f'{cell}: no node {path} ({cur} has no {comps[-1]})')
    return '.'.join(out + [nodes(cur)[comps[-1].lower()]])


def pex_swap(s):
    """Replace each .subckt ... .ends of a block in PEX with its extracted netlist (same name, port order).
    The swapped blocks are listed in PEX_USED."""
    for b in sorted(PEX):
        pat = re.compile(rf'^\.subckt\s+{re.escape(b)}\s.*?^\.ends\b[^\n]*\n?', re.S | re.M | re.I)
        if not pat.search(s):
            continue
        txt = open(os.path.join(PEX_DIR, b + '.spice')).read()
        body = re.search(rf'^\.subckt\s+{re.escape(b)}\s.*?^\.ends\b[^\n]*', txt, re.S | re.M | re.I).group(0)
        s = pat.sub(lambda _: body + '\n', s, count=1)
        PEX_USED.add(b)
    return s


PEX_USED = set()


def ports(cell):
    """Port names of a generated cell's .subckt, in netlist order."""
    head = re.search(rf'^\.subckt {cell} ([^\n]*)', netlist(cell), re.M).group(1)
    return [t for t in head.split() if '=' not in t]


def inst(name, cell, **conn):
    """Instance line connected by port name (a port not given connects to the net of
    its own name), so testbenches never depend on the symbol's pin order."""
    pl = ports(cell)
    unknown = set(conn) - set(pl)
    if unknown:
        raise ValueError(f'{cell} has no port(s) {sorted(unknown)}; ports: {pl}')
    return f"{name} {' '.join(conn.get(p, p) for p in pl)} {cell}"


# --- ngspice
class Deck:
    def __init__(self, name, text, tag=None):
        self.name, self.text, self.tag = name, text, tag


def check_deck(text):
    """ngspice instance names are case-insensitive: 'VD' and 'Vd' collide ('device already exists').
    Raise a clear error for top-level duplicates instead of a failed simulation."""
    seen, depth, control = {}, 0, False
    for line in text.splitlines():
        t = line.strip()
        low = t.lower()
        if low.startswith('.control'):
            control = True
        elif low.startswith('.endc'):
            control = False
        elif low.startswith('.subckt'):
            depth += 1
        elif low.startswith('.ends'):
            depth -= 1
        elif not control and depth == 0 and t and t[0].isalpha():
            name = t.split()[0]
            if name.lower() in seen:
                raise ValueError(f'deck has two instances named {seen[name.lower()]!r} and {name!r} '
                                 '(ngspice names are case-insensitive)')
            seen[name.lower()] = name


def save_top(text):
    """An extracted netlist has thousands of internal nodes, and ngspice keeps every node of every time
    point (GBs for a long transient: out-of-memory kills when decks run in parallel). Unless the deck
    has its own .save: save only the top-level nets, the voltage sources' currents and every
    instance-internal vector the deck names (x1.<net>)."""
    if re.search(r'^\s*\.save\b', text, re.M | re.I):
        return text
    nets, srcs, depth, control = set(), set(), 0, False
    for line in text.replace('\n+', ' ').splitlines():
        t = line.split()
        if not t:
            continue
        low = t[0].lower()
        if low == '.control':
            control = True
        elif low == '.endc':
            control = False
        elif low.startswith('.subckt'):
            depth += 1
        elif low.startswith('.ends'):
            depth -= 1
        elif not control and depth == 0 and t[0][0].isalpha():
            k = t[0][0].lower()
            pos = [x for x in t[1:] if '=' not in x and '(' not in x and ')' not in x]
            n = {'x': len(pos) - 1, 'm': 4, 'q': 3, 't': 4, 'e': 4, 'g': 4}.get(k, 2)
            nets.update(pos[:n])
            if k == 'v':
                srcs.add(t[0])
    nets -= {'0', 'gnd', 'GND'}
    inner = set(re.findall(r'\b(x\w*\.[\w.]+)', text, re.I))
    vecs = [f'v({n})' for n in sorted(nets | inner)] + [f'i({v})' for v in sorted(srcs)]
    save = '.save ' + ' '.join(vecs)
    return re.sub(r'^(\.control\b)', lambda m: save + '\n' + m.group(1), text, count=1, flags=re.M | re.I)


def _run_one(group, d, threads):
    wd = os.path.join(BUILD, group, d.name)
    for _ in range(5):          # the host mount (Colima) can lag a concurrent mkdir / rm
        try:
            os.makedirs(wd, exist_ok=True)
            break
        except FileNotFoundError:
            import time
            time.sleep(0.2)
    with open(os.path.join(REPO, '.spiceinit')) as fh:
        init = re.sub(r'set num_threads=\d+', f'set num_threads={threads}', fh.read())
    # Use KLU sparse solver for extracted (R+C) netlists (huge speedup on 10k-50k element RC meshes)
    # whenever the deck does not run .noise (ngspice refuses .noise with KLU).
    if PEX_USED and not os.environ.get('SIM_NO_KLU') and not re.search(r'(?m)^\s*\.?noise\b', d.text, re.I):
        if 'option klu' not in init:
            init = init.rstrip('\n') + '\noption klu\n'
    check_deck(d.text)
    text = save_top(d.text) if PEX_USED else d.text
    stamp = os.path.join(wd, 'done')
    key = _reuse_key(text, init)
    if REUSE and _read(stamp) == key and os.path.exists(os.path.join(wd, 'deck.log')):
        log = _read(os.path.join(wd, 'deck.log'))
        _ic_guard(wd, log)
        REUSED[0] += 1
        print(f'   reuse {group}/{d.name} (identical deck, finished earlier)', flush=True)
        return d, wd, log
    if os.path.exists(stamp):
        os.remove(stamp)            # (a stamp of this run's deck is written only once ngspice has finished)
    with open(os.path.join(wd, '.spiceinit'), 'w') as fh:
        fh.write(init)
    with open(os.path.join(wd, 'deck.spice'), 'w') as fh:
        fh.write(text)
    p = subprocess.run(['ngspice', '-b', 'deck.spice'], cwd=wd, capture_output=True, text=True)
    log = p.stdout + p.stderr
    with open(os.path.join(wd, 'deck.log'), 'w') as fh:
        fh.write(log)
    _ic_guard(wd, log)              # before the stamp: a deck that fails it is never reused
    with open(stamp, 'w') as fh:
        fh.write(key)
    return d, wd, log


def _ic_guard(wd, log):
    # ngspice only warns about an .ic / .nodeset on a node that is not in the netlist (e.g. a schematic path in an
    # extracted run) and simulates without it: a test that does not do what it says is a failure (SERDESPHY-17)
    bad = sorted(set(re.findall(r'(?:IC|NODESET) on non-existent node - ([^\s,]+)', log, re.I)))
    if bad:
        raise RuntimeError(f'{wd}: initial condition on non-existent node(s) {bad} (use simkit.node())')


def _read(path):
    try:
        with open(path) as fh:
            return fh.read()
    except OSError:
        return None


def _reuse_key(text, init):
    import hashlib
    h = hashlib.sha256(text.encode())
    h.update(re.sub(r'set num_threads=\d+', '', init).encode())
    return h.hexdigest()


def run_decks(group, decks, threads=1, workers=None):
    """Run decks in parallel; returns [(deck, workdir, log)] in input order."""
    workers = workers or max(1, WORKERS // threads)
    threads = max(threads, THREADS)
    os.makedirs(os.path.join(BUILD, group), exist_ok=True)
    with cf.ThreadPoolExecutor(workers) as ex:
        return list(ex.map(lambda d: _run_one(group, d, threads), decks))


def results(log):
    """'RESULT key value [key value ...]' lines -> list of dicts (one per line)."""
    out = []
    for line in log.splitlines():
        if line.startswith('RESULT '):
            t = line.split()[1:]
            row = {}
            for k, v in zip(t[0::2], t[1::2]):
                try:
                    row[k] = float(v)
                except ValueError:
                    row[k] = v
            out.append(row)
    return out


def wrdata(path):
    """ngspice 'wrdata' file -> 2-D array (columns as written: x y x y ...)."""
    # numpy >= 1.23's loadtxt parses in C at about the array's own size (34 MB pll_loop file: 17 MB peak, 0.6 s;
    # np.fromfile is no better), so the OOM kills seen in long PEX runs were VM-wide pressure, not this loader
    return np.loadtxt(path, ndmin=2)


def crossings(t, y, level, rising=True):
    """Interpolated times where y crosses level."""
    a, b = y[:-1], y[1:]
    idx = np.where((a < level) & (b >= level))[0] if rising else np.where((a > level) & (b <= level))[0]
    return t[idx] + (level - a[idx]) * (t[idx + 1] - t[idx]) / (b[idx] - a[idx])


# --- plotting
def style():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        'figure.dpi': 110, 'savefig.dpi': 130, 'figure.figsize': (8.0, 4.8),
        'axes.grid': True, 'grid.alpha': 0.3, 'axes.titlesize': 11.5, 'axes.titleweight': 'bold',
        'axes.labelsize': 10, 'legend.fontsize': 8, 'xtick.labelsize': 9, 'ytick.labelsize': 9,
        'axes.spines.top': False, 'axes.spines.right': False, 'savefig.bbox': 'tight',
        # spacing: every figure lays itself out, so stacked / side-by-side panels never run their titles, tick
        # labels and axis labels into each other (no test calls tight_layout)
        'figure.constrained_layout.use': True, 'figure.constrained_layout.h_pad': 0.06,
        'figure.constrained_layout.w_pad': 0.06, 'figure.constrained_layout.hspace': 0.04,
        'figure.constrained_layout.wspace': 0.04,
        'legend.framealpha': 0.9,
    })
    return plt


def headroom(ax, frac=0.12, top=True):
    """Extend the y range by frac of its span (top or bottom) so an annotation or legend sits clear of the data
    and of the title."""
    lo, hi = ax.get_ylim()
    d = (hi - lo) * frac
    ax.set_ylim(lo, hi + d) if top else ax.set_ylim(lo - d, hi)


def annotate(ax, x, y, text, dx=20, dy=20, color='black', fs=8.5):
    """Boxed callout with an arrow to (x, y). The box is drawn above the data (zorder) and clipped to the figure,
    never over the title: pass dx/dy that keep it inside the axes (negative dx near the right edge)."""
    ax.annotate(text, (x, y), xytext=(dx, dy), textcoords='offset points', fontsize=fs, color=color,
                ha='right' if dx < 0 else 'left', va='top' if dy < 0 else 'bottom', zorder=10,
                arrowprops=dict(arrowstyle='->', color=color, lw=0.8, shrinkA=2, shrinkB=2),
                bbox=dict(boxstyle='round,pad=0.25', fc='white', ec=color, lw=0.6, alpha=0.9))


def callout_top(ax, x, y, text, xt, color='black', fs=8.5, yt=0.97):
    """Boxed callout parked in the top strip of the axes (yt: axes fraction of its top edge; make room with
    headroom()) with an arrow down to the data point (x, y), so the box hides no bars or curves. xt is the box's
    x (data); the box grows away from x."""
    ax.annotate(text, (x, y), xytext=(xt, yt), textcoords=ax.get_xaxis_transform(), fontsize=fs, color=color,
                ha='left' if xt >= x else 'right', va='top', zorder=10,
                arrowprops=dict(arrowstyle='->', color=color, lw=0.8, shrinkA=2, shrinkB=2),
                bbox=dict(boxstyle='round,pad=0.25', fc='white', ec=color, lw=0.6, alpha=0.9))


def spec_band(ax, lo=None, hi=None, axis='y', label='spec', color='tab:green'):
    """Shade the allowed region (lo..hi) and draw its limits dashed."""
    span = ax.axhspan if axis == 'y' else ax.axvspan
    line = ax.axhline if axis == 'y' else ax.axvline
    lim = ax.get_ylim() if axis == 'y' else ax.get_xlim()
    a = lo if lo is not None else lim[0]
    b = hi if hi is not None else lim[1]
    span(a, b, color=color, alpha=0.08, label=label)
    for v in (lo, hi):
        if v is not None:
            line(v, color=color, ls='--', lw=1)


# --- report
def fmtv(v, f='{:.3g}'):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return 'n/a'
    return f.format(v) if isinstance(v, (int, float)) else str(v)


def results_table(metrics, marks=('✅', '❌')):
    """Markdown table of metrics (dicts as Report.metric stores them / metrics.json holds them).
    marks: (pass, fail) symbols; docs/info.md uses words (the datasheet PDF font has no emoji)."""
    L = ['| Parameter | Condition | Measured | Spec | Check |', '|:-----|:----|:---|:---|:-|']
    for m in metrics:
        f = m.get('fmt', '{:.3g}')
        spec = ('≥ ' + fmtv(m['lo'], f) if m['hi'] is None else
                '≤ ' + fmtv(m['hi'], f) if m['lo'] is None else
                f"{fmtv(m['lo'], f)} … {fmtv(m['hi'], f)}") if (m['lo'] is not None or m['hi'] is not None) else '—'
        mark = {True: marks[0], False: marks[1], None: ''}[m['ok']]
        val = fmtv(m['value'], f) + (f" {m['unit']}" if m['unit'] else '')
        spec += f" {m['unit']}" if spec != '—' and m['unit'] else ''
        note = f" ({m['note']})" if m.get('note') else ''
        cells = [str(c).replace('|', '\\|') for c in (f"{m['name']}{note}", m['cond'], val, spec)]
        L.append(f"| {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} | {mark} |")
    return L


def compress_png(path, width=1000, colors=32):
    """Shrink a matplotlib PNG in place: resize to <= width px, quantise to a small palette."""
    from PIL import Image
    im = Image.open(path).convert('RGB')
    w, h = im.size
    if w > width:
        im = im.resize((width, round(h * width / w)), Image.LANCZOS)
    im.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)


class Report:
    """Collects one module's results and writes docs/modules/<module>.md."""

    def __init__(self, module, title, summary=''):
        self.module, self.title, self.summary = module, title, summary
        self.metrics, self.figures, self.blocks = [], [], []
        self.figdir = os.path.join(DOCS, module)
        # never delete a module's results: its figures / json are referenced from other documents (info.md, the
        # datasheet). Each run overwrites what it writes; anything it does not write stays as it was
        os.makedirs(self.figdir, exist_ok=True)
        self.headline = None

    def metric(self, name, value, unit='', lo=None, hi=None, cond='', fmt='{:.3g}', note=''):
        """A measured value with an optional spec window [lo, hi]. Pass/fail is automatic."""
        if isinstance(value, (np.floating, np.integer, np.bool_)):
            value = value.item()
        ok = None
        if value is None or (isinstance(value, float) and np.isnan(value)):
            ok = False if (lo is not None or hi is not None) else None
        elif lo is not None or hi is not None:
            ok = bool((lo is None or value >= lo) and (hi is None or value <= hi))
        self.metrics.append(dict(name=name, value=value, unit=unit, lo=lo, hi=hi, cond=cond, ok=ok,
                                 fmt=fmt, note=note))
        return ok

    def figure(self, fig, name, caption, headline=False, title=None):
        """Save a figure (compressed: <= 1000 px wide, 32-colour palette PNG, ~20-40 kB, so every plot
        can be embedded in docs/info.md within TT's datasheet image budget)."""
        path = os.path.join(self.figdir, name + '.png')
        if title is None:
            sup = fig._suptitle.get_text() if getattr(fig, '_suptitle', None) else ''
            title = sup or next((a.get_title() for a in fig.axes if a.get_title()), name.replace('_', ' '))
        fig.savefig(path)
        import matplotlib.pyplot as plt
        plt.close(fig)
        compress_png(path)
        self.figures.append((name, caption, title))
        if headline or self.headline is None:
            self.headline = name if headline or self.headline is None else self.headline
        return path

    def text(self, md):
        self.blocks.append(md)

    @property
    def passed(self):
        return all(m['ok'] is not False for m in self.metrics)

    def write(self, elapsed):
        stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
        n_ok = sum(m['ok'] is True for m in self.metrics)
        n_bad = sum(m['ok'] is False for m in self.metrics)
        L = [f'# {self.title}', '',
             f'<!-- Generated by `tools/regress {self.module}` ({stamp}). Do not edit: change '
             f'analog/sim/{self.module}/test_{self.module}.py and rerun. -->', '',
             f'**Status: {"PASS" if self.passed else "FAIL"}** ({n_ok} specs met, {n_bad} failed) · '
             f'run {stamp} · {elapsed:.0f} s · tools `{os.environ.get("IIC_OSIC_TOOLS_VERSION", "?")}`', '']
        if self.summary:
            L += [self.summary, '']
        if self.metrics:
            L += ['## Results', ''] + results_table(self.metrics) + ['']
        for b in self.blocks:
            L += [b, '']
        if self.figures:
            L += ['## Plots', '']
            for name, cap, title in self.figures:
                L += [f'### {title}', '', f'![{name}]({self.module}/{name}.png)', '', f'*{cap}*', '']
        with open(os.path.join(DOCS, f'{self.module}.md'), 'w') as fh:
            fh.write('\n'.join(L))
        data = dict(module=self.module, title=self.title, passed=self.passed, run=stamp, elapsed_s=elapsed,
                    headline=self.headline, summary=self.summary, notes=self.blocks,
                    figures=[dict(name=n, caption=c, title=t) for n, c, t in self.figures],
                    metrics=[{k: (v if not isinstance(v, (np.floating,)) else float(v)) for k, v in m.items()}
                             for m in self.metrics])
        with open(os.path.join(self.figdir, 'metrics.json'), 'w') as fh:
            json.dump(data, fh, indent=1, default=float)
        return data


# --- serial-link helpers (PRBS stimulus, eye diagrams)
def prbs7(n, seed=0x7F):
    """n bits of PRBS-7 (x^7 + x^6 + 1), as the RTL generator."""
    s, out = seed & 0x7F, []
    for _ in range(n):
        b = ((s >> 6) ^ (s >> 5)) & 1
        s = ((s << 1) | b) & 0x7F
        out.append(b)
    return out


def manchester(bits):
    """IEEE 802.3 convention as the datasheet: 0 -> high-low, 1 -> low-high (two chips per bit)."""
    return [c for b in bits for c in ((0, 1) if b else (1, 0))]


def pwl(symbols, ui, tr, lo, hi, t0=0.0):
    """PWL source text for a symbol stream (one symbol per ui, edges of tr)."""
    pts = [(0.0, lo if not symbols[0] else hi)]
    level = symbols[0]
    for k, b in enumerate(symbols[1:], 1):
        if b != level:
            t = t0 + k * ui
            pts += [(t, hi if level else lo), (t + tr, hi if b else lo)]
            level = b
    return 'pwl(' + ' '.join(f'{t:.4e} {v:g}' for t, v in pts) + ')'


def eye(t, v, ui, t_start, thr=0.0, n_grid=200):
    """Fold v(t) (after t_start) on two UIs. Returns (phase_grid_ui, traces, height, width_ui, centre_ui).
    Height: smallest opening at the best sampling phase; width: horizontal opening at thr."""
    m = t >= t_start
    t, v = t[m] - t_start, v[m]
    nui = int(t[-1] // ui) - 1
    grid = np.linspace(0, 2 * ui, n_grid)
    traces = [np.interp(k * ui + grid, t, v) for k in range(0, nui - 1)]
    tr = np.array(traces)
    best = (0, 0.0)
    for j in range(n_grid // 2):
        col = tr[:, j + n_grid // 4]
        hi, lo = col[col > thr], col[col <= thr]
        h = (hi.min() - lo.max()) if len(hi) and len(lo) else 0.0
        if h > best[1]:
            best = (j + n_grid // 4, h)
    # width: span of phases around the best centre where the eye stays open by > 10 % of the swing
    swing = np.percentile(tr, 95) - np.percentile(tr, 5)
    def open_at(j):
        col = tr[:, j]
        hi, lo = col[col > thr], col[col <= thr]
        return len(hi) and len(lo) and (hi.min() - lo.max()) > 0.1 * swing
    a = b = best[0]
    while a > 0 and open_at(a - 1):
        a -= 1
    while b < n_grid - 1 and open_at(b + 1):
        b += 1
    width = (grid[b] - grid[a]) / ui if best[1] > 0 else 0.0
    return grid / ui, tr, best[1], width, grid[best[0]] / ui
