# Z50 CPU overclocking: the proven dead end, what was tried, what remains

[Русская версия](overclock-dead-ends.ru.md)

Part of **z50-cpu-perf** · State as of 2026-12-04.

**Conclusion: there is NO proven overclocking path.** The CPU frequency register is not found in the firmware or in the vendor sources; the main candidate window is dismissed by camera data. Classes: **[CAM]**, **[STATIC]**, **[SDK]**, **[HYP]**, **[PLANNED]** (planned, not done). The full table is in the [README](../README.md).

## 1. What exactly was checked and closed

### 1.1 The firmware contains no overclocking code [STATIC]

- A scan of EG (31.4 MB, base `0x10020000`) and the DSC BootLoader for writes into the clock windows: the only "clock" writes are the pin-mux/strobes `0x04280030–0x44`, `0x04280078–0x88`, the domains `0x04281000+`, and the word `0x04264020` (see [clock-tree](clock-tree.md)). No CPU-frequency register anywhere.
- movw/movt pairs building addresses `0x0426xxxx/0x0427xxxx/0x0428xxxx` in EG (main, ARM926 firmware, append): **0**; all accesses go through literal pools (script `scan_movt.py` and log `movt_scan.txt` of the project workspace, not included in the repo).
- The ARM926 firmware (0x119EC030–0x11C32EF0) contains no access to the `0x04264xxx` block at all — it only touches the tick counters at `0x04266000`. The "ARM926 drives the frequency through registers" hypothesis is weakened; if the EX MCU has frequency authority, it is via IPCU commands, not direct access.
- The vendor trees have no ready DVFS/cpufreq for the M10V: `m10v_mono/linux-4.4.15` has no cpufreq/opp (only clock-field snapshot tables); `m10v_ca7_rtos` has no DVFS code on the CA7 side — only IPCU commands to the helper (`fj_arm.h:1667-1682`: SET_ADVFS=0x0B1, SET_PLL1_FRQ_BUF=0x0B2); no m10v-cpufreq in mainline.

### 1.2 The word `0x153B0803` at `0x04264020` is NOT the CPU frequency [STATIC]+[CAM]

Three decodings: (a) PLLCNT6 style (PL01/PL02 pair) → RATE 3 and 315 = 12 and 1260 MHz (÷2 → 630 — a plausible memory clock); (b) the "display" school → 40×60/4 = 600 MHz; (c) two 16-bit fields → nonsense. None yields 400 MHz; the write happens **before** DDR init, identically in the bootloader and EG; our SAPP already writes this word (`linux-r27`, step 0xA1) — and the CPU stays at 400 MHz [CAM]. Verdict: a memory-domain configuration (DDR PLL/SSC), high confidence.

### 1.3 The candidate windows were already read on the camera [CAM]

`0x04280000` (the whole page) and `0x04264000` (the page): no CLKSEL/PLLCNT/CLKSTOP-like words; the "Map A / Map B" dispute is closed — neither A nor B. Details and dump: [clock-tree](clock-tree.md) §3.

### 1.4 SAPP does not "overclock" anything [CAM]

SAPP repeats the bootloader's writes with the same values (steps 0xA1–0xA5, `build_sapp_linux.py:36-46,214-260`) — confirmed on camera `linux-r27`. On the SAPP loader see [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.md).

## 2. What remains as hypotheses (do not attempt without the R read stage)

None of the paths in the table has been tried; the chances are estimates [HYP], the work itself is [PLANNED].

| # | Path | Chance [HYP] | Comment |
|---|---|---|---|
| 1 | ACLK400 divider up (CLKSEL10 family, field [2:0], code /1 → 800 MHz; the code is not described in mainline but the field is 3 bits) | 30–40 % | first a mandatory **down** test 400→200 to validate the write protocol (`val \| 0x04`, write-enable); doubles the whole CPU/AXI domain |
| 2 | CPU-PLL reprogramming (a register in the unread windows `0x04280100–0x04280FFF` or `0x04264xxx` beyond the page; look for a word with a 10-bit field 0x64 = 400 MHz per the RATE=MHz×10/40 school) | 40–60 % × 50 % | encodings in [data/pll-rate-table.csv](../data/pll-rate-table.csv); step +20 %, 15 min soak, rollback by writing the old word |
| 3 | IPCU commands to the ARM926 (DVFS precedent on MB86S7x: 0x0B1 "Set Dvfs voltage", 0x0B2 PLLFREQ1; on the Z50 only the Bluetooth slots of the 115-slot command table are mapped) | 15–25 % | static slot mapping first; tests only on harmless commands |
| 4 | Core voltage (VDD-CORE) | — | governed by the EX MCU/I2C-PMIC; no tables in EG; **a prerequisite** for #2 above ~530 MHz; blind PMIC writes are unacceptable |
| 5 | DDR PLL up | <10 % | **do not do**: live DDR PHY retuning is impossible; memory would fall apart |

What is **not** a method: repeating/changing the `0x04264020` write (memory domain); CNTFRQ/timers (independent reference); "overclocking via the display domain" (`0x04281030` is the LCD-domain strobe).

## 3. Silicon headroom exists; the limiter is voltage

- The same 28 nm school routinely runs identical cores at 600–660 MHz: SC2000 "CortexA7-Quad 650MHz" [SDK `extracts/AD04-00113-3E:60`]; GP1/SC2000a "Quad ARM Cortex-A7 Running at 600MHz" (public web source gethypoxic).
- Honest estimate [HYP]: "find the PLL — raise it carefully" is weeks of reverse engineering with power-supply risk and no guaranteed gain. Even a successful +50–65 % overclock gives less than offloading the CPU (see [missed-accelerations](missed-accelerations.md): items C1/C2/RGBA remove 40–100 % of core load). Therefore: software accelerations first, overclocking in parallel and read-only.

## 4. Tools prepared but never run [PLANNED]

- **CLKPROBE.NKA** ([tools/clkprobe/](../tools/README.md), 2360 B, sha256 `7bbf81a1a063a47c8b2f9411ff13cbb8cf8e1146ca167f8f60dfbff4c74e5269`) — read-only probe of the clock windows in stock (sub-investigation G). Partially superseded by the camera pgdump; its remaining value is stock-state readings and windows `0x04280120/0x04280220`. **Never run on the camera; the decision to run it is still open.**
- Safety rules: everything from RAM (debug shell / Linux / NKA), no flash writes — "bricking" is impossible; reading an unclocked block can hang the bus (rollback — power off; read in 0x10 chunks with a log); benchmark frequency by two methods (CNTPCT 48 MHz — honesty control, PMU — speed).
- Writes (stage T) only after a read finds the register; the CLKSEL family also needs the DCHREQ strobe (CLKSEL11) after each write (see [clock-tree](clock-tree.md) §5).

## 5. Open decisions (as of 2026-12-04)

- Run CLKPROBE? — recommendation of the consolidated check: "yes, but after the free reads from the Linux console"; status: **open**, the decision is still not taken [PLANNED].
- Keep hunting the overclock? — recommendation: "hold the writes, continue the reads"; status: **open**, the decision is still not taken.
- The full read/write plan (stages R and T1–T4) is in the `REPORT-RU.md` of the clock sub-investigation (§4) of the project workspace; it is not included in the repo.

## 6. Provenance

- workspace: [`isledovania/2026-12-04-perf-overclock/oc-clock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/oc-clock/REPORT-RU.md) — folder of the clock-window investigation: `REPORT-RU.md` (the full investigation and the R/T stage plan, §4), `scan_movt.py` and `movt_scan.txt` (the movw/movt pair scan).
- workspace: [`isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock/REPORT-RU.md) — source and build of CLKPROBE; copies in [tools/clkprobe/](../tools/README.md).
