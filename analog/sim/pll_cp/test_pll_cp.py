"""PLL charge pump (pll_cp): currents, up/down matching, compliance, code accuracy, PVT, pulse charge."""
import os

import numpy as np

import simkit as sk

TITLE = 'PLL charge pump (pll_cp)'
SUMMARY = ('Current-steering charge pump with 10 / 20 / 40 / 80 µA settings (`CP_CURRENT`, thermometer '
           '`isel[2:0]`). The down current comes from switched NMOS mirror legs, the up current from an '
           'identical replica set mirrored 1:1 through a PMOS diode; idle current is steered into a dummy '
           'node that a unity-gain buffer (complementary low-Vt OTAs) holds at vctrl, so the sources never switch '
           'off and switching causes no charge sharing. Schematic: '
           '[`analog/xschem/pll_cp.sch`](../../analog/xschem/pll_cp.sch), generator '
           '[`pll.py`](../../analog/xschem/gen/pll.py).')

CODES = {0: (0, 0, 0), 1: (1, 0, 0), 2: (1, 1, 0), 3: (1, 1, 1)}
INOM = {0: 10e-6, 1: 20e-6, 2: 40e-6, 3: 80e-6}
WIN = (0.5, 1.3)
IREF = 10e-6


def tb(corner, code, up, dn):
    p, temp, vdd = corner
    sel = '\n'.join(f'Vs{i} isel{i} 0 {vdd if b else 0}' for i, b in enumerate(CODES[code]))
    return f"""* pll_cp tb
{sk.MODELS.format(corner=p)}
{sk.netlist('pll_cp')}
.temp {temp}
VD VDD 0 {vdd}
Iref VDD iref {IREF}
{sel}
Vout out 0 0.9
"""


def dc_deck(corner, code):
    """Two DC sweeps of out: up on, then dn on. RESULT rows carry I into the pump's out pin."""
    p, temp, vdd = corner
    return tb(corner, code, 0, 0) + f"""Vup up 0 {vdd}
Vupb upb 0 0
Vdn dn 0 0
Vdnb dnb 0 {vdd}
{sk.inst('X1', 'pll_cp', VSS='0')}
.control
dc Vout 0 {vdd} 0.02
wrdata up.txt i(Vout)
alter Vup dc=0
alter Vupb dc={vdd}
alter Vdn dc={vdd}
alter Vdnb dc=0
dc Vout 0 {vdd} 0.02
wrdata dn.txt -i(Vout)
alter Vdn dc=0
alter Vdnb dc={vdd}
dc Vout 0 {vdd} 0.02
wrdata idle.txt i(Vout)
.endc
.end
"""


def pulse_deck(corner, code, vouts, width=300e-12, period=1 / 24e6):
    """up and dn pulse together (as the PFD's reset pulse when in lock); net charge per cycle."""
    p, temp, vdd = corner
    pu = f'pulse(0 {vdd} 5n 50p 50p {width:g} {period:g})'
    pb = f'pulse({vdd} 0 5n 50p 50p {width:g} {period:g})'
    loop = ' '.join(f'{v:g}' for v in vouts)
    return tb(corner, code, 0, 0) + f"""Vup up 0 {pu}
Vupb upb 0 {pb}
Vdn dn 0 {pu}
Vdnb dnb 0 {pb}
{sk.inst('X1', 'pll_cp', VSS='0')}
.control
foreach vo {loop}
  alter Vout dc=$vo
  tran 5p {5e-9 + 3 * period:g}
  meas tran q integ i(Vout) from={5e-9 + 2 * period - 2e-9:g} to={5e-9 + 3 * period - 2e-9:g}
  echo RESULT vo $vo q $&q
  destroy all
end
.endc
.end
"""


def load_dc(wd):
    out = {}
    for k in ('up', 'dn', 'idle'):
        a = sk.wrdata(os.path.join(wd, f'{k}.txt'))
        out[k] = (a[:, 0], a[:, 1])
    return out


def compliance(v, i, inom, tol=0.10):
    ok = np.abs(i - inom) <= tol * inom
    if not ok[np.argmin(abs(v - 0.9))]:
        return np.nan, np.nan
    k = np.argmin(abs(v - 0.9))
    lo = k
    while lo > 0 and ok[lo - 1]:
        lo -= 1
    hi = k
    while hi < len(v) - 1 and ok[hi + 1]:
        hi += 1
    return v[lo], v[hi]


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    # ---- DC at tt for every code
    runs = sk.run_decks('pll_cp/dc', [sk.Deck(f'code{c}', dc_deck(nom, c), c) for c in CODES])
    dc = {d.tag: load_dc(wd) for d, wd, _ in runs}
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for c in CODES:
        v, iu = dc[c]['up']
        _, idn = dc[c]['dn']
        ax.plot(v, iu * 1e6, color=f'C{c}', label=f'code {c}: I_up')
        ax.plot(v, idn * 1e6, color=f'C{c}', ls='--', label=f'code {c}: I_dn')
        lo, hi = compliance(v, iu, INOM[c])
        lo2, hi2 = compliance(v, idn, INOM[c])
        r.metric(f'I_up at 0.9 V, code {c}', float(np.interp(0.9, v, iu)) * 1e6, 'µA', INOM[c] * 0.9e6,
                 INOM[c] * 1.1e6, 'tt 27 °C 1.80 V', fmt='{:.1f}')
        r.metric(f'I_dn at 0.9 V, code {c}', float(np.interp(0.9, v, idn)) * 1e6, 'µA', INOM[c] * 0.9e6,
                 INOM[c] * 1.1e6, 'tt 27 °C 1.80 V', fmt='{:.1f}')
        r.metric(f'compliance (both within ±10 %), code {c}', f'{max(lo, lo2):.2f} … {min(hi, hi2):.2f}', 'V',
                 cond='tt')
        if c == 2:
            r.metric('compliance low edge, code 2', max(lo, lo2), 'V', None, WIN[0], 'tt', fmt='{:.2f}')
            r.metric('compliance high edge, code 2', min(hi, hi2), 'V', WIN[1], None, 'tt', fmt='{:.2f}')
            sk.annotate(ax, max(lo, lo2), INOM[c] * 0.9e6, f'±10 % window\nstarts {max(lo, lo2):.2f} V', dx=10, dy=-12)
            sk.annotate(ax, min(hi, hi2), INOM[c] * 0.9e6, f'ends {min(hi, hi2):.2f} V', dx=-12, dy=-12)
    ax.axvspan(*WIN, color='tab:blue', alpha=0.06, label='vctrl operating range')
    ax.set(xlabel='output voltage (V)', ylabel='current (µA)', ylim=(0, 100),
           title='Charge-pump currents vs. output voltage (tt, 27 °C, 1.80 V)')
    ax.legend(fontsize=7, loc='upper left', bbox_to_anchor=(1.01, 1.0))    # beside the plot, off the curves
    r.figure(fig, 'cp_currents', 'Up (solid) and down (dashed) currents for every CP_CURRENT code. The flat region '
             'must cover the VCO\'s control range (blue).', headline=True)

    # ---- mismatch
    fig, ax = plt.subplots()
    worst_tt = 0
    for c in CODES:
        v, iu = dc[c]['up']
        _, idn = dc[c]['dn']
        mm = 100 * (iu - idn) / ((iu + idn) / 2)
        ax.plot(v, mm, color=f'C{c}', label=f'code {c}')
        w = (v >= WIN[0]) & (v <= WIN[1])
        worst_tt = max(worst_tt, np.max(np.abs(mm[w])))
    ax.set(xlim=(0.2, 1.6), ylim=(-20, 20), xlabel='output voltage (V)', ylabel='(I_up − I_dn) / I_avg (%)',
           title='Up/down current mismatch (tt)')
    sk.spec_band(ax, -5, 5, label='±5 % spec')
    ax.axvspan(*WIN, color='tab:blue', alpha=0.06)
    ax.legend()
    r.figure(fig, 'cp_mismatch', 'Mismatch between up and down currents. In lock, mismatch is cancelled by a '
             'static phase offset and leaks a reference spur onto vctrl, so it is kept small over the control range.')
    r.metric('max |mismatch| in 0.5–1.3 V, all codes', worst_tt, '%', None, 5, 'tt 27 °C 1.80 V', fmt='{:.2f}')

    # ---- PVT at code 2
    runs = sk.run_decks('pll_cp/pvt', [sk.Deck(sk.ctag(c), dc_deck(c, 2), c) for c in sk.PVT_FULL])
    pv = {d.tag: load_dc(wd) for d, wd, _ in runs}
    labels, mms, ius = [], [], []
    for c in sk.PVT_FULL:
        v, iu = pv[c]['up']
        _, idn = pv[c]['dn']
        w = (v >= WIN[0]) & (v <= WIN[1])
        mm = 100 * (iu - idn) / ((iu + idn) / 2)
        mms.append(mm[w][np.argmax(np.abs(mm[w]))])
        ius.append(np.interp(0.9, v, (iu + idn) / 2) * 1e6)
        labels.append(f'{c[0]} {c[1]}° {c[2]:.2f}')
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 6.5), sharex=True)
    x = np.arange(len(labels))
    a1.bar(x, ius, color=['tab:green' if 36 <= q <= 44 else 'tab:red' for q in ius])
    a1.axhline(40, color='k', lw=0.8)
    a1.set(ylabel='I at 0.9 V (µA)', ylim=(30, 50), title='Code 2 (40 µA) across PVT, ideal 10 µA reference')
    sk.spec_band(a1, 36, 44, label='±10 %')
    a1.legend(loc='upper right')
    a2.bar(x, mms, color=['tab:green' if abs(q) <= 10 else 'tab:red' for q in mms])
    sk.spec_band(a2, -10, 10, label='±10 % (PVT spec)')
    a2.set(ylabel='worst mismatch in\n0.5–1.3 V (%)')
    a2.set_xticks(x, labels, rotation=90, fontsize=6.5)
    a2.legend(loc='upper right')
    k = int(np.argmax(np.abs(mms)))
    # callout in the empty half of the band (above the bars when the worst is negative), not over the bars
    xt = k + 1.5 if k < len(x) / 2 else k - 1.5
    if mms[k] < 0:
        sk.callout_top(a2, k, mms[k], f'worst: {labels[k]}\n{mms[k]:.1f} %', xt, yt=0.9)
    else:
        a2.annotate(f'worst: {labels[k]}\n{mms[k]:.1f} %', (k, mms[k]), xytext=(xt, 0.1),
                    textcoords=a2.get_xaxis_transform(), ha='left' if xt > k else 'right', va='bottom', fontsize=8.5,
                    zorder=10, arrowprops=dict(arrowstyle='->', color='black', lw=0.8, shrinkA=2, shrinkB=2),
                    bbox=dict(boxstyle='round,pad=0.25', fc='white', ec='black', lw=0.6, alpha=0.9))
    r.figure(fig, 'cp_pvt', 'Current and worst-case mismatch at every corner for the default setting. The absolute '
             'current tracks the bias reference (ideal here); the PLL bandwidth scales with it.')
    r.metric('worst |mismatch| over PVT, code 2', float(np.max(np.abs(mms))), '%', None, 10, '45 corners', fmt='{:.2f}')
    r.metric('current spread over PVT, code 2', f'{min(ius):.1f} … {max(ius):.1f}', 'µA', cond='45 corners')
    r.metric('min current over PVT, code 2', min(ius), 'µA', 36, None, '45 corners', fmt='{:.1f}')
    r.metric('max current over PVT, code 2', max(ius), 'µA', None, 44, '45 corners', fmt='{:.1f}')

    # ---- idle leakage and pulse charge
    v, il = dc[2]['idle']
    leak = float(np.interp(0.9, v, il))
    r.metric('idle output current at 0.9 V (up = dn = 0)', abs(leak) * 1e9, 'nA', None, 50, 'tt, code 2', fmt='{:.2f}')
    vouts = [0.5, 0.7, 0.9, 1.1, 1.3]
    (d, wd, log), = sk.run_decks('pll_cp/pulse', [sk.Deck('pulse', pulse_deck(nom, 2, vouts))])
    rows = sk.results(log)
    q = np.array([row['q'] for row in rows])          # charge out of the source = into the pump
    tos = -q / INOM[2] * 1e12                         # ps of equivalent phase offset
    fig, ax = plt.subplots()
    ax.plot(vouts, -q * 1e15, 'o-', label='net charge per reference cycle')
    ax2 = ax.twinx()
    ax2.plot(vouts, tos, 's--', color='tab:orange', label='equivalent static phase offset')
    ax.set(xlabel='output voltage (V)', ylabel='net charge into vctrl (fC)',
           title='Simultaneous 300 ps up + dn pulses (PFD reset), code 2, tt')
    ax2.set_ylabel('static phase offset (ps)')
    ax2.spines['right'].set_visible(True)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc='upper left')
    k = int(np.argmax(np.abs(tos)))
    for a in (ax, ax2):                                       # same margin on both scales keeps them aligned
        sk.headroom(a, 0.12)
    sk.annotate(ax2, vouts[k], tos[k], f'worst {tos[k]:.1f} ps', dx=-20, dy=6)
    r.figure(fig, 'cp_charge', 'Charge left on vctrl when up and dn pulse together, as they do every cycle in lock. '
             'The loop cancels it with a static phase offset between reference and feedback.')
    r.metric('static phase offset from CP (max |·|)', float(np.max(np.abs(tos))), 'ps', None, 50,
             'tt, code 2, vctrl 0.5–1.3 V', fmt='{:.1f}')
