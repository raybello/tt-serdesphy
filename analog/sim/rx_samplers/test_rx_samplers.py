"""CDR phase samplers (rx_samplers): effective sampling instant of each of the ten phases.

Ideal 240 MHz taps ph0..ph4 (as the VCO buffers drive them, rising at 0, 6, 2, 8, 4 tenths of T); a single
data edge at time td; each flop's output after the cycle shows whether td came before its sampling instant.
Sweeping td finds every phase's sampling instant (clock path + flop aperture); its spacing is the CDR's
real sampling grid. The VCO's own phase error (pll_vco) adds to this.
"""
import numpy as np

import simkit as sk

TITLE = 'CDR phase samplers (rx_samplers)'
SUMMARY = ('Ten `dfxtp_1` flip-flops sample the limiting amplifier output on the PLL\'s ten phases; the complements '
           'of the five VCO taps come from std-cell inverters. The test finds each flop\'s effective sampling '
           'instant by sweeping a data edge across the period, giving the CDR\'s actual sampling grid. Schematic: '
           '[`analog/xschem/rx_samplers.sch`](../../analog/xschem/rx_samplers.sch), generator '
           '[`serdes_cdr.py`](../../analog/xschem/gen/serdes_cdr.py).')

T = 1 / 240e6
T0 = 3 * T                        # the measured cycle starts here (ph0 rising): ideal taps, two inverters and a
                                  # flop settle in one cycle (was 10 T: 3x the simulated time for the same result)
RES = 4e-12                       # sampling-instant resolution (the bisection stops when every bracket is this narrow)
TAP_RISE = {0: 0, 1: 6, 2: 2, 3: 8, 4: 4}         # tenths of T
INVERTED = [False, True, False, True, False, True, False, True, False, True]
TAP_OF = [0, 1, 2, 3, 4, 0, 1, 2, 3, 4]
CORNERS = sk.corners([sk.NOMINAL, ('ss', 85, 1.62), ('ff', -40, 1.98)] if not sk.PEX else [sk.NOMINAL])   # (extracted: ~10x slower)


def deck(corner, td):
    p, temp, vdd = corner
    taps = '\n'.join(
        f'Vp{i} ph{i} 0 pulse(0 {vdd} {TAP_RISE[i] * T / 10:.6e} 60p 60p {T / 2 - 60e-12:.6e} {T:.6e})' for i in range(5))
    return f"""* rx_samplers aperture {sk.clabel(corner)} td={td:.4e}
{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{sk.netlist('rx_samplers')}
.temp {temp}
VD VDD 0 {vdd}
{taps}
Vdat d 0 pwl(0 0 {td:.6e} 0 {td + 40e-12:.6e} {vdd})
{sk.inst('X1', 'rx_samplers', VSS='0')}
.options method=gear
.control
tran 5p {T0 + 1.6 * T:.6e}
{chr(10).join(f'meas tran q{k} find v(s{k}) at={T0 + (k / 10 + 0.5) * T:.6e}' for k in range(10))}
echo RESULT td {td:.6e} {' '.join(f's{k} $&q{k}' for k in range(10))}
.endc
.end
"""


def captured(row, k, vdd):
    return row[f's{k}'] > vdd / 2


def sweep(corner, tds, tag=''):
    runs = sk.run_decks(f'rx_samplers/{sk.ctag(corner)}{tag and "/" + tag}',
                        [sk.Deck(f'td{i}', deck(corner, td), td) for i, td in enumerate(tds)])
    return {d.tag: sk.results(log)[0] for d, wd, log in runs}


def instants(corner):
    """Sampling instant of each phase (s after T0): a bisection per flop, all ten at once.

    Each flop's output is read half a period after its own edge in the measured cycle [T0, T0 + T) (before its
    next edge); with the data stepping high at td it reads 1 iff td was before that edge's sampling instant, so
    'captured' is monotonic in td on [T0 - 0.15 T, read time]. Every round simulates one td per unresolved flop
    (its bracket's middle) and every deck's ten outputs narrow all ten brackets. The instant is the latest
    captured td, to RES (as the old 50 ps coarse + 4 ps fine sweep: ~290 decks per corner, now ~10 rounds)."""
    vdd = corner[2]
    lo = {k: T0 - 0.15 * T for k in range(10)}                       # captured
    hi = {k: T0 + (k / 10 + 0.5) * T for k in range(10)}            # the read time: not captured
    rnd = 0
    while any(hi[k] - lo[k] > RES for k in range(10)):
        tds = sorted({round((lo[k] + hi[k]) / 2, 13) for k in range(10) if hi[k] - lo[k] > RES})
        res = sweep(corner, tds, tag=f'r{rnd}')
        for td in tds:
            row = res[td]
            for k in range(10):
                if lo[k] < td < hi[k]:
                    if captured(row, k, vdd):
                        lo[k] = td
                    else:
                        hi[k] = td
        rnd += 1
    return {k: lo[k] - T0 for k in range(10)}


def run(r):
    plt = sk.style()
    inst = {c: instants(c) for c in CORNERS}
    ui = T
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9, 7))
    for i, c in enumerate(CORNERS):
        t = np.array([inst[c][k] for k in range(10)])
        a1.plot(range(10), t * 1e12, 'o-', color=f'C{i}', label=sk.clabel(c))
        err = t - (np.arange(10) * ui / 10)
        err -= np.nanmean(err)                                  # common delay removed
        a2.plot(range(10), err / ui, 'o-', color=f'C{i}', label=sk.clabel(c))
        if c == sk.NOMINAL:
            delay = np.nanmean(t - np.arange(10) * ui / 10)
            sk.annotate(a1, 0, t[0] * 1e12, f'common delay {delay * 1e12:.0f} ps\n(clock buffers + flop)', dx=30, dy=40)
    a1.plot(range(10), np.arange(10) * ui / 10 * 1e12, 'k--', lw=1, label='ideal k·T/10')
    a1.set(ylabel='sampling instant after PH0 tap edge (ps)', title='Effective sampling instant of each phase')
    a1.legend(fontsize=7)
    sk.spec_band(a2, -0.025, 0.025, label='±0.025 UI')
    for k in range(10):
        if INVERTED[k]:
            a2.axvspan(k - 0.4, k + 0.4, color='tab:purple', alpha=0.05)
    sk.headroom(a2, 0.14)                                       # room for the note above the band ...
    sk.headroom(a2, 0.14, top=False)                            # ... and the legend below it
    a2.text(0.01, 0.985, 'shaded: complement phases (one more inverter)', transform=a2.transAxes, va='top',
            fontsize=7, color='tab:purple')
    a2.set(xlabel='phase k', ylabel='error vs k·T/10 (UI,\ncommon delay removed)', xticks=range(10))
    a2.legend(fontsize=7, loc='lower center', ncol=4)
    r.figure(fig, 'samplers_instants', 'Top: when each flip-flop actually samples, relative to the PH0 tap edge. Bottom: '
             'deviation from an even T/10 grid after removing the common clock-path delay. Complement phases run '
             'one inverter late; that and the VCO\'s own phase error (pll_vco) make up the CDR\'s sampling-grid error.',
             headline=True)
    for c in CORNERS:
        t = np.array([inst[c][k] for k in range(10)])
        err = t - np.arange(10) * ui / 10
        err -= np.nanmean(err)
        r.metric(f'sampling-grid error max |·|, {c[0]}', float(np.nanmax(np.abs(err)) / ui), 'UI', None, 0.05,
                 sk.clabel(c), fmt='{:.3f}')
        r.metric(f'phases in order, {c[0]}', float(np.all(np.diff(t) > 0)), '', 1, None, sk.clabel(c), fmt='{:.0f}')
    tt = np.array([inst[sk.NOMINAL][k] for k in range(10)])
    skew = np.nanmean([tt[k] - k * ui / 10 for k in range(10) if INVERTED[k]]) - \
        np.nanmean([tt[k] - k * ui / 10 for k in range(10) if not INVERTED[k]])
    r.metric('complement vs true phase skew', skew * 1e12, 'ps', cond='tt', fmt='{:.0f}')
    r.metric('common clock-to-sample delay', float(np.nanmean(tt - np.arange(10) * ui / 10)) * 1e12, 'ps', cond='tt',
             fmt='{:.0f}')
    r.text('### Notes\n- Phases are ideal here; the VCO\'s measured phase-position error (0.028 UI, from its 52.8 % tap duty) '
           'adds to the grid error above.\n- The common delay only shifts the whole grid; the CDR picks the phase, so '
           'it does not matter.')
