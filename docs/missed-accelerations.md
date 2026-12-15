# Missed accelerations: what the SoC can take off the CPU's hands

[Русская версия](missed-accelerations.ru.md)

Part of **z50-cpu-perf** · Result of the research series of 2026-12-04 (HW sub-investigation + consolidated check).

Context: the system is CPU-bound — ~205 % of 200 % (two cores) busy at idle; the whole UI path is a software BGRA→YYUV conversion into the scan-out buffer at `0xDFC00000`. Classes: **[CAM]** camera, **[STATIC]** statics/our code, **[SDK]** vendor source (path+line), **[HYP]** hypothesis/estimate, **[PLANNED]** planned, not done. The full table is in the [README](../README.md).

## 0. The headline finding

The JDS DISP display engine can scan out **RGBA8888 directly** (GRIDT.IFMT=0), plus RGB565; the vendor OSD draws into the RGBA layer and keeps YYUV only for the live image [SDK]. Our CPU-side RGBA→YYUV pipeline is **unnecessary** — and instead of a new kit, one existing command suffices: `write /run/lcd-mode rgba bars` ([lcd_diagnostic_linux.go](https://github.com/n510z/z50-linux/blob/main/lcd_diagnostic_linux.go), lines 85-101; values `0x30000`, IPO `0x03000102`, stride 2880; `rgb565` also exists: `0x30003`, `0x03020100`, 1440). The hardware result of this command is **unrecorded** — the cheapest of the experiments still to be made [PLANNED]. If the colours are wrong, neutralise the GRY2R matrix (`0x20146840-48`).

## 1. Accelerator rating (gain / effort / risk)

The expected gains in the whole table are estimates, not measurements on the camera.

| # | Accelerator | Evidence | Expected gain | Status |
|---|---|---|---|---|
| 1 | **RGBA8888 scan-out** (GRIDT `0x20146200`: IFMT=0; GRIPO `0x20146210`; GRSA0 `0x20146440`; stride `0x20146500`) | [SDK] `im_disp.h:278-284`, Ricoh GR III `disp8m-fb.c:92-107,357-384`; our registers match 1:1 | **−40-50 % CPU** (conversion+copying disappear; 1.38 MB/frame copy ≈ 3.5 ms) | the `lcd-mode rgba` command is already in the kit, outcome unmeasured [PLANNED] |
| 2 | **Xvfb straight into scan-out** (fbdir→mmap, copy only dirty rows) | [STATIC] `xdesktop_linux.go` already tracks dirty | included in #1 (≤1-2 % CPU) | candidate C1 — already in the z50-linux tree (see [ui-speedup-candidates](ui-speedup-candidates.md)) |
| 3 | **10 hardware OSD sprites + cursor blinking** (GRISIZE/GRSA/GRASA/GRDSTA `0x20146580+`, GRAREN `0x201465C0`, GRBLINK `0x201465E0`) | [SDK] `__jdsdisp_grch.h:365-402` | sprite redraw instead of a full frame — single ms; blinking is hardware | not started [PLANNED] |
| 4 | **Hardware bilinear scaling** (LRSZ/GRRSZ `0x20146810-1C`, GRSCCTL `0x20146214`) | [SDK] `im_disp.h:557-559` | scale/preview without CPU | not started [PLANNED] |
| 5 | **CSC Y2R/R2Y** (GRY2R `0x20146840`; R2Y `0x20145490`, Y2R `0x201454F0`; YCAL/CBCAL/CRCAL) | [SDK] `__jdsdisp_dcore.h:400-468` | colour conversion without CPU | not started [PLANNED] |
| 6 | **GEVG GPU (SMAPH-F, OpenVG 1.1)**: EG exposes 111 vg\* + 9 vgu\* + 49 egl\* entries; IRQ 97/98/99; the command format is fully known ([`emulator\emulator\qemu\nikon-z50-gpu.h`](https://github.com/n510z/z50-qemu-emulator/blob/main/workspace-2026-12-16/emulator/qemu/nikon-z50-gpu.h)) | [STATIC] entry tables `evidence/z50-openvg-egl-entry-table.txt` | −30-60 % CPU of UI rendering [HYP] | **dead end until the doorbell (MMIO kick) is found** — the main gap; the RTOS SDK has no GPU at all; m10v_mono has no drivers/gpu |
| 7 | **XH2D — hardware 2D blitter**: MD_COPY, MD_FILL (fixed-dest fill), downsample 1/2..3/4, **hardware histogram** | [SDK] `im_xch.h:44-95,306-410` | thumbnails/fills/histograms without CPU | base address on the Z50 not found; 2-3 days of work after finding it |
| 8 | **JPEG codec**: encoder+decoder, Set_Quality, **Set_Down_Sampling_Rate** (decode-with-shrink — instant previews) | [SDK] `im_jpeg.h:618-829`; IRQ 73/74 | JPEG decode: seconds in software on an A7@400 without NEON → milliseconds in hardware [HYP] | block not located on the Z50 (IRQs in the table) |
| 9 | **H.264 decoder** `0x24070000`: IRQ 110 (firmware numbering; in the name table it is H264/78 — different numbering schemes), handler `0x102bed12` reads `0x24070c28` | [STATIC] + [SDK] `fj\movie\h264\src\h264_decode.c` — **the decoder is in the SDK** (correction of the consolidated check: the HW sub-investigation report was wrong here) | video decode without CPU; the frame lands in the YYUV L-layer = LIDT=0 | see the sibling repo [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.md) (encoder and budget) |
| 10 | **DMA**: XDMAC does mem-to-mem out of the box (`milbeaut-xdmac.c:364-369`); HDMAC — fixed-dest fill (`dd_hdmac.h:270-347`) | [SDK] | background copies/fills without CPU cycles | XDMAC/HDMAC addresses on the Z50 not yet probe-confirmed |
| 11 | **MXIC QoS** — port priorities of the bus arbiter (`im_mxic.h:1056-1175`) | [SDK] | less UI jitter under DMA load | not started [PLANNED] |
| 12 | **42 hardware face frames** (FFDSTA `0x20145800+`, FFDISPEN) | [SDK] `__jdsdisp_dcore.h:667-726` | debug overlays/rectangles for free | not started [PLANNED] |

The files [`emulator\emulator\qemu\nikon-z50-gpu.h`](https://github.com/n510z/z50-qemu-emulator/blob/main/workspace-2026-12-16/emulator/qemu/nikon-z50-gpu.h) and `evidence/z50-openvg-egl-entry-table.txt` come from the project workspace (the emulator and the reverse-engineering tables); they are not part of the z50-cpu-perf repo.

## 2. Kernel: what vendors do that we do not

| Option | Our r98 | Socionext 4.4.15 | GoPro GP2 4.19 | Ricoh GR III |
|---|---|---|---|---|
| PREEMPT | **PREEMPT_NONE** | y | y | y |
| HZ | **100** | 100 | NO_HZ_FULL | NO_HZ_FULL |
| Optimization | **-Os** | -Os | -Os | -Os |
| THUMB2 | **no** | y | y | y |

Recommendation [PLANNED] (the config has not been changed yet): `CONFIG_PREEMPT=y`, `CONFIG_HZ=250`, `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y`, `CONFIG_THUMB2_KERNEL=y` (a separate step — rebuild + loader retest), `CONFIG_JUMP_LABEL=y`; plus `CONFIG_NEON=n` (see [fpu-neon-absence](fpu-neon-absence.md)) and `CONFIG_PERF_EVENTS=y` (the PMU counts — `BY_PMU=4000`). Build details live in the sibling repo [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md).

## 3. How "related" cameras solve the same problem [SDK]

- **Ricoh GR III** (M10V, GPL release): kernel 4.4.15 `milbeaut_ricoh_defconfig` (PREEMPT+THUMB2+NO_HZ_FULL); display — the same `disp8m-fb.c`: MAIN=YVYU (live), OSD0/OSD1 = ARGB8888/XRGB8888. **The UI draws straight into the RGBA layer over video, no X11, no conversions.** GR IV — linux 5.15.182.
- **GoPro HERO7/GP2** (linux 4.19.124, M10V): PREEMPT + THUMB2 + NO_HZ_FULL_ALL in `milbeaut_m10v_defconfig`.
- A vendor M10V product with a UI: **Qt/Embedded (QWSServer) on the framebuffer** (`m10v_HDMI_UI`, `main.cpp:10-13`) — how to live without X11.
- The GR III screen is bigger than ours, yet its smoothness comes not from pixels: from the absence of conversions and hardware layer blending.

## 4. The honest "not found" list

- **GEVG in the RTOS SDK**: no headers/driver anywhere (`MILB_API\include`, `MILB_Header`, `fj\`, `basefw\ip\`, the `top.c` clock lists); `m10v_mono` has no `drivers/gpu`. The only driver source is our own RE of EG.
- **MMIO doorbell of the GPU** — not found (the main gap; without it the block is dead).
- **Hardware rotation** in JDS DISP — not found (no rot fields in the SDK or disp8m); rotation is done by GEVG or the CPU.
- Drivers for **MPO (86) / PSPR (88) / SFLT (92) / LLI (95) / TM (83)** are not in the SDK — identification by IRQ names [HYP].

## 5. Order of work (the minimal path to "it flies") [PLANNED]

1. RGBA scan-out trial (1 command + reboot; if colours are wrong — 4 IPO permutations).
2. Skip the Go conversion — candidates C1/C2 are already in the z50-linux tree.
3. Kernel r99: the 5 options from §2.
4. Then: OSD sprites → second GR layer (OSD1 `0x20147000`) → scaling → GEVG (after the doorbell) → XH2D/JPEG/DMA.

## 6. Provenance

- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\hw-accel\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/hw-accel/REPORT-RU.md) — the full report with addresses and line numbers.
