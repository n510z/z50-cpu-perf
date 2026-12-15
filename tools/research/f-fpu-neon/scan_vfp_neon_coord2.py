# -*- coding: utf-8 -*-
"""VFP/NEON scan, part 2: sweep each function in its own mode. A function counts as ARM when its first word is an
ARM instruction with condition AL (top byte 0xE0-0xEE); such a word cannot begin Thumb code. Everything else is
swept as Thumb. Lists every VFP/NEON-named decode with its context for a by-hand look.
Usage: python -I -B -X utf8 scan_vfp_neon_coord2.py <INDEX.csv> <z50-eg-stock.bin> <HWBOOT-4.BIN> <out.txt>
"""
import csv, struct, sys
import capstone

EG_BASE, BOOT_BASE, BOOT_SIZE = 0x10020000, 0x10000000, 0x20000
MODE = {'THUMB': capstone.CS_MODE_THUMB, 'ARM': capstone.CS_MODE_ARM}
md = {m: capstone.Cs(capstone.CS_ARCH_ARM, MODE[m]) for m in MODE}


def vfp(m):
    return m[:1] == 'v'


def context(data, base, addr, mode, back=12, fwd=12):
    out = []
    start = addr - back
    for i in md[mode].disasm(data[start - base:start - base + back + fwd], start):
        out.append('%s %08X %-10s %s %s' % ('>' if i.address == addr else ' ', i.address, i.bytes.hex(), i.mnemonic, i.op_str))
    return out


def main():
    index, eg_path, boot_path, out_path = sys.argv[1:5]
    eg = open(eg_path, 'rb').read()
    boot = open(boot_path, 'rb').read()[:BOOT_SIZE]
    rows = [(int(r['addr'], 16), int(r['size']) if r['size'] else 0, r['file']) for r in csv.DictReader(open(index, encoding='utf-8'))]
    out = open(out_path, 'w', encoding='utf-8')
    stat = {'ARM': [0, 0, 0], 'THUMB': [0, 0, 0]}
    for addr, size, f in rows:
        if size <= 0 or not EG_BASE <= addr < EG_BASE + len(eg):
            continue
        code = eg[addr - EG_BASE:addr - EG_BASE + size]
        mode = 'ARM' if len(code) >= 4 and 0xE0 <= code[3] <= 0xEE else 'THUMB'
        n, hits = 0, []
        for insn in md[mode].disasm(code, addr):
            n += 1
            if vfp(insn.mnemonic):
                hits.append(insn)
        stat[mode][0] += 1; stat[mode][1] += n; stat[mode][2] += len(hits)
        for insn in hits:
            out.write('%08X\t%s\t%s %s\t%s\n' % (insn.address, mode, insn.mnemonic, insn.op_str, f))
            out.write('\n'.join('    ' + l for l in context(eg, EG_BASE, insn.address, mode)) + '\n')
    for mode in ('ARM', 'THUMB'):
        out.write('# EG %s functions %d, instructions %d, VFP/NEON-named %d\n' % (mode, *stat[mode]))
    # bootloader: ARM code, 4-aligned linear sweep page by page, listing hits with context
    total, hits = 0, []
    off = 0
    while off < BOOT_SIZE:
        n = 0
        for insn in md['ARM'].disasm(boot[off:off + 0x1000], BOOT_BASE + off):
            n += 1
            if vfp(insn.mnemonic):
                hits.append(insn)
        if n == 0:
            off += 4
            continue
        total += n
        off += 4 * n
    out.write('# bootloader ARM (4-aligned linear sweep): instructions %d, VFP/NEON-named %d\n' % (total, len(hits)))
    for insn in hits:
        out.write('%08X\tARM\t%s %s\tHWBOOT\n' % (insn.address, insn.mnemonic, insn.op_str))
        out.write('\n'.join('    ' + l for l in context(boot, BOOT_BASE, insn.address, 'ARM')) + '\n')
    out.close()
    for l in open(out_path, encoding='utf-8'):
        if l.startswith('#'):
            print(l.rstrip())


main()
