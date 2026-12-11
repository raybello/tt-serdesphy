"""PLL feedback divider (pll_div): /10 ratio, duty, maximum clock at the corners, start from reset."""
import os

import numpy as np

import simkit as sk

TITLE = 'PLL feedback divider ÷10 (pll_div)'
SUMMARY = ('Five-flop Johnson counter (sky130_fd_sc_hd `dfrtp_1`, last output inverted into the first input): '
           'divides the VCO by exactly 10 with a 50 % duty output and recovers from reset in one count. '
           'Schematic: [`analog/xschem/pll_div.sch`](../../analog/xschem/pll_div.sch), generator '
           '[`pll.py`](../../analog/xschem/gen/pll.py).')

F_REQ = 450e6           # must divide correctly above the VCO's highest frequency (363 MHz, tt) with margin


def deck(corner, fclk, ncyc=60, save=False):
    p, temp, vdd = corner
    tc = 1 / fclk
    t0 = 2e-9
    return f"""* pll_div tb
{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{sk.netlist('pll_div')}
.temp {temp}
VD VDD 0 {vdd}
Vclk clk 0 pulse(0 {vdd} {t0:g} 50p 50p {tc / 2 - 50e-12:g} {tc:g})
Vrst rst_n 0 pwl(0 0 1n 0 1.05n {vdd})
{sk.inst('X1', 'pll_div', VSS='0')}
Cfb fb 0 10f
.control
tran {min(10e-12, tc / 50):g} {t0 + ncyc * tc:g}
wrdata w.txt v(fb) v(clk)
.endc
.end
"""


def analyse(wd, vdd, fclk):
    a = sk.wrdata(os.path.join(wd, 'w.txt'))
    t, fb = a[:, 0], a[:, 1]
    up = sk.crossings(t, fb, vdd / 2, True)
    dn = sk.crossings(t, fb, vdd / 2, False)
    if len(up) < 3:
        return np.nan, np.nan, False, np.nan
    per = np.diff(up)
    ratio = np.median(per) * fclk
    ok = np.all(np.abs(per * fclk - 10) < 0.05)
    d = dn[dn > up[-2]][:1]
    duty = (d[0] - up[-2]) / per[-1] if len(d) else np.nan
    return ratio, duty, bool(ok), up[0]


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    (_, wd, _), = sk.run_decks('pll_div/nom', [sk.Deck('nom', deck(nom, 240e6, ncyc=50))])
    ratio, duty, ok, tfirst = analyse(wd, 1.8, 240e6)
    a = sk.wrdata(os.path.join(wd, 'w.txt'))
    fig, ax = plt.subplots(figsize=(9, 3.8))
    m = a[:, 0] < 120e-9
    ax.plot(a[m, 0] * 1e9, a[m, 3] * 0.5 + 2.0, lw=0.8, label='clk 240 MHz (scaled, offset)')
    ax.plot(a[m, 0] * 1e9, a[m, 1], lw=1.5, label='fb')
    sk.headroom(ax, 0.32, top=False)                           # a free strip under the waveforms for callout + legend
    ax.annotate(f'first fb edge {tfirst * 1e9 - 1.05:.1f} ns after reset release', (tfirst * 1e9, 0.9),
                xytext=(tfirst * 1e9 + 3, -0.2), va='top', fontsize=8.5, zorder=10,
                arrowprops=dict(arrowstyle='->', color='black', lw=0.8, shrinkA=2, shrinkB=2),
                bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='black', lw=0.6, alpha=0.9))
    ax.set(xlabel='time (ns)', ylabel='V', title=f'÷10 at 240 MHz (tt): ratio {ratio:.3f}, duty {duty * 100:.1f} %')
    ax.legend(loc='lower right', ncol=2, fontsize=7.5)
    r.figure(fig, 'div_waveform', 'Divider output for a 240 MHz clock after reset release: one fb period per ten clocks, '
             'high for five.', headline=True)
    r.metric('division ratio at 240 MHz', ratio, '', 9.99, 10.01, 'tt', fmt='{:.3f}')
    r.metric('output duty cycle', duty * 100, '%', 48, 52, 'tt, 240 MHz', fmt='{:.1f}')

    # ---- maximum clock: sweep at the slow and nominal corners
    freqs = np.array([300, 400, 450, 500, 600, 800, 1000, 1200, 1500]) * 1e6
    corners = [nom, ('ss', 85, 1.62), ('ss', -40, 1.62), ('ff', -40, 1.98)]
    runs = sk.run_decks('pll_div/fmax', [sk.Deck(f'{sk.ctag(c)}_{f / 1e6:g}', deck(c, f, ncyc=60), (c, f))
                                         for c in corners for f in freqs])
    res = {d.tag: analyse(wd, d.tag[0][2], d.tag[1]) for d, wd, _ in runs}
    fig, ax = plt.subplots()
    fmax = {}
    for c in corners:
        ratios = [res[(c, f)][0] for f in freqs]
        oks = [bool(res[(c, f)][2]) for f in freqs]
        fmax[c] = max([f for f, o in zip(freqs, oks) if o] or [0])
        ax.plot(freqs / 1e6, ratios, 'o-', label=f'{sk.clabel(c)} (works to {fmax[c] / 1e6:.0f} MHz)')
    ax.axhline(10, color='k', lw=0.8)
    ax.axvspan(0, 363, color='tab:blue', alpha=0.06, label='VCO range (tt)')
    ax.axvline(F_REQ / 1e6, color='tab:red', ls='--', lw=1, label='requirement 450 MHz')
    ax.set(xlabel='clock frequency (MHz)', ylabel='measured ratio', ylim=(0, 14), title='Divider ratio vs. clock frequency')
    ax.legend(fontsize=7, loc='lower right')                   # under the ratio-10 line, off the points
    r.figure(fig, 'div_fmax', 'Measured division ratio as the clock speeds up. The counter must divide by exactly 10 '
             'beyond the VCO\'s highest frequency at the slowest corner.')
    worst = min(fmax.values())
    r.metric('max clock with ÷10 correct (worst corner)', worst / 1e6, 'MHz', F_REQ / 1e6, None,
             'ss 85 °C / ss −40 °C 1.62 V', fmt='{:.0f}')
