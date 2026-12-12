"""Tile connectivity (the nets of xschem/serdesphy_tile.sch) for layout/gen/tile.py, in routing order.

A terminal is a list of tags: 'inst.pin' for a block or macro pin, the bare name for a tile pin (ua[k]) or a
supply (VDPWR / VGND: the straps, bars and everything already routed on them). Instances as
layout/floorplan/floorplan.json: macro (serdesphy_digital), xtx (tx_cml), xla (rx_la), xbias (serdes_bias),
xpll (pll), xsmp (rx_samplers), xdbg (dbg_mux), xvext (dbg_tg: VCTRL_EXT switch).
"""

# block pins the router sees (the rest of each block's metal is an obstacle)
PINS = {
    'xtx': ['iref', 'd', 'db', 'en', 'sw0', 'sw1', 'outp', 'outn', 'VDD', 'VSS'],
    'xla': ['iref', 'en', 'inp', 'inn', 'out', 'VDD', 'VSS'],
    'xbias': ['en', 'vcm', 'iref_vco', 'iref_cp', 'iref_la', 'iref_tx', 'VDD', 'VSS'],
    'xpll': ['iref_vco', 'iref_cp', 'ref', 'rst_n', 'en', 'isel0', 'isel1', 'isel2', 'trim0', 'trim1', 'trim2',
             'trim3', 'vctrl', 'ph0', 'ph1', 'ph2', 'ph3', 'ph4', 'VDD', 'VSS'],
    'xsmp': ['d', 'ph0', 'ph1', 'ph2', 'ph3', 'ph4'] + [f's{k}' for k in range(10)] + ['VDD', 'VSS'],
    'xdbg': ['in1', 'in3', 'en1', 'en2', 'en3', 'en4', 'en5', 'out', 'VDD', 'VSS'],
    'xvext': ['a', 'en', 'b', 'VDD', 'VSS'],
}
PINS = {i: {p: p for p in v} for i, v in PINS.items()}
MACRO_NET = {}                 # macro pins keep their names (tags 'macro.<pin>')

# macro outputs that end on transistor gates in the analog blocks (antenna: the route lands on the gate's pin
# from met4, so the long met3 / met2 runs stay on the driver's side; tile.py adds the waypoint)
GATE_NETS = (['pll_ref', 'pll_rst_n', 'pll_en'] + [f'isel{k}' for k in range(3)] + [f'trim{k}' for k in range(4)] +
             ['rx_en', 'bias_en', 'tx_d', 'tx_db', 'tx_en', 'tx_sw0', 'tx_sw1', 'rx_d'] +
             [f'dbg_en{k}' for k in range(1, 6)] + ['vext_en'])
# multi-terminal nets whose named terminal ends on gates (the rest of the net is driven from elsewhere): land
# that terminal from met4 too. ph0's branch to the sampler macro (its flops' clock gates right by the pin) was
# a met3 island at the met3 etch: antenna ratio 417 > 400 after rx_samplers moved its flops to the pins
GATE_TERM = {'ph0': 'xsmp.ph0'}

# supply width per block (um): tx_cml carries the 8 mA CML tail, the rest < 1 mA
PWR_W = {'xtx': 3.0, 'xpll': 1.2, 'xla': 1.2, 'xbias': 1.2, 'xsmp': 0.8, 'xdbg': 0.6, 'xvext': 0.6}


def N(name, *terms, **kw):
    terms = [t if isinstance(t, list) else [t] for t in terms]
    own = set(kw.pop('own', [])) | {t for tt in terms for t in tt}
    return dict(name=name, terms=terms, own=sorted(own), label=kw.pop('label', name), **kw)


def edges():
    """[(net, [terminal tags])]: the logical connectivity (LVS source and routing)."""
    e = [
        ('txp', ['ua[0]', 'xtx.outp']), ('txn', ['ua[1]', 'xtx.outn']),
        ('rxp', ['ua[2]', 'xla.inp']), ('rxn', ['ua[3]', 'xla.inn']),
        ('dbg_ana', ['ua[4]', 'xdbg.out']), ('vctrl_ext', ['ua[5]', 'xvext.b']),
        ('ph0', ['xpll.ph0', 'xsmp.ph0', 'macro.clk_240m', 'macro.clk_240m_rx']),
    ]
    e += [(f'ph{k}', [f'xpll.ph{k}', f'xsmp.ph{k}']) for k in range(1, 5)]
    e += [('vctrl', ['xpll.vctrl', 'xdbg.in1', 'xvext.a']),
          ('pll_ref', ['macro.pll_ref', 'xpll.ref']), ('pll_rst_n', ['macro.pll_rst_n', 'xpll.rst_n']),
          ('pll_en', ['macro.pll_en', 'xpll.en'])]
    e += [(f'isel{k}', [f'macro.cp_isel[{k}]', f'xpll.isel{k}']) for k in (1, 0, 2)]    # isel1's pin is the middle one
    e += [(f'trim{k}', [f'macro.vco_trim[{k}]', f'xpll.trim{k}']) for k in range(4)]
    e += [('iref_vco', ['xbias.iref_vco', 'xpll.iref_vco']), ('iref_cp', ['xbias.iref_cp', 'xpll.iref_cp']),
          ('iref_la', ['xbias.iref_la', 'xla.iref']), ('iref_tx', ['xbias.iref_tx', 'xtx.iref']),
          ('vcm', ['xbias.vcm', 'xdbg.in3'])]
    e += [(f's{k}', [f'xsmp.s{k}', f'macro.snap[{k}]']) for k in range(10)]
    e += [('rx_d', ['macro.rx_d', 'xsmp.d']), ('la_out', ['xla.out', 'macro.la_out']),
          ('rx_en', ['macro.rx_en', 'xla.en']), ('bias_en', ['macro.bias_en', 'xbias.en']),
          ('tx_d', ['macro.tx_d', 'xtx.d']), ('tx_db', ['macro.tx_db', 'xtx.db']), ('tx_en', ['macro.tx_en', 'xtx.en']),
          ('tx_sw0', ['macro.tx_swing[0]', 'xtx.sw0']), ('tx_sw1', ['macro.tx_swing[1]', 'xtx.sw1'])]
    e += [(f'dbg_en{k + 1}', [f'macro.dbg_en[{k}]', f'xdbg.en{k + 1}']) for k in range(5)]
    e += [('vext_en', ['macro.vext_en', 'xvext.en'])]
    # ties (silicon has no RX signal detect and no vctrl window comparator)
    e += [('VDPWR', ['macro.rx_sd']), ('VGND', ['macro.vctrl_hi']), ('VGND', ['macro.vctrl_lo'])]
    for i, w in PWR_W.items():
        e += [('VDPWR', [f'{i}.VDD']), ('VGND', [f'{i}.VSS'])]
    return e


def nets():
    """Router jobs, in order: the pad wires first (they own the strip under the macro), then supplies, then
    the rest. A supply job joins one terminal to whatever is already on that supply."""
    out = []
    wide = {'txp': 3.0, 'txn': 3.0, 'rxp': 1.0, 'rxn': 1.0}
    follow = {'txn': ('txp', 3.6), 'rxn': ('rxp', 1.6), 'tx_db': ('tx_d', 0.9)}
    clk_avoid = ['vctrl', 'iref_vco', 'iref_cp', 'iref_la', 'iref_tx']
    for net, terms in edges():
        if net in ('VDPWR', 'VGND'):
            continue
        kw = dict(w=wide.get(net, 0.3), margin=12)
        if net in wide:
            kw.update(layers=['m3', 'm4'], margin=20, wide=wide[net] > 1.0)
        if net in follow:
            kw['follow'] = [follow[net]]
        if net.startswith('ph'):
            kw['avoid'] = [(clk_avoid, 2.0, 3.0)]
        out.append((0 if net in wide or net in ('dbg_ana', 'vctrl_ext') else 2, N(net, *terms, **kw)))
    for net, terms in edges():
        if net not in ('VDPWR', 'VGND'):
            continue
        (t,) = terms
        inst = t.split('.')[0]
        w = PWR_W.get(inst, 0.4)
        out.append((1, N(net, [t], [net], w=w, layers=['m3', 'm4'] if w >= 1.0 else ['m1', 'm2', 'm3', 'm4'],
                         margin=30, wide=w > 1.0)))
    return [n for _, n in sorted(out, key=lambda x: x[0])]
