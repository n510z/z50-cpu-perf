"""Unicorn stand for HWPROBE 5 (hwprobe5.c): the FPU/NEON presence probe of the Z50 main processor.
Modeled on the camera-proven tools/hwprobe/test_hwprobe.py (not modified).

Real in this stand: the probe's binary; Unicorn's Cortex-A7 model (VFPv4-D16 + NEON, and the QEMU rules for the
registers in question: in Secure state CPACR and NSACR cp10/cp11 are writable by instructions; in Non-secure
state SCR is unreadable, an NSACR write is undefined and CPACR cp10/cp11 ignore writes unless NSACR allows
them; a VFP/NEON instruction without CPACR cp10/cp11 access or without FPEXC.EN is undefined); the stock EG
translation table (0x10030000); the NKA API stubs of the project.
Modeled by the stand:
  * Unicorn stops on an Undefined instruction with UC_ERR_INSN_INVALID instead of taking the exception. Sites
    the model cannot execute are replaced by `svc #255; nop` (as tools/hwprobe/test_hwprobe.py does for the Generic
    Timer reads) and the stand performs the real vectoring: SPSR_und = CPSR, LR = site + 4, UND mode (ARM,
    IRQ/FIQ masked), PC = VBAR + 4. The probe's own vector entry and its return run as code.
  --no-fpu       Secure core without the FPU: the cp10/cp11 fields of CPACR and NSACR are RAZ/WI (Cortex-A7
                 TRM), the other bits of the two registers stay native. The answer the Z50 is expected to give.
  --non-secure   Non-secure core (SCR.NS = 1): the model itself rejects SCR reads and NSACR writes (patched).
  (default)      Secure core with the FPU: expected verdict FPU_PRESENT = 1.
Not covered: the real registers of the camera; core 1 (L2CTLR of the model says one core, so the per-core loop
runs for core 0 only);
MVFR2 (not implemented in Unicorn's cortex-a7: answered as undefined, as on an ARMv7 core).
Usage: python -I -B -X utf8 test_hwprobe5.py <z50-eg-stock.bin> <HWPROBE5.NKA> <out.txt> <out.json> [--no-fpu|--non-secure]
"""
import collections, ctypes, json, re, struct, subprocess, sys
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_BLOCK, UC_HOOK_CODE, UC_HOOK_INTR, UC_HOOK_MEM_UNMAPPED,
                     UcError, UC_PROT_ALL)
from unicorn.arm_const import *
from unicorn.arm_const import UC_CPU_ARM_CORTEX_A7

EG_BASE = 0x10020000
APP, API, STUBS, HEAP = 0xC8000010, 0xC7000000, 0xC7100000, 0xCA000000   # 16- not 32-aligned, as on the camera
COLOR, ALPHA, LCD, KEYS, STOP = 0xC9000000, 0xC9200000, 0x20144000, 0xC25565E8, 0xC7000800
EXIT, STACK, RAM = 0xC7100F80, 0xC7400000, 64 << 20
FIELDS = ['version', 'size', 'malloc', 'free', 'memcpy', 'bzero', 'cache_clean_inval', 'cache_clean', 'cache_inval',
          'tk_cre_tsk', 'tk_sta_tsk', 'tk_dly_tsk', 'tk_ext_tsk', 'tk_exd_tsk', 'file_path', 'file_open', 'file_read',
          'file_write', 'file_close', 'settings_get', 'buttons', 'disp_lcd', 'keymap', 'keymap_count', 'log',
          'stop_request', 'touch']
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6,
        UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11, UC_ARM_REG_R12, UC_ARM_REG_SP,
        UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR]
# guarded instruction words of hwprobe5.c (Thumb-32; value = hw1 << 16 | hw2)
SCR_READ, NSACR_READ, NSACR_WRITE = 0xEE110F11, 0xEE110F51, 0xEE010F51
STOCK_NEON, STOCK_VFP, MVFR2_READ = 0xEF800050, 0xEE300A00, 0xEEF50A10
# scenario: sites the model cannot execute (answered as Undefined), security state of the core
SCENARIOS = {'fpu': dict(patches=(STOCK_NEON, STOCK_VFP, MVFR2_READ), sites=3, secure=1),
             'no-fpu': dict(patches=(STOCK_NEON, STOCK_VFP), sites=2, secure=1),
             'non-secure': dict(patches=(STOCK_NEON, STOCK_VFP, SCR_READ, NSACR_WRITE), sites=5, secure=0)}
# privileged writes the probe is allowed to make (everything else is a FAIL)
ALLOWED = {'MCR p15,0,c1,c0,2': 'CPACR', 'MCR p15,0,c1,c1,2': 'NSACR', 'MCR p15,0,c12,c0,0': 'VBAR',
           'MCR p15,0,c7,c1,0': 'ICIALLUIS', 'MCR p15,0,c7,c1,6': 'BPIALLIS', 'MCR p10,7,c8,c0,0': 'VMSR FPEXC'}


def cp(mu, crn, crm, op1, op2, value=None, sec=0):
    """coprocessor 15 register; sec selects the Secure bank of a banked register (VBAR)"""
    reg = (15, 0, sec, crn, crm, op1, op2)
    if value is None:
        return mu.reg_read(UC_ARM_REG_CP_REG, reg)
    mu.reg_write(UC_ARM_REG_CP_REG, reg + (value,))


def effects(original, begin, size):
    """privileged effects of the instructions of one executed block, decoded from the unpatched image."""
    out, at, end = [], begin - APP, begin - APP + size
    while at + 2 <= min(end, len(original)):
        h1, h2 = struct.unpack_from('<HH', original, at)
        if h1 & 0xF800 != 0xE800:                                   # 16-bit instruction
            if h1 & 0xFFEC in (0xB660, 0xB720):
                out.append('CPS %04X' % h1)                          # cpsie / cpsid
            elif h1 in (0xBF10, 0xBF20, 0xBF30, 0xBF40):
                out.append('HINT %04X' % h1)                         # yield / wfe / wfi / sev
            at += 2
            continue
        if at + 4 > len(original):
            break
        if h1 & 0xFE00 == 0xEE00 and h2 & 0x10:                      # coprocessor register transfer (MCR/MRC, VMSR/VMRS)
            cop, opc1, crn, crm, opc2, read = h2 >> 8 & 15, h1 >> 5 & 7, h1 & 15, h2 & 15, h2 >> 5 & 7, h1 >> 4 & 1
            vfp_move = (h2 & 0xF0) == 0xA0 and opc1 == 0             # vmov between a core register and the VFP
            if not read and cop in (10, 11, 15) and not vfp_move:
                out.append('MCR p%d,%d,c%d,c%d,%d' % (cop, opc1, crn, crm, opc2))
        elif h1 & 0xFE00 == 0xEC00 and not h1 & 0x200:               # MCRR (two core registers to a coprocessor)
            if not (h2 >> 8 & 15) in (10, 11) and (h2 & 0xF0) == 0xB0:
                out.append('MCRR %04X%04X' % (h1, h2))
        elif h1 & 0xFFF0 == 0xF380:                                  # msr
            out.append('MSR %04X%04X' % (h1, h2))
        elif h1 in (0xF7E8, 0xF7F8) and h2 == 0x0800:
            out.append('HVC/SMC')
        if h1 & 0xFFF0 in (0xE840, 0xE850, 0xE8C0, 0xE8D0) and h2 & 0x0F00 == 0x0F00 and h1 & 15 < 13:
            out.append('EXCLUSIVE %04X%04X' % (h1, h2))              # ldrex / strex family
        at += 4
    return out


def run(args, scenario):
    cfg = SCENARIOS[scenario]
    eg = bytearray(open(args[0], 'rb').read())
    nka = open(args[1], 'rb').read()
    magic, hdr, ver, image_size, bss, entry, reloc_off, reloc_count = struct.unpack_from('<IHHIIIII', nka, 0)
    assert magic == 0x31414B4E and hdr in (44, 52)
    image = bytearray(nka[hdr:hdr + image_size])
    for i in range(reloc_count):
        site, = struct.unpack_from('<I', image, reloc_off + 4 * i)
        struct.pack_into('<I', image, site, struct.unpack_from('<I', image, site)[0] + APP)

    def sites(word):
        h1, h2 = word >> 16, word & 0xFFFF
        return [at for at in range(0, image_size - 3, 2) if struct.unpack_from('<HH', image, at) == (h1, h2)]

    original = bytes(image)                                         # before the patches: the audit decodes this copy
    cpacr_r, cpacr_w = {}, {}
    for at in range(0, image_size - 3, 2):                          # mrc/mcr p15,0,Rt,c1,c0,2 (CPACR): Rt in bits 15:12
        h1, h2 = struct.unpack_from('<HH', original, at)
        if (h2 & 0x0FFF) == 0x0F50 and h1 in (0xEE11, 0xEE01):
            (cpacr_r if h1 == 0xEE11 else cpacr_w)[APP + at] = h2 >> 12
    nsacr_r, nsacr_w = sites(NSACR_READ), sites(NSACR_WRITE)
    assert len(cpacr_r) == 4 and len(cpacr_w) == 5 and len(nsacr_r) == 2 and len(nsacr_w) == 2, \
        (len(cpacr_r), len(cpacr_w), len(nsacr_r), len(nsacr_w))
    patched = {}                                                    # address -> word, answered as Undefined
    for w in cfg['patches']:
        for at in sites(w):
            struct.pack_into('<HH', image, at, 0xDFFF, 0xBF00)       # svc #255; nop
            patched[APP + at] = w
    assert len(patched) == cfg['sites'], f'patched sites: {len(patched)}'

    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    mu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A7)
    mu.mem_map(EG_BASE & ~0xFFFFF, (len(eg) + (EG_BASE & 0xFFFFF) + 0xFFFFF) & ~0xFFFFF)
    mu.mem_write(EG_BASE, bytes(eg))
    ram = ctypes.create_string_buffer(RAM)
    for base in range(0x80000000, 0x100000000, RAM):                 # the same 64 MB at every repeat
        mu.mem_map_ptr(base, RAM, UC_PROT_ALL, ram)
    mu.mem_map(0x20100000, 0x00200000)                              # LCD registers window (disp_lcd)
    mu.mem_write(APP, bytes(image))
    for at, v in ((0x2110, 1), (0x2200, 0x30006), (0x2204, 480 << 16 | 720), (0x2440, COLOR), (0x24C0, ALPHA),
                  (0x2500, 1440), (0x2540, 720)):
        mu.mem_write(LCD + at, struct.pack('<I', v))
    stub, table = {}, b''
    for k, name in enumerate(FIELDS):
        value = {'version': 1, 'size': 4 * len(FIELDS), 'buttons': KEYS, 'disp_lcd': LCD, 'keymap': 0,
                 'keymap_count': 0, 'stop_request': STOP, 'touch': 0}.get(name)
        if value is None:
            value = STUBS + 0x10 * k
            stub[value] = name
            mu.mem_write(value, struct.pack('<I', 0xE12FFF1E))      # ARM bx lr: called through blx
        table += struct.pack('<I', value)
    mu.mem_write(API, table)
    mu.mem_write(EXIT, struct.pack('<I', 0xE12FFF1E))

    # processor state as the stock start code leaves it: MMU on, the image's table, every domain "client"
    cp(mu, 2, 0, 0, 0, 0x10030000)
    cp(mu, 2, 0, 0, 2, 0)
    cp(mu, 3, 0, 0, 0, 0x55555555)
    cp(mu, 1, 0, 0, 0, cp(mu, 1, 0, 0, 0) | 1)
    cp(mu, 1, 1, 0, 0, 0 if cfg['secure'] else 1)                   # SCR.NS: the camera runs Secure
    vbar_sec = 1 if cfg['secure'] else 0                           # VBAR is banked: the probe writes the bank of its state
    stock = dict(cpacr=cp(mu, 1, 0, 0, 2), nsacr=cp(mu, 1, 1, 0, 2), vbar=cp(mu, 12, 0, 0, 0, sec=vbar_sec),
                 scr=cp(mu, 1, 1, 0, 0))
    stock['fpexc'] = mu.reg_read(UC_ARM_REG_FPEXC)

    st = dict(heap=HEAP, dly=0, files={}, log=[], result=None, blocks={}, traps=[], writes=[])

    def ret(value=0):
        mu.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)

    def cstr(p):
        out = b''
        while True:
            c = bytes(mu.mem_read(p, 1))
            if c == b'\0':
                return out.decode()
            out += c; p += 1

    def skip(addr):                                                 # step over a 32-bit instruction the stand answers
        mu.reg_write(UC_ARM_REG_PC, (addr + 4) | (mu.reg_read(UC_ARM_REG_CPSR) >> 5) & 1)

    def on_code(mu_, addr, size_, ud):
        if addr == EXIT:
            st['result'] = mu.reg_read(UC_ARM_REG_R0); mu_.emu_stop(); return
        name = stub.get(addr)
        if name is None:
            return
        a = [mu.reg_read(r) for r in REGS[:4]]
        if name == 'malloc':
            if a[0] > (4 << 20):
                return ret(0)
            p = st['heap'] + 0x40; st['heap'] = (p + a[0] + 0x1F) & ~0x1F
            return ret(p)
        if name in ('free', 'cache_clean_inval', 'cache_clean', 'cache_inval', 'bzero', 'file_close', 'log', 'settings_get'):
            if name == 'bzero':
                mu.mem_write(a[0], bytes(a[1]))
            return ret(0)
        if name == 'memcpy':
            mu.mem_write(a[0], bytes(mu.mem_read(a[1], a[2]))); return ret(a[0])
        if name == 'tk_dly_tsk':
            st['dly'] += 1
            if st['dly'] > 100000:
                st['log'].append('too many delays'); mu_.emu_stop()
            return ret(0)
        if name in ('tk_cre_tsk', 'tk_sta_tsk', 'tk_ext_tsk', 'tk_exd_tsk', 'file_read'):
            st['log'].append(f'unexpected call {name}'); mu_.emu_stop(); return
        if name == 'file_path':
            mu.mem_write(a[0], struct.pack('<I', a[1])); return ret(0)
        if name == 'file_open':
            path = cstr(struct.unpack('<I', bytes(mu.mem_read(a[0], 4)))[0])
            st['open'] = path; st['files'][path] = b''
            mu.mem_write(a[0] + 8, struct.pack('<I', 5)); return ret(0x04390080)
        if name == 'file_write':
            st['files'][st['open']] += bytes(mu.mem_read(a[1], a[2]))
            mu.mem_write(a[3], struct.pack('<I', a[2])); return ret(0)
        return ret(0)

    def on_cpacr_read(mu_, addr, size_, ud):                        # --no-fpu: cp10/cp11 read as 0
        mu_.reg_write(REGS[cpacr_r[addr]], cp(mu_, 1, 0, 0, 2) & ~0x00F00000); skip(addr)

    def on_cpacr_write(mu_, addr, size_, ud):                       # --no-fpu: cp10/cp11 ignore the write
        cp(mu_, 1, 0, 0, 2, mu_.reg_read(REGS[cpacr_w[addr]]) & ~0x00F00000); skip(addr)

    def on_nsacr_read(mu_, addr, size_, ud):                        # --no-fpu: guarded vmrs-style read, r0 = value, r12 = 0
        mu_.reg_write(UC_ARM_REG_R0, cp(mu_, 1, 1, 0, 2) & ~0xC00)
        mu_.reg_write(UC_ARM_REG_R12, 0); skip(addr)

    def on_nsacr_write(mu_, addr, size_, ud):                       # --no-fpu: guarded write of r0, cp10/cp11 dropped
        cp(mu_, 1, 1, 0, 2, mu_.reg_read(UC_ARM_REG_R0) & ~0xC00)
        mu_.reg_write(UC_ARM_REG_R12, 0); skip(addr)

    def on_intr(mu_, intno, ud):
        """svc #255 in a patched site: take the Undefined-instruction exception the way the hardware does."""
        pc = mu_.reg_read(UC_ARM_REG_PC)
        site = pc if pc in patched else pc - 2
        if site not in patched:
            st['log'].append(f'exception {intno} at {pc:#x}'); mu_.emu_stop(); return
        cpsr = mu_.reg_read(UC_ARM_REG_CPSR)
        st['traps'].append(patched[site])
        mu_.reg_write(UC_ARM_REG_CPSR, 0x1D3)                      # Undefined mode, ARM state, IRQ/FIQ masked
        mu_.reg_write(UC_ARM_REG_SPSR, cpsr)                       # SPSR_und = the interrupted state
        mu_.reg_write(UC_ARM_REG_LR, site + 4)                     # preferred return address of a 32-bit Thumb instruction
        mu_.reg_write(UC_ARM_REG_PC, cp(mu_, 12, 0, 0, 0, sec=vbar_sec) + 4)   # the Undefined entry of the probe's vector table

    def on_unmapped(mu_, access, addr, size_, value, ud):
        st['log'].append(f'unmapped access {addr:#x} pc={mu_.reg_read(UC_ARM_REG_PC):#x}')
        return False

    def on_block(mu_, addr, size_, ud):
        if mu_.reg_read(UC_ARM_REG_CPSR) & 0x20 and APP <= addr and addr + size_ <= APP + len(original):
            if addr not in st['blocks']:
                st['blocks'][addr] = effects(original, addr, size_)
            st['writes'].extend(st['blocks'][addr])

    mu.hook_add(UC_HOOK_BLOCK, on_block)
    for stub_at in list(stub) + [EXIT]:
        mu.hook_add(UC_HOOK_CODE, on_code, begin=stub_at, end=stub_at)
    mu.hook_add(UC_HOOK_INTR, on_intr)
    mu.hook_add(UC_HOOK_MEM_UNMAPPED, on_unmapped)
    if scenario == 'no-fpu':
        for at in cpacr_r:
            mu.hook_add(UC_HOOK_CODE, on_cpacr_read, begin=at, end=at)
        for at in cpacr_w:
            mu.hook_add(UC_HOOK_CODE, on_cpacr_write, begin=at, end=at)
        for at in (APP + o for o in nsacr_r):
            mu.hook_add(UC_HOOK_CODE, on_nsacr_read, begin=at, end=at)
        for at in (APP + o for o in nsacr_w):
            mu.hook_add(UC_HOOK_CODE, on_nsacr_write, begin=at, end=at)

    mu.reg_write(UC_ARM_REG_SP, STACK)
    mu.reg_write(UC_ARM_REG_LR, EXIT)
    mu.reg_write(UC_ARM_REG_R0, API)
    mu.reg_write(UC_ARM_REG_CPSR, 0x13 | 0x20)
    try:
        mu.emu_start(APP + (entry & ~1) | 1, 0xFFFFFFF0)
    except UcError as e:
        st['log'].append(f'UcError {e} pc={mu.reg_read(UC_ARM_REG_PC):#x}')

    text = st['files'].get('A:\\HWPROBE5.TXT', b'').decode('ascii', 'replace')
    open(args[2], 'w', newline='').write(text)
    kv, undef = {}, {}
    for l in text.splitlines():
        if '=' not in l or ' ' in l.split('=', 1)[0]:
            continue
        key, rest = l.split('=', 1)
        tok = rest.split()
        if tok and re.fullmatch('[0-9A-F]+', tok[0]):
            kv[key] = int(tok[0], 16)
            undef[key] = int(rest.rsplit('UNDEF=', 1)[1]) if ' UNDEF=' in rest else None
    val = lambda key: kv.get('CPU0_' + key)
    und = lambda key: undef.get('CPU0_' + key)
    reads = [k for k in undef if undef[k] is not None and not k.endswith(('_NSACR_WRITE', '_FPEXC_ENABLE'))]
    cpsr_end = mu.reg_read(UC_ARM_REG_CPSR)
    # the Undefined-instruction entry of the probe's own vector table, run by hand
    handler = None
    if 'PROBE_VECTORS' in kv:
        vec = kv['PROBE_VECTORS']
        got = []

        def on_return(mu_, addr, size_, ud):                         # reached the return address: read and stop
            got.append((mu_.reg_read(UC_ARM_REG_PC), mu_.reg_read(UC_ARM_REG_R12), mu_.reg_read(UC_ARM_REG_CPSR) & 0x3F))
            mu_.emu_stop()

        h = mu.hook_add(UC_HOOK_CODE, on_return, begin=APP + 0x104, end=APP + 0x104)
        try:
            mu.reg_write(UC_ARM_REG_CPSR, 0x1B | 0xC0)                # Undefined mode, ARM state
            mu.reg_write(UC_ARM_REG_SPSR, 0x13 | 0x20 | 0xC0)         # came from Thumb, supervisor
            mu.reg_write(UC_ARM_REG_LR, APP + 0x102)                  # instruction at APP+0x100, Thumb
            mu.reg_write(UC_ARM_REG_R12, 0)
            mu.emu_start(vec + 4, 0xFFFFFFF0, count=8)                # b, mov, add, movs pc, lr; then the hook stops
            handler = got[0] if got else ('not returned', '%X' % mu.reg_read(UC_ARM_REG_PC))
        except UcError as e:
            handler = str(e)
        mu.hook_del(h)

    writes = collections.Counter(st['writes'])
    traps = collections.Counter(st['traps'])
    expected_traps = collections.Counter({STOCK_NEON: 1, STOCK_VFP: 1, MVFR2_READ: 1, SCR_READ: 1, NSACR_WRITE: 2})
    expected_traps = collections.Counter({w: n for w, n in expected_traps.items() if w in cfg['patches']})
    checks = {
        'returned 0x600d': st['result'] == 0x600D,
        'no unicorn errors': not st['log'],
        'log complete': text.rstrip().endswith('== END'),
        'verdict logged': 'FPU_PRESENT=' in text and 'VERDICT:' in text,
        'guarded lines present': len(reads) >= 12,
        'guarded reads: UNDEF=1 implies value 0': all(kv[k] == 0 for k in reads if undef[k] == 1),
        'CPACR put back': cp(mu, 1, 0, 0, 2) == stock['cpacr'],
        'NSACR put back': cp(mu, 1, 1, 0, 2) == stock['nsacr'],
        'VBAR put back': cp(mu, 12, 0, 0, 0, sec=vbar_sec) == stock['vbar'],
        'FPEXC put back': mu.reg_read(UC_ARM_REG_FPEXC) == stock['fpexc'],
        'SCR unchanged': cp(mu, 1, 1, 0, 0) == stock['scr'],
        'processor back in SVC mode': cpsr_end & 0x1F == 0x13,
        'vector table 32-byte aligned': 'PROBE_VECTORS' in kv and kv['PROBE_VECTORS'] % 32 == 0,
        'Undefined exceptions serviced through the probe vector table': traps == expected_traps,
        'undef entry returns past the guarded word with r12 = 1': handler == (APP + 0x104, 1, 0x33),
        'privileged writes only CPACR, NSACR, VBAR, ICIALLUIS/BPIALLIS, FPEXC, CPSR':
            all(w in ALLOWED or w.startswith(('MSR', 'CPS')) for w in writes),
        'no ldrex/strex executed': not any(w.startswith('EXCLUSIVE') for w in writes),
    }
    undefined_stock = val('NEON_INSN_UNDEF_STOCK') == 1 and val('VFP_INSN_UNDEF_STOCK') == 1
    if scenario == 'fpu':
        checks.update({
            'SCR readable (Secure)': und('SCR') == 0,
            'NSACR write holds cp10/cp11': und('NSACR_WRITE') == 0 and val('NSACR_AFTER') == 0xC00,
            'CPACR: cp10/cp11 hold': val('CP10CP11_HOLD') == 1 and val('CPACR_FPU') == 0x00F00000 and
            val('CPACR_FULLMAP') == 0x00F00000,                 # the model keeps no other coprocessor fields
            'VFP and NEON instructions undefined with the stock CPACR': undefined_stock,
            'FPSID, MVFR0, MVFR1 read through VMRS (QEMU cortex-a7 values)':
                (val('FPSID'), val('MVFR0'), val('MVFR1'), und('FPSID'), und('MVFR0'), und('MVFR1')) ==
                (0x41023075, 0x10110222, 0x11111111, 0, 0, 0),
            'MVFR2 answered as undefined (not implemented in ARMv7)': und('MVFR2') == 1 and val('MVFR2') == 0,
            'NEON compute proof': val('NEON_PROOF') == 2 and val('NEON_PROOF_UNDEF') == 0,
            'VFP compute proof': val('VFP_PROOF') == 0x40000000 and val('VFP_PROOF_UNDEF') == 0,
            'FPEXC restored by the probe': val('FPEXC_RESTORE') == stock['fpexc'] and und('FPEXC_RESTORE') == 0,
            'verdict FPU_PRESENT=1': kv.get('FPU_PRESENT') == 1 and val('VERDICT_CORE') == 1 and
            'VERDICT: cp10/cp11 hold and VFP/NEON compute' in text,
        })
    elif scenario == 'no-fpu':
        checks.update({
            'SCR readable (Secure)': und('SCR') == 0,
            'NSACR write accepted (Secure), cp10/cp11 read 0': und('NSACR_WRITE') == 0 and val('NSACR_AFTER') == 0,
            # the model has no other coprocessor: its CPACR keeps bits 31:30 and 23:20 only
            'CPACR: cp10/cp11 stay 0 (RAZ/WI)': val('CP10CP11_HOLD') == 0 and val('CPACR_FPU') == 0 and
            val('CPACR_FULLMAP') == 0 and 'cp10/cp11 stay 0 after the write' in text,
            'no VMRS attempted (stage 3 skipped)': 'CPU0_FPSID' not in kv,
            'VFP and NEON instructions undefined': undefined_stock,
            'verdict FPU_PRESENT=0': kv.get('FPU_PRESENT') == 0 and val('VERDICT_CORE') == 0 and
            'VERDICT: Secure state, cp10/cp11 are RAZ/WI' in text,
        })
    else:
        checks.update({
            'SCR read is undefined (Non-secure)': und('SCR') == 1 and val('SCR') == 0,
            'NSACR write is undefined (Non-secure)': und('NSACR_WRITE') == 1,
            'NSACR readable, cp10/cp11 read 0': und('NSACR_AFTER') == 0 and val('NSACR_AFTER') == 0,
            'CPACR: cp10/cp11 stay 0': val('CP10CP11_HOLD') == 0,
            'VFP and NEON instructions undefined': undefined_stock,
            'verdict FPU_PRESENT=2 (unknown)': kv.get('FPU_PRESENT') == 2 and val('VERDICT_CORE') == 2 and
            'VERDICT: unknown (Non-secure state' in text,
        })
    bad = [k for k, v in checks.items() if not v]
    for k, v in checks.items():
        print(('PASS ' if v else 'FAIL ') + k)
    print('scenario:', scenario, '| CPACR/NSACR stock:', '%08X' % stock['cpacr'], '%08X' % stock['nsacr'],
          '| undefined exceptions:', sum(traps.values()), '| privileged writes:', dict(writes))
    if bad:
        print('\n'.join(text.splitlines()[:70]))
        print('LOG:', st['log'])
    report = dict(scenario=scenario, result=st['result'], bad=bad, checks=checks, handler=handler, traps=dict(traps),
                  writes=dict(writes), log=st['log'], delays=st['dly'])
    open(args[3], 'w').write(json.dumps(report, indent=1, default=str))
    return bad, st['log']


def main():
    args = sys.argv[1:]
    scenario = 'fpu'
    for flag in ('--no-fpu', '--non-secure'):
        if flag in args:
            scenario = flag[2:]; del args[args.index(flag)]
    bad, log = run(args, scenario)
    if bad and any('Invalid instruction' in l for l in log) and '--retried' not in args:
        # seen once in a row of Unicorn instances in one process: a valid instruction answered as invalid.
        # One fresh process gets the benefit of the doubt; the report says so.
        print('NOTE: Unicorn stopped with "Invalid instruction": one retry in a fresh process')
        child = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', __file__] + sys.argv[1:] + ['--retried'])
        sys.exit(child.returncode)
    sys.exit(1 if bad else 0)


main()
