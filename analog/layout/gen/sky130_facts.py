"""sky130A numbers used by the layout generators and the layout-analysis toolkit (analog/layout/viz), in one
place, each with where it comes from. Paths are inside the IIC-OSIC-TOOLS image ($PDK_ROOT = /foss/pdks):

    TECH  = $PDK_ROOT/sky130A/libs.tech/magic/sky130A.tech            (magic: extraction R and C)
    TLEF  = $PDK_ROOT/sky130A/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef   (EM, thickness)
    DRC   = $PDK_ROOT/sky130A/libs.tech/klayout/drc/sky130A_mr.drc      (the TT precheck deck)
    NGS   = $PDK_ROOT/sky130A/libs.tech/ngspice/parameters/montecarlo.spice  (MIM cap per area)

Units: ohm, um, fF, mA. Plain data: no pya / klayout import, so it loads anywhere.
"""

# --- sheet resistance, ohm / square. TECH lines 5114-5122 ("resist ... in milliohms per square", typical).
SHEET_R = {
    'poly': 48.2,          # resist (allpolynonres)/active 48200
    'li': 12.8,            # resist (allli)/locali 12800   (TLEF li1 RESISTANCE RPERSQ 12.8 agrees)
    'm1': 0.125,           # resist (allm1)/metal1 125
    'm2': 0.125,           # resist (allm2)/metal2 125
    'm3': 0.047,           # resist (allm3)/metal3 47
    'm4': 0.047,           # resist (allm4)/metal4 47
    'm5': 0.029,           # resist (allm5)/metal5 29
}

# --- contact / via resistance, ohm per cut. TECH lines 5125-5138 ("contact ... milliohms").
CUT_R = {
    'licon_n': 185.0,      # contact ndc,nsc 185000 (n diffusion / n tap)
    'licon_p': 585.0,      # contact pdc,psc 585000 (p diffusion / p tap)
    'licon_poly': 152.0,   # contact pc,xpc 152000
    'mcon': 9.3,           # contact mcon 9300
    'via1': 4.5,           # contact m2c 4500
    'via2': 3.41,          # contact m3c 3410
    'via3': 3.41,          # contact via3 3410
    'via4': 0.38,          # contact via4 380
}

# --- capacitance to substrate. TECH defaultareacap (aF/um^2) / defaultperimeter (aF/um), lines 5297-5440;
# TLEF CPERSQDIST / EDGECAPACITANCE agree (pF/um^2, pF/um). Here in fF/um^2 and fF/um.
AREA_C = {'poly': 0.10613, 'li': 0.03699, 'm1': 0.02578, 'm2': 0.0175, 'm3': 0.01237, 'm4': 0.00842,
          'm5': 0.00632}
FRINGE_C = {'poly': 0.05527, 'li': 0.04070, 'm1': 0.04057, 'm2': 0.03776, 'm3': 0.04099, 'm4': 0.03668,
            'm5': 0.03885}

# metal thickness, um (TLEF THICKNESS): the side-wall area in the antenna ratio
THICK = {'li': 0.1, 'm1': 0.35, 'm2': 0.35, 'm3': 0.8, 'm4': 0.8, 'm5': 1.2}

# MIM cap_mim_m3_1 / cap_mim_m4_2: NGS "camimc = ...+2.00000e-15" F/um^2 at nominal (the generators' fit
# compose.MIM_F = 2.06 fF/um^2 includes the fringe of the drawn sizes)
MIM_F_PER_UM2 = 2.0

# --- electromigration, DC average at Tj = 90 C. TLEF DCCURRENTDENSITY AVERAGE.
EM_MA_PER_UM = {'m1': 2.8, 'm2': 2.8, 'm3': 6.8, 'm4': 6.8, 'm5': 10.17}   # mA per um of width
EM_MA_PER_CUT = {'mcon': 0.36, 'via1': 0.29, 'via2': 0.48, 'via3': 0.48, 'via4': 2.49}    # mA per cut
# li1 has no DCCURRENTDENSITY in the TLEF: the toolkit does not rate li current (li is never a current path).

# --- antenna ratios. TECH line 5077-5085 ("antenna <layer> <model> <ratio>"): poly side 50, li side 75,
# met1-5 side 400 (with diode: 2200), contacts / vias surface 3 / 6.
ANTENNA = {'poly': ('side', 50), 'li': ('side', 75), 'm1': ('side', 400), 'm2': ('side', 400),
           'm3': ('side', 400), 'm4': ('side', 400), 'm5': ('side', 400),
           'mcon': ('area', 3), 'via1': ('area', 3), 'via2': ('area', 6), 'via3': ('area', 6)}

# --- latch-up: any diffusion within 15 um of a tap of the well / substrate it sits in (sky130 periphery rules,
# latch-up LU.2; not in the KLayout / magic decks, so the generators enforce it with lay.tap_stripe / rings).
LATCHUP_UM = 15.0

# --- density: the PDK's met1..met5 rules are on the full chip after fill (TT adds fill after submission);
# sky130A_mr.drc has no density check. The layout report uses the clear-area guidance the check.sh density
# line already quotes: keep a block's metal density at or under 60 % (40 % min clear area) on every window.
DENSITY_MAX = {'m1': 0.60, 'm2': 0.60, 'm3': 0.60, 'm4': 0.60, 'li': 0.60}

# --- poly resistors: per-um fits of the PDK pcells (compose.POLY_R: ohm / um of length, end resistance)
POLY_RES = {
    'sky130_fd_pr__res_xhigh_po_0p35': (7379.0, 0.0),
    'sky130_fd_pr__res_high_po_0p35': (995.0, 963.0),
    'sky130_fd_pr__res_high_po_1p41': (230.3, 278.0),
}

# --- minimum widths, um (TLEF WIDTH; DRC m1.1 / m3.1 / m5.1)
MIN_W = {'li': 0.17, 'm1': 0.14, 'm2': 0.14, 'm3': 0.30, 'm4': 0.30, 'm5': 1.6}
