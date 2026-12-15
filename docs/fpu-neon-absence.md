# The Nikon Z50 has no FPU/NEON — the proof and why it matters

[Русская версия](fpu-neon-absence.ru.md)

Part of **z50-cpu-perf** · Proven 2026-12-04.

**Status: proven** — not "no access" but "absent from the silicon". The proof rests on three legs, each with its own class: the register behaviour on the camera [CAM], the absence of any enabling code in the firmware [STATIC], the TRM rule [TRM]. Classes: **[CAM]** camera, **[STATIC]** EG/BootLoader statics, **[TRM]** Cortex-A7 MPCore TRM r0p3 (DDI 0464D), **[UNI]** Unicorn stand, **[HYP]** hypothesis, **[PLANNED]** planned, not done. The full table is in the [README](../README.md).

## 1. The TRM rule the proof rests on

- **CPACR** (TRM 4.3.32): common to Secure/Non-secure, accessible from PL1. Fields cp11/cp10: *"If FPU and Advanced SIMD are not implemented, this bit is RAZ/WI"*. On the Cortex-A7, bits [31:30] are **ASEDIS** and **D32DIS**: "If FPU is implemented and Advanced SIMD is not implemented, this bit is RAO/WI. If FPU and Advanced SIMD are not implemented, this bit is UNK/SBZP".
- **NSACR** (TRM 4.3.34): the same RAZ/WI rule for cp11/cp10 when FPU and SIMD are absent; writable only from Secure PL1.
- So the observed CPACR/NSACR behaviour distinguishes exactly three silicon configurations.

## 2. The three configurations vs what the camera shows

| Configuration | What Secure PL1 would read | What the camera shows |
|---|---|---|
| FPU + NEON implemented | cp10/cp11 in CPACR and NSACR hold writes; ASEDIS/D32DIS writable | not the case: writes do not hold [CAM] |
| FPU without NEON | ASEDIS/D32DIS always 1 (RAO); cp10/cp11 writable | not the case: CPACR reads 0 [CAM] |
| **Neither FPU nor NEON** | cp10/cp11 RAZ/WI in both; ASEDIS/D32DIS UNK/SBZP | **exactly this** [CAM] |

## 3. Hardware facts [CAM]

1. The core is in Secure mode, so Secure rules apply: `HWPROBE-4:460-462` (`SCR_READ_UNDEFINED=0`, `SCR=00000000`, `STATE=SECURE`); Linux run28 `KERNLOG.TXT:52,58` — an NSACR write does not trap on either core.
2. **CPACR cp10/cp11 ignore writes**: `HWPROBE-4:41` `CPACR_WITH_FPU=00000000`; `:294`, `:310` `CPU0_CPACR=00000000`, `CPU1_CPACR=00000000`; Linux `KERNLOG.TXT:52,58` "CPACR 0x0 -> 0x0 (cp10/cp11 stay off)"; kernel verdict `:64` "VFP support v0.3: not present" — a consequence of the same fact (reading FPSID traps because cp10 access never turned on).
3. **NSACR cp10/cp11 ignore writes** (wrote 0xC00, read back 0) — the same lines 52/58, both cores.
4. **The SIMD-disable flags do not hold a 1**: the firmware kernel start writes 1s into CPACR bits 31:30 (§4), yet the camera reads `00000000` (`HWPROBE-4:24,40,294,310`; HWPROBE-3 the same lines). This rules out "FPU without NEON".

## 4. The firmware disables VFP itself [STATIC]

A scan of both images (EG 31.4 MB, base `0x10020000`; DSC BootLoader dump `0x10000000–0x10020000`) for CPACR/NSACR/ACTLR in **both halfword orders** ([data/cp15-raw-scan.txt](../data/cp15-raw-scan.txt)):

| Register | Sites | Where |
|---|---|---|
| CPACR | 2 reads + 2 writes — one routine, two copies | `0x100356F0/0x100356FC` (unreferenced copy) and `0x10035718/0x10035724` (kernel start) |
| NSACR | 2 + 2, same places | `0x100356E4/EC` and `0x1003570C/14` |
| ACTLR | 1+1 in EG (`0x1002BCDC/E8`, crt0), 1+1 in the bootloader (`0x100126E8/F0`) | see [proven-cpu-facts](proven-cpu-facts.md) §4 |
| VMRS/VMSR | **0 real** | 6 raw matches outside functions, decode to nonsense |

The kernel start at `0x10035708` (called from `0x100200A4`), per CPU:

```
1003570C  mrc p15, 0, r0, c1, c1, 2     ; NSACR
10035710  bic r0, r0, #0xc00            ; cp10/cp11 for Non-secure: disable
10035714  mcr p15, 0, r0, c1, c1, 2
10035718  mrc p15, 0, r0, c1, c0, 2     ; CPACR
1003571C  bic r0, r0, #0xf00000         ; cp10/cp11: disable
10035720  orr r0, r0, #0xc0000000       ; ASEDIS = 1, D32DIS = 1
10035724  mcr p15, 0, r0, c1, c0, 2
10035728  isb sy
```

The only CPACR/NSACR code in EG is a **disable**; no enabling code exists in the image. There are no VFP/NEON instructions: the strict scan ([data/z50-strict-scan.txt](../data/z50-strict-scan.txt): 0 VMRS/VMSR, 0 NEON, 9 false "VFP" decodes) and two control passes of a repeat scan made by the consolidated check ([data/vfp-scan-own-mode.txt](../data/vfp-scan-own-mode.txt)): every "hit" is an ARM `bx lr` tail (E12FFF1E), TBB/TBX jump tables (capstone prints them as vtbl/vtbx), or Thumb decoded in ARM mode. Method caveat: a linear pass cannot reliably tell the mode, so "no VFP code" also rests on zero VFP register transfers and on the hardware: on this CPU any VFP instruction is Undefined.

## 5. MVFR is unreadable by design — and that is not a gap

VMRS itself requires cp10 access; on an FPU-less core, FPSID/MVFR0/MVFR1 are architecturally unreadable. The earlier "MVFR never read — a gap" status is withdrawn. (For scans: VMRS encodings carry the register in bits 19:16, as in QEMU v9.2.0 `vfp.decode`: FPSID `0xEEF00A10`, MVFR1 `0xEEF60A10`, MVFR0 `0xEEF70A10`, MVFR2 `0xEEF50A10` — ARMv8 only, FPEXC `0xEEF80A10`.)

## 6. HWPROBE5 — an optional one-run confirmation

`tools/hwprobe5/` (source [hwprobe5.c](../tools/hwprobe5/hwprobe5.c), ready `HWPROBE5.NKA` — 5852 B, sha256 `46df911c9a757bd7f33873d10bdc97afc307769b72d0ad71627ebf382a7159bd`; to run, the file is renamed to `SNAKE.NKA` — **the decision to run it is still open [PLANNED]; never run on the camera**). One run writes `A:\HWPROBE5.TXT`: ID registers, then per core SCR, an NSACR write, three CPACR writes, a VFP and a NEON instruction under the stock CPACR; only if access held — VMRS/MVFR, FPEXC.EN, computational proofs. Verdict line `FPU_PRESENT=`: `0` Secure and RAZ/WI (no FPU), `1` FPU present, `2` unknown.

The stand [test_hwprobe5.py](../tools/hwprobe5/test_hwprobe5.py) (Unicorn 2.1.4, cortex-a7 model with real VFP/NEON) [UNI]: three scenarios — with FPU 27/27 (`FPU_PRESENT=1`), **without FPU 23/23 (`FPU_PRESENT=0` — the expected camera answer)**, Non-secure 23/23 (`=2`). Writes only CPACR/NSACR/VBAR/FPEXC (restored), no ldrex/strex, touches no devices. Model quirks live on a separate page: [unicorn-bench-appendix](unicorn-bench-appendix.md). **The model is not a hardware proof**; expected camera output: `FPU_PRESENT=0`.

Corrected errors of the first HWPROBE5 version: the "MVFR2" word actually read MVFR0 into r1 (correct word `0xEEF50A10`); in scenario 3 the VMRS ran with CPACR off (fixed: cp10/cp11 enabled for the scenario, restored last).

## 7. Why this matters in practice

### 7.1 For Linux userspace

- Everything that runs on the camera is **soft-float** (ARMv7 EABI, hard-float flag 0x400 cleared; cross-build `GOARM=7,softfloat`).
- **armhf binaries (Debian/Ubuntu hard-float) will not run at all** — the CPU cannot execute VFP instructions in any mode. Packages must be **armel** only. This constrains browser/mpv/library choices to prebuilt armel builds or your own builds.
- Browser verdict of the Linux investigation: Chromium/Firefox unavailable (no soft-float builds); realistic — NetSurf-fb, WebKitGTK armel (slow), our Go UI + yt-dlp/Invidious + mpv 360p [HYP] (never measured). See [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md).
- `CONFIG_NEON=y` with NEON absent is harmless but misleading (drivers with NEON paths will silently break); set `=n` in the next build [PLANNED].

### 7.2 For codec maths

- Any float in a hot path is a soft-float call (penalty roughly ×10–30 on FP loops [HYP]); codec code must be **integer/fixed-point**, like the vendor RTOS codecs.
- For the encoder budget see the sibling repo [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.md) (encoder at `0x24070000`); the hardware **decoder** of the same block exists (IRQ 110 in firmware numbering, handler `0x102bed12` reads `0x24070c28`, writes `0x24070c30`; the SDK ships `fj\movie\h264\src\h264_decode.c`) — the claim "no decoder in the SDK" from the HW sub-investigation report was refuted by the consolidated check.
- NEON acceleration (IDCT, motion compensation, YUV conversions) is impossible even in theory — only integer ARM/Thumb-2 and DMA.

## 8. Corrected errors (do not rely on these)

1. "The ACTLR-writer scan found nothing" — the scan ran in Thumb halfword order; in ARM order the writers exist (`0x1002BCE8`, `0x100126F0`).
2. Words `0xEE010F41` as "ACTLR writes" — wrong: ACTLR is `c1,c0,1` → `0xEE01xF30`.
3. CPACR bits 31:30 were called TTA/TFP — on the Cortex-A7 they are ASEDIS/D32DIS.
4. Advice to "read MVFR via `MRC p15,0,Rt,c0,c7,0/1`" — not an architectural form on Cortex-A7; VMRS only.
5. "The bootloader does not touch clocks" — wrong (pin-mux selectors `0x04280030–0x44`), see [clock-tree](clock-tree.md).

## 9. Provenance

Documents and data of the project workspace; they are not part of the repo, except for the copies under `tools/` and `data/`.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md) (§1, §2) — summary of the research series of 2026-12-04.
- workspace: [`isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon) — probe, stand, scans; data copies in `data/`, code in [tools/hwprobe5/](../tools/README.md).
- workspace: `C:\tmp\z50-r3\work\coord\trm-a7\cortex-a7-r0p3_djvu.txt` (local only) — local text extraction of the TRM (lines 10096–10255 — ACTLR/CPACR); the original is the public ARM document DDI 0464D.
