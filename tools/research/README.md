# tools/research — working scans of the 2026-12-04 series (FPU/NEON and clock windows)

[Русская версия](README.ru.md)

Working scripts of the research series of 2026-12-04: static scans of the stock firmware images and builds of the NKA probes from which the evidence grew that is collected in [FPU/NEON absence](../../docs/fpu-neon-absence.md), [proven CPU facts](../../docs/proven-cpu-facts.md), the [clock tree](../../docs/clock-tree.md) and [overclock dead ends](../../docs/overclock-dead-ends.md). Two sub-investigations: [`f-fpu-neon/`](f-fpu-neon/) — the search for VFP/NEON and CP15 access traces in the stock images and the HWPROBE5 probe with its Unicorn stand; [`g-clock-overclock/`](g-clock-overclock/) — a scanner of the stock EG image, a finder of clock-address owners and the build script of the CLKPROBE probe. The series conclusions are described in the documents listed above; the probes themselves (HWPROBE5, CLKPROBE) were never run on a camera — the decision to run them is still open.

## Files

Inventory source: `FILES.tsv` (path | bytes | date | first comment | non-stdlib imports | flags), generated mechanically.

| File | Bytes | What it does (from its first comment) |
|---|---|---|
| [`f-fpu-neon/build_hwprobe5.py`](f-fpu-neon/build_hwprobe5.py) | 1 003 | builds `HWPROBE5.NKA` with the project NKA builder |
| [`f-fpu-neon/hwprobe5.c`](f-fpu-neon/hwprobe5.c) | 20 430 | HWPROBE5 source — FPU/NEON presence probe of the Z50 main processor (NKA application) |
| [`f-fpu-neon/scan_cp15_raw.py`](f-fpu-neon/scan_cp15_raw.py) | 3 066 | raw CP15-access scan of the stock images in both byte orders (Thumb-32: high halfword first) |
| [`f-fpu-neon/scan_vfp_neon_coord.py`](f-fpu-neon/scan_vfp_neon_coord.py) | 3 350 | independent VFP/NEON scan of the stock images: linear sweep per function, both modes |
| [`f-fpu-neon/scan_vfp_neon_coord2.py`](f-fpu-neon/scan_vfp_neon_coord2.py) | 3 198 | VFP/NEON scan, part 2: each function disassembled in its own mode |
| [`f-fpu-neon/test_hwprobe5.py`](f-fpu-neon/test_hwprobe5.py) | 23 543 | Unicorn stand for [`hwprobe5.c`](f-fpu-neon/hwprobe5.c) |
| [`g-clock-overclock/build_clkprobe.py`](g-clock-overclock/build_clkprobe.py) | 952 | builds `CLKPROBE.NKA` with the project NKA builder |
| [`g-clock-overclock/find_clk_owners.py`](g-clock-overclock/find_clk_owners.py) | 1 014 | finds which indexed EG function contains a given address (literal pools have no owner) |
| [`g-clock-overclock/scan_fw.py`](g-clock-overclock/scan_fw.py) | 4 243 | read-only scanner of the stock EG image (base `0x10020000`) |

## How to run

- Dependencies: `capstone` (image scans), `unicorn` (the HWPROBE5 stand), `build_nka` — a workspace-only dependency (not included): the NKA builders use an external builder of the project.
- 4 of the 9 scripts carry hard-coded paths of the research workstation (flag `USERPATH` in `FILES.tsv`): edit the paths at the top of a script before running it.
- 5 scripts reference firmware image/module files (flag `FWREF`): the images themselves are not and will not be part of the repository.

## Status

Historical research scripts of the 2026-12-04 series, kept as the record of how each result was obtained; they are not maintained. Nothing from that series was flashed or run on a camera; for the conclusions see the repository documents (links above).

## Provenance

workspace: [`isledovania/2026-12-04-cpu-fpu-clock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/README.md)
workspace: [`isledovania/2026-12-04-perf-overclock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/README.md)
File dates per `FILES.tsv`: 2026-12-04.
