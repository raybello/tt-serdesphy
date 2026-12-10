"""Which parasitic actually costs performance: the block's headline metric re-simulated on its extracted netlist
with every capacitor touching one net removed (x0) or doubled (x2), one net at a time, as a tornado chart.
Generalises analog/build/cp_sens.py / la_bisect.py. tt corner, the module tests' own decks (simkit, PEX swap).

  pll_cp   static phase offset from simultaneous 300 ps up + dn pulses (test_pll_cp.pulse_deck), out at 0.9 V
  rx_la    upper -3 dB frequency of the small-signal gain (test_rx_la.ac_deck)
  pll_vco  frequency at trim 8, vctrl 0.9 V (test_pll_vco.deck)
"""
import importlib.util
import os
import re
import sys

import numpy as np

import common as C

SIM = os.path.join(C.ANA, 'sim')


def _sk():
    sys.path.insert(0, SIM)
    import simkit as sk
    return sk


def _test(module):
    sk = _sk()
    path = os.path.join(SIM, module, f'test_{module}.py')
    spec = importlib.util.spec_from_file_location(f'viz_test_{module}', path)
    t = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.dirname(path))
    spec.loader.exec_module(t)
    return sk, t


def scale_caps(deck, block, net, k):
    """Caps inside .subckt block touching net (base name; 'a+b' = both, the two halves of a differential pair
    together so the circuit stays balanced) scaled by k (0: removed)."""
    grp = set(net.split('+'))
    m = re.search(rf'^\.subckt\s+{block}\s.*?^\.ends', deck, re.S | re.M | re.I)
    body = m.group(0)
    out = []
    for ln in body.splitlines():
        t = ln.split()
        if t and t[0][0] in 'Cc' and len(t) >= 4 and grp & {re.sub(r'\.(t|n)\d+$', '', t[1]),
                                                            re.sub(r'\.(t|n)\d+$', '', t[2])}:
            if k == 0:
                continue
            mm = re.match(r'([0-9.eE+-]+)([a-zA-Z]*)', t[3])
            t[3] = f'{float(mm.group(1)) * k:g}{mm.group(2)}'
            ln = ' '.join(t)
        out.append(ln)
    return deck[:m.start()] + '\n'.join(out) + deck[m.end():]


def measure(block):
    """(metric name, unit, deck builder, reader(wd, log) -> value)."""
    if block == 'pll_cp':
        sk, t = _test('pll_cp')
        return ('static phase offset', 'ps', lambda: t.pulse_deck(sk.NOMINAL, 2, [0.9]),
                lambda wd, log: -sk.results(log)[0]['q'] / 40e-6 * 1e12)
    if block == 'rx_la':
        sk, t = _test('rx_la')

        def fh(wd, log):
            a = sk.wrdata(os.path.join(wd, 'ac.txt'))
            f, g = a[:, 0], a[:, 1]
            g0 = np.interp(20e6, f, g)
            k = np.nonzero((f > 20e6) & (g < g0 - 3))[0]
            if not len(k):
                return float('nan')
            k = k[0]                              # interpolate the crossing (the sweep has ~20 points / decade)
            return float(10 ** np.interp(g0 - 3, [g[k], g[k - 1]], [np.log10(f[k]), np.log10(f[k - 1])]) / 1e6)
        return ('upper −3 dB frequency', 'MHz', lambda: t.ac_deck(sk.NOMINAL).replace('\n+', ' '), fh)
    if block == 'pll_vco':
        sk, t = _test('pll_vco')
        return ('frequency at trim 8, vctrl 0.9 V', 'MHz', lambda: t.deck(sk.NOMINAL, 8, [0.9]),
                lambda wd, log: t.freq(sk.results(log)[0]) / 1e6)
    return None


def run(block, nets, workers=8):
    m = measure(block)
    if m is None:
        return None
    sk = _sk()
    sk.PEX = {block}
    sk.PEX_USED.clear()
    sk._netlist_cache.clear()
    # 8 decks in parallel (Colima has 10 CPUs); rx_la / tx_cml keep regress.py's memory cap (~3.5 GB per
    # extracted transient deck in a 12 GiB VM) for their transient decks: the AC / .op decks here are small
    sk.WORKERS = int(os.environ.get('PEX_WORKERS', workers))
    name, unit, build, read = m
    base = build()
    decks = [sk.Deck('base', base, ('base', 1))]
    for n in nets:
        for k in (0, 2):
            decks.append(sk.Deck(f'{re.sub(r"[^A-Za-z0-9]", "_", n)}_x{k}', scale_caps(base, block, n, k), (n, k)))
    res = {}
    for d, wd, log in sk.run_decks(f'viz_sens/{block}', decks):
        try:
            res[d.tag] = read(wd, log)
        except Exception:
            res[d.tag] = float('nan')
    sk.PEX = None
    return dict(metric=name, unit=unit, base=res.get(('base', 1)),
                nets={n: (res.get((n, 0)), res.get((n, 2))) for n in nets})


def pairs_first(block, nets):
    """A differential pair's two nets as one entry 'p+n' (scaled together: one side alone unbalances the circuit
    and its effect is not the layout's)."""
    out, seen = [], set()
    for n in nets:
        if n in seen:
            continue
        pr = next(((p, q) for p, q in C.DIFF.get(block, []) if n in (p, q)), None)
        if pr:
            out.append(f'{pr[0]}+{pr[1]}')
            seen |= set(pr)
        else:
            out.append(n)
            seen.add(n)
    return out


def fig(block, r, rev):
    plt = C.plt_setup()
    b = r['base']
    rows = sorted(r['nets'].items(), key=lambda kv: -max(abs((kv[1][0] or b) - b), abs((kv[1][1] or b) - b)))
    fig, ax = plt.subplots(figsize=(9.5, 0.38 * len(rows) + 1.8))
    y = np.arange(len(rows))[::-1]
    for k, (n, (v0, v2)) in enumerate(rows):
        for v, col, lab in ((v0, C.SERIES[0], 'net C removed (×0)'), (v2, C.SERIES[1], 'net C doubled (×2)')):
            if v is None or not np.isfinite(v):
                continue
            ax.barh(y[k], v - b, left=b, color=col, height=0.6, label=lab if k == 0 else None)
    ax.axvline(b, color=C.INK, lw=1)
    ax.set_yticks(y)
    ax.set_yticklabels([n for n, _ in rows])
    for lab in ax.get_yticklabels():
        cls = C.net_class(block, lab.get_text())
        lab.set_color(C.CLASS_COLOR[cls] if cls != 'signal' else C.INK)
    ax.set_xlabel(f"{r['metric']} ({r['unit']}); line: extracted layout as drawn, {b:.4g} {r['unit']}")
    fig.legend(loc='outside lower center', ncol=2, fontsize=8)
    C.title(fig, f"Layout sensitivity: {r['metric']} with one net's extracted C removed or doubled (tt)", block, rev)
    return fig


def analyse(block, lay, rev, outdir, cp=None):
    mets, figs, data = [], [], {}
    if measure(block) is None or cp is None:
        return mets, figs, data
    crit = C.CRITICAL.get(block, {})
    cand = [n for n in cp if n != 'unnamed' and not C.SUPPLY.match(n)]
    cand.sort(key=lambda n: (-(n in crit), -cp[n]['total']))
    nets = pairs_first(block, cand[:10])
    r = run(block, nets)
    if not r or r['base'] is None:
        return mets, figs, data
    data['sens'] = r
    figs.append(('sens_tornado', C.save(fig(block, r, rev), f'{outdir}/sens_tornado.png'),
                 f"How much the headline metric ({r['metric']}) moves when one net's extracted capacitance is "
                 'removed (blue) or doubled (orange), simulated on the extracted netlist at tt. The longest bars are '
                 'the nets where layout effort pays off.'))
    b = r['base']
    top = max(r['nets'].items(), key=lambda kv: max(abs((kv[1][0] or b) - b), abs((kv[1][1] or b) - b)))
    mets.append(C.metric(f"{r['metric']} (extracted, tt)", b, r['unit'], area='Result', fmt='{:.4g}'))
    mets.append(C.metric('most sensitive net', top[0], '', area='Result',
                         note=f"×0: {top[1][0]:.4g}, ×2: {top[1][1]:.4g} {r['unit']}"))
    return mets, figs, data
