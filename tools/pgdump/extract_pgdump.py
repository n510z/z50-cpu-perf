# Extract the kernel's own page dump (z50_stages.pgdump=1) from a camera transcript.
# usage: python -I -B -X utf8 extract_pgdump.py <camera transcript> <out txt>
import sys, re

src, dst = sys.argv[1], sys.argv[2]
pat = re.compile(r'\[\s*(\d+\.\d+)\] z50: pg: (next 0x[0-9a-f]+|[0-9a-f]{8}:.*)$')
rows = []
with open(src, encoding='utf-8', errors='replace') as f:
    for n, line in enumerate(f, 1):
        m = pat.search(line.rstrip('\r\n'))
        if m:
            rows.append((n, m.group(1), m.group(2)))

pages = {}
for n, t, body in rows:
    if body.startswith('next '):
        continue
    addr, vals = body.split(':', 1)
    pages.setdefault(int(addr, 16) & ~0xFFF, []).append((n, t, addr, vals.split()))

with open(dst, 'w', encoding='utf-8', newline='\n') as o:
    o.write('Kernel page dump of z50_stages.pgdump=1, taken from the camera transcript\n')
    o.write('source: %s\n' % src)
    o.write('format: transcript-line  kernel-time  address: 8 words (hex, as printed; zero rows are not printed)\n\n')
    for base in sorted(pages):
        o.write('== page %08X (%d non-zero rows) ==\n' % (base, len(pages[base])))
        for n, t, addr, vals in pages[base]:
            flag = '  <- %d values (console glitch?)' % len(vals) if len(vals) != 8 else ''
            o.write('%6d  %10s  %s: %s%s\n' % (n, t, addr, ' '.join(vals), flag))
        o.write('\n')
    o.write('lines: %d\n' % len(rows))

print('rows', len(rows))
for base in sorted(pages):
    if base in (0x04264000, 0x04280000, 0x04266000, 0x04268000, 0x0426a000, 0x0426c000):
        print('page %08X' % base)
        for n, t, addr, vals in pages[base][:16]:
            print('  ', addr, ' '.join(vals), ('<- %d values' % len(vals)) if len(vals) != 8 else '')
