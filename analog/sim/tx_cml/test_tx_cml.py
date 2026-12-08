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
        ax.text(ctr + 0.05, 0, f'height {h * 1e3:.0f} mV\nwidth {w:.2f} UI', color='tab:red', fontsize=8, va='center')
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

    # ---- waveform detail, code 2
    a = sk.wrdata(os.path.join(dict((d.tag, wd) for d, wd, _ in runs)[2], 'w.txt'))
    fig, ax = plt.subplots(figsize=(10, 4))
    m = (a[:, 0] > T0 + 10 * UI) & (a[:, 0] < T0 + 34 * UI)
    for col, lab in ((5, 'driver core (outp − outn)'), (3, 'TX pin'), (1, 'receiver core (rxp − rxn)')):
        ax.plot((a[m, 0] - T0) * 1e9, a[m, col] * 1e3, lw=1, label=lab)
    ax.set(xlabel='time (ns)', ylabel='differential (mV)', title='Signal along the link, TX_SWING 2 (tt)')
    ax.legend(fontsize=8)
    r.figure(fig, 'tx_link', 'The same bits at the driver, at the TX pin and at the receiver: the pad path\'s series '
             'resistance and capacitance set how much of the driver swing arrives.')

    # ---- corners, code 2
    runs = sk.run_decks('tx_cml/pvt', [sk.Deck(sk.ctag(c), deck(c, 2), c) for c in sk.PVT_EDGES])
    hs, ws, labs = [], [], []
    for d, wd, log in runs:
        a = sk.wrdata(os.path.join(wd, 'w.txt'))
        _, _, h, w, _ = sk.eye(a[:, 0], a[:, 1], UI, T0 + 8 * UI)
        hs.append(h * 1e3)
        ws.append(w)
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
