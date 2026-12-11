"""Shared pieces of the layout-analysis toolkit: block list, GDS / metadata loading (any git revision), layer
regions, net extraction (KLayout connectivity), net classes, and the figure conventions every plot follows.

Coordinates are um. A block's metadata (devices, resistors, parts, declared groups) comes from its generator:
analog/layout/meta/<block>.json (lay.Block.write); blocks hardened with LibreLane have none.
"""
import functools
import json
import os
import re
import subprocess
import sys

import numpy as np

import klayout.db as db

HERE = os.path.dirname(os.path.abspath(__file__))
ANA = os.path.normpath(os.path.join(HERE, '..', '..'))          # analog/
ROOT = os.path.dirname(ANA)
sys.path.insert(0, os.path.join(ANA, 'layout', 'gen'))
import sky130_facts as F                                         # noqa: E402

DOCS = os.path.join(ROOT, 'docs', 'modules', 'layout')
CACHE = os.path.join(ANA, 'build', 'viz')

# every analysed layout, in the optimisation order (docs order); 'tile' is the TT tile
BLOCKS = ['pll_cp', 'pll_vco', 'rx_la', 'pll_lf', 'tx_cml', 'serdes_bias', 'bias_gen', 'pll_pfd', 'pll_div',
          'pll', 'rx_samplers', 'dbg_mux', 'dbg_tg', 'tile']
TITLES = {'pll_cp': 'PLL charge pump', 'pll_vco': 'PLL VCO', 'rx_la': 'RX limiting amplifier',
          'pll_lf': 'PLL loop filter', 'tx_cml': 'TX CML driver', 'serdes_bias': 'Bias distribution',
          'bias_gen': 'Bias generator', 'pll_pfd': 'PLL phase-frequency detector', 'pll_div': 'PLL divider ÷10',
          'pll': 'PLL assembly', 'rx_samplers': 'CDR phase samplers', 'dbg_mux': 'Analog debug mux',
          'dbg_tg': 'Debug transmission gate', 'tile': 'Tiny Tapeout tile'}
MACROS = {'pll_pfd', 'pll_div', 'rx_samplers'}          # LibreLane std-cell macros: no generator metadata
TILE_TOP = 'tt_um_raybello_serdesphy_top'
DIGITAL = 'serdesphy_digital'

LAYERS = {
    'nwell': (64, 20), 'diff': (65, 20), 'tap': (65, 44), 'poly': (66, 20), 'licon': (66, 44), 'li': (67, 20),
    'mcon': (67, 44), 'm1': (68, 20), 'via1': (68, 44), 'm2': (69, 20), 'via2': (69, 44), 'm3': (70, 20),
    'via3': (70, 44), 'm4': (71, 20), 'via4': (71, 44), 'm5': (72, 20), 'capm': (89, 44), 'cap2m': (97, 44),
    'nsdm': (93, 44), 'psdm': (94, 20), 'lvtn': (125, 44), 'hvtp': (78, 44), 'hvi': (75, 20),
    'poly_res': (66, 13), 'rpm': (86, 20), 'urpm': (79, 20), 'dnwell': (64, 18), 'prb': (235, 4),
}
LABELS = {'li': [(67, 5), (67, 16)], 'm1': [(68, 5), (68, 16)], 'm2': [(69, 5), (69, 16)],
          'm3': [(70, 5), (70, 16)], 'm4': [(71, 5), (71, 16)], 'm5': [(72, 5), (72, 16)]}
METALS = ['li', 'm1', 'm2', 'm3', 'm4', 'm5']
CUTS = {('li', 'm1'): 'mcon', ('m1', 'm2'): 'via1', ('m2', 'm3'): 'via2', ('m3', 'm4'): 'via3',
        ('m4', 'm5'): 'via4'}


# ------------------------------------------------------------------ revisions and files
def git_rev(rev='HEAD'):
    try:
        return subprocess.run(['git', '-c', 'safe.directory=*', 'rev-parse', '--short', rev], cwd=ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except Exception:
        return '?'


def worktree_dirty(paths):
    r = subprocess.run(['git', '-c', 'safe.directory=*', 'status', '--porcelain', '--'] + paths, cwd=ROOT, capture_output=True, text=True)
    return bool(r.stdout.strip())


def rel_gds(block):
    if block == 'tile':
        return f'gds/{TILE_TOP}.gds'
    return f'analog/layout/{block}.gds'


def rel_meta(block):
    return f'analog/layout/meta/{block}.json'


def rel_pex(block):
    return f'analog/layout/pex/{block}.spice'


def fetch(rel, rev=None):
    """Path of repo file rel at git revision rev (None: the working tree). Revisions go to build/viz/rev/."""
    if rev is None:
        p = os.path.join(ROOT, rel)
        return p if os.path.exists(p) else None
    out = os.path.join(CACHE, 'rev', rev, rel)
    if not os.path.exists(out):
        r = subprocess.run(['git', '-c', 'safe.directory=*', 'show', f'{rev}:{rel}'], cwd=ROOT, capture_output=True)
        if r.returncode:
            return None
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, 'wb').write(r.stdout)
    return out


def rev_label(rev, block=None):
    """Short label of what is analysed: a commit, or the working tree: HEAD when the block's GDS / metadata /
    extraction are as committed, else HEAD+wt."""
    if rev:
        return git_rev(rev)
    if block and not worktree_dirty([rel_gds(block), rel_meta(block), rel_pex(block)]):
        return git_rev()
    return f'{git_rev()}+wt'


# ------------------------------------------------------------------ layout
class Lay:
    """A block's GDS flattened per layer (regions in dbu = 1 nm), plus its generator metadata."""

    def __init__(self, block, rev=None, gds=None, meta=None):
        self.block, self.rev = block, rev
        self.path = gds or fetch(rel_gds(block), rev)
        if self.path is None:
            raise FileNotFoundError(f'{rel_gds(block)} at {rev or "worktree"}')
        self.ly = db.Layout()
        self.ly.read(self.path)
        self.top = self.ly.top_cell() if block != 'tile' else self.ly.cell(TILE_TOP) or self.ly.top_cell()
        self.dbu = self.ly.dbu
        self.bbox = self.top.dbbox()
        mp = meta if meta is not None else fetch(rel_meta(block), rev)
        self.meta = json.load(open(mp)) if isinstance(mp, str) and os.path.exists(mp) else \
            (mp if isinstance(mp, dict) else None)
        self._reg = {}
        self.skip = ()
        if block == 'tile':
            self.skip = tuple(c.name for c in self.ly.each_cell() if c.name.startswith(DIGITAL))

    def it(self, li):
        it = db.RecursiveShapeIterator(self.ly, self.top, li)
        for name in self.skip:
            it.unselect_cells(name)
        return it

    def region(self, name, all_cells=False):
        """Merged region of layer name (dbu). At the tile the digital macro is left out unless all_cells."""
        key = (name, all_cells)
        if key not in self._reg:
            li = self.ly.find_layer(*LAYERS[name])
            if li is None:
                r = db.Region()
            else:
                r = db.Region(db.RecursiveShapeIterator(self.ly, self.top, li) if all_cells else self.it(li))
            r.merge()
            self._reg[key] = r
        return self._reg[key]

    def um(self, v):
        return v * self.dbu

    def area(self, name):
        return self.region(name).area() * self.dbu ** 2

    def gates(self):
        """Transistor gates (poly over diff, minus poly resistors): region."""
        return (self.region('poly') & self.region('diff'))

    # -------- metadata helpers
    @property
    def devices(self):
        return self.meta['devices'] if self.meta else []

    @property
    def resistors(self):
        return self.meta['resistors'] if self.meta else []

    @property
    def parts(self):
        return self.meta['parts'] if self.meta else []

    @property
    def declared(self):
        return self.meta.get('meta', {}) if self.meta else {}

    def device(self, name):
        """Devices whose name is name or name#k (the parallel pieces of one schematic device)."""
        return [d for d in self.devices if d['name'] and (d['name'] == name or d['name'].split('#')[0] == name)]

    def macro_box(self):
        """The digital macro's outline in the tile (um box) or None."""
        for inst in self.top.each_inst():
            if inst.cell.name.startswith(DIGITAL):
                return inst.dbbox()
        return None


# ------------------------------------------------------------------ nets
CONDUCTORS = ['sd', 'tap', 'poly', 'li', 'm1', 'm2', 'm3', 'm4', 'm5']


@functools.lru_cache(maxsize=8)
def _nets_cached(path, block, skip):
    lay = _LAY_BY_PATH[path]
    return _extract(lay)


_LAY_BY_PATH = {}


def nets(lay):
    """{net: {layer: Region}} from KLayout connectivity over diff (minus gates) / tap / poly / li .. met5 and
    the label texts. A net named by several labels gets the first (sorted); unnamed nets are dropped."""
    _LAY_BY_PATH[lay.path] = lay
    return _nets_cached(lay.path, lay.block, lay.skip)


def _extract(lay):
    ly, top = lay.ly, lay.top
    l2n = db.LayoutToNetlist(lay.it(ly.find_layer(*LAYERS['m1']) if ly.find_layer(*LAYERS['m1']) is not None else 0))
    L = {}

    def mk(name):
        li = ly.find_layer(*LAYERS[name])
        if li is None:
            li = ly.layer(*LAYERS[name])
        return l2n.make_layer(li, name)
    for n in ('diff', 'tap', 'poly', 'licon', 'li', 'mcon', 'm1', 'via1', 'm2', 'via2', 'm3', 'via3', 'm4', 'via4',
              'm5', 'capm', 'cap2m'):
        L[n] = mk(n)
    sd = L['diff'] - L['poly']
    l2n.register(sd, 'sd')
    pres = mk('poly_res')
    poly = L['poly'] - pres
    l2n.register(poly, 'polyc')
    v3 = L['via3'] - L['capm']                   # a via3 on a MIM lands on its top plate (capm), not met3
    l2n.register(v3, 'via3m')
    v4 = L['via4'] - L['cap2m']
    l2n.register(v4, 'via4m')
    for a in (sd, L['tap'], poly, L['li'], L['m1'], L['m2'], L['m3'], L['m4'], L['m5'], L['capm'], L['cap2m']):
        l2n.connect(a)
    for c in (sd, L['tap'], poly):
        l2n.connect(c, L['licon'])
    l2n.connect(L['licon'], L['li'])
    l2n.connect(L['li'], L['mcon'])
    l2n.connect(L['mcon'], L['m1'])
    l2n.connect(L['m1'], L['via1'])
    l2n.connect(L['via1'], L['m2'])
    l2n.connect(L['m2'], L['via2'])
    l2n.connect(L['via2'], L['m3'])
    l2n.connect(L['m3'], v3)
    l2n.connect(v3, L['m4'])
    l2n.connect(L['capm'], L['via3'])
    l2n.connect(L['via3'], L['m4'])
    l2n.connect(L['m4'], v4)
    l2n.connect(v4, L['m5'])
    l2n.connect(L['cap2m'], L['via4'])
    l2n.connect(L['via4'], L['m5'])
    for m, lst in LABELS.items():
        cond = L[m]
        for k, tl in enumerate(lst):
            li = ly.find_layer(*tl)
            if li is None:
                continue
            t = l2n.make_text_layer(li, f'{m}t{k}')
            l2n.connect(cond, t)
    l2n.extract_netlist()
    out = {}
    regs = {'sd': sd, 'tap': L['tap'], 'poly': poly, 'li': L['li'], 'm1': L['m1'], 'm2': L['m2'], 'm3': L['m3'],
            'm4': L['m4'], 'm5': L['m5'], 'capm': L['capm']}
    circ = next(iter(l2n.netlist().each_circuit_top_down()), None)
    if circ is None:
        return out
    for net in circ.each_net():
        if not net.name:
            continue
        name = sorted(net.name.split(','))[0]
        shapes = {}
        for k, r in regs.items():
            s = l2n.shapes_of_net(net, r, True)
            if not s.is_empty():
                shapes[k] = s.merged()
        if name in out:                           # two islands with one label: merge
            for k, s in shapes.items():
                out[name][k] = (out[name].get(k, db.Region()) + s).merged()
        else:
            out[name] = shapes
    return out


# ------------------------------------------------------------------ net classes
SUPPLY = re.compile(r'^(VDD|VSS|VAPWR|VDPWR|VGND|vdd|vss|gnd)$')
CLASS = {   # per block: regex -> class (first match); fallback 'signal'
    'pll_cp': [(r'^(up|upb|dn|dnb)$', 'clock'), (r'^(out|vdum)$', 'highz'),
               (r'^(iref|pr|pu|pdn|vbb|tp|tn)$', 'bias')],
    'pll_vco': [(r'^(ph\d|n\d)$', 'clock'), (r'^(vctrl|sdeg)$', 'highz'), (r'^(iref|isum|vbn|lv|.*\.lv|v)$', 'bias')],
    'rx_la': [(r'^(out|co|cob|cd)$', 'clock'), (r'^(g1n|g1p|inn|inp|lfn|lfp)$', 'highz'),
              (r'^(iref|vcm|vdx|vds|vb.*|tb.*)$', 'bias')],
    'pll_lf': [(r'^(vctrl|vz)$', 'highz')],
    'tx_cml': [(r'^(d|db|gp|gn|outp|outn|cs|.*gpi|.*gni)$', 'clock'), (r'^(iref|vbt|.*px|.*pxs)$', 'bias')],
    'serdes_bias': [(r'^(iref_.*|ib60|pd|vcm|.*\.pr|.*\.vref|.*\.pb)$', 'bias')],
    'bias_gen': [(r'^(pr|ib_.*|vref|pb|vcm|x|xr|tail)$', 'bias')],
    'pll_pfd': [(r'^(ref|fb|up|upb|dn|dnb)$', 'clock')],
    'pll_div': [(r'^(clk|fb)$', 'clock')],
    'pll': [(r'^(ph\d|up|upb|dn|dnb|ref|fb|.*\.n\d)$', 'clock'), (r'^(vctrl|.*\.vz|.*\.vdum)$', 'highz'),
            (r'^(iref_.*|.*\.pr|.*\.pu|.*\.pdn|.*\.isum)$', 'bias')],
    'rx_samplers': [(r'^(ph\d|d|s\d)$', 'clock')],
    'dbg_mux': [(r'^(out|mx|in\d)$', 'highz'), (r'^(en\d)$', 'signal')],
    'dbg_tg': [],
    'tile': [(r'^(ph\d|clk.*|up|dn|ref|fb|tx_.*|rx_out|s\d)$', 'clock'), (r'^(vctrl|ua\[\d\]|rx[pn]|inp|inn)$', 'highz'),
             (r'^(iref.*|vcm)$', 'bias')],
}
CLASS_COLOR = {'clock': '#d03b3b', 'highz': '#1d4f91', 'bias': '#c2185b', 'signal': '#8a8984', 'supply': '#1baf7a'}
VICTIM = ('highz', 'bias')


def net_class(block, net):
    base = net.split('.')[-1] if block not in ('pll', 'tile') else net
    if SUPPLY.match(base):
        return 'supply'
    for pat, c in CLASS.get(block, []):
        if re.match(pat, net) or re.match(pat, base):
            return c
    return 'signal'


# critical nets per block: weight (floorplan cost, scorecard) and, where the schematic assumes a wiring C, that
# value (fF) as the reference line in the capacitance chart
CRITICAL = {
    'pll_cp': {'out': 5, 'vdum': 3, 'pu': 3, 'pdn': 3, 'pr': 2, 'up': 2, 'dn': 2, 'upb': 2, 'dnb': 2},
    'pll_vco': {**{f'n{k}': 5 for k in range(5)}, 'vctrl': 4, 'isum': 3, 'vbn': 3, **{f'ph{k}': 2 for k in range(5)}},
    'rx_la': {'o1n': 5, 'o1p': 5, 'o2n': 5, 'o2p': 5, 'o3n': 4, 'o3p': 4, 'g1n': 4, 'g1p': 4, 'lfn': 2, 'lfp': 2},
    'pll_lf': {'vctrl': 5, 'vz': 4},
    'tx_cml': {'outp': 5, 'outn': 5, 'cs': 4, 'gp': 3, 'gn': 3, 'vbt': 2},
    'serdes_bias': {'pd': 3, 'ib60': 3, **{f'iref_{k}': 2 for k in ('vco', 'cp', 'la', 'tx', 'spare')}},
    'bias_gen': {'pr': 3, 'ib_chain': 3, 'vref': 3},
    'pll_pfd': {'up': 4, 'dn': 4, 'upb': 3, 'dnb': 3},
    'pll_div': {'clk': 4, 'fb': 3},
    'pll': {'vctrl': 5, 'ph0': 3, 'fb': 3, 'up': 3, 'dn': 3, 'upb': 2, 'dnb': 2},
    'rx_samplers': {f'ph{k}': 3 for k in range(5)},
    'dbg_mux': {'out': 2, 'mx': 2},
    'dbg_tg': {},
    'tile': {},
}
REF_C = {'pll_vco': {f'n{k}': 22.0 for k in range(5)}}       # xschem/gen/pll_vco.py Cw0..4 = 22 fF

# differential / equal-C net sets per block: pairs (p, n) and equal groups
DIFF = {
    'rx_la': [('o1p', 'o1n'), ('o2p', 'o2n'), ('o3p', 'o3n'), ('g1p', 'g1n'), ('lfp', 'lfn'), ('inp', 'inn')],
    'tx_cml': [('outp', 'outn'), ('gp', 'gn'), ('d', 'db')],
    'pll_cp': [('up', 'dn'), ('upb', 'dnb'), ('pu', 'pdn')],
    'pll_pfd': [('up', 'dn'), ('upb', 'dnb')],
    'pll': [('up', 'dn'), ('upb', 'dnb')],
    'tile': [('txp', 'txn'), ('rxp', 'rxn'), ('tx_d', 'tx_db')],
}
EQUAL = {'pll_vco': [[f'n{k}' for k in range(5)], [f'ph{k}' for k in range(5)]],
         'rx_samplers': [[f'ph{k}' for k in range(5)]],
         'tile': [[f'ph{k}' for k in range(1, 5)]]}


# ------------------------------------------------------------------ figures
SERIES = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948']
STATUS = {'good': '#0ca30c', 'warning': '#fab219', 'serious': '#ec835a', 'critical': '#d03b3b'}
INK, INK2, MUTED, SURFACE = '#0b0b0b', '#52514e', '#8a8984', '#fcfcfb'


def plt_setup():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        'figure.dpi': 100, 'savefig.dpi': 160, 'font.size': 9, 'axes.titlesize': 10, 'axes.labelsize': 9,
        'axes.edgecolor': MUTED, 'axes.labelcolor': INK2, 'xtick.color': INK2, 'ytick.color': INK2,
        'axes.grid': False, 'figure.facecolor': SURFACE, 'axes.facecolor': SURFACE, 'savefig.facecolor': SURFACE,
        'axes.spines.top': False, 'axes.spines.right': False, 'legend.frameon': False, 'font.family': 'DejaVu Sans',
        # spacing: every figure lays itself out (titles, tick labels, colour bars and legends never overlap)
        'figure.constrained_layout.use': True, 'figure.constrained_layout.h_pad': 0.08,
        'figure.constrained_layout.w_pad': 0.08, 'figure.constrained_layout.hspace': 0.06,
        'figure.constrained_layout.wspace': 0.05, 'axes.titlepad': 6,
    })
    return plt


def diverging_cmap():
    """Blue - neutral gray - red, for signed quantities (zero at the gray)."""
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list('bgr', ['#1d4f91', '#2a78d6', '#9cc0ee', '#f0efec', '#f4a3a2',
                                                     '#e34948', '#9c1f1f'])


def title(ax_or_fig, what, block, rev, width=95):
    """Figure title (what is plotted, block, revision) as the figure's suptitle, wrapped so it never runs into
    a colour bar or a neighbouring panel."""
    import textwrap
    fig = ax_or_fig if hasattr(ax_or_fig, 'suptitle') else ax_or_fig.figure
    t = textwrap.fill(f'{what}  [{block} @ {rev}]', width=width)
    fig.suptitle(t, fontsize=10.5, x=0.01, ha='left', color=INK)


# backing for a value label drawn over layout shapes / grid lines, so the text stays legible
LABEL_BOX = dict(boxstyle='round,pad=0.15', fc='white', ec='none', alpha=0.8)


def outline(ax, lay, devices=True, parts=True, color=MUTED, lw=0.5, alpha=0.6, z=5):
    """Block outline, parts and device diffusions drawn faintly (under / over a heatmap) so a hot spot can be
    found in the layout."""
    from matplotlib.patches import Rectangle
    bb = lay.bbox
    ax.add_patch(Rectangle((bb.left, bb.bottom), bb.width(), bb.height(), fill=False, ec=INK2, lw=0.8, zorder=z))
    if parts:
        for p in lay.parts:
            b = p['bbox']
            ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False, ec=color, lw=lw,
                                   alpha=alpha, ls='--', zorder=z))
    if devices:
        for d in lay.devices:
            b = d['diff']
            ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False, ec=color, lw=lw * 0.7,
                                   alpha=alpha, zorder=z))
        for r in lay.resistors:
            for b in r['segs']:
                ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False, ec=color, lw=lw * 0.7,
                                       alpha=alpha, zorder=z))
    if not lay.devices and lay.block != 'tile':        # no metadata: the transistor gates instead
        g = lay.gates()
        for p in g.each():
            b = p.bbox()
            ax.add_patch(Rectangle((b.left * lay.dbu, b.bottom * lay.dbu), b.width() * lay.dbu,
                                   b.height() * lay.dbu, fill=False, ec=color, lw=0.3, alpha=alpha, zorder=z))


def scalebar(ax, lay, length=None):
    w = lay.bbox.width()
    if length is None:
        length = next(v for v in (1, 2, 5, 10, 20, 50, 100, 200) if v >= w / 8)
    x0 = lay.bbox.left + 0.03 * w
    y0 = lay.bbox.bottom - 0.06 * lay.bbox.height()
    ax.plot([x0, x0 + length], [y0, y0], color=INK, lw=2.5, solid_capstyle='butt', clip_on=False, zorder=20)
    ax.text(x0 + length / 2, y0 - 0.015 * lay.bbox.height(), f'{length} µm', ha='center', va='top', fontsize=8,
            color=INK, clip_on=False)


def layout_axes(ax, lay, pad=0.04):
    bb = lay.bbox
    px, py = pad * bb.width(), max(pad * bb.height(), 0.1 * bb.height())
    ax.set_xlim(bb.left - px, bb.right + px)
    ax.set_ylim(bb.bottom - py, bb.top + px)
    ax.set_aspect('equal')
    ax.set_xlabel('x (µm)')
    ax.set_ylabel('y (µm)')


def figsize(lay, width=10.0, extra_h=1.6, min_h=3.2, max_h=9.0):
    bb = lay.bbox
    h = width * 0.86 * bb.height() / max(bb.width(), 1e-6) + extra_h
    return (width, float(np.clip(h, min_h, max_h)))


def save(fig, path, width=1400, colors=64):
    """PNG <= width px, palette-quantised (<~300 kB) for the datasheet."""
    from PIL import Image
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.savefig(path, bbox_inches='tight')
    import matplotlib.pyplot as plt
    plt.close(fig)
    im = Image.open(path).convert('RGB')
    w, h = im.size
    if w > width:
        im = im.resize((width, round(h * width / w)), Image.LANCZOS)
    # under 300 kB (the datasheet's image budget): fewer colours first, then narrower
    for c, wd in ((colors, None), (64, None), (32, None), (32, 1300), (24, 1100), (16, 900)):
        im2 = im if wd is None or im.width <= wd else im.resize((wd, round(im.height * wd / im.width)), Image.LANCZOS)
        im2.quantize(colors=c, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(path, optimize=True)
        if os.path.getsize(path) <= 300e3:
            break
    return path


def raster(region, lay, step, bbox=None):
    """Coverage fraction (0..1) of region on a grid of step um over the block (KLayout Region.rasterize):
    array [ny, nx] (row 0 at the bottom), extent (x0, x1, y0, y1) for imshow(origin='lower')."""
    bb = bbox or lay.bbox
    nx, ny = max(1, int(np.ceil(bb.width() / step))), max(1, int(np.ceil(bb.height() / step)))
    s = int(round(step / lay.dbu))
    ext = (bb.left, bb.left + nx * step, bb.bottom, bb.bottom + ny * step)
    if region.is_empty():
        return np.zeros((ny, nx)), ext
    org = db.Point(int(round(bb.left / lay.dbu)), int(round(bb.bottom / lay.dbu)))
    a = np.array(region.rasterize(org, db.Vector(s, s), db.Vector(s, s), nx, ny), dtype=float)
    return a / float(s * s), ext


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as fh:
        json.dump(obj, fh, indent=1, default=float)


def metric(name, value, unit='', lo=None, hi=None, fmt='{:.3g}', area='', note=''):
    """One scorecard row, the simkit metrics.json schema (+ area): ok from [lo, hi]."""
    if isinstance(value, (np.floating, np.integer)):
        value = value.item()
    ok = None
    if value is None:
        ok = None
    elif lo is not None or hi is not None:
        ok = bool((lo is None or value >= lo) and (hi is None or value <= hi))
    return dict(name=name, value=value, unit=unit, lo=lo, hi=hi, ok=ok, fmt=fmt, area=area, note=note)


def fmtv(v, f='{:.3g}'):
    if v is None:
        return '–'
    if isinstance(v, bool):
        return 'yes' if v else 'no'
    if isinstance(v, (int, float)):
        try:
            return f.format(v)
        except (ValueError, TypeError):
            return str(v)
    return str(v)
