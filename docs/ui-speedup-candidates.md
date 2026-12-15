# UI: why it feels like "slideshow/RDP" and what is ready for the speed-up (C1-C4)

[Русская версия](ui-speedup-candidates.ru.md)

Part of **z50-cpu-perf** · Research series of 2026-12-04 (UI sub-investigation).

Classes: **[CAM]** camera, **[STATIC]** our r98 code, **[QEMU]** emulator, **[HYP]** estimate (arithmetic in the primary source), **[PLANNED]** planned, not done. The full table is in the [README](../README.md).

## 1. Three separate problems [CAM]

| Problem | Measured | Cause |
|---|---|---|
| **Slow boot** — desktop after ~2 min (`desktop.x11-ready elapsed=1m59.4`, r98) | 86 s reading/verifying 299 MB of layers from the card; ~29 s cold start of Xvfb/JWM/XFCE | the card appears at second 25 and reads 3-5.5 MB/s (see [sd-card-bottleneck](sd-card-bottleneck.md)) |
| **Low frame rate** | ~205 % of 200 % busy at idle: `init` 40.8 %, `exe` 48.9 %, Xvfb 20.9 % (r98-live-cpu) | every frame is a BGRA→YYUV conversion on the CPU (35-50 ms of one core), a 25 Hz whole-frame compare, a 250 µs key-polling loop |
| **Input latency** — median ~320 ms (r83) | a click carries a fixed +77 ms (`input.py:73-74`: press 12 ms / release 65 ms) | the frame is found by polling; PREEMPT_NONE + HZ=100 (up to 10 ms per tick; a 41 ms hrtimer spike is visible in QEMU [QEMU]) |

### Full-frame cost (in r98) [STATIC]+[HYP]

compare 2×1.38 MB (5.5-9 ms) + RGBA recolour (≤4-6 ms) + encoding 345,600 `color.RGBToYCbCr` soft-float calls (30-43 ms — the most expensive part) + writing 691 KB to the uncached scanout (4.6-6.9 ms) ≈ **35-50 ms of one core** at a 25 Hz scan rate.

## 2. Candidates C1-C4: what they change and what state they are in

| Candidate | File | What it does | Effect (estimate) [HYP] | State as of 2026-12-05 |
|---|---|---|---|---|
| **C1** | `xdesktop_linux.go` | X-frame scan without a full RGBA mirror: changed rows are encoded straight from Xvfb BGRA (`encodeXRows`); `f.rgba` lives only under the cursor (`syncXCursor`) | −8-15 ms of recolouring per full frame | **already in the z50-linux tree** |
| **C2** | `lcd_pixels.go`, `menu_render_linux.go` | paired integer encoder `lcdYCbCrPair` — **bit-exact** vs stdlib (golden test `lcd_pixels_pair_test.go`, 200,000 random pairs); `encodeXRows` — direct BGRA→YYUV with repeated-pair skip | encoding 30-43 → 10-15 ms; full frame ~40 → ~25-30 ms | **already in the z50-linux tree** |
| **C3** | `journal_linux.go` | after `init.enter` the printk console drops to level 4 (`syscall.Klogctl`); the bootargs key `z50.loud` restores the bootargs loglevel | −1.5-3.5 s of kernel time + removes contention with layer reads | **not in the tree**: delivered by the patch [`ui-candidates.patch`](../tools/ui-candidates/ui-candidates.patch) [PLANNED] |
| **C4** | `lcd_linux.go` | LCD replay pause from bootargs `z50.pokedelay_us=N` (default 2000 µs = the previous behaviour, minimum 100) | up to −1.9 s of replay at `z50.pokedelay_us=300` | **not in the tree**: delivered by the patch [`ui-candidates.patch`](../tools/ui-candidates/ui-candidates.patch) [PLANNED] |

**Why C1 and C2 are not part of the patch.** File comparison with the z50-linux tree (2026-12-05): `menu_render_linux.go` and `lcd_pixels_pair_test.go` are byte-identical to the proposed versions, `lcd_pixels.go` differs by one word in a comment, and `xdesktop_linux.go` carries the same changes developed further (incremental row scanning with a time budget, `syncXCursor` reading `f.previous`, the video plane server). Putting the older versions of these files into the patch would roll back newer edits.

**How to apply C3 and C4.** The patch lives in [tools/ui-candidates/](../tools/ui-candidates/README.md) and is applied in the root of the z50-linux repo:

```
cd z50-linux
patch -p1 --dry-run < ../z50-cpu-perf/tools/ui-candidates/ui-candidates.patch
patch -p1 < ../z50-cpu-perf/tools/ui-candidates/ui-candidates.patch
```

Then build as usual ([z50-linux, docs/build](https://github.com/n510z/z50-linux/blob/main/docs/build.md)). C3 takes effect right after the rebuild; C4 is tuned through bootargs after the same rebuild (`z50.pokedelay_us=300` — faster LCD replay, watch `lcd.scanout-ready`; on failure return to 2000), without another rebuild. `z50.loud` in bootargs brings back the verbose printk console.

**What is verified.** 2026-12-04, sources of the linux-r98-responsive kit with all four candidates: host tests **10/10 PASS**; cross-build `GOOS=linux GOARCH=arm GOARM=7,softfloat` — ok (ELF ARMv7 soft-float, hard-float flag cleared). 2026-12-05, the current z50-linux tree: the C3+C4 patch applies byte-exactly, the added code compiles for linux/arm soft-float, the new unit test passes (details and the base hashes are in the folder README). Host measurement: full "swap+encode" frame 1.92 → 1.14 ms (×1.7) — for ratios, not absolute values. **The candidates were not measured on the camera**: no hardware results are recorded in the repo.

The source tree of the kit was not modified by this work: on 2026-12-04 only candidate files were prepared, on 2026-12-05 the patch.

## 3. The remaining levers (14, condensed) — not done [PLANNED]

| # | Lever | Effect (estimate) [HYP] | Effort/risk |
|---|---|---|---|
| 1 | Damage rectangle from XDamage (16 B in `/damage`: counter+rect; scan only affected rows; one full sweep per second) | compare 5.5-9 ms → 0.3-1 ms; idle `init` 40 % → single digits | medium |
| 2 | Mount before verify (SHA in background; on mismatch — unmount+banner) | −52 s off the critical path | medium |
| 3 | X before the media layer (apps.sfs in background) | −25-28 s | low |
| 4 | Quieter pollers: `exmcu-rx` sleep 250 µs → 4 ms / GPIO flag | −30-40 % of one core (48.9 % → ~10 %) | medium (keys +up to 4 ms) |
| 5 | XTest click delays 12/65 → 5/15 ms | −60-70 ms per click | low |
| 6 | panel-touch 32 → 50 ms; usb-recovery stat every 3 s | −5-8 % of a core | low |
| 7 | Double buffer + flip on VF (`0x20145214`/RPGEN `0x20145224`) | no tearing | medium |
| 8 | Cached scanout + `__ARM_NR_cacheflush` before present | −3-5 ms/frame | medium (must flush every frame) |
| 9 | Slimmer desktop: no xfsettingsd/xfconfd; Clock without animation | −4-6 % of a core, −1-2 s of startup | low |
| 10 | Kernel r99: `-O2`, PREEMPT, HZ=250, PERF_EVENTS, NEON=n; Thumb-2 separately | −5-15 % kernel/startup time | medium |
| 11 | browser.py from sh instead of python3 (or freeze the venv into the layer) | −5-10 s to open the browser | medium |
| 12 | WebKit/Xvfb 16-bit + `lcd-mode rgb565` | X-frame traffic halved; conversion may vanish | medium-high (16-bit visual glitches) |
| 13 | Direct RGBA scan-out (`lcd-mode rgba`) | −40-50 % CPU of the UI path | low (see [missed-accelerations](missed-accelerations.md)) |
| 14 | Scan-out via DMA/OSD sprites | see [missed-accelerations](missed-accelerations.md) | medium |

## 4. Staged plan [PLANNED]

The plan has been proposed; the decision to carry it out is still open.

- **Stage A** (immediately, no builds): boot timing; poller identification (`cat /proc/{1,79,81,82,105}/cmdline` + `stat` every 60 s); card speed (`sha256` of DESK93); `write /run/lcd-mode rgba bars`; read the remaining clock windows (0x10 chunks with a log); HDMI read-only (R5).
- **Stage B** (one kit, r99): bootargs `loglevel=3`; `z50.sdhandover_ms=`; candidates C3/C4 (C1/C2 are already in the tree); XTest delays; X before media; card clock; key poller; kernel `-O2`/PREEMPT/HZ=250/PERF_EVENTS/NEON=n; Thumb-2 separately.
- **Stage C**: RGBA scan-out in Go (neutralise GRY2R, IPO permutations).
- **Stage D**: HDMI (runbooks R5→R6 in the report [`probes-hdmi\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/probes-hdmi/REPORT-RU.md) of the project workspace).
- **Stage E**: overclocking — read-only (see [overclock-dead-ends](overclock-dead-ends.md)).

## 5. Success criteria of the series [HYP]

Target values (not results already achieved): `x11-ready` ≤ 65 s; full desktop frame ≤ 25 ms (via `perf max_cursor_us`); idle `init`/`exe81` < 10 % each; `sha256 DESK93` ≥ 10 MB/s with a quiet console.

## 6. Provenance

Documents and logs of the project workspace; they are not part of the repo, except for the patch under `tools/ui-candidates/`.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\ui-perf\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/REPORT-RU.md) — the full breakdown (frame path step by step, CPU percentages, google.com by seconds, the §6 measurement plan).
- workspace: [`isledovania/2026-12-04-perf-overclock/ui-perf/candidates`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/candidates) — the original candidate files C1-C4 and the diff of 2026-12-04 (a copy of the diff is `tools/ui-candidates/r98-ui-candidates.diff`).
- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\probes-hdmi\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/probes-hdmi/REPORT-RU.md) — the HDMI runbooks (stage D).
- workspace: [`линукс/out/camera-runs`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/linux-r1-r102/out/camera-runs) — camera logs r83/r88/r98.
