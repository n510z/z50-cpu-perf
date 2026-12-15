/* SPDX-License-Identifier: GPL-3.0-or-later
 * HWPROBE 5: FPU/NEON presence probe of the Nikon Z50 main processor (NKA application).
 * Draft by agent F (2026-12-04), finished by the coordinator. Based on apps/hwprobe/hwprobe.c (not modified).
 *
 * What the camera logs already show: in Secure PL1 the cp10/cp11 fields of CPACR and NSACR ignore writes and read
 * as 0 (HWPROBE-3/4; Linux run28 KERNLOG lines 52/58, both cores). The Cortex-A7 MPCore TRM says these fields are
 * RAZ/WI exactly "if FPU and Advanced SIMD are not implemented", and that they are read/write in Secure PL1.
 * This probe records all of that in one log of one application and prints a verdict:
 *   FPU_PRESENT=1  cp10/cp11 hold in CPACR, VMRS reads FPSID/MVFR, VFP and NEON computations work
 *   FPU_PRESENT=0  Secure state (SCR readable), cp10/cp11 RAZ/WI in CPACR and in NSACR: FPU and NEON not implemented
 *   FPU_PRESENT=2  unknown: SCR read or NSACR write traps (Non-secure state: an FPU could exist but be locked),
 *                  or a combination the TRM does not describe
 * Stages: 1 ID registers (direct and guarded CP15 reads); 2 per core: SCR, NSACR write, CPACR map, a VFP and a NEON
 * instruction with the stock CPACR; 3 per core, only if cp10/cp11 hold: VMRS, FPEXC.EN, compute proofs.
 *
 * Writes: our heap buffer (the vector table) and the log; CPACR, NSACR, VBAR and (stage 3) FPEXC are written and put
 * back; the CPSR I/F masks are put back. No device register is touched. No ldrex/strex anywhere.
 */
#include <stdint.h>
#include "z50_text.h"

#define LOG_SIZE 0x10000u

static const app_api_t *volatile services;
static char log_text[LOG_SIZE];
static uint32_t log_used;
static uint32_t ink, paper, mark;
static uint32_t screen_row;

/* ---------- text (same as hwprobe.c) ---------- */
static char *put_s(char *o, const char *s) { while (*s) { *o++ = *s++; } *o = 0; return o; }
static char *put_x(char *o, uint32_t v, uint32_t digits)
{
    static const char HEX[] = "0123456789ABCDEF";
    for (uint32_t i = 0; i < digits; i++) { *o++ = HEX[(v >> ((digits - 1u - i) * 4u)) & 15u]; }
    *o = 0;
    return o;
}
static char *put_d(char *o, uint32_t v)
{
    char t[12];
    uint32_t n = 0;
    do { t[n++] = (char)('0' + v % 10u); v /= 10u; } while (v);
    while (n) { *o++ = t[--n]; }
    *o = 0;
    return o;
}
static void log_line(const char *s)
{
    while (*s && log_used < LOG_SIZE - 3u) { log_text[log_used++] = *s++; }
    log_text[log_used++] = '\r'; log_text[log_used++] = '\n';
}
static void log_x(const char *key, uint32_t value)
{
    char b[80], *o = put_s(b, key);
    o = put_s(o, "="); put_x(o, value, 8);
    log_line(b);
}
static void log_save(void) { z50_save(services, "A:\\HWPROBE5.TXT", log_text, log_used); }
static void log_d(const char *key, uint32_t value)
{
    char b[80], *o = put_s(b, key);
    o = put_s(o, "="); put_d(o, value);
    log_line(b);
}
static uint32_t this_core;
static void log_cpu(const char *key, uint32_t value, uint32_t with_undef, uint32_t undef)
{
    char b[80], *o = put_s(b, "CPU");
    o = put_d(o, this_core); o = put_s(o, "_"); o = put_s(o, key); o = put_s(o, "="); o = put_x(o, value, 8);
    if (with_undef) { o = put_s(o, " UNDEF="); put_d(o, undef); }
    log_line(b);
}

static void show(const char *text, uint32_t colour)
{
    z50_osd_t s;
    if (!z50_osd(services, &s)) { return; }
    if (screen_row >= TEXT_ROWS - 1u) { screen_row = 1; }
    text_line(&s, 0, screen_row++, text, TEXT_COLUMNS, colour, paper);
    z50_osd_flush(services, &s);
}
static void stage(uint32_t n, const char *name)
{
    char b[80], *o = put_s(b, "== "); o = put_d(o, n); o = put_s(o, " "); put_s(o, name);
    log_line(b);
    log_save();
    show(b + 3, ink);
}

/* ---------- system registers ---------- */
#define CP15(op1, crn, crm, op2) __extension__ ({ uint32_t v_; \
    __asm__ volatile("mrc p15, " #op1 ", %0, " #crn ", " #crm ", " #op2 : "=r"(v_)); v_; })
#define CP15_SET(op1, crn, crm, op2, value) \
    __asm__ volatile("mcr p15, " #op1 ", %0, " #crn ", " #crm ", " #op2 "\n isb" : : "r"((uint32_t)(value)))
static uint32_t cpsr(void) { uint32_t v; __asm__ volatile("mrs %0, cpsr" : "=r"(v)); return v; }
static uint32_t irq_off(void) { uint32_t v; __asm__ volatile("mrs %0, cpsr\n cpsid if" : "=r"(v)); return v; }
static void irq_back(uint32_t v) { __asm__ volatile("msr cpsr_c, %0" : : "r"(v)); }
static uint32_t core(void) { return CP15(0, c0, c0, 5) & 0xffu; }

/* Guarded instruction words. The word is executed with the probe vector table in VBAR; the undefined-instruction
 * entry sets r12 = 1 and returns past the 4-byte word (the mechanism of hwprobe.c stage 14, proved on the camera).
 * The 2-byte NOP after the guarded word keeps the return correct under both undefined-exception LR conventions:
 * insn+2 lands on the NOP, insn+4 skips it, the next instruction is insn+6 either way.
 * A trapping read leaves r0 = 0; the results are memory outputs so the compiler never keeps anything in r0/r12. */
#define GUARD_READ(code, val, trap) __extension__ ({ \
    __asm__ volatile("mov r0, #0\n" \
                     "mov r12, #0\n" \
                     ".inst.w " #code "\n" \
                     "nop\n" \
                     "str r0, %0\n" \
                     "str r12, %1" \
                     : "=m"(val), "=m"(trap) :: "r0", "r12", "memory"); })
#define GUARD_EXEC(code, trap) __extension__ ({ \
    __asm__ volatile("mov r12, #0\n" \
                     ".inst.w " #code "\n" \
                     "nop\n" \
                     "str r12, %0" \
                     : "=m"(trap) :: "r0", "r12", "memory"); })
#define GUARD_WRITE(code, value, trap) __extension__ ({ register uint32_t r0_ __asm__("r0") = (uint32_t)(value); \
    __asm__ volatile("mov r12, #0\n" \
                     ".inst.w " #code "\n" \
                     "nop\n" \
                     "str r12, %0" \
                     : "=m"(trap), "+r"(r0_) :: "r12", "memory"); })

/* Thumb-32 words, each one verified with the project assembler (arm-none-eabi 15.2.1, -mthumb):
 * MRC p15,0,r0,c1,c1,0 = SCR 0xEE110F11; c1,c1,2 = NSACR read 0xEE110F51, write 0xEE010F51;
 * VMOV.I32 q0,#0 0xEF800050 (Advanced SIMD); VADD.F32 s0,s0,s0 0xEE300A00 (VFP);
 * VMRS r0: FPSID 0xEEF00A10, MVFR1 0xEEF60A10, MVFR0 0xEEF70A10, MVFR2 0xEEF50A10, FPEXC 0xEEF80A10
 * (special register = bits 19:16, as in QEMU vfp.decode / ARM_VFP_*; MVFR2 exists from ARMv8 only, so the read is
 * expected to be undefined on this ARMv7 core); VMSR FPEXC,r0 0xEEE80A10;
 * stage 1: MRC p15,0,r0,c0,c2,5 = 0xEE100FB2 (ID_ISAR5), c0,c2,6 = 0xEE100FD2 (ID_MMFR4),
 * c0,c2,7 = 0xEE100FF2 (ID_ISAR6), c0,c3,0/1/2 = 0xEE100F13/0xEE100F33/0xEE100F53 (ARMv8 slots, reserved on
 * ARMv7: expected to trap), c0,c3,3 = 0xEE100F73 (ID_PFR2), c0,c3,5 = 0xEE100FB3 (ID_DFR1),
 * c0,c3,6 = 0xEE100FD3 (ID_MMFR5); AIDR p15,1,c0,c0,7 = 0xEE300FF0. */

static uint32_t privileged, cluster_cores, cores_reached;
static uint32_t verdict_min = 3u, verdict_max = 0u;

/* ---------- the probe's own vector table (hwprobe.c, stage 14, camera-proven) ---------- */
extern const uint32_t hw_vectors[];
#define VECTOR_WORDS 11u
static void *vector_block;
static uint32_t aligned_vectors(void)
{
    uint32_t source = (uint32_t)hw_vectors & ~1u;
    if (!(source & 31u)) { return source; }
    if (!vector_block) { vector_block = services->malloc(VECTOR_WORDS * 4u + 32u, 0); }
    if (!vector_block) { return 0; }
    uint32_t *t = (uint32_t *)(((uint32_t)vector_block + 31u) & ~31u);
    for (uint32_t i = 0; i < VECTOR_WORDS; i++) { t[i] = ((const uint32_t *)source)[i]; }
    services->cache_clean(t, VECTOR_WORDS * 4u);
    __asm__ volatile("dsb\n"
                     "mcr p15, 0, %0, c7, c1, 0\n"           /* ICIALLUIS */
                     "mcr p15, 0, %0, c7, c1, 6\n"           /* BPIALLIS */
                     "dsb\n"
                     "isb\n" : : "r"(0) : "memory");
    return (uint32_t)t;
}
__asm__(".text\n"
        ".balign 32\n"
        ".arm\n"
        ".global hw_vectors\n"
        ".type hw_vectors, %object\n"
        "hw_vectors:\n"
        "b .\n"
        "b 1f\n"                                              /* undefined instruction */
        "b .\n"
        "b .\n"
        "b .\n"
        "b .\n"
        "b .\n"
        "b .\n"
        "1:\n"
        "mov r12, #1\n"
        "add lr, lr, #2\n"                                    /* Thumb: the 2-byte NOP after the word absorbs the other convention */
        "movs pc, lr\n"
        ".thumb\n"
        ".syntax unified\n");

/* run f() with the probe vector table in VBAR (per core, interrupts masked by the caller) */
static uint32_t vbar_saved;
static int with_probe_vectors(void (*f)(void));
static void stage_ids_guarded_list(void);
static int with_probe_vectors(void (*f)(void))
{
    uint32_t table = aligned_vectors();
    if (!table || (table & 31u)) { log_line("no aligned vector table: skipped"); return 0; }
    vbar_saved = CP15(0, c12, c0, 0);
    log_x("PROBE_VECTORS", table);
    CP15_SET(0, c12, c0, 0, table);
    __asm__ volatile("isb");
    f();
    CP15_SET(0, c12, c0, 0, vbar_saved);
    __asm__ volatile("isb");
    return 1;
}

/* ---------- stage 1: ID registers ---------- */
/* one guarded read + one log line; the instruction word must be a literal (it is stringified) */
#define LOG_GUARD(code_literal, name) do { \
    uint32_t v_ = 0, t_ = 0; \
    GUARD_READ(code_literal, v_, t_); \
    log_cpu(name, v_, 1u, t_); \
} while (0)
static void stage_ids(void)
{
    uint32_t c = cpsr();
    log_x("CPSR", c);
    privileged = (c & 0x1fu) != 0x10u;
    if (!privileged) { log_line("USER MODE: no register access, stop"); return; }
    log_x("MIDR", CP15(0, c0, c0, 0));
    log_x("CTR", CP15(0, c0, c0, 1));
    log_x("MPIDR", CP15(0, c0, c0, 5));
    log_x("REVIDR", CP15(0, c0, c0, 6));
    log_x("ID_PFR1", CP15(0, c0, c1, 1));
    log_x("ID_ISAR4", CP15(0, c0, c2, 4));
    log_x("CPACR_STOCK", CP15(0, c1, c0, 2));
    log_save();
    uint32_t l2 = CP15(1, c9, c0, 2);
    cluster_cores = ((l2 >> 24) & 3u) + 1u;
    log_x("L2CTLR", l2);
    log_d("CORES_IN_CLUSTER", cluster_cores);
    with_probe_vectors(stage_ids_guarded_list);
}
static void stage_ids_guarded_list(void)
{
    LOG_GUARD(0xEE100FB2, "ID_ISAR5");                        /* p15,0,c0,c2,5 */
    LOG_GUARD(0xEE100FD2, "ID_MMFR4");                        /* p15,0,c0,c2,6 */
    LOG_GUARD(0xEE100FF2, "ID_ISAR6_SLOT");                   /* p15,0,c0,c2,7 (ARMv8; may trap) */
    LOG_GUARD(0xEE100F13, "SLOT_C0_C3_0");                    /* ARMv8 AArch32: reserved, RAZ (QEMU helper.c) */
    LOG_GUARD(0xEE100F33, "SLOT_C0_C3_1");
    LOG_GUARD(0xEE100F53, "SLOT_C0_C3_2");
    LOG_GUARD(0xEE100F73, "ID_PFR2");                         /* p15,0,c0,c3,3 */
    LOG_GUARD(0xEE100FB3, "ID_DFR1");                         /* p15,0,c0,c3,5 */
    LOG_GUARD(0xEE100FD3, "ID_MMFR5");                        /* p15,0,c0,c3,6 */
    LOG_GUARD(0xEE300FF0, "AIDR");                            /* p15,1,c0,c0,7 */
}

/* ---------- compute proofs (stage 3, only with the FPU switched on) ---------- */
/* d0 = 1; d0 = d0 + d0; r0 = d0[0] -> 2. Any trapping word is serviced by the undefined entry: r12 = 1. */
static uint32_t neon_compute(uint32_t *trap)
{
    register uint32_t r0_ __asm__("r0");
    __asm__ volatile("mov r12, #0\n"
                     ".inst.w 0xEF800011\n"                   /* vmov.i32 d0, #1 */
                     ".inst.w 0xEF200800\n"                   /* vadd.i32 d0, d0, d0 */
                     ".inst.w 0xEE100B10\n"                   /* vmov.32 r0, d0[0] */
                     "nop\n"
                     "str r12, %1\n"
                     : "=r"(r0_), "=m"(*trap) :: "r12", "memory");
    return r0_;
}
/* s0 = 1.0f; s1 = s0 + s0; r0 = s1 -> 0x40000000 (2.0f). */
static uint32_t vfp_compute(uint32_t *trap)
{
    register uint32_t r0_ __asm__("r0");
    __asm__ volatile("mov r12, #0\n"
                     ".inst.w 0xEEB70A00\n"                   /* vmov.f32 s0, #1.0 */
                     ".inst.w 0xEE700A00\n"                   /* vadd.f32 s1, s0, s0 */
                     ".inst.w 0xEE100A90\n"                   /* vmov r0, s1 */
                     "nop\n"
                     "str r12, %1\n"
                     : "=r"(r0_), "=m"(*trap) :: "r12", "memory");
    return r0_;
}

/* ---------- stages 2 and 3, one core ---------- */
static void core_body(void)
{
    uint32_t v, t, outcome;
    /* security state: SCR is a Restricted access register, readable from Secure PL1 only */
    GUARD_READ(0xEE110F11, v, t);                             /* mrc p15, 0, r0, c1, c1, 0 */
    log_cpu("SCR", v, 1u, t);
    uint32_t secure = !t;
    /* NSACR: read/write in Secure PL1, read-only (writes UNDEFINED) in Non-secure; cp10/cp11 RAZ/WI without the FPU */
    GUARD_READ(0xEE110F51, v, t);                             /* mrc p15, 0, r0, c1, c1, 2 */
    log_cpu("NSACR_STOCK", v, 1u, t);
    uint32_t nsacr = t ? 0u : v;
    GUARD_WRITE(0xEE010F51, nsacr | 0xc00u, t);               /* mcr p15, 0, r0, c1, c1, 2 */
    log_cpu("NSACR_WRITE", t ? 0u : 0xc00u, 1u, t);           /* UNDEF=1 means: Non-secure state */
    uint32_t nsacr_write_undef = t;
    GUARD_READ(0xEE110F51, v, t);                             /* mrc p15, 0, r0, c1, c1, 2 */
    log_cpu("NSACR_AFTER", v, 1u, t);
    uint32_t nsacr_ok = !nsacr_write_undef && !t && (v & 0xc00u) == 0xc00u;
    GUARD_WRITE(0xEE010F51, nsacr, t);                        /* put back; ignored in Non-secure */
    /* CPACR: the canonical coprocessor-presence test, then the FPU-only write, then the stock word */
    uint32_t stock = CP15(0, c1, c0, 2);
    CP15_SET(0, c1, c0, 2, 0x0fffffffu);
    uint32_t full = CP15(0, c1, c0, 2);
    CP15_SET(0, c1, c0, 2, stock | 0x00f00000u);
    uint32_t now = CP15(0, c1, c0, 2);
    CP15_SET(0, c1, c0, 2, stock);
    log_cpu("CPACR_STOCK", stock, 0u, 0u);
    log_cpu("CPACR_FULLMAP", full, 0u, 0u);
    log_cpu("CPACR_FPU", now, 0u, 0u);
    uint32_t cpacr_ok = (now & 0x00f00000u) == 0x00f00000u;
    log_cpu("CP10CP11_HOLD", cpacr_ok, 0u, 0u);
    log_line(cpacr_ok ? "CP10CP11: cp10/cp11 hold (coprocessors implemented)"
                      : "CP10CP11: cp10/cp11 stay 0 after the write (RAZ/WI)");
    /* a VFP and an Advanced SIMD instruction with the stock CPACR: undefined unless access is enabled */
    GUARD_EXEC(0xEF800050, t);                                /* vmov.i32 q0, #0 */
    log_cpu("NEON_INSN_UNDEF_STOCK", t, 0u, 0u);
    GUARD_EXEC(0xEE300A00, t);                                /* vadd.f32 s0, s0, s0 */
    log_cpu("VFP_INSN_UNDEF_STOCK", t, 0u, 0u);
    uint32_t computed = 0u;
    if (cpacr_ok) {
        /* stage 3: the registers exist; read them, switch the FPU on (FPEXC.EN), compute, switch it off again.
         * Every VFP instruction (VMRS and VMSR included) needs cp10/cp11 access, so CPACR stays switched on
         * until the end of the stage and is put back last */
        CP15_SET(0, c1, c0, 2, stock | 0x00f00000u);
        uint32_t fpsid, t1, mvfr0, t3, mvfr1, t4, mvfr2, t5, fpexc, t2;
        GUARD_READ(0xEEF00A10, fpsid, t1);                    /* vmrs r0, fpsid */
        GUARD_READ(0xEEF70A10, mvfr0, t3);                    /* vmrs r0, mvfr0 */
        GUARD_READ(0xEEF60A10, mvfr1, t4);                    /* vmrs r0, mvfr1 */
        GUARD_READ(0xEEF50A10, mvfr2, t5);                    /* vmrs r0, mvfr2 */
        GUARD_READ(0xEEF80A10, fpexc, t2);                    /* vmrs r0, fpexc */
        log_cpu("FPSID", fpsid, 1u, t1);
        log_cpu("MVFR0", mvfr0, 1u, t3);
        log_cpu("MVFR1", mvfr1, 1u, t4);
        log_cpu("MVFR2", mvfr2, 1u, t5);
        log_cpu("FPEXC_STOCK", fpexc, 1u, t2);
        GUARD_WRITE(0xEEE80A10, t2 ? 0x40000000u : (fpexc | 0x40000000u), t);   /* vmsr fpexc, r0 */
        log_cpu("FPEXC_ENABLE", 0x40000000u, 1u, t);
        if (!t) {
            uint32_t ntrap = 1u, vtrap = 1u;
            uint32_t n = neon_compute(&ntrap);
            uint32_t f = vfp_compute(&vtrap);
            GUARD_WRITE(0xEEE80A10, t2 ? 0u : (fpexc & 0x7fffffffu), t);       /* put back */
            log_cpu("FPEXC_RESTORE", t2 ? 0u : (fpexc & 0x7fffffffu), 1u, t);
            log_cpu("NEON_PROOF", n, 0u, 0u);                /* 2 = computed */
            log_cpu("NEON_PROOF_UNDEF", ntrap, 0u, 0u);
            log_cpu("VFP_PROOF", f, 0u, 0u);                  /* 40000000 = 2.0f */
            log_cpu("VFP_PROOF_UNDEF", vtrap, 0u, 0u);
            computed = !ntrap && n == 2u && !vtrap && f == 0x40000000u;
        }
        CP15_SET(0, c1, c0, 2, stock);
    }
    /* the verdict of this core */
    if (computed) { outcome = 1u; }
    else if (!secure || nsacr_write_undef) { outcome = 2u; }
    else if (!cpacr_ok && !nsacr_ok) { outcome = 0u; }
    else { outcome = 2u; }
    log_cpu("VERDICT_CORE", outcome, 0u, 0u);                 /* 1 present, 0 not implemented, 2 unknown */
    if (outcome < verdict_min) { verdict_min = outcome; }
    if (outcome > verdict_max) { verdict_max = outcome; }
    cores_reached++;
}
static int core_read(uint32_t want)
{
    for (uint32_t i = 0; i < 800u; i++) {
        uint32_t s = irq_off();
        if ((core() & 0xffu) == want) {
            this_core = want;
            int ok = with_probe_vectors(core_body);
            irq_back(s);
            return ok;
        }
        irq_back(s);
        services->tk_dly_tsk(1);
    }
    return 0;
}
static void stage_cores(void)
{
    for (uint32_t n = 0; n < (cluster_cores ? cluster_cores : 2u); n++) {
        char b[64], *o = put_s(b, "CPU"); o = put_d(o, n); put_s(o, " reading...");
        log_line(b);
        log_save();
        if (!core_read(n)) { o = put_s(b, "CPU"); o = put_d(o, n); put_s(o, " not reached in 800 tries"); log_line(b); }
        services->tk_dly_tsk(1);
    }
}

int32_t hwprobe_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    z50_osd_save_t saved;
    char b[64], *o;
    (void)argc; (void)arg;
    services = api;
    if (api->version < 1u) { return -1; }
    api->tk_dly_tsk(300);
    ink = z50_yuv_pair(235, 235, 235); paper = z50_yuv_pair(0, 0, 60); mark = z50_yuv_pair(255, 220, 0);
    saved.copy = 0;
    int screen = z50_osd(api, &saved.s);
    if (screen) {
        z50_osd_save(api, &saved);
        for (uint32_t r = 0; r < TEXT_ROWS; r++) { text_line(&saved.s, 0, r, "", TEXT_COLUMNS, ink, paper); }
        text_line(&saved.s, 0, 0, " HWPROBE 5  FPU", TEXT_COLUMNS, paper, ink);
        for (uint32_t i = 0; i < (uint32_t)saved.s.alpha_stride * saved.s.h; i++) { saved.s.alpha[i] = 255; }
        z50_osd_flush(api, &saved.s);
    }
    screen_row = 1;
    log_line("HWPROBE 5 FPU/NEON PRESENCE PROBE");

    stage(1, "ID FPU REGISTERS"); stage_ids();
    if (privileged) {
        stage(2, "PER CORE: SCR, NSACR, CPACR, VFP/NEON INSN"); stage_cores();
    }
    uint32_t verdict = (verdict_min == verdict_max && cores_reached) ? verdict_min : 2u;
    log_d("FPU_PRESENT", verdict);
    if (verdict == 1u) {
        log_line("VERDICT: cp10/cp11 hold and VFP/NEON compute: the FPU is implemented and was switched on for the proof");
    } else if (verdict == 0u) {
        log_line("VERDICT: Secure state, cp10/cp11 are RAZ/WI in CPACR and in NSACR: FPU and Advanced SIMD are not implemented");
    } else {
        log_line("VERDICT: unknown (Non-secure state, or a combination the Cortex-A7 TRM does not describe)");
    }
    log_line("== END");
    log_save();

    screen_row = 11;
    o = put_s(b, "FPU_PRESENT "); o = put_d(o, verdict);
    show(b, mark);
    show("SAVED A:\\HWPROBE5.TXT", mark);
    if (screen) {
        text_line(&saved.s, 0, 14, " MENU=EXIT", TEXT_COLUMNS, paper, ink);
        z50_osd_flush(api, &saved.s);
    }
    for (uint32_t i = 0; i < 1800u && !(z50_keys(api) & Z50_MENU) && !*api->stop_request; i++) { api->tk_dly_tsk(33); }
    for (uint32_t i = 0; i < 90u && (z50_keys(api) & Z50_MENU); i++) { api->tk_dly_tsk(33); }
    if (screen) { z50_osd_restore(api, &saved); }
    return 0x600d;
}
