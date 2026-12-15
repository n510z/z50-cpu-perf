# -*- coding: utf-8 -*-
"""Raw CP15-coprocessor access scan of the stock images in both byte orders (Thumb-32: high halfword first;
ARM: low halfword first). A raw pattern can be a coincidence in data, so every hit is listed for a by-hand look.
Usage: python -I -B -X utf8 scan_cp15_raw.py <z50-eg-stock.bin> <HWBOOT-4.BIN> <out.txt>
"""
import collections, struct, sys

WATCH = {(1, 0, 0, 2): 'CPACR', (1, 1, 0, 2): 'NSACR', (1, 0, 0, 1): 'ACTLR', (1, 1, 0, 0): 'SCR', (12, 0, 0, 0): 'VBAR',
         (0, 0, 0, 5): 'MPIDR', (1, 0, 0, 0): 'SCTLR'}


def decode(w):
    """MCR/MRC p15: returns (name-or-None, L, Rt, opc1, crn, crm, opc2) or None"""
    if w >> 28 != 0xE or w >> 24 & 0xF != 0xE or not w & 0x10 or w >> 8 & 0xF != 15 or w & 0xC:
        return None
    opc1, crn, crm, opc2, l, rt = w >> 21 & 7, w >> 16 & 15, w & 15, w >> 5 & 7, w >> 20 & 1, w >> 12 & 15
    return WATCH.get((crn, crm, opc1, opc2)), l, rt, opc1, crn, crm, opc2


def vfp_sys(w):
    """VMRS/VMSR Rt, <VFP system register> (coprocessor 10, CRm = 0, opc1 = 7)"""
    if w >> 28 != 0xE or w >> 24 & 0xF != 0xE or not w & 0x10 or w >> 8 & 0xF != 10 or w & 15 or w >> 21 & 7 != 7:
        return None
    names = {0: 'FPSID', 1: 'FPSCR(opc2=%d)' % (w >> 5 & 7), 5: 'MVFR2', 6: 'MVFR1', 7: 'MVFR0', 8: 'FPEXC', 9: 'FPINST', 10: 'FPINST2'}
    return names.get(w >> 16 & 15, 'VFPsys?%d' % (w >> 16 & 15)), w >> 20 & 1, w >> 12 & 15


def main():
    eg = open(sys.argv[1], 'rb').read()
    boot = open(sys.argv[2], 'rb').read()[:0x20000]
    out = open(sys.argv[3], 'w', encoding='utf-8')
    for label, data, base in (('EG', eg, 0x10020000), ('bootloader', boot, 0x10000000)):
        hits, vhits = [], []
        for o in range(0, len(data) - 3, 2):
            w = struct.unpack_from('<I', data, o)[0]
            for order, word in (('ARM', w), ('THUMB', w & 0xFFFF << 16 | w >> 16)):
                d = decode(word)
                if d and d[0]:
                    hits.append((base + o, order, d))
                v = vfp_sys(word)
                if v:
                    vhits.append((base + o, order, v))
        # keep only the plausible order per region: ARM order must be 4-aligned; count both anyway
        summary = collections.Counter('%s %s' % (d[0], 'MCR' if not d[1] else 'MRC') for a, order, d in hits)
        out.write('# %s: CP15 watch-register instructions (both orders, any alignment)\n' % label)
        for k, n in sorted(summary.items()):
            out.write('#   %s: %d\n' % (k, n))
        for a, order, d in hits:
            if d[0] in ('CPACR', 'NSACR', 'ACTLR', 'SCR'):
                out.write('%08X\t%s\t%s p15, %d, r%d, c%d, c%d, %d\t%s\n' % (a, order, 'MRC' if d[1] else 'MCR', d[3], d[2], d[4], d[5], d[6], d[0]))
        out.write('# %s: VFP system register transfers (VMRS/VMSR, both orders): %d\n' % (label, len(vhits)))
        for a, order, v in vhits[:40]:
            out.write('%08X\t%s\t%s r%d, %s\n' % (a, order, 'VMRS' if v[1] else 'VMSR', v[2], v[0]))
    out.close()
    print(open(sys.argv[3], encoding='utf-8').read())


main()
