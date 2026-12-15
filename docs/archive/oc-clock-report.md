# OC. Nikon Z50 CPU overclocking: all methods that can work

[Русская версия](oc-clock-report.ru.md)

> Archival document. Original: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\oc-clock\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/oc-clock/REPORT-RU.md), 2026-12-04.

Date: 2026-12-04. Assistant OC (overclock/clocks) in the "Z50 performance" project.
Target: Nikon Z50, EXPEED 6 = Socionext Milbeaut M-10V / SC2000A family, 2×Cortex-A7 r0p5 @ 400 MHz
(constant, 8 measurements by two methods [CAM]), no FPU/NEON (proven earlier), our Linux 6.1.176
with the SAPP loader. The system is CPU-bound (desktop+browser, google.com ~2 min in WebKit).

**What is new in this research series.** The main finding: EG **writes the PLL block 0x04264000**
at startup (`[0x04264000]=0x21`, `[+0x20]=0x153B0803` — not decoded earlier). Here this block is
decoded, a second, runtime EG access to it has been found (toggling of bit 3), the vendor SC2000
clock-management sources have been fully analyzed, and a complete plan of read-only + write
experiments has been drawn up. Brief conclusion: **the EG write is almost certainly NOT the CPU
PLL** (the decodings do not give 400 MHz; it is written before the DDR initialization), and the CPU
frequency register on the Z50 has not yet been found — but it is now known exactly where to look
for it (the windows 0x04264000–0x04264FFF and 0x04280000–0x04280100) and how to check it safely.
A CLKSEL10-family register (divider of the CPU branch 400↔200 MHz, with a write-enable bit) is the
most likely first candidate, if the vendor M10V layout has been preserved.

Evidence classes: **[CAM]** camera/measurements/logs, **[STATIC]** statics of our images and
disassembly, **[SDK]** vendor sources (path and line), **[WEB]** web (URL), **[HYP]**
hypothesis/estimate.
All line numbers of the vendor files have been verified by actual reading. The assistant does not
control the camera; nothing was run on it.

Contents:
- §0 Short answers
- §1 The M10V/SC2000 clock tree from the vendor sources and its mapping onto the Z50 windows
- §2 Decoding of the EG write: 0x21 / 0x153B0803 and the other 0x04264xxx literals
- §3 All overclocking methods: table
- §4 Experiment plan for the camera owner (peek stage and poke stages with rollback)
- §5 Kernel/loader: how to survive boot and attach cpufreq
- §6 Summary table and "what to decide"
- Files: `pll-rate-table.csv`, `movt_scan.txt`, scripts `<tmp>\z50-perf\oc\`

---

## §0. Short answers

| Question | Answer |
|---|---|
| Is the EG write `[0x04264000]=0x21, [+0x20]=0x153B0803` decoded? | Yes. It is the first step of the EG boot CPU **before the DDR initialization**; exactly the same pair is written by the DSC BootLoader as well. None of the three decodings of the word `0x153B0803` gives 400 MHz ⇒ this is **not the CPU frequency register**. Most plausible: the configuration of the DDR-PLL pair / their config fields (§2.2) |
| Does this mean SAPP is already "applying an overclock"? | No: SAPP (linux-r27) repeats the same write with the same value — it has already been performed by the bootloader before us anyway. A CPU frequency change is not a part of it [CAM linux-r27] |
| Where is the CPU frequency? | It is set **before** the DSC BootLoader (mask ROM or straps) — this code is not present in the available images [STATIC: EG/BL scans, §2]. The register by which it can be changed should be looked for by reading the windows 0x04264000–0x04264FFF and 0x04280000–0x04280100 (§4) |
| Can the frequency be raised **without** a search for the CPU PLL? | There is one candidate — the ACLK400 field (divider of the CPU branch): in the M10V school it is a 3-bit field in CLKSEL10 with the codes /2 and /4; the code /1 (val=0) is not described by the driver table, but the hardware field is 3 bits — an attempt at "800 MHz" is possible (§3 row 2). First the mandatory "down" test 400→200 to validate the write protocol [HYP] |
| Will the silicon allow it? | The same 28 nm school routinely runs these same cores at 650–660 MHz (SC2000: spec sheet "CortexA7-Quad 650MHz" [SDK extracts/AD04-00113-3E:60]; GP1/SC2000a "Quad ARM Cortex-A7 Running at 600MHz" [WEB gethypoxic]) — there is headroom. The core voltage is unknown (the EX MCU/ARM926 is in charge; no tables found in EG) — the main limiting factor |
| What about IPCU/ARM926 (the firmware DVFS)? | On MB86S7x the PLL1 frequency is requested by command 0x0B2 via mailbox [SDK fj_arm.h:1669]. On the Z50 the ARM926 command map is marked only for Bluetooth (groups 1/7/10/13/15/25/28 out of 115 slots, the rest "no post") [STATIC evidence/arm926-ipcu-command-map.txt]; the ARM926 firmware **does not touch** the PLL block 0x04264000, neither by literals nor by movw/movt [STATIC §2.3] — if the EX MCU has a frequency API, it sits in the unmapped slots |

---

## §1. The M10V/SC2000 clock tree from the vendor sources

### 1.1 The reference and the PLL family

| Fact | Source |
|---|---|
| The reference oscillator uclk40xi = 40 MHz (on the M10V EVB); all PLL frequencies are derived from it | [SDK] `linux-mainline-milbeaut/milbeaut-m10v-evb.dts:20-24`, `clk-milbeaut.c` (parent "uclk40xi") |
| "PLLs are set by bootloader so this driver registers them as the fixed factor" — the mainline PLL driver **does not program**, it only reads the fixed multipliers | [SDK] `clk-milbeaut.c:642-645` (m10v_cc_init) |
| Named PLLs and their frequencies: PLL2200=40×55, PLL1600=40×40, PLL1500=40/2×75, PLL1400=40×35, PLL1200=40×30, PLL1188=40×11/10×27, PLL864=40/5×108, Audio=PLL864/125×{96,98,128} | [SDK] `m10v_mono/ca7_rtos/.../MILB_API/include/dd_top.h:37-46` |
| Mainline names: pll1=1600 (40×), pll2=1200 (30×), pll6=1400 (35×), pll7=1600 (40×), pll9=1320 (33×), pll10=864 (108/5×), pll11=1500 (75/2×) | [SDK] `clk-milbeaut.c:216-223` (m10v_pll_fixed_data) |
| PLL control registers — the **PLLCNT1..9** block = base+0x30..+0x50 (M10V: 0x1D021030–0x1D021050) | [SDK] `MILB_Header/include/Top/_chiptop.h:241-401` (the union structures io_chiptop_pllcnt1..9), indices `:1992-2000` |
| PLLCNT1 (+0x30): 16 status bits PL00ST..PL11ST, DPL00ST..DPL12ST (1 = stop). PLLCNT2 (+0x34): the PLxxSEL select bits (13 of them) + PL01SSEN/PL02SSEN ("DDR PLL 01/02 Spread spectrumt") | [SDK] `_chiptop.h:241-299`; comments `dd_top.h:1452,1453,1577,1578` |
| PLLCNT3 (+0x38): P00POSTDIV[7:0], P00PREDIV[9:8], P00PLLDIV[23:16]; PLLCNT4/5 (+0x3C/+0x40): P00FNUM/P00FDEN (fractional multiplier) — the configuration of one fractional PLL (P00) | [SDK] `_chiptop.h:300-327` |
| **PLLCNT6 (+0x44): P01RATE[9:0], P01FREQ[11:10], P01MODE[12], P02RATE[25:16], P02FREQ[27:26], P02MODE[28]** — the parameters of the PL01/PL02 pair; vendor comments: P01RATE = "Get PLL 01 SSC", P01FREQ = "SSC modulation frequency" | [SDK] `_chiptop.h:328-342`; `dd_top.h:1609-1615` |
| PLLCNT7 (+0x48): P03POSTDIV0/1[3:0],[7:4], P03PREDIV[10:8], P03PLLDIV[23:16], P03OC0/OC1, D0XOC, D1XOC, DSEL — the display PLL (P03) | [SDK] `_chiptop.h:343-376` |
| PLLCNT8 (+0x4C): P04POSTDIV/PREDIV/PLLDIV; PLLCNT9 (+0x50): P10APLLDIV[1:0], P08PLLDIV[14:8], P05CHG[16] | [SDK] `_chiptop.h:377-401` |
| The separate functions Dd_Top_Start/Stop_Pll00/01/02 and Dd_Top_Start/Stop_Ddr_Pll00/01/02 — the PL01/PL02 names are called "DDR PLL 01/02" in the comments, the DPLxx family — separate PLLs (the comments in the headers are muddled) | [SDK] `dd_top.h:1452` ("Get DDR PLL 01 Stop"), `:2684-2695` (Start/Stop PLL01), `:2853-2870` (Start/Stop DDR PLL01/02) |
| The display PLL frequency formula from the disp.c table: F = 40 MHz / (P+1) × (M+1) (for example {40/5×82, P=4, M=81} = 656 MHz) — the "+1" coding school | [SDK] `m10v_ca7_rtos/.../fj/disp/src/disp.c:170-200` (the dot clock table) |
| SC2000 (SDK) programs on reboot: PLLCNT2=0x15A6 (SEL: PL01,PL02,PL04,PL05A,PL07,PL10,PL11), PLLCNT3=0x00010001, PLLCNT6=**0x10A410A4** (P01RATE=P02RATE=164, FREQ=01, MODE=0/1), PLLCNT1=0x15C6 last, then Dd_Top_Set_CRSWR_SRREQ() | [SDK] `m10v_ca7_rtos/.../fj/system/src/boot.c:541-566` (fj_reboot) |
| At startup SC2000 (SDK) writes the selectors: CLKSEL9=0x00BBBBCF, CLKSEL10=0x000002DD (ACLK400 = /2 of PLL1DIV2), the CLKSTOP1-14 stops/gates | [SDK] `boot.c:280-330` |

**An honest caveat about "PLLCNT6 = 656 MHz".** In doc 13 (§1.2) the conclusion "P01RATE=164 →
40×164/10 = 656 MHz CPU" was drawn. The vendor comments found now call the PLLCNT6 fields
"PLL01 **SSC**" and "SSC modulation frequency" (`dd_top.h:1609-1615`), and PL01SSEN — "DDR PLL 01
spread spectrum". Therefore `PLLCNT6=0x10A410A4` at SC2000 may be the **spread-spectrum
configuration of the DDR-PLL pair**, and not the CPU frequency; the arithmetic "164 ↔ 656 MHz"
(RATE = MHz×10/40) remains just one of the readings, even though it lands in the press band of
650–660 MHz. This lowers the confidence in a "ready-made" CPU frequency coding and raises the
value of reading on the camera (§4). [HYP]

### 1.2 Bus dividers (ACLK/HCLK/PCLK) and the CPU domain

| Fact | Source |
|---|---|
| The whole bus hierarchy (including the CPU/L2C/EAXI/AXI/AHB/APB domain) is fed from PLL1DIV2 = 800 MHz; ACLK400 = 800/2 | [SDK] `dd_top.h:1403-1404` (Dd_Top_Set_CLKSEL10_ACLK400, "Set AXI bus Clock Select (Set write bit internally)" = `(0x04|val)` — write-enable = the highest bit of the field); summary in `<workspace>\mv10\docs\13-OC-LINUX-AUTOLOADER-RU.md:23` (with references to boot.c:296-310, top.c:1849-1850) |
| The ACLK400 field — bits [2:0] of CLKSEL10; table: val 1 → /2 (400), val 3 → /4 (200). A third one (e.g. /1) is not in the mainline table — but the field is 3 bits | [SDK] `clk-milbeaut.c:120-124` (aclk400_table), `:258` ("aclk400", parent PLL1DIV2, CLKSEL(10), shift 0, width 3) |
| The write protocol of any selector/divider: the value with **the highest bit of the field set** (write-enable); for aclk400 the vendor writes `0x04|val` | [SDK] `dd_top.h:1404`; `clk-milbeaut.c:430-440` (`write_en = BIT(fls(mask)-1)`) |
| CLKSEL10 adjacent fields: MCLK200 [6:3] (val 3→/4, 7→/8), MCLK400 [9:7] (val 1→/2, 3→/4) — **the memory domain is in the same word**, write carefully, read-modify-write | [SDK] `clk-milbeaut.c:256-257` + tables `:108-119` |
| CLKSEL9: PCLK [6:0] (15→/16, 31→/32), HCLK [11:7] (7→/8, 15→/16), HCLKBMH [15:12], ACLKEXS [19:16] (3→/4,4→/5,5→/6,7→/8), ACLK [23:20] (3→/4, 7→/8) — all from PLL1DIV2 | [SDK] `clk-milbeaut.c:259-263` + tables `:126-158` |
| The field map of CLKSEL1..12 for SC2000A (bit names): CLKSEL1: RCLK[2:0], UHS1CLK0[7:3], UHS1CLK1[12:8], UHS1CLK2[17:13], UHS2CLK[21:18], NFCLK[26:22], EMMCCLK[31:28]; CLKSEL2: ELA/JPG/GPU/IPUTME/IPU/MIF/HIF/RAW (4 bits each); ... CLKSEL9: PCLK/HCLK/HCLKBMH/ACLKEXS/ACLK; CLKSEL10: ACLK400/MCLK200/MCLK400; CLKSEL11: DCHREQ; CLKSEL12: ACLK300/GYRO/FPT0/1/ME/NFBCH/RIB/SHDR | [SDK] `linux-4.4.15/arch/arm/boot/dts/sc2000-clk.h:19-114` (OFFSET_1..12 + bPCLK..bSHDRCLK) |

### 1.3 DDR and interface clocks

- The memory controllers in the M10V school are **UMC0/UMC1** (judging by the CLKSTOP8/9/13 bit
  names: UMC0MX0AX3, UMC0HEVCMX4, UMC1RBRMX4, UMCVDFMX4… — the MXI buses of 200/300/400 MHz
  around the UMC).
  [SDK] `dd_top.h:1969-2153`.
- Z50: the DDR subsystem bring-up is done by the **DSC BootLoader (0x10012ac0) and EG (0x1002d700
  — a byte-for-byte twin)**: in the word 0x0428102C the refresh period 0x163 is set in bits [24:16]
  (`bfi r1, #0x163, #16, #9`), then bit 0 is cleared (+0x2C), 10 (+0x28), a pause of 0x9C40
  iterations, bits 1 are cleared (+0x2C), 11 (+0x28), bits [6:4] (+0x2C), a pause of 0x1F40. The
  base 0x04281000 is taken from the literal pool in both cases (BL: 0x10012b28; EG: 0x1002d768).
  [STATIC] — disassembly of `HWBOOT-4-2026-11-14.BIN` and `z50-eg-stock.bin`.
- Our SAPP repeats this sequence with step 0xA3 ("power domain 0x04281028: clear bits
  1,16,17, bit 2 (power), wait, bit 3 (isolation)") — confirmed on the camera, linux-r27.
  [STATIC] `<workspace>\линукс\sapp\build_sapp_linux.py:36-46, 214-250`; [CAM] linux-r27.
- The DDR-PLL pair: PL01/PL02 (PLLCNT6) + spread-spectrum PL01SSEN/PL02SSEN (PLLCNT2). The DDR
  frequency on the Z50 was not measured (not part of this research series; for the PB/HW assistant
  a memory bandwidth measurement will show it).

### 1.4 Peripheral clocks, important for boot and UI

| Consumer | M10V/SC2000 school | Source |
|---|---|---|
| SD card (uhs1clk0) | parent PLL7 (=1600 MHz), CLKSEL1 bits [7:3], divider 2/3/4/8/16 → 800/533/400/200/100 MHz SDHCI base | [SDK] `clk-milbeaut.c:240-253` (uhs1clk0_table, mux entries), `sc2000-clk.h` (bUHS1CLK0 = OFFSET_1+3) |
| SDIO Wi-Fi (uhs1clk1/2) | CLKSEL1 bits [12:8]/[17:13], parents PLL7/8, /16 or PLL6DIV2 | [SDK] `clk-milbeaut.c:201-215, 253` |
| eMMC | parent PLL11 (1500 MHz), CLKSEL1 [31:28], divider 8/9/10/15 → max 187 MHz | [SDK] `clk-milbeaut.c:100-107, 254` |
| UART (usio) | in the mainline DTSI usio-uart gets <&clk N> (the pclk family); on the Z50 under Linux the UART clock is declared as a 100 MHz fixed-clock (does it match the pclk 800/8?) | [SDK] `milbeaut-m10v.dtsi:72-88`; [STATIC] our `board.dts:29-30` (bt_uart_clk 100 MHz) |
| Display | a separate domain with a strobe; on the Z50 selector 9 via 0x04281030 (0x09032C00), a config latch | [CAM/STATIC] summary in doc G §4 (FUN_101d93d2/418/444/4f8, FUN_1024d00c) |
| OS tick / RCLK | RCLK = PLL10DIV2/{8,16,24,32} — from PLL10, does NOT depend on PLL1/2 ⇒ the tick and the Generic Timer survive a retune of the bus PLL | [SDK] `clk-milbeaut.c:164-170, 646-650` ("timer consumes rclk") |
| Generic Timer Z50 | 48 MHz (CNTFRQ=0x02DC6C00), an independent reference | [CAM] HWPROBE-4; [STATIC] our board.dts:53 |

### 1.5 Mapping of the vendor names onto the Z50 windows

In EXPEED 6 the school addresses are shifted: instead of the CGU 0x1D021000 the windows
**0x0426xxxx/0x0428xxxx** have been found on the Z50.
A summary of what is really known about each window:

| Z50 window | What it is (by the facts) | Evidence |
|---|---|---|
| **0x04264000–0x04264FFF** | **The PLL block.** +0x00 = the control word (0x21 is written by both the bootloader and EG; bit 3 EG toggles at runtime), +0x20 = the pair config word (0x153B0803), written before the DDR init | [STATIC] EG 0x1002bd9c-0x1002bdac; BL 0x1001276c-0x1001277c (literals 0x10012810/14); EG runtime 0x11e0f57c/0x11e0f594 (literal 0x11e0f5ac) — §2 |
| **0x04266000–0x04266FFF** | Tick counters (SAPP counts 0x04266008: 0x12c0 ticks ≈ 1 s); written/read by the bootloader and EG; ARM926 reads 0x04266000 | [STATIC] BL literal 0x10018044; EG 0x10053964, ARM926 0x119ed04c (a printf string nearby); SAPP eg_delay |
| **0x0426A000** | The status word (the candidate "PLL locked", bit 4: stock 0x1F, SAPP before r27 0xF); EG writes the result there… more precisely, SAPP saves the read value into report+92 | [CAM] docs 48 §3.4; [STATIC] build_sapp_linux.py:40 |
| **0x0426F000+** | The GPIO IRQ area (not frequencies) | [STATIC] emulator/doc G |
| **0x04280000** | The mode/status word (EG reads [0x04280000]&0x1F: 0→"mode 0", 2→1, otherwise 2 — the choice of the startup configuration; 0x100208b4) | [STATIC] EG disassembly |
| **0x04280004/0x04280008** | Written by FUN_10206798 (the meaning is not frequency-related) | [STATIC] literal 0x10206860; doc G |
| **0x04280030..0x04280044** | The pin-mux/port selectors (0x410, 0x00620000, 0x55550000, 0x00005555, 0xC5) — they match bit for bit the bootloader writes on the camera [CAM run28]; **not PLL** | [STATIC] BL 0x1000bee4; EG FUN_100539bc; [CAM] ITOGI §3.1 |
| **0x04280074** | 0xC8 in stock / 0xA4 in Linux (PANELTEST2); the writer has not been found. **Numerically: 200 and 164 = exactly the school RATE codes (MHz×10/40) for 800 and 656 MHz** — a coincidence that needs a check by reading | [CAM] docs 48 §3.3; [HYP] |
| **0x04280078..0x04280088** | The "clock enable" words (EG writes 0x73ffffff, 0xffffffff, 0x01ffc1ff, 0x31ffffff, 0x4ee at startup; the match with the camera was not checked in this research series) | [STATIC] FUN_10053884; [CAM] linux-r31 |
| **0x04280000–0x042800FF (the whole window)** | **The main candidate for the CLKSEL/PLLCNT/CLKSTOP families of the M10V school.** Two layouts: "Map A" = the offsets as in M10V (CLKSEL1=+0x00, PLLCNT1=+0x30, CLKSTOP1=+0x54); "Map B" = a shift of +0x24 (CLKSEL1=+0x24, PLLCNT1=+0x54, CLKSTOP1=+0x78). Arguments for Map B: the word +0x00 is occupied by the startup mode (the §1.5 row above), and the EG writes +0x78..+0x88 are then exactly = CLKSTOP1..5; the argument for Map A: the bootloader write +0x30=0x410 is then = PLLCNT1 (stopping PL04+PL10). The whole window has **never been read** — reading will decide (§4, step R2) | [STATIC/HYP] this work; doc G §5.1 |
| **0x04280120–0x0428013C, 0x04280220–0x0428023C** | The candidates of a "secondary" stop family modelled on M-8M (CLKSTOPS/CLKSTOPC = +0x128/+0x228 in clk-m8m.c) | [SDK] `clk-m8m.c:41-54`; [HYP] |
| **0x04281000–0x0428114C** | The domain words: DDR bring-up (+0x28/+0x2C, §1.3), the display domain (+0x30 strobe, +0x38/+0x40 gates), RAM_PD (+0x58/+0x5C), EG aliases (+0x138–14C); EG keeps a literal table 0x04281000..0x04281024 (a descriptor table) | [STATIC] BL 0x10012ac0; EG 0x1002d700, 0x1062b070 (the table), docs 48; [CAM] peek 0x04281038→00860b00, 0x04281040→dd900900 |
| **0x04282000+0x100..0x400** | The pin-mux table (12 ports + mirrors) | [STATIC] BL 0x1000bee4 |
| **0x04287000** | The mailbox to the EX MCU / the power islands (commands 0/1/3 in SAPP) | [CAM] SAPP 0xA5; [STATIC] EG 0x10117c14 |
| **0x1D021000 / 0x1B110000** | The M10V school addresses are **not mapped** on the Z50 in T-Kernel (MAP), and EG has no zero constants for them — not candidates | [CAM] HWPROBE-4 MAP; [STATIC] scans of docs G |

The negation has been checked: in EG there are 0 hits for the mainline CGU constants (0x1D02xxxx,
0x10A410A4) [STATIC: doc G §3.1, confirmed]. movw/movt pairs building the addresses
0x0426xxxx/0x0427xxxx/0x0428xxxx in EG (main, ARM926 firmware, append) — **0**; all accesses go
through literal pools (script `scan_movt.py`, log `movt_scan.txt`) [STATIC].

---

## §2. Decoding of the EG write: `[0x04264000]=0x21`, `[+0x20]=0x153B0803`

### 2.1 The exact sequence (statics, capstone disassembly)

The EG boot CPU, ARM mode (file `z50-eg-stock.bin`, base 0x10020000):

```
1002bd9c  ldr  r0, [pc,#0x240]    ; r0 = 0x04264000 (literal 0x1002bfe4)
1002bda0  mov  r1, #0x21
1002bda4  str  r1, [r0]           ; [0x04264000] = 0x21
1002bda8  ldr  r1, [pc,#0x238]    ; r1 = 0x153b0803
1002bdac  str  r1, [r0,#0x20]     ; [0x04264020] = 0x153b0803
1002bdb0  mov  r4, sp ; ldr sp, [pc,#0x230]   ; temporary stack
1002bdb8  bl   0x100202b8         ; creation of the page tables (memcpy 0xc29a4000, TTB)
1002bdbc  bl   0x1002d700         ; DDR-UMC gating at 0x04281028/2C (§1.3)
1002bdc0  bl   0x10020394         ; continuation of the memory init
```

The same code — in the DSC BootLoader (dump `HWBOOT-4-2026-11-14.BIN`, ARM):

```
1001276c  ldr  r0, [pc,#0x9c]     ; 0x04264000 (literal 0x10012810)
10012770  mov  r1, #0x21
10012774  str  r1, [r0]
10012778  ldr  r1, [pc,#0x94]     ; 0x153b0803 (literal 0x10012814)
1001277c  str  r1, [r0,#0x20]
10012788  bl   0x10012ac0         ; DDR-UMC gating 0x04281028/2C — the twin of EG 0x1002d700
```

Observations [STATIC]:
1. Only the **boot CPU** writes (before that `cmp r0,#0; bne` — core 1 steps aside, 0x1002bf90).
2. Between the PLL write and the DDR code there is **no status polling** (no ldr 0x0426A000, no
   wait loop); the waiting/lock is either in ROM (not in the images), or it is not needed when
   re-writing the same value.
3. The value is written **idempotently** (the bootloader and EG write the same word) ⇒ re-writing
   is harmless — this is already proven on the camera: SAPP linux-r27 repeats both words with
   step 0xA1, the system lives [CAM].
4. Our SAPP adds after both writes a `dsb` and an eg_delay(48000) delay (before reading the status
   0x0426A000) — **this is our own safety measure, EG does not do it** [STATIC]
   `build_sapp_linux.py:216-224`.

### 2.2 What 0x153B0803 means — three decodings

We split the word by the fields of the SC2000 school (PLLCNT6 style: 10+2+1 bits × 2) and by the
"display" school (F = ref×(M+1)/(P+1)):

| Reading | Fields | Frequency | Assessment |
|---|---|---|---|
| (a) PLLCNT6 style, the PL01/PL02 pair | P01RATE=3, P01FREQ=2, P01MODE=0; P02RATE=315 (0x13B), P02FREQ=1, P02MODE=1 | at RATE=MHz×10/40: 12 MHz and **1260 MHz** (÷2 → 630 MHz — a plausible memory clock) | the main hypothesis: **the config of the DDR-PLL pair** (or their SSCG). P01RATE=3 may be a "small" service PLL |
| (b) the "display" school: POSTDIV/PREDIV/PLLDIV (PLLCNT3 style) | POSTDIV=3 (→4), PREDIV=0 (→1), PLLDIV=0x3B=59 (→60), the high byte 0x15=21 (not decoded) | 40×60/4 = **600 MHz** | possibly a VCO domain, 600 ≠ 400 ⇒ not the CPU either |
| (c) two 16-bit fields 0x153B / 0x0803 | as " rate×10/40" → 21740 / 8204 MHz | nonsense | discarded |

**Conclusion on the question "is this the CPU or not": no.** None of the readings gives 400 MHz
(or multiples of 400 with integer dividers from the known tables), the write is done identically
in both boot stages and strictly **before** the DDR initialization, and our SAPP already writes
this word — while the CPU remains at 400 MHz [CAM]. Bottom line: `0x153B0803` is the configuration
of the **memory domain** (the DDR-PLL pair and/or their spread spectrum), the value matches stock
and is of no interest for CPU overclocking [HYP, high confidence based on 3 independent arguments].

The word **0x21** at +0x00: bits 0 and 5. The control word of the PLL block (bit 3 — see §2.3 — is
toggled at runtime). The semantics of bits 0/5 are not decoded (candidates: enable/power-up of
individual PLLs, reset, bypass). [HYP]

### 2.3 EG runtime access to 0x04264000: toggling of bit 3

A second user of the literal 0x04264000 has been found in EG — Thumb functions in the 0x11e0f5xx
area:

```
11e0f57c  push {r4,lr}
11e0f57e  ldr  r1,[r0]      ; r0 = 0x04264000
11e0f580  bic  r1,r1,#8     ; clear bit 3
11e0f584  str  r1,[r0]
11e0f586  movw r0,#0x432    ; a delay of 1074 units
11e0f58a  bl   0x11e0f5b4   ; (inside — editing of 0x40 L1-table entries + a cache/TLB clean)
11e0f58e..92             ; the result -> [0xC1806DEC]
...
11e0f594  ldr  r0,[pc,#0x14]; 0x04264000
11e0f596  ldr  r1,[r0]; orr r1,#8; str  ; set bit 3 back
```

Five call sites of "set bit 3" (0x11e0f3c0..0x11e0f4e6) — all of them are wrappers: "clear bit 3 →
perform a block operation on the area ≥0x10000000 (flash/EG resources, with a range check) → set
bit 3" [STATIC]. This means: (a) the register 0x04264000 **tolerates a safe write by bit
operations at runtime** — good news for our poke experiments; (b) bit 3 controls something during
mass flash reads (candidates: spread spectrum, "turbo"/bypass of the XIP interface) [HYP].

### 2.4 The other 0x04264xxx literals — verdicts

| Literal | Address in EG/BL | Verdict |
|---|---|---|
| 0x04264000 | EG 0x1002bfe4 (boot), 0x11e0f5ac (runtime bit-3); BL 0x10012810 | genuine MMIO users [STATIC] |
| 0x0426425C, 0x0426465C | 0x106f878c/98 | **data, not registers**: around — a dense table of halfwords of the form 0xNN5C/0x0126/0x2300 (LUT/coefficients), the "literals" are a junction of halfwords [STATIC] |
| 0x04264F96 | 0x105bad04 | **a match in compressed/encrypted data** (around — high-entropy garbage); an odd address, not MMIO [STATIC] |
| 0x04264660 (×3) | 0x119f56b4, 0x119fdda4, 0x119fe9d4 (the ARM926 area) | **false positives**: the word = two adjacent Thumb instructions (`mov r0,r4` + `lsls r6,r4,#16`); nearby `movs r7,#0x21` — ordinary code [STATIC] |
| 0x04265569, 0x0426597F, 0x04265B5C, 0x0426515C | 0x105874a4 and others | data (high-entropy areas), checked selectively [STATIC] |

Separately: the ARM926 firmware (0x119ec030–0x11c32ef0) **contains not a single** genuine access
to the PLL block 0x04264xxx (no literals, no movw/movt) — it accesses only the counters 0x04266000
[STATIC]. This weakens the hypothesis "the ARM926 itself controls the frequency via registers" —
if the EX MCU does have frequency powers, they are implemented not as direct access to this block.

### 2.5 The value table for the future CPU PLL (the school coding RATE = MHz×10/40, ref 40 MHz)

The numbers are **for the day when the CPU frequency register is found** (§4). The coding is
confirmed only for SC2000 (PLLCNT6=0x10A410A4, RATE=164); it is not verified on EXPEED 6 [HYP].
Full CSV: `pll-rate-table.csv`.

| Target | RATE dec | RATE hex | 32-bit pair word (FREQ=01, MODE=0/1, as at SC2000) |
|---|---|---|---|
| 400 MHz (current) | 100 | 0x64 | 0x10641064 |
| 480 MHz | 120 | 0x78 | 0x10781078 |
| 500 MHz | 125 | 0x7D | 0x107D107D |
| 532 MHz (≈533) | 133 | 0x85 | 0x10851085 |
| 600 MHz | 150 | 0x96 | 0x10961096 |
| 656 MHz (the SC2000 value) | 164 | 0xA4 | 0x10A410A4 |
| 800 MHz | 200 | 0xC8 | 0x10C810C8 |

---

## §3. All overclocking methods that can work

The "chance" and "gain" estimates are expert ones [HYP], based on: the same 28 nm process (SC2000
650–660 MHz routinely [SDK AD04-00113-3E:60], GP1 600 MHz [WEB]), our lack of voltage control, and
the proven ability to write clock registers at runtime (EG does it itself, §2.3).

| # | Method | What it changes | Prerequisites | How to try (the safe order) | Chance | Gain | Risk |
|---|---|---|---|---|---|---|---|
| 1 | **ACLK400 down → up** (the divider of the CPU branch) | the CLKSEL10 family, field [2:0]: val1=/2→400, val3=/4→200, val0(?)=/1→800 (not in the mainline table, but the field is 3 bits) | find the field word (§4 R2-R3); the write protocol: `val \| 0x04` (write-enable = the highest bit of the field, [SDK dd_top.h:1404]) | R2: find the field; T1: 400→200 with a benchmark and a return — protocol validation; T2: val0 → 800 | 30–40 % (the hardware may not support /1; the field may not be in this word) | ×2 to the CPU on success | high: it will double the whole CPU/AXI domain (not touching the MCLK fields of the same word — RMW!); hang → power-off |
| 2 | **CPU-PLL reprogramming** (a register from the windows 0x04264000–0x04264FFF / 0x04280054..74) | the RATE field of the PLL feeding the cores (the coding of §2.5) | R1/R2/R3 will find the register: a word whose 10-bit field = 100 (0x64 = 400 MHz); understand the enable/lock bits | T3: a +20 % step (480), a benchmark by PMU/timer, a soak of 15 min; then 532→600→656 with a rollback by writing the old word | 40–60 % that the register will be found; 50 % that 480–656 will start (the voltage!) | 1.2–1.64× to the CPU (a CPU-bound system — almost linearly up to the memory bottlenecks) | high: unknown core voltage (the EX MCU is in charge); silent data errors when overclocking without voltage; hang → power-off; we do not touch the flash ⇒ no brick |
| 3 | **DDR-PLL / memory up** | the PL01/PL02 pair (PLLCNT6 style; on the Z50 the window 0x04264000+0x20 is the already known word) | a DDR PHY retune is impossible "live" without the PHY specification; the refresh is already set in 0x0428102C (0x163) | DO NOT DO in this research series: first the memory bandwidth (the HW assistant), then the decision | <10 % | +memcpy bandwidth (UI compositing) — a CPU-bound system will gain less than from #2 | very high: the whole memory will fall apart → an instant crash |
| 4 | **The SD card faster** (the uhs1clk0 family) | the divider of the SDHCI base clock in the CLKSEL1 word (school: PLL7/2..16) | find the word (in the window 0x04280000-0x0428004C by the sc2000-clk.h map); our SDHCI is at 0x2A100000 [STATIC] | R4: find the field; T4: one step up (e.g. 100→200 MHz base), test: a dd read from the card + error counters; rollback | 30 % | faster boot and card exchange (the kernel and the rootfs are read from the SD); UI — indirectly | medium: SD timing violations → I/O errors (cured by a rollback/re-inserting the card) |
| 5 | **SDIO Wi-Fi faster** (uhs1clk1/2) | the SDIO clock divider | the same window; our Wi-Fi BCM43455 is on SDIO (in board.dts sdio1_clk 50 MHz fixed) | T5 similar to T4 | 20–30 % | Wi-Fi throughput (the browser!) | medium: SDIO errors → the network drops off (reloadable) |
| 6 | **Requesting the frequency/voltage from the ARM926 (EX MCU) via IPCU** | the EX MCU as the power manager (the MB86S7x precedent: 0x0B1 "Set Dvfs votage", 0x0B2 "PLLFREQ1 input buffer", [SDK fj_arm.h:1667-1682]) | map the unmapped slots of the table of 115 ARM926 handlers (0xc123fdb4) — statically; find the clock/PM group; understand the PLLFREQ1 buffer format (the register 0x1D02_3000 in the school: PLLIDIV[7:0], [SDK _chiptop.h:1937-1945]) | a static analysis (not in this research series); then a test on a HARMLESS command (e.g. a temperature read, a GET_TEMPERA analog); the frequency commands last | 15–25 % (the group has not been found; but the school precedent is strong) | the "official" path: the EX MCU itself will raise the voltage for the frequency — safer than #2 | unknown: a wrong command code can do anything on the EX MCU (up to switching the power off) |
| 7 | **The core voltage (ASV)** | the VDD-CORE rail (who holds it: EX MCU/I2C-PMIC) | voltage tables have not been found in EG [STATIC: doc G]; what is needed is either a mapped IPCU channel (#6), or I2C sniffing of the PMIC (outside my research series — the HW/PB assistant) | first only to measure: the HW assistant can measure the rail with a multimeter before/after #2 T3 | 10 % (without vendor tables) | a mandatory condition for #2 above ~530 MHz | very high on a blind write into the PMIC: over-voltage = degradation/death of the silicon |
| 8 | **"High performance mode" / OPP tables / DVFS in the kernel** | — | checked: in m10v_mono/linux-4.4.15 there is no cpufreq/opp for m10v (mach-milbeaut: only snapshot tables of clock fields [STATIC]); in ca7_rtos there is no DVFS code on the CA7 side (only IPCU commands to the helper [SDK fj_arm.h]); in mainline there is no m10v-cpufreq [STATIC: the linux-mainline-milbeaut file set checked] | — | 0 % ready-made | — | — |
| 9 | **The stops/gates of the clocks of "unused" blocks** (the CLKSTOP words) | not a frequency, but it reduces interference/energy; some IP can interfere with the bus | the words are already in hand: EG writes 0x04280078-88, 0x04281038/40; RAM_PD 0x04281058/5C — **the dangerous bits are known [CAM docs 48]** | do not touch without need; only the documented SAPP operations | — | minimal | medium-high (bit 29 of RAM_PD killed the system [CAM]) |
| 10 | **Already working: the L1 prefetch ACTLR.L1PCTL=3** | ×2.9–3.3 to memory (memcpy 139→398 MB/s [CAM]) | nothing — it is always enabled under Linux | a long run (doc G §6) | 100 % | already in hand | low (check the stability with a long run) |

What is **not** a method: (a) a repeat/change of the EG write `0x04264020` — it is a DDR-domain
word, already written by our SAPP with the same value [CAM]; (b) CNTFRQ/timers — an independent
reference, does not affect the CPU frequency [CAM]; (c) "overclocking through the display domain"
— 0x04281030 strobes the LCD domain, it has no relation to the CPU [STATIC].

---

## §4. Experiment plan for the camera owner

General rules (all — from proven precedents):
- Everything is done from **RAM** (the USB debug shell `peek/poke`, our Linux or the NKA probe);
  we do not write the flash — a "brick" is impossible, the emergency rollback of any step =
  **power off the camera** (the state is in RAM only).
- Save first: before every write — `peek` the word and write the old value into the log.
- Read **in portions of 0x10 bytes** with logging of each portion: if some portion hangs the bus
  (reading a non-clocked block has already hung the camera [CAM]), the log will show the last
  successful group. The commands below are in the debug shell syntax; "→" denotes the expected
  answer.
- The frequency benchmark — by two methods, as in HWPROBE-4 [CAM]: the CNTPCT counter (48 MHz,
  independent — it will not lie when the CPU frequency changes, this is the honesty control) and
  PMU cycles (BY_PMU).

### Stage R — reading only (safe, ~30 min)

| Step | Command | What we look for / what the outcome means |
|---|---|---|
| R0 | `peek 0x0426A000 0x10` | The PLL status. Known: stock 0x1F, SAPP (before r27) 0xF [CAM]. If bit 4 after the SAPP replay write = 1 — it is the DDR-PLL lock bit (an argument for §2.2a) |
| R1 | `peek 0x04264000 0x10`, then `peek 0x04264010 0x10` | The control word (+0x00, stock after boot = 0x21) and the word 0x153B0803 (+0x20). A cross-check against the statics; the other words of the first row — for the first time |
| R2 | **The whole CGU window, in portions:** `peek 0x04280000 0x10`, `peek 0x04280010 0x10`, … up to `peek 0x04280120 0x10` (12 portions) | The main step. We look for: (a) a word with a 10-bit field = 100/0x64 (400 MHz, the school RATE=MHz×10/40) or with a field = 0xC8/200 (800 MHz) — this is the CPU/bus-PLL candidate; (b) a word where bits [2:0] = 5 (write-enable+/2, the CLKSEL10 school) — this is the ACLK400 divider; (c) a word = 0x410 at +0x30 (a check of Map A). **The layout will resolve itself:** if +0x54 = "few bits" (the PLxxST statuses) and +0x78..88 = 0x73ffffff… — Map B; if +0x30 = 0x410 and +0x54..88 = stops — Map A |
| R3 | If in R2 the CPU register is not visible: `peek 0x04264020 0x10`, `peek 0x04264030 0x10`, … `peek 0x04264FF0 0x10` (the remaining 0x7D0 bytes of the PLL block, 125 portions — can be split into sessions) | The other registers of the PLL block: words with the 0x64/0xC8/0xA4-family fields, peripheral divider words (school candidate values: 25/8/…), the enable/lock bits |
| R4 | `peek 0x04280070 0x10` — separately cross-check +0x74 (0xC8/0xA4 [CAM]) with the decoder field from R2 | If +0x74 = PLLCNT9 (Map B) and its bits [7:0] are the divider field, then 0xC8(200)/0xA4(164) are "just the display divider codes" and we close the question; if the field is in another word — we continue |
| R5 | `peek 0x04266000 0x20` and a repeat after 1 s | A ticking counter: the increment rate will tell the reference frequency (SAPP counts 4800 ticks/s) [STATIC] |
| R6 | `peek 0x04281000 0x40`, `peek 0x04281040 0x40`, `peek 0x04281080 0x40`, `peek 0x04280120 0x10`, `peek 0x04280220 0x10` | The domains/gates + the M-8M-like families. Part is known [CAM: +0x28/2C/30/38/40/44/58/5C/138-14C]; new — 0x04280120+/0x04280220+ (a small risk: if it hangs — the log will point to the portion, power off the camera and never read this range again) |

The stage R report — put it into this folder (`OC-PEEK-<дата>.TXT`); from it I/the next research
series will compile the exact map "word → field → frequency".

### Stage T — writes (strictly after R, in ascending order of risk)

**T1. Protocol validation: 400 → 200 MHz (the divider down).** [HYP — based on the layout from R2]
```
1) peek <W> 4                  ; <W> = the word with the ACLK400 field (e.g. 0x04280048 under Map B)
   -> save <OLD>
2) poke <W> (<OLD> & ~0x7) | 0x7     ; field[2:0] = 4(write-en)+3(/4) = 7, the other bits untouched
3) benchmark: two loops, CNTPCT and PMU   ; expectation: CPU ≈ 200 MHz (×0.5 of the PMU speed, CNTPCT does not change)
4) poke <W> (<OLD> & ~0x7) | 0x5     ; back: 4(write-en)+1(/2) = 400
```
The point: it checks the school write-enable protocol at a safe (lowered) frequency. Rollback —
step 4; if the camera hung at step 2 — power off, the outcome is "the field was found incorrectly"
(not "the system is killed").

**T2. An attempt at 800 MHz (the divider up, val=0).** Only after a successful T1:
```
poke <W> (<OLD> & ~0x7) | 0x4   ; write-en + val 0 = the /1 code — if the hardware supports it
benchmark; then immediately return to T1 step 4
```
Outcomes: (a) PMU ×2 — bingo, but immediately a stability check (cache tests, an SD read) and a
rollback; (b) it hung — the /1 code is not supported (the multiplexer switched to a non-existent
branch); (c) PMU ×1 — the code 0 means something else. For a "permanent" success — only via SAPP
(§5).

**T3. The CPU PLL (after R2/R3 find the register <P> with the word that decodes to 400 MHz).**
```
1) peek <P> 4 -> save <OLD>          ; e.g. <OLD> = 0x10641064 (the school, §2.5)
2) poke <P> 0x10781078                    ; 480 MHz, the same FREQ/MODE as in stock
3) wait 100 ms; benchmark CNTPCT+PMU  ; the PMU speed must rise ×1.2
4) soak 15 min under Linux (video/network/SD)  ; watch: hangs, data errors, overheating
5) rollback: poke <P> <OLD>                  ; or a power-off
```
Further up the ladder 532 → 600 → 656 (the values in `pll-rate-table.csv`), each step — a separate
session with a rollback. **The signs of voltage shortage** (knob #7 unavailable): hangs under
load, memcpy/SD errors, a spontaneous reset — at the first sign, stop at the previous step.
656 MHz without a vendor confirmation of the voltage is on the edge; SC2000 routinely lives at it,
but its EX MCU manager raises the rail.

**T4. The SD clock one step up (after R4 finds the word).** The same RMW pattern with the
write-enable bit of the field; test: reading 64 MB from the card (`dd if=/dev/mmcblk... ` in Linux
or the standard NKA read), compare the time and the errors; rollback. Nothing hangs irrecoverably:
the SD stack will simply get errors.

**Forbidden in this research series:** writing 0x04281058/5C (RAM_PD) except the documented SAPP
steps [CAM: bit 29 killed r44]; writing 0x0428103C bits 1/4/6 [CAM: bit 4 killed]; the DDR-PLL
(method #3); blind IPCU commands to the ARM926 (method #6 without a static mapping).

---

## §5. Kernel / loader: how the overclocked frequency survives boot

Who rewrites the clocks on the way to our Linux:
1. ROM (before the bootloader) — sets the CPU 400 MHz [HYP: no code in the images; the 0x6b4/0x6ec
   ROM-API touches only the CNTCR counter 0x7F000004 [STATIC build_sapp_linux.py:30-33]].
2. DSC BootLoader — writes the PLL block 0x04264000 (the DDR domain, §2.1) and the DDR gating
   0x04281028/2C.
3. **SAPP** — repeats (2) with the steps 0xA1–0xA5 (in essence = what EG does at startup, including
   the 0x10053884 gates and the domains) [STATIC build_sapp_linux.py:36-46,214-260]. Under this
   path EG is **not executed** — nobody else touches the clocks up to the kernel.
4. The Linux kernel — does not manage the clocks (no CPU_FREQ/OPP/CLK-m10v in the CONFIG;
   board.dts — fixed-clock) [STATIC kernel.config:436-442; board.dts:29-31,53].

Hence two carriers of the overclock:
- **In SAPP** (an edit of `EG_POWERUP_ASM` in `build_sapp_linux.py`: after step 0xA1 add
  `poke <P> <NEW>` for the CPU PLL/divider) — the frequency is set before the kernel starts, it
  survives everything, the rollback = a rebuild without the edit. Suitable for a permanent result
  of T2/T3.
- **At runtime** (a debug shell / a kernel module that simply writes the register) — for the
  experiments T1–T4; it does not live across reboots, which is exactly what is needed for the
  experiments.

cpufreq for the future: the school has no driver of its own (§3 #8), but it is not mandatory
either: a minimal "cpufreq" = a small platform driver in our tree (two fields: the write register
and a table of 2–3 frequencies) + `operating-points` in the dts for honest reporting; enable
`CONFIG_CPU_FREQ` only then. The timers/tick do not lie when the frequency changes: the Generic
Timer 48 MHz is independent [CAM], the RCLK school — from PLL10 [SDK]. For the T3 experiments the
kernel does not need to be changed at all.

---

## §6. Summary table and "what to decide"

| Path | Chance | Gain | Start condition | Priority |
|---|---|---|---|---|
| Stage R (a peek recon of the CGU/PLL windows) | — | unlocks everything | nothing | **now** |
| T1 the divider 400→200 (a protocol check) | high | 0 (the methodology) | R2 found the field | 1 |
| T2 the divider /1 → 800 | 30–40 % | ×2 CPU | T1 passed | 2 |
| T3 the CPU PLL 480→…→656 | 40–60 % × 50 % | 1.2–1.64× CPU | R2/R3 found the register | 3 |
| T4/T5 the peripherals (SD/SDIO) | 20–30 % | boot/network | R2/R4 | 4 |
| #6 the IPCU mapping of the ARM926 (statically!) | 15–25 % | the official DVFS channel | a separate static research series | 5 |
| #7 the voltage (a measurement/PMIC) | — | mandatory for >530 MHz | the HW/PB assistants | in parallel |

Decisions for the camera owner:
1. Run stage R (30 min, read-only, the risk = rare hangs of the read portions, the rollback =
   a power-off). Send the result into this folder — the exact register map is made from it.
2. Allow T1 (a lowering to 200) — the cheapest way to prove the school write protocol on our
   board; without it all the upper steps are blind.
3. Decide the voltage question: ask HW/PB to measure the VDD-CORE rail (before/during T3) —
   without this one cannot in good conscience go above 480–532 MHz.
4. A static analysis of the ARM926 IPCU table (115 slots) for the clock/PM group — a separate
   small task, it does not require the camera.
5. Independent of the overclock: a long run of Linux with the L1 prefetch (already enabled) —
   stability.

## Files and sources

This folder (`<workspace>\isledovania\2026-12-04-perf-overclock\oc-clock\`):
- `REPORT-RU.md` — this report;
- `pll-rate-table.csv` — the RATE codings for 400..800 MHz (the SC2000 school, not verified on
  EXPEED6);
- `movt_scan.txt` — the log of the movw/movt scan (0 hits in EG/ARM926);
- scripts (copies in `<tmp>\z50-perf\oc\`): `disasm_pll.py`, `disasm_sites.py`, `deep_sites.py`,
  `scan_movt.py`.

The primary sources read in this research series:
- [SDK] `<workspace>\mv10\sources\m10v_mono\ca7_rtos\target\cpu_tkernel\basefw\MILB_API\MILB_Header\include\Top\_chiptop.h` (PLLCNT1..9, PLLFREQ1: lines 241-401, 1937-1945);
- [SDK] `...\MILB_API\include\dd_top.h` (37-46 the PLL names; 1403-1404 the ACLK400 write-enable; 1452/1577 "DDR PLL 01"; 1609-1615 the SSC comments; 2684/2853 Start/Stop PLL01/DDR-PLL01);
- [SDK] `<workspace>\mv10\sources\m10v_ca7_rtos\target\cpu_tkernel\basefw\fj\system\src\boot.c` (280-330 the CLKSEL start; 541-566 fj_reboot with PLLCNT6=0x10A410A4);
- [SDK] `<workspace>\mv10\sources\linux-mainline-milbeaut\clk-milbeaut.c` (100-263 the divider/multiplexer tables; 430-440 write-enable; 642-645 "PLLs are set by bootloader");
- [SDK] `<workspace>\mv10\sources\m10v_mono\linux-bsp\linux-4.4.15\arch\arm\boot\dts\sc2000-clk.h` (the full bit map of CLKSEL/PLLCNT/CLKSTOP of the SC2000A);
- [SDK] `...\linux-4.4.15\drivers\clk\clk-m8m.c` (20-60 the M-8M register map; 400-470 the PLL rate control);
- [SDK] `...\basefw\include\fj_arm.h` (1667-1682 IPCU: SET_ADVFS=0x0B1, SET_PLL1_FRQ_BUF=0x0B2, GET_TEMPERA);
- [SDK] `...\fj\disp\src\disp.c` (170-200 the display PLL table, the +1 formula);
- [SDK] `<workspace>\mv10\socionext-docs\extracts\AD04-00113-3E_Milbeaut_SC2000.txt:60` ("CortexA7-Quad 650MHz");
- [STATIC] `<workspace>\emulator\firmware\extracted\z50-eg-stock.bin` (0x1002bd9c, 0x1002d700, 0x11e0f390-0x11e0f5c0, 0x100208b4, 0x1062b070, the literal pools);
- [STATIC] `<workspace>\mv10\evidence\camera\HWBOOT-4-2026-11-14.BIN` (0x1001276c, 0x10012ac0);
- [STATIC] `<workspace>\линукс\sapp\build_sapp_linux.py` (36-46, 214-260 the steps 0xA1-0xA5);
- [STATIC] `<workspace>\линукс\out\linux-r98-responsive\release\kernel.config` (436 CPU_FREQ off, 442 CPU_IDLE off), `...\release\board.dts` (29-31, 53);
- [CAM] `<workspace>\mv10\evidence\arm926-ipcu-command-map.txt`, `arm926-ipcu-handlers.txt` (115 slots, the groups 1/7/10/13/15/25/28 — Bluetooth only);
- [CAM] `<workspace>\mv10\evidence\camera\HWPROBE-4-2026-11-14.TXT` (400 MHz, ACTLR, measurements);
- Context of previous research series: `<workspace>\isledovania\2026-12-04-cpu-fpu-clock\g-clock-overclock\REPORT-RU.md`, `<workspace>\isledovania\2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md`, `<workspace>\mv10\docs\13-OC-LINUX-AUTOLOADER-RU.md`, `<workspace>\mv10\docs\08-HWPROBE-AND-LINUX-RU.md` §8.
- [WEB] GP1/SC2000a: https://gethypoxic.com/blogs/technical/socionext-gp1-sc2000a-study ; the M10V press release: https://www.eu.socionext.com/assets/files/pr2017055-socionext-m10v.pdf

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository); `<tmp>` — the workstation temporary directory `C:\tmp`.
