# Proven facts about the Nikon Z50 CPU

[Русская версия](proven-cpu-facts.ru.md)

Part of the **z50-cpu-perf** repo · Facts measured 2026-11-14 and 2026-12-04.

Legend: **[CAM]** — measured on the real camera (logs/probes, line given); **[STATIC]** — firmware statics/disassembly; **[TRM]** — Cortex-A7 MPCore TRM r0p3 (ARM DDI 0464D); **[HYP]** — hypothesis/estimate; **[PLANNED]** — planned, not done. The full table is in the [README](../README.md).

## 1. Core and identification

| Fact | Value | Class | Evidence |
|---|---|---|---|
| Core | Cortex-A7, revision r0p5 (`MIDR = 410FC075`) | [CAM] | HWPROBE-4 (2026-11-14), log `HWPROBE-4-2026-11-14.TXT`; confirmed again by the camera dump of page `0x04230000` (`410fc075` three times) in [data/pgdump-r89-20261203-clock-pages.txt](../data/pgdump-r89-20261203-clock-pages.txt) |
| Cores | 2, both alive (`L2CTLR = 0x01800000`), both usable by an NKA app | [CAM] | HWPROBE-4; SMP proven under Linux (camera kits r90–r96) |
| ID registers | ID_PFR0=00001131, ID_PFR1=00011011 (Security Extensions present, Virtualization Extensions absent), ID_ISAR0..4 = 02101110 / 13112111 / 21232041 / 11112131 / 10011142 | [CAM] | HWPROBE-4; the same words visible in the dump `04230d20..04230d40` (r89) |
| Family | same silicon class as Nikon Z30/Z6/Z7 | [STATIC] | shared EG image and IRQ tables (`evidence/irq-name-table-z50-z6-z30.txt` — a file of the project workspace, not included in the repo) |

## 2. Clock

- **400 MHz, constant.** 8 samples by two independent methods (48 MHz CNTPCT counter and PMU cycles): all samples `MHZ_X10=3999` — [CAM] `HWPROBE-4:472-479` (methods at `:248`, `:253`).
- Who sets 400 MHz is **still unknown**: neither the DSC BootLoader nor EG do it (they only program pin-mux selectors and clock-stop strobes in the `0x04280000` window — see [clock-tree](clock-tree.md)). The frequency is fixed before our code runs (ROM/straps) [STATIC]+[HYP].
- Generic Timer: CNTFRQ = 48 MHz (`0x02DC6C00`), an independent reference — it does not lie when the CPU frequency changes [CAM] HWPROBE-4.

## 3. Caches and mode

| Fact | Value | Class | Evidence |
|---|---|---|---|
| Caches | L1 32 KB I + 32 KB D per core, **no L2** (`CLIDR = 0x09200003`) | [CAM] | HWPROBE-4 |
| Stock SCTLR | `0x00C5187D` | [CAM] | HWPROBE-4 |
| Mode | **Secure** (SCR readable without exception: `SCR=00000000`, `STATE=SECURE`; an NSACR write does not trap on either core) | [CAM] | `HWPROBE-4:460-462`; Linux run28 `KERNLOG.TXT:52,58` ("write accepted: CPU is Secure") |
| GIC | CBAR = `0x04300000` | [CAM] | HWPROBE-4 |
| RAM | 2 GiB at `0x80000000–0xFFFFFFFF`; the first ~7 MB of firmware executes from a writable RAM copy at `0xCC400000` | [CAM] | project logs/dumps (document [`01-HARDWARE-LIMITS-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/01-HARDWARE-LIMITS-RU.md) of the project workspace, not included in the repo) |

## 4. L1 prefetch (ACTLR) — already active under Linux

The key practical fact of the research series of 2026-12-04:

- TRM: the L1PCTL field (ACTLR bits 14:13) resets to `0b11` (3 prefetch requests).
- **The stock firmware disables it itself**: the EG start-up code at `0x1002BCE0–0x1002BCE8` does `orr #0x40` (SMP bit) and `bic #0x6000` (L1PCTL := 0). Hence the stock `ACTLR=00000040` [CAM] `HWPROBE-4:23,292,308` + [STATIC].
- **Under Linux EG never runs**, so the reset value survives: `ACTLR=0x6040` on both cores in every camera log (run43 `KERNLOG.TXT:53,59,81` and all 100 `ACTLR=` lines in camera-runs) [CAM].
- Measured gain on the camera: stock `0x40` → with prefetch `0x6040`: **4 MB memcpy 139 → 398 MB/s, reads 169 → 562 MB/s** (×2.9–3.3), write-read verified, `ACTLR_RESTORED_OK=1` [CAM] `HWPROBE-4:711-720`.
- Consequence: **nothing needs to be enabled under Linux** — the speed-up is already active. NKA apps inside the stock firmware must enable it manually (as HWPROBE-4 did).
- Not done [PLANNED]: a long run (live view, recording) with prefetch on — the decision to run it is still open.

## 5. Things that are easy to get wrong

- **The emulator models the CPU as `cortex-a15`** [QEMU] — a modelling choice of the QEMU stand, not a claim about the silicon (the firmware never reads MIDR). See [z50-qemu-emulator](https://github.com/n510z/z50-qemu-emulator/blob/main/README.md).
- `CONFIG_NEON=y` in the kernel config is **harmless and misleading**: NEON is absent from the silicon (proven, see [fpu-neon-absence](fpu-neon-absence.md)). Recommendation — `=n` in the next build [PLANNED].
- When scanning EG images, always scan **both halfword orders**: a scan in Thumb halfword order missed the ACTLR writers (`0x1002BCE8`, `0x100126F0`); they appear in ARM order (raw scan — [data/cp15-raw-scan.txt](../data/cp15-raw-scan.txt)). EG image base `0x10020000`.

## 6. Provenance

Documents and logs of the project workspace; they are not part of the repo, except for the copies under `tools/` and `data/`.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md) — merged report of the research series of 2026-12-04.
- workspace: [HWPROBE 1](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-1-2026-11-14.TXT) · [HWPROBE 3](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-3-2026-11-14.TXT) · [HWPROBE 4](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-4-2026-11-14.TXT) — raw camera logs (the `HWPROBE-4:N` lines in the tables above).
- workspace: [`mv10/apps/hwprobe/hwprobe.c`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/hwprobe/hwprobe.c), scripts [`mv10/apps/build_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/build_hwprobe.py) and [`mv10/apps/test_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/test_hwprobe.py) — source of the camera probe, its build script and its stand; copies in [tools/hwprobe/](../tools/README.md).
- workspace: [`Z:\proshivka\mv10\docs\01-HARDWARE-LIMITS-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/01-HARDWARE-LIMITS-RU.md) and [`mv10/evidence/irq-name-table-z50-z6-z30.txt`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/irq-name-table-z50-z6-z30.txt) — the RAM map and the IRQ tables.
- workspace: [`линукс/out/camera-runs/run28-20261122-150326/KERNLOG.TXT`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/run28-20261122-150326/KERNLOG.TXT) and [`Z:\proshivka\линукс\out\camera-runs\run43-20261123-003209\KERNLOG.TXT`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/run43-20261123-003209/KERNLOG.TXT) — Linux kit logs.
- workspace: [`Z:\proshivka\mv10\docs\08-HWPROBE-AND-LINUX-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/08-HWPROBE-AND-LINUX-RU.md) — probe and methodology write-up.
