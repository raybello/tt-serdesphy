"""Closed-loop PLL at transistor level (pll): lock from power-up at three corners.

pll = pll_pfd + pll_cp + pll_lf + pll_vco + pll_div (analog/xschem/pll.sch). 24 MHz reference, ideal 10 uA
references for CP and VCO, CP_CURRENT code 2, VCO_TRIM from the pll_vco trim map for the corner,
rst_n released at 0.2 us with vctrl starting at 0 V. No device noise: the jitter numbers here are the
deterministic part (reference spur / ripple); random jitter is a separate (transient-noise) test.
"""
import json
import os

import numpy as np

import simkit as sk

TITLE = 'PLL closed loop (pll)'
SUMMARY = ('The complete PLL at transistor level — PFD, charge pump, loop filter, 10-phase VCO and ÷10 — locking '
           'from power-up. Uses the trim code the [VCO trim map](pll_vco.md) gives for each corner and the default '
           '40 µA pump current. Schematic: [`analog/xschem/pll.sch`](../../analog/xschem/pll.sch).')

FREF, N = 24e6, 10
F0 = FREF * N
T_RST = 0.2e-6
TSTOP = 5e-6
CORNERS = sk.corners([sk.NOMINAL, ('ss', 85, 1.62), ('ff', -40, 1.98)])


def trim_for(corner):
    p = os.path.join(sk.DOCS, 'pll_vco', 'trim_map.json')
    if os.path.exists(p):
        m = json.load(open(p))
        if m.get(sk.ctag(corner)) is not None:
            return int(m[sk.ctag(corner)])
    return 8


def ring_ic(vdd):
    """.ic kick for the VCO ring (0 / VDD / 0 on n0..n2), on the node names of the netlist in use: x1.xvco.n<k> on
    the schematic, x1.pll_vco_0.n<k> in the flat extraction (an unknown name raises instead of being ignored)."""
    return ' '.join(f'v(x1.{sk.node("pll", f"xvco.n{k}")})={v}' for k, v in enumerate((0, vdd, 0)))


def deck(corner, code):
    p, temp, vdd = corner
    trim = '\n'.join(f'Vt{i} trim{i} 0 {vdd if (code >> i) & 1 else 0}' for i in range(4))
    return f"""* pll closed loop {sk.clabel(corner)} trim {code}
{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{sk.netlist('pll')}
.temp {temp}
VD VDD 0 {vdd}
Iv VDD iref_vco 10u
Ic VDD iref_cp 10u
Vref ref 0 pulse(0 {vdd} 0.1u 60p 60p {1 / FREF / 2 - 60e-12:g} {1 / FREF:g})
Vrst rst_n 0 pwl(0 0 {T_RST:g} 0 {T_RST + 1e-9:g} {vdd})
Ven en 0 {vdd}
Vs0 isel0 0 {vdd}
Vs1 isel1 0 {vdd}
Vs2 isel2 0 0
{trim}
{sk.inst('X1', 'pll', VSS='0')}
{chr(10).join(f'Cl{i} ph{i} 0 5f' for i in range(5))}
.ic v(vctrl)=0 {ring_ic(vdd)}
.options method=gear reltol=1e-4
.save v(vctrl) v(ph0) v(fb) v(ref)
.control
tran 20p {TSTOP:g} uic
wrdata w.txt v(vctrl) v(ph0) v(fb) v(ref)
.endc
.end
"""


def analyse(wd, vdd):
    a = sk.wrdata(os.path.join(wd, 'w.txt'))
    t, vc, ph0, fb, ref = a[:, 0], a[:, 1], a[:, 3], a[:, 5], a[:, 7]
    up = sk.crossings(t, ph0, vdd / 2)
    per = np.diff(up)
    tm = up[1:]
    # frequency averaged over one reference period (10 VCO cycles)
    k = 10
    fav = k / (up[k:] - up[:-k])
    tav = up[k:]
    tr = sk.crossings(t, ref, vdd / 2)
    tf = sk.crossings(t, fb, vdd / 2)
    # pair each reference edge with the nearest feedback edge
    perr = []
    for x in tr:
        j = np.argmin(np.abs(tf - x)) if len(tf) else None
        if j is not None and abs(tf[j] - x) < 0.5 / FREF:
            perr.append((x, tf[j] - x))
    perr = np.array(perr) if perr else np.zeros((0, 2))
    # lock: from here on the averaged frequency stays within 0.1 %
    bad = np.where(np.abs(fav / F0 - 1) > 1e-3)[0]
    t_lock = tav[bad[-1] + 1] if len(bad) and bad[-1] + 1 < len(tav) else (tav[0] if not len(bad) else np.nan)
    last = tm > TSTOP - 2e-6
    f_end = len(per[last]) / np.sum(per[last]) if np.any(last) else np.nan
    m = t > TSTOP - 2e-6
    return dict(t=t, vc=vc, tm=tm, per=per, tav=tav, fav=fav, perr=perr, t_lock=t_lock, f_end=f_end,
                ripple=np.ptp(vc[m]), vc_end=np.mean(vc[m]), jit_rms=np.std(per[last]), jit_pp=np.ptp(per[last]),
                sp_off=np.mean(perr[perr[:, 0] > TSTOP - 2e-6, 1]) if len(perr) else np.nan)


def run(r):
    plt = sk.style()
    codes = {c: trim_for(c) for c in CORNERS}
    runs = sk.run_decks('pll_loop/lock', [sk.Deck(sk.ctag(c), deck(c, codes[c]), c) for c in CORNERS],
                        workers=len(CORNERS))
    res = {d.tag: analyse(wd, d.tag[2]) for d, wd, _ in runs}
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 7.5), sharex=True)
    # lock-time callouts stacked so their arrows never cross: the earliest lock gets the lowest box
    order = sorted((c for c in CORNERS if not np.isnan(res[c]['t_lock'])), key=lambda c: res[c]['t_lock'])
    for i, c in enumerate(CORNERS):
        q = res[c]
        lab = f'{sk.clabel(c)} (trim {codes[c]})'
        a1.plot(q['t'] * 1e6, q['vc'], color=f'C{i}', lw=0.8, label=lab)
        a2.plot(q['tav'] * 1e6, q['fav'] / 1e6, color=f'C{i}', lw=0.9, label=lab)
        if not np.isnan(q['t_lock']):
            a2.axvline(q['t_lock'] * 1e6, color=f'C{i}', ls=':', lw=1)
            rank = len(order) - 1 - order.index(c)
            sk.annotate(a2, q['t_lock'] * 1e6, 240, f'locked {(q["t_lock"] - T_RST) * 1e6:.2f} µs', dx=12,
                        dy=-25 - 24 * rank, color=f'C{i}')
    a1.axvline(T_RST * 1e6, color='k', ls='--', lw=0.8)
    a1.set(ylabel='vctrl (V)', title='PLL lock from power-up (transistor level, CP code 2)')
    a1.legend(fontsize=7)
    a2.axhspan(235, 245, color='tab:red', alpha=0.08, label='235–245 MHz')
    a2.set(xlabel='time (µs)', ylabel='VCO frequency (MHz,\naveraged over 1 ref period)', ylim=(150, 300))
    a2.legend(fontsize=7, loc='lower right')
    r.figure(fig, 'pll_lock', 'Top: control voltage after reset release (dashed). Bottom: VCO frequency averaged over '
             'each reference period; dotted lines mark where it enters and stays within ±0.1 % of 240 MHz.',
             headline=True)
    for c in CORNERS:
        q = res[c]
        tag = sk.clabel(c)
        r.metric(f'lock time (±0.1 %) after reset, {c[0]}', (q['t_lock'] - T_RST) * 1e6, 'µs', None, 10, tag, fmt='{:.2f}')
        r.metric(f'frequency error in lock, {c[0]}', (q['f_end'] / F0 - 1) * 1e6, 'ppm', -100, 100, tag, fmt='{:.1f}')
        r.metric(f'vctrl in lock, {c[0]}', q['vc_end'], 'V', 0.5, 1.3, tag, fmt='{:.3f}')
        r.metric(f'vctrl ripple p-p, {c[0]}', q['ripple'] * 1e3, 'mV', None, 20, tag, fmt='{:.2f}')
        r.metric(f'period jitter (deterministic) RMS, {c[0]}', q['jit_rms'] * 1e12, 'ps', None, 50, tag, fmt='{:.2f}')
        r.metric(f'static phase offset ref→fb, {c[0]}', q['sp_off'] * 1e12, 'ps', cond=tag, fmt='{:.0f}')

    # ---- phase error and in-lock detail (nominal)
    q = res[sk.NOMINAL]
    fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(13, 4))
    if len(q['perr']):
        a1.plot(q['perr'][:, 0] * 1e6, q['perr'][:, 1] * 1e9, '.', ms=2)
    a1.set(xlabel='time (µs)', ylabel='fb − ref edge (ns)', title='Phase error, each reference cycle (tt)', ylim=(-21, 21))
    m = q['t'] > TSTOP - 0.25e-6
    a2.plot((q['t'][m] - q['t'][m][0]) * 1e9, (q['vc'][m] - q['vc_end']) * 1e3)
    sk.annotate(a2, 50, 0, f'ripple {q["ripple"] * 1e3:.2f} mV p-p', dx=20, dy=-40)
    a2.set(xlabel='time (ns)', ylabel='vctrl − mean (mV)', title='vctrl in lock: reference ripple')
    last = q['tm'] > TSTOP - 2e-6
    a3.hist((q['per'][last] - 1 / F0) * 1e12, bins=40)
    a3.set(xlabel='period − 4.1667 ns (ps)', ylabel='count',
           title=f'VCO periods in lock: {q["jit_rms"] * 1e12:.2f} ps RMS')
    r.figure(fig, 'pll_inlock', 'Left: reference-to-feedback edge offset settling. Middle: the 24 MHz ripple the charge '
             'pump leaves on vctrl. Right: spread of VCO periods in lock (deterministic only; no device noise).')
