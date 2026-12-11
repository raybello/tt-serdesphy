#!/usr/bin/env python3
"""SHA-256 over the digital macro's RTL, exactly the files LibreLane synthesizes (VERILOG_FILES of
analog/openlane/serdesphy_digital/config.json, in order, plus the include directory's .v files).

    rtl_hash.py            print the hash of the current RTL
    rtl_hash.py --write    write it to macros/serdesphy_digital/rtl.sha256 (export.sh, after a harden)
    rtl_hash.py --check    exit 1 if the current RTL differs from the hash recorded with the netlist

build.py --gate-level runs --check, so the gate-level regression never runs a netlist that is not the
hardened image of the RTL in the tree."""
import hashlib
import json
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CFG = os.path.join(REPO, "analog", "openlane", "serdesphy_digital", "config.json")
STAMP = os.path.join(REPO, "macros", "serdesphy_digital", "rtl.sha256")


def rtl_files():
    cfg = json.load(open(CFG))
    base = os.path.dirname(CFG)
    files = [os.path.normpath(os.path.join(base, f.replace("dir::", ""))) for f in cfg["VERILOG_FILES"]]
    for d in cfg.get("VERILOG_INCLUDE_DIRS", []):
        d = os.path.normpath(os.path.join(base, d.replace("dir::", "")))
        files += sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".v") and os.path.join(d, f) not in files)
    return files


def rtl_hash():
    h = hashlib.sha256()
    for f in rtl_files():
        h.update(os.path.relpath(f, REPO).encode() + b"\0")
        h.update(open(f, "rb").read())
    return h.hexdigest()


def main():
    cur = rtl_hash()
    if "--write" in sys.argv:
        open(STAMP, "w").write(cur + "\n")
        print(f"rtl.sha256 {cur}")
    elif "--check" in sys.argv:
        rec = open(STAMP).read().strip() if os.path.exists(STAMP) else "(none)"
        if rec != cur:
            print(f"error: the gate-level netlist is stale: RTL {cur[:16]}, netlist built from {rec[:16]}\n"
                  f"       re-harden (tools/tile macro) or pass --allow-stale-netlist", file=sys.stderr)
            sys.exit(1)
        print(f"netlist matches the RTL ({cur[:16]})")
    else:
        print(cur)


if __name__ == "__main__":
    main()
