# UI speed-up candidates: the patch for z50-linux (C3, C4)

[Русская версия](README.ru.md)

The folder holds the patch for the sibling repository **z50-linux** with the two UI speed-up candidates that are not yet in its tree (C3 and C4), and the historical diff in which all four candidates were proposed (C1-C4). Research series of 2026-12-04. Full source files are not kept here: the Go tree of the kit belongs to the [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.md) repo. The analysis of the problems and the effect estimates are in [docs/ui-speedup-candidates](../../docs/ui-speedup-candidates.md).

## Files

| File | What it is |
|---|---|
| [`ui-candidates.patch`](ui-candidates.patch) | one unified diff with candidates **C3 + C4** and a new unit test against the main tree of z50-linux; applied with `patch -p1` in the root of z50-linux. 4494 B, sha256 `957530ad2540d8f8f831c0a38760313d4ffec3d80a90efb840ecc7803f08b625` |
| [`r98-ui-candidates.diff`](r98-ui-candidates.diff) | historical record of the proposal of 2026-12-04: all four candidates (C1-C4) and tests against the sources of the linux-r98-responsive kit (`a/src/...` → `b/src/...`, applied as `patch -p1` from the folder holding `src/`). 13,160 B, sha256 `84863c0e78d0f05ed6ce8966b810cf79ac8e09ab41c02df348684f50483687a6`. It does not need to be applied to the current z50-linux tree: C1/C2 are already there, C3/C4 are in [`ui-candidates.patch`](ui-candidates.patch) |

## How to apply the patch

```
cd z50-linux
sha256sum journal_linux.go lcd_linux.go
patch -p1 --dry-run < ../z50-cpu-perf/tools/ui-candidates/ui-candidates.patch
patch -p1 < ../z50-cpu-perf/tools/ui-candidates/ui-candidates.patch
```

The two `sha256sum` commands must show the base the patch was built from (state of the z50-linux tree on 2026-12-05):

| File | sha256 before the patch (base) | sha256 after the patch |
|---|---|---|
| `journal_linux.go` | `3f897506c64556a7bb28a184018e9411dfc6599658c52aa92360fc424ed2cfca` | `f928cacd7576838899a59f8772469b7ea7945f1c4699aab7b9623872e7a48c99` |
| `lcd_linux.go` | `5ff63c764c2fb393004ac921578c20c458998461605e2320af9f96243172d4b8` | `709c7102aa6f2f679109a38ecad869a9623273e8b7e9ff42991cd8f99e4f7579` |
| `lcd_pokedelay_test.go` | (no file) | `101f14a920ebe7691b021c2bb16e78c198aa54eaf386da960a5451023b752040` |

If the hashes differ, the z50-linux tree has changed since 2026-12-05: apply with care (`patch` reports line offsets and mismatches). Undo: `patch -R -E -p1 < ui-candidates.patch` (the `-E` option removes the emptied test file). `git apply` in the root of z50-linux works too; undo with `git apply -R`.

Line endings: the files of the z50-linux tree and the patch use LF. Verified 2026-12-05 (GNU patch 2.7.6, git 2.53): on LF files `patch` gives a byte-exact result and `git apply` applies; in a CRLF checkout (Windows, `core.autocrlf=true`) `git apply` keeps CRLF, while GNU `patch` applies the patch but rewrites both changed files with LF (same content; `patch -p1 --binary` keeps CRLF).

After applying, build as usual ([z50-linux, docs/build](https://github.com/n510z/z50-linux/blob/main/docs/build.md)).

## What each candidate changes

| Candidate | File | What it does | Effect (estimate) [HYP] |
|---|---|---|---|
| **C1** | `xdesktop_linux.go` | X-frame scan without a full RGBA mirror: changed rows are encoded straight from Xvfb BGRA (`encodeXRows`); `f.rgba` lives only under the cursor (`syncXCursor`) | −8-15 ms of recolouring per full frame |
| **C2** | `lcd_pixels.go`, `menu_render_linux.go` (+ test `lcd_pixels_pair_test.go`) | paired integer encoder `lcdYCbCrPair` — bit-exact with `image/color.RGBToYCbCr` (golden test, 200,000 random pairs); `encodeXRows` — direct BGRA→YYUV skipping repeated pairs | encoding 30-43 → 10-15 ms; full frame ~40 → ~25-30 ms |
| **C3** | `journal_linux.go` | after `init.enter` the printk console drops to level 4 (`syscall.Klogctl`): every printed kernel line is a synchronous sector write of the log to the card, contending with the reads of the desktop layers. Warnings and errors still print; the bootargs key `z50.loud` restores the bootargs loglevel | −1.5-3.5 s of kernel time + removes contention with layer reads |
| **C4** | `lcd_linux.go` (+ test `lcd_pokedelay_test.go`) | the pause after each register write of the LCD replay (1082 writes) comes from bootargs `z50.pokedelay_us=N` instead of a fixed 2 ms: default 2000 µs (the previous behaviour), minimum 100, never above the default. The test checks the argument parsing (6 cases) | up to −1.9 s of replay at `z50.pokedelay_us=300` |

**C1 and C2 are already in the z50-linux tree** (file comparison of 2026-12-05): `menu_render_linux.go` and `lcd_pixels_pair_test.go` are byte-identical to the proposed versions, `lcd_pixels.go` differs by one word in a comment, and `xdesktop_linux.go` carries the same changes developed further (incremental row scanning with a time budget, `syncXCursor` reading `f.previous`, the video plane server). That is why they are not part of `ui-candidates.patch`: a patch with the older versions of these files would roll back newer edits.

**C3 and C4 are missing from the tree** — they are what `ui-candidates.patch` contains.

## Enabling after the rebuild (bootargs in the kit's `release/board.dts`)

- `z50.pokedelay_us=300` — faster LCD replay (watch `lcd.scanout-ready`; on failure return to 2000);
- `z50.loud` — bring back the verbose printk console to the card.

C3 acts right after the rebuild; C4 is tuned by these bootargs without another rebuild.

## What is verified

- **2026-12-04**, sources of the linux-r98-responsive kit with all four candidates: host tests of the whole application — **10 tests out of 10 PASS**; cross-build `GOOS=linux GOARCH=arm GOARM=7,softfloat CGO_ENABLED=0` — ok; ELF ARMv7 soft-float (flags `0x5000002`, hard-float bit `0x400` cleared). Host measurement: full "swap+encode" frame 1.92 → 1.14 ms (×1.7) — for ratios, not absolute values.
- **2026-12-05**, the current z50-linux tree: the patch applies byte-exactly (GNU patch and git apply), the undo restores the original files; the added code in isolation passes `go vet` and the build for `linux/arm`, `GOARM=7,softfloat` (Go 1.24.4); the C4 unit test passes on the host and fails when the clamps are removed from the function (so the test really checks something). A full build of the z50-linux package could not be done on this host: only the trimmed SDK of the project is available, without `net/http`, `image/jpeg`, `crypto/sha1`, `crypto/pbkdf2` and `encoding/hex` needed by other files of the tree (the tree without the patch fails to build for the same reason). The full cross-build after applying the patch has to be done with the full toolchain, as described in docs/build of the z50-linux repo.
- **On the camera** the candidates were not measured: no hardware results are recorded.

## Status legend

| Tag | Meaning |
|---|---|
| **[HYP]** | estimate, not measured |

The full legend of the repo is in the [README](../../README.md).

## Provenance

- workspace: [`isledovania/2026-12-04-perf-overclock/ui-perf/candidates`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/candidates) — the candidate files C1-C4, `r98-ui-candidates.diff` (a copy is in this folder) and the instruction `APPLY.txt` of 2026-12-04; replaced by this README.
- workspace: [`app`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/app) — the tree on which the host tests (10 of 10) and the cross-build were run on 2026-12-04.
- `ui-candidates.patch` was assembled on 2026-12-05 from the files of the z50-linux tree (base: the hashes above) and the C3/C4 parts of the `r98-ui-candidates.diff` diff.
