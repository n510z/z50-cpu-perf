# Tools and artifacts in this repository

[Русская версия](tools-and-artifacts.ru.md)

Part of **z50-cpu-perf**.

Everything was copied from read-only working folders under [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (originals untouched). The original path is given for each item.

## `tools/hwprobe/` — the HWPROBE camera probe (hardware-proven 2026-11-14)

Original: [`Z:\proshivka\mv10\apps\hwprobe\hwprobe.c`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/hwprobe/hwprobe.c) (+ `build_hwprobe.py`, `test_hwprobe.py`; older `hwprobe{1,2,3}.c.bak` live there too). Logs: [HWPROBE 1](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-1-2026-11-14.TXT) · [HWPROBE 3](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-3-2026-11-14.TXT) · [HWPROBE 4](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-4-2026-11-14.TXT). Write-up and methodology: [`Z:\proshivka\mv10\docs\08-HWPROBE-AND-LINUX-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/08-HWPROBE-AND-LINUX-RU.md). This probe produced the evidence base of the CPU facts ([proven-cpu-facts](proven-cpu-facts.md)).

## `tools/hwprobe5/` — HWPROBE5, a one-run confirmation that FPU/NEON are absent

Original: [`Z:\proshivka\isledovania\2026-12-04-cpu-fpu-clock\f-fpu-neon\`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon). Contents: `hwprobe5.c` (a descendant of hwprobe.c, unmodified), `build_hwprobe5.py`, the stand `test_hwprobe5.py` (Unicorn 2.1.4, 3 scenarios), the ready `HWPROBE5.NKA` — 5852 B, sha256 `46df911c9a757bd7f33873d10bdc97afc307769b72d0ad71627ebf382a7159bd`. **Never run on the camera**; to run it, the file is renamed to `SNAKE.NKA` (the decision to run it is still open). Writes only CPACR/NSACR/VBAR/FPEXC (restored) plus a heap vector table; no ldrex/strex anywhere; touches no devices. The `FPU_PRESENT=` verdict line — see [fpu-neon-absence](fpu-neon-absence.md) §6. Stand pitfalls — [unicorn-bench-appendix](unicorn-bench-appendix.md).

## `tools/clkprobe/` — CLKPROBE, a read-only clock-window probe

Original: [`Z:\proshivka\isledovania\2026-12-04-cpu-fpu-clock\g-clock-overclock\`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock/REPORT-RU.md) (sub-investigation G; the consolidated text carries the corrections of the consolidated check — see [clock-tree](clock-tree.md) and [overclock-dead-ends](overclock-dead-ends.md)). Contents: `clkprobe.c`, `build_clkprobe.py`, `CLKPROBE.NKA` — 2360 B, sha256 `7bbf81a1a063a47c8b2f9411ff13cbb8cf8e1146ca167f8f60dfbff4c74e5269`. **Never run.** After the camera pgdump its value is reading the windows **in stock** plus windows `0x04280120/0x04280220`.

## `tools/pgdump/` — scripts for the clock-window dump

Original: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\coord-pgdump\`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/coord-pgdump). `extract_pgdump.py` extracts the dump from a camera log (`z50_stages.pgdump=1` prints non-zero words of system pages into KERNLOG); `oc_check.py` cross-checks OC-report addresses. The dump itself is in `data/pgdump-r89-20261203-clock-pages.txt` (source: [`линукс\out\camera-runs\r89-fault-20261203-225821.txt`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/r89-fault-20261203-225821.txt), lines 620-706; the reader is `z50-stages.c` in `z50-stage-led.patch`, lines 2626-2678).

## `tools/ui-candidates/` — the ready candidates C1-C4

Original: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\ui-perf\candidates\`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/candidates). Six modified Go files + two new tests + `r98-ui-candidates.diff` + `APPLY.txt` (application instructions; bootargs keys `z50.pokedelay_us`, `z50.loud`). Host tests 10/10, ARMv7 soft-float cross-build — ok. Details — [ui-speedup-candidates](ui-speedup-candidates.md).

## `data/`

| File | Contents | Original |
|---|---|---|
| [`pgdump-r89-20261203-clock-pages.txt`](../data/pgdump-r89-20261203-clock-pages.txt) | the camera dump of the clock windows (r89, 2026-12-03) | `coord-pgdump\` |
| [`pll-rate-table.csv`](../data/pll-rate-table.csv) | RATE encodings 400…800 MHz (SC2000 school; unverified on EXPEED 6) | `oc-clock\pll-rate-table.csv` |
| [`cp15-raw-scan.txt`](../data/cp15-raw-scan.txt) | raw CPACR/NSACR/ACTLR scan over both images (both halfword orders) | `f-fpu-neon\out\` |
| [`vfp-scan-own-mode.txt`](../data/vfp-scan-own-mode.txt) | two repeat VFP/NEON scan passes (all "hits" false) | `f-fpu-neon\out\` |
| [`z50-strict-scan.txt`](../data/z50-strict-scan.txt) | strict scan (sub-investigation F): 0 VMRS/VMSR, 0 NEON, 9 false decodes | `f-fpu-neon\agent-f-draft\` |

## The `C:tmpz50-perfuistdtest/main.go` artifact investigation — NOT a perf tool

The folder `Z:\proshivka\C:tmpz50-perfuistdtest\` (its name is the Windows path `C:\tmp\z50-perfuistdtest` mangled during the copy onto the network drive; such a name is impossible on local NTFS but allowed on the network FS) contains a single 144-byte `main.go`:

```go
package main
import (
 "crypto/sha1"
 "net/http"
 "fmt"
)
func main(){ h:=sha1.Sum([]byte("x")); _,_=http.Get("http://x/"); fmt.Println(h[0]) }
```

This is **not** a measurement tool: there are no timings, loops, or statistics output. It is a minimal Go standard-library linkage smoke test — it imports `crypto/sha1` and `net/http` and touches one function of each, forcing the toolchain to link both packages (a typical build/size check for `GOOS=linux GOARCH=arm GOARM=7 softfloat` — the same profile as the Go UI kit; the name reads as "perf ui std[lib] test"). It is not included under tools/ (it is not a tool) and is quoted here for completeness.
