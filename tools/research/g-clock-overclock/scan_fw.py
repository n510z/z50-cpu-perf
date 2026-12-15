#!/usr/bin/env python3
"""Read-only scanner of the Z50 stock EG image (base 0x10020000).
1) ASCII strings matching clock-related keywords;
2) 32-bit literals equal to candidate register block addresses (as absolute
   addresses, and as offsets used with a base in rN);
3) copies of the M10V CGU magic 0x10A410A4 and PLLCNT-style values.
Nothing is written back; output goes to stdout.
"""
import re
import sys

IMG = r"Z:\proshivka\emulator\firmware\extracted\z50-eg-stock.bin"
BASE = 0x10020000

KEYWORDS = re.compile(
    rb"(?i)(clk|clock|pll|freq|dvfs|powersave|lowpower|wfi|idle|cpg|cgu|"
    rb"apll|cpuclk|cpuclock|sysclk|hclk|pclk|aclk|mclk|osc|xtal|voltage|"
    rb"dvfs|opp|pmu|regulator|vcore)")

def read_img(path):
    with open(path, "rb") as f:
        return f.read()

def strings(data):
    out = []
    for m in re.finditer(rb"[\x20-\x7e]{4,}", data):
        s = m.group(0)
        if KEYWORDS.search(s):
            out.append((BASE + m.start(), s.decode("ascii", "replace")))
    return out

def literals(data, values):
    found = {}
    for v, name in values:
        pat = v.to_bytes(4, "little")
        start = 0
        while True:
            i = data.find(pat, start)
            if i < 0:
                break
            # a literal can appear as movw/movt pairs too; report word matches
            found.setdefault(name, []).append(BASE + i)
            start = i + 1
    return found

def movw_movt(data, value):
    """Find Thumb movw/movt pairs loading `value` (16-bit halves).
    movw Rd,#imm16: f240.... (T3 encoding), movt: f2c0...."""
    lo = value & 0xFFFF
    hi = (value >> 16) & 0xFFFF
    res = []

    n = len(data)
    for i in range(0, n - 4, 2):
        hw1 = data[i] | (data[i + 1] << 8)
        if (hw1 & 0xFB70) != 0xF240:  # movw
            continue
        hw2 = data[i + 2] | (data[i + 3] << 8)
        # decode imm16 of movw/movt (T3): imm4 : i : imm3 : imm8
        def dec(h1, h2):
            return ((h1 & 0x000F) << 12) | ((h2 & 0x7000) >> 4) | (h2 & 0x00FF)
        if dec(hw1, hw2) == lo:
            # look ahead for movt within next 3 halfwords
            for j in range(i + 2, min(i + 8, n - 2), 2):
                t1 = data[j] | (data[j + 1] << 8)
                if (t1 & 0xFB70) != 0xF2C0:
                    continue
                t2 = data[j + 2] | (data[j + 3] << 8)
                if (t2 & 0x8000):
                    continue
                if dec(t1, t2) == hi:
                    res.append(BASE + i)
    return res

CAND = [
    (0x04280000, "0x04280000 clock-block candidate (CLKSEL/PLLCNT/CLKSTOP family)"),
    (0x04280024, "0x04280024 CLKSEL-like"),
    (0x04280054, "0x04280054 PLLCNT-like"),
    (0x04280078, "0x04280078 CLKSTOP-like"),
    (0x04281030, "0x04281030 domain strobe"),
    (0x04281034, "0x04281034"),
    (0x04281038, "0x04281038 gate"),
    (0x04281040, "0x04281040 gate"),
    (0x04281044, "0x04281044 gate"),
    (0x04281048, "0x04281048 gate"),
    (0x04280080, "0x04280080 CLKSTOP3-like"),
    (0x04280088, "0x04280088 CLKSTOP"),
    (0x04281238, "0x04281238 unpark"),
    (0x04281138, "0x04281138 park"),
    (0x04260000, "0x04260000 block"),
    (0x04266000, "0x04266000 block"),
    (0x0426A000, "0x0426A000 PLL lock status candidate"),
    (0x04287000, "0x04287000 power island controller"),
    (0x1D021000, "0x1D021000 SC2000 CGU base"),
    (0x1B110000, "0x1B110000"),
    (0x2B100000, "0x2B100000"),
    (0x2B1F0000, "0x2B1F0000"),
    (0x10A410A4, "0x10A410A4 SC2000 PLLCNT6 magic"),
    (0x000001A4, "0x1A4 RATE164<<2 pattern"),
]

def main():
    data = read_img(IMG)
    print(f"image size {len(data)} (0x{len(data):X}), base 0x{BASE:08X}")
    print("== STRINGS (clock-related) ==")
    for va, s in strings(data):
        print(f"{va:08X}  {s[:120]}")
    print("== WORD LITERALS ==")
    for name, hits in literals(data, CAND).items():
        addrs = " ".join(f"{a:08X}" for a in hits[:16])
        print(f"{name}: {len(hits)} hits: {addrs}")
    print("== MOVW/MOVT PAIRS (block bases) ==")
    for v, name in CAND[:21]:
        addrs = movw_movt(data, v)
        if addrs:
            print(f"{name}: {len(addrs)} movw/movt: " + " ".join(f"{a:08X}" for a in addrs[:12]))

if __name__ == "__main__":
    main()
