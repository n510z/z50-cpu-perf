# 08. The HWPROBE hardware probe and the question of Linux

[Русская версия](08-hwprobe-and-linux.ru.md)

> Archival document. Original: [`Z:\proshivka\mv10\docs\08-HWPROBE-AND-LINUX-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/08-HWPROBE-AND-LINUX-RU.md), 2026-11-14.

Tags (the tags of the original are given in Latin form): Document classes (it refers to [../DEV-GUIDE-RU.md](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/DEV-GUIDE-RU.md)): [CAM] — measurements/logs on the camera; [STATIC] — our firmware statics (image, disassembly); [UNI] — Unicorn (test stand/model); [HYP] — hypothesis/estimate.


Date: 2026-11-14. The evidence classes are as in [`../DEV-GUIDE-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/DEV-GUIDE-RU.md).
The probe was run on the camera on 2026-11-14, the results are in section 7; the report: `../evidence/camera/HWPROBE-1-2026-11-14.TXT`.

## 1. What it is

`HWPROBE` is an NKA application. It only reads and writes the report `A:\HWPROBE.TXT`. Nothing needs to be flashed:
a build with the application loader (S138 and newer) is enough — the same one on which NES runs.

| File | What |
|---|---|
| `../apps/hwprobe/hwprobe.c` | the source |
| `../apps/build_hwprobe.py` | the build: `python -B build_hwprobe.py` |
| `../apps/out/hwprobe/SNAKE.NKA` | the ready file for the card |
| `../apps/test_hwprobe.py` | the Unicorn test stand |

The same cannot be captured over USB: the debugger reads the memory and the registers of the blocks, while the registers of the processor itself
(the number of cores, the caches, the FPU) are accessible only to code that executes on the camera.

## 2. How to run

1. Save your `SNAKE.NKA` (NES) from the card, write `apps/out/hwprobe/SNAKE.NKA` in its place.
2. Video mode → menu → the Apps row.
3. Stages 1–9 run on the screen, at the end — a line with the number of cores, the frequency and the inscription `SAVED`. Exit — MENU
   (or by itself after a minute).
4. Send `A:\HWPROBE.TXT`.

If the camera hung — remove the battery. The report is saved before each stage, so the file will show where it
happened. Restore NES: write back the previous `SNAKE.NKA`.

## 3. What is measured

| Stage | What | Answer to the question |
|---|---|---|
| 1 | the processor mode, the identification registers, `L2CTLR` | how many cores are **in the die** (`CORES_IN_CLUSTER`), not how many the OS sees |
| 2 | the L1/L2 caches, the FPU and NEON (`MVFR0/1`) | whether there is NEON that the firmware does not use |
| 3 | the interrupt controller: the number of processors, the number of lines, which lines are enabled | which blocks of the chip the firmware uses, and which it does not |
| 4 | the page table in full | where the RAM is, where the devices are |
| 5 | the Generic Timer against the core clocks; the core frequency by two methods | the A7 frequency |
| 6 | the `memcpy` speed, on which cores the task ran, two tasks at once | the memory speed; whether both cores are available to the application |
| 7 | RAM mirrors inside `0x80000000…0xd1000000` | the RAM size |
| 8 | the two memory pools of the stock `malloc`: the size, the free amount, the largest block | how much memory is available to the applications |
| 9 | RAM mirrors above `0xd1000000` | the RAM size |

The frequency is computed as follows: 62 dependent additions per pass (each waits for the previous one, 1 cycle) against the 48 MHz timer —
an estimate with an accuracy of about 2%; the exact figure is the PMU cycle counter, if it counts.

The RAM size: a random sample is written into one's own buffer, then addresses differing in one high bit are read.
If the same sample is there and it changes together with ours — it is the same memory, which means the RAM is smaller than this step.

### What the probe writes

- Its own buffers from `malloc`.
- The registers `CSSELR`, `CPACR`, `PMCR`, `PMCNTENSET` — each is returned to its previous value.
- Foreign memory and the registers of the blocks — it does not write.

### Risks

| Stage | Risk |
|---|---|
| 6 | both cores are busy for 50 ms in a row with tasks of priority `0x26`/`0x27`; the second task stops by itself after 150 ms |
| 9 | addresses that no one has read so far are read. They are in the page table, but if there is no memory behind them, the camera may hang. The stage goes last; everything else is saved by that moment |

## 4. What the test stand has verified

`python -I -B test_hwprobe.py <z50-eg-stock.bin> out/hwprobe/SNAKE.NKA out.txt out.json --ram-mb 1024` — the 12 checks
pass for the RAM models 512, 1024 and 2048 MB [UNI].

Real: the application code, a Cortex-A7 model with the MMU enabled and the stock page table from the image.
Modeled: the loader services, the timer, the GIC registers, the RAM, the memory pools.

The test stand does not verify: the register values of the real camera, the behavior of addresses without memory, the PMU counter, the speed.
The number of passes of the second task in the stand has no meaning.

## 5. What is already visible from the firmware, without the camera [STATIC]

The page table `0x10030000` is static, 18 ranges, all in 1 MB sections:

| Range | What | Type |
|---|---|---|
| `0x04000000–0x043fffff` | SRAM, IPCU, GIC ARM926 | device |
| `0x10000000–0x13ffffff` | the EG image | memory, read-only |
| `0x14000000–0x182fffff` | a window onto the RAM `0xc9200000…` and `0xcd900000…` | cached memory |
| `0x20000000–0x2fffffff` | the blocks of the chip | device |
| `0x30000000–0x3acfffff` | windows onto the RAM `0x80400000…`, `0x88a00000…`, `0xcea00000…` | cached memory |
| `0x80000000–0x800fffff` | the first megabyte | device |
| `0x80100000–0xffffffff` | RAM: cached and uncached patches intermixed | memory |

Conclusions:

- All 2 GB from `0x80000000` to `0xffffffff` are mapped as RAM. This is an upper bound, not the amount: stages 7 and 9
  will show how much memory is actually installed.
- The same memory is visible at two addresses with different properties: uncached (for the blocks of the chip) and cached (the windows
  `0x14…`, `0x30…`).
- `malloc(size, pool)` is `tk_get_mpl` without waiting: on shortage it returns 0. There are two pools, the table
  `0xc1f96b98` (20 bytes each: the number, the size, the base). `0x10172398(pool)` — free, `0x101723ba(pool)` —
  the largest block.

## 6. Linux instead of T-Kernel

It was not done. An estimate from the known facts.

In favor:

- The application executes in privileged mode (the probe will confirm it with the `CPSR` line): it can stop the
  interrupts and hand control to its own code. Everything is in RAM; after removing the battery the camera is as it was.
- The interrupt controller and the timer are standard ARM (the GIC at `0x2c001000`, a Generic Timer of 48 MHz): their drivers
  exist in the Linux kernel.
- The screen need not be configured: take a plane already enabled by the firmware as a ready framebuffer.

Against:

| What is missing | Consequence |
|---|---|
| a console output to the enclosure | debugging blind, only through the screen |
| drivers for the sensor, the image processing, the encoder | the camera stops being a camera; each block is a separate large job without documentation |
| a button driver (they go through an external microcontroller) | no input |
| a proven card driver | programs only from the image in memory; Linux has SD drivers for Milbeaut, whether they fit is not known |
| a way to stop the second core and the ARM926 | it must be written ourselves |
| a board description (device tree) | it is written from our address maps; the RAM size will be given by the probe |

Verdict: booting a Linux kernel up to a picture on the screen is a plausible multi-week endeavor, with the first step in
the project's emulator. It gives no benefit for shooting: everything for which the camera is needed works only in the stock
system. It is simpler and safer to write one's own programs as NKA applications alongside it.

## 7. Results from the camera (HWPROBE 1, 2026-11-14) [CAM]

| What | Value | Report lines |
|---|---|---|
| Core | Cortex-A7 r0p5 | `MIDR=410FC075` |
| Cores in the die | 2 — none disabled | `L2CTLR=01800000`, `CORES_IN_CLUSTER=2` |
| Application mode | privileged (SVC), interrupts enabled | `CPSR=60000013` |
| Core frequency | 400 MHz, both methods agreed | `CORE_MHZ_X10_BY_CHAIN=3999`, `BY_PMU=4000` |
| Timer | 48 MHz | `CNTFRQ=02DC6C00`, measured 47.98 |
| Cache | L1 32 KB of data + 32 KB of code; no L2 | `CLIDR=09200003` |
| FPU / NEON | unavailable: `CPACR` does not accept a write | `CPACR_WITH_FPU=00000000` |
| Two cores to the application | yes: two tasks run simultaneously without loss of speed | `SPIN_ALONE=156`, `SPIN_MAIN_WITH_WORKER=156`, `SPIN_WORKER=142` |
| Copying | 4 MB: 139 MB/s; blocks of 16 KB: 932 MB/s; zeroing 4 MB: 758 MB/s | stage 6 |
| `malloc` pools | 16 MB (`0xc2a99810`) and 21 MB (`0xc3a9a010`) | stage 8 |
| RAM mirrors | none by any of the bits 24–30; reading `0xd2…`, `0xe2…` did not hang | stages 7, 9 |
| GIC base | `0x04300000`, not `0x2c000000` | `CBAR=04300000` |
| Page table | in RAM at `0xc29a4000`, not `0x10030000` | `TTBR0=C29A4000` |
| The first 7 MB of the image | execute from RAM: `0x10000000–0x106fffff` → `0xcc400000` | the first line `MAP 10000000` |

Conclusions:

- **RAM.** There are no mirrors, the firmware itself uses addresses from `0x80400000` to `0xd4dfffff`. This is consistent with 2 GB [HYP].
  There is no proof: the probe does not write foreign memory, and "other memory" is both real memory and empty addresses,
  which read without a fault. A write probe with value read-back is needed.
- **FPU.** Either the block is absent, or it is locked by the register `NSACR=0` (if the system is in non-secure mode). The firmware does not use
  it in any case: `CPACR_STOCK=0`.
- **A copy of the code in RAM.** The region `0xcc400000–0xcd8fffff` is mapped at its own address as well, with write permission. This means
  the first 7 MB of the firmware code can be patched by the application on the fly, without reflashing [HYP — write not tried].
- **400 MHz without L2 and NEON** — video processing by software is impossible; everything is done by the blocks of the chip.

Errors of probe 1:

| Stage | Error | Fix |
|---|---|---|
| 3 | the GIC was skipped: the code accepted only the base `0x2c000000` | read at `CBAR + 0x1000` = `0x04301000` (the region is mapped) |
| 8 | "free" and "largest block" were not printed: the pool numbers are `0x01000001`, the filter expected less than `0x10000` | remove the filter |
| 7, 9 | "other memory" does not distinguish memory from empty addresses | a write probe with read-back |

Cross-check against the emulator: run the same `SNAKE.NKA` in the project's QEMU and compare the reports line by line. Each
discrepancy (the GIC base, `TTBR0`, the code copy, `L2CTLR`, `CLIDR`, the pools) is an item for fixing the emulator.

## 8. HWPROBE 2 on the camera and HWPROBE 3 (2026-11-14)

### 8.1. What HWPROBE 2 added [CAM]

The HWPROBE 2 report (14 stages) arrived from the camera on 2026-11-14.

- **Secure mode, almost certainly.** The OS uses interrupt 29 (the secure physical timer). The priorities
  of the group 0 interrupts are readable; from non-secure mode they would read as zeros. This means `ACTLR`, `CPACR`, `NSACR` are
  accessible to us for writing. FPU/NEON are nevertheless absent: the `CPACR` bits for cp10/cp11 do not hold.
- **Data prefetching is disabled by the firmware:** `ACTLR=00000040`, the L1PCTL field (bits 14:13) = 0, after a processor reset it is 3 there.
  Hence the slow copying of 4 MB (141 MB/s) with no L2.
- **2 GiB of RAM** at `0x80000000–0xFFFFFFFF`: a write with read-back holds up to `FFED3000`, there are no mirrors.
- **The code in RAM can be written:** `CODE_COPY_WRITE_OK=1` (a write of the same value to `0xCC400200`).
- **The code on the camera = the update file:** the CRCs of the blocks `0x10020000` (`3EEB4D8D`) and `0x10030000` (`15990A2C`) equal the CRCs
  of the first 128 KB of the file `z50-eg-stock.bin`. The blocks `0x10000000` and `0x10010000` are non-zero (`DCA66BE6`, `59E01C7D`) —
  this code is not in the file.
- **Stage 14 was skipped due to a probe error:** `.balign 32` aligns the vector table relative to the start of the section, while the loader
  places the application at an address multiple of only 16 (`PROBE_VECTORS=C2B832D0`).

### 8.2. The search for the PLL without the camera [STATIC]

- The main image has no strings about the PLL of the main processor (all the "pll/clock/MHz" ones come from the Wi-Fi BCM43455).
- `0x2001xxxx` is pin and GPIO control (`services/system`, `0x101bc468…0x101bda30`), not clocks.
- `FUN_10023cc4` (the kernel) programs two identical blocks `0x2002xxxx` and `0x2004xxxx`: a write of 0, the settings
  (`0x40004`, `0x44444`), a start, waiting for a ready bit with a timeout of 40,000,000; before each subblock `0x2002102x = 0x1010001`.
  `FUN_100205b0` lays out the bytes of the parameter into `0x20023614/618/620/634`, start `0x20023104`, wait `0x20023304`.
  Hypothesis [HYP]: two channels of the memory controller (2 GiB = 2 × 1 GiB), not the PLL of the processor.
- The related SDKs (`sources/m10v_ca7_rtos`, `linux-mainline-milbeaut`): in the M10V the PLL of the processor is `PLLFREQ1/ODIVCH0/CMDEN`
  (`0x1D023000…3080`), on the fly they are changed by the auxiliary core via IPCU commands (`E_FJ_IPCU_SET_ADVFS 0xB1`,
  `SET_PLL1_FRQ_BUF 0xB2`, the temperature `GET_TEMPERA 0x0A`); Linux treats the PLLs as constant (they are set by the loader).
  For the Z50 probably the same: the frequency is set by the startup code or the auxiliary core [HYP].

### 8.3. HWPROBE 3

The file for the card is `../apps/out/hwprobe/SNAKE.NKA` (15,100 bytes, sha256 `918b006d…`). HWPROBE 2 has been saved:
`../apps/hwprobe/hwprobe2.c.bak`, `../apps/out/hwprobe2/`.

| Stage | What it does | What it writes |
|---|---|---|
| 1–13 | as in HWPROBE 2 | — |
| 14 | the vector table is copied into a heap buffer aligned to 32; a clean of the D-cache, an invalidation of the I-cache and the branch predictor (`ICIALLUIS`, `BPIALLIS`); then a read of SCR | `VECTORS_IN_IMAGE`, `PROBE_VECTORS`, `STATE=` |
| 15 | a copy of `0x10000000–0x1003FFFF` (256 KB) into the heap, a CRC per 64 KB, the file `A:\HWBOOT.BIN` | `BOOTCRC`, `BOOT_DUMP_SAVED` |
| 16 | the core frequency 8 times over 4 s | `MHZ_X10_SAMPLE n MS= CORE= MHZ_X10=` |
| 17 | read-only of 61 words in each of the windows `0x2002xxxx` and `0x2004xxxx` — exactly those that the kernel of the firmware writes or polls; the report is saved before each group of 4 KB | `REGGROUP`, `REG адрес=значение` |

Writes to foreign things: only the VBAR for a few instructions (it is restored), an invalidation of the I-cache. The registers of stage 17 are not written.
The risk of stage 17: if a block is powered off, a read may hang the bus — then remove the battery; the last `REGGROUP` line
will show which block. The probe cannot capture the frequency across the camera's modes: the application is started only from the video mode.

A check on the PC after the camera:

```
python -I -B ../apps/check_hwboot.py HWBOOT.BIN <z50-eg-stock.bin> HWPROBE.TXT
```

The script verifies the CRC from the report against the file, compares `0x10020000–0x1003FFFF` with the firmware image and shows the beginning
of the unknown 128 KB (`0x10000000–0x1001FFFF`): the first words and lines.

The test stand `../apps/test_hwprobe.py`: 26 checks, the RAM models 512/1024/2048 MB — all pass [UNI]. The application in the stand
is now loaded at `…10` (as on the camera), so the path with the copying of the vector table is verified. Three long-standing
errors of the stand were fixed, because of which it did not pass even with HWPROBE 2: Unicorn does not raise an exception on a read of SCR (the stand answers
SCR = 0, as a secure mode), line 40 in the GIC model was not enabled, the check "words restored" compared against zero,
instead of the value `OLD`. On the camera HWPROBE 3 was run on 2026-11-14 — §8.4.

A discrepancy: in [`01-HARDWARE-LIMITS-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/01-HARDWARE-LIMITS-RU.md) the GIC base is given as `0x2C000000` — that is the QEMU model; on the camera `CBAR=0x04300000`.

### 8.4. HWPROBE 3 on the camera (2026-11-14) [CAM]

The report and the dump: `../evidence/camera/HWPROBE-3-2026-11-14.TXT`, `../evidence/camera/HWBOOT-3-2026-11-14.BIN`
(sha256 `18aa90ad…`). All 17 stages passed, the camera did not hang.

- **Secure mode is proven:** `SCR_READ_UNDEFINED=0`, `SCR=00000000`, `STATE=SECURE`. The vector table was copied
  from `C2B832D0` to `C2AC76A0`. This means `ACTLR` (prefetching), `CPACR`, `NSACR` are accessible to the application for writing.
- **The frequency is constant:** 8 measurements over 4 s on cores 0 and 1 — 399.9 MHz each.
- **The dump checks out:** the CRCs of all four blocks from the report = the CRCs of the file `HWBOOT.BIN`; `0x10020000–0x1003FFFF` byte for byte
  equal the update file (`check_hwboot.py`: 0 discrepancies).
- **The first 128 KB — the Nikon bootloader "DSC BootLoader"** (the strings `*** DSC BootLoader <Ver.`, `DSC-FW not exist..`,
  `Program Load to 0x`; the drivers `ExsTopDriver.c`, `GpioDriver.c`, `SdDriver.c`, `RBN_EventFlag.c`). Built for address 0,
  the stack and data in the built-in SRAM `0x7F0xxxxx`; the code is ARM and Thumb. Contents: `0x10000000–0x10012DFF` code and strings,
  `0x10014000–0x10019AFF` a table. What it does [STATIC]:
  - it brings up **both memory channels**: the controllers `0x2002xxxx` / `0x2004xxxx` and their PHYs `0x20030000` / `0x20050000`
    (the literal tables `0xB7A4…0xB880`, `0xA8D4…0xA904`). The code has hardcoded `0x618` (= 1560, the refresh interval),
    `0xF9F`, `0x18F`, `0x807`, `0x1F8D`, `0x553B`. This means `0x2002/0x2004` are memory controllers (previously this was a hypothesis);
  - the SD driver — the block `0x2A100000`;
  - the TOP "Exs" block — `0x2B200000`: one-bit enable flags (`+0x0C`, `+0x10`, `+0x24…+0x2C`), reads `+0x58`,
    `+0x5C`, `+0x210`, `+0x218`, `+0x228`, `+0x22C`; a reset of the blocks by a pulse on the bits of `0x2B000000`; `0x28000000 = 7`.
  - **there are no writes of the PLL multipliers of the processor in the bootloader.**
- The main firmware writes only configuration into the TOP (`FUN_10330a30`: `+0x24…+0x2C`; `FUN_10330fae`: `+0x100…+0x15C`),
  reads `+0x218` (`FUN_10331470`: the fields [31:20], [17:16], [15:8], [6:4], [2:0]); the low 4 bits of `0x2B200000` are the boot
  mode (`FUN_10535482` compares it with 4 before writing to the flash `0x12A40000`).
- The registers of stage 17 (both channels are identical): `0x20023800 = 0x618` (the same 1560 that the bootloader writes), `0x20023614 =
  0x13031007`, `0x20023618 = 0x807`, `0x20023620 = 0x030A0409`, `0x20023634 = 0x000A0A01`; the subblocks `0x2002[89ABC]000`
  are in state 3 (enabled), `0x2002E300 = 1` (ready). If the refresh interval is 7.8 µs, the controller runs at 200 MHz; if
  3.9 µs — at 400 MHz [HYP].

**The conclusion on overclocking.** The PLL of the main processor is programmed neither by the bootloader nor by the main firmware (in the visible code).
Most likely it is set by the built-in ROM of the chip (the first stage before the "DSC BootLoader") or it is fixed at the factory [HYP].
A register that could simply be changed has not been found yet. Candidates for reading (without writing): the whole TOP block
`0x2B200000–0x2B20023C` (especially `+0x210…+0x22C`), `0x2B000000…`, `0x28000000…` — the firmware itself accesses them.
The real speedup available right now: enable the L1 data prefetching (`ACTLR` bits 14:13) — Secure mode is proven.

### 8.5. HWPROBE 4 (2026-11-14)

The file for the card is `../apps/out/hwprobe/SNAKE.NKA` (16,352 bytes, sha256 `61c6e9bf…`). HWPROBE 3 has been saved:
`../apps/hwprobe/hwprobe3.c.bak`, `../apps/test_hwprobe3.py.bak`, `../apps/out/hwprobe3/`. Stages 1–17 — as in HWPROBE 3.

| Stage | What it does | What it writes |
|---|---|---|
| 18 | read-only: the TOP `0x2B200000` (`+0x000…+0x05C`, `+0x100…+0x15C`, `+0x200…+0x23C` — the offsets used by the bootloader and the firmware), the reset block `0x2B000000…+0x1C`, `0x28000000…+0x1C`; the report is saved before each group | `REGGROUP`, `REG адрес=значение` (80 words) |
| 19 | the L1 data prefetching: copying 4 MB and reading 4 MB with the stock `ACTLR`, then with `L1PCTL = 3` (bits 14:13) on each core, then back with the stock value | `STOCK_/PREFETCH_/BACK_MEMCPY_4MB_MB_PER_S`, `…_READ_4MB_MB_PER_S`, `CPUn_ACTLR_STOCK/PREFETCH/BACK`, `ACTLR_RESTORED_OK` |

`ACTLR` is written only on the core where the task currently runs, with the interrupts disabled; only the bits 14:13 are changed.
Before the end of the stage the stock value is returned on each core (`ACTLR_RESTORED_OK=1`). While the prefetching is enabled
(less than a second), it acts on the whole system, not only on the application. Why the firmware disabled it is unknown
(possibly because of a processor bug or DMA) [HYP].

The test stand `../apps/test_hwprobe.py`: 29 checks, the RAM models 512/1024/2048 MB — all pass [UNI]. Unicorn does not retain
a write to `ACTLR` (a read returns 0), so the stand verifies the course of stage 19 and the restoration of the value, but not the effect of the prefetching.
On the camera HWPROBE 4 works — §8.6.

### 8.6. HWPROBE 4 on the camera (2026-11-14) [CAM]

The report: `../evidence/camera/HWPROBE-4-2026-11-14.TXT`; `HWBOOT-4-2026-11-14.BIN` is byte for byte equal to the HWPROBE 3 dump.
All 19 stages passed, the camera did not hang. The first attempt did not start: the `SNAKE.NKA` on the card had been truncated to the length
of the old file (15,100 bytes instead of 16,352) — the loader returned −13 (read over USB: [`emulator/tools/z50_usb/z50_nka_state.py`](https://github.com/n510z/z50-qemu-emulator/blob/main/workspace-2026-12-16/tools/z50_usb/z50_nka_state.py),
the loader state `0xD0395EE0`). Before searching for an error in the application, verify the size and the hash of the file on the card.

**L1 data prefetching speeds up the memory 3-fold:**

| `ACTLR` | copying 4 MB | reading 4 MB |
|---|---|---|
| the stock `0x40` (L1PCTL = 0) | 139 MB/s | 169 MB/s |
| `0x6040` (L1PCTL = 3) on both cores | **398 MB/s** | **562 MB/s** |
| the stock one, restored | 139 MB/s | 169 MB/s |

The write to `ACTLR` holds (`CPUn_ACTLR_PREFETCH=00006040`), the restoration was verified (`ACTLR_RESTORED_OK=1`). During the ~1 s
of enabled prefetching no failures were noticed; why Nikon disabled it is unknown — a long run with a live viewfinder,
video recording and Wi-Fi was not done [HYP].

**The TOP block and its neighbors** (read-only, without failures):
- `0x2B200000 = 0` (the low 4 bits — the boot mode, not 4); `+0x04 = 0xEEE`, `+0x08 = 0x1001`, `+0x34 = 0x10`,
  `+0x44 = 0x80000000`, `+0x4C = 0x10000`, `+0x54 = 0x10001`, `+0x58 = 0x40`, `+0x5C = 0x10000000`, the rest 0.
- `+0x100…+0x15C` — the configuration that `FUN_10330fae` writes (`+0x100 = 0x7F7F0000`, `+0x104 = 0x19`, `+0x108 = 0x231818`,
  `+0x150 = 0x1F40F`, `+0x154 = 0xCC049101`, `+0x15C = 0x282828` …); by the look of it — pin timings/drive strengths, not a PLL.
- `+0x200…+0x23C`: all 0, except `+0x224 = 0x10`, `+0x234 = 0x11`. The `+0x218` field, which the bootloader and
  `FUN_10331470` read, is 0.
- `0x2B000000 = 0x1F`, `+0x04 = 0x3C`, `+0x0C = 0xFF`, `+0x10 = 0xC0C`, `+0x18 = 0xC1F`; `0x28000000…+0x1C` — zeros.

Conclusion: not a single word read looks like a processor PLL setting (a multiplier/divider for 400 MHz from 24/48 MHz).
Overclocking through known registers is still not found. The real speedup is the prefetching: enable it in the applications
(NES etc.) while they run and restore it on exit; first — a long run on the camera.
