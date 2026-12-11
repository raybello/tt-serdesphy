"""PLL phase-frequency detector (pll_pfd): phase transfer, dead zone, reset pulse, frequency detection."""
import os

import numpy as np

import simkit as sk

TITLE = 'PLL phase-frequency detector (pll_pfd)'
SUMMARY = ('Tri-state PFD from sky130_fd_sc_hd cells: two resettable flip-flops (D = 1) clocked by the reference '
           'and the feedback clock; when both outputs are high one AOI cell '
           '(a21oi: NOT(up AND dn OR NOT rst_n)) drives both RESET_B pins, resetting them. The reset pulse (both outputs high together) removes the dead zone. Schematic: '
           '[`analog/xschem/pll_pfd.sch`](../../analog/xschem/pll_pfd.sch), generator '
           '[`pll.py`](../../analog/xschem/gen/pll.py).')

FREF = 24e6
T = 1 / FREF
NCYC = 6


def deck(corner, dt, ffb=FREF, rst=True, save=False):
    """ref at FREF; fb at ffb delayed by dt (dt > 0: fb late -> up; dt < 0: fb's first edge leads,
    so the PFD starts on the matching branch of its +-2 pi characteristic)."""
    p, temp, vdd = corner
    tfb = 1 / ffb
    loads = '\n'.join(f'C{n} {n} 0 10f' for n in ('up', 'upb', 'dn', 'dnb'))
    w = 'wrdata w.txt v(up) v(dn) v(ref) v(fb)' if save else ''
    t0 = 2 * T
    return f"""* pll_pfd tb
{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{sk.netlist('pll_pfd')}
.temp {temp}
VD VDD 0 {vdd}
Vref ref 0 pulse(0 {vdd} {t0:g} 60p 60p {T / 2 - 60e-12:g} {T:g})
Vfb fb 0 pulse(0 {vdd} {t0 + dt:g} 60p 60p {tfb / 2 - 60e-12:g} {tfb:g})
Vrst rst_n 0 {'pwl(0 0 1n 0 1.05n ' + str(vdd) + ')' if rst else '0'}
{sk.inst('X1', 'pll_pfd', VSS='0')}
{loads}
.control
tran 5p {t0 + (NCYC + 1) * T:g}
meas tran aup avg v(up) from={t0 + T:g} to={t0 + (NCYC + 1) * T:g}
meas tran adn avg v(dn) from={t0 + T:g} to={t0 + (NCYC + 1) * T:g}
meas tran mup max v(up) from={t0 + T:g} to={t0 + (NCYC + 1) * T:g}
meas tran mdn max v(dn) from={t0 + T:g} to={t0 + (NCYC + 1) * T:g}
echo RESULT aup $&aup adn $&adn mup $&mup mdn $&mdn
{w}
.endc
.end
"""


def pulse_width(wd, vdd, which=1):
    a = sk.wrdata(os.path.join(wd, 'w.txt'))
    t, y = a[:, 0], a[:, 2 * which - 1]
    up = sk.crossings(t, y, vdd / 2, True)
    dn = sk.crossings(t, y, vdd / 2, False)
    up = up[up > 3 * T]
    dn = dn[dn > up[0]] if len(up) else dn
    n = min(len(up), len(dn))
    return float(np.median(dn[:n] - up[:n])) if n else np.nan


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    vdd = nom[2]
    # ---- phase transfer: coarse over +-0.9 T and fine around zero (dead zone)
    coarse = np.linspace(-0.9 * T, 0.9 * T, 19)
    fine = np.linspace(-200e-12, 200e-12, 21)
    dts = np.unique(np.round(np.concatenate([coarse, fine]), 15))
    runs = sk.run_decks('pll_pfd/transfer', [sk.Deck(f'dt{i}', deck(nom, dt), dt) for i, dt in enumerate(dts)])
    res = {d.tag: sk.results(log)[0] for d, wd, log in runs}
    # each output idles low and is high for its phase error + the reset pulse; up - dn removes the pulse
    out = np.array([(res[dt]['aup'] - res[dt]['adn']) / vdd for dt in dts])
    ideal = dts / T
    (_, wd0, _), = sk.run_decks('pll_pfd/zero', [sk.Deck('zero', deck(nom, 0.0, save=True))])
    tw = pulse_width(wd0, vdd)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6))
    a1.plot(dts * 1e9, out, 'o-', ms=3, label='simulated (avg up − avg dn) / VDD')
    a1.plot(dts * 1e9, ideal, 'k--', lw=1, label='ideal Δt / T_ref')
    a1.set(xlabel='feedback delay Δt (ns)', ylabel='normalised output', title='PFD phase transfer (tt), 24 MHz')
    a1.legend()
    m = np.abs(dts) <= 210e-12
    a2.plot(dts[m] * 1e12, out[m] * T * 1e12, 'o-', label='simulated, as time (ps)')
    a2.plot(dts[m] * 1e12, dts[m] * 1e12, 'k--', lw=1, label='ideal')
    a2.set(xlabel='Δt (ps)', ylabel='equivalent output (ps)', title='Around zero: no dead zone')
    slope = np.polyfit(dts[m], out[m] * T, 1)[0]
    sk.annotate(a2, 0, 0, f'gain {slope:.3f} (ideal 1)\nreset pulse {tw * 1e12:.0f} ps', dx=30, dy=-50)
    a2.legend()
    r.figure(fig, 'pfd_transfer', 'Left: average up − down output vs. the delay of the feedback clock over almost a '
             'full period. Right: the ±200 ps region; a dead zone would show as a flat step around zero.',
             headline=True)
    r.metric('small-signal gain around 0 (normalised)', slope, '', 0.9, 1.1, 'tt, |Δt| ≤ 200 ps', fmt='{:.3f}')
    lin = np.abs(coarse) <= 0.8 * T
    err = np.max(np.abs(np.interp(coarse[lin], dts, out) - coarse[lin] / T))
    r.metric('linearity error over ±0.8 T', err * 100, '% of T', None, 3, 'tt', fmt='{:.2f}')
    r.metric('reset pulse width at Δt = 0', tw * 1e12, 'ps', 150, 800, 'tt 27 °C 1.80 V', fmt='{:.0f}')

    # ---- reset pulse across corners
    runs = sk.run_decks('pll_pfd/pulse', [sk.Deck(sk.ctag(c), deck(c, 0.0, save=True), c) for c in sk.PVT_EDGES])
    widths = [(d.tag, pulse_width(wd, d.tag[2])) for d, wd, _ in runs]
    fig, ax = plt.subplots(figsize=(9, 4))
    lab = [sk.clabel(c) for c, _ in widths]
    ws = [w * 1e12 for _, w in widths]
    ax.bar(range(len(ws)), ws, color=['tab:green' if 150 <= w <= 800 else 'tab:red' for w in ws])
    sk.spec_band(ax, 150, 800, label='150–800 ps: longer than the CP switching, short against T_ref')
    ax.set_xticks(range(len(ws)), lab, rotation=60, fontsize=7, ha='right')
    ax.set(ylabel='reset pulse (ps)', title='PFD reset pulse width at Δt = 0 across corners')
    sk.headroom(ax, 0.12)                                      # legend above the 800 ps limit line
    ax.legend(loc='upper left', fontsize=7)
    r.figure(fig, 'pfd_reset_pvt', 'Width of the simultaneous up/down pulse at zero phase error. It must exceed the '
             'charge-pump switches\' turn-on (no dead zone) at the fast corner and stay small at the slow one.')
    r.metric('reset pulse min over corners', min(ws), 'ps', 150, None, f'{len(ws)} corners', fmt='{:.0f}')
    r.metric('reset pulse max over corners', max(ws), 'ps', None, 800, f'{len(ws)} corners', fmt='{:.0f}')

    # ---- frequency detection
    ffs = np.array([16, 20, 22, 23, 23.5, 24.5, 25, 26, 28, 32]) * 1e6
    runs = sk.run_decks('pll_pfd/freq', [sk.Deck(f'f{f / 1e6:g}', deck(nom, 0.0, ffb=f), f) for f in ffs])
    fo = {d.tag: sk.results(log)[0] for d, wd, log in runs}
    o = np.array([(fo[f]['aup'] - fo[f]['adn']) / vdd for f in ffs])
    fig, ax = plt.subplots()
    ax.plot(ffs / 1e6, o, 'o-')
    ax.axhline(0, color='k', lw=0.8)
    ax.axvline(24, color='tab:red', ls='--', lw=1, label='f_ref = 24 MHz')
    ax.set(xlabel='feedback frequency (MHz)', ylabel='normalised (avg up − avg dn)',
           title='Frequency detection: the sign always pulls f_fb toward f_ref')
    ax.legend()
    r.figure(fig, 'pfd_frequency', 'With the feedback at a different frequency the PFD output keeps the sign that moves '
             'the VCO toward lock (up when the feedback is slow), so the PLL cannot false-lock.')
    good = bool(np.all(o[ffs < FREF] > 0) and np.all(o[ffs > FREF] < 0))
    r.metric('frequency detection sign correct', float(good), '', 1, None, '16–32 MHz feedback', fmt='{:.0f}')

    # ---- reset held
    (_, _, log), = sk.run_decks('pll_pfd/rst', [sk.Deck('rst', deck(nom, 5e-9, rst=False))])
    row = sk.results(log)[0]
    r.metric('outputs low while rst_n = 0 (max V)', max(row['mup'], row['mdn']), 'V', None, 0.1, 'tt', fmt='{:.3f}')
