"""RX limiting amplifier (rx_la): small-signal gain/bandwidth, sensitivity and jitter at 240 Mbps, corners."""
import os

import numpy as np

import simkit as sk

TITLE = 'RX limiting amplifier (rx_la)'
SUMMARY = ('AC-coupled three-stage NMOS differential-pair limiting amplifier (stages derived from ook-asic-radio\'s '
           '`amp_dp`), DC offset cancellation from the output back to stage 1, and a CML-to-CMOS converter '
           'feeding the CDR phase samplers. Input: RXP/RXN through the TT pad path, with the 100 Ω termination '
           'on the board. Schematic: [`analog/xschem/rx_la.sch`](../../analog/xschem/rx_la.sch), generator '
           '[`serdes_rx.py`](../../analog/xschem/gen/serdes_rx.py).')

UI = 1 / 240e6
NBITS = 48
T0 = 100e-9          # let the offset loop and coupling settle before the data
CM = 1.4
AMPS = [5e-3, 10e-3, 25e-3, 50e-3, 200e-3, 800e-3]


def head(corner, iref=10e-6):
    p, temp, vdd = corner
    return f"""{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{sk.netlist('rx_la')}
{sk.netlist('pad_model')}
.temp {temp}
VD VDD 0 {vdd}
Ir VDD iref {iref:g}
Ven en 0 {vdd}
{sk.inst('Xpp', 'pad_model', pin='pinp', mod='inp', VGND='0')}
{sk.inst('Xpn', 'pad_model', pin='pinn', mod='inn', VGND='0')}
{sk.inst('X1', 'rx_la', VSS='0')}
Cout out 0 10f
"""


def band_edges(f, g, level):
    """(f_L, f_H): where the gain crosses level (dB), interpolated in log f between the sweep's points (20 per
    decade: reading the nearest point instead quantises the edges to 12 % steps)."""
    band = np.where(g >= level)[0]
    i0, i1 = band[0], band[-1]
    lf = np.log10(f)
    fl = f[i0] if i0 == 0 else 10 ** np.interp(level, [g[i0 - 1], g[i0]], [lf[i0 - 1], lf[i0]])
    fh = f[i1] if i1 == len(f) - 1 else 10 ** np.interp(level, [g[i1 + 1], g[i1]], [lf[i1 + 1], lf[i1]])
    return fl, fh


def ac_deck(corner, iref=10e-6):
    return f"""* rx_la ac
{head(corner, iref)}
Vp pinp 0 dc {CM} ac 0.5
Vn pinn 0 dc {CM} ac -0.5
.control
op
ac dec 20 100k 5g
wrdata ac.txt vdb(x1.o3p,x1.o3n)
.endc
.end
"""


def tr_deck(corner, amp, iref=10e-6):
    chips = sk.manchester(sk.prbs7(NBITS))
    tstop = T0 + len(chips) * UI
    vp = sk.pwl(chips, UI, 150e-12, CM - amp / 4, CM + amp / 4, T0)
    vn = sk.pwl(chips, UI, 150e-12, CM + amp / 4, CM - amp / 4, T0)
    return f"""* rx_la transient {amp * 1e3:g} mV pp diff
{head(corner, iref)}
* board: 25 ohm source per side (50 ohm line into the 100 ohm board termination)
Vp sp 0 {vp}
Vn sn 0 {vn}
Rsp sp pinp 25
Rsn sn pinn 25
.options method=gear
.control
tran 20p {tstop:g}
meas tran ivd avg i(VD) from={T0:g} to={tstop:g}
echo RESULT ivd $&ivd
wrdata w.txt v(out) v(pinp,pinn)
.endc
.end
""", chips


def check(wd, chips, vdd):
    """Chip errors and edge jitter (TIE) of the CMOS output vs. the ideal chip grid (after the best delay)."""
    a = sk.wrdata(os.path.join(wd, 'w.txt'))
    t, out = a[:, 0], a[:, 1]
    edges = np.concatenate([sk.crossings(t, out, vdd / 2, True), sk.crossings(t, out, vdd / 2, False)])
    edges = np.sort(edges[edges > T0 + 4 * UI])
    if len(edges) < 10:
        return len(chips), np.nan, np.nan, np.nan
    # ideal edges: chip boundaries where the stream changes
    ideal = np.array([T0 + k * UI for k in range(1, len(chips)) if chips[k] != chips[k - 1]])
    best = None
    for dly in np.arange(0, 3 * UI, 10e-12):
        dt = edges[:, None] - (ideal[None, :] + dly)
        res = dt[np.arange(len(edges)), np.argmin(np.abs(dt), axis=1)]
        score = np.mean(np.abs(res))
        if best is None or score < best[0]:
            best = (score, dly, res)
    _, dly, res = best
    # chip errors: sample the output at chip centres (shifted by the delay)
    errs = 0
    for k in range(6, len(chips) - 2):
        tc = T0 + (k + 0.5) * UI + dly
        v = np.interp(tc, t, out)
        errs += int((v > vdd / 2) != bool(chips[k]))
    return errs, dly, np.std(res), np.ptp(res)


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    # ---- AC
    runs = sk.run_decks('rx_la/ac', [sk.Deck(sk.ctag(c), ac_deck(c), c) for c in sk.PVT_EDGES])
    fig, ax = plt.subplots()
    gains, bws, fls = [], [], []
    for d, wd, _ in runs:
        a = sk.wrdata(os.path.join(wd, 'ac.txt'))
        f, g = a[:, 0], a[:, 1]
        gm = g.max()
        fl, fh = band_edges(f, g, gm - 3)
        gains.append(gm); bws.append(fh); fls.append(fl)
        is_nom = d.tag == nom
        ax.semilogx(f, g, color='tab:red' if is_nom else 'tab:gray', lw=1.6 if is_nom else 0.6, alpha=1 if is_nom else 0.5,
                    label='tt 27 °C 1.80 V' if is_nom else None)
        if is_nom:
            sk.annotate(ax, fh, gm - 3, f'f_H {fh / 1e6:.0f} MHz', dx=10, dy=20, color='tab:red')
            sk.annotate(ax, fl, gm - 3, f'f_L {fl / 1e6:.1f} MHz', dx=-25, dy=20, color='tab:red')
            sk.annotate(ax, np.sqrt(fl * fh), gm, f'{gm:.1f} dB', dx=0, dy=15, color='tab:red')
    ax.plot([], [], color='tab:gray', lw=0.6, label='other corners')
    ax.axvspan(30e6, 240e6, color='tab:blue', alpha=0.06, label='Manchester spectrum (240 Mchip/s)')
    ax.set(xlabel='frequency (Hz)', ylabel='gain to the last stage (dB)', ylim=(0, 60),
           title='Limiting amplifier small-signal gain (incl. pad path)')
    ax.legend(fontsize=7)
    r.figure(fig, 'la_ac', 'Differential gain from the pins to the last stage output at every corner. The pass band '
             'must cover the Manchester spectrum; the low corner comes from the AC coupling and the offset loop.')
    r.metric('mid-band gain (min over corners)', min(gains), 'dB', 35, None, f'{len(gains)} corners', fmt='{:.1f}')
    r.metric('upper −3 dB frequency (min over corners)', min(bws) / 1e6, 'MHz', 300, None, f'{len(bws)} corners', fmt='{:.0f}')
    r.metric('lower −3 dB frequency (max over corners)', max(fls) / 1e6, 'MHz', None, 15, f'{len(fls)} corners', fmt='{:.2f}')

    # ---- sensitivity / jitter vs amplitude (tt) and at 25 mV over corners
    decks = []
    for amp in AMPS:
        txt, chips = tr_deck(nom, amp)
        decks.append(sk.Deck(f'a{amp * 1e3:g}', txt, (nom, amp)))
    for c in sk.PVT_EDGES:
        if c != nom:
            txt, chips = tr_deck(c, 25e-3)
            decks.append(sk.Deck(f'{sk.ctag(c)}_25', txt, (c, 25e-3)))
    runs = sk.run_decks('rx_la/tran', decks)
    res = {}
    for d, wd, log in runs:
        res[d.tag] = (*check(wd, chips, d.tag[0][2]), -sk.results(log)[0]['ivd'], wd)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.4))
    amps = np.array(AMPS) * 1e3
    errs = [res[(nom, a)][0] for a in AMPS]
    jpp = [res[(nom, a)][3] / UI for a in AMPS]
    jrms = [res[(nom, a)][2] / UI for a in AMPS]
    a1.semilogx(amps, jpp, 'o-', label='edge jitter p-p')
    a1.semilogx(amps, jrms, 's-', label='edge jitter RMS')
    for x, e, jp in zip(amps, errs, jpp):                     # above each p-p marker, clear of the RMS curve
        a1.annotate(f'{e} err', (x, jp), xytext=(0, 7), textcoords='offset points', ha='center', va='bottom',
                    fontsize=7, color='tab:red' if e else 'tab:green')
    a1.axvline(25, color='tab:red', ls='--', lw=1, label='25 mV sensitivity target')
    a1.set(xlabel='input amplitude (mV p-p differential)', ylabel='UI', title='Output edge jitter vs. input (tt)')
    a1.legend(fontsize=7)
    wd = res[(nom, 25e-3)][5]
    a = sk.wrdata(os.path.join(wd, 'w.txt'))
    m = (a[:, 0] > T0 + 10 * UI) & (a[:, 0] < T0 + 30 * UI)
    a2.plot((a[m, 0] - T0) * 1e9, a[m, 3] * 1e3 * 20 + 0.9e3, lw=0.8, label='input ×20 (mV, offset)')
    a2.plot((a[m, 0] - T0) * 1e9, a[m, 1] * 1e3, lw=1.2, label='out (mV)')
    a2.set(xlabel='time (ns)', ylabel='mV', title='25 mV p-p input → CMOS output (tt)')
    a2.legend(fontsize=7, loc='upper center', bbox_to_anchor=(0.5, -0.16), ncol=2)     # below, off the waveforms
    r.figure(fig, 'la_sensitivity', 'Left: chip errors (labels) and output edge jitter for Manchester PRBS-7 at 240 Mbps '
             'at several input amplitudes. Right: the waveform at the 25 mV sensitivity target.', headline=True)
    r.metric('chip errors at 25 mV p-p', res[(nom, 25e-3)][0], '', None, 0, 'tt, 92 chips', fmt='{:.0f}')
    r.metric('edge jitter p-p at 25 mV', res[(nom, 25e-3)][3] / UI, 'UI', None, 0.2, 'tt', fmt='{:.3f}')
    r.metric('edge jitter p-p at 800 mV', res[(nom, 0.8)][3] / UI, 'UI', None, 0.2, 'tt', fmt='{:.3f}')
    r.metric('latency pin → out', res[(nom, 0.2)][1] * 1e9, 'ns', cond='tt, 200 mV', fmt='{:.2f}')
    r.metric('supply current', res[(nom, 0.2)][4] * 1e3, 'mA', None, 3, 'tt, incl. iref', fmt='{:.2f}')
    smin = min((q for q, a in zip(amps, AMPS) if res[(nom, a)][0] == 0), default=np.nan)
    r.metric('smallest error-free input', smin, 'mV p-p', None, 25, 'tt', fmt='{:.0f}')
    worst = max((res[(c, 25e-3)] for c in sk.PVT_EDGES), key=lambda q: (q[0], q[3]))
    r.metric('chip errors at 25 mV, worst corner', worst[0], '', None, 0, f'{len(sk.PVT_EDGES)} corners', fmt='{:.0f}')
    r.metric('edge jitter p-p at 25 mV, worst corner', worst[3] / UI, 'UI', None, 0.25, f'{len(sk.PVT_EDGES)} corners',
             fmt='{:.3f}')

    # ---- bias current range (serdes_bias over PVT): gain and sensitivity at both ends, tt
    irefs = [10e-6 * k for k in sk.IREF_RANGE]
    runs = sk.run_decks('rx_la/iref_ac', [sk.Deck(f'i{ir * 1e6:g}', ac_deck(nom, ir), ir) for ir in irefs])
    for d, wd, _ in runs:
        a = sk.wrdata(os.path.join(wd, 'ac.txt'))
        f, g = a[:, 0], a[:, 1]
        lab = f'iref {d.tag * 1e6:.0f} µA (bias ×{d.tag / 10e-6:.1f})'
        r.metric(f'mid-band gain, {lab}', g.max(), 'dB', 35, None, 'tt', fmt='{:.1f}')
        r.metric(f'upper −3 dB frequency, {lab}', band_edges(f, g, g.max() - 3)[1] / 1e6, 'MHz', 300, None, 'tt',
                 fmt='{:.0f}')
    decks = []
    for ir in irefs:
        txt, chips = tr_deck(nom, 25e-3, ir)
        decks.append(sk.Deck(f'i{ir * 1e6:g}', txt, ir))
    for d, wd, log in sk.run_decks('rx_la/iref_tran', decks):
        e = check(wd, chips, nom[2])
        lab = f'iref {d.tag * 1e6:.0f} µA (bias ×{d.tag / 10e-6:.1f})'
        r.metric(f'chip errors at 25 mV, {lab}', e[0], '', None, 0, 'tt', fmt='{:.0f}')
        r.metric(f'edge jitter p-p at 25 mV, {lab}', e[3] / UI, 'UI', None, 0.25, 'tt', fmt='{:.3f}')
