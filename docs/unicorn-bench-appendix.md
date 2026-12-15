# Appendix: Unicorn 2.1.4 ARM (cortex-a7) benching pitfalls for Z50 stands

[Русская версия](unicorn-bench-appendix.ru.md)

Part of **z50-cpu-perf** · Learned 2026-12-04 while building the HWPROBE 5 stand ([tools/hwprobe5/test_hwprobe5.py](../tools/hwprobe5/test_hwprobe5.py), three scenarios passing; modelled on the camera-proven [tools/hwprobe/test_hwprobe.py](../tools/hwprobe/test_hwprobe.py)). Every item is "model behaviour" of the Unicorn stand [UNI], **not** a fact about the hardware.

Each of these produced a wrong bench result or a wrong hardware conclusion before it was found.

## 1. Undefined instructions never reach the INTR hook

Unicorn stops with `UC_ERR_INSN_INVALID` (same for an SCR read in Non-secure state). The trick: patch the site to `svc #255; nop` (halfwords `0xDFFF, 0xBF00`) and vector by hand in `UC_HOOK_INTR`: `SPSR_und = CPSR`, `LR = site + 4`, `CPSR = 0x1D3`, `PC = VBAR + 4`. SVC does reach the hook; the PC seen there may be site or site + 2.

## 2. VBAR is banked; the CP_REG layout

- `UC_ARM_REG_CP_REG` is the tuple **(cp, is64, sec, crn, crm, opc1, opc2)**.
- VBAR is banked: in Secure state read it with `sec=1`, otherwise the read returns 0 and vectoring jumps to address 4. SCR/CPACR/NSACR: `sec=0`.
- Reset state is **Non-secure** (SCR.NS = 1): for Secure scenarios write SCR.NS = 0 through the API before `emu_start`.

## 3. Model quirks (not hardware)

- CPACR keeps only bits 31:30 and 23:20; in Non-secure state with NSACR = 0 the whole CPACR is RAZ/WI.
- MVFR2 is not implemented (undefined); it does not exist on ARMv7 either.
- L2CTLR in the model reports one core — per-core loops effectively cover core 0 only.
- `mrs cpsr` shows the T bit as 0 (the camera logs show the same — a convenient coincidence).

## 4. No-FPU behaviour must be emulated

On a per-site CODE hook: write the register with the masked value and skip (`PC = addr + 4 | T`). The HWPROBE5 stand models the RAZ/WI fields and Non-secure answers this way.

## 5. Thumb-32 words in memory are stored high halfword first

`struct.pack('<HH', w >> 16, w & 0xFFFF)`. Packing as `<I` splits every instruction into two junk 16-bit ones (cost an hour of wrong conclusions).

## 6. Multi-instance runs are flaky

A single intermittent false "Invalid instruction" appears when dozens of `Uc` instances run in one process at the same addresses. The stand re-executes once in a fresh process on that error (`--retried`).

## 7. A CODE hook added after a block was translated may not fire

The cheap and exact alternative is a block-hook audit: decode each executed block once, cache by address (in the stand this yields the full privileged-write list: only CPACR, NSACR, VBAR, ICIALLUIS/BPIALLIS, FPEXC, CPSR).

## 8. Rules of thumb

- Start new NKA stands from [tools/hwprobe5/test_hwprobe5.py](../tools/hwprobe5/test_hwprobe5.py).
- Verify any "model behaviour" with a tiny one-instruction experiment before trusting it.
- Remember: **the model is not a hardware proof** (example: the expected camera answer `FPU_PRESENT=0` — see [fpu-neon-absence](fpu-neon-absence.md) §6).
- The QEMU CPU model (`cortex-a15`) [QEMU] is a separate modelling choice of the emulator, see [z50-qemu-emulator](https://github.com/n510z/z50-qemu-emulator/blob/main/README.md).
