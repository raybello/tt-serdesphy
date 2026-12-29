# Analog tools environment (IIC-OSIC-TOOLS)

All analog work (xschem, ngspice, KLayout, magic, netgen) runs in the
[IIC-OSIC-TOOLS](https://github.com/iic-jku/IIC-OSIC-TOOLS) image, pinned to the tag
`third_party/iic-osic-tools` is checked out at (`2026.11`; set in `tools/osic.conf`).
The repo is mounted at `/foss/designs` in the container, so the repo-root `.designinit`
is sourced and selects **sky130A** (the image's default is ihp-sg13g2).

Tool versions in 2026.11 (checked): xschem 3.4.8RC, ngspice 47, KLayout 0.30.14, magic
8.3.706, netgen 1.5.332, Verilator 5.054, plus LibreLane, OpenROAD, yosys and iverilog.

## Setting up, picking up again, tearing down

**`tools/osic-setup`** does the whole setup below in one idempotent command and ends with a
smoke test. It covers starting Colima, the submodule, the image pull, the tool caches, and
checking the tool versions:

| Command | What it does |
|---|---|
| `tools/osic-setup` | Brings up whatever is missing, in order, then smoke-tests. Re-running it on a ready machine changes nothing. Ends with `READY` (exit 0) or `NOT READY` and `MISS` lines (exit 1). |
| `tools/osic-setup --check` | Reports each piece (Docker / VM size, submodule tag, image, caches, smoke test) and changes nothing. |
| `tools/osic-setup --teardown` | Removes the GUI container `tt-serdesphy-osic` and the image (~16 GB on disk, plus the container's ~1 GB layer). Refuses while a `tools/osic` job still runs on the image. |

The steps it runs:

1. Start Colima if it is stopped. A new VM gets 10 CPU / 12 GiB / 60 GiB, QEMU, sshfs.
2. Check out `third_party/iic-osic-tools` and compare its tag with `OSIC_TAG`.
3. `docker pull` the image (~4 GB download).
4. Build `analog/build/pyold` (~1 min) and `analog/build/magic642` (~10 min) if they are missing.
5. Smoke-test: sky130A, ngspice 47, KLayout 0.30, magic 8.3.706, netgen 1.5, magic 8.3.642, gdsfactory 8.5.0.

What a teardown keeps:

- **Kept:** the repo, its gitignored tool caches (`analog/build/pyold`, `analog/build/magic642`), the Colima VM, and every other container and volume. The OSIC container has no Docker volume, only a bind mount of the repo, and the image declares none, so no work lives in Docker.
- **Gone:** the GUI container's own changes (anything written outside `/foss/designs`) and the image.

Picking development up after a teardown:

```sh
tools/osic-setup            # pull the image (caches are still in the checkout); READY
tools/osic-x start          # only if you want the GUI (XQuartz); creates the container again
tools/regress --fast pll_vco   # or any flow in AGENTS.md
```

A fresh clone runs the same `tools/osic-setup` after `git submodule update --init --recursive`;
it also builds the two caches (~11 min). Freed image space returns to the Mac on its own: Colima's
disk file is sparse (`du -sh ~/.colima/_lima/colima/diffdisk` follows `colima ssh -- df -h /`).

## One-time setup (macOS), by hand

1. Docker: Colima is in use here (`colima list`: 10 CPU / 12 GiB / 60 GiB disk). Give the VM
   every core of the Mac (`sysctl -n hw.ncpu`): `tools/regress` runs one ngspice per container
   CPU. Changing it restarts the VM, which stops running simulations; restart the GUI container
   afterwards: `colima stop && colima start --cpu 10 --memory 12 && docker start tt-serdesphy-osic`.
   The image is ~4 GB compressed and ~16 GB on disk.
2. [XQuartz](https://www.xquartz.org/), with **Settings → Security → "Allow connections
   from network clients"** on (`defaults read org.xquartz.X11 nolisten_tcp` = 0). Quit and
   reopen XQuartz after changing it. `tools/osic-x` sets this and enables iGLX if needed.
3. `git submodule update --init third_party/iic-osic-tools`
4. `docker pull hpretl/iic-osic-tools:2026.11`
5. The tool caches: `cd analog && ../tools/osic bash tools/kpcell_setup.sh` and `../tools/osic bash tools/magic642_setup.sh` (see Pitfalls).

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
- After a container image upgrade (`OSIC_TAG`), run `tools/osic-x rm` and start again
  (`tools/osic-setup` pulls the new tag; `docker rmi` the old one to free its space).
