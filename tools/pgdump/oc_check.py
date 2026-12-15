# Spot-check of the static claims about the clock/overclocking candidate windows (read-only; local script, data via argv).
# usage: python -I -B -X utf8 oc_check.py <HWBOOT bin> <EG bin>
import sys, struct
import capstone

def load(p):
    with open(p, 'rb') as f:
        return f.read()

def arm(img, base, start, n):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    for i in md.disasm(img[start - base:start - base + n * 4], start):
        print('  %08x  %-8s %s' % (i.address, i.mnemonic, i.op_str))

def thumb(img, base, start, n):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    for i in md.disasm(img[start - base:start - base + n * 2], start):
        print('  %08x  %-8s %s' % (i.address, i.mnemonic, i.op_str))

def word(img, base, a):
    return struct.unpack_from('<I', img, a - base)[0]

bl, eg = sys.argv[1], sys.argv[2]
b = load(bl)
print('== DSC BootLoader dump: size 0x%x ==' % len(b))
base = 0x10000000
print('-- 0x10012760 (ARM) --'); arm(b, base, 0x10012760, 14)
for a in (0x10012810, 0x10012814):
    print('  literal %08x = %08x' % (a, word(b, base, a)))
print('-- 0x10012ac0 (ARM, DDR gating) --'); arm(b, base, 0x10012ac0, 12)
for a in (0x10012b28,):
    print('  literal %08x = %08x' % (a, word(b, base, a)))

e = load(eg)
eb = 0x10020000
print('== EG: size 0x%x ==' % len(e))
print('-- 0x1002bd9c (ARM) --'); arm(e, eb, 0x1002bd9c, 8)
for a in (0x1002bfe4, 0x1002bfe8):
    print('  literal %08x = %08x' % (a, word(e, eb, a)))
print('-- 0x1002d700 (ARM, DDR gating) --'); arm(e, eb, 0x1002d700, 12)
print('  literal 1002d768 = %08x' % word(e, eb, 0x1002d768))
print('-- 0x11e0f57c (Thumb, runtime bit 3) --'); thumb(e, eb, 0x11e0f57c, 22)
print('  literal 11e0f5ac = %08x' % word(e, eb, 0x11e0f5ac))
print('-- 0x100208b4 (Thumb, mode word reader) --'); thumb(e, eb, 0x100208b4, 10)
