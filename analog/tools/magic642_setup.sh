#!/bin/bash
# Build magic 8.3.642 (+ its own Tcl/Tk 8.6.14) into analog/build/magic642, for parasitic
# extraction. The image's magic (8.3.706 in iic-osic-tools 2026.11) drops node-to-substrate C
# from ext2spice: on tx_ring it gives 21.0 fF to ground vs 36.2 fF from 8.3.642 (identical GDS),
# the problem mattvenn/ook-asic-radio found with 8.3.684. layout/pex.sh uses this build when present.
# Run once (~10 min):  tools/osic bash tools/magic642_setup.sh      (from analog/)
set -e
ANA=$(cd "$(dirname "$0")/.." && pwd -P)
P=$ANA/build/magic642
if [ "$("$P/bin/magic" --version 2>/dev/null)" = 8.3.642 ]; then echo "magic 8.3.642 already in $P"; exit 0; fi
S=$ANA/build/src; mkdir -p "$S"; cd "$S"
[ -x "$P/bin/tclsh8.6" ] || [ -d tcl8.6.14 ] || curl -sSfL https://prdownloads.sourceforge.net/tcl/tcl8.6.14-src.tar.gz | tar xz
[ -d tk8.6.14 ] || curl -sSfL https://prdownloads.sourceforge.net/tcl/tk8.6.14-src.tar.gz | tar xz
(cd tcl8.6.14/unix && ./configure --prefix="$P" --enable-shared && make -j"$(nproc)" && make install) > build_tcl.log 2>&1
(cd tk8.6.14/unix && ./configure --prefix="$P" --with-tcl="$P/lib" --enable-shared && make -j"$(nproc)" && make install) > build_tk.log 2>&1
[ -d magic ] || git clone -q https://github.com/RTimothyEdwards/magic.git
(cd magic && git -c safe.directory='*' checkout -q 8.3.642 && git -c safe.directory='*' clean -fdxq &&
 ./configure --prefix="$P" --with-tcl="$P/lib" --with-tk="$P/lib" --disable-cairo &&
 make -j"$(nproc)" && make install) > build_magic.log 2>&1
v=$("$P/bin/magic" --version 2>/dev/null) || { echo "magic build FAILED: see $S/build_magic.log" >&2; tail -20 "$S/build_magic.log" >&2; exit 1; }
echo "magic: $v in $P/bin"
