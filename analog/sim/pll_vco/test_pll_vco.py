"""PLL VCO (pll_vco): tuning, PVT coverage, Kvco, 10-phase spacing, supply sensitivity, disable.

Schematic: analog/xschem/pll_vco.sch (generator analog/xschem/gen/pll_vco.py).
Testbench: iref ideal 10 uA (bias_gen's output; x0.6 .. x1.4 checked), each phase output loaded
with 5 fF (a sampler flop's clock pin + wire), en = 1, trim bits as 0 / VDD sources.
"""
import os

import numpy as np

import simkit as sk

TITLE = 'PLL VCO (pll_vco)'
SUMMARY = ('5-stage current-starved ring oscillator: 240 MHz nominal, coarse `VCO_TRIM[3:0]` (current '
           'DAC from the bias reference), fine `vctrl` from the loop filter (degenerated V→I), 5 buffered '
           'taps giving 10 phases at T/10 for the phase-picking CDR. Schematic: '
           '[`analog/xschem/pll_vco.sch`](../../analog/xschem/pll_vco.sch), generator '
           '[`pll_vco.py`](../../analog/xschem/gen/pll_vco.py).')

F0 = 240e6
VC_WIN = (0.5, 1.3)              # vctrl range the charge pump keeps linear (CP compliance)
VCS = np.round(np.arange(0.3, 1.51, 0.1), 2)
TD, TSTOP = 30e-9, 110e-9        # settle, then measure 5 periods after TD (>= 70 MHz)
VCS_PVT = np.round(np.arange(0.3, 1.51, 0.2), 2)
TSTEP = '50p'                   # max time step: crossings are interpolated, 4 ns periods
IREF = 10e-6


def deck(corner, code, vcs, iref=IREF, en=True, save=False, tstop=TSTOP):
    p, temp, vdd = corner
    bits = '\n'.join(f'Vt{i} trim{i} 0 {vdd if (code >> i) & 1 else 0}' for i in range(4))
    loop = ' '.join(f'{v:g}' for v in vcs)
    save_cmd = ''
    if save:
        save_cmd = f'wrdata wave.txt {" ".join(f"v(ph{i})" for i in range(5))} v(x1.n0)\n'
    return f"""* pll_vco tb {sk.clabel(corner)} code {code}
{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{sk.netlist('pll_vco')}
.temp {temp}
VD VDD 0 {vdd}
Iref VDD iref {iref}
Vc vctrl 0 {vcs[0]}
Ven en 0 {vdd if en else 0}
{bits}
{sk.inst('X1', 'pll_vco', VSS='0')}
{chr(10).join(f'Cl{i} ph{i} 0 5f' for i in range(5))}
.ic v(x1.n0)=0 v(x1.n1)=1.8 v(x1.n2)=0
.options method=gear
.control
foreach vc {loop}
  alter Vc dc=$vc
  tran {TSTEP} {tstop:g} uic
  let ta = 0
  let tb = 0
  meas tran ta when v(ph0)={vdd / 2} rise=2 td={TD:g}
  meas tran tb when v(ph0)={vdd / 2} rise=7 td={TD:g}
  meas tran ivd avg i(VD) from={TD:g} to={tstop:g}
  echo RESULT vc $vc ta $&ta tb $&tb ivd $&ivd
  {save_cmd}  destroy all
end
.endc
.end
"""


def freq(row):
    ta, tb = row.get('ta', 0), row.get('tb', 0)
    return 5.0 / (tb - ta) if (isinstance(ta, float) and isinstance(tb, float) and tb > ta > 0) else np.nan


def sweep(group, jobs, vcs=VCS):
    """jobs: [(key, corner, code, iref)] -> {key: (vcs, f[], i[])}."""
    decks = [sk.Deck(f'{sk.ctag(c)}_c{code}_i{iref * 1e6:g}', deck(c, code, vcs, iref), key)
             for key, c, code, iref in jobs]
    out = {}
    for d, wd, log in sk.run_decks(group, decks):
        rows = sk.results(log)
        out[d.tag] = (np.array([r['vc'] for r in rows]), np.array([freq(r) for r in rows]),
                      np.array([-r['ivd'] if isinstance(r.get('ivd'), float) else np.nan for r in rows]))
    return out


def lock_vc(vcs, f, target=F0):
    """vctrl at which f crosses target (linear interpolation), or nan."""
    ok = ~np.isnan(f)
    v, ff = vcs[ok], f[ok]
    for a in range(len(v) - 1):
        if (ff[a] - target) * (ff[a + 1] - target) <= 0 and ff[a + 1] != ff[a]:
            return v[a] + (target - ff[a]) * (v[a + 1] - v[a]) / (ff[a + 1] - ff[a])
    return np.nan


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL

    # ---- 1. tuning curves, all 16 codes, nominal corner
    tune = sweep('pll_vco/tune', [(c, nom, c, IREF) for c in range(16)])
    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    cmap = plt.get_cmap('viridis')
    for c in range(16):
        v, f, _ = tune[c]
        ax.plot(v, f / 1e6, color=cmap(c / 15), lw=1.6 if c == 8 else 0.9, label=f'trim {c}' if c in (0, 8, 15) else None)
    ax.axvspan(*VC_WIN, color='tab:blue', alpha=0.06, label='CP linear range (vctrl 0.5–1.3 V)')
    ax.axhspan(235, 245, color='tab:red', alpha=0.12, label='PLL output 235–245 MHz')
    v8, f8, i8 = tune[8]
    vl = lock_vc(v8, f8)
    fmin, fmax = np.nanmin(tune[0][1]), np.nanmax(tune[15][1])
    sk.annotate(ax, vl, 240, f'lock point, trim 8:\nvctrl = {vl:.2f} V', dx=60, dy=-70, color='tab:red')
    sk.annotate(ax, VCS[0], fmin / 1e6, f'min {fmin / 1e6:.0f} MHz', dx=25, dy=25)
    sk.headroom(ax, 0.1)                                       # the max callout under the title, not on it
    sk.annotate(ax, VCS[-1], fmax / 1e6, f'max {fmax / 1e6:.0f} MHz', dx=-20, dy=6)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(0, 15))
    fig.colorbar(sm, ax=ax, label='VCO_TRIM code')
    ax.set(xlabel='vctrl (V)', ylabel='frequency (MHz)', title='VCO tuning curves, all trim codes (tt, 27 °C, 1.80 V)')
    ax.legend(loc='lower right', fontsize=7)
    r.figure(fig, 'vco_tuning', 'Frequency vs. vctrl for every VCO_TRIM code at the nominal corner. The red band is the '
             'required PLL output; the blue band the charge pump\'s linear output range. Trim 8 crosses 240 MHz '
             'near mid-range, so the loop has headroom both ways.', headline=True)
    r.metric('f at trim 8, vctrl 0.9 V', float(np.interp(0.9, v8, f8)) / 1e6, 'MHz', 215, 265, 'tt 27 °C 1.80 V')
    r.metric('lock vctrl at trim 8', vl, 'V', VC_WIN[0] + 0.1, VC_WIN[1] - 0.1, 'tt 27 °C 1.80 V', fmt='{:.2f}')
    r.metric('tuning range low (trim 0, min vctrl)', fmin / 1e6, 'MHz', None, 200, 'tt 27 °C 1.80 V', fmt='{:.0f}')
    r.metric('tuning range high (trim 15, max vctrl)', fmax / 1e6, 'MHz', 300, None, 'tt 27 °C 1.80 V', fmt='{:.0f}')
    steps = [np.interp(0.9, tune[c + 1][0], tune[c + 1][1]) - np.interp(0.9, tune[c][0], tune[c][1]) for c in range(15)]
    r.metric('coarse step (min … max)', f'{min(steps) / 1e6:.1f} … {max(steps) / 1e6:.1f}', 'MHz', cond='vctrl 0.9 V')
    r.metric('coarse steps monotonic', float(min(steps) > 0), '', 1, None, 'all codes', fmt='{:.0f}')
    fine_win = np.interp(VC_WIN[1], v8, f8) - np.interp(VC_WIN[0], v8, f8)
    r.metric('fine range / largest coarse step', fine_win / max(steps), '×', 1.3, None, 'trim 8, vctrl window')

    # ---- 2. Kvco at trim 8
    k = np.gradient(f8, v8) / 1e6
    kl = float(np.interp(vl, v8, k))
    fig, ax = plt.subplots()
    for c in (0, 4, 8, 12, 15):
        v, f, _ = tune[c]
        ax.plot(v, np.gradient(f, v) / 1e6, marker='o', ms=3, color=cmap(c / 15), label=f'trim {c}')
    ax.axvspan(*VC_WIN, color='tab:blue', alpha=0.06, label='CP linear range')
    ax.plot([vl], [kl], 'r*', ms=12)
    sk.headroom(ax, 0.15)
    sk.annotate(ax, vl, kl, f'Kvco at lock = {kl:.0f} MHz/V', dx=30, dy=45, color='tab:red')
    ax.set(xlabel='vctrl (V)', ylabel='Kvco (MHz/V)', title='VCO gain vs. vctrl (tt, 27 °C, 1.80 V)')
    ax.legend()
    r.figure(fig, 'vco_kvco', 'Kvco = df/dvctrl. The PLL loop filter is sized for the value at the lock point; the '
             'spread across codes and vctrl sets the loop-bandwidth variation.')
    r.metric('Kvco at lock point', kl, 'MHz/V', 50, 300, 'trim 8, tt 27 °C 1.80 V', fmt='{:.0f}')

    # ---- 3. PVT coverage: every corner, codes 0/4/8/12/15, iref nominal and x0.6 / x1.4
    pvt = [(c, ir) for c in sk.PVT_FULL for ir in (IREF,)] + [(nom, IREF * sk.IREF_RANGE[0]), (nom, IREF * sk.IREF_RANGE[1])]  # the bias spread (bias.md)
    codes = [0, 3, 6, 9, 12, 15]
    res = sweep('pll_vco/pvt', [((c, code, ir), c, code, ir) for c, ir in pvt for code in codes], VCS_PVT)
    rows = []
    for c, ir in pvt:
        best, need = None, None
        lo = np.nanmin(res[(c, 0, ir)][1])
        hi = np.nanmax(res[(c, 15, ir)][1])
        f_mid = np.interp(0.9, res[(c, 9, ir)][0], res[(c, 9, ir)][1])
        # best code: interpolate lock vctrl across the simulated codes, pick the one nearest mid window
        for code in codes:
            v, f, _ = res[(c, code, ir)]
            lv = lock_vc(v, f)
            if not np.isnan(lv):
                margin = min(lv - VC_WIN[0], VC_WIN[1] - lv)
                if best is None or margin > best:
                    best, need = margin, code
        rows.append(dict(c=c, ir=ir, lo=lo, hi=hi, mid=f_mid, margin=best if best is not None else -1, code=need))
    fig, ax = plt.subplots(figsize=(11, 5))
    xs = np.arange(len(rows))
    for x, row in zip(xs, rows):
        col = 'tab:green' if row['margin'] >= 0.1 else 'tab:red'
        ax.vlines(x, row['lo'] / 1e6, row['hi'] / 1e6, color=col, lw=4, alpha=0.6)
        ax.plot(x, row['mid'] / 1e6, 'k_', ms=7)
    ax.axhline(240, color='tab:red', ls='--', lw=1, label='240 MHz')
    labels = [f"{row['c'][0]} {row['c'][1]}° {row['c'][2]:.2f}" + ('' if row['ir'] == IREF else f" i{row['ir'] * 1e6:.0f}u")
              for row in rows]
    ax.set_xticks(xs, labels, rotation=90, fontsize=6.5)
    worst = min(rows, key=lambda q: q['margin'])
    sk.headroom(ax, 0.4)                                       # legend row and callout above the bars
    wx = rows.index(worst)
    sk.callout_top(ax, wx, 240, f"smallest vctrl margin: {labels[wx]}\n{worst['margin']:.2f} V (trim {worst['code']})",
                   wx + 1.5 if wx < len(rows) / 2 else wx - 1.5, yt=0.86)
    ax.set(ylabel='frequency (MHz)', title='VCO coverage at every PVT corner (bar: trim 0 @ min vctrl … trim 15 @ max vctrl)')
    ax.plot([], [], 'k_', label='trim 9, vctrl 0.9 V')
    ax.vlines([], 0, 0, color='tab:green', lw=4, label='240 MHz lockable with ≥ 0.1 V vctrl margin')
    ax.legend(loc='upper center', ncol=3, fontsize=7.5)
    r.figure(fig, 'vco_pvt_coverage', 'Tuning span at all 45 process/temperature/supply corners plus ±30 % bias current (the bias generator\'s spread). '
             'Green: some trim code puts the 240 MHz lock point inside the charge-pump range with ≥ 0.1 V to spare.')
    r.metric('worst-case lock margin over PVT', worst['margin'], 'V', 0.1, None, labels[rows.index(worst)], fmt='{:.2f}')
    r.metric('corners lockable at 240 MHz', sum(q['margin'] >= 0.1 for q in rows), f'of {len(rows)}', len(rows), None,
             '45 PVT + iref ×0.6 / ×1.4', fmt='{:.0f}')
    # trim-code map
    fig, ax = plt.subplots(figsize=(8, 3.6))
    tv = [(t, v) for t in sk.TEMPS for v in sk.SUPPLIES]
    grid = np.array([[next(((q['code'] if q['code'] is not None else np.nan) for q in rows if q['c'] == (p, t, v) and q['ir'] == IREF), np.nan) for (t, v) in tv]
                     for p in sk.PROCESSES], float)
    im = ax.imshow(grid, cmap='viridis', vmin=0, vmax=15, aspect='auto')
    for (i, j), val in np.ndenumerate(grid):
        ax.text(j, i, f'{val:.0f}', ha='center', va='center', color='w' if val < 9 else 'k', fontsize=8)
    ax.set_xticks(range(len(tv)), [f'{t}°C\n{v:.2f}V' for t, v in tv], fontsize=7)
    ax.set_yticks(range(len(sk.PROCESSES)), sk.PROCESSES)
    fig.colorbar(im, ax=ax, label='trim code')
    ax.set_title('Best VCO_TRIM code for 240 MHz per corner (auto-trim result)')
    ax.grid(False)
    import json
    with open(os.path.join(r.figdir, 'trim_map.json'), 'w') as fh:
        json.dump({sk.ctag(q['c']): q['code'] for q in rows if q['ir'] == IREF}, fh, indent=1)
    r.figure(fig, 'vco_trim_map', 'The trim code (from 0/3/6/9/12/15) that centres the 240 MHz lock point in the vctrl '
             'window. The digital auto-trim must reach this spread; firmware can also set it over I²C.')

    # ---- 4. phases and duty at the lock point (tt, trim 8, vctrl = lock)
    d = sk.Deck('phases', deck(nom, 8, [round(float(vl), 3)], save=True, tstop=120e-9))
    (_, wd, log), = sk.run_decks('pll_vco/phases', [d])
    a = sk.wrdata(os.path.join(wd, 'wave.txt'))
    t = a[:, 0]
    ph = [a[:, 2 * i + 1] for i in range(5)]
    vdd = nom[2]
    edges = []
    for i in range(5):
        edges += [(x, f'ph{i}') for x in sk.crossings(t, ph[i], vdd / 2, True)]
        edges += [(x, f'~ph{i}') for x in sk.crossings(t, ph[i], vdd / 2, False)]
    edges = sorted(e for e in edges if e[0] > 60e-9)
    T = np.median(np.diff(sk.crossings(t, ph[0], vdd / 2)[-8:]))
    t0 = edges[0][0]
    pos = np.array([e[0] - t0 for e in edges[:11]])
    sp = np.diff(pos)
    err = (sp - T / 10) * 1e12
    perr = (pos[:10] - np.arange(10) * T / 10) * 1e12          # position vs ideal k*T/10
    monotonic = bool(np.all(sp > 0))
    duty = []
    for i in range(5):
        up, dn = sk.crossings(t, ph[i], vdd / 2, True), sk.crossings(t, ph[i], vdd / 2, False)
        up = up[up > 60e-9]
        dn = dn[dn > up[0]]
        n = min(len(up), len(dn), 6)
        duty.append(np.mean(dn[:n] - up[:n]) / T)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.5), gridspec_kw=dict(height_ratios=[3, 2]))
    m = (t > 60e-9) & (t < 60e-9 + 2 * T)
    for i in range(5):
        ax1.plot((t[m] - 60e-9) * 1e9, ph[i][m] + 2.1 * i, label=f'ph{i}')
    ax1.set(xlabel='time (ns)', ylabel='taps (offset 2.1 V each)', title=f'VCO taps at the lock point ({1 / T / 1e6:.1f} MHz, tt)')
    sk.headroom(ax1, 0.12)                                     # legend row above the top trace
    ax1.legend(loc='upper right', ncol=5)
    names = [e[1] for e in edges[:11]]
    lim = 0.05 * 1e12 / 240e6
    ax2.bar(np.arange(10) - 0.2, err, 0.4, color='tab:blue', label='gap − T/10')
    ax2.bar(np.arange(10) + 0.2, perr, 0.4, color=['tab:green' if abs(x) <= lim else 'tab:red' for x in perr],
            label='position − k·T/10')
    ax2.axhline(0, color='k', lw=0.8)
    sk.spec_band(ax2, -lim, lim, label=f'±0.05 UI (±{lim:.0f} ps) position spec')
    ax2.set_xticks(range(10), names[:10], fontsize=8)
    ax2.set(ylabel='error (ps)', title=f'Phase spacing and position error (ideal T/10 = {T / 10 * 1e12:.0f} ps)')
    duty_err = (np.mean(duty) - 0.5) * T * 1e12
    sk.headroom(ax2, 0.18)                                     # callout above the bars ...
    sk.headroom(ax2, 0.18, top=False)                          # ... legend row below them
    sk.callout_top(ax2, 1 - 0.2, err[1] if len(err) > 1 else 0,
                   f'alternating ±{abs(duty_err):.0f} ps: complements\ninherit the {np.mean(duty) * 100:.1f} % tap duty',
                   1.4, fs=8)
    ax2.legend(fontsize=7, loc='lower center', ncol=3)
    r.figure(fig, 'vco_phases', 'Top: the five buffered taps. Bottom: the ten rising edges (taps and complements) and '
             'how far each gap and each edge position is from ideal. The CDR needs the ten sampling points in order and '
             'within ±0.05 UI of k·T/10; the falling-edge (complement) phases carry the taps\' duty error.')
    ui = 1e12 / 240e6
    r.metric('phase position error (max |·|)', float(np.max(np.abs(perr))) / ui, 'UI', None, 0.05,
             'tt, lock point', fmt='{:.3f}', note='sampling-point error for the CDR')
    r.metric('phase spacing error (max |·|)', float(np.max(np.abs(err))), 'ps', cond='tt, lock point', fmt='{:.0f}',
             note='complements inherit the tap duty error')
    r.metric('ten phases in order', float(monotonic), '', 1, None, 'tt, lock point', fmt='{:.0f}')
    r.metric('tap duty cycle (min)', min(duty) * 100, '%', 45, 55, 'tt, lock point', fmt='{:.1f}')
    r.metric('tap duty cycle (max)', max(duty) * 100, '%', 45, 55, 'tt, lock point', fmt='{:.1f}')
    ivco = float(np.interp(vl, v8, i8))
    r.metric('supply current at lock (incl. iref)', ivco * 1e6, 'µA', None, 300, 'tt 27 °C 1.80 V', fmt='{:.0f}',
             note='budget raised from 200 µA: the ring stages are 8 units of the bias diode, so the layout\'s ring-node wiring (~22 fF) is a small part of the node C')

    # ---- 5. supply sensitivity (tt 27 C, trim 8, fixed vctrl at the lock point)
    sup = np.round(np.arange(1.60, 2.001, 0.05), 3)
    sres = sweep('pll_vco/supply', [((v,), ('tt', 27, float(v)), 8, IREF) for v in sup])
    fs = np.array([np.interp(vl, *sres[(v,)][:2]) for v in sup])
    sens = np.gradient(fs, sup)[np.argmin(abs(sup - 1.8))] / np.interp(1.8, sup, fs) / (1 / 1.8)
    fig, ax = plt.subplots()
    ax.plot(sup, fs / 1e6, 'o-')
    sk.annotate(ax, 1.8, np.interp(1.8, sup, fs) / 1e6, f'(df/f)/(dV/V) = {sens:.2f}', dx=20, dy=-40)
    ax.axvspan(1.62, 1.98, color='tab:green', alpha=0.08, label='supply spec 1.62–1.98 V')
    ax.set(xlabel='VDD (V)', ylabel='frequency (MHz)', title=f'VCO supply sensitivity (tt, 27 °C, trim 8, vctrl {vl:.2f} V)')
    ax.legend()
    r.figure(fig, 'vco_supply', 'Frequency vs. supply with control fixed. Supply ripple turns into jitter through this '
             'slope, so it sets how quiet the VCO\'s supply must be.')
    r.metric('normalised supply sensitivity', sens, '', -1.5, 1.5, 'tt 27 °C, around 1.80 V', fmt='{:.2f}')

    # ---- 6. disabled
    d = sk.Deck('off', deck(nom, 8, [0.9], en=False))
    (_, wd, log), = sk.run_decks('pll_vco/off', [d])
    row = sk.results(log)[0]
    off_ok = np.isnan(freq(row))
    r.metric('en = 0 stops the ring', float(off_ok), '', 1, None, 'tt', fmt='{:.0f}')
    r.metric('supply current, en = 0 (excl. iref)', (-row['ivd'] - IREF) * 1e6, 'µA', None, 1.0, 'tt 27 °C', fmt='{:.2f}')

    r.text('### Notes\n'
           '- Ideal 10 µA `iref`; the bias generator\'s spread (7–13 µA, bias.md) is covered by the ±30 % columns of the coverage plot.\n'
           '- Phase outputs are loaded with 5 fF each; layout parasitics will lower all frequencies '
           '(re-run with `--pex` once the layout exists).\n'
           '- Rising-edge order for the CDR: ph0, ~ph1, ph2, ~ph3, ph4, ~ph0, ph1, ~ph2, ph3, ~ph4.')
