# HW accelerations of the EXPEED 6 (Milbeaut M-10V) for our Linux on the Nikon Z50

[Русская версия](hw-accel-report.ru.md)

> Archival document. Original: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\hw-accel\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/hw-accel/REPORT-RU.md), 2026-12-04.

---

**Date:** 2026-12-04. **Author:** HW assistant (the "hardware accelerations" direction).
**The maintainers' question:** are there accelerators in `<workspace>\mv10\sources\m10v_ca7_rtos` and `m10v_mono` (and in the "related" cameras on the same SoC) that would take the work off the CPU so that the UI flies?

**Status of our CPUs today [CAM/project context]:** 2 x Cortex-A7 @400 MHz, without NEON/FPU, ~205% out of 200% busy (WebKit 56%, Go init 41%, Xvfb 21%, thunar 18%); the whole UI path is software RGBA→YYUV conversion into the scan-out buffer 0xDFC00000.

**Main conclusion (spoiler):** the JDS DISP display engine can scan out **RGBA8888 directly** (GRIDT.IFMT=0), has hardware **bilinear scaling**, hardware **alpha blending**, **10 hardware OSD sprite regions** with separate addresses/positions/blinking, hardware **CSC (Y2R/R2Y)**, gamma/brightness tables. The vendor firmware draws its UI (OSD) precisely in the RGBA8888 layer and keeps YYUV only for the "live" picture (the L-layer). That is, our RGBA→YYUV pipeline on the CPU is **not needed**: Xvfb/the Go renderer can hand RGBA to the display as is. In addition the SoC has GEVG (a 2D vector GPU), HDMAC/XDMAC/IDMAC (DMA), JPEG/H.264 codecs — all with traces of vendor code.

**Tag rule:** [CAM] camera measurements/logs; [CODE] our firmware/disassembly/config; [SDK] vendor/third-party source (path+line); [WEB] web (URL); [HYP] hypothesis/estimate.

---

## §1. The JDS DISP display engine as an accelerator

### 1.1. Complete list of the input pixel formats of the layers (from the vendor headers)

Source of the values: `<workspace>\mv10\sources\m10v_ca7_rtos\target\cpu_tkernel\basefw\MILB_API\include\im_disp.h` [SDK].

**L-layer (LIDT, the "live" layer — video/photo under the OSD)** — lines 116–125 [SDK]:
| IFMT | Format | Bytes/pixel (eff.) |
|---|---|---|
| 0 | YCbCr422 RP 8bit (YYUV, our current one) | 2.0 |
| 1 | YCbCr422 RP 12bit pack | 1.5 |
| 2 | YCbCr422 RP 16bit | 2.0 |
| 3 | YCbCr422 RP 10bit pack | ~1.25 |
| 4 | YCbCr420 RP 8bit | 1.5 |
| 7 | YCbCr420 RP 10bit pack | ~1.9 |
| 8 | General 8bit | 1.0 |
| 10 | General 16bit | 2.0 |
| 11 | General 10bit | 2.0 |
| 27 | General 10bit x2 | 2.5 |

**GR layer (GRIDT, the graphics/OSD layer)** — lines 278–284 [SDK]:
| IFMT | Format | Note |
|---|---|---|
| 0 | **RGBA8888** | what the vendor OSD draws with [SDK, im_disp.h:5636] |
| 1 | YCbCr422 | a color layer with the IPO order CB,Y0,CR,Y1 |
| 2 | RGBA4444 | 2 bytes/pixel |
| 3 | RGB565 (and the YCC422_A4 variant) | 2 bytes/pixel |
| 4 | RGBA5551 (and the YCC422_A8 variant) | 2 bytes/pixel |

**Answer to the key question of §1: YES, ARGB8888/XRGB8888 and RGB565 are scanned from memory directly.** RGBA8888 (IFMT=0) and RGB565 (IFMT=3) are standard formats of the GR layer; the byte order is configured by GRIPO.IPO1..IPO4 (D_IM_DISP_IPO_RGBA8888_R/G/B/A = 0/1/2/3, im_disp.h:291–294 [SDK]). The channel order (BGRA vs RGBA) is chosen by permuting the IPO. Therefore:
- Xvfb can be placed right in DDR as RGBA8888 (or RGB565 to save memory/bandwidth) and its address given in GRSA0 — **the RGBA→YYUV conversion on the CPU disappears completely**.
- Our Go renderer writes RGBA into memory — the display reads it by itself.
- The separate 8-bit alpha channel of the layer (GRASA[i]) remains available with RGBA8888 too (as a separate plane; GRSA0[0..3] — 4 plane addresses [SDK, im_disp.h:2331]).

**A discrepancy that simply has to be checked on hardware:** the live register of OSD0 known to us is 0x20146200 = 0x30006 [CAM/context]. In this SDK's encoding the low 3 bits are IFMT → 6, while the GRIDT list has at most 4; NBT (bits 4:3, the block-fetch format 128/256/512 bytes, im_disp.h:129–131) and CACHE (bits 19:16 = 3). Probably [HYP], the IFMT encoding on the M-10V is a bit wider than in this old SDK (JDSDISP3A, the header is dated 2015), and 6 = the YCC422+A8 variant from the {3,4} family. Probe No. 1 (see §7): write 0x30000 (IFMT=0 = RGBA8888, the same CACHE) and 0x30003 (RGB565) and look at the scan-out.

### 1.2. What else the display engine can do (all with register offsets applicable to the Z50)

Base addresses on the Z50: the DCORE macro block = 0x20145000 (IFS 0x20145100, POLSEL 0x20145300, DOMD 0x20145400, timings 0x20145308..38) [CAM/context]; GRCH (OSD0) = 0x20146000 (GRIDT 0x20146200, GRSA0 0x20146440, strides 0x20146500/40, GRASA 0x20146C00) [CAM/context]. In the SDK the same registers have the base "2890_XXXX" — the offsets match our observations 1-to-1 (IFS +0x100, POLSEL +0x300, DOMD +0x400, GRIDT +0x200, GRSA0 +0x440, GRISA +0x400, GRDSTA +0x580, GRRSZ +0x810.., GRALP +0x880) — see `MILB_Header\include\Image\__jdsdisp_dcore.h` (868 lines) and `__jdsdisp_grch.h` (423 lines) [SDK].

| Capability | Registers (SDK name → address on the Z50) | What we should write | CPU savings | Risk |
|---|---|---|---|---|
| RGBA8888 scan-out without conversion | GRIDT (0x20146200): IFMT=0, GRIPO (0x20146210): IPO=0,1,2,3; GRSA0 (0x20146440) = the framebuffer address; GRISA (0x20146400) = WxH; stride 0x20146500 | once at startup; afterwards only switching GRSA0 (2 writes) on vsync | ~40–50% of all CPU (all conversion+copying disappears) | Low; check the IPO channel order and the NBT/CACHE fields |
| 4-bank addressing of the L-layer (double/triple buffering without tearing) | LIDT + LADDR[0..3], LIBCTL (IBEN/IBSET), E_IM_DISP_BANK_00/01 [SDK im_disp.h:417] | the y/c addresses of the 4 banks; a bank swap on the VE interrupt | no tearing without copies | Low |
| 10 hardware OSD sprites | GRISIZE[10] (0x20146400+4i), GRSA0/GRSA[10], GRASA[10] (the alpha plane of each), GRDSTA[10] (the DSH/DSV position, 0x20146580+4i), GRAREN (the on mask, 0x201465C0) [SDK __jdsdisp_grch.h:365–393] | icons/cursor/clock/tooltips as separate surfaces; update only the sprite that changed | instead of redrawing the whole screen — copying 1 sprite (kilobytes) | Low/medium |
| Hardware blinking of the cursor/icons | GRBLINK (0x201465E0, 10 BTIMH/L timings), GRBINIT/GRBITRG (0x20146600/04), GRBSL (the start line) [SDK __jdsdisp_grch.h:196–266] | the blink timings — the hardware blinks by itself | the CPU takes no part in blinking at all | Low |
| Hardware scaling of the L and GR layers | LRSZ/GRRSZ0..3 (0x20146810..1C): RSZSL=1 → bilinear [SDK im_disp.h:557–559]; HRSZM/HRSZN, VRSZM/VRSZN (the M/N fractional ratio), HRSZOF/VRSZOF, HCSTA/VCSTA (crop start); GRSCCTL (0x20146214): SCEN/IDSET/IDM | 1:2 scaling and arbitrary M/N without the CPU | Xvfb 720x480 → thumbnail/preview without a software scale | Medium (quality/phases of M/N) |
| Y2R/R2Y color conversion on the layer and at the output | GRY2R[3] (0x20146840, on the GR layer); R2Y[3] (0x20145490), Y2R[3] (0x201454F0, at the DCORE output); YCAL/CBCAL/CRCAL (the gain/offset of Y,Cb,Cr: 0x201454B0/BC/C4) + YCLIP/CBCLIP/CRCLIP [SDK __jdsdisp_dcore.h:400–468] | any BT.601/709 matrix; brightness/contrast/saturation — by registers | CSC of picture/video without the CPU | Low |
| Output post-processing: gamma + YSAT tables | TBLASET (0x20145510: GMEN/GMTAEN/YSATEN/GMTMN/YSATMN); the tables GTBLA/GTBLB (gamma R,G,B, 33 points each), YSTBLAYT/ACG/BYT/BCG on a separate table page (SDK base 298E_5000–61C1) [SDK __jdsdisp_dcore_tbl.h] | display gamma correction; the tables live on 2 surfaces (gmtmn/ysatmn — switching) | LUT effects without the CPU | Medium (find the table page on the Z50) |
| Hardware "face frames" (42 of them) | FFDSTA[42] (0x20145800+), FFSIZE, FFWIDTH, FFCLR (color), FFDISPEN (a 42-bit mask), FFDO (MSFF) [SDK __jdsdisp_dcore.h:667–726] | the Z50 shows AF face frames **with the display itself**; for our UI — up to 42 rectangles of a given color without a single pixel on the CPU | debug overlays/frames for free | Low |
| Brightness warning region (blink overlay) | LYWCTL/ LYW0TH/LYW1TH/LYW0ST (YWEN, YWSL=BRIGHTNESS_SPECIFIED_COLOR, YWMD_BR_RGB) [SDK im_disp.h:5384–5390] | zebra/clipping on live video | free | Low |
| The YHLP filter on the L-layer | LYHLPCL/LYHLPK0-3/LYHLPO/LYHLPC (YHLPEN, YHLPMD=HORIZONTAL_SPACE_FILTER, 4 coefficients K0-3) [SDK im_disp.h:5380–5383] | horizontal resize/sharpen with a 4-tap filter | photo scaling without the CPU | Medium |
| Alpha/blending of layers | GRALP (0x20146880) — the layer's 8-bit constant alpha; BLDCTL (0x20145480) — the BLD1..BLD4 blend modes [SDK __jdsdisp_dcore.h:386–399, 329–336] | the transparency of the UI layer over video, in hardware | blending without the CPU | Low |
| Rotation | The SDK display has NO rotation fields (checked: __jdsdisp_dcore.h, __jdsdisp_grch.h, im_disp.h — the words rot/rot90 are absent) | none | — | [HYP] possibly present in GEVG or IPU |
| VSYNC interrupts | INTE/INTF (0x20145210/14): VE, VE2, LEE, GR0EE/GR1EE, GA0EE/GA1EE, LREE, GR0REE... [SDK __jdsdisp_dcore.h:74–118] | switch from "timer" updates to VE | fewer lags/tearing | Low |

**What the stock EG firmware uses for its UI layers:** [CODE/project context] — GpuDriver renders OpenVG commands into the buffer(s) of the GR layers; the L-layer (YYUV) is for live view/photos. The SDK default confirms the scheme: main=L(YCC422_RP_8BIT) + OSD=GR(RGBA8888) [SDK im_disp.h:5366, 5636].

### 1.3. The second JDS DISP instance and the external outputs

- Two JDS DISP instances from 0x20140000: our LCD is 0x20144000 (DCORE 0x20145000, OSD0 0x20146000) [CAM/context]. The second instance 0x20140000 (with DCORE 0x20141000, OSD 0x20142000) serves HDMI/TV-out according to the project context (IFS: 0=none, 1=LCD-DPI, 2=HDMI, 3=MIPI, im_disp.h / our logs [CAM]).
- In the SDK the "LCD/MIPI" block = E_IM_DISP_LCD_MIPI "Common block 1" [SDK im_disp.h:353]; there is also an HDMI block (E_IM_DISP_HDMI) — see `__jdsdisp_hdmi.h`, `fj/disp/include/hdmi.h`, `fj/disp/src/hdmi.c` [SDK]. This confirms: the HDMAC display and our LCD are the same mechanisms; our move with an RGBA GR layer can be repeated on HDMI too.

---

## §2. The 2D vector GPU (GEVG / SMAPH-F / OpenVG)

### 2.1. What this block is

- It is a **2D vector GPU of the OpenVG class**, the core **SMAPH-F** (the DMP prefix on the extensions). The full API of the stock Z50 C2.60 firmware: **111 vg\* functions (OpenVG 1.1) + 9 vgu\* + DMP extensions (vgDrawPathDataDMP, vgImageSubDataYUVsemiplanarDMP, vgCreateImageMultiBufferPointerDMPX etc.) + 49 egl\* (EGL 1.4/1.5, eglGetPlatformDisplayEXT)** [CODE] `<workspace>\mv10\evidence\z50-openvg-egl-entry-table.txt`, `z50-egl-entry-table.txt`. The tables are in the image at 0x11d0e300..ea98, the functions are Thumb (0x104e1d71..).
- Interrupts of the block: **GEVG_GP (97), GEVG_PPF (98), GEVG_PSC (99)** [CODE] `<workspace>\mv10\evidence\irq-name-table-z50-z6-z30.txt:276-278`. GP = readiness/completion, PPF/PSC = pipeline phases (by name; the exact semantics are unknown) [HYP].
- **In the RTOS SDK (`m10v_ca7_rtos`) there is NO GPU AT ALL**: grep "GEVG|OpenVG|SMAPH|vg_lite" over all the headers `MILB_API\include\*.h` and `MILB_Header\include\*.h` — 0 files; not in `fj/` either; in the clock list `fj/system/src/top.c` IPU is present (50–400 MHz + TME 62.5–500 MHz, top.c:362-394), there is no GEVG clock [SDK]. The GPU driver is a proprietary middleware above the SDK (in EG it is its own: GpuDriver with command channels). That is, **a ready driver cannot be taken from the SDK — only our own developments from EG**.
- In `m10v_mono` (Linux BSP 4.4.15) there is no `drivers/gpu` directory at all (the full drivers list: block clk clocksource dma i2c input mailbox mmc net pci pinctrl reset sniipcu spi tty uio usb video) [SDK]. The vendor Linux did not use the GPU at all (see §6 — Qt/QWS over fbdev).

### 2.2. The command and register format (our own RE model)

Source: `<workspace>\emulator\emulator\qemu\nikon-z50-gpu.h` [CODE, read-only] — a software model taken from the EG command builders (addresses 0x10486xxx — Z7 C3.80/the Z50 port) and checked against replay_gpu.py.

**Channels:** 2 channels (ch0 = path control, ch1 = drawing). A command = a header word: `op = hdr&7` (op 2 — loading of path data, bit 0x10000 = coordinates; op 4 — a register write with a byte mask, the mask in bits 12..15; op 6 — writing n registers in a row starting from `hdr>>16`), `n = ((hdr>>3)&255)+1` [CODE].

**Key registers of the drawing channel (ch1):**
| Reg | Meaning |
|---|---|
| 0x1A4 | **the target surface address** (GPU_REG_TARGET) |
| 0x1A2 | **the target format**: 0x000000 = RGBA8888 (4 B/pixel); 0x105 = a Y+UV semi-plane (the second plane 0x1B5); 0x106 = Y0Y1UV; 0x107 = packed YCbCr422 + a separate alpha plane (8-bit alpha or packed 4-bit, bit 0x1000000) |
| 0x1A3 | the target size w\|h<<16 |
| 0x1B5 | the address of the second plane of the target (alpha/UV) |
| 0x155 | the texture address; 0x152: the size tw\|th<<16; 0x156 the texture format: 0 RGBA, 0x18 A8, 0x100 an RGBA variant, 0x105/0x106/0x107 YUV |
| 0x15A | the second plane of the texture |
| 0x10C..0x114 | a 3x3 **projective** matrix (9 coefficients, fixed 1.23.8 f24) |
| 0x184 | the mode: 8 = fill (clear), 2 = a textured blit, 14 = a blit with color modulation |
| 0x185 | the RGBA color (little-endian packed) |
| 0x186 | blending: 0 = by coverage, 1 = by the alpha of the source |
| 0x1A0 | the blend enum OpenVG2000+n packed into bits 19:16 + flags |
| 0xC0/0xC1 | the clip rectangle x0/x1, y0/y1 |
| 0x1A6 = 1 | **the DRAW command** (the path by the key r[0xA6]) |
| 0xA6 | the path key for draw |

**Paths (ch0):** reg6=1 — begin; reg0x85 — commit (the key); storage in RAM: 0x2 = the address of the segments, 0x3 = the number of segments + bit 0x10000000 (indirect — the data is read by the GPU from memory), 0x4 = the address of the coordinates, 0x5 = the number of coordinates + the data type in bits 30:31 (int8/int16/int32/float); the transform 0x41..0x49 (3x3 float32); stroke: 0x5C = width/2, 0x5D = miter extent, 0x65: bit 8 = fill/stroke, bits 17:16 cap, 21:20 join, 0x5A — dash; the coordinate scale 0x5E/0x5F [CODE].

**The GPU can draw directly into RGBA8888 and into YCbCr422 targets** — that is, it can render the UI both into our YYUV scan-out buffer and into the RGBA buffer of the GR layer (§1).

### 2.3. What is needed to drive the GPU from our Linux

1. **The doorbell and the base MMIO addresses of the GPU — UNKNOWN.** The emulator models the contents of the channels, but where in MMIO the "kick" (the trigger of a channel pass) is — it is not visible from the available files. This is the main gap. A solution path [HYP]: find the GpuDriver writes into MMIO at startup from the EG logs (a group of writes into neighboring addresses 0x20xxxxxx), or look at `arm926-ipcu-command-map.txt` (the GPU might have been controlled from the ARM926), or a scan probe on the camera (the PB assistant: the probes runbook). Until the doorbell is found the block is dead to us.
2. **Command buffers in RAM**: 2 ring channels; the command format is fully known (§2.2). The CPU writes op4/op6 words — that is ~writing tens of words per one figure.
3. **Paths**: segments+coordinates in memory, indirect mode (the GPU reads from RAM itself by address+counter).
4. **Cache coherency**: the core is not coherent — before the kick, flush the command buffer, the paths, the textures (dma_sync_single_for_device / __cpuc_flush_dcache_area in kernel 6.1 — cache_maint by MVA). After GEVG_GP — invalidate the target buffer. Common practice of our port [HYP].
5. **The GEVG_GP interrupt (IRQ 97)**: add the line in the DTS, a handler + a completion for the synchronous API.
6. **The GPU clock/reset**: not found in the SDK (no GEVG clock in top.c) [SDK]; probably the clock is already enabled by the stock bootloader/PMC on our camera (the GPU worked in EG) — check that the block is alive (read an identification register); if not, look for the bit in the PMC (see the OC assistant's work).
7. **The stack on top**: write a thin OpenVG-like layer (fill rect / blit / draw glyphs via paths) for our Go renderer; text = glyph paths, the hardware antialiasing of SMAPH is built in (4x supersampling coverage in hardware — see the model).

### 2.4. Estimate of benefit/work/risk

- **Benefit:** text/icons/rounded-rect/blit/scale/alpha leave the CPU; WebKit compositing and JWM drawing become cheap. Potential: minus 30–60% CPU in UI scenarios [HYP].
- **Work:** 2–4 weeks (the doorbell is the main unknown; then 1–2 weeks of driver+utilities). **Risk:** medium/high until the doorbell is found; after that — low (the command format is fully known and is already implemented by the software model in the emulator).
- **Note:** with the RGBA scan-out of §1 the GPU is a second-tier optimization: first we remove the YYUV conversion (a day of work), then the GPU.

---

## §3. The DMA controllers (HDMAC / XDMAC / IDMAC)

### 3.1. What is in the SDK/the Linux BSP

- **XDMAC (AXI DMA)** — `drivers/dma/milbeaut-xdmac.c` (2019, Linaro/Socionext, this is exactly the M10V): channels with the registers XDTBC/XDSSA/XDDSA/XDSAC/XDDAC/XDDES/XDDPC/XDDSD (offsets 0x10..0x30 inside the channel, M10V_XDACS_XE bit 28 — the global enable) [SDK, pp. 24-54 of the file]. **`ddev->device_prep_dma_memcpy = milbeaut_xdmac_prep_memcpy; ddev->directions = BIT(DMA_MEM_TO_MEM)|BIT(DMA_DEV_TO_MEM)|BIT(DMA_MEM_TO_DEV)`** [SDK, pp. 364-369]. That is, **mem-to-mem is in the Linux driver out of the box**, the bus width is 1/2/4/8 bytes, burst 0x3/0xf (M10V_DEFBS/DEFBL).
- **HDMAC (AHB DMA)** — Linux: `mb8ac0300-hdmac.c` (Linaro 2013, FASP HDMAC, chips up to HDMAC_MAX_CHIPS, autostart) [SDK]; RTOS SDK: `dd_hdmac.h` + `dd_hdmac0.h/dd_hdmac1.h` — 4 channels per controller, the registers DMACA (tc/bc/bt/is), DMACB (tw, ms, **fd/fs fixed destination/source**, rs/rd/rc reload) [SDK, dd_hdmac.h:270-347]. **Fixed destination = a hardware memset/fill** (filling rectangles in the framebuffer!), fixed source = pattern expansion.
- **IDMAC** (image DMA for codecs/streams) — there is no driver in this Linux BSP; the IDMAC IRQ is in the table [CODE]; the RTOS has `im_rdma.h` (JDSRDMA, Read DMA for IIP) and `im_xch.h` (XH2D — see §4, it is a de facto 2D blit).

### 3.2. Will the DMA outrun the CPU (398 MB/s)?

- The CPU memcpy is 398 MB/s with L1 prefetching [CAM]. XDMAC on AXI with a burst of 16 x 8 bytes theoretically gives ~hundreds of MB/s and, most importantly, **spends no CPU cycles** (except programming and the IRQ). For the UI this means: while the DMA copies/fills, both A7 cores are free [HYP].
- But the right architecture (§1) removes copying altogether: the framebuffer = the Xvfb/Go memory, the display reads the scan-out itself. HDMAC/XDMAC remain for: (a) background filling (HDMAC fixed-dst), (b) moving windows/rectangles (XDMAC memcpy), (c) bank swapping of the L-layer.
- Risk: the XDMAC/HDMAC addresses on the Z50 and enabling their clocks must be confirmed by a probe (the DMA addresses are absent in `firewere/firmware/include/hw/hw_map.h` [CODE]); the Linux driver `milbeaut-xdmac.c` ports directly (it is already for the M10V: a DT node + the IRQs from the table 110-125 HDMAC1_x/HDMAC_x [CODE] irq-name-table).

---

## §4. Other blocks usable as accelerators

### 4.1. XH2D ("XCH") — a hardware 2D blitter (an important find)

RTOS SDK: `MILB_API\include\im_xch.h` (the "XH2D" driver, the register header `_jdsxh2d.h`) [SDK]. **Two channels (X0/X1)**, 8/16-bit data. Modes (im_xch.h:44-53):
- MD_COPY (6) — rectangular 2D copying (src/dst + global widths, i.e. with a pitch);
- MD_FILL (7) — filling a rectangle with a byte (XFDT);
- MD_DOWN / DOWN_HI_SPEED — downsample 1/1, 1/2, 1/4, 3/4 independently in X and Y (THIN_SEL, im_xch.h:69-73);
- MD_HORI_1_2_EVEN/ODD — decimation along the horizontal;
- MD_HISTGRAM / HISTGRAM_DOWN — a **hardware histogram** of the image (256 bins; Im_Xch_Get_Histogram);
- Sync/Async start, waiting, an interrupt, the registers XSA/XDA/XSHW/XGHW/XDHW/XDVW/XFDT [SDK im_xch.h:306-410].

**Uses for us:** thumbnails in thunar/WebKit, shrinking of the Xvfb preview (720x480 → 360x240 etc.), background filling, a histogram for UI brightness — all without the CPU. It is the same class as the "2D engine" in SoCs, and it is mentioned in the SDK with a full API. The addresses on the Z50 are not fixed in our files [HYP: look near IIP/IMP, by probe]; the work is 2-3 days after the base is found.

### 4.2. The JPEG codec (F_JPG7C / "JP7", IRQ 73/74)

- The full API of the **encoder and decoder**: Im_JPEG_Ctrl_Enc/Dec, Start_Enc/Dec, Wait_End, **Set_Quality**, **Set_Down_Sampling_Rate** (decoding with reduction — instant previews!), Set_QTbl, Skip_Marker_Dec [SDK im_jpeg.h:618-829; registers `jdsjp7.h` → `_f_jpg7c_wrap1a.h`].
- The vendor OSD even has a utility BF_Osd_General_Conv_YCC420_To_RGBA (JPEG → RGBA right into the OSD layer) [SDK osd_general.h:260-268].
- **Uses:** viewing JPGs in our gallery/thunar and WebKit-<img> — decoding into YCC422/RGBA in hardware; previews with 1/2, 1/4 downsampling. Savings: software JPEG decoding on an A7@400 without NEON is seconds per megapixel; in hardware — milliseconds [HYP].
- Risk: low; the address of the block on the Z50 needs clarifying (IRQ 73/74 are already in our table [CODE]).

### 4.3. H.264 / H.265 ( the movie blocks, ENC_BASE 0x24070000 [CODE] hw_map.h, IRQ H264 78)

- fj/movie/h264 and fj/movie/h265 in the SDK — recording/playback; the addresses of the ENC (encoder) are proven in our sessions [CODE] hw_map.h:59-64. The decoder (IRQ 78) is for video playback in the UI (video previews in WebKit). For UI speed it is a low priority (video decoding is not in the critical path of scrolling), but for "live video widgets" in the UI it will be useful: the decoded frame is put into the L-layer (YYUV) — the very format LIDT=0.

### 4.4. The remaining blocks — identification by the SDK/IRQ (summary of the table)

| Block (IRQ) | What it is (source) | Usefulness to us |
|---|---|---|
| IPU (69) | The Image Processing Unit of the video path; a clock of 50–400 MHz + TME 62.5–500 MHz [SDK fj/system/src/top.c:362-394] | scaling/CSC of the video stream into memory (for video-in-UI); not needed in the UI-critical path |
| MPO (86) | not found in the SDK files (im_*.h, MILB_Header, fj/ were checked) [SDK] | not identified; check via EG |
| PSPR (88) | not found in the SDK files [SDK] | not identified |
| DAFI (91) | The Detection-AF interface (the face/eye detection of the IIP pipeline); nearby are the DCORE FF face frames (42 of them, §1) [SDK im_disp.h:85, __jdsdisp_dcore.h:667] | face frames for the UI for free, but this is the display, not DAFI |
| SFLT (92) | not found in the SDK (probably the IIP sharpen filter) [HYP] | low |
| LLI (95) | not found in the SDK [HYP: lens/LLI IIP] | low |
| MXIC (96) | **the bus/memory arbitration controller**: E_IM_MXIC_UNIT, Set_Acceptance_Capability per port (the QoS priorities of a block vs DDR), a monitor [SDK im_mxic.h:1056-1175] | **raise the display/GEVG priority in MXIC** — less UI jitter under the DMA load from the codecs; useful! |
| TM (83) | not found in the SDK (probably a thermal monitor/timer) [HYP] | low |
| ME (JDSME) | Motion Estimation of the codec [SDK jdsme.h] | video encoding, not the UI |
| RDMA (JDSRDMA) | The Read DMA of the IIP for raw streams [SDK im_rdma.h, __jdsrdma_*.h] | inside the IIP pipeline |
| ELA (JDSELA2D) | 2D processing (ELA = an interpolation class) [SDK _jdsela2d.h] | inside the IIP |
| BMH | block matching (AF) [SDK im_bmh.h] | not the UI |
| B2R/R2Y/RAW | Bayer→RGB, RAW→YUV converters [SDK im_b2r.h, im_r2y.h] | the live picture, not the UI |
| LTM (JDSLTM1A) | Local Tone Mapping [SDK im_ltm.h, __jdsltm1a_*.h] | live/photo |
| MFNR/SHDR/WDR (`basefw/ip/`) | the denoiser/HDR IP [SDK] | the photo pipeline |
| SDRAMC | the DDR controller (refresh/timing) [SDK im_sdramc.h] | see the OC assistant |

### 4.5. Cache maintenance

- The Cortex-A7 core has no L2 [CAM]. The SDK has `cacheops-v7.s` (fj/system/src) and `dd_cache.h` — ordinary cp15 operations; in Linux 6.1 everything is already there (DMA mapping, flush/inval by MVA). Nothing additional is needed; the only important thing is to flush before the kick of GEVG/XH2D/HDMAC [HYP].

---

## §5. The kernel: what the vendors do vs our r98 — concrete changes

Comparison (all values from files, the paths are given):

| Option | Our r98 ([`линукс\out\linux-r98-responsive\release\kernel.config`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/linux-r98-responsive/release/kernel.config)) | Socionext `milbeaut_defconfig` 4.4.15 | GoPro GP2 `milbeaut_m10v_defconfig` 4.19 | Ricoh GR III `milbeaut_ricoh_defconfig` 1.21.2 | Recommendation |
|---|---|---|---|---|---|
| PREEMPT | **PREEMPT_NONE** | PREEMPT=y | PREEMPT=y | PREEMPT=y | **ENABLE CONFIG_PREEMPT** — all three vendors use a preemptive kernel; with NONE the scheduler wakes the UI with a delay of up to a quantum |
| HZ | **100** | 100 (the 4.4 default) | (NO_HZ_FULL) | (NO_HZ_FULL) | **250** (or NO_HZ_IDLE + 250); GoPro/Ricoh's NO_HZ_FULL is a heavy-duty setting, 250 is enough for us |
| Optimization | **CC_OPTIMIZE_FOR_SIZE (-Os)** | -Os | -Os | -Os | **-O2 (CC_OPTIMIZE_FOR_PERFORMANCE)**: our kernel is in the hot path (memmove in syscalls, the drivers); the vendors are on -Os, but with them an RTOS backend takes over the UI; with us the UI = Linux processes |
| THUMB2 | **no (ARM)** | THUMB2=y | THUMB2=y | THUMB2=y | **ENABLE THUMB2_KERNEL**: a denser I-cache (we have 32K I without L2!), all the vendors do it; a rebuild + checking of our loader |
| CMA | no | 64 MiB | present | 16 MiB | not critical (we already have the reserved no-map window 0xDFC00000); CMA will be useful for the JPEG/XH2D buffers — optionally 16 MiB |
| CPU_FREQ | no | ondemand | no | ondemand | DO NOT enable until the OC assistant settles the clock question (we have a fixed 400 MHz) |
| NEON/VFP | y/y (the silicon does not have them [CAM]) | y | y | y | harmless; do not touch |
| JUMP_LABEL | no | (absent in 4.4) | — | — | enable: a cheap win on the hot path (the keys of the network/xmm gateways) |
| ARM_CPU_TOPOLOGY | no | no | — | — | enable (SMP balancing of the A7 cores) |
| DEBUG_KERNEL/DEBUG_FS | no | DEBUG_LL=y etc. | — | — | keep disabled (we already have it so) — ok |
| HIGHMEM | y | y | y | y | ok as is |

**Summary of §5:** five config lines: `CONFIG_PREEMPT=y`, `CONFIG_HZ=250`, `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y`, `CONFIG_THUMB2_KERNEL=y`, `CONFIG_JUMP_LABEL=y` (+ optional `CONFIG_ARM_CPU_TOPOLOGY=y`). Risk level: PREEMPT/HZ/-O2 — trivial; THUMB2 — requires a rebuild and a retest of the loader [CODE]. The expected effect on the X desktop's responsiveness: noticeable (latency scheduling + icache), but not a multiple; the main multiple effect is given by §1 [HYP].

---

## §6. How the "related" vendors make the UI smooth on the same SoC

**The trees checked (locally):**

1. **Ricoh GR III / GR IV (M10V — the same SoC class, the GPL release `ricoh-imaging_oss`)**:
   - GR III: the kernel "linux-kernel-1.21.2" = **linux 4.4.15** (Makefile: VERSION=4 PATCHLEVEL=4 SUBLEVEL=15, NAME="Blurry Fish Butt") with the config `milbeaut_ricoh_defconfig` (PREEMPT, THUMB2, NO_HZ_FULL, CMA 16M, cpufreq ondemand) [SDK].
   - GR IV: linux-5.15.182 [SDK `ricoh-imaging_oss\GRIV_121\linux-5.15.182`].
   - **The display driver is THE SAME `disp8m-fb.c` as in the Socionext BSP**, with three framebuffers: MAIN=YVYU (the live picture), **OSD0/OSD1 = ARGB8888/XRGB8888** [SDK GRIII_221 ...\drivers\video\fbdev\socionext\disp8m-fb.c:92-107]. There is no GPU driver in the GPL part (drivers: block clk i2c mailbox mmc pinctrl pwm reset sniipcu spi tty usb video).
   - Conclusion: **the GR III draws its smooth UI right into the RGBA8888 OSD layer over the YVYU live layer** — exactly the scheme of §1, without an X server and without conversions [CODE/SDK]. The antialiased fonts/icons — either the RTOS part with GEVG (closed), or pre-rendering; this does not affect the speed of the RGBA scan-out.
2. **GoPro HERO7/GP2 (linux 4.19.124, M10V)**: `milbeaut_m10v_defconfig` — PREEMPT, THUMB2, NO_HZ_FULL_ALL, CMA [SDK hypoxic_GP2-linux-4.19.124\arch\arm\configs\]. The tree `hypoxic_gopro-HERO7` is the kernel; the GoPro UI is a closed userspace, but the kernel configuration confirms: a preemptive kernel + THUMB2 + NO_HZ_FULL = low latencies [SDK].
3. **An M10V product with Qt (m10v_mono\app\m10v_HDMI_UI)**: **Qt Embedded (QWSServer, Qt4/5-embedded) over the framebuffer**, the application qte-fthdmi, the toolchain Poky 2.2 cortexa7-poky-linux-gnueabi; QWSServer::setBackground(transparent) — the UI lies as a transparent layer over the video layer [SDK app\m10v_HDMI_UI\main.cpp:10-13]. That is, in the vendor Linux product the UI = **Qt/Embedded right on the fb, without X11**.
4. **killsmm_m10v_qt_host_controller / m10v_multimedia_server**: Qt5 controller applications (widget.cpp/main.cpp, zmq/http) on the M10V [SDK]; the multimedia server receives video streams from the RTOS and serves RTSP — the UI stack does not use X11 [SDK README].
5. **zhaoo_m10v**: a workstation for customizing the firmware of the GR III/IIIx/GR IV (a web generator of film simulations) — it confirms a living ecosystem of mods on the same cameras, but does not disclose the UI stack [SDK README].

**What to copy (in descending order of usefulness):**
- The GR III/disp8m scheme: **ARGB8888 OSD layers + MAIN YVYU + pan_display/vsync-flip** — this is already §1.
- Qt/Embedded (or simply SDL/a direct fb) instead of Xvfb+X11 for our "instrument-panel" UI — the X11 stack (Xvfb 21% CPU + WebKit 56%) can be left for the web, while the menus/indicators are drawn directly into the OSD layer.
- The kernel options from §5 (all the vendors have PREEMPT+THUMB2).
- Resolution: the GR III screen is 1037k px (3" 920k) — comparable to our 720x480=345k px; their smoothness comes not from a smaller pixel count but from the absence of conversions and from hardware blending of the layers.

**Public sources (web):** a search query about the SMAPH/Milbeaut GPU returned a rate limit; publicly known [HYP, from general knowledge]: SMAPH is an OpenVG 1.1 2D-GPU IP of Fujitsu/Socionext, included in the Milbeaut MB86S3xx (automotive/cameras); exact URLs were not obtained because of the search limit. The internal evidence (the OpenVG function tables in EG, the emulator, the IRQ names) is sufficient and primary.

---

## §7. The summary table of accelerators and the plan of the first steps

### 7.1. The rating of the accelerators

| # | Accelerator | Where the proof is | What to change in our Linux (file/function) | Expected gain | Work | Risk |
|---|---|---|---|---|---|---|
| 1 | **RGBA8888 scan-out of OSD0** (GRIDT.IFMT=0 + GRIPO BGRA + stride) | [SDK] im_disp.h:278, disp8m-fb.c:357-384, Ricoh GRIII disp8m-fb.c:92-107; our registers match | `линукс\...\src\lcd_sequence.txt`: poke 0x20146200 = 0x00030000 (was 0x00030001), poke 0x20146210 = 0x03000102 (was 0x02000301), poke 0x20146500 = 0x00000B40 (was 0x5A0); neutralize GRY2R 0x20146840-48 (identity or off); Go: replace `lcdEncode`/`copyLCDRect` in `lcd_pixels.go`/`xdesktop_linux.go` with copying of rows | **−40–50% CPU** (the conversion+scaling disappear); copying 1.38 MB/frame = ~3.5 ms | 1 day | low: an IPO byte-order mismatch is fixed by 4 combinations; leave the GRASA/alpha plane valid |
| 2 | **Xvfb right into the scan-out** (fbdir→mmap, copying only the dirty rows) | [CODE] xdesktop_linux.go: openXFrame/render already reads Xvfb_screen0 and tracks dirty regions | `xdesktop_linux.go`: render() — instead of lcdEncode write memcpy of the rows into the mmap 0xDFC00000 (already opened in lcd_linux.go:134); the Xvfb format 32bpp BGRA = IPO 0x03000102 | included in #1; Xvfb copying ≤1-2% CPU | 1 day | low |
| 3 | **The kernel: PREEMPT+HZ250+O2(+THUMB2)** | [SDK] all 3 vendor defconfigs (§5) | `release\kernel.config` 5 options, a rebuild r99 | smoothness of scheduling; with THUMB2 — an extra I-cache | 0.5 days (1 day with THUMB2) | low/medium (THUMB2 — a retest of the loader) |
| 4 | **Hardware OSD sprites (10 regions) + blinking** (GRISIZE[10]/GRSA[i]/GRDSTA[i]/GRAREN/GRBLINK) | [SDK] __jdsdisp_grch.h:365-402, im_disp.h:85-86, 2326-2337 | menu_render_linux.go: icons/clock/battery — separate sprites; update GRSA[i] only of the changed ones; the position — GRDSTA[i] | a redraw instead of a full frame — single-digit ms; cursor blinking free | 2-4 days | medium (the blending order of the regions needs clarifying) |
| 5 | **OSD1 = the second GR layer (0x20147000)** | [SDK] im_disp.c:2108-2113 GRCH[0..1], disp8m D8MFB_OSD1 | a separate layer (e.g., a semi-transparent overlay via GRALP) over live video | layer blending in hardware | 1-2 days | medium |
| 6 | **Hardware bilinear scaling GR/L** (GRRSZ0-3/LRSZ0-3, GRSCCTL) | [SDK] im_disp.h:557-559, __jdsdisp_grch.h:269-316 | previews/thumbnails and window scaling — write M/N + GRSCCTL.SCEN | scaling without the CPU | 2 days | medium (M/N quality) |
| 7 | **The GEVG GPU (SMAPH-F, OpenVG)** — text/vector/blit | [CODE] z50-openvg-egl-entry-table.txt, nikon-z50-gpu.h (a full command model) | a new driver: the command channels op2/4/6 + GEVG_GP(97); the doorbell MMIO — **not found**, look for it by a probe | −30–60% CPU of the UI renderer (potential) | 2–4 weeks | high until the doorbell, then low |
| 8 | **HDMAC fill / XDMAC memcpy** | [SDK] dd_hdmac.h:270-347 (fd/fs), milbeaut-xdmac.c:364-369 | /dev/dmaengine or our own char-dev; background filling, moving rectangles | small; the CPU is freed | 2-3 days | medium (addresses/clocks not fixed) |
| 9 | **XH2D: 2D blit/fill/downsample/histogram** | [SDK] im_xch.h:44-95, 306-410 | thumbnails, fills, a brightness histogram | medium | 2-3 days after the base is found | medium |
| 10 | **The JPEG codec** (decoding with downsampling) | [SDK] im_jpeg.h:618-829 | photo viewing/previews in the UI | JPEG decoding in ms instead of seconds | 3-5 days | low/medium |
| 11 | **MXIC QoS** — the priority of the display port | [SDK] im_mxic.h:1056-1175 | remove jitter under DMA load | indirect | 1 day | medium |

### 7.2. The first three actions (the minimal path to "it flies")

1. **The RGBA scan-out probe (a day):** in the r99 set change the 3 pokes in `lcd_sequence.txt` (0x20146200=0x00030000, 0x20146210=0x03000102, 0x20146500=0x00000B40), fill a test RGBA picture into 0xDFC00000 (we can already do that), look at the screen. If the channel colors are mixed up — iterate over the IPO permutations (the semantics per the SDK: IPO1..IPO4 = the number of the component in the byte 0..3; the field zeros are written into their positions IPO2→bits 9:8, IPO3→bits 17:16, IPO4→bits 25:24, as in the disp8m sample 0x03000102). If the screen is empty — try IFMT=2 (RGBA4444) as a checkpoint and compare with the EG value 0x30006 (IFMT=6) — compile a table of the real IFMT codes of the M-10V.
2. **Skip the conversion in Go (a day):** `lcd_pixels.go`: lcdEncode → direct copying; `xdesktop_linux.go`: render() copies the dirty rows of Xvfb (BGRA) into the mmap. Measure top: the expectation — "init" 41% → <5%.
3. **Kernel r99 (0.5-1 day):** the 5 options from §5; a rebuild; compare the JWM/WebKit responsiveness subjectively + an hz-perf measurement (PB assistant probes).

### 7.3. What was NOT found (an honest list)

- **GEVG in the RTOS SDK**: there are no headers/libraries/a driver anywhere in `m10v_ca7_rtos` (MILB_API\include\*.h, MILB_Header\include\*.h, fj\**\*, basefw\ip\, the clock lists of top.c were checked) nor in `m10v_mono` (drivers without gpu/) [SDK]. The usable pieces from the SDK: the display (§1), XH2D, JPEG, DMA — everything above.
- **The MMIO doorbell of the GPU** — not in the emulator, not in the evidence; see §2.3 item 1.
- **Hardware rotation** in JDS DISP — not found (__jdsdisp_dcore.h, __jdsdisp_grch.h, im_disp.h were checked — no rot fields; disp8m too) [SDK]; the rotation is done by GEVG (a 3x3 matrix) or the CPU.
- **The MPO/PSPR/SFLT/LLI/TM drivers in the SDK** — not found; the identification in §4.4 is partly by IRQ names and general reasoning [HYP].
- **The H.264 decoder in the SDK** — only the enc part of the API is confirmed in our trees; the decoder is probably in the closed media libraries of EG [HYP].

*End of the HW report. The folder with the materials: `<workspace>\isledovania\2026-12-04-perf-overclock\hw-accel\`.*

## Provenance

- `<workspace>` — the research workspace [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.md) (not included in the repository).
