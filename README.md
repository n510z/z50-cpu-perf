# z50-cpu-perf — CPU and performance research for the Nikon Z50

[Русская версия](README.ru.md)

<!-- quick-start -->
**RU**  Как работают процессор и тактирование Nikon Z50? Здесь собраны измерения и исходные журналы. Начните с извлечения страниц регистров из записи реального запуска Linux.

**EN**  Explore CPU and clock measurements on the Nikon Z50. Start by extracting register pages from a recorded Linux session on the camera.

## Проверка на ПК · Check on your PC

| Русский | English |
|---|---|
| Python 3.12. [Журнал r89](data/r89-fault-20261203-225821.txt) и [контрольная выборка](data/pgdump-r89-20261203-clock-pages.txt) входят в проект. | Use Python 3.12. The [r89 transcript](data/r89-fault-20261203-225821.txt) and [reference](data/pgdump-r89-20261203-clock-pages.txt) are included. |
| `R89-PASS` подтверждает совпадение 20 страниц. Тест не меняет частоту процессора. | `R89-PASS` confirms that 20 pages match. The test never changes the CPU clock. |

**Code → Download ZIP** · Распакуйте проект и откройте PowerShell в папке с [reproduce.py](reproduce.py). / Extract the project and open PowerShell in the folder containing [reproduce.py](reproduce.py).

```powershell
py -3.12 -B reproduce.py
```

**RU**  Чтобы сохранить результат, выполните команду ниже в папке без `pages.txt`.

**EN**  To keep the results, run this in a folder without an existing `pages.txt`.

```powershell
py -3.12 -I -B -X utf8 tools/pgdump/extract_pgdump.py data/r89-fault-20261203-225821.txt pages.txt
```

**RU** · [Результаты](docs/proven-cpu-facts.ru.md) · [Данные и скрипты](docs/tools-and-artifacts.ru.md)

**EN** · [Findings](docs/proven-cpu-facts.md) · [Data and scripts](docs/tools-and-artifacts.md)

[Опыты по теме / Related tests (reports in Russian)](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/README.md) · [Все 12 серий / All 12 series](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/README.md)

<!-- /quick-start -->

> **[Support the project](https://donatr.ee/zondst/)** · Development took nearly two months. Your support helps me continue researching the Nikon Z50, test new features on the camera and release updates.

A distilled, evidence-referenced write-up of the CPU/performance research done on the Nikon Z50 (EXPEED 6 = Socionext Milbeaut M-10V) during the firmware-hacking project: proven Cortex-A7 facts, the proof that FPU/NEON are absent from the silicon, the clock tree, why CPU overclocking is a dead end so far, the SD-card speed cap, the list of missed hardware accelerations, ready-to-apply UI speedup candidates, and an appendix on Unicorn ARM benching pitfalls.

**Proven vs hypothesis is separated everywhere.** Tags used across the docs:

| Tag | Meaning |
|---|---|
| **[CAM]** | measured on the real camera (log/probe, line referenced) |
| **[STATIC]** | firmware statics / disassembly / our own code |
| **[TRM]** | Cortex-A7 MPCore TRM r0p3 (ARM DDI 0464D) |
| **[SDK]** | vendor sources (path + line) |
| **[HYP]** | hypothesis or estimate (arithmetic shown where possible) |
| **[QEMU]** | executed by real firmware code in QEMU |
| **[UNI]** | executed in Unicorn or on a host stand with stub services |
| **[PLANNED]** | planned, not done |
| **[CODE]** | read in the code or files of an external project |
| **[WEB]** | public web source (URL) |

## Quick answers

| Question | Answer | Status |
|---|---|---|
| [What CPU?](docs/proven-cpu-facts.md) | 2 x Cortex-A7 r0p5 (`MIDR=410FC075`) at 400 MHz in the tests, Secure mode, L1 32K+32K, **no L2** | [CAM] proven |
| [Is VFP/NEON there, maybe just locked?](docs/fpu-neon-absence.md) | **No — absent from the silicon.** cp10/cp11 of CPACR/NSACR are RAZ/WI exactly per the TRM rule "FPU and Advanced SIMD not implemented"; the stock firmware disables VFP itself and no enabling code exists | [CAM]+[STATIC]+[TRM] proven |
| [Can the CPU be overclocked?](docs/overclock-dead-ends.md) | **No proven path.** No frequency register exists in the firmware or vendor sources; the candidate clock windows were already read on camera and contain no CLKSEL/PLLCNT/CLKSTOP words. No Z50 overclock is demonstrated here. | read-only search so far |
| [What already speeds things up?](docs/proven-cpu-facts.md) | L1 prefetch (`ACTLR=0x6040`) is **already active under Linux** (the stock firmware disables it for itself): measured ×2.9-3.3 on memory ops | [CAM] |
| [SD reads](docs/sd-card-bottleneck.md) | The [later camera test](https://github.com/n510z/z50-linux/blob/main/research-2026-12/linux3/docs/25-RETRO-SNES-EARLY4-RU.md) measured about 10.5 MiB/s with direct reads of 48 MiB in 4.49 and 4.56 s. The 3–5.5 MB/s estimate concerns early boot. A 12.5 MHz cap for this build is unconfirmed. | [CAM] |
| [Biggest wins?](docs/missed-accelerations.md) | RGBA8888 scan-out (one ready command), candidates C1-C4 (already implemented, host-tested), bootargs fixes, kernel config matching all three vendor defconfigs | [UI speedups](docs/ui-speedup-candidates.md) |
| What is new on these topics (2026-12-07)? | SD-card clock: the patch is ready, but the camera run of 02:41 disputes its premises; the desktop frame by the corrected estimate is 20–31 ms, not 35–50; five causes of slowness, the map of SoC accelerators and the order of work are in z50-linux | [sd-card-speed](https://github.com/n510z/z50-linux/blob/main/docs/sd-card-speed.md), [theories](https://github.com/n510z/z50-linux/blob/main/docs/theories.md) |

## Repository map

| Path | Contents |
|---|---|
| [`docs/proven-cpu-facts.md`](docs/proven-cpu-facts.md) · [RU](docs/proven-cpu-facts.ru.md) | CPU identity, caches, Secure mode, 400 MHz, L1 prefetch — with the evidence trail |
| [`docs/fpu-neon-absence.md`](docs/fpu-neon-absence.md) · [RU](docs/fpu-neon-absence.ru.md) | the full FPU/NEON proof, why it matters for Linux userspace and codec maths |
| [`docs/clock-tree.md`](docs/clock-tree.md) · [RU](docs/clock-tree.ru.md) | clock windows, what BootLoader/EG actually write, the camera pgdump, the M10V school mapping |
| [`docs/overclock-dead-ends.md`](docs/overclock-dead-ends.md) · [RU](docs/overclock-dead-ends.ru.md) | what was tried and closed, what remains as hypotheses, safety rules |
| [`docs/sd-card-bottleneck.md`](docs/sd-card-bottleneck.md) · [RU](docs/sd-card-bottleneck.ru.md) | the proposed 12.5 MHz driver limit, boot timeline, fixes ordered by gain/risk |
| [`docs/missed-accelerations.md`](docs/missed-accelerations.md) · [RU](docs/missed-accelerations.ru.md) | the accelerator rating: RGBA scan-out, sprites, scaling, GPU, XH2D, JPEG, H.264 decoder, DMA, QoS |
| [`docs/ui-speedup-candidates.md`](docs/ui-speedup-candidates.md) · [RU](docs/ui-speedup-candidates.ru.md) | why "slideshow/RDP", the ready C1-C4 candidates, 14 levers, staged plan |
| [`docs/unicorn-bench-appendix.md`](docs/unicorn-bench-appendix.md) · [RU](docs/unicorn-bench-appendix.ru.md) | Unicorn 2.1.4 ARM quirks (UDEF→svc trick, banked VBAR, CP_REG layout, more) |
| [`docs/tools-and-artifacts.md`](docs/tools-and-artifacts.md) · [RU](docs/tools-and-artifacts.ru.md) | what each tool/data file is, where it came from, sha256 sums |
| [`docs/archive/`](docs/archive/) | verbatim copies of the original research reports (Russian original + full English translation): HWPROBE and Linux, hardware accelerations, clock windows and overclocking, HDMI probes — [index](docs/archive/README.md) |
| [`tools/hwprobe/`](tools/hwprobe/) | the camera-proven probe HWPROBE (source + build + Unicorn stand) |
| [`tools/hwprobe5/`](tools/hwprobe5/) | HWPROBE5 — one-run FPU/NEON verdict (never run on camera; the decision to run it is still open) |
| [`tools/clkprobe/`](tools/clkprobe/) | CLKPROBE — read-only clock-window probe (never run) |
| [`tools/pgdump/`](tools/pgdump/) | scripts for the camera clock-window dump |
| [`tools/ui-candidates/`](tools/ui-candidates/) | [Instructions](tools/ui-candidates/README.md), [C3 and C4 patch](tools/ui-candidates/ui-candidates.patch) and [original C1–C4 diff](tools/ui-candidates/r98-ui-candidates.diff) |
| [`tools/research/`](tools/research/) | the working scans of the 2026-12-04 series behind the FPU/NEON and clock-window proofs ([README](tools/research/README.md)) |
| [`data/`](data/) | camera pgdump of the clock pages, scan logs proving "no VFP code", [pll-rate-table.csv](data/pll-rate-table.csv) |

Each document exists as an English `.md` and a full Russian `.ru.md` pair, cross-linked at the top.

## Related repositories

- [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md) — the Linux kit side: kernel builds, DTB, config diffs (all kernel changes referenced here belong there).
- [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.md) — the H.264 encoder budget at `0x24070000`; the hardware decoder of the same block is noted here.
- [z50-firmware-re](https://github.com/n510z/z50-firmware-re/blob/main/README.md) — EG firmware static analysis (the CPACR/ACTLR writers and clock-window writers cited here).
- [z50-ghidra](https://github.com/n510z/z50-firmware-re/blob/main/z50-ghidra/README.md) — decompiling the firmware in Ghidra, the function index and symbol maps (how the addresses cited here were found).
- [z50-qemu-emulator](https://github.com/n510z/z50-qemu-emulator/blob/main/README.md) — the QEMU stand (its `cortex-a15` CPU model is a modelling choice, see [proven-cpu-facts, §5](docs/proven-cpu-facts.md#5-things-that-are-easy-to-get-wrong)).
- [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.md) — the SAPP loader (it repeats the bootloader's clock-domain writes; no "hidden overclock").
- [z50-open-gate](https://github.com/n510z/z50-open-gate/blob/main/README.md), [z50-apps-menu](https://github.com/n510z/z50-apps-menu/blob/main/README.md), [nikon-research-landscape](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/README.md) — other directions of the same project.
- [z50-firmware-reconstruction](https://github.com/n510z/z50-firmware-reconstruction/blob/main/README.md) — a readable C reconstruction of the EG module by verified contracts, the symbol map with evidence classes, the EG-RECON image with self-tests

## Credits

- Documentation: the ARM Cortex-A7 Technical Reference Manual and the ARM Architecture Reference
  Manual (ARMv7-A) — the rules by which the absence of FPU/NEON is proven (`[TRM]`).
- Tools: [Unicorn Engine](https://www.unicorn-engine.org/) and [QEMU](https://www.qemu.org/)
  — the execution environments of the test stands (not part of the repository tree).

## License and rights

This repository is published under a free license, **GNU GPL v3.0 or later**
(`GPL-3.0-or-later`); the license text is the [LICENSE](LICENSE) file in the
repository root. The license covers the own materials: the documentation, the Go
code, the Python and shell scripts, the measurement data and the texts. Files
without their own SPDX header are covered by the repository license.

- Four own files carry the `GPL-3.0-or-later` SPDX header (the headers are kept unchanged):
  [`tools/hwprobe/hwprobe.c`](tools/hwprobe/hwprobe.c), [`tools/hwprobe5/hwprobe5.c`](tools/hwprobe5/hwprobe5.c), [`tools/clkprobe/clkprobe.c`](tools/clkprobe/clkprobe.c) and the
  working copy [`tools/research/f-fpu-neon/hwprobe5.c`](tools/research/f-fpu-neon/hwprobe5.c); the header matches the repository
  license.
- There is no third-party code in the repository. The external tools (Unicorn Engine, QEMU,
  the Go compiler) are distributed under their own licenses and are not part of the tree.
- Nikon firmware images are never committed to this repository.

Anyone reusing the materials must name this repository and the original
repositories and projects listed in the Credits section.

## Provenance and status

Everything here was distilled from the research series of 2026-12-04 (source folders [`Z:\proshivka\isledovania\2026-12-04-cpu-fpu-clock\`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/README.md) and [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/README.md) plus their merged `*-ITOGI-RU.md` reports) and from camera evidence of 2026-11-14 / 2026-11-22 / 2026-11-23 / 2026-12-03. In that series nothing was flashed and nothing was run on the camera; the tools under [`tools/`](tools/) are provided as prepared artifacts, and HWPROBE5/CLKPROBE have not been run on a camera so far — that decision is still open.
