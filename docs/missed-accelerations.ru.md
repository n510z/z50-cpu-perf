# Упущенные ускорения: что в SoC может снять работу с CPU

[English version](missed-accelerations.md)

Часть репозитория **z50-cpu-perf** · Результат серии исследований от 2026-12-04 (под-исследование HW + сводная проверка).

Контекст: система CPU-bound — в простое занято ~205 % из 200 % двух ядер; весь путь UI — программная конвертация BGRA→YYUV в буфер скан-аута `0xDFC00000`. Классы: **[CAM]** камера, **[STATIC]** статика/наш код, **[SDK]** вендорский исходник (путь+строка), **[HYP]** гипотеза/оценка, **[PLANNED]** запланировано, не сделано. Полная таблица — в [README](../README.ru.md).

## 0. Главная находка

Дисплейный движок JDS DISP умеет сканировать **RGBA8888 напрямую** (GRIDT.IFMT=0), плюс RGB565; вендорский OSD рисуется именно в RGBA-слое, YYUV держит только для живой картинки [SDK]. Наш конвейер RGBA→YYUV на CPU **не нужен** — но вместо нового комплекта достаточно одной существующей команды: `write /run/lcd-mode rgba bars` ([lcd_diagnostic_linux.go](https://github.com/n510z/z50-linux/blob/main/lcd_diagnostic_linux.go), строки 85-101; значения `0x30000`, IPO `0x03000102`, stride 2880; есть и `rgb565`: `0x30003`, `0x03020100`, 1440). Результат этой команды на железе **не зафиксирован** — самый дешёвый из ещё не сделанных опытов [PLANNED]. Если цвета неверные — нейтрализовать матрицу GRY2R (`0x20146840-48`).

## 1. Рейтинг ускорителей (выигрыш / труд / риск)

Ожидаемые выигрыши во всей таблице — оценки, не измерения на камере.

| # | Ускоритель | Доказательство | Ожидаемый выигрыш | Статус |
|---|---|---|---|---|
| 1 | **Скан-аут RGBA8888** (GRIDT `0x20146200`: IFMT=0; GRIPO `0x20146210`; GRSA0 `0x20146440`; stride `0x20146500`) | [SDK] `im_disp.h:278-284`, Ricoh GR III `disp8m-fb.c:92-107,357-384`; наши регистры совпадают 1-в-1 | **−40-50 % CPU** (конверсия+копирование исчезают; копия 1,38 МБ/кадр ≈ 3,5 мс) | команда `lcd-mode rgba` уже в наборе, исход не мерялся [PLANNED] |
| 2 | **Xvfb прямо в скан-аут** (fbdir→mmap, копировать только dirty-строки) | [STATIC] `xdesktop_linux.go` уже трекает dirty | входит в №1 (≤1-2 % CPU) | кандидат C1 — уже в дереве z50-linux (см. [ui-speedup-candidates](ui-speedup-candidates.ru.md)) |
| 3 | **10 аппаратных спрайтов OSD + мигание курсора** (GRISIZE/GRSA/GRASA/GRDSTA `0x20146580+`, GRAREN `0x201465C0`, GRBLINK `0x201465E0`) | [SDK] `__jdsdisp_grch.h:365-402` | перерисовка спрайта вместо полного кадра — единицы мс; мигание — железо | не начато [PLANNED] |
| 4 | **Аппаратный билинейный скейлинг** (LRSZ/GRRSZ `0x20146810-1C`, GRSCCTL `0x20146214`) | [SDK] `im_disp.h:557-559` | скейл/превью без CPU | не начато [PLANNED] |
| 5 | **CSC Y2R/R2Y** (GRY2R `0x20146840`; R2Y `0x20145490`, Y2R `0x201454F0`; YCAL/CBCAL/CRCAL) | [SDK] `__jdsdisp_dcore.h:400-468` | цветопреобразование без CPU | не начато [PLANNED] |
| 6 | **GEVG GPU (SMAPH-F, OpenVG 1.1)**: в EG 111 функций vg\* + 9 vgu\* + 49 egl\*; IRQ 97/98/99; формат команд полностью известен ([`emulator\emulator\qemu\nikon-z50-gpu.h`](https://github.com/n510z/z50-qemu-emulator/blob/main/workspace-2026-12-16/emulator/qemu/nikon-z50-gpu.h)) | [STATIC] таблицы входов `evidence/z50-openvg-egl-entry-table.txt` | −30-60 % CPU UI-рендера [HYP] | **тупик, пока не найден doorbell (MMIO-запуск)** — главный пробел; в RTOS SDK GPU нет вовсе; в m10v_mono нет drivers/gpu |
| 7 | **XH2D — аппаратный 2D-блиттер**: MD_COPY, MD_FILL (fixed-dest заливка), даунсэмпл 1/2..3/4, **аппаратная гистограмма** | [SDK] `im_xch.h:44-95,306-410` | thumbnails/заливки/гистограмма без CPU | база на Z50 не найдена; работа 2-3 дня после нахождения |
| 8 | **JPEG-кодек**: энкодер+декодер, Set_Quality, **Set_Down_Sampling_Rate** (декод с уменьшением — мгновенные превью) | [SDK] `im_jpeg.h:618-829`; IRQ 73/74 | JPEG-декод: секунды софтом на A7@400 без NEON → миллисекунды железом [HYP] | блок на Z50 не найден (IRQ в таблице) |
| 9 | **H.264-декодер** `0x24070000`: IRQ 110 (нумерация прошивки; в таблице имён — H264/78, разные нумерации), обработчик `0x102bed12` читает `0x24070c28` | [STATIC] + [SDK] `fj\movie\h264\src\h264_decode.c` — **декодер в SDK есть** (поправка сводной проверки: в отчёте под-исследования HW была ошибка) | декод видео без CPU; кадр кладётся в L-слой YYUV = LIDT=0 | см. репозиторий [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.ru.md) (энкодер и бюджет) |
| 10 | **DMA**: XDMAC умеет mem-to-mem из коробки (`milbeaut-xdmac.c:364-369`); HDMAC — fixed-dest заливка (`dd_hdmac.h:270-347`) | [SDK] | фоновые копии/заливки без тактов CPU | адреса XDMAC/HDMAC на Z50 не подтверждены пробой |
| 11 | **MXIC QoS** — приоритеты портов арбитра шины (`im_mxic.h:1056-1175`) | [SDK] | меньше джиттера UI при DMA-нагрузке | не начато [PLANNED] |
| 12 | **42 аппаратные рамки лиц** (FFDSTA `0x20145800+`, FFDISPEN) | [SDK] `__jdsdisp_dcore.h:667-726` | отладочные оверлеи/прямоугольники бесплатно | не начато [PLANNED] |

Файлы [`emulator\emulator\qemu\nikon-z50-gpu.h`](https://github.com/n510z/z50-qemu-emulator/blob/main/workspace-2026-12-16/emulator/qemu/nikon-z50-gpu.h) и `evidence/z50-openvg-egl-entry-table.txt` — из рабочего окружения проекта (эмулятор и таблицы реверса); в репозиторий z50-cpu-perf они не входят.

## 2. Ядро: что делают вендоры, а мы нет

| Опция | Наш r98 | Socionext 4.4.15 | GoPro GP2 4.19 | Ricoh GR III |
|---|---|---|---|---|
| PREEMPT | **PREEMPT_NONE** | y | y | y |
| HZ | **100** | 100 | NO_HZ_FULL | NO_HZ_FULL |
| Оптимизация | **-Os** | -Os | -Os | -Os |
| THUMB2 | **нет** | y | y | y |

Рекомендация [PLANNED] (конфиг ещё не менялся): `CONFIG_PREEMPT=y`, `CONFIG_HZ=250`, `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y`, `CONFIG_THUMB2_KERNEL=y` (отдельным шагом — пересборка + ретест лоадера), `CONFIG_JUMP_LABEL=y`; плюс `CONFIG_NEON=n` (см. [fpu-neon-absence](fpu-neon-absence.ru.md)) и `CONFIG_PERF_EVENTS=y` (PMU считает — `BY_PMU=4000`). Подробности сборки — репозиторий [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.ru.md).

## 3. Как «родственные» камеры решают ту же задачу [SDK]

- **Ricoh GR III** (M10V, GPL-выкладка): ядро 4.4.15 `milbeaut_ricoh_defconfig` (PREEMPT+THUMB2+NO_HZ_FULL); дисплей — тот же `disp8m-fb.c`: MAIN=YVYU (живьё), OSD0/OSD1 = ARGB8888/XRGB8888. **UI рисуется прямо в RGBA-слой поверх видео, без X11 и без конверсий.** GR IV — linux 5.15.182.
- **GoPro HERO7/GP2** (linux 4.19.124, M10V): PREEMPT + THUMB2 + NO_HZ_FULL_ALL в `milbeaut_m10v_defconfig`.
- Вендорский продукт на M10V с UI: **Qt/Embedded (QWSServer) поверх фреймбуфера** (`m10v_HDMI_UI`, `main.cpp:10-13`) — как обойтись без X11.
- У GR III экран крупнее нашего, а плавность — не от пикселей: от отсутствия конверсий и железного блендинга слоёв.

## 4. Честный список «не найдено»

- **GEVG в RTOS SDK**: заголовков/драйвера нет нигде (`MILB_API\include`, `MILB_Header`, `fj\`, `basefw\ip\`, списки клоков `top.c`); в `m10v_mono` нет `drivers/gpu`. Драйвер — только наши наработки из EG.
- **MMIO doorbell GPU** — не найден (главный пробел; без него блок мёртв).
- **Аппаратное вращение** в JDS DISP — не найдено (rot-полей нет ни в SDK, ни в disp8m); вращение делает GEVG или CPU.
- Драйверы **MPO (86) / PSPR (88) / SFLT (92) / LLI (95) / TM (83)** в SDK не найдены — идентификация по IRQ-именам [HYP].

## 5. Порядок действий (минимальный путь к «летает») [PLANNED]

1. Проба RGBA-скан-аута (1 команда + перезагрузка; если цвета неверные — 4 перестановки IPO).
2. Пропустить конверсию в Go — кандидаты C1/C2 уже входят в дерево z50-linux.
3. Ядро r99: 5 опций из §2.
4. Дальше: спрайты OSD → второй GR-слой (OSD1 `0x20147000`) → скейлинг → GEVG (после doorbell) → XH2D/JPEG/DMA.

## 6. Первоисточники

- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\hw-accel\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/hw-accel/REPORT-RU.md) — полный отчёт с адресами и строками.
