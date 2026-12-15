# Z50 clock tree: what is known, what was read on the camera, what is not

[Русская версия](clock-tree.ru.md)

Part of **z50-cpu-perf** · State as of 2026-12-04.

Classes: **[CAM]** camera, **[STATIC]** statics/disassembly, **[SDK]** vendor sources (path+line), **[HYP]** hypothesis, **[PLANNED]** planned, not done. The full table is in the [README](../README.md).

## 1. In short

- CPU = **400 MHz constant** (see [proven-cpu-facts](proven-cpu-facts.md)). Who sets it is unknown; it happens **before** the DSC BootLoader (ROM/straps).
- The BootLoader and EG **do not program the frequency**: they only write pin-mux selectors and clock-stop strobes in the `0x04280000` window plus the memory-domain config word at `0x04264020`.
- Both "clock controller candidates" (`0x04280000`, `0x04264000`) were **already read on the camera** on 2026-12-03 (`z50_stages.pgdump=1`, kit r89) — no words resembling the M10V-school CLKSEL/PLLCNT/CLKSTOP exist in them. The "Map A / Map B" debate is settled by camera data.
- The writer of `0x04280074` (0xC8 stock / 0xA4 under Linux) is not found — an open question.

## 2. What the BootLoader and EG write [STATIC]

- BootLoader, function `0x1000bee4` (called from `0x1000a258`, dump `HWBOOT-4-2026-11-14.BIN`): `0x04280030 = 0x410`; a table of 12 pin-mux ports (SRAM `0x7f001974`, mask `0xFF00FF00`) to `0x04282000+i*4` and mirrors `+0x100/+0x200/+0x300/+0x400`; then `0x04280038=0x00620000`, `+0x3C=0x55550000`, `+0x40=0x00005555`, `+0x44=0x000000C5`.
- EG has the same routines: `FUN_100539bc` and `FUN_10053884` (clock-stop words `0x04280078–0x88`, domains `0x04281000–0x0428114C`).
- **Camera cross-check** [CAM]: a Linux-session dump (run28; EG not executing) shows `0x30=0x410, 0x38=0x620000, 0x3C=0x55550000, 0x40=0x5555, 0x44=0xC5`: five registers match the bootloader's writes bit for bit.
- `0x04264020`: the BootLoader (`0x1001276C`) writes `0x15080803`, EG (`0x1002BDAC`) writes `0x153B0803`. The difference is in field [25:16] (`0x108` → `0x13B`). **This is not the CPU frequency** — the write happens before DDR init and the page contents do not look like a frequency generator (§4). More in [overclock-dead-ends](overclock-dead-ends.md).

## 3. Camera dump of the clock windows (pgdump, r89, 2026-12-03) [CAM]

Kits carry `z50_stages.pgdump=1` in bootargs: 100 s after start the kernel reads 23 pages of system windows and prints non-zero words into the log (the reader is [z50-stages.c](https://github.com/n510z/z50-linux/blob/main/z50-stages.c) in [z50-stage-led.patch](https://github.com/n510z/z50-linux/blob/main/z50-stage-led.patch), lines 2626-2678; both files are in the root of the [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md) repo). Extracted dump: [data/pgdump-r89-20261203-clock-pages.txt](../data/pgdump-r89-20261203-clock-pages.txt) — taken from the camera log of kit r89 (file `r89-fault-20261203-225821.txt`, lines 620-706) by [tools/pgdump/extract_pgdump.py](../tools/pgdump/extract_pgdump.py).

### Page `0x04280000`

| Address | Value | Meaning |
|---|---|---|
| +0x00 | `0x30000018` | mode word (EG reads the low 5 bits) |
| +0x08 | `0x20000000` | unknown |
| +0x24 / +0x2C | `0x1` / `0x10` | unknown |
| +0x30…+0x44 | `0x410, 0x50000000, 0x00620000, 0x55550000, 0x5555, 0xC5` | bootloader pin-mux, matches run28 |
| +0x48…+0x70 | 0 | — |
| +0x74 | `0xA4` | writer unknown (`0xC8` in stock) |
| +0x78 | 0 | EG/SAPP write `0x73FFFFFF`; reads back 0 — looks like an "enable clocks" strobe [HYP] |
| +0x7C | `0xFFFFFFFF` | EG/SAPP write the same — matches |
| +0x80 | `0x01FFC1FF` | EG/SAPP write the same — matches |
| +0x84 | `0x11FFFFC3` | EG/SAPP write `0x31FFFFFF` — reads differently |
| +0x88 | `0xEE` | EG/SAPP write `0x4EE` — reads differently |

Caveat: the dump line for +0x40 has nine numbers instead of eight (an extra `30000` token — a garbled USB-console line; fix with `peek 0x04280040 12`).

**Conclusion:** no words resembling M10V-school dividers/selectors (CLKSEL/PLLCNT/CLKSTOP) exist in this page — it is a pin-mux and per-block clock-strobe block.

### Page `0x04264000`

```
+0x00: 21 1 1 1 1 1 1 1
+0x20: 153B0803 055FF01F ×7
+0x40: 003F0000 000F0040 000F0050 ... 000F00A0   (step 0x10)
```
and the same picture at `+0x80, +0x400, +0x480, +0x800, +0x880, +0xC00, +0xC80` — **eight mirrors of one small configuration**. The firmware writes only `0x04264020`, and the changed word is visible in every mirror. It does not resemble the M10V-family frequency generator (PLLCNT1..9); more likely interface timing/delay registers [HYP]. Indirect support for "flash interface": EG clears bit 3 of the +0x00 word during bulk reads of the `0x10000000+` area (`0x11E0F57C/94`; the register accepts runtime bit operations).

### Other dump highlights

`0x04266000` = `3, 0, <running counter>, 2` (tick counters); `0x04268000` = `1`; `0x0426A000` = `0xF` under Linux (stock `0x1F` — bit 4 stays zero under Linux); `0x0426C000` = two words `0xFFFFFFFF`; `0x0426F000…` — GPIO; page `0x04230000` — CPU ID registers (`410FC075`, ID_PFR/ISAR — match HWPROBE).

## 4. Mapping the Z50 windows onto the M10V/SC2000 school [STATIC]+[SDK]

| Z50 window | What it is | Status |
|---|---|---|
| `0x04264000–0x04264FFF` | "PLL block": +0x00 control (0x21; bit 3 toggled at runtime), +0x20 memory-domain config | page read [CAM]; the rest (0x7D0 bytes) unread |
| `0x04266000` | tick counters (SAPP: `0x04266008`, 0x12C0 ticks ≈ 1 s) | read [CAM] |
| `0x0426A000` | status word (candidate "PLL locked", bit 4) | read under Linux [CAM]; the stock value needs CLKPROBE — running it is [PLANNED], never run on the camera |
| `0x04280000` | start-mode word + pin-mux + clock strobes | page read [CAM], no candidates |
| `0x04280074` | 0xC8 stock / 0xA4 Linux; numerically 200/164 = school RATE codes for 800/656 MHz — a coincidence requiring a check | writer not found [HYP] |
| `0x04280078–88` | "clock enable" words (EG writes `0x73FFFFFF, 0xFFFFFFFF, 0x01FFC1FF, 0x31FFFFFF, 0x4EE`) | compared with the dump [CAM] |
| `0x04280120/0x04280220` | candidates for "secondary" stop families after the M-8M pattern (`clk-m8m.c:41-54`) | **never read** (reading is [PLANNED]) |
| `0x04281000–0x0428114C` | domain words: DDR bring-up (+0x28/+0x2C: refresh period 0x163 in bits [24:16]), display domain (+0x30 strobe, +0x38/+0x40 gates), RAM_PD (+0x58/+0x5C — dangerous bits known) | partially read [CAM] |
| `0x04282000+` | pin-mux table (12 ports + mirrors) | known [STATIC] |
| `0x04287000` | mailbox to the EX MCU / power islands (SAPP commands 0/1/3) | [CAM]+[STATIC] |
| `0x1D021000 / 0x1B110000` | school M10V addresses **not mapped** on the Z50 | dismissed [CAM]+[STATIC] |

**Never read at all** (reading is stage R, [PLANNED]): `0x04280100–0x04280FFF`, `0x04261000–0x04263000`, `0x04265000`, `0x04267000`, `0x04269000`, `0x0426B000`, `0x0426D000–0x0426E000`.

## 5. The M10V school clock tree (for analogy and future search) [SDK]

- Reference uclk40xi = 40 MHz; "PLLs are set by bootloader" — the mainline driver does not program PLLs (`clk-milbeaut.c:642-645`). PLLs: PLL2200=40×55, PLL1600=40×40, PLL1500=40/2×75, PLL1400=40×35, PLL1200=40×30, PLL1188, PLL864, Audio (`dd_top.h:37-46`).
- PLLCNT1..9 registers = base+0x30..+0x50 (`_chiptop.h:241-401`); PLLCNT6 (+0x44) = P01RATE/P02RATE of the PL01/PL02 pair — per vendor comments these are the **DDR PLLs and spread spectrum** (`dd_top.h:1609-1615`), so "PLLCNT6=0x10A410A4 → 656 MHz CPU" is only one reading [HYP].
- Dividers: CLKSEL10 field ACLK400 [2:0] (val 1 → /2 = 400 from PLL1DIV2 800 MHz; val 3 → /4 = 200); MCLK200 [6:3], MCLK400 [9:7] share the same word (careful read-modify-write). Write protocol: the field's top bit is write-enable; the vendor writes `0x04|val` (`dd_top.h:1404`, `clk-milbeaut.c:430-440,120-124`).
- **A strobe is mandatory**: after writing CLKSEL(9)/CLKSEL(10) the vendor writes 1 into CLKSEL(11) (DCHREQ) and waits for the reset (`clk-milbeaut.c:507-513, 433-440` — "need additional writing to become valid"). An early variant of the T1 (overclocking) plan lacked the strobe — such a test would have shown "nothing changed".
- Peripherals: SD (uhs1clk0) from PLL7 1600 MHz, dividers 2..16; eMMC from PLL11; RCLK (OS tick) = PLL10DIV2/{8..32} — independent of PLL1/2, so the tick survives a bus-frequency change. On the SD-card clock of the Z50 see [sd-card-bottleneck](sd-card-bottleneck.md) §6.
- The SC2000 SDK writes PLLCNT6=`0x10A410A4` on reboot; the family spec says "CortexA7-Quad 650MHz" (`extracts/AD04-00113-3E:60`) — silicon headroom exists, but the core voltage is governed by the EX MCU (no tables found in EG).

RATE encodings (RATE = MHz×10/40, ref 40 MHz; confirmed for SC2000 only, unverified on EXPEED 6 [HYP]) — [data/pll-rate-table.csv](../data/pll-rate-table.csv): 400 → `0x10641064`, 480 → `0x10781078`, 532 → `0x10851085`, 600 → `0x10961096`, 656 → `0x10A410A4`, 800 → `0x10C810C8`.

## 6. Provenance

Documents of the project workspace; they are not part of the repo, except for the copies under `data/` and `tools/`.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\COORD-SUMMARY-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/COORD-SUMMARY-RU.md) §1.1-1.2 — the consolidated check and the dump.
- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\oc-clock\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/oc-clock/REPORT-RU.md) — the full school clock tree and window map.
- workspace: [`Z:\proshivka\isledovania\2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md) §3 — merged report of the research series of 2026-12-04.
- workspace: [`линукс/out/camera-runs/r89-fault-20261203-225821.txt`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/r89-fault-20261203-225821.txt) — camera log of kit r89 (lines 620-706 — the page dump).
- Copies in this repo: `data/pgdump-r89-20261203-clock-pages.txt`, `data/pll-rate-table.csv`, `tools/pgdump/`.
