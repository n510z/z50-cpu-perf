# Tools: camera probes, stands and scripts

[Русская версия](README.ru.md)

The `tools/` folder holds the sources, builds and host stands of probes for the stock Nikon Z50 firmware (NKA applications), scripts for camera logs, and the patch with the UI speed-up candidates. What each tool proved is in the documents of the repo: [proven-cpu-facts](../docs/proven-cpu-facts.md), [fpu-neon-absence](../docs/fpu-neon-absence.md), [clock-tree](../docs/clock-tree.md), [overclock-dead-ends](../docs/overclock-dead-ends.md), [ui-speedup-candidates](../docs/ui-speedup-candidates.md).

> ⚠️ **Safety.** HWPROBE (version 4) was run on the camera on 2026-11-14. HWPROBE5 and CLKPROBE have **never been run on the camera**: they were checked on the host stand only, and the decision to run them is still open. An NKA application works from RAM and does not write the flash, but it is code executing in Secure mode on a live camera; reading an unclocked block can hang the bus. The rules are in [overclock-dead-ends](../docs/overclock-dead-ends.md) §4; recovery from a "brick" is the [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.md) repo.

## Contents

| Folder | Purpose | Files |
|---|---|---|
| [`hwprobe/`](hwprobe/) | **HWPROBE 4** — the big survey of the main processor: ID registers, caches, GIC, translation table, frequency, memory speed, state (Secure/Non-secure), L1 prefetch | [`hwprobe.c`](hwprobe/hwprobe.c), [`build_hwprobe.py`](hwprobe/build_hwprobe.py), [`test_hwprobe.py`](hwprobe/test_hwprobe.py) |
| [`hwprobe5/`](hwprobe5/) | **HWPROBE 5** — a one-run verdict on the presence of FPU/NEON (line `FPU_PRESENT=`) | `hwprobe5.c`, `build_hwprobe5.py`, `test_hwprobe5.py`, `HWPROBE5.NKA` |
| [`clkprobe/`](clkprobe/) | **CLKPROBE** — read-only probe of the clock windows in the stock firmware | [`clkprobe.c`](clkprobe/clkprobe.c), `build_clkprobe.py`, `CLKPROBE.NKA` |
| [`pgdump/`](pgdump/) | scripts for the camera dump of the clock pages (`z50_stages.pgdump=1`) | [`extract_pgdump.py`](pgdump/extract_pgdump.py), [`oc_check.py`](pgdump/oc_check.py) |
| [`ui-candidates/`](ui-candidates/) | the patch with the UI speed-up candidates (C3, C4) for the sibling repo z50-linux | [`ui-candidates.patch`](ui-candidates/ui-candidates.patch), [`r98-ui-candidates.diff`](ui-candidates/r98-ui-candidates.diff) — see [tools/ui-candidates/README](ui-candidates/README.md) |

## Ready artifacts — our own builds

| File | Size | sha256 | Origin | On the camera |
|---|---|---|---|---|
| [`tools/hwprobe5/HWPROBE5.NKA`](hwprobe5/HWPROBE5.NKA) | 5852 B | `46df911c9a757bd7f33873d10bdc97afc307769b72d0ad71627ebf382a7159bd` | built from `hwprobe5.c` in this folder (NKA1: image 5800 B, bss 65588 B, entry `0xa3d`, 106 relocations). A rebuild on 2026-12-05 from the source in the repo gave a byte-identical file | **never run** [PLANNED] |
| [`tools/clkprobe/CLKPROBE.NKA`](clkprobe/CLKPROBE.NKA) | 2360 B | `7bbf81a1a063a47c8b2f9411ff13cbb8cf8e1146ca167f8f60dfbff4c74e5269` | built from [`clkprobe.c`](clkprobe/clkprobe.c) in this folder (NKA1: image 2308 B, bss 65568 B, entry `0x40d`, 39 relocations). A rebuild on 2026-12-05 gave a byte-identical file | **never run** [PLANNED] |

There is no ready HWPROBE 4 file in the repo (the collection keeps the source only). `build_hwprobe.py` produces 16,352 B, sha256 `61c6e9bfa6c0b1cd53020642b0e8574a8a5e2fca24ec11027197acd6bfc480d9` — byte-identical to the file kept in the project workspace since 2026-11-14; this is the probe version that produced the [CAM] evidence in the documents.

The camera loader expects the name `SNAKE.NKA` (the file is renamed to run). The application is started from the "Apps" line in movie mode. Results: HWPROBE 4 — `A:\HWPROBE.TXT` and `A:\HWBOOT.BIN`, HWPROBE 5 — `A:\HWPROBE5.TXT`, CLKPROBE — `A:\CLKPROBE.TXT`.

## Usage

### Building an NKA

```
python -I -B tools/hwprobe5/build_hwprobe5.py --nka-tools <folder with build_nka.py> [output file]
python -I -B tools/clkprobe/build_clkprobe.py --nka-tools <folder with build_nka.py> [output file]
python -I -B tools/hwprobe/build_hwprobe.py   --nka-tools <folder with build_nka.py> [output file]
```

`--nka-tools` is the folder with the NKA builder of the project (`build_nka.py`); the environment variable `Z50_NKA_TOOLS` can be used instead of the argument. Without either the script stops with a hint. Default output: `HWPROBE5.NKA` and `CLKPROBE.NKA` next to the script, for HWPROBE 4 — `tools/hwprobe/out/hwprobe/SNAKE.NKA`. The script prints JSON with the size and the sha256.

Dependencies that exist only in the project workspace (workspace-only dependencies, not included): the builder `build_nka.py`; the `arm-none-eabi-gcc` cross-toolchain; the NKA application headers (`z50_text.h`) used by the builder. Python needs the standard library only.

### Host stand on Unicorn

```
python -I -B tools/hwprobe/test_hwprobe.py <z50-eg-stock.bin> <SNAKE.NKA> <out.txt> <out.json> [--ram-mb 1024]
python -I -B -X utf8 tools/hwprobe5/test_hwprobe5.py <z50-eg-stock.bin> <HWPROBE5.NKA> <out.txt> <out.json> [--no-fpu|--non-secure]
```

The stand executes the real probe code in a Cortex-A7 model (Unicorn) on the real translation table of the stock image; the loader services, the timer and the GIC are models of the stand [UNI]. `<z50-eg-stock.bin>` is the stock EG firmware image of the camera: it is not part of the repo and is never published. Dependencies: Python 3 and the `unicorn` package (version 2.1.4 was used). HWPROBE 5 scenarios: by default "FPU present" (`FPU_PRESENT=1` expected), `--no-fpu` — "no FPU" (`FPU_PRESENT=0` expected, the camera's answer per the [CAM] data), `--non-secure` (`2` expected).

### pgdump scripts

```
python -I -B -X utf8 tools/pgdump/extract_pgdump.py <camera transcript> <out.txt>
python -I -B -X utf8 tools/pgdump/oc_check.py <HWBOOT.BIN> <EG.bin>
```

`extract_pgdump.py` (standard library only) extracts the dump of non-zero words of the system pages from a camera log — this is how [`data/pgdump-r89-20261203-clock-pages.txt`](../data/pgdump-r89-20261203-clock-pages.txt) was obtained. `oc_check.py` is a spot-check of static claims about the clock windows by disassembly; it needs the `capstone` package and two firmware images (the bootloader dump and EG), which are not part of the repo.

## Status legend

| Tag | Meaning |
|---|---|
| **[CAM]** | confirmed on the physical camera (log, files) |
| **[UNI]** | executed in Unicorn / on the host stand with modelled services |
| **[PLANNED]** | planned, not done |

The full legend of the repo is in the [README](../README.md).

## Provenance

The copies were taken from the working folders of the project; the originals were not modified. `hwprobe.c` and `clkprobe.c` are byte-identical to the originals; in `hwprobe5.c` one comment line was reworded; in the build scripts the path of the builder was replaced by an argument.

- workspace: [`mv10/apps/hwprobe/hwprobe.c`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/hwprobe/hwprobe.c), [`mv10/apps/build_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/build_hwprobe.py), [`mv10/apps/test_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/test_hwprobe.py) — HWPROBE 4, 2026-11-14.
- workspace: [`isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon) — HWPROBE 5: `hwprobe5.c`, `build_hwprobe5.py`, `test_hwprobe5.py`, `HWPROBE5.NKA`, 2026-12-04.
- workspace: [`isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock/REPORT-RU.md) — CLKPROBE: `clkprobe.c`, `build_clkprobe.py`, `CLKPROBE.NKA`, 2026-12-04.
- workspace: [`isledovania/2026-12-04-perf-overclock/coord-pgdump`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/coord-pgdump) — `extract_pgdump.py`, `oc_check.py`, 2026-12-03/04.
- workspace: [`emulator/tools/build_nka.py`](https://github.com/n510z/z50-qemu-emulator/blob/main/workspace-2026-12-16/tools/build_nka.py) — the NKA builder (in the emulator repository).
- workspace: `Z:\proshivka\mv10\apps\out\hwprobe\SNAKE.NKA` (local only) — the HWPROBE 4 build of 2026-11-14, used for the hash comparison.
