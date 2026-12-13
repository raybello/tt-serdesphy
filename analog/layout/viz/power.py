"""Supply integrity from the block's own extraction: an .op of the extracted netlist (rail R networks included) at
a representative bias point, every VDD / VSS R-network node's voltage placed at its coordinates (magic .res.ext).

  IR drop   VDD: 1.8 V - V(node); VSS: V(node) - 0; mV, interpolated on a grid over the block; worst point marked
  EM        each rail resistor's current (dV / R) over its metal width at the midpoint (narrowest layer under it)
            against sky130_facts.EM_MA_PER_UM (DC average, Tj 90 C): J / J_max, red over 1, orange over 0.7
  cuts      via arrays on the supply nets: cuts per array vs lay.cuts_needed for the current through them is not
            observable per array from the extraction, so the report counts arrays of 1 cut on supply metal

BIAS: per block, the port voltages (V) and currents (A, into the port) of the operating point; blocks without
an entry (digital macros, the loop filter) draw no DC current and are skipped.
"""
import os
import re
import time
import subprocess

import numpy as np

import klayout.db as db

import common as C
import extract as X

PDK = os.path.join(os.environ.get('PDK_ROOT', '/foss/pdks'), 'sky130A')
IR_MAX = 20.0
BIAS = {
    # charge pump at code 2 (isel0 = isel1 = 1) with up and dn both on, out held at mid-rail
    'pll_cp': dict(V={'isel0': 1.8, 'isel1': 1.8, 'isel2': 0, 'up': 1.8, 'upb': 0, 'dn': 1.8, 'dnb': 0, 'out': 0.9},
                   I={'iref': 10e-6}),
    # the ring at its DC point (every stage mid-rail: the crowbar current, above the running average)
    'pll_vco': dict(V={'en': 1.8, 'trim3': 1.8, 'trim0': 0, 'trim1': 0, 'trim2': 0, 'vctrl': 0.9}, I={'iref': 10e-6}),
    'rx_la': dict(V={'en': 1.8}, I={'iref': 10e-6}),
    # TX_SWING 3 (sw0 = sw1 = 1): the 8 mA case; outputs into the on-chip loads only
    'tx_cml': dict(V={'en': 1.8, 'sw0': 1.8, 'sw1': 1.8, 'd': 1.8, 'db': 0}, I={'iref': 10e-6}),
    # outputs into 0.7 V (the blocks' diode inputs)
    'serdes_bias': dict(V={'en': 1.8, **{f'iref_{k}': 0.7 for k in ('vco', 'cp', 'la', 'tx', 'spare')}}, I={}),
    'bias_gen': dict(V={'en': 1.8, 'ib_chain': 0.7, 'ib_det': 0.7, 'ib_comp': 0.7}, I={}),
}


def op(block, pex, ports):
    """Node voltages of the extracted netlist at BIAS[block] (tt, 27 C): {node: V}."""
    b = BIAS[block]
    body = []
    inside = False
    for ln in open(pex):
        if ln.lower().startswith('.subckt'):
            inside = True
            continue
        if ln.lower().startswith('.ends'):
            break
        if inside:
            body.append(ln.rstrip())
    src = ['VVDD VDD 0 1.8', 'VVSS VSS 0 0']
    for p in ports:
        if p in ('VDD', 'VSS'):
            continue
        if p in b['V']:
            src.append(f'V_{p} {p} 0 {b["V"][p]}')
        elif p in b['I']:
            src.append(f'I_{p} 0 {p} {b["I"][p]}')          # current into the port
        else:
            src.append(f'R_{p} {p} 0 1e9')
    deck = '\n'.join([f'* {block} supply .op (layout/viz/power.py)', f'.lib {PDK}/libs.tech/combined/sky130.lib.spice tt',
                      '.temp 27', '.option gmin=1e-12'] + body + src +
                     ['.control', 'set noaskquit', 'op', 'print all > op.txt', 'print i(vvdd) > ib.txt', 'quit',
                      '.endc', '.end'])
    d = os.path.join(os.path.dirname(pex), 'op')
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, 'deck.spice'), 'w').write(deck)
    t0 = time.time()                # (no deleting: a stale op.txt / ib.txt from an older run is ignored by its mtime)
    # one deck: let ngspice evaluate the devices on 8 threads (OpenMP); the repo's .spiceinit otherwise
    init = open(os.path.join(C.ROOT, '.spiceinit')).read()
    open(os.path.join(d, '.spiceinit'), 'w').write(re.sub(r'set num_threads=\d+', 'set num_threads=8', init))
    subprocess.run(['ngspice', '-b', 'deck.spice'], cwd=d, capture_output=True, timeout=1800)
    v, ib = {}, {}
    for f, out in (('op.txt', v), ('ib.txt', ib)):
        p = os.path.join(d, f)
        if not os.path.exists(p) or os.path.getmtime(p) < t0 - 1:
            continue
        for ln in open(p):
            m = re.match(r'\s*(\S+)\s*=\s*([-+0-9.eE]+)', ln)
            if m:
                out[m.group(1).lower()] = float(m.group(2))
    return v, ib


EMNETS = {'tx_cml': ['cs', 'outp', 'outn', 'tl0', 'tlb', 'tl1']}       # high-current signal nets (besides the rails)


def rails(pex, extra=()):
    """Resistors [(a, b, R)] of the VDD / VSS (and extra) R networks from the extracted netlist."""
    out = []
    keep = {'VDD', 'VSS', *extra}
    for ln in open(pex):
        t = ln.split()
        if len(t) >= 4 and t[0][0] in 'Rr' and t[1].split('.')[0] in keep and t[1].split('.')[0] == t[2].split('.')[0]:
            try:
                out.append((t[1], t[2], float(t[3])))
            except ValueError:
                pass
    return out


def width_at(lay, net_shapes, x, y, horiz, length=None, r=None):
    """Metal width (um) across the segment direction at (x, y) and the layer: of the net's layers covering the
    point, the one magic's resistor belongs to, i.e. whose sheet R x length / R matches its width there (a met1
    strip under a wide met2 / met3 band is not the band's resistor); without length / R the narrowest."""
    cands = []
    I = lambda v: int(round(v / lay.dbu))          # noqa: E731
    pt = db.Region(db.Box(I(x) - 5, I(y) - 5, I(x) + 5, I(y) + 5))
    for L in ('m1', 'm2', 'm3', 'm4', 'm5'):
        reg = net_shapes.get(L)
        if reg is None:
            continue
        poly = reg.interacting(pt)
        if poly.is_empty():
            continue
        # the cross-section: a long thin probe across the segment through the point, clipped to the polygon
        probe = db.Box(I(x) - 5, I(y) - 20000, I(x) + 5, I(y) + 20000) if horiz else \
            db.Box(I(x) - 20000, I(y) - 5, I(x) + 20000, I(y) + 5)
        cut = (poly & db.Region(probe)).merged()
        for p in cut.each():
            bb = p.bbox()
            if bb.contains(db.Point(I(x), I(y))):
                cands.append(((bb.height() if horiz else bb.width()) * lay.dbu, L))
    if not cands:
        return None
    if length is None or r is None:
        return min(cands)
    if length <= 0.05:
        return None                                        # a via / contact (stacked nodes): not a wire
    fit = [(abs(np.log(C.F.SHEET_R[c[1]] * length / r / c[0])), c) for c in cands]
    err, best = min(fit)
    # a diffusion / contact / poly resistance (tens of ohms over a fraction of a um) fits no metal: not rated
    return best if err < np.log(3.0) else None


def analyse(block, lay, rev, outdir, nets=None):
    mets, figs, data = [], [], {}
    if block not in BIAS:
        return mets, figs, data
    ex = X.extract(block, lay.path)
    ports = next(ln.split()[2:] for ln in open(ex['spice']) if ln.lower().startswith('.subckt'))
    v, ib = op(block, ex['spice'], ports)
    if not v:
        print(f'power: {block}: .op failed ({ex["dir"]}/op)')
        return mets, figs, data
    xy = X.rnodes(ex['resext'])
    idd = -next(iter(ib.values()), 0.0) * 1e3
    data['idd_ma'] = idd
    pts = {'VDD': [], 'VSS': []}
    for n, (x, y) in xy.items():
        k = n.lower()
        if k in v and n.split('.')[0] in pts:
            drop = (1.8 - v[k]) if n.startswith('VDD') else v[k]
            pts[n.split('.')[0]].append((x, y, 1e3 * drop))
    rr = rails(ex['spice'], EMNETS.get(block, ()))
    em = []
    if nets is not None:
        for a, b, r in rr:
            ka, kb = a.lower(), b.lower()
            if ka not in v or kb not in v or a not in xy or b not in xy or r <= 0:
                continue
            i = abs(v[ka] - v[kb]) / r * 1e3          # mA
            if i < 0.02:
                continue
            (xa, ya), (xb, yb) = xy[a], xy[b]
            horiz = abs(xb - xa) >= abs(yb - ya)
            w = width_at(lay, nets.get(a.split('.')[0], {}), (xa + xb) / 2, (ya + yb) / 2, horiz,
                         length=float(np.hypot(xb - xa, yb - ya)), r=r)
            if w is None:
                continue
            lim = C.F.EM_MA_PER_UM[w[1]] * w[0]
            em.append(dict(net=a.split('.')[0], x0=xa, y0=ya, x1=xb, y1=yb, i=i, w=w[0], layer=w[1], frac=i / lim))
    data['em'] = em
    plt = C.plt_setup()
    fig, axs = plt.subplots(1, 2, figsize=(11, C.figsize(lay, width=5.5, extra_h=1.4)[1]))
    vmax = IR_MAX                     # fixed scale (mV): before / after comparable
    worst = {}
    im = None
    for ax, net in zip(axs, ('VDD', 'VSS')):
        P = np.array(pts[net])
        if len(P) < 4:
            ax.axis('off')
            continue
        # the extracted rail nodes themselves (no interpolation over empty area)
        o = np.argsort(P[:, 2])
        im = ax.scatter(P[o, 0], P[o, 1], c=P[o, 2], cmap='magma', vmin=0, vmax=vmax, s=7, marker='s', lw=0, zorder=3)
        k = int(np.argmax(P[:, 2]))
        worst[net] = (float(P[k, 2]), float(P[k, 0]), float(P[k, 1]))
        ax.plot(P[k, 0], P[k, 1], 'o', mfc='none', mec=C.STATUS['critical'], ms=11, mew=1.6, zorder=6)
        ax.annotate(f'{P[k, 2]:.2f} mV', (P[k, 0], P[k, 1]), xytext=(9, 9), textcoords='offset points', fontsize=8,
                    color=C.INK, zorder=7, bbox=C.LABEL_BOX)
        C.outline(ax, lay)
        C.layout_axes(ax, lay)
        ax.set_title(f'{net}: worst {P[k, 2]:.2f} mV', loc='left', fontsize=9)
    if im is not None:
        cb = fig.colorbar(im, ax=list(axs), shrink=0.8, pad=0.01, extend='max')
        cb.set_label('IR drop from the pin (mV)')
    C.title(fig, f'Supply IR drop at the operating point (extracted rail R, {idd:.2f} mA from VDD)', block, rev)
    figs.append(('pwr_ir', C.save(fig, f'{outdir}/pwr_ir.png'),
                 'IR drop along the VDD and VSS wiring from an operating-point simulation of the extracted netlist '
                 '(rail resistance included), at the extracted R-network nodes. Dark is close to the pin; the circle '
                 'marks the worst device connection. A few mV is fine for bias and logic; current mirrors want their '
                 'reference and outputs at the same drop.'))
    for net, (w, x, y) in worst.items():
        mets.append(C.metric(f'worst IR drop {net}', w, 'mV', hi=10.0, area='Power', fmt='{:.2f}',
                             note=f'at ({x:.0f}, {y:.0f}) µm'))
    if em:
        fig, ax = plt.subplots(figsize=C.figsize(lay))
        from matplotlib.collections import LineCollection
        from matplotlib.colors import LinearSegmentedColormap
        segs = [[(e['x0'], e['y0']), (e['x1'], e['y1'])] for e in em]
        fr = np.array([e['frac'] for e in em])
        cm = LinearSegmentedColormap.from_list('em', ['#9cc0ee', '#2a78d6', '#fab219', '#ec835a', '#d03b3b'])
        lc = LineCollection(segs, array=np.clip(fr, 0, 1.2), cmap=cm, linewidths=1.0 + 3 * np.clip(fr, 0, 1),
                            zorder=5)
        lc.set_clim(0, 1.2)
        C.outline(ax, lay, alpha=0.4)
        ax.add_collection(lc)
        hot = [e for e in em if e['frac'] > 0.7]
        for e in hot:
            ax.plot([(e['x0'] + e['x1']) / 2], [(e['y0'] + e['y1']) / 2], 'o', mfc='none',
                    mec=C.STATUS['critical'] if e['frac'] > 1 else C.STATUS['serious'], ms=9, mew=1.4, zorder=7)
        C.layout_axes(ax, lay)
        C.scalebar(ax, lay)
        cb = fig.colorbar(lc, ax=ax, shrink=0.8, pad=0.01, extend='max')
        cb.set_label('J / J_max (DC, Tj 90 °C)')
        cb.ax.axhline(0.7, color=C.STATUS['serious'], lw=1.5)
        cb.ax.axhline(1.0, color=C.STATUS['critical'], lw=1.5)
        w = max(em, key=lambda e: e['frac'])
        C.title(fig, f'Current density per extracted supply / high-current wire segment: worst {w["frac"]:.2f} of the EM limit '
                     f'({w["i"]:.2f} mA in {w["w"]:.2f} µm of {w["layer"]})', block, rev)
        figs.append(('pwr_em', C.save(fig, f'{outdir}/pwr_em.png'),
                     'Current density of every supply-wire segment as a fraction of the PDK electromigration limit '
                     '(DC average, 90 °C), from the same operating point; width from the narrowest metal under the '
                     'segment. Orange circles are over 0.7, red over 1.0; good is all blue.'))
        mets.append(C.metric('worst J / J_max', w['frac'], '', hi=0.7, area='Power', fmt='{:.2f}',
                             note=f"{w['net']}: {w['i']:.2f} mA, {w['layer']} {w['w']:.2f} µm"))
    mets.append(C.metric('supply current at the analysis point', idd, 'mA', area='Power', fmt='{:.3f}'))
    return mets, figs, data
