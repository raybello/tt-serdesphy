"""PLL loop filter (pll_lf) and loop design: C(V) of the MOS cap, impedance over corners, and the
linear loop (Bode, crossover, phase margin, closed-loop bandwidth) for every CP_CURRENT setting,
using Kvco from the pll_vco results and the pump currents from the pll_cp results."""
import json
import os

import numpy as np

import simkit as sk

TITLE = 'PLL loop filter and loop dynamics (pll_lf)'
SUMMARY = ('Passive third-order loop filter: series R (xhigh poly) + C1 (thin-oxide MOS capacitor) to ground, '
           'with C2 (MIM) directly on vctrl. Sized for a ~2 MHz loop bandwidth and ~60° phase margin at the default '
           '40 µA pump current. The loop analysis uses the *measured* filter impedance, the VCO gain from '
           '[pll_vco](pll_vco.md) and the pump currents from [pll_cp](pll_cp.md). Schematic: '
           '[`analog/xschem/pll_lf.sch`](../../analog/xschem/pll_lf.sch).')

FREF, N = 24e6, 10
F = np.logspace(3, 9, 241)


def zdeck(corner, vb):
    p, temp, vdd = corner
    return f"""* pll_lf impedance
{sk.MODELS.format(corner=p)}
{sk.netlist('pll_lf')}
.temp {temp}
Vt vctrl 0 dc {vb} ac 1
{sk.inst('X1', 'pll_lf', VSS='0')}
.control
ac dec 40 1k 1g
let z = -1 / i(Vt)
wrdata z.txt real(z) imag(z)
.endc
.end
"""


def load_z(wd):
    a = sk.wrdata(os.path.join(wd, 'z.txt'))
    return a[:, 0], a[:, 1] + 1j * a[:, 3]


def metric_value(module, name):
    p = os.path.join(sk.DOCS, module, 'metrics.json')
    if not os.path.exists(p):
        return None
    for m in json.load(open(p))['metrics']:
        if m['name'] == name:
            return m['value']
    return None


def loop(f, z, icp, kvco):
    """Open-loop gain of the charge-pump PLL: G = Icp/(2 pi) * Z * (2 pi Kvco / s) / N."""
    s = 2j * np.pi * f
    return icp / (2 * np.pi) * z * (2 * np.pi * kvco / s) / N


def crossover(f, g):
    mag = np.abs(g)
    k = np.where((mag[:-1] >= 1) & (mag[1:] < 1))[0]
    if not len(k):
        return np.nan, np.nan
    k = k[0]
    fc = np.exp(np.interp(0, [-np.log(mag[k]), -np.log(mag[k + 1])], [np.log(f[k]), np.log(f[k + 1])]))
    ph = np.interp(np.log(fc), np.log(f), np.unwrap(np.angle(g)))
    return fc, 180 + np.degrees(ph)


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    # ---- C(V): total capacitance at 10 kHz vs DC bias, at three process corners
    vbs = np.round(np.arange(0.2, 1.61, 0.1), 2)
    cv_corners = [nom, ('ss', 27, 1.8), ('ff', 27, 1.8)]
    runs = sk.run_decks('pll_lf/cv', [sk.Deck(f'{c[0]}_{v}', zdeck(c, v), (c, v)) for c in cv_corners for v in vbs])
    zs = {d.tag: load_z(wd) for d, wd, _ in runs}
    fig, ax = plt.subplots()
    for c in cv_corners:
        cv = [1 / (2 * np.pi * 1e4 * abs(np.interp(1e4, zs[(c, v)][0], np.abs(zs[(c, v)][1])))) for v in vbs]
        ax.plot(vbs, np.array(cv) * 1e12, 'o-', ms=3, label=c[0])
        if c == nom:
            c09 = np.interp(0.9, vbs, cv)
            c06 = np.interp(0.6, vbs, cv)
            sk.annotate(ax, 0.6, c06 * 1e12, f'{c06 * 1e12:.1f} pF at 0.6 V\n({100 * c06 / c09:.0f} % of 0.9 V)', dx=-30, dy=-60)
    ax.axvspan(0.5, 1.3, color='tab:blue', alpha=0.06, label='vctrl range')
    ax.set(xlabel='vctrl DC (V)', ylabel='C1 + C2 at 10 kHz (pF)', title='Loop-filter capacitance vs. bias (MOS C1)')
    ax.legend()
    r.figure(fig, 'lf_cv', 'The thin-oxide MOS capacitor only has its full value in inversion: below ~0.6 V the '
             'capacitance (and so the loop zero) moves. The auto-trimmed lock point stays in 0.7–1.1 V.')
    r.metric('C1 + C2 at vctrl 0.9 V', c09 * 1e12, 'pF', 15, 22, 'tt', fmt='{:.1f}')
    r.metric('C at 0.7 V / C at 0.9 V', float(np.interp(0.7, vbs, [1 / (2 * np.pi * 1e4 * abs(np.interp(1e4, zs[(nom, v)][0], np.abs(zs[(nom, v)][1])))) for v in vbs])) / c09,
             '', 0.85, None, 'tt', fmt='{:.2f}')

    # ---- loop design per CP code at the nominal lock point
    kvco = (metric_value('pll_vco', 'Kvco at lock point') or 150) * 1e6
    icps = {c: (metric_value('pll_cp', f'I_up at 0.9 V, code {c}') or 10 * 2 ** c) * 1e-6 for c in range(4)}
    f, z = zs[(nom, 0.9)]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8.5, 7), sharex=True)
    res = {}
    for c in range(4):
        g = loop(f, z, icps[c], kvco)
        fc, pm = crossover(f, g)
        h = g / (1 + g)
        bw = f[np.where(np.abs(h) < 1 / np.sqrt(2))[0][0]]
        res[c] = (fc, pm, bw)
        a1.semilogx(f, 20 * np.log10(np.abs(g)), color=f'C{c}', label=f'code {c} ({icps[c] * 1e6:.0f} µA)')
        a2.semilogx(f, np.degrees(np.unwrap(np.angle(g))), color=f'C{c}')
        a1.plot(fc, 0, 'o', color=f'C{c}')
        a2.plot(fc, pm - 180, 'o', color=f'C{c}')
        if c == 2:
            sk.annotate(a2, fc, pm - 180, f'code 2: fc {fc / 1e6:.2f} MHz\nPM {pm:.0f}°', dx=30, dy=-40)
    a1.axhline(0, color='k', lw=0.8)
    a1.axvline(FREF / 10, color='tab:red', ls='--', lw=1, label='f_ref / 10 (continuous-time model accurate below)')
    a1.set(ylabel='|open-loop gain| (dB)', ylim=(-60, 100), title=f'Loop gain with the measured filter (tt), Kvco {kvco / 1e6:.0f} MHz/V, N = 10')
    a1.legend(fontsize=7)
    a2.axhline(-180, color='k', lw=0.8)
    a2.set(xlabel='frequency (Hz)', ylabel='phase (°)', ylim=(-200, -60), xlim=(1e4, 1e8))
    r.figure(fig, 'lf_bode', 'Open-loop Bode plot for each CP_CURRENT code: dots mark the unity-gain crossover. The '
             'default setting stays below f_ref/10, where the continuous-time model is accurate; the sampled-loop stability limit is near f_ref/π.', headline=True)
    fc2, pm2, bw2 = res[2]
    r.metric('crossover, code 2 (default)', fc2 / 1e6, 'MHz', 0.5, FREF / 10 / 1e6, 'tt', fmt='{:.2f}')
    r.metric('phase margin, code 2', pm2, '°', 50, None, 'tt', fmt='{:.0f}')
    r.metric('closed-loop −3 dB bandwidth, code 2', bw2 / 1e6, 'MHz', cond='tt', fmt='{:.2f}')
    for c in (0, 1, 3):
        r.metric(f'phase margin, code {c}', res[c][1], '°', 40, None, f'tt, fc {res[c][0] / 1e6:.2f} MHz', fmt='{:.0f}')
    r.metric('crossover, code 3 (fastest)', res[3][0] / 1e6, 'MHz', None, FREF / 6 / 1e6, 'tt', fmt='{:.2f}',
             note='f_ref/6: below the sampled-loop limit (~f_ref/π) with margin; code 3 is for fast acquisition')

    # ---- closed loop and corners
    fig, ax = plt.subplots()
    for c in range(4):
        g = loop(f, z, icps[c], kvco)
        ax.semilogx(f, 20 * np.log10(np.abs(g / (1 + g))), color=f'C{c}', label=f'code {c}: BW {res[c][2] / 1e6:.2f} MHz')
    ax.axhline(-3, color='k', ls=':', lw=0.8)
    ax.set(xlabel='frequency (Hz)', ylabel='|H| (dB)', ylim=(-40, 6), xlim=(1e4, 1e8),
           title='Closed-loop transfer (reference phase → VCO phase / N)')
    ax.legend()
    r.figure(fig, 'lf_closed', 'Closed-loop response: peaking reflects the phase margin; the bandwidth sets lock time '
             'and how much VCO noise the loop removes.')
    # filter corners at 0.9 V and Kvco +-30 %
    runs = sk.run_decks('pll_lf/corners', [sk.Deck(sk.ctag(c), zdeck(c, 0.9), c) for c in sk.PVT_EDGES])
    pms = []
    for d, wd, _ in runs:
        f2, z2 = load_z(wd)
        for k in (0.7, 1.0, 1.3):
            for b in (sk.IREF_RANGE[0], 1.0, sk.IREF_RANGE[1]):    # I_cp scales with the bias current
                pms.append((sk.clabel(d.tag), k, b, *crossover(f2, loop(f2, z2, icps[2] * b, kvco * k))))
    worst = min(pms, key=lambda q: q[4])
    r.metric('worst phase margin, code 2, filter corners × Kvco ±30 % × I_cp (bias ×0.6 … ×1.4)', worst[4], '°', 45, None,
             f'{worst[0]}, Kvco ×{worst[1]}, I_cp ×{worst[2]}', fmt='{:.0f}')
    r.metric('crossover range, code 2, same set', f'{min(q[3] for q in pms) / 1e6:.2f} … {max(q[3] for q in pms) / 1e6:.2f}',
             'MHz', None, None, 'corners × Kvco ±30 % × I_cp')
    r.metric('max crossover, code 2, same set', max(q[3] for q in pms) / 1e6, 'MHz', None, FREF / 6 / 1e6,
             'corners × Kvco ±30 % × I_cp', fmt='{:.2f}', note='below the sampled-loop limit (~f_ref/π) with margin')
    rz = abs(np.interp(5e7, f, np.real(z)))
    r.text(f'### Component values (tt)\n- R ≈ {rz / 1e3:.1f} kΩ (real part of Z at 50 MHz), C1 + C2 ≈ {c09 * 1e12:.1f} pF '
           f'at 0.9 V\n- Loop inputs: Kvco = {kvco / 1e6:.0f} MHz/V (pll_vco), I_cp = '
           + ', '.join(f'{icps[c] * 1e6:.1f}' for c in range(4)) + ' µA (pll_cp), N = 10, f_ref = 24 MHz.')
