# -*- coding: utf-8 -*-
"""Coordinator's independent VFP/NEON scan of the stock images (linear sweep per function, both modes).
A real VFP/NEON instruction decodes as one in the right mode on an instruction boundary; every hit is then
looked at by hand (context print). Counts only; no code from the images is executed.
Usage: python -I -B -X utf8 scan_vfp_neon_coord.py <INDEX.csv> <z50-eg-stock.bin> <HWBOOT-4.BIN> <out.txt>
"""
import csv, struct, sys
import capstone

EG_BASE, BOOT_BASE, BOOT_SIZE = 0x10020000, 0x10000000, 0x20000


def sweep(md, data, base, out):
    hits, count = [], 0
    for insn in md.disasm(data, base):
        count += 1
        if insn.mnemonic[:1] == 'v' and insn.mnemonic[:2] not in ('vc', 'vl') or insn.mnemonic[:2] in ('vc', 'vl'):
            hits.append((insn.address, len(insn.bytes), insn.mnemonic, insn.op_str))
    return count, hits


def main():
    index, eg_path, boot_path, out_path = sys.argv[1:5]
    eg = open(eg_path, 'rb').read()
    boot = open(boot_path, 'rb').read()
    rows = [(int(r['addr'], 16), int(r['size']) if r['size'] else 0, r['file']) for r in csv.DictReader(open(index, encoding='utf-8'))]
    out = open(out_path, 'w', encoding='utf-8')
    for name, mode in (('THUMB', capstone.CS_MODE_THUMB), ('ARM', capstone.CS_MODE_ARM)):
        md = capstone.Cs(capstone.CS_ARCH_ARM, mode)
        total, hits, funcs = 0, [], 0
        for addr, size, f in rows:
            if size <= 0 or not EG_BASE <= addr < EG_BASE + len(eg):
                continue
            funcs += 1
            n, h = sweep(md, eg[addr - EG_BASE:addr - EG_BASE + size], addr, None)
            total += n
            hits.extend((a, l, m, o, f) for a, l, m, o in h)
        out.write('# EG %s: functions %d, instructions %d, VFP/NEON-named instructions %d\n' % (name, funcs, total, len(hits)))
        for a, l, m, o, f in hits:
            out.write('%08X\t%s\t%s %s\t%s\n' % (a, name, m, o, f))
    md_arm = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    md_thumb = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    for name, md, step in (('ARM (4-aligned)', md_arm, 4), ('THUMB (2-aligned)', md_thumb, 2)):
        total, hits, off = 0, [], 0
        while off < BOOT_SIZE:
            n, h = sweep(md, boot[off:off + 0x1000], BOOT_BASE + off, None)
            if n == 0:
                off += step
                continue
            total += n
            hits.extend(h)
            off += step * n
        out.write('# bootloader %s: instructions %d, VFP/NEON-named instructions %d\n' % (name, total, len(hits)))
        for a, l, m, o in hits:
            out.write('%08X\t%s\t%s %s\tHWBOOT\n' % (a, name, m, o))
    # ACTLR writers: mcr p15, 0, Rt, c1, c0, 1 = EE01 xF41 (both modes)
    for name, data, base, step in (('EG', eg, EG_BASE, 2), ('bootloader', boot[:BOOT_SIZE], BOOT_BASE, 4)):
        n = 0
        for off in range(0, len(data) - 3, step):
            h1, h2 = struct.unpack_from('<HH', data, off)
            if h1 == 0xEE01 and (h2 & 0x0FFF) == 0x0F41:
                n += 1
                out.write('ACTLR writer candidate %s %08X mcr p15,0,r%d,c1,c0,1\n' % (name, base + off, h2 >> 12))
        out.write('# %s: ACTLR writer candidates (raw pattern) %d\n' % (name, n))
    out.close()
    print(open(out_path, encoding='utf-8').read()[:6000])


main()
