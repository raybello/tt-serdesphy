"""PLL random jitter from VCO device noise.

ngspice has no device noise in transient analysis, so the dominant sources are injected explicitly: the
channel thermal noise of every ring stage's current-starving head and foot devices, 4 k T gamma gm (gamma 1),
as trnoise current sources across them, with gm from the operating point at the lock point. The free-running
VCO's period jitter is measured; a type-II PLL high-pass filters white-FM VCO noise at its loop bandwidth f_c,
giving an absolute RMS jitter of sigma_T * sqrt(f0 / (8 pi f_c)). Reference and charge-pump noise are not
included (they are small against the VCO's at this loop bandwidth; noted on the page).
"""
import json
import os
import re
import sys

import numpy as np

import simkit as sk

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pll_vco'))
import test_pll_vco as vco  # noqa: E402

TITLE = 'PLL random jitter (VCO device noise)'
SUMMARY = ('Thermal noise of the ring\'s current-starving devices, injected as transient noise sources sized from '
           'their operating-point transconductance, gives the free-running VCO\'s period jitter; the loop bandwidth '
           'from [pll_lf](pll_lf.md) turns it into the locked PLL\'s RMS jitter (datasheet: 50 ps typ, 100 ps max).')

KT = 1.380649e-23 * 300.15
NT = 5e-12                     # noise sample interval: white to 100 GHz, far above the ring's bandwidth
TSTOP = 2.2e-6
DEVS = [f'Mh{k}' for k in range(5)] + [f'Mf{k}' for k in range(5)]


def lock_vctrl():
    # extracted run: the extracted VCO's own lock point (docs/modules/pex/pll_vco), if it has been run
    pex = os.path.join(sk.DOCS, 'pex', 'pll_vco', 'metrics.json')
    p = pex if sk.PEX and os.path.exists(pex) else os.path.join(sk.DOCS, 'pll_vco', 'metrics.json')
    for m in json.load(open(p))['metrics']:
        if m['name'] == 'lock vctrl at trim 8':
            return m['value']
    return 0.92


def schematic_netlist(cell):
    """The schematic .subckt even in an extracted run: the op point names the schematic's devices (the
    extracted netlist renames them; their sizes, so their gm, are the same)."""
    pex, cache = sk.PEX, sk._netlist_cache.pop(cell, None)
    sk.PEX = None
    try:
        return sk.netlist(cell)
    finally:
        sk.PEX = pex
        sk._netlist_cache.pop(cell, None)
        if cache is not None:
            sk._netlist_cache[cell] = cache


def node(k, n):
    """Ring stage k's head (h) / foot (f) node: in the extracted VCO it sits in stage part st<k>."""
    return f'pll_vco_st{k}_0.{n}{k}' if sk.PEX and 'pll_vco' in sk.PEX else f'{n}{k}'


def op_deck(vc):
    text = vco.deck(sk.NOMINAL, 8, [vc])
    if sk.PEX and 'pll_vco' in sk.PEX:
        text = text.replace(sk.netlist('pll_vco').rstrip('\n'), schematic_netlist('pll_vco').rstrip('\n'))
    head = text.split('.control')[0]
    shows = '\n'.join(f'show m.x1.x{d.lower()}.msky130_fd_pr__{"p" if d.startswith("Mh") else "n"}fet_01v8 : gm'
                      for d in DEVS)
    return head + f""".control
op
{shows}
.endc
.end
"""


def noisy_netlist(gms):
    """pll_vco subckt with a trnoise current source across every head (VDD-h_k) and foot (f_k-VSS) device."""
    net = sk.netlist('pll_vco')
    srcs = []
    for d, gm in gms.items():
        k = d[-1]
        a, b = ('VDD', node(k, 'h')) if d.startswith('Mh') else (node(k, 'f'), 'VSS')
        na = np.sqrt(4 * KT * gm / (2 * NT))      # RMS of white noise sampled every NT
        srcs.append(f'In_{d} {a} {b} dc 0 trnoise({na:.4e} {NT:g} 0 0)')
    return re.sub(r'^\.ends', '\n'.join(srcs) + '\n.ends', net, count=1, flags=re.M)


def tran_deck(vc, gms, noise):
    p, temp, vdd = sk.NOMINAL
    net = noisy_netlist(gms) if noise else sk.netlist('pll_vco')
    return f"""* pll_vco {'with' if noise else 'without'} device noise
{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{net}
.temp {temp}
VD VDD 0 {vdd}
Iref VDD iref 10u
Vc vctrl 0 {vc}
Ven en 0 {vdd}
Vt0 trim0 0 0
Vt1 trim1 0 0
Vt2 trim2 0 0
Vt3 trim3 0 {vdd}
{sk.inst('X1', 'pll_vco', VSS='0')}
{chr(10).join(f'Cl{i} ph{i} 0 5f' for i in range(5))}
.ic v(x1.n0)=0 v(x1.n1)=1.8 v(x1.n2)=0
.options method=gear
.save v(ph0)
.control
tran {NT:g} {TSTOP:g} uic
wrdata w.txt v(ph0)
.endc
.end
"""


def periods(wd):
    a = sk.wrdata(os.path.join(wd, 'w.txt'))
    up = sk.crossings(a[:, 0], a[:, 1], 0.9)
    up = up[up > 0.2e-6]
    return np.diff(up)


def crossover_mhz():
    p = os.path.join(sk.DOCS, 'pll_lf', 'metrics.json')
    if os.path.exists(p):
        for m in json.load(open(p))['metrics']:
            if m['name'] == 'crossover, code 2 (default)':
                return m['value']
    return 1.7


def run(r):
    plt = sk.style()
    vc = lock_vctrl()
    (_, wd, log), = sk.run_decks('pll_jitter/op', [sk.Deck('op', op_deck(vc))])
    gvals = [float(x) for x in re.findall(r'^\s*gm\s+(\S+)', log, re.M)]
    if len(gvals) != len(DEVS):
        raise RuntimeError(f'expected {len(DEVS)} gm values, got {gvals}')
    gms = dict(zip(DEVS, gvals))
    runs = sk.run_decks('pll_jitter/tran', [sk.Deck('quiet', tran_deck(vc, gms, False), False),
                                            sk.Deck('noisy', tran_deck(vc, gms, True), True)], workers=2)
    per = {d.tag: periods(wd) for d, wd, _ in runs}
    q, n = per[False], per[True]
    f0 = 1 / np.mean(n)
    sig_t = np.std(n)
    sig_q = np.std(q)
    c2c = np.std(np.diff(n)) / np.sqrt(2)
    fc = crossover_mhz() * 1e6
    sig_pll = sig_t * np.sqrt(f0 / (8 * np.pi * fc))
    fcs = np.logspace(5, 7.5, 60)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.4))
    a1.hist((n - np.mean(n)) * 1e12, bins=40, alpha=0.75, label=f'with noise: σ = {sig_t * 1e12:.2f} ps')
    a1.hist((q - np.mean(q)) * 1e12, bins=40, alpha=0.75, label=f'noise off: σ = {sig_q * 1e12:.3f} ps')
    a1.set(xlabel='period − mean (ps)', ylabel='periods', title=f'Free-running VCO period jitter ({f0 / 1e6:.1f} MHz, tt)')
    a1.legend(fontsize=7)
    a2.loglog(fcs / 1e6, sig_t * np.sqrt(f0 / (8 * np.pi * fcs)) * 1e12)
    a2.plot(fc / 1e6, sig_pll * 1e12, 'r*', ms=12)
    sk.annotate(a2, fc / 1e6, sig_pll * 1e12, f'loop bandwidth {fc / 1e6:.2f} MHz:\n{sig_pll * 1e12:.1f} ps RMS', dx=20, dy=30)
    a2.axhline(50, color='tab:green', ls='--', lw=1, label='datasheet 50 ps typ')
    a2.axhline(100, color='tab:red', ls='--', lw=1, label='datasheet 100 ps max')
    a2.set(xlabel='PLL loop bandwidth (MHz)', ylabel='absolute RMS jitter (ps)', title='Locked PLL jitter from VCO noise')
    a2.legend(fontsize=7)
    r.figure(fig, 'jitter', 'Left: VCO period spread with the devices\' thermal noise injected, against the noise-free '
             'run (numerical floor). Right: the locked PLL\'s absolute jitter vs. loop bandwidth for white-FM VCO noise; '
             'the star is the designed bandwidth.', headline=True)
    r.metric('VCO period jitter (RMS)', sig_t * 1e12, 'ps', cond=f'free-running, {len(n)} periods', fmt='{:.2f}')
    r.metric('VCO cycle-to-cycle jitter (RMS)', c2c * 1e12, 'ps', cond='free-running', fmt='{:.2f}')
    r.metric('simulation floor (noise off)', sig_q * 1e12, 'ps', cond='free-running', fmt='{:.3f}')
    r.metric('PLL absolute jitter (RMS), VCO noise', sig_pll * 1e12, 'ps', None, 50,
             f'loop bandwidth {fc / 1e6:.2f} MHz', fmt='{:.1f}')
    r.text('### Notes\n- Noise sources: channel thermal noise (γ = 1) of the ten current-starving devices, which set '
           'each stage\'s delay; the inverter devices switch fully and add little. Flicker noise is not included '
           '(it is suppressed inside the loop bandwidth).\n- Reference, charge-pump and loop-filter resistor noise are '
           'not included.')
