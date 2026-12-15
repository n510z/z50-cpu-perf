/* SPDX-License-Identifier: GPL-3.0-or-later
 * CLKPROBE: read-only survey of the clock-controller candidates of the Nikon Z50 (EXPEED 6),
 * written in the style of hwprobe.c stages 17-18. NOTHING IS WRITTEN to any device register:
 * the only writes are our own log buffer and the A:\CLKPROBE.TXT file saved before every group.
 *
 * Why these windows (evidence):
 *  - 0x04280000..0x042800FC: the CGU candidate. doc 49: M10V CLKSEL1/PLLCNT1/CLKSTOP1 offsets
 *    0x00/0x30/0x54 match Z50 words 0x04280024/0x04280054/0x04280078 (same +0x30 and +0x24 steps),
 *    i.e. the M10V-family layout shifted by +0x24: CLKSEL candidates +0x24..+0x50, PLLCNT
 *    candidates +0x54..+0x74, CLKSTOP candidates +0x78..+0xB4. Doc 48 observed 0x04280024,
 *    0x04280034, 0x04280074, 0x04280080 ("CLKSTOP3"), 0x04280088 in live traces.
 *  - 0x04280120..0x0428013C, 0x04280220..0x0428023C: the M-8M layout (clk-m8m.c: CLKSTOPS_A 0x128,
 *    CLKSTOPC_A 0x228) as secondary hypotheses; reads may fail (NOT DEVICE) harmlessly.
 *  - 0x0426A000..0x0426A00F: the PLL-lock status candidate (doc 49: bit 4, stock 0x1F, SAPP 0xF).
 *  - 0x04266000..0x0426601C: the boot counters the DSC BootLoader polls (emulator models them
 *    as free-running ticks; their increment rate on the camera would reveal the reference clock).
 *  - 0x04281000..0x0428105C: the strobe/selector/gate words (doc 48: 0x04281028/2C status,
 *    0x04281030 domain strobe + selector, 0x04281038..4C gates, 0x04281054, 0x04281058/5C RAM_PD).
 *  - 0x04281270..0x0428128C: the unpark/park window and 0x04281280 (USB3 CKCTL by the GR III
 *    EXSTOP analogy, stage-led patch note).
 * The CGU group is dumped twice, ~2 s apart, to catch firmware changes while the application runs
 * (the same idea as hwprobe stage 16 for the core frequency).
 *
 * Expectation that would confirm the hypothesis: in the PLLCNT-family words a field equal to the
 * RATE encoding of 400 MHz. M10V/SC2000 arithmetic (doc 13): RATE = MHz*10/ref, with a 40 MHz
 * reference 400 MHz gives RATE = 100 (0x064), 656 MHz gives 164 (0x0A4, boot.c:561 PLLCNT6 =
 * 0x10A410A4). With a 24/48 MHz reference the same 400 MHz would need 166.7/83.3 - not integral,
 * so a field of 0x064 (or 0x190 = 400 directly) would be strong evidence.
 */

#include <stdint.h>
#include "z50_text.h"

#define LOG_SIZE 0x10000u

static const app_api_t *volatile services;
static char log_text[LOG_SIZE];
static uint32_t log_used;
static uint32_t ink, paper, mark;
static uint32_t screen_row;

/* ---------- text and log (same conventions as hwprobe.c) ---------- */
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
static void log_save(void) { z50_save(services, "A:\\CLKPROBE.TXT", log_text, log_used); }

static void show(const char *text, uint32_t colour)
{
    z50_osd_t s;
    if (!z50_osd(services, &s)) { return; }
    if (screen_row >= TEXT_ROWS - 1u) { screen_row = 1; }
    text_line(&s, 0, screen_row++, text, TEXT_COLUMNS, colour, paper);
    z50_osd_flush(services, &s);
}

/* ---------- CP15 ---------- */
#define CP15(op1, crn, crm, op2) __extension__ ({ uint32_t v_; \
    __asm__ volatile("mrc p15, " #op1 ", %0, " #crn ", " #crm ", " #op2 : "=r"(v_)); v_; })

/* ---------- translation-table walk (short descriptors), as in hwprobe.c lookup() ---------- */
static const uint32_t *root;
static uint32_t dacr, afe;

static int section_identity(uint32_t address)
{
    /* as in hwprobe.c: the L2 table is only trusted when its 1 MiB is section-mapped 1:1 */
    uint32_t l1 = root[address >> 20];
    return (l1 & 0x40003u) == 2u && (l1 & 0xfff00000u) == (address & 0xfff00000u);
}

static int lookup(uint32_t va, uint32_t *pa, uint32_t *normal)
{
    uint32_t l1 = root[va >> 20], ap, tex, cb;
    uint32_t domain = (dacr >> (((l1 >> 5) & 15u) * 2u)) & 3u;
    if ((l1 & 3u) == 2u) {
        *pa = (l1 & 0x40000u) ? (l1 & 0xff000000u) | (va & 0x00ffffffu) : (l1 & 0xfff00000u) | (va & 0x000fffffu);
        ap = (l1 >> 10) & 3u; tex = (l1 >> 12) & 7u; cb = (l1 >> 2) & 3u;
        if (l1 & 0x40000u) { domain = dacr & 3u; }
    } else if ((l1 & 3u) == 1u) {
        uint32_t table = l1 & 0xfffffc00u;
        if (!section_identity(table)) { return 0; }
        uint32_t l2 = ((const uint32_t *)table)[(va >> 12) & 0xffu];
        if (l2 & 2u) {
            *pa = (l2 & 0xfffff000u) | (va & 0xfffu);
            tex = (l2 >> 6) & 7u; cb = (l2 >> 2) & 3u;
        } else if (l2 & 1u) {
            *pa = (l2 & 0xffff0000u) | (va & 0xffffu);
            tex = (l2 >> 12) & 7u; cb = (l2 >> 2) & 3u;
        } else { return 0; }
        ap = (l2 >> 4) & 3u;
    } else { return 0; }
    if (domain != 1u && domain != 3u) { return 0; }
    if (domain == 1u && (afe ? !(ap & 1u) : !ap)) { return 0; }
    *normal = (tex == 0u && cb != 0u);               /* strongly ordered / device = not normal */
    return 1;
}

/* ---------- read-only group dump: save before, then word by word ---------- */
static void read_group(uint32_t from, uint32_t to)   /* [from, to], 4-byte words */
{
    char g[48], *o = put_s(g, "REGGROUP "); put_x(o, from, 8);
    log_line(g);
    log_save();
    services->tk_dly_tsk(1);
    for (uint32_t a = from; a <= to; a += 4u) {
        uint32_t pa, normal;
        char b[48]; o = put_s(b, "REG "); o = put_x(o, a, 8);
        if (!lookup(a, &pa, &normal) || pa != a || normal) { put_s(o, " NOT DEVICE"); log_line(b); continue; }
        *o++ = '='; put_x(o, *(volatile const uint32_t *)a, 8);
        log_line(b);
    }
}

int32_t clkprobe_main(const app_api_t *api, uint32_t argc, const char *arg)
{
    (void)argc; (void)arg;
    services = api;
    ink = z50_yuv_pair(240u, 240u, 240u);
    paper = z50_yuv_pair(16u, 16u, 16u);
    mark = z50_yuv_pair(240u, 240u, 240u);
    (void)mark;
    log_used = 0;

    char b[80];
    put_s(b, "== 1 STATE"); log_line(b);
    log_save();
    show("CLKPROBE", ink);

    uint32_t cpsr;
    __asm__ volatile("mrs %0, cpsr" : "=r"(cpsr));
    log_x("CPSR", cpsr);
    if ((cpsr & 0x1fu) == 0x10u) { log_line("USER MODE: stop"); log_save(); return 0; }

    /* page-table state: TTBR0 points at the kernel root; DACR/AFE decide accessibility */
    uint32_t ttbr0 = CP15(0, c2, c0, 0), sctlr = CP15(0, c1, c0, 0);
    dacr = CP15(0, c3, c0, 0);
    afe = (sctlr >> 29) & 1u;
    root = (const uint32_t *)(ttbr0 & 0xfffffc00u);
    log_x("TTBR0", ttbr0);
    log_x("DACR", dacr);
    log_x("SCTLR", sctlr);
    log_x("ACTLR", CP15(0, c1, c0, 1));
    log_x("CNTFRQ", CP15(0, c14, c0, 0));
    log_save();

    /* pass A: the CGU candidate and its neighbourhood */
    put_s(b, "== 2 CGU CANDIDATE 0x04280000"); log_line(b);
    read_group(0x04280000u, 0x0428007cu);            /* CLKSEL candidates +0x24..+0x50, margin */
    read_group(0x04280080u, 0x042800fcu);            /* PLLCNT candidates +0x54..+0x74, CLKSTOP candidates +0x78.. */
    read_group(0x04280120u, 0x0428013cu);            /* M-8M CLKSTOPS candidate */
    read_group(0x04280220u, 0x0428023cu);            /* M-8M CLKSTOPC candidate */
    read_group(0x0426a000u, 0x0426a00fu);            /* PLL lock status candidate */
    read_group(0x04266000u, 0x0426601cu);            /* boot counters */
    read_group(0x04281000u, 0x0428105cu);            /* strobe / selector / gates / RAM_PD */
    read_group(0x04281270u, 0x0428128cu);            /* park/unpark, USB3 CKCTL candidate */

    /* pass B: repeat the CGU words ~2 s later; a changed word means the firmware retunes on the run */
    services->tk_dly_tsk(2000);
    put_s(b, "== 3 CGU AGAIN (+2S)"); log_line(b);
    read_group(0x04280000u, 0x042800fcu);

    put_s(b, "== 4 DONE"); log_line(b);
    log_save();
    show("CLKPROBE DONE", ink);
    return 0;
}
