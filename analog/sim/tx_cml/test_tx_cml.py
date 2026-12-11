"""TX CML driver (tx_cml): eyes through the TT analog pad path and a short board link, swing codes, corners."""
import os

import numpy as np

import simkit as sk

TITLE = 'TX CML driver (tx_cml)'
SUMMARY = ('CML output stage for TXP/TXN on `ua[0]`/`ua[1]`: NMOS differential pair switched rail-to-rail by '
           'std-cell pre-drivers, poly load resistors to VDDPWR as back-termination, programmable tail current '
           '(`TX_SWING`: 4.0 / 5.3 / 6.7 / 8.0 mA). The link model is the TT analog pad path at both ends '
           '([`pad_model`](../../analog/xschem/pad_model.sch) from ook-asic-radio: 3.3 V transmission gate, 50 Ω, '
           '5 pF, 1 nH), 5 cm of 50 Ω line, a 100 Ω differential termination on the board at the receiver\'s pins, '
           'and the receiver\'s high-impedance input behind its own pad path. Schematic: '
           '[`analog/xschem/tx_cml.sch`](../../analog/xschem/tx_cml.sch), generator '
           '[`serdes_tx.py`](../../analog/xschem/gen/serdes_tx.py).')

UI = 1 / 240e6
NBITS = 64
T0 = 20e-9
CODES = {0: (0, 0), 1: (1, 0), 2: (0, 1), 3: (1, 1)}


def deck(corner, code, en=True, iref=10e-6):
    p, temp, vdd = corner
    chips = sk.manchester(sk.prbs7(NBITS))
    tstop = T0 + len(chips) * UI
    # disabled: the serializer stops too, so the data inputs are static (no pre-driver switching)
    d = sk.pwl(chips, UI, 80e-12, 0, vdd, T0) if en else '0'
    db = sk.pwl([1 - c for c in chips], UI, 80e-12, 0, vdd, T0) if en else f'{vdd}'
    s0, s1 = CODES[code]
    link = link_text()
    return f"""* tx_cml link {sk.clabel(corner)} code {code}
{sk.MODELS.format(corner=p)}
{sk.STDCELLS}
{sk.netlist('tx_cml')}
{sk.netlist('pad_model')}
.temp {temp}
VD VDD 0 {vdd}
Ir VDD iref {iref:g}
Vdat d 0 {d}
Vdatb db 0 {db}
Ven en 0 {vdd if en else 0}
Vs0 sw0 0 {vdd * s0}
Vs1 sw1 0 {vdd * s1}
{sk.inst('X1', 'tx_cml', VSS='0')}
{link if en else '* disabled check: driver alone (the TT pad model\'s ESD clamps leak ~20 uA at 1.8 V)' + chr(10) + 'Cop outp 0 1p' + chr(10) + 'Con outn 0 1p'}
.options method=gear
.control
tran 10p {tstop:g}
meas tran ivd avg i(VD) from={T0:g} to={tstop:g}
echo RESULT ivd $&ivd
wrdata w.txt {'v(rxp,rxn) v(tpp,tpn) v(outp,outn)' if en else 'v(outp,outn)'}
.endc
.end
"""


# the three link nodes in every waveform plot: distinct colours (they survive the docs' palette quantisation) and
# line styles (identity not by colour alone)
NODE_STYLE = {'core': ('#1d4f91', ':'), 'pin': ('#e8590c', '--'), 'rx': ('#2b8a3e', '-')}


def link_text():
    """TX pads -> 5 cm line -> 100 ohm board termination -> RX pads -> high-Z RX input."""
    return f"""* TX pads, 5 cm of 50 ohm line per side, RX pads, 100 ohm differential termination (CM decoupled)
{sk.inst('Xpp', 'pad_model', pin='tpp', mod='outp', VGND='0')}
{sk.inst('Xpn', 'pad_model', pin='tpn', mod='outn', VGND='0')}
Tp tpp 0 rpp 0 Z0=50 TD=0.3n
Tn tpn 0 rpn 0 Z0=50 TD=0.3n
* 100 ohm differential termination on the board at the RX pins (a termination inside the RX chip would
* sit behind its own ~125 ohm pad path); the RX core input is high impedance (LA gates + bias network)
Rterm rpp rpn 100
{sk.inst('Xrp', 'pad_model', pin='rpp', mod='rxp', VGND='0')}
{sk.inst('Xrn', 'pad_model', pin='rpn', mod='rxn', VGND='0')}
Cip rxp 0 0.5p
Cin rxn 0 0.5p
Rbias rxp rxn 20k
"""


def chip_stream():
    return sk.manchester(sk.prbs7(NBITS))


def edge_metrics(t, v, chips=None, ui=UI, t0=T0, skip=8):
    """Post-edge behaviour of a differential NRZ chip stream v(t) (chips: the transmitted chips).

    Each edge is located at its zero crossing (the link delay: the median offset from the ideal chip
    boundaries). The settled level L is the median |v| 1.75 UI after the crossing of the two-chip runs. Per edge
    (sign s, run of n = 1 or 2 chips): overshoot max(s v) / L - 1; undershoot (L - min(s v)) / L after the
    first peak (up to 0.2 UI before the next edge); ripple p-p of s v in the 0.3-0.7 UI sampling window of each chip of the run, / L; settling time
    to +-5 % of L (two-chip runs: time from the crossing to the last excursion outside the band before 1.8 UI). The ringing
    frequency comes from the edge-averaged step (two-chip runs, sign-folded): half the inverse of the
    median spacing of its residual's extrema (> 3 % of L) after the edge. Worst over edges, except the step average."""
    chips = chips if chips is not None else chip_stream()
    ideal, sign, run = [], [], []
    for k in range(skip, len(chips) - 2):
        if chips[k] != chips[k - 1]:
            n = 2 if chips[k + 1] == chips[k] else 1
            ideal.append(t0 + k * ui)
            sign.append(1 if chips[k] else -1)
            run.append(n)
    ideal, sign, run = np.array(ideal), np.array(sign), np.array(run)
    cr = np.sort(np.concatenate([sk.crossings(t, v, 0.0, True), sk.crossings(t, v, 0.0, False)]))
    near = cr[np.argmin(np.abs(cr[None, :] - ideal[:, None] - 0.25 * ui), axis=1)] - ideal
    delay = float(np.median(near))

    def sv(a, b, s, n=400):
        tt = np.linspace(a, b, n)
        return tt, s * np.interp(tt, t, v)

    two = run == 2
    L = float(np.median([s * np.interp(te + delay + 1.75 * ui, t, v) for te, s in zip(ideal[two], sign[two])]))
    ov, un, rp, st, dp = [], [], [], [], []
    for te, s, n in zip(ideal, sign, run):
        a = te + delay
        tt, y = sv(a, a + n * ui, s)
        ov.append(y.max() / L - 1)
        kp = int(np.argmax(y[: len(y) // n]))
        tail = y[kp:int(len(y) * (n - 0.2) / n)]
        un.append((L - tail.min()) / L if len(tail) else 0.0)
        for c in range(n):
            _, w = sv(a + (c + 0.3) * ui, a + (c + 0.7) * ui, s, 100)
            rp.append((w.max() - w.min()) / L)
        # dip: the deepest fall below the running maximum from the crossing to 0.7 UI (non-monotonic
        # settling: ringing / a reflection; a slow but monotonic edge scores 0)
        _, w = sv(a, a + 0.7 * ui, s, 300)
        dp.append(float(np.max(np.maximum.accumulate(w) - w)) / L)
        if n == 2:
            out = np.where((np.abs(y - L) > 0.05 * L) & (tt < a + 1.8 * ui))[0]
            st.append(tt[out[-1]] - a if len(out) else 0.0)
    # edge-averaged step (two-chip runs), its residual after the first 0.15 UI -> ringing frequency
    tau = np.linspace(0, 2 * ui, 800)
    avg = np.mean([s * np.interp(te + delay + tau, t, v) for te, s in zip(ideal[two], sign[two])], axis=0)
    # ringing frequency: from the spacing of the residual's successive extrema after the first 0.1 UI
    m = (tau > 0.1 * ui) & (tau < 1.8 * ui)
    r = avg[m] - L
    r = np.convolve(r, np.ones(5) / 5, mode='same')
    d = np.diff(r)
    ext = np.where(np.sign(d[1:]) != np.sign(d[:-1]))[0] + 1
    ext = ext[(ext > 2) & (ext < len(r) - 3)]
    big = ext[np.abs(r[ext]) > 0.03 * L]
    fring = float(1 / (2 * np.median(np.diff(tau[m][big])))) if len(big) > 2 else float('nan')
    return dict(level=L, delay=delay, overshoot=max(ov), undershoot=max(un), ripple=max(rp),
                ripple_med=float(np.median(rp)), dip=max(dp), dip_med=float(np.median(dp)), settle=max(st), fring=fring, tau=tau, step=avg)


def eye_window(g, tr, ctr=None, half=0.2, thr=0.0):
    """Vertical opening guaranteed over a +-half UI sampling window: the best window position's smallest
    opening (the window slides over the eye; with a mid-UI dip the best single phase can sit at one end of
    the eye, so the window is not centred on it)."""
    op = np.empty(len(g))
    for j in range(len(g)):
        col = tr[:, j]
        hi, lo = col[col > thr], col[col <= thr]
        op[j] = (hi.min() - lo.max()) if len(hi) and len(lo) else -np.inf
    n = int(round(half / (g[1] - g[0])))
    best = -np.inf
    for j in range(n, len(g) - n):
        best = max(best, op[j - n:j + n + 1].min())
    return float(max(best, 0.0))


def link_metrics(path):
    """All link numbers of one run's w.txt: far-end eye (best phase / +-0.2 UI window / width) and the
    post-edge metrics at the RX core (col 1), the TX pin (col 3) and the driver core (col 5)."""
    a = sk.wrdata(path)
    t = a[:, 0]
    g, tr, h, w, ctr = sk.eye(t, a[:, 1], UI, T0 + 8 * UI)
    out = dict(eye_h=h, eye_w=w, eye_win=eye_window(g, tr, ctr), rx=edge_metrics(t, a[:, 1]))
    if a.shape[1] > 3:
        out['pin'] = edge_metrics(t, a[:, 3])
        out['core'] = edge_metrics(t, a[:, 5])
    return out


def run(r):
    plt = sk.style()
    nom = sk.NOMINAL
    runs = sk.run_decks('tx_cml/codes', [sk.Deck(f'code{c}', deck(nom, c), c) for c in CODES])
    eyes = {}
    for d, wd, log in runs:
        a = sk.wrdata(os.path.join(wd, 'w.txt'))
        ivd = -sk.results(log)[0]['ivd']
        far = sk.eye(a[:, 0], a[:, 1], UI, T0 + 8 * UI)
        pin = sk.eye(a[:, 0], a[:, 3], UI, T0 + 8 * UI)
        swing = np.percentile(a[a[:, 0] > T0, 1], 98) - np.percentile(a[a[:, 0] > T0, 1], 2)
        eyes[d.tag] = (far, pin, swing, ivd)
    fig, axs = plt.subplots(2, 2, figsize=(11, 7.5), sharex=True, sharey=True)
    for c, ax in zip(CODES, axs.flat):
        (g, tr, h, w, ctr), _, swing, ivd = eyes[c]
        for row in tr:
            ax.plot(g, row * 1e3, color='tab:blue', alpha=0.08, lw=0.7)
        ax.axvline(ctr, color='tab:red', ls=':', lw=1)
        ax.annotate('', xy=(ctr, h / 2 * 1e3), xytext=(ctr, -h / 2 * 1e3),
                    arrowprops=dict(arrowstyle='<->', color='tab:red'))
        ax.text(ctr - 0.04, 0, f'height {h * 1e3:.0f} mV\nwidth {w:.2f} UI', color='tab:red', fontsize=8, va='center',
                ha='right', zorder=10, bbox=dict(boxstyle='round,pad=0.2', fc='white', ec='none', alpha=0.85))
        ax.set_title(f'TX_SWING {c}: tail {4 + 1.333 * c:.1f} mA, {ivd * 1e3:.1f} mA total', fontsize=10)
        ax.set(xlabel='time (UI)' if c >= 2 else '', ylabel='RXP − RXN at receiver (mV)' if c % 2 == 0 else '')
    fig.suptitle('Far-end eye at 240 Mbps (PRBS-7 Manchester, tt): TX pads → 5 cm line → 100 Ω at RX pins → RX pads', fontsize=11)
    r.figure(fig, 'tx_eyes', 'Differential eye at the receiving chip\'s core node for each swing code, after both TT '
             'pad paths and the board line. The red arrow marks the vertical opening at the best sampling phase.',
             headline=True)
    for c in CODES:
        (_, _, h, w, _), (_, _, hp, wp, _), swing, ivd = eyes[c]
        r.metric(f'far-end eye height, TX_SWING {c}', h * 1e3, 'mV', 100 if c == 2 else None, None, 'tt', fmt='{:.0f}')
        r.metric(f'far-end swing (p-p, diff), TX_SWING {c}', swing * 1e3, 'mV', cond='tt', fmt='{:.0f}')
        r.metric(f'supply current, TX_SWING {c}', ivd * 1e3, 'mA', None, 10, 'tt', fmt='{:.2f}')
    r.metric('far-end eye width, TX_SWING 2', eyes[2][0][3], 'UI', 0.75, None, 'tt', fmt='{:.2f}')
    r.metric('eye height at the TX pin, TX_SWING 2', eyes[2][1][2] * 1e3, 'mV', cond='tt', fmt='{:.0f}')

    # ---- post-edge settling at the receiver core, code 2 (edge_metrics: the TT pad paths reflect at both ends)
    wd2 = dict((d.tag, wd) for d, wd, _ in runs)[2]
    lm = link_metrics(os.path.join(wd2, 'w.txt'))
    rx = lm['rx']
    r.metric('far-end eye height over a ±0.2 UI window, TX_SWING 2', lm['eye_win'] * 1e3, 'mV', 100, None, 'tt',
             fmt='{:.0f}')
    r.metric('RX-core dip after an edge (ringing), TX_SWING 2', rx['dip'] * 100, '% of settled', None, 10, 'tt',
             fmt='{:.1f}')
    r.metric('RX-core overshoot after an edge, TX_SWING 2', rx['overshoot'] * 100, '% of settled', cond='tt', fmt='{:.1f}')
    r.metric('RX-core undershoot after the first peak, TX_SWING 2', rx['undershoot'] * 100, '% of settled', cond='tt',
             fmt='{:.1f}')
    r.metric('RX-core p-p in the 0.3–0.7 UI window, TX_SWING 2', rx['ripple'] * 100, '% of settled', cond='tt',
             fmt='{:.1f}')
    r.metric('RX-core settling to ±5 %, TX_SWING 2', rx['settle'] * 1e9, 'ns', cond='tt', fmt='{:.2f}')
    if np.isfinite(rx['fring']):
        r.metric('RX-core ringing frequency, TX_SWING 2', rx['fring'] / 1e6, 'MHz', cond='tt', fmt='{:.0f}')
    fig, ax = plt.subplots(figsize=(10, 4))
    for key, lab in (('core', 'driver core (outp − outn)'), ('pin', 'TX pin'), ('rx', 'receiver core (rxp − rxn)')):
        e = lm[key]
        ax.plot(e['tau'] / UI, e['step'] / e['level'], lw=2.2, color=NODE_STYLE[key][0], ls=NODE_STYLE[key][1],
                label=f"{lab}: dip {e['dip'] * 100:.1f} %")
    ax.axvspan(0.3, 0.7, color='tab:green', alpha=0.08, label='0.3–0.7 UI sampling window')
    ax.axhspan(0.95, 1.05, color='tab:gray', alpha=0.12, label='±5 % of settled')
    ax.set(xlabel='time after the zero crossing (UI)', ylabel='normalised (settled = 1)', xlim=(0, 1.8),
           title='Edge-averaged step along the link, TX_SWING 2 (tt; two-chip runs, sign-folded)')
    ax.legend(fontsize=7, loc='lower right')
    r.figure(fig, 'tx_step', 'Average of every edge followed by two equal chips, each node normalised to its settled '
             'level, from the node\'s own zero crossing. Reflections from the pad paths show as a dip after the first '
             'rise; the green band is where the receiver samples.')

    # ---- what the edge cap does: the same link with the tx_cml subckt's MIMs removed (works on the schematic and on
    # the extracted netlist alike), code 2, tt; same axes for both
    base = deck(nom, 2)
    i = base.index('.subckt tx_cml')
    j = base.index('.ends', i)
    body = '\n'.join(ln for ln in base[i:j].split('\n') if 'cap_mim_m3_1' not in ln)
    (dn, wdn, _), = sk.run_decks('tx_cml/nocap', [sk.Deck('nocap', base[:i] + body + base[j:])])
    ln = link_metrics(os.path.join(wdn, 'w.txt'))
    r.metric('RX-core dip after an edge without the edge cap (reference), TX_SWING 2', ln['rx']['dip'] * 100,
             '% of settled', cond='tt, MIMs removed', fmt='{:.1f}')
    r.metric('far-end eye height without the edge cap (reference), TX_SWING 2', ln['eye_h'] * 1e3, 'mV',
             cond='tt, MIMs removed', fmt='{:.0f}')
    fig, axs = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    for ax, (lab, m) in zip(axs, (('without the edge cap', ln), ('with the 1 pF edge cap', lm))):
        for key, nlab in (('core', 'driver core'), ('pin', 'TX pin'), ('rx', 'receiver core')):
            e = m[key]
            ax.plot(e['tau'] / UI, e['step'] / e['level'], lw=2.0, color=NODE_STYLE[key][0], ls=NODE_STYLE[key][1],
                    label=f"{nlab}: dip {e['dip'] * 100:.1f} %")
        ax.axvspan(0.3, 0.7, color='tab:green', alpha=0.08)
        ax.axhspan(0.95, 1.05, color='tab:gray', alpha=0.12)
        ax.set(xlim=(0, 1.8), ylim=(-0.05, 1.12), xlabel='time after the zero crossing (UI)',
               title=f"{lab}:\neye {m['eye_h'] * 1e3:.0f} mV, settles in {m['rx']['settle'] * 1e9:.2f} ns")
        ax.legend(fontsize=7.5, loc='lower right')
    axs[0].set_ylabel('normalised (settled = 1)')
    fig.suptitle('Edge-averaged step, TX_SWING 2 (tt): the reflections between the two pad paths, without and with '
                 'the edge cap', fontsize=10.5)
    r.figure(fig, 'tx_edgecap', 'The same link without (left) and with (right) the 1 pF capacitor across the driver '
             'outputs. Without it the reflections between the two pad paths dip the receiver signal after every edge; '
             'the slower edge merges them into the rise. Green: the sampling window; grey: ±5 % of settled.')

    # ---- waveform detail, code 2
    a = sk.wrdata(os.path.join(dict((d.tag, wd) for d, wd, _ in runs)[2], 'w.txt'))
    fig, ax = plt.subplots(figsize=(10, 4))
    m = (a[:, 0] > T0 + 10 * UI) & (a[:, 0] < T0 + 34 * UI)
    for col, key, lab in ((5, 'core', 'driver core (outp − outn)'), (3, 'pin', 'TX pin'),
                          (1, 'rx', 'receiver core (rxp − rxn)')):
        ax.plot((a[m, 0] - T0) * 1e9, a[m, col] * 1e3, lw=1.6, color=NODE_STYLE[key][0], ls=NODE_STYLE[key][1],
                label=lab)
    ax.set(xlabel='time (ns)', ylabel='differential (mV)', title='Signal along the link, TX_SWING 2 (tt)')
    ax.legend(fontsize=8, loc='upper center', bbox_to_anchor=(0.5, -0.17), ncol=3)
    r.figure(fig, 'tx_link', 'The same bits at the driver, at the TX pin and at the receiver: the pad path\'s series '
             'resistance and capacitance set how much of the driver swing arrives.')

    # ---- corners, code 2
    runs = sk.run_decks('tx_cml/pvt', [sk.Deck(sk.ctag(c), deck(c, 2), c) for c in sk.PVT_EDGES])
    hs, ws, labs, lms = [], [], [], []
    for d, wd, log in runs:
        lm = link_metrics(os.path.join(wd, 'w.txt'))
        hs.append(lm['eye_h'] * 1e3)
        ws.append(lm['eye_w'])
        lms.append(lm)
        labs.append(sk.clabel(d.tag))
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.bar(range(len(hs)), hs, color=['tab:green' if h >= 100 else 'tab:red' for h in hs])
    sk.spec_band(ax, 100, None, label='≥ 100 mV (4× the RX sensitivity target)')
    for i, w in enumerate(ws):
        ax.text(i, hs[i] + 3, f'{w:.2f}', ha='center', fontsize=6.5)
    ax.set_xticks(range(len(hs)), labs, rotation=60, ha='right', fontsize=7)
    ax.set(ylabel='far-end eye height (mV)', title='Far-end eye across corners, TX_SWING 2 (numbers: eye width in UI)')
    ax.legend(loc='lower right', fontsize=7)
    r.figure(fig, 'tx_pvt', 'Eye height (bars) and width (labels) at every process corner at the temperature/supply '
             'extremes.')
    r.metric('worst far-end eye height over corners, TX_SWING 2', min(hs), 'mV', 100, None, f'{len(hs)} corners', fmt='{:.0f}')
    r.metric('worst far-end eye width over corners, TX_SWING 2', min(ws), 'UI', 0.7, None, f'{len(hs)} corners', fmt='{:.2f}')
    nc = f'{len(hs)} corners'
    r.metric('worst far-end eye height over a ±0.2 UI window, corners, TX_SWING 2', min(m['eye_win'] for m in lms) * 1e3,
             'mV', 100, None, nc, fmt='{:.0f}')
    r.metric('worst RX-core dip after an edge over corners, TX_SWING 2', max(m['rx']['dip'] for m in lms) * 100,
             '% of settled', None, 10, nc, fmt='{:.1f}')
    r.metric('worst RX-core overshoot over corners, TX_SWING 2', max(m['rx']['overshoot'] for m in lms) * 100,
             '% of settled', cond=nc, fmt='{:.1f}')
    r.metric('worst RX-core p-p in the 0.3–0.7 UI window over corners, TX_SWING 2',
             max(m['rx']['ripple'] for m in lms) * 100, '% of settled', cond=nc, fmt='{:.1f}')
    r.metric('worst RX-core settling to ±5 % over corners, TX_SWING 2', max(m['rx']['settle'] for m in lms) * 1e9, 'ns',
             cond=nc, fmt='{:.2f}')

    # ---- a longer board line (35 cm, TD 2.1 ns): the reflections land later, in the next chips
    (_, wd, _), = sk.run_decks('tx_cml/line', [sk.Deck('l35', deck(nom, 2).replace('TD=0.3n', 'TD=2.1n'))])
    lm = link_metrics(os.path.join(wd, 'w.txt'))
    r.metric('far-end eye width, TX_SWING 2, 35 cm line', lm['eye_w'], 'UI', cond='tt (informative)', fmt='{:.2f}')
    r.metric('far-end eye height, TX_SWING 2, 35 cm line', lm['eye_h'] * 1e3, 'mV', cond='tt (informative)', fmt='{:.0f}')

    # ---- bias current range (serdes_bias over PVT): the tail current, so the swing, follows iref
    irefs = [10e-6 * k for k in sk.IREF_RANGE]
    runs = sk.run_decks('tx_cml/iref', [sk.Deck(f'i{ir * 1e6:g}', deck(nom, 2, iref=ir), ir) for ir in irefs])
    for d, wd, log in runs:
        a = sk.wrdata(os.path.join(wd, 'w.txt'))
        _, _, h, w, _ = sk.eye(a[:, 0], a[:, 1], UI, T0 + 8 * UI)
        lab = f'iref {d.tag * 1e6:.0f} µA (bias ×{d.tag / 10e-6:.1f})'
        r.metric(f'far-end eye height, TX_SWING 2, {lab}', h * 1e3, 'mV', 100, None, 'tt', fmt='{:.0f}')
        r.metric(f'supply current, TX_SWING 2, {lab}', -sk.results(log)[0]['ivd'] * 1e3, 'mA', None, 10, 'tt', fmt='{:.2f}')

    # ---- disabled
    (_, wd, log), = sk.run_decks('tx_cml/off', [sk.Deck('off', deck(nom, 2, en=False))])
    r.metric('supply current, en = 0 (excl. iref)', (-sk.results(log)[0]['ivd'] - 10e-6) * 1e6, 'µA', None, 5, 'tt',
             fmt='{:.2f}')
