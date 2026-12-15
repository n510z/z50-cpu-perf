# Probes and HDMI on the Nikon Z50: precise run procedures (R1–R8)

[Русская версия](probes-hdmi-report.ru.md)

> Archival document. Original: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\probes-hdmi\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/probes-hdmi/REPORT-RU.md), 2026-12-04.


Date: 2026-12-04. Compiled by assistant PB on assignment from the consolidated check (project "perf-overclock").
Nothing was launched or built on the camera: execution rests solely with the camera owner.
Adjacent assistants: OC (clocks/overclocking), HW (accelerators in the SDK), UI (UI sluggishness). The
`<workspace>\линукс\` tree is edited by another session — this report does not modify it.

Evidence classes: **[CAM]** — camera (real logs read and cross-checked), **[CODE]** — our code /
statics of the EG C2.60 firmware / project documentation, **[SDK]** — vendor sources of the same IP,
**[WEB]** — the web, **[HYP]** — hypothesis. Every risky command is marked **⚠** and supplied with consequences.

---

## 0. General run rules (apply to all procedures)

### 0.1 Two ways to execute your own code on the camera

| Method | How | Where the log is written | Console |
|---|---|---|---|
| **NKA application** in the stock firmware | the file `A:\SNAKE.NKA` on the card; the **Apps** menu in video mode; the application must return `0x600d` | `A:\*.TXT` on the card (via `z50_save`) | the camera screen |
| **Our Linux** from the card via SAPP | the kit (`SAPP.BIN`, `LNXSTG.BIN`, `ZIMAGE`, `Z50.DTB`, `INITRD.GZ`, `KERNLOG.BIN`) in the card root; starting the kit — power-on with `Playback + Menu + OK` (the message of `prepare-card.ps1`); after `bt_console.py install` — simply power off and on | `/run/z50-log/Z50LINUX/boot-<boot_id>.log`, `KERNLOG.BIN`/`BOOTLOG.BIN` on the card | USB CDC ACM `z50>` (VID 0525 / PID a4a7), on the PC — `bt_console.py` |

### 0.2 What is proven dangerous under Linux (never do it in any procedure)

- Writing the bits **1/4/6** of the word `0x0428103C` — bit 4 killed the system in r44 [CAM, doc 48 §3.3].
- Clearing bit **29** of `0x04281058` (RAM_PD) — killed the system; zeroing both RAM_PD words entirely —
  a green screen and only the battery out [CAM, README r78].
- Writing into `0x2016xxxx` / `0x2017Fxxx` before a successful read of the whitelist registers (R5) [CAM: r4x].
- Reading unclocked blocks **outside the R5 whitelist** (in the old console before r48b such a read killed
  the session — `usbtrace\runs\lcd-probe-20261123\57-2016-peek.log`) [CAM].

### 0.3 Read protection in the current console and its limits

`peek`/`poke` in the debug console are executed in a **child process** (`/init peek ADDR N`): an external
interrupt (an external abort) from a read of a powered-down block kills only the child, `init` and the
console survive, and `[peek ended: …]` is printed in the console [CODE: `линукс\debugshell_linux.go:8-9,
174-179`, the r48b edit]. **Writing (`poke`) has no such protection**: a failed write can hang the whole SoC.

### 0.4 Rollback and recovery

- All the experiments of this report live in RAM; flash writing (`0x12A40000`) is not performed anywhere ⇒
  a "brick" is impossible, and the emergency rollback is always the same one: **power the camera off /
  take the battery out** [CODE, doc 19; G-report §7].
- In NKA applications the log is saved to the card **before every stage/group**: from where the file
  breaks off you can see at which block the collection stopped (the protocol of HWPROBE stages 17–18
  passed without failures [CAM]).
- Before every replacement of `SNAKE.NKA`: rename the old file (`SNAKE-NES.NKA`, `SNAKE-USBTRACE4.NKA` —
  precedents); after copying **verify the size and the sha256** — the first HWPROBE-4 run did not start
  because of a truncated file (the loader returned −13) [CAM, doc 08 §8.6].

### 0.5 The format of the command files `cmds\`

One `peek`/`poke`/`cat` per line, no comments — the files are pasted into the console line by line
(the same format as `main\lcd\u0-state-before.txt`). Comments and explanations live here, in the procedure.

---

## R1. HWPROBE5 on the camera — confirming the absence of FPU/NEON with a single run

### Goal

With a single launch of an NKA application, close the question "maybe FPU/NEON do exist but we do not
know how to enable them": the log `A:\HWPROBE5.TXT` contains the ID registers, the Secure/Non-secure
state, the behavior of CPACR/NSACR and computational proofs on both cores + the verdict line
`FPU_PRESENT=`. The run is **optional** — the answer is already proven by the existing logs [CAM:
HWPROBE-3/4 §8.4, run28 KERNLOG:52/58; CPU report §1] — but it gives the final confirmation "in one
line" for setting `CONFIG_NEON=n`.

### Prerequisites

- A camera with firmware C 2.60, a build with the application loader (S138+, the same one on which NES
  and the USBTRACE builder run) [CODE, doc 08 §1].
- The card out of the camera, free space in the root; a PC for hash verification.
- Files: `<workspace>\isledovania\2026-12-04-cpu-fpu-clock\f-fpu-neon\HWPROBE5.NKA` —
  **5852 bytes**, sha256 `46df911c9a757bd7f33873d10bdc97afc307769b72d0ad71627ebf382a7159bd` [CODE].
- Reference test-stand logs (Unicorn, not hardware): `f-fpu-neon\out\no-fpu.txt` (the expected camera
  answer, 23/23 checks), `out\fpu.txt` (the "FPU is present" scenario, 27/27), `out\non-secure.txt`.

### Steps

1. Power the camera off, the card into the PC.
2. In the card root, rename the old `SNAKE.NKA` (for example `SNAKE-NES.NKA`).
3. Copy `HWPROBE5.NKA` into the card root under the name `SNAKE.NKA`; verify the size (5852) and the sha256.
4. The card into the camera, power on **normally** (without Playback+Menu+OK — that starts the Linux kit,
   it is not needed), the mode dial — **VIDEO**.
5. Menu → the **Apps** line → run.
6. On the screen: the header ` HWPROBE 5  FPU`, then the stage lines `1 ID FPU REGISTERS` and
   `2 PER CORE: SCR, NSACR, CPACR, VFP/NEON INSN` (one line per read, both of them — `CPU0_` and `CPU1_`).
   Expected duration — tens of seconds (an 800-cycle limit per core, a 1-tick pause between attempts).
7. At the end the lines `FPU_PRESENT <n>` and `SAVED A:\HWPROBE5.TXT` appear, at the bottom ` MENU=EXIT`.
   Exit with MENU, or the application will finish by itself after ~60 s and return `0x600d`.
8. Power the camera off, the card into the PC, collect `A:\HWPROBE5.TXT`.

### Expected output (camera)

```
HWPROBE 5 FPU/NEON PRESENCE PROBE
== 1 ID FPU REGISTERS
CPSR=60000013
MIDR=410FC075
...
CPACR_STOCK=00000000
L2CTLR=01800000          ← camera: 2 cores (the test-stand logs with a single core show 00800000)
CORES_IN_CLUSTER=2
...
== 2 PER CORE: SCR, NSACR, CPACR, VFP/NEON INSN
CPU0 reading...
CPU0_SCR=00000000 UNDEF=0
CPU0_NSACR_STOCK=00000000 UNDEF=0
CPU0_NSACR_WRITE=00000C00 UNDEF=0
CPU0_NSACR_AFTER=00000000 UNDEF=0
CPU0_CPACR_STOCK=00000000
CPU0_CPACR_FULLMAP=00000000
CPU0_CPACR_FPU=00000000
CPU0_CP10CP11_HOLD=00000000
CP10CP11: cp10/cp11 stay 0 after the write (RAZ/WI)
CPU0_NEON_INSN_UNDEF_STOCK=00000001
CPU0_VFP_INSN_UNDEF_STOCK=00000001
CPU0_VERDICT_CORE=00000000
CPU1 reading...
CPU1_… (the same block for core 1)
FPU_PRESENT=0
VERDICT: Secure state, cp10/cp11 are RAZ/WI in CPACR and in NSACR: FPU and Advanced SIMD are not implemented
== END
```

Differences from the test-stand log `out\no-fpu.txt`: on the camera **both** the `CPU0_`/`CPU1_` groups
must appear (the test-stand model is single-core), `CPSR=…13` with the interrupts enabled (the stock does
not mask the I/F bits: HWPROBE-1 had `CPSR=60000013`), `L2CTLR=01800000` and `CORES_IN_CLUSTER=2`. The
lines `CPU0_FPSID`, `CPU0_MVFR0/1/2`, `CPU0_FPEXC_*`, `CPU0_NEON_PROOF`, `CPU0_VFP_PROOF` will **not**
appear on the camera — stage 3 is executed only if cp10/cp11 held the write.

### Discrepancy table

| Observation | Meaning | Action |
|---|---|---|
| `FPU_PRESENT=0`, both CPU groups, everything as above | expected [CAM-expected] | the question is closed: remove `CONFIG_NEON` from the kernel config (CPU report §1.5); do nothing else |
| `FPU_PRESENT=1` somewhere | contradicts what is proven [CAM] — a major discovery | send the file in full; verify which exact line differed (`CP10CP11_HOLD=1`? `NSACR_AFTER=0C00`?) |
| `FPU_PRESENT=2` or `SCR … UNDEF=1` | the core is in Non-secure — contradicts the `STATE=SECURE` of HWPROBE-3 [CAM] | send the file; re-check the HWPROBE-3 log |
| no `CPU1_` block, the line `CPU1 not reached in 800 tries` | core 1 did not answer | send the file; repeat the run once |
| the log is truncated, no `== END` | it hung at a stage; the last line shows which one | battery out; send the file — the break names the place itself |

### Risks and rollback

- The probe writes only CPACR, NSACR, VBAR, FPEXC (everything is written back), its own vector table in
  the heap and the I/F masks in CPSR; it **does not touch devices**, there is no ldrex/strex — verified
  on the test stand (an analysis of every block) [CODE, `hwprobe5.c:16-18`,
  `test_hwprobe5.py:48-49, 328-330`].
- The risk is the smallest of all the probes of this report; the only failure ever seen on this line was
  a non-start because of a truncated file on the card [CAM]. Rollback: battery out; restore the previous
  `SNAKE.NKA`.

### What to keep and where

- `A:\HWPROBE5.TXT` → `<workspace>\mv10\evidence\camera\HWPROBE5-<YYYY-MM-DD>.TXT`.
- Send to the camera owner: the verdict (the `FPU_PRESENT` number), the full file, at which core/stage
  (if truncated).

---

## R2. CLKPROBE on the camera — a read-only sweep of the clock-controller candidates

### Goal

Read the CGU candidate windows (`0x04280000…`, the M10V CLKSEL/PLLCNT/CLKSTOP families with the +0x24
offset), the PLL capture status (`0x0426A000`), the bootloader counters (`0x04266000`), the strobes/gates
(`0x04281000…05C`) and the park/unpark window (`0x04281270…128C`); a second pass 2 s later — the CGU
again, to see whether the firmware retunes the clocks on the fly. **The `0x04280000` window has never
been read on the camera in full** (HWPROBE-4 read only `0x2B2/0x2B0/0x280`) [CAM+CODE, G-report §5.1].

**What the run will say about overclocking**: if in the PLLCNT family (`0x04280054…0x04280074`) a 10-bit
field `RATE = 100 (0x064)` is found (the M10V-school encoding: MHz×10/40 → 400 MHz) or a pair of fields
like `0x10A410A4` on the SC2000 — the CPU frequency register has been found, the overclocking topic
continues (the next step is a read-only analysis of the IPCU ARM926, then a test of lowering the divider;
**not in this procedure**). Additional signs: a 2-bit divider in the CLKSEL words (400/200, as in
`aclk400_table`), bit 4 of `0x0426A000` (stock 0x1F, SAPP 0xF), the growth rate of the `0x04266000`
counters (which reference frequency goes into the block).

**What the run cannot say**: whether the frequency can physically be raised (a voltage is needed — it is,
apparently, governed by the ARM926/ROM, and there are no tables for the Z50 [HYP]); whether a retune is
safe (it is not checked — the run only reads); whether the EG changes the frequency in the other camera
modes (the application starts only from video mode) [CODE].

### Prerequisites

- The same as in R1 (the S138+ build, the card, the PC).
- Files: `<workspace>\isledovania\2026-12-04-cpu-fpu-clock\g-clock-overclock\CLKPROBE.NKA` —
  **2360 bytes**, sha256 `7bbf81a1a063a47c8b2f9411ff13cbb8cf8e1146ca167f8f60dfbff4c74e5269` [CODE].
- The source report with the consolidated check's amendments:
  `…\2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md` §3 (the G-report items "the bootloader does not write
  the clocks" and "there is no movw/movt" are to be read with the amendments of §3.2).

### Steps

1–5. As in R1 (a backup copy of `SNAKE.NKA`, copying `CLKPROBE.NKA` → `A:\SNAKE.NKA`, verification of
the size and the sha256, a normal power-on, video mode, menu → Apps).
6. On the screen: `CLKPROBE`, then after a few seconds `CLKPROBE DONE`. The application runs ~5–10 s in
   total: pass A (8 groups + a save before each), a 2 s pause, pass B (the CGU again), `== 4 DONE`.
   The application finishes by itself and returns control; the on-screen caption may remain until the
   mode is changed.
7. Power the camera off, the card into the PC, collect `A:\CLKPROBE.TXT`.

### Expected output

```
== 1 STATE
CPSR=…13
TTBR0=C29A4000   DACR=55555555   SCTLR=00C5187D   ACTLR=00000040   CNTFRQ=02DC6C00
== 2 CGU CANDIDATE 0x04280000
REGGROUP 04280000
REG 04280000=…    REG 04280004=…   … (every word; "NOT DEVICE" — if the address is not a device section with PA=VA)
REGGROUP 04280080
…
== 3 CGU AGAIN (+2S)
… (the same words again)
== 4 DONE
```

The `REG … NOT DEVICE` lines for the windows `0x04280120/0x04280220` (the M-8M layers) are the norm; the
hypothesis is secondary [CODE, clkprobe.c:13-14, 176-181].

### Interpretation table

| Observation | Meaning | Consequence |
|---|---|---|
| In `0x04280054…74` the field `0x064` (or a pair like `0x10A410A4`) | the M10V-school RATE encoding for 400 MHz | a strong confirmation: the CPU PLL has been found → the next read-only stage: annotating the 115 slots of the IPCU ARM926 ([`mv10\evidence\arm926-ipcu-handlers.txt`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/arm926-ipcu-handlers.txt)) |
| The field `0x190` ("400 directly") or a divider of 25/2.5 | alternative encodings | the same, but the semantics must be refined against the dump [HYP] |
| Everything `00000000` / NOT DEVICE in the CGU window | the window is not clocked or the base is a different one | **do not** start writes; return to the statics (the IPCU, the MMIO trace of the emulator with `pc=`) |
| The pass-B words ≠ the pass-A words | the firmware retunes the clocks on the fly | find the writers with an MMIO trace in the emulator (the tool has not been made) |
| `0x0426A000` bit 4 = 1 | a candidate for "the PLL is captured" | cross-check against the strobe moments (compare with the HWPROBE/LCDSNAP log) |
| `0x04266000+` grows noticeably over 2 s | the reference frequency of the block | estimate the growth period → an estimate of the reference (48 MHz? another one?) [HYP] |
| `0x04280074` = 0xC8 | as in the stock with a picture [CAM, doc 48 §3.3] | the difference from the Linux value 0xA4 confirms a "live" display context |
| hung at `REGGROUP 0428xxxx` | reading an unmeasured window hung the bus | battery out; the last `REGGROUP` line names the window — send the file |

### Risks and rollback

- ⚠ **Reading an unmeasured window can hang the bus** (precedent: a read of `0x2016C000` without a clock
  killed the r4x session [CAM, `57-2016-peek.log`]). An NKA application has no "child only" protection —
  the whole stock environment will hang: the rollback = battery out; the log is saved before every group,
  so the break point is visible. The protocol is the same as that of stage 17 of HWPROBE-3 — it passed on
  the camera without a single failure [CAM].
- There are no writes into devices at all (only its own log buffer and the file `A:\CLKPROBE.TXT`)
  [CODE, clkprobe.c:1-5]; there is no ldrex/strex, verified from the build [CODE, G-report §5.3].
- Every word passes the `lookup()` check (a device section, PA=VA, not normal memory) before the read [CODE].

### What to keep and where

- `A:\CLKPROBE.TXT` → `<workspace>\mv10\evidence\camera\CLKPROBE-<YYYY-MM-DD>.TXT`.
- Send to the camera owner: the file in full + the answer to one question: "is a word with 0x064 visible
  in the PLLCNT family".
- It feeds the camera owner's decision No. 6 (CPU report §7): "keep searching for the IPCU/CGU or postpone".

---

## R3. A fresh measurement of the boot of the current kit on the camera

### Goal

Obtain the full "power-on → UI ready" timing of the current kit (`out\linux-r98-responsive`) instead of
the outdated run43 (Nov 23, still with the unpacker). The latest known live point is the transcript
`out\camera-runs\r98-live-baseline.txt` (19:06 2026-12-04): it already shows that `desktop.image-verified`
took **57.7 s**, `desktop.media-ready` — **1 min 26 s**, `desktop.x11-ready` — **1 min 59 s** [CAM] —
these are the main optimization candidates (the UI assistant's task), but there is no full labeled log
for r9x.

### Prerequisites

- The r98 kit is already on the card (if not — `prepare-card.ps1` or `bt_console.py install`).
- PC: Python + pyserial, `<workspace>\линукс\bt_console.py`; the camera is visible as a COM port
  VID 0525 / PID a4a7.
- The order of the files in `/run/z50-log/Z50LINUX/`: one file per boot, the name `boot-<boot_id>.log`
  [CODE: `journal_linux.go:50`; CAM: r98-live-baseline].

### Steps

1. Power the camera on as usual for the kit (Playback+Menu+OK at power-on — the wording of
   `prepare-card.ps1`; for a kit updated via `bt_console install` — simply power off and on). Wait for
   the UI to boot completely, connect the USB, let the console come up (the log will show
   `stage=usb.console /dev/ttyGS0`).
2. Find out the log names of this boot (interactively):
   ```
   python bt_console.py cmd "cat /proc/sys/kernel/random/boot_id" "ls /run/z50-log/Z50LINUX"
   ```
3. Capture the full log + the per-stage numbers (the commands can be given with a single `log` call — it
   will save the transcript into `out/camera-runs/<NAME>.txt` itself); substituting the file name from
   step 2:
   ```
   python bt_console.py log r98-boot-fresh ^
     "cat /run/z50-log/Z50LINUX/boot-<BOOT_ID>.log" ^
     "dmesg 200" "cat /proc/uptime" "perf" "mcu" "ls /run" "cat /run/lcd.log"
   ```
   What each command gives:
   - `cat /run/z50-log/…/boot-<id>.log` — the `/init` log with the `stage=…` marks (a 1 s resolution,
     the clock from epoch zero: `1970/01/01 00:00:07 …`); the key marks: `init.enter`,
     `filesystems.ready`, `lcd.scanout-ready`, `modules.done`, `bluetooth.core`, `selftest.pass`,
     `display.first-frame`, `sd.journal-attached`, `sd.kernel-log-synced`, `usb.console`,
     `desktop.image-verified`, `desktop.media-ready`, `desktop.mount-ready`, `desktop.x11-ready`,
     `input.discovered`.
   - `dmesg 200` — the kernel ring with the time `[ t.µs]` and the marks of the `kernel-stages.patch`
     patch (`kernel.enter`, `kernel.arch-ready`, `kernel.irq-init-returned`,
     `kernel.time-init-returned`) [CODE].
   - `perf` — the render counters of `displayTiming()` (frames, the maximum cursor time) — a baseline
     for the UI assistant.
   - `mcu` — the EX MCU frames of this boot with the arrival times in **ms**
     [CODE: `debugshell_linux.go:180-210`].
   - `cat /run/lcd.log` — the success/the number of attempts of the LCD replay (1082 pokes with a 2 ms
     pause ≈ 2.2 s of pure pauses).
4. Marking the "first reaction to a key press" (interactively, three commands):
   ```
   python bt_console.py cmd "cat /proc/uptime"     ← (a) the time before the press
   ```
   press a key (for example right — the cursor must shift), then immediately:
   ```
   python bt_console.py cmd "cat /proc/uptime"     ← (b) the time after the press
   python bt_console.py cmd "mcu"                  ← (c) the key frame with the time in ms
   ```
   The (a)/(b) pair gives a window of a second; the key frame in `mcu` gives the moment of the event's
   arrival; the page/cursor shift is the observable reaction. For the software variant: `tap X Y` answers
   `page N` — the moment of the page change as seen from the PC [CODE: `debugshell_linux.go:102-119`].
5. Power the camera off, the card into the PC, copy `KERNLOG.BIN` and `BOOTLOG.BIN` (the marks before
   `/init`: `python sapp/read_z50_card.py E:\`), if the early part is needed.

### Expected output

The log lines are as in `r98-live-baseline.txt`; at the end of the console transcript — the output of
`dmesg`, `perf`, `mcu`. Reference points for comparison [CAM, run43 Z50REPORT]: kernel.enter→exec /init —
4.50 s (QEMU 1.15 s; the difference ≈ the console onto the card), the gap exec→Run /init — 4.66 s, the
Go start→the first frame — 5.6 s.

### Interpretation table

| Number | How to compute | What it feeds |
|---|---|---|
| the kernel up to `/init` | `dmesg`: t(`stage=kernel.enter`) → t(`Run /init`) | Q1 (loglevel) — the contribution of the console onto the card |
| the gap with no lines | t(`Run /init`) − t(`exec /init`) | if it is again ~5 s — the separate r43 lacuna is alive, open an item |
| `desktop.image-verified/media-ready/mount-ready/x11-ready` | the `/init` log | the UI assistant's decisions (an image cache, a deferred X) |
| `lcd.scanout-ready` − `init.enter` | the log | Q4 (the replay pauses of 1082×2 ms) |
| "the first reaction to a key" | (a)/(b) + the frame from `mcu` | the "responsiveness" baseline before/after the UI optimizations |

### Risks and rollback

There are no risks beyond an ordinary boot: all the console commands are reading ones (`cat`, `dmesg`,
`perf`, `mcu`, `ls`); `tap` only moves the cursor. A rollback is not needed.

### What to keep and where

- The transcript `out/camera-runs/r98-boot-fresh.txt` (created by `bt_console.py log` automatically) —
  copy into `<workspace>\isledovania\2026-12-04-perf-overclock\probes-hdmi\evidence\` (create the folder).
- `KERNLOG.BIN`/`BOOTLOG.BIN` → to the same place, with the date in the name.

---

## R4. A pair of runs loglevel=7 / loglevel=3 WITHOUT rebuilding the kernel

### Goal

Measure the contribution of the kernel's printing to the boot (in run43 the initcalls phase took 4.5 s on
the camera against 1.15 s in QEMU; the difference is mostly the console onto the card [CAM, §0.3 of the
CPU audit]) and estimate the cost of the log after the boot. Command Q1 from the plan [CODE, Part I §1.2].

### Why this is expensive: the SD card as the kernel console

The bootargs of the kit contain `z50.logdev=/dev/mmcblk0p1` [CAM: `release/board.dts:9`]. The patch
`kernel/z50-stage-led.patch` registers the console `z50_con_write`, which **writes every printk line (and
every `/dev/kmsg` write) onto the card immediately with a PIO sector write** — "the card log ends where
the kernel stopped" [CODE: the patch, lines 335-336, 549, 582; README r1 "the kernel writes its log onto
the card by itself"]. The result: every kernel message during and after the boot = an SD sector write
(milliseconds + card wear). `loglevel=` controls only which messages **reach the consoles**; the
`/dev/kmsg` ring and `dmesg` are not narrowed, the full log remains for analysis [CODE: the printk
semantics].

### Method A — on the running system (without any builds, right away)

The console command `write FILE TEXT` writes a file [CODE: `debugshell_linux.go:164-173`], and
`/proc/sys/kernel/printk` accepts a single number = console_loglevel:

```
python bt_console.py cmd "cat /proc/sys/kernel/printk"     ← the current 4 numbers
python bt_console.py cmd "write /proc/sys/kernel/printk 3" ← console silence immediately
python bt_console.py cmd "dmesg 40"                        ← the ring is still full
```

This is a silencing **after** the boot — useful for measuring the cost of the current logging (for
example, how much the Wi-Fi/desktop writes) and for comfort; it does not affect the boot duration.

### Method B — for the next boot: editing only the DTB (the kernel and the initramfs are not rebuilt)

The bootargs live in the DTB (`chosen.bootargs`); the file `Z50.DTB` is a separate file of the kit, it
can be rebuilt on the PC from `board.dts` with the dtc utility and uploaded onto the card through the USB
console.

**Candidate diff** (the only change — `loglevel=7` → `loglevel=3`; keep everything else verbatim):

```diff
--- a/out/linux-r98-responsive/release/board.dts        (the chosen line, 9)
+++ b/out/linux-r98-responsive/release/board.dts
@@
-  bootargs = "rdinit=/init loglevel=7 printk.devkmsg=on z50log=00000000,000,000 z50led=0x04282020
-    z50.testcpus=2 z50_stages.pgdump=1 z50_stages.rampd=0 z50_stages.lcd_mode=0 z50.logdev=/dev/mmcblk0p1";
+  bootargs = "rdinit=/init loglevel=3 printk.devkmsg=on z50log=00000000,000,000 z50led=0x04282020
+    z50.testcpus=2 z50_stages.pgdump=1 z50_stages.rampd=0 z50_stages.lcd_mode=0 z50.logdev=/dev/mmcblk0p1";
```

(in the real file the bootargs are a single line without wraps; change only `loglevel=7`→`loglevel=3`).
Keep `z50.logdev`: on a panic the log is still written onto the card, and "writing into the ring until
the panic" is a separate edit of `z50_con_write` not included in this pair of runs [CODE, the Q1 wording].

Building the DTB (the paths from `build_lcd_release.py:119, 254`):

```
cd <workspace>\линукс\out\linux-r98-responsive\release
..\..\buildenv\temp-tools\z50-dtc-181\mingw64\bin\dtc.exe -I dts -O dtb -o Z50.DTB.new board.dts
```

Uploading onto the card without removing the card (the console must be alive):

```
python bt_console.py install <workspace>\линукс\out\linux-r98-responsive Z50.DTB
```

(the script will verify the hashes of the other boot files, upload the differing one as `Z50.DTB.new`,
run `activate` and re-verify by reading; then power the camera off and on [CODE: `bt_console.py:157-187`;
README r77: "then power the camera off and on"]).

### Steps of the pair of runs

1. Run A (loglevel=7, the current DTB) — the full R3 set, save `r98-boot-fresh-A.txt`.
2. Run B (loglevel=3, the new DTB) — the same set, `r98-boot-fresh-B.txt`.
3. Compare: t(`stage=kernel.enter`)→t(`Run /init`), `lcd.scanout-ready`, `display.first-frame`; the size
   of the `KERNLOG.BIN` tail and the number of the `dmesg` lines — identical (the ring is not truncated).
4. Rollback: restore the original `Z50.DTB` from the kit (the hash is in `manifest.json`) with the same
   `install` command (or `upload` + `activate`).

### Interpretation table

| Result | Conclusion |
|---|---|
| the kernel→init difference ≥ 1.5 s | Q1 confirmed: adopt loglevel=3 into the kit (the `board.dts` edit in the build) |
| the difference < 0.5 s | the console is not the main bottleneck → priority to Q2/Q3/Q4 and to the desktop stages |
| the camera did not boot with the new DTB | an error of the edit/build: restore the original Z50.DTB, check the dtc version against the build one |

### Risks and rollback

- ⚠ Editing the boot files on the card affects the next boot. A bad DTB = the camera does not boot
  **until the old file is restored** (the flash is not touched — there is no "brick" risk). Recovery:
  `bt_console.py install` of the original kit or `prepare-card.ps1`.
- Method A carries no risk.

### What to keep and where

- Both transcripts + the `KERNLOG.BIN` of both runs → `…\probes-hdmi\evidence\`.
- The result into the R8 table (the decision "adopt loglevel=3").

---

## R5. HDMI, the read-only part: unparking the domains and whitelist reads (the cable unplugged/plugged in)

**Not a single HDMI experiment has ever been performed on the camera.** The only attempt —
`peek 0x2016c000 64` from the old r4x console — returned emptiness and killed the session
(`usbtrace\runs\lcd-probe-20261123\57-2016-peek.log`, before the r48b edit about child isolation) [CAM].
Everything below is the first plan of the project for contact with the HDMI blocks.

### Goal

(1) make sure that the HDMI power/clock domains open from Linux with a stock-style write into the
park/unpark windows; (2) read the whitelist status registers (`0x20160414`, `0x20160600…`); (3) observe
the reaction of the status to plugging/unplugging the cable (HPD). These are steps 1–3 of the HDMI plan
[CODE, Part I §3.3].

### What is known about the domains (and an interpretation of the fresh readings of 19:06 2026-12-04)

- The HDMI domains per the stock code: desc `0x11` → **bit 17 of the word `0x04281038`**,
  desc `0x2002000D` → **bit 13 of the word `0x04281040`** (0 = enabled); the write windows: to clear the
  bit — `0x04281238`/`0x04281240`, to set it back (to park) — `0x04281138`/`0x04281140`
  [CODE: `FUN_101d9250`, doc 48 §3.1, INTERIM §19.1].
- The camera readings of 19:06 2026-12-04 [CAM, `r98-live-baseline.txt`]: `peek 0x04281038` →
  `00860b00`, `peek 0x04281040` → `dd900900`. Interpretation:
  - `0x04281038 = 00860B00`: bit 17 (0x00020000) = **1 → domain A is parked**. It agrees with
    INTERIM §19.1 and explains why the "raw" reads of `0x2016xxxx` hung the system in r44.
  - `0x04281040 = DD900900`: bit 13 (0x00002000) = **0**. By the letter of INTERIM §19.1 this would mean
    "domain B is enabled" — but in the same document the stock word `0xDD9B090F` also has bit 13 = 0
    together with the words "parked". An inconsistency in the source itself [HYP]. A credible other
    reading: the word `DD900900` is exactly the dump of the **PC mode**, obtained because the LCD replay
    of our bootloader writes `poke 0x04281240 0x000b000f` and clears the bits 0–3, 8, 11, 16, 17, 19
    [CODE: `lcd_sequence.txt:6`, doc 48 §3.3, the line "0x04281040"]. I.e. our system, after the LCD
    initialization, is in the same state of the bits 16/17/19 of the word `…040` as the PC mode of the
    stock — and the PC mode is the mode of external output. **Practical conclusion**: domain B may
    already be open; which exact bit among 13/16/17/19 is the "domain 0x2002000D" is not established.
    Therefore in this procedure the second poke is a verification one, and the decision is made by the
    fact of the readings, not by the write.
- IRQ 132/133 ("DISP_A"/"DISP_B") are not serviced in our Linux (the GIC is masked) — the statuses are
  available only by polling [CAM+CODE].

### The whitelist of reads (everything that is allowed to be read in this procedure)

`0x20160414` (DISP_SUB_STATUS, the ISR byte), `0x201605C0` (DISP_MASTER_CAUSE, bit 2 → ISR
`0x10268efc`), bank A `0x20160420…0x2016043F`, `0x20160600…0x20160620`, `0x201607FC`, `0x2017F80C`,
`0x2017F810`/`0x2017F850` (the DisSvD00 commands), `0x2017F8C0`/`0x2017F8C4` (the responses)
[CODE: `firewere\firmware\include\hw\hw_map.h:72-81`, the trace `emu-lcd-sequence.txt:22-38`].
**Everything else from the `0x2016xxxx`/`0x2017Fxxx` blocks — including the PHY `0x2016C000` — must not
be read** until a separate decision (hw_map.h:73: "DO NOT TOUCH ON THE CAMERA outside the whitelist"
[CAM S86]).

### Prerequisites

- The r98+ kit on the camera, the USB console alive (R3, step 1).
- An HDMI monitor and a cable at hand; in steps 0–2 the cable is **unplugged** from the camera.
- The command files in `cmds\` (one per step): `r5-hdmi-0-baseline-nocable.txt`,
  `r5-hdmi-1-unpark-a-and-read.txt`, `r5-hdmi-2-unpark-b-and-read.txt`, `r5-hdmi-3-hpd-plug-poll.txt`.

### Steps

Every step is a separate session `bt_console.py log <name> "<command>" …` or a line-by-line paste via
`cmd`. Keep a pause of 2–3 s between the commands (slow to the eye, not critical).

**Step 0 — baseline, the cable unplugged** (the file `r5-hdmi-0-baseline-nocable.txt`, only reads of the
safe windows — all of them were read on the camera repeatedly [CAM]):
```
cat /proc/uptime
peek 0x04281028 2          ← 0x04281028, 0x0428102C (the domain statuses)
peek 0x04281030 1          ← must be 09032c00 (selector 9 = LCD)
peek 0x04281038 5          ← 0x04281038..0x04281048: the image words of the parkings
peek 0x04287000 8          ← the islands controller: status 0x3C/0x34
peek 0x04280070 4          ← the CGU words next to CLKSTOP3
peek 0x0426a000 4          ← the candidate for "the PLL is captured"
peek 0x04281270 7          ← the park/unpark window (the images of 0x04281238/0x04281240)
cat /proc/uptime
```
Expectation: `04281038: 00860b00`, `04281040: dd900900` (19:06 2026-12-04 [CAM]).

**Step 1 — unparking domain A and the first control series of reads** (the file
`r5-hdmi-1-unpark-a-and-read.txt`):
```
cat /proc/uptime
poke 0x04281238 0x00020000     ⚠ a write: clear bit 17 (enable the domain 0x04281038.17)
peek 0x04281038 1              ← expecting 00660b00 (bit 17 = 0)
peek 0x20160414 1              ← THE FIRST whitelist read: 1 word, child-isolated
peek 0x20160600 8              ← 0x20160600..0x2016061C: the stock words FF,FF,13,0B,3D,00,7F,FF (or 0)
peek 0x201605c0 1              ← DISP_MASTER_CAUSE
cat /proc/uptime
```
If the console answered `[peek ended: …]` on **all** three reads — domain A did not open the block (or
the block also needs a clock). **Stop of step 1**, return by the park write (see "Rollback"), record the
result.

**Step 2 — domain B and the second tier of reads** (the file `r5-hdmi-2-unpark-b-and-read.txt`) —
perform it only if step 1 succeeded (the reads returned values):
```
poke 0x04281240 0x00002000     ⚠ a write: clear bit 13 of the word 0x04281040 (per INTERIM §19.1)
peek 0x04281040 1              ← cross-check: bit 13 was already 0 (DD900900) — the word will not change
peek 0x2017f80c 1              ← the DisSvD00 status
peek 0x2017f810 4              ← DISP_CMD1..+0x0C (the stock wrote 0x2017F81C..838)
peek 0x2017f8c0 2              ← DISP_RESP1/RESP2
peek 0x20160420 8              ← bank A (0x20160420..0x2016043C)
peek 0x201607fc 1              ← the last word of the stock sequence
cat /proc/uptime
```
**Fallback branch** [HYP, marked; performed only if the reads of `0x2017F8xx` at step 2 broke off while
the reads of step 1 passed]: try an explicit additional unpark `poke 0x04281240 0x00020000` (bit 17 of
the word `…040`; it has already been cleared by the LCD replay — the word will not change; the point of
the branch is to establish that "domain B" is not bit 13) and repeat `peek 0x2017f80c 1`. If this also
broke off — end the research series, return to the statics.

**Step 3 — HPD: plug/unplug the cable** (the file `r5-hdmi-3-hpd-plug-poll.txt`; steps 1–2 succeeded):
1. Plug the cable in (the monitor is on). Allow 3 s.
2. ```
   peek 0x20160414 1
   peek 0x201605c0 1
   peek 0x20160420 8
   peek 0x2017f8c0 2
   ```
3. Wait 5 s, repeat the block. Then **unplug** the cable, wait 5 s, repeat the block two more times.
4. Compare the values before/after: a change of `0x20160414` or `0x201605C0` = a live HPD.

### Expected values

| Address | Before | After step 1/2 | Source of the expectation |
|---|---|---|---|
| `0x04281038` | `00860b00` | `00660b00` | bit 17 cleared [CAM reading + CODE write window] |
| `0x04281040` | `dd900900` | `dd900900` (unchanged) | bit 13 was already 0 [CAM + HYP above] |
| `0x20160414` | (never read) | a status byte — **the first read in history**, record it as is | — |
| `0x20160600…1C` | — | in the stock `FF FF 13 0B 3D 00 7F FF 00`; in our Linux possibly 0 | [CODE emu-trace:29-37] |
| `0x2017F810/850` | — | the stock wrote the configuration into `0x2017F81C..838`; the CMD registers themselves after our boot are probably 0 | [CODE trace:22-28] |
| `0x20160420…3C` | — | the stock bank values — cross-check via CAPSNAP-HDMI (R7b) | [CODE hw_map.h:80-81] |

### Interpretation table

| Observation | Conclusion | Next step |
|---|---|---|
| Step 1: the reads returned values | domain A opens with a stock-style write; the block is alive | step 2, then step 3 |
| `0x20160414` changes when the cable is plugged in | the HPD is visible by polling without an IRQ | the R6 step "EDID/hot-plug" becomes real; request CAPSNAP-HDMI (R7b) |
| `0x20160600…` contains the stock `FF FF 13 0B …` | the HDMI encoder has already been initialized with the stock words on our system | the R6 priority rises |
| All the whitelist reads broke off after both unparks | the domains open, but there is no clock: an HDMI CLKSEL/selector is needed (a candidate — the CGU words from R2) | return to the statics + CLKPROBE; make no writes |
| a `poke` hung the console/camera (not a `peek` — the child) | a failure on a write into a domain | battery out; stop the HDMI track of the research series, send the exact command |
| `[peek ended]` on one specific address, the others alive | this address is outside the clock → strike it out of the whitelist | continue the other reads |

### Risks and rollback

- ⚠ Every `poke` is a write into a domain whose semantics are confirmed only by the statics [CODE]; in
  r44 neighboring bits of the word `0x0428103C` killed the system — **in this procedure `0x0428103C` is
  not written at all**.
- The whitelist reads are child-isolated [CODE r48b]: a read failure does not kill the system (a new
  fact; if it does kill — record it).
- The rollback of every write: the parking back — `poke 0x04281138 0x00020000` and
  `poke 0x04281140 0x00002000` (the "set the bit" windows) [CODE: FUN_101d9250]. The full rollback is
  powering the camera off (everything is in RAM).
- After step 3 it is recommended to return the word `0x04281038` to its original view (park domain A) —
  keeping the HDMI domain enabled permanently is **not** needed: `poke 0x04281138 0x00020000`, then
  `peek 0x04281038 1` (expecting `00860b00`).

### What to keep and where

- The transcripts `bt_console.py log r5-hdmi-0…3 …` → `out/camera-runs/` → copies into
  `…\probes-hdmi\evidence\`.
- Into the report: the values of the "Expected values" table as measured + the conclusion on the
  domain-B bits.

---

## R6. HDMI, the implementation part: the plan of getting to a picture (after a successful R5)

**Status: not a single write into the HDMI blocks has ever been performed; nothing from this section was
ever launched on the camera** [CAM]. Everything below is a plan with references to the sources; the order
of execution is only after the successful steps of R5 and CAPSNAP-HDMI (R7b).

### 6.1 The main architectural question: does HDMI have its own display instance

| Hypothesis | For | Against / how to check |
|---|---|---|
| HDMI lives on a **second instance** of JDSDISP (the base `0x20140000`: DCORE `0x20141000`, OSD0 `0x20142000`, OSD1 `0x20143000`) → the LCD and HDMI **simultaneously** | on the M-10V EVB the LCD DCORE and the HDMI DCORE are different blocks (`0x28905000` / `0x28901000`) [SDK, a1-github §1]; the z7-qemu model marks out **two** instances of 0x4000 each [CODE, a1-github §8]; the stock in the emulator touched `0x20140000/2000/3000/1000` at the display initialization [CODE, emu-lcd-sequence:3-6] | the only decisive fact — a stock snapshot of "the LCD + HDMI simultaneously" (R7b): on which DCORE the INTF "breathes"; plus a read of `0x20141214` (the INTF of instance 1) after the R5 unparking |
| HDMI through the **same DCORE** `0x20145xxx` with an IFS switching 1→2 | IFS=2 = HDMI [SDK] | then not simultaneously; the LCD goes dark at the IFS switching |

The decision is made by the fact; **if the instance is shared — "dual output" is cancelled** (recorded
in the §7.1 answer table as an open question [CODE]).

### 6.2 IFS and the rules of enabling the DCORE

- `DCORE.IFS` (+0x100): 0 none / 1 LCD(DPI) / **2 HDMI** / 3 MIPI; **change only in the DCORE reset**
  (and, per the order of the M-8M driver, with the clocks off) [SDK `disp8m-fb.c`; a1-github §3 step 2].
  The amendment per z7-qemu: `+0x100` is a mode, not a trigger; reading 3 is the mode value, not a sign
  of operation [CODE, a1-github §8.2]. The Z50 stock keeps `0x20145100 = 1` [CAM, LCDSNAP].
- The register revision of the Z50 = **M-10V**: `TGKST 0x204`, `TOCTL 0x208`, `INTC 0x20C`,
  `INTE 0x210`, `INTF 0x214`, `GRASA 0x4C0`, `GRAHGA 0x540`, `GRDSTA 0x580`, `GRAREN 0x5C0` [CODE,
  a1-github §6/§8 — confirmed by the stock values of LCDSNAP and replay].

### 6.3 The DCORE timings for 480p and 720p

**480p59.94 (CEA 720×480p, 27.000 MHz)** — the numbers **exactly equal the working stock LCD timing**
[CAM, LCDSNAP / replay-10], therefore they can be copied as verified:

| Register (M-10V offset) | Value | Meaning |
|---|---|---|
| POLSEL (+0x300) | `0x11` | Hsync/DE active low |
| TSL (+0x304) | `0` | progressive |
| VCYC (+0x308) | `0x020D020D` | 525 lines per field |
| HCYC (+0x30C) | `0x0000035A` | 858 pixels per line |
| OVPW (+0x310) | `0x10001` | VSYNC 1 line, counted in lines |
| HPW (+0x314) | `0x1` | HSYNC 1 pixel |
| VBLK (+0x318) / HBLK (+0x31C) | `0x1515` / `0x51` | the blanking of the stock |
| VDLY/HDLY (+0x320/24) | `0 / 0` | |
| OVSIZE/OHSIZE (+0x328/2C) | `0x1E0 / 0x2D0` | 480×720 active |
| DOMD (+0x400) | `0x41` → for HDMI **`0x10041`** (bit16 \| 0x41: YCbCr422 16 bit) | [SDK a1-github §3 step 6] |
| TOCTL (+0x208) | stock `0x100`; for HDMI **bit 9 \| bit 0** (`0x201`) | [SDK a1-github §3 step 6; the revision — see 6.2] |
| DOCT0/1/2 (+0x4D0/4D4/4D8, M-10V) | stock `0x2310 / 0x26001300 / 0x0700` → for HDMI cross-check with CAPSNAP-HDMI | the component order [CAM + a1-github §8] |

**720p60 (CEA 1280×720p, 74.25 MHz)** — the values are **computed** from CEA-861, not confirmed by the
stock [HYP]: VCYC=750 (`0x2EE`), HCYC=1650 (`0x672`), OHSIZE=1280 (`0x500`), OVSIZE=720 (`0x2D0`),
HPW=40 (`0x28`), OVPW=`0x10005`, HBLK=260 (`0x104`), VBLK=`0x1919` ((5+20)<<8|(5+20)). The pixel
frequency of 74.25 MHz requires a different LCDCK/HIFCK clock — **which CLKSEL provides it is unknown**;
therefore aim only at 480p first.

### 6.4 The stock init sequence of the HDMI blocks (`0x2016C000 … 0x201607FC`)

The stock executes it at the display initialization regardless of the cable [CODE: an emulator trace of
the stock, `emu-lcd-sequence.txt:13-38`, pc=0x1026xxxx]. The full list of words (the order preserved):

```
0x2016C000 ← 0x00000006
0x2016C018 ← 0x000000F2
0x2016C0A4 ← 0x00000000      0x2016C0CC ← 0x00000008      0x2016C0AC ← 0x00000000
0x2016C0B0 ← 0x00000060      0x2016C0B4 ← 0x00000000      0x2016C0B8 ← 0x00000071
0x2016C0A8 ← 0x00000000      (the PHY group, the field layout is a lacuna)
0x2017F81C ← 0x00000000      0x2017F84C ← 0x00000008
0x2017F82C ← 0x00000000      0x2017F830 ← 0x00000060
0x2017F834 ← 0x00000000      0x2017F838 ← 0x00000071      0x2017F824 ← 0x00000000
0x20160600 ← 0xFF  0x20160604 ← 0xFF  0x20160608 ← 0x13  0x2016060C ← 0x0B
0x20160610 ← 0x3D  0x20160614 ← 0x00  0x20160618 ← 0x7F  0x2016061C ← 0xFF
0x20160620 ← 0x00
0x201607FC ← 0x00000000
```

A ready-to-use replay format — `cmds\r6-hdmi-replay-template.txt` (the format of `lcd_sequence.txt`:
`poke ADDR VAL` / `delay N`; executed by our own code `/init hdmi-replay`, not by the console).

### 6.5 EDID / hot-plug via DisSvD00

- The command interface: `DISP_CMD1 0x2017F810`, `DISP_CMD2 0x2017F850` → the responses
  `DISP_RESP1 0x2017F8C0`, `DISP_RESP2 0x2017F8C4`; the status `0x2017F80C`; the banks
  `0x20160420…43F` / `0x201605C0…5DF`; `DISP_SUB_STATUS 0x20160414` (the ISR reads the byte),
  `DISP_MASTER_CAUSE 0x201605C0` (bit 2 → ISR `0x10268efc`, IRQ 132) [CODE: `hw_map.h:72-81`,
  INTERIM §19.1]. The camera can both give out the EDID and receive it (the service "Multi-channel input
  (HDMI/EDID)" DisSvD00) [CODE].
- **The EDID request protocol is not decoded** — a lacuna. Plan: after the R5 step 3 (a live HPD), a
  polling of `0x2017F8C0/C4` and `0x20160414` while plugging the cable in — if the stock itself (in an
  NKA session) fills the responses, they can be captured by reading; writing commands into
  `0x2017F810/850` is **forbidden until** the ISR `0x10268efc` is decoded in the decompiled code
  (`firewere\firmware\auto`).
- For the decoding: search for the handler of IRQ 132 by the ISR `0x10268efc` and the writer functions
  of `0x2017F8xx` through INDEX.csv — a separate static task (not a camera one).

### 6.6 The OSD layer: porting the configuration from lcd_linux.go

Our working configuration of the OSD0 of the LCD instance [CAM: `lcd_sequence.txt` +
`lcd_linux.go:118-222`]: `GRIDT 0x20146200 = 0x00030006`, `GRTISIZE 0x20146204 = 0x01E002D0` (720×480),
`GRIPO 0x20146210 = 0x02000301`, `GRERCV 0x20146218 = 1`, the buffers from the reserved window
**0xDFC00000** (2 MiB, no-map in the DT): the color `GRSA0 0x20146440`, the alpha `GRASA 0x201464C0`,
the strides `GRHGA 0x20146500 = 0x5A0` (1440 B), `GRAHGA 0x20146540 = 0x2D0`,
`GRISIZE0 0x20146400 = 0x01E002D0`, `GRAREN 0x201465C0 = 1`; the control: `INTF.VF` 0x20145214 bit 16
(the double clearing — adopted from `cameraLCDInit`). `GRALP 0x20146880`: 0 in the stock (with the
format 0x30006 the layer does not go dark), the vendor driver sets 0xFF — **do not touch without a
need** [CODE, doc 48 §2.1].

For the HDMI instance — the same offsets with the base `0x20142000` (the OSD0 of instance 1):
`GRSA0 0x20142440` etc. [HYP: the per-instance layout is confirmed only by the z7-qemu model]. The
buffers themselves are the same 0xDFC00000 windows (the DCORE reads the DDR directly; sharing is
possible if the instances are independent).

### 6.7 The code plan of `hdmi_linux.go` (a new file in `<workspace>\линукс\`)

The file is created only after the decision of the camera owner and a coordination with the session
that edits the tree (now the tree is edited by another session — do not fight over files). Reuse the
helpers of `lcd_linux.go` (`lcdMMIO.page/write/read/wait`, the child-process template `/init hdmi-…`
from `startCameraLCD`, the log `/run/hdmi.log`, the marks `stage=hdmi.*` into the log).

| Function | What it does | Risk |
|---|---|---|
| `hdmiEnabled() bool` | a flag from the DT/the environment (`z50.hdmi=1` in the bootargs) — off by default | none |
| `hdmiParkWords(m)` | reading/writing the domains: `0x04281238 ← 0x00020000`, `0x04281240 ← 0x00002000`, read-back `0x04281038/40` | medium (writes) |
| `hdmiProbe(m) error` | the whitelist reads of R5 (`0x20160414`, `0x20160600…20`, `0x2017F80C/810/850/8C0/8C4`), the result into `/run/hdmi.log` | low (a child) |
| `hdmiReplayRun(m, r)` | executing the sequence file (the format of `lcd_sequence.txt`), 2 ms between the writes, waits per the addresses | high (writes into 0x2016/0x2017F) |
| `hdmiInstanceInit(m, base)` | for the base `0x20140000`: the resets `0x20140000/1000/2000/3000 ← 0/1/0`, `IFS 0x20141100 ← 2` (in the reset!), the §6.3 timings, `DOMD`, `TOCTL`, `INTE/INTC`, `RPGCTL/RPGEN` | high |
| `hdmiOsdSetup(m, base, fb)` | porting §6.6 onto the chosen base | medium |
| `hdmiStart(m, base)` | `GRTRG ← 1`, `LTRG ← 1`, `DCORE.TRG ← 1`; a polling of `INTF.VF` (base+0x214 bit 16) with the double clearing | medium |
| `hdmiHPD(m) bool` | a polling of `0x20160414`/`0x201605C0` | low |
| `/init hdmi-probe`, `/init hdmi-on` | the entry points of the child processes (probe — only reads; on — the full enabler with the file `hdmi_sequence.txt`) | — |

The order of building/testing: `hdmi-probe` separately (only reads, safe), then `hdmi-on` with the 480p
timing and the **success criteria** — (a) the `INTF.VF` of the instance "breathes" (like the LCD in
`cameraLCDInit`), (b) the monitor shows 480p/60 (or the "no signal" goes away), (c) the LCD picture has
not disappeared (if the instances are different).

### 6.8 The order of the tests and the expected failures

| Step | What | Expected failure | What it means |
|---|---|---|---|
| 0 | R5 in full + the R7b CAPSNAP-HDMI | — | **without these measurements do not start the steps 1+** |
| 1 | a replay of the stock words of §6.4 (`0x2016C000…`, `0x2017F8xx`, `0x20160600…`) | the camera hung on a write | the block is not alive yet: the clock is not open → battery, stop |
| 2 | the same, after the success of step 1 | the words were written, there is no signal | see step 3 |
| 3 | the instance-1 DCORE: IFS=2 + 480p + OSD (§6.3/6.6) | the INTF of instance 1 is silent; the LCD is alive | the clock is only on the LCD instance — HDMI is not on the second instance; reconsider 6.1 |
| 4 | the same | the INTF is alive, the monitor is "out of range"/black | the timings/the polarity/the DOCT — cross-check with CAPSNAP-HDMI |
| 5 | the same | the INTF is alive, the monitor shows a picture, the LCD went dark | the DCORE is shared: the IFS switching darkens the LCD → "either the LCD, or HDMI", a decision for the camera owner |
| 6 | the 720p timings (computed) | the monitor does not lock | check what the 74.25 MHz clock lacks (R2/CGU); postpone the 720p |
| 7 | the EDID commands into `0x2017F810` | — | **forbidden** until the ISR `0x10268efc` is decoded (§6.5) |

### 6.9 What must be measured on the camera BEFORE the steps 1+

1. The R5 steps 0–3: the domains open, the whitelist reads answer, the HPD changes.
2. The R7b CAPSNAP-HDMI: a stock snapshot with the cable plugged in — which words of
   `0x0428xxxx`/`0x0426xxxx`/DCORE differ from "the LCD without a cable" (the map of the HDMI clocks,
   the live instance).
3. (desirable) The R2 CLKPROBE: the CGU words, to distinguish "the domain is open" from "there is a
   clock".

### Risks of the section

All the writes are ⚠: the block is not fully identified, there is no field layout (the PHY group
`0x2016C0A4…C8` — a lacuna), a read before the clock killed the session [CAM]. A rollback of the writes
is not provided (the replay does not return the original values by itself): the rollback = powering the
camera off. Never execute it from an NKA (there is no child isolation) — only from the Linux console/the
child processes, where a read failure does not kill init [CODE r48b].

---

## R7. CAPSNAP: a snapshot of the capture path of the stock firmware (+ CAPSNAP-HDMI)

### Goal

Take a read-only snapshot of the live path "sensor → capture → ISP → DDR slots" on the stock with a
working live view — the basis of strategy B (a replay of the capture sequences) and the read-only first
step of the strategies B/D [CODE, Part I §6.3; stage 0 of the plan: "Preparing CAPSNAP — modeled on
LCDSNAP"]. Additionally **CAPSNAP-HDMI** — the same tool with an HDMI cable: a snapshot of the clock
words and the HDMI statuses with the cable plugged in — closes the questions of R6 (the HDMI clocks,
the live instance).

**CAPSNAP does not yet exist as an application** — it is a new NKA modeled on `LCDSNAP 2`
(`<workspace>\mv10\apps\lcdsnap\lcdsnap.c`, 175 lines: snapshot → a 60 s trace of the changes →
snapshot → `A:\LCDSNAP.TXT`; reading only; the log is saved before every group — the break names the
block). The build is up to the camera owner / a separate task (this assistant does not build files per
the rules of the research series).

### What CAPSNAP must read (the table of the SNAP groups)

| Group | Range / words | Source of knowledge |
|---|---|---|
| Capture: TG | `0x20061230…0x2006128C` (the number of lines `0x2006123C`) | [CODE `hw_map.h:26-28`] |
| Capture: SDES | `0x20065000…0x2006550C` (the mode request `0x20065504`, seq `0x20065508`) | [CODE `hw_map.h:21-24`] |
| Capture: RAW | `0x20068500…0x2006851C` (the size `0x2006850C`), the statuses `0x20068210`, `0x20068140`, the statistics `0x2006A25C…0x2006A264` | [CODE `hw_map.h:29-35`] |
| Resizer | `0x20069D00/04`, `0x20069E70`, `0x20069E78`, `0x20069ED4`, `0x20069EE8/EC`, `0x20069548`, `0x2006953C`, `0x20069518`, `0x20069208/0C`, `0x20069514…28` | [CODE `hw_map.h:37-50`] |
| The output channels (the slots) | `0x20069A00…0x20069A7C` (the 4K channel: the slots 0x82800000 with a step of 0x11A8000, the progress `0x20069A7C`), `0x20069300…0x2006937C` (channel 2: the slots **0x87CB1400** with a step of **0x353A00**) | [CAM the USB dumps S70R/S71; CODE `hw_map.h:52-55`] |
| ISP / IMP0 | `0x20380018`, `0x203800FC` (the mono switches), `0x20380B00` (the matrix), the first words `0x20382400`, `0x203842C0`, `0x203844C8`, `0x20384A74` (the PC tables) | [CODE Part I §6.1] |
| The sensor port (USIO ch8) | `0x2C0A0808…0x2C0A0868` — **start with +0x08**: do not read the TX (+0x00) and RX (+0x04) registers, a read of RX pops the FIFO out (the LCDSNAP lesson) | [CODE `lcdsnap.c:4-5`, hw_map.h:16] |
| The DDR slots (a check of the frame turnover) | 16 words each from the two slots `0x87CB1400` and `0x87CB1400+0x353A00`, repeated 2 s into the trace: if they change — the frames are flowing | [CAM the slots; HYP the method] |
| (CAPSNAP-HDMI only) the clocks/the domains | `0x04280070…0x0428009C`, `0x04281028…0x0428104C`, `0x0426A000…0F`, `0x04281270…128C` | [HYP the plan from R6 §6.9] |
| (CAPSNAP-HDMI only) the HDMI statuses | the whitelist of R5: `0x20160414`, `0x201605C0`, `0x20160600…20`, `0x201607FC`, `0x2017F80C/810/850/8C0/8C4`, the bank `0x20160420…3F` | [CODE hw_map.h] |

The method of the trace — as in LCDSNAP: merge all the words into a watch list (a limit of ~320
addresses), 60 s of polling with the recording "C <ms> <address> <old>><new>", a stop by MENU
[CODE `lcdsnap.c:93-137`].

### What the camera owner does (the stock, live view, without a cable — "CAPSNAP")

1. Build/obtain `CAPSNAP.NKA` (modeled on lcdsnap.c; the build `build_nka.py` with the entry
   `capsnap_main`).
2. Power the camera off, the card into the PC; rename the old `SNAKE.NKA`; copy `CAPSNAP.NKA` →
   `A:\SNAKE.NKA`; verify the size/sha256 (as in R1).
3. The card into the camera, power on normally, video mode, **make sure that the live view on the LCD
   works** (the screen shows the image from the sensor).
4. Menu → Apps → run. The screen: `READING REGISTERS`, then
   `COVER EYE SENSOR 2 S, UNCOVER / REPEAT 3 TIMES. MENU = STOP` — **cover with a finger the eye sensor
   at the viewfinder for 2 s, release, repeat 3 times** (the LCD goes dark/lights up — these are exactly
   the switchings that will get into the trace), then wait for the end (60 s) or press MENU.
5. `SAVED A:\CAPSNAP.TXT` → MENU, power off, the card into the PC, collect the file.

The variant "CAPSNAP-HDMI": the same, but **plug the HDMI cable into the camera and switch the monitor
on BEFORE powering the camera on**; the live view on the LCD must stay on (the stock shows the preview
over HDMI — a factoid of §7.1 [CODE]); in the SNAP table the clock/HDMI groups from the table above are
additionally included.

### The read-only first steps of the strategies B and D (after CAPSNAP)

**B — Linux repeats only the reads** (the file `cmds\r7-linux-capture-readonly.txt`; the capture path in
our Linux may be powered down — the reads are child-isolated, a read failure = a measured result):
```
peek 0x20061230 24
peek 0x20065000 4
peek 0x20065500 16
peek 0x20068500 8
peek 0x20068210 1
peek 0x20068140 1
peek 0x20069d00 2
peek 0x20069e70 4
peek 0x20069ee8 2
peek 0x20069a00 32
peek 0x20069300 32
cat /proc/uptime
```
A cross-check with CAPSNAP: the discrepancies "the live stock ↔ Linux" — the exact list of what the
replay of strategy B must reproduce; `[peek ended]` on a group = the domain is powered down in Linux →
open it with a separate decision (per the protocol of R5 — only after CAPSNAP shows which domains the
stock enables).

**D — an NKA reads the live-view slot for 10 s** (a new mini-application "SLOTDUMP", modeled on
LCDSNAP): every 2 s read 32 words from `0x87CB1400` (channel 2, the slot step `0x353A00`) and the
progress `0x2006937C`, write into `A:\SLOTDUMP.TXT`. Criterion: the slot words change between the
samples → the frames are flowing into the readable DDR → strategy D is real (a ring buffer + a counter).
The application is not written yet; writing it is a separate task, launching it is the decision of the
camera owner (the reads of the DDR and the channel are read-only, the risk is as with LCDSNAP).

### Expected output and interpretation (briefly)

- CAPSNAP: a BEFORE-snapshot of the live path (the RAW size ~5600×3174 in `0x2006850C`, the resizer 7/5,
  the slots 0x87CB1400…), a "C …" trace at the switchings of the screen, an AFTER-snapshot.
- If the slot words in the trace change every ~33 ms (30 fps) — the live-view channel is confirmed
  quantitatively.
- CAPSNAP-HDMI: a diff of the clock words "the cable unplugged/plugged in" → the candidates for "the
  HDMI clock" for R6 §6.9.

### Risks and rollback

- The application only reads; the only risk is a read of an unmeasured block (in the LCDSNAP protocol
  there were no blocks; every new range is a new `# READ` line + a save → the break names the block;
  battery out, show the file). Never read the RX-FIFO of the sensor and the SPI ch9 RX.
- The risk of the reads of the DDR slots is zero (ordinary memory).

### What to keep and where

- `A:\CAPSNAP.TXT` → `<workspace>\mv10\evidence\camera\CAPSNAP-<date>.TXT` (+ the variant
  `CAPSNAP-HDMI`).
- The transcript `r7-linux-capture-readonly.txt` → `out/camera-runs/` + a copy into
  `…\probes-hdmi\evidence\`.

---

## R8. A consolidated checklist of the experiments by increasing risk and the decisions they feed

| # | Experiment (procedure) | Method | Risk | What bad can happen | The decision it feeds |
|---|---|---|---|---|---|
| 1 | A fresh boot timing of r98 (R3) | the Linux console, only reads | none | — | the priorities of optimizing the boot/UI (Q1–Q4, the task of the UI assistant) |
| 2 | loglevel=7 vs 3 (R4): method A (runtime) | `write /proc/sys/kernel/printk 3` | none | — | the cost of the current logging |
| 3 | R4 method B (DTB loglevel=3) | an edit of the DTB + `install` | low ⚠ | a bad DTB → the camera does not boot until the file is restored (the flash is intact) | accept/reject loglevel=3 (Q1) |
| 4 | HWPROBE5 (R1) | NKA, writes only its own system registers, restoring them | low | a hang → battery (no precedents) | close the FPU question formally; `CONFIG_NEON=n` |
| 5 | CAPSNAP stock (R7) | NKA, only reads of the active blocks | low-medium | a read of an unmeasured block → battery; the protocol names the block | the start of strategy B (a replay of the capture) |
| 6 | SLOTDUMP: a read of the live-view slot for 10 s (R7-D) | NKA, reads of the DDR + channel 2 | low-medium | as in (5) | the expediency of strategy D ("the camera next to Linux") |
| 7 | CAPSNAP-HDMI (R7b) | NKA, reads + the cable | low-medium | as in (5) | the map of the HDMI clocks, the live instance (R6 §6.9) |
| 8 | CLKPROBE (R2) | NKA, only reads of the unmeasured CGU window | medium ⚠ | a read of an unclocked window can hang the bus → battery; the log names the group | whether to continue the overclocking topic (decision No. 6 of the CPU report) |
| 9 | HDMI read-only (R5): the unparking of the domains + the whitelist + the HPD | the Linux console: 2 pokes ⚠ + a child-isolated peek | medium ⚠ | a poke into a domain can hang the SoC (battery); a peek failure kills only the child | whether HDMI is realistic at all; the question "is the instance its own" |
| 10 | A long run of L1PCTL=3 + recording + Wi-Fi 30–60 min (from the CPU report §7.3) | the normal operation of the camera | medium (not our assistant) | it is unknown why Nikon switched the prefetch off | the ×3-to-memory stability in real life |
| 11 | HDMI steps 1–2: a replay of the stock words into `0x2016C000…` (R6) | Linux, a child process with writes | **high ⚠⚠** | the first write into the HDMI blocks in history; a failure = battery | the way to an HDMI output |
| 12 | HDMI steps 3+: the instance-1 DCORE, IFS=2, 480p, OSD (R6) | Linux, `hdmi-on` | **high ⚠⚠** | to darken the LCD (a shared DCORE), a black screen, a hang | an HDMI picture; "the LCD+HDMI simultaneously" yes/no |
| 13 | The EDID commands `0x2017F810/850` (R6 §6.5) | — | forbidden | a conflict with the ISR of the stock `0x10268efc` | — (only after the decoding) |

The order of execution: 1→2→3→4 (independent, can be on any day), 5→6→7 (an NKA session), 8 (an NKA
session, when the overclocking topic is current), 9 (a Linux session; only after 7 for completeness),
10 in parallel, 11–12 — a separate decision of the camera owner after 7+9, 13 — do not execute.

---

## Files of this research series

- `REPORT-RU.md` — this report.
- `cmds\r3-boot-timing-console.txt` — the commands of R3 as one list.
- `cmds\r5-hdmi-0-baseline-nocable.txt`, `cmds\r5-hdmi-1-unpark-a-and-read.txt`,
  `cmds\r5-hdmi-2-unpark-b-and-read.txt`, `cmds\r5-hdmi-3-hpd-plug-poll.txt` — the steps of R5.
- `cmds\r6-hdmi-replay-template.txt` — a replay of the stock HDMI sequence in the format of
  `lcd_sequence.txt` (executed by the code `/init hdmi-replay`, **not by the console**, only after
  step 0).
- `cmds\r7-linux-capture-readonly.txt` — the Linux reads of the capture path (strategy B, step 1).

Sources (all were read and cross-checked in this research series):
`f-fpu-neon\{hwprobe5.c, build_hwprobe5.py,
test_hwprobe5.py, out\*.txt}`; `g-clock-overclock\{clkprobe.c, REPORT-RU.md}`; `2026-12-04-CPU-VFP-NEON-
CLOCK-ITOGI-RU.md` §2/3/7; `mv10\docs\08-…-RU.md`; `mv10\docs\48-…-RU.md` §2/3/4/5/7/9;
[`a5-lcd-controller\INTERIM-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a5-lcd-controller/INTERIM-RU.md) §19; [`a1-github\LCD-JDS DISP-REGMAP-FOR-Z50-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-24-socionext-lcd/a1-github/LCD-JDS%20DISP-REGMAP-FOR-Z50-RU.md);
[`2026-11-25-LINUX-Z50-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-11-25-LINUX-Z50-ITOGI-RU.md); [`2026-12-04-LINUX-BOOT-HDMI-BROWSER-SENSOR-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-LINUX-BOOT-HDMI-BROWSER-SENSOR-ITOGI-RU.md)
(part I §3, §6, §7); `firewere\firmware\include\hw\hw_map.h:72-92`;
`линукс\{debugshell_linux.go, lcd_linux.go, lcd_sequence.txt, journal_linux.go, bt_console.py,
verify_kit.py, README.md, build_lcd_release.py, kernel/z50-stage-led.patch,
out\linux-r98-responsive\release\board.dts}`; [`линукс\out\camera-runs\r98-live-baseline.txt`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/r98-live-baseline.txt);
`линукс\usbtrace\runs\lcd-probe-20261123\{emu-lcd-sequence.txt, 57-2016-peek.log}`;
`mv10\apps\lcdsnap\{lcdsnap.c, README-RU.txt}`; `mv10\apps\` and `main\lcd\` (the command files u0/t1).

## Provenance

- `<workspace>` — the research workspace `Z:\proshivka` (not part of the repository).
