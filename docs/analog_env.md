# Analog tools environment (IIC-OSIC-TOOLS)

All analog work (xschem, ngspice, KLayout, magic, netgen) runs in the
[IIC-OSIC-TOOLS](https://github.com/iic-jku/IIC-OSIC-TOOLS) image, pinned to the tag
`third_party/iic-osic-tools` is checked out at (`2026.11`; set in `tools/osic.conf`).
The repo is mounted at `/foss/designs` in the container, so the repo-root `.designinit`
is sourced and selects **sky130A** (the image's default is ihp-sg13g2).

Tool versions in 2026.11 (checked): xschem 3.4.8RC, ngspice 47, KLayout 0.30.14, magic
8.3.706, netgen 1.5.332, Verilator 5.054, plus LibreLane, OpenROAD, yosys and iverilog.

## One-time setup (macOS)

1. Docker: Colima is in use here (`colima list`: 10 CPU / 12 GiB / 60 GiB disk). Give the VM
   every core of the Mac (`sysctl -n hw.ncpu`): `tools/regress` runs one ngspice per container
   CPU. Changing it restarts the VM, which stops running simulations; restart the GUI container
   afterwards: `colima stop && colima start --cpu 10 --memory 12 && docker start tt-serdesphy-osic`.
   The image is ~4 GB compressed and ~13 GB on disk.
2. [XQuartz](https://www.xquartz.org/), with **Settings → Security → "Allow connections
   from network clients"** on (`defaults read org.xquartz.X11 nolisten_tcp` = 0). Quit and
   reopen XQuartz after changing it. `tools/osic-x` sets this and enables iGLX if needed.
3. `git submodule update --init third_party/iic-osic-tools`
4. `docker pull hpretl/iic-osic-tools:2026.11`

## Daily use

| Command (from anywhere in the repo) | What it does |
|---|---|
| `tools/osic-x start` | Starts XQuartz, `xhost +localhost`, and the persistent container `tt-serdesphy-osic` (an xfce terminal opens on the Mac). Created through upstream `start_x.sh`. |
| `tools/osic-x xschem analog/xschem/<cell>.sch` | xschem, launched from the repo root so `./xschemrc` is read (sky130A + `analog/xschem` on the symbol path, netlists to `build/`). |
| `tools/osic-x klayout -e analog/layout/<cell>.gds` | KLayout with the sky130A technology and layer properties loaded, full hierarchy shown. |
| `tools/osic-x magic [file]` | magic with the sky130A rcfile. |
| `tools/osic-x <any command>` | Any GUI tool, detached. |
| `tools/osic-x shell` | Shell in the running container in this terminal. |
| `tools/osic-x status / stop / rm` | Container management. |
| `tools/osic <cmd>` | Headless batch command (ngspice, check scripts, netlisting). Execs into the GUI container if it is running (fast); otherwise a throwaway container. Working directory is mapped; exit status is the command's own. |

Examples:

```sh
tools/osic bash -c 'xschem -n -s -q -o build analog/xschem/tb_vco.sch'   # netlist
cd build && ../tools/osic ngspice -b tb_vco.spice                         # simulate
tools/osic klayout -b -r analog/layout/gen/vco.py                          # layout generator
```

## Gotchas

- **ngspice `.spiceinit`:** ngspice reads it only from its working directory. `tools/osic`
  copies the repo's `.spiceinit` into `build/` on every call. Run decks from `build/` or copy
  it next to the deck. Without it the image's `~/.spiceinit` (`ngbehavior=hsa`) is used, which
  changes results and breaks the binned HV FET models.
- **xschem must start in the repo root** to read `./xschemrc` (`tools/osic-x xschem` does).
- **File ownership:** the container runs as uid 1000. Colima's mount maps writes back to your
  macOS user, so no permission clean-up is needed.
- **magic version and PEX (checked):** the image's magic 8.3.706 drops node-to-substrate C from
  `ext2spice`: on `tx_ring` it gives 37.7 fF total / 21.0 fF to VSS, against 52.9 / 36.2 fF from
  magic 8.3.642 on the identical GDS (the problem mattvenn/ook-asic-radio found with 8.3.684).
  Build 8.3.642 once with `cd analog && ../tools/osic bash tools/magic642_setup.sh` (~10 min, into
  `analog/build/magic642`); `analog/layout/pex.sh` uses it automatically and warns if it is missing.
  DRC and LVS use the image's magic.
- **gdsfactory for the sky130 KLayout pcells:** the PDK's pcells want gdsfactory 8.x, but the
  image has 9.x (5 nm edge offsets). Run `cd analog && ../tools/osic bash tools/kpcell_setup.sh`
  once (installs 8.5 into `analog/build/pyold`; `lay.py` refuses to run without it).
- **Colima's sshfs mount caches directories:** deleting a directory on the Mac while the
  container uses it (e.g. `rm -rf analog/build/sim/...`) leaves the container seeing a stale
  entry for ~a minute (`FileNotFoundError` on mkdir). Clean build dirs from inside instead:
  `tools/osic rm -rf analog/build/sim/<module>`. Switching Colima to `--vm-type vz
  --mount-type virtiofs` avoids this and is faster, but recreating the VM deletes its images.
- **git inside the container** sees repo files owned by another uid (sshfs): use
  `git -c safe.directory='*' ...` there, or run git on the Mac.
- `IIC_OSIC_TOOLS_QUIET=1` is set, so the image's `[INFO]` banner doesn't pollute logs.
- After a container image upgrade (`OSIC_TAG`), run `tools/osic-x rm` and start again.
