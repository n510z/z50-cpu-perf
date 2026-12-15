# SD card in early boot tests

[Русская версия](sd-card-bottleneck.ru.md)

> The [later camera test](https://github.com/n510z/z50-linux/blob/main/research-2026-12/linux3/docs/25-RETRO-SNES-EARLY4-RU.md) measured about 10.5 MiB/s with direct reads of 48 MiB in 4.49 and 4.56 s. The 3–5.5 MB/s estimate concerns early boot. A 12.5 MHz cap for this build is unconfirmed.

Part of **z50-cpu-perf** · Data from r88/r89/r98 (2026-12-03/04).

Classes: **[CAM]** camera, **[STATIC]** our code/configs, **[SDK]** vendor source, **[HYP]** hypothesis, **[QEMU]** execution in the emulator, **[PLANNED]** planned, not done. The full table is in the [README](../README.md).

## 1. The card reaches the kernel only at second 25 [CAM]

`z50_sd_handover` does `msleep(20000)` after late init (`z50-stage-led.patch`, line ~1957). The r88 log: `z50: alive 20s` → `hand-over` at 25.1 s → `mmc0` at 25.2 s → `mmcblk0 open` at 25.6 s. Before that, `/init` prints `journal: waiting for /dev/mmcblk0p1` every 2 s, and the desktop assembly just polls for the card — **~18 of the 57.7 s `image-verified` is dead waiting**.

## 2. Boot timeline to the desktop [CAM] (r98)

| Marker | Time | What happens |
|---|---|---|
| `init.enter` / `filesystems.ready` | +7 s | before that the kernel takes ~4.5-4.6 s (`kernel.enter → exec-init`; 1.9 s in QEMU [QEMU] — the gap is the printk console to the card) |
| `display.first-frame desktop-splash` | ~+10 s | JPEG wallpaper, first frame on the LCD |
| `desktop.image-verified elapsed=57.72s` | +64.9 s | SHA-256 of DESK93.SFS, 215,404,544 B read and verified → **3.73 MB/s** |
| `desktop.media-ready elapsed=1m25.90s` | +92.9 s | second layer, 83,763,200 B → **2.97 MB/s** |
| `desktop.mount-ready` | +97.1 s | tmpfs + squashfs + overlay |
| `desktop.x11-ready elapsed=1m59.44s` | +2:06 | cold start of Xvfb/JWM/XFCE ≈ 29 s |
| **Power-on → desktop total** | **~2:10 + bootloader** | target after the fixes — 35-60 s [HYP] |

Of the ~86 s spent reading 299 MB of the two desktop layers, most is the card stream itself, less — SHA-256 (~20-26 MB/s per soft-float core [HYP]) and contention with printk log writes to the same card (`z50.logdev=/dev/mmcblk0p1`, fsync per line) [STATIC]. The real card throughput: **3-5.5 MB/s** (the "3.73" estimate is understated by the card wait: 215 MB in ≤39 s ≈ 5.5 MB/s).

## 3. The card clock is capped by the driver itself: what is measured, what is derived

**Which clock is meant.** The SD bus clock of the card the kit boots from (the boot card): controller `mmc@2a100000` (SDHCI at `0x2A100000` [STATIC]), 4-bit bus. It is not the driver's "core clock" (50 MHz is the input frequency the driver divides), not the CPU clock, and not the Wi-Fi SDIO controller.

**Measured on the camera [CAM]:**

- the log line `z50: sd: CR_SET 0x0 CAPS 0x21ea0000 CDR 0x1 WP_CD 0x6 -> core clock 50000000 Hz`. It records two things: the controller registers read as zero where the reference frequency should be (`CR_SET` and the reference field in `CAPS`), i.e. **the true reference frequency is unknown**; and the driver was handed the **fallback** value of 50 MHz, which our glue `z50_sd_clocks` substitutes as the "core clock";
- the read speed of 3-5.5 MB/s (`2).

**Derived, not measured [STATIC]:**

- the maximum bus clock = 50 MHz / 4 = **12.5 MHz** — that is how `sdhci_milbeaut_get_max_clock` of the vendor driver works (it returns core/4; checked in the 4.19 tree; our 6.1 build cannot be checked locally — no driver sources in the snapshot);
- on a 4-bit bus that is 6.25 MB/s theoretical — exactly the observed order;
- the clock on the card bus itself was never measured — neither with a scope nor by reading the controller divider.

**Status [HYP].** The 25 MHz DT value limits the request. The 4.19 formula cannot establish the actual 6.1 controller frequency. See the [clock analysis](https://github.com/n510z/z50-linux/blob/main/docs/sd-card-speed.md).

## 4. What to do (ordered by gain per unit of risk)

Everything listed is a proposal, nothing has been applied [PLANNED]; the effects are estimates [HYP].

| # | Change | Effect | Risk |
|---|---|---|---|
| 1 | Make the hand-over delay a parameter `z50.sdhandover_ms=` (default 2000-3000 instead of 20000) | −12…17 s | low: the first-second log reaches the card differently |
| 2 | `loglevel=7 → 3` in bootargs (DTB only) | −5…7 s of kernel time + less contention with the reads | none for the system; KERNLOG.BIN keeps only errors |
| 3 | Raise the card clock: measure first (`sha256 DESK93.SFS` before/after `write /proc/sys/kernel/printk 3`), then experiment: find the true reference → tell the driver; otherwise patch `/4` → `/1` in `get_max_clock` + `max-frequency = <50000000>` | −40…60 s on layer reads | low: CRC errors = read errors, no hardware danger |
| 4 | Mount before verify: mount DESK93.SFS immediately, verify SHA in the background; on mismatch — unmount + banner | −45…50 s to first desktop | medium: explicit behaviour with a corrupt card |
| 5 | X before the media layer: mount apps.sfs in the background | −25…28 s | low |

Items 1-4 combined [HYP]: desktop in roughly 35-50 s after power-on instead of ~2:10.

## 5. Measurements worth taking (stage A) [PLANNED]

1. `sha256 /run/z50-log/DESK93.SFS` (215 MB) — before and after `write /proc/sys/kernel/printk 3`: the printk-contention share.
2. `sha256 /run/z50-log/M22A9C5A.000` (16 MB) — a second point.
3. A loglevel 7/3 pair of runs — check whether the 4.66 s `exec-init → Run /init` gap disappears (hypothesis: it is the same card console, printk PIO writes, not async-probe waiting [HYP]).

## 6. Kernel/bus: related facts

- M10V school: SD (uhs1clk0) is fed from PLL7 (1600 MHz), dividers 2..16 → SDHCI base up to 800 MHz [SDK `clk-milbeaut.c:240-253`] — the "12.5 MHz" limit is clearly a software one (fallback input frequency + the driver's divider), not wiring.
- SDHCI on the Z50: `0x2A100000` [STATIC]. The kernel console writes to the card via PIO — every printk is a sector write [STATIC].

## 7. Provenance

Documents and logs of the project workspace; they are not part of the repo.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\COORD-SUMMARY-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/COORD-SUMMARY-RU.md) `0.1, `1.4.
- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\ui-perf\REPORT-RU.md`, §1](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/REPORT-RU.md#1-время-загрузки-до-рабочего-стола-по-этапам) (full timeline and arithmetic).
- workspace: [`линукс/out/camera-runs`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/linux-r1-r102/out/camera-runs) — camera logs (r88/r89/r98).
- Kernel and DTB — the repo [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md).
