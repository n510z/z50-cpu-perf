# HW-ускорения EXPEED 6 (Milbeaut M-10V) для нашего Linux на Nikon Z50

[English version](hw-accel-report.md)

> Архивный документ. Первоисточник: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\hw-accel\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/hw-accel/REPORT-RU.md), 2026-12-04.


**Дата:** 2026-12-04. **Автор:** саб-агент HW (направление "hardware accelerations").
**Вопрос владельца:** есть ли в `<workspace>\mv10\sources\m10v_ca7_rtos` и `m10v_mono` (и у "родственных" камер на том же SoC) ускорители, которые снимут работу с CPU, чтобы UI летал?

**Статус наших CPU сегодня [CAM/project context]:** 2 x Cortex-A7 @400 МГц, без NEON/FPU, ~205% из 200% занято (WebKit 56%, Go-инит 41%, Xvfb 21%, thunar 18%); весь путь UI — программная конвертация RGBA→YYUV в буфер скан-аута 0xDFC00000.

**Главный вывод (спойлер):** дисплейный движок JDS DISP умеет сканировать **RGBA8888 напрямую** (GRIDT.IFMT=0), имеет аппаратный **билинейный скейлинг**, аппаратное **альфа-смешение**, **10 аппаратных спрайтов-областей OSD** с отдельными адресами/позициями/миганием, аппаратный **CSC (Y2R/R2Y)**, гамма/яркостные таблицы. Вендорская прошивка свой UI (OSD) рисует именно в RGBA8888-слое, а YYUV держит только для "живой" картинки (L-слейр). То есть наш конвейер RGBA→YYUV на CPU — **не нужен**: Xvfb/Go-рендер могут отдавать RGBA в дисплей как есть. Плюс в SoC есть GEVG (2D-вектор GPU), HDMAC/XDMAC/IDMAC (DMA), JPEG/H.264 кодеки — всё со следами вендорского кода.

**Правило пометок:** [CAM] измерения/логи камеры; [CODE] наша прошивка/декомпиляция/конфиг; [SDK] вендорский/сторонний исходник (путь+строка); [WEB] веб (URL); [HYP] гипотеза/оценка.

---

## §1. Дисплейный движок JDS DISP как ускоритель

### 1.1. Полный список входных пиксельных форматов слоёв (из вендорских заголовков)

Источник значений: `<workspace>\mv10\sources\m10v_ca7_rtos\target\cpu_tkernel\basefw\MILB_API\include\im_disp.h` [SDK].

**L-слой (LIDT, "live" слой — видео/фото под OSD)** — строки 116–125 [SDK]:
| IFMT | Формат | Байт/пикс (эфф.) |
|---|---|---|
| 0 | YCbCr422 RP 8bit (YYUV, наш текущий) | 2.0 |
| 1 | YCbCr422 RP 12bit pack | 1.5 |
| 2 | YCbCr422 RP 16bit | 2.0 |
| 3 | YCbCr422 RP 10bit pack | ~1.25 |
| 4 | YCbCr420 RP 8bit | 1.5 |
| 7 | YCbCr420 RP 10bit pack | ~1.9 |
| 8 | General 8bit | 1.0 |
| 10 | General 16bit | 2.0 |
| 11 | General 10bit | 2.0 |
| 27 | General 10bit x2 | 2.5 |

**GR-слой (GRIDT, графический/OSD-слой)** — строки 278–284 [SDK]:
| IFMT | Формат | Примечание |
|---|---|---|
| 0 | **RGBA8888** | то, чем рисует вендорский OSD [SDK, im_disp.h:5636] |
| 1 | YCbCr422 | цветной слой с IPO-порядком CB,Y0,CR,Y1 |
| 2 | RGBA4444 | 2 байта/пикс |
| 3 | RGB565 (и вариант YCC422_A4) | 2 байта/пикс |
| 4 | RGBA5551 (и вариант YCC422_A8) | 2 байта/пикс |

**Ответ на ключевой вопрос §1: ДА, ARGB8888/XRGB8888 и RGB565 сканируются из памяти напрямую.** RGBA8888 (IFMT=0) и RGB565 (IFMT=3) — штатные форматы GR-слоя; порядок байт настраивается GRIPO.IPO1..IPO4 (D_IM_DISP_IPO_RGBA8888_R/G/B/A = 0/1/2/3, im_disp.h:291–294 [SDK]). Порядок каналов (BGRA vs RGBA) выбирается перестановкой IPO. Значит:
- Xvfb можно разместить прямо в DDR как RGBA8888 (или RGB565 для экономии памяти/полосы) и указать адрес в GRSA0 — **конвертация RGBA→YYUV на CPU исчезает полностью**.
- Наш Go-рендер пишет RGBA в память — дисплей сам читает.
- Отдельный 8-битный альфа-канал слоя (GRASA[i]) остаётся доступен и с RGBA8888 (как отдельная плоскость, GRSA0[0..3] — 4 адреса плоскостей [SDK, im_disp.h:2331]).

**Несоответствие, которое надо просто проверить на железе:** известный нам живой регистр OSD0 0x20146200 = 0x30006 [CAM/context]. В кодировке этого SDK младшие 3 бита = IFMT → 6, а в списке GRIDT максимум 4; NBT (бит 4:3, формат блока-fetch 128/256/512 байт, im_disp.h:129–131) и CACHE (бит 19:16 = 3). Вероятно [HYP], кодировка IFMT на M-10V чуть шире, чем в этом SDK-старье (JDSDISP3A, заголовок датирован 2015), и 6 = YCC422+A8-вариант из семейства {3,4}. Проба №1 (см. §7): записать 0x30000 (IFMT=0 = RGBA8888, тот же CACHE) и 0x30003 (RGB565) и посмотреть скан-аут.

### 1.2. Что ещё умеет дисплейный движок (всё со смещениями регистров, применимыми к Z50)

Базовые адреса на Z50: макро DCORE = 0x20145000 (IFS 0x20145100, POLSEL 0x20145300, DOMD 0x20145400, тайминги 0x20145308..38) [CAM/context]; GRCH (OSD0) = 0x20146000 (GRIDT 0x20146200, GRSA0 0x20146440, strides 0x20146500/40, GRASA 0x20146C00) [CAM/context]. В SDK те же регистры с базой "2890_XXXX" — смещения совпадают с нашими наблюдениями 1-в-1 (IFS +0x100, POLSEL +0x300, DOMD +0x400, GRIDT +0x200, GRSA0 +0x440, GRISA +0x400, GRDSTA +0x580, GRRSZ +0x810.., GRALP +0x880) — см. `MILB_Header\include\Image\__jdsdisp_dcore.h` (868 строк) и `__jdsdisp_grch.h` (423 строки) [SDK].

| Возможность | Регистры (SDK-имя → адрес на Z50) | Что писать нам | Экономия CPU | Риск |
|---|---|---|---|---|
| Скан-аут RGBA8888 без конверсии | GRIDT (0x20146200): IFMT=0, GRIPO (0x20146210): IPO=0,1,2,3; GRSA0 (0x20146440) = адрес фреймбуфера; GRISA (0x20146400) = WxH; stride 0x20146500 | 1 раз при старте; дальше только переключение GRSA0 (2 записи) на vsync | ~40–50% всего CPU (вся конвертация+копирование исчезает) | Низкий; проверить порядок каналов IPO и поле NBT/CACHE |
| 4-баночная адресация L-слоя (двойная/тройная буферизация без tearing) | LIDT + LADDR[0..3], LIBCTL (IBEN/IBSET), E_IM_DISP_BANK_00/01 [SDK im_disp.h:417] | y/c адреса 4 банков; свап банком на VE-прерывании | отсутствие tearing без копирований | Низкий |
| 10 аппаратных спрайтов OSD | GRISIZE[10] (0x20146400+4i), GRSA0/GRSA[10], GRASA[10] (альфа-плоскость каждого), GRDSTA[10] (позиция DSH/DSV, 0x20146580+4i), GRAREN (маска вкл., 0x201465C0) [SDK __jdsdisp_grch.h:365–393] | иконки/курсор/часы/подсказки как отдельные поверхности; обновлять только изменившийся спрайт | вместо перерисовки всего экрана — копирование 1 спрайта (килобайты) | Низкий/средний |
| Аппаратное мигание (blinking) курсора/иконок | GRBLINK (0x201465E0, 10 таймингов BTIMH/L), GRBINIT/GRBITRG (0x20146600/04), GRBSL (стартовая строка) [SDK __jdsdisp_grch.h:196–266] | тайминги мигания — железо мигает само | CPU вообще не участвует в мигании | Низкий |
| Аппаратный скейлинг L и GR слоёв | LRSZ/GRRSZ0..3 (0x20146810..1C): RSZSL=1 → билинейный [SDK im_disp.h:557–559]; HRSZM/HRSZN, VRSZM/VRSZN (M/N дробный коэффициент), HRSZOF/VRSZOF, HCSTA/VCSTA (crop-старт); GRSCCTL (0x20146214): SCEN/IDSET/IDM | масштаб 1:2 и произвольный M/N без CPU | Xvfb 720x480 → thumbnail/превью без программного скейла | Средний (качество/фазы M/N) |
| Цветопреобразование Y2R/R2Y на слое и на выходе | GRY2R[3] (0x20146840, на GR-слое); R2Y[3] (0x20145490), Y2R[3] (0x201454F0, на выходе DCORE); YCAL/CBCAL/CRCAL (gain/offset Y,Cb,Cr: 0x201454B0/BC/C4) + YCLIP/CBCLIP/CRCLIP [SDK __jdsdisp_dcore.h:400–468] | матрица BT.601/709 любая; яркость/контраст/насыщенность — регистрами | CSC картинки/видео без CPU | Низкий |
| Пост-обработка выхода: гамма + YSAT таблицы | TBLASET (0x20145510: GMEN/GMTAEN/YSATEN/GMTMN/YSATMN); таблицы GTBLA/GTBLB (гамма R,G,B по 33 точки), YSTBLAYT/ACG/BYT/BCG на отдельной странице таблиц (SDK-база 298E_5000–61C1) [SDK __jdsdisp_dcore_tbl.h] | гамма-коррекция дисплея, таблицы на 2 поверхности (gmtmn/ysatmn — переключение) | LUT-эффекты без CPU | Средний (найти страницу таблиц на Z50) |
| Аппаратные "рамки лиц" (42 шт) | FFDSTA[42] (0x20145800+), FFSIZE, FFWIDTH, FFCLR (цвет), FFDISPEN (маска 42 бита), FFDO (MSFF) [SDK __jdsdisp_dcore.h:667–726] | Z50 показывает рамки AF-лиц **самим дисплеем**; для нашего UI — до 42 прямоугольников заданного цвета без единого пикселя на CPU | отладочные оверлеи/рамки бесплатно | Низкий |
| Регион предупреждения яркости (blink overlay) | LYWCTL/ LYW0TH/LYW1TH/LYW0ST (YWEN, YWSL=BRIGHTNESS_SPECIFIED_COLOR, YWMD_BR_RGB) [SDK im_disp.h:5384–5390] | зебра/клиппинг на живом видео | бесплатно | Низкий |
| Фильтр YHLP на L-слое | LYHLPCL/LYHLPK0-3/LYHLPO/LYHLPC (YHLPEN, YHLPMD=HORIZONTAL_SPACE_FILTER, 4 коэффициента K0-3) [SDK im_disp.h:5380–5383] | горизонтальный ресайз/шарп с 4-tap фильтром | скейл фото без CPU | Средний |
| Альфа/блендинг слоёв | GRALP (0x20146880) — константная альфа 8 бит слоя; BLDCTL (0x20145480) — BLD1..BLD4 режимы смешения [SDK __jdsdisp_dcore.h:386–399, 329–336] | прозрачность UI-слоя над видео железом | смешение без CPU | Низкий |
| Вращение | В SDK-дисплее поля вращения НЕ найдены (проверено: __jdsdisp_dcore.h, __jdsdisp_grch.h, im_disp.h — слов rot/rot90 нет) | нет | — | [HYP] возможно есть в GEVG или IPU |
| VSYNC-прерывания | INTE/INTF (0x20145210/14): VE, VE2, LEE, GR0EE/GR1EE, GA0EE/GA1EE, LREE, GR0REE... [SDK __jdsdisp_dcore.h:74–118] | перейти с "таймерного" обновления на VE | меньше лагов/tearing | Низкий |

**Что использует стоковая прошивка EG для своих UI-слоёв:** [CODE/project context] — GpuDriver рендерит OpenVG-команды в буфер(ы) GR-слоёв; L-слой (YYUV) — живьё/фото. SDK-дефолт подтверждает схему: main=L(YCC422_RP_8BIT) + OSD=GR(RGBA8888) [SDK im_disp.h:5366, 5636].

### 1.3. Второй инстанс JDS DISP и выводы наружу

- Два инстанса JDS DISP от 0x20140000: наш LCD — 0x20144000 (DCORE 0x20145000, OSD0 0x20146000) [CAM/context]. Второй инстанс 0x20140000 (с DCORE 0x20141000, OSD 0x20142000) — по проектному контексту обслуживает HDMI/TV-out (IFS: 0=нет, 1=LCD-DPI, 2=HDMI, 3=MIPI, im_disp.h / наши логи [CAM]).
- В SDK блок "LCD/MIPI" = E_IM_DISP_LCD_MIPI "Common block 1" [SDK im_disp.h:353]; есть также HDMI-блок (E_IM_DISP_HDMI) — см. `__jdsdisp_hdmi.h`, `fj/disp/include/hdmi.h`, `fj/disp/src/hdmi.c` [SDK]. Это подтверждает: HDMAC-дисплей и наш LCD — одинаковые механизмы, можно повторить наш ход с RGBA-GR-слоем и на HDMI.

---

## §2. 2D-векторный GPU (GEVG / SMAPH-F / OpenVG)

### 2.1. Что это за блок

- Это **2D-векторный GPU класса OpenVG**, ядро **SMAPH-F** (префикс DMP у расширений). Полный API стоковой прошивки Z50 C2.60: **111 функций vg\* (OpenVG 1.1) + 9 vgu\* + DMP-расширения (vgDrawPathDataDMP, vgImageSubDataYUVsemiplanarDMP, vgCreateImageMultiBufferPointerDMPX и др.) + 49 egl\* (EGL 1.4/1.5, eglGetPlatformDisplayEXT)** [CODE] `<workspace>\mv10\evidence\z50-openvg-egl-entry-table.txt`, `z50-egl-entry-table.txt`. Таблицы в образе 0x11d0e300..ea98, функции в Thumb (0x104e1d71..).
- Прерывания блока: **GEVG_GP (97), GEVG_PPF (98), GEVG_PSC (99)** [CODE] `<workspace>\mv10\evidence\irq-name-table-z50-z6-z30.txt:276-278`. GP = готовность/завершение, PPF/PSC = фазы конвейера (по названиям; точная семантика неизвестна) [HYP].
- **В RTOS-SDK (`m10v_ca7_rtos`) GPU НЕТ ВООБЩЕ**: grep "GEVG|OpenVG|SMAPH|vg_lite" по всем заголовкам `MILB_API\include\*.h` и `MILB_Header\include\*.h` — 0 файлов; в `fj/` тоже нет; в списке клоков `fj/system/src/top.c` IPU есть (50–400 МГц + TME 62.5–500 МГц, топ.с:362-394), GEVG-клока нет [SDK]. Драйвер GPU — это проприетарный мидл-варь выше SDK (в EG он свой: GpuDriver с командными каналами). То есть **из SDK взять готовый драйвер нельзя — только наши наработки из EG**.
- В `m10v_mono` (Linux BSP 4.4.15) каталога `drivers/gpu` нет вовсе (полный список drivers: block clk clocksource dma i2c input mailbox mmc net pci pinctrl reset sniipcu spi tty uio usb video) [SDK]. Вендорский Linux вообще не использовал GPU (см. §6 — Qt/QWS поверх fbdev).

### 2.2. Формат команд и регистров (наш собственный РЕ-модель)

Источник: `<workspace>\emulator\emulator\qemu\nikon-z50-gpu.h` [CODE, read-only] — программная модель, снятая с билдеров команд EG (адреса 0x10486xxx — Z7 C3.80/порт Z50) и сверенная с replay_gpu.py.

**Каналы:** 2 канала (ch0 = управление путями, ch1 = отрисовка). Команда = слово заголовка: `op = hdr&7` (op 2 — загрузка данных пути, бит 0x10000 = координаты; op 4 — запись регистра с байтовой маской, маска в битах 12..15; op 6 — запись подряд n регистров от `hdr>>16`), `n = ((hdr>>3)&255)+1` [CODE].

**Ключевые регистры канала отрисовки (ch1):**
| Рег | Смысл |
|---|---|
| 0x1A4 | **адрес целевой поверхности** (GPU_REG_TARGET) |
| 0x1A2 | **формат цели**: 0x000000 = RGBA8888 (4 Б/пикс); 0x105 = Y+UV-полуплан (вторая плоскость 0x1B5); 0x106 = Y0Y1UV; 0x107 = YCbCr422 упакованный + отдельная альфа-плоскость (альфа 8-бит или упакованная 4-бит, бит 0x1000000) |
| 0x1A3 | размер цели w\|h<<16 |
| 0x1B5 | адрес второй плоскости цели (альфа/UV) |
| 0x155 | адрес текстуры; 0x152: размер tw\|th<<16; 0x156 формат текстуры: 0 RGBA, 0x18 A8, 0x100 RGBA-вариант, 0x105/0x106/0x107 YUV |
| 0x15A | вторая плоскость текстуры |
| 0x10C..0x114 | матрица 3x3 **проективная** (9 коэфф., fixed 1.23.8 f24) |
| 0x184 | режим: 8 = заливка (clear), 2 = текстурированный blit, 14 = blit с модуляцией цветом |
| 0x185 | цвет RGBA (little-endian packed) |
| 0x186 | смешение: 0 = по покрытию (coverage), 1 = по альфе источника |
| 0x1A0 | blend-enum OpenVG2000+n упакован в биты 19:16 + флаги |
| 0xC0/0xC1 | clip-прямоугольник x0/x1, y0/y1 |
| 0x1A6 = 1 | **команда DRAW** (путь по ключу r[0xA6]) |
| 0xA6 | ключ пути для draw |

**Пути (ch0):** reg6=1 — begin; reg0x85 — commit (ключ); хранение в RAM: 0x2 = адрес сегментов, 0x3 = кол-во сегментов + бит 0x10000000 (indirect — данные читаются GPU из памяти), 0x4 = адрес координат, 0x5 = кол-во координат + тип данных в битах 30:31 (int8/int16/int32/float); трансформ 0x41..0x49 (3x3 float32); stroke: 0x5C = width/2, 0x5D = miter extent, 0x65: бит8 = fill/stroke, биты 17:16 cap, 21:20 join, 0x5A — dash; координатный скейл 0x5E/0x5F [CODE].

**GPU умеет рисовать прямо в RGBA8888 и в YCbCr422-цели** — то есть он может рендерить UI и в наш YYUV-буфер скан-аута, и в RGBA-буфер GR-слоя (§1).

### 2.3. Что нужно, чтобы гонять GPU из нашего Linux

1. **Дверной звонок (doorbell) и базовые MMIO-адреса GPU — НЕИЗВЕСТНЫ.** Эмулятор моделирует содержимое каналов, но где в MMIO "kick" (триггер прохода канала) — из имеющихся файлов не видно. Это главный пробел. Путь решения [HYP]: по EG-логам найти запись GpuDriver в MMIO при старте (группа записей в соседних адресах 0x20xxxxxx), либо посмотреть `arm926-ipcu-command-map.txt` (GPU мог управляться из ARM926), либо скан-проба на камере (PB-агент: probes runbook). До нахождения doorbell блок мёртв для нас.
2. **Командные буферы в RAM**: 2 кольца-канала; формат команд полностью известен (§2.2). CPU пишет слова op4/op6 — это ~запись десятков слов на одну фигуру.
3. **Пути**: сегменты+координаты в памяти, indirect-режим (GPU сам читает из RAM по адресу+счётчику).
4. **Когерентность кэша**: ядро не когерентно — перед kick флашить командный буфер, пути, текстуры (dma_sync_single_for_device / __cpuc_flush_dcache_area в яд. 6.1 — cache_maint по MVA). После GEVG_GP — инвалидировать целевой буфер. Обычная практика нашего порта [HYP].
5. **Прерывание GEVG_GP (IRQ 97)**: завести линию в DTS, обработчик + завершение (completion) для синхронного API.
6. **Часы/сброс GPU**: не найдены в SDK (нет GEVG-клока в top.c) [SDK]; вероятно, такт уже включён стоковым бутлоадером/PMC на нашей камере (GPU работал в EG) — проверить, что блок живой (чтение идентификационного регистра), если нет — искать бит в PMC (см. работу OC-агента).
7. **Стек поверх**: написать тонкий OpenVG-подобный слой (fill rect / blit / draw glyphs через paths) под наш Go-рендер; текст — глифы-пути, аппаратное сглаживание у SMAPH встроено (4x supersampling coverage в железе — см. модель).

### 2.4. Оценка выгоды/работ/риска

- **Выгода:** text/иконки/rounded-rect/блит/скейл/альфа уходят с CPU; WebKit-композитинг и JWM-отрисовка становятся дёшевы. Потенциал: минус 30–60% CPU в сценариях UI [HYP].
- **Работы:** 2–4 недели (doorbell — главная неизвестная; потом 1–2 недели драйвер+утилит). **Риск:** средний/высокий до нахождения doorbell; после — низкий (формат команд полностью известен и уже реализован софт-моделью в эмуляторе).
- **Примечание:** с RGBA-скан-аутом из §1 GPU — оптимизация второго эшелона: сначала убираем YYUV-конверсию (день работы), потом GPU.

---

## §3. DMA-контроллеры (HDMAC / XDMAC / IDMAC)

### 3.1. Что есть в SDK/Linux- BSP

- **XDMAC (AXI DMA)** — `drivers/dma/milbeaut-xdmac.c` (2019, Linaro/Socionext, это именно M10V): каналы с регистрами XDTBC/XDSSA/XDDSA/XDSAC/XDDAC/XDDES/XDDPC/XDDSD (смещения 0x10..0x30 внутри канала, M10V_XDACS_XE бит28 — глобальный enable) [SDK, pp. 24-54 of the file]. **`ddev->device_prep_dma_memcpy = milbeaut_xdmac_prep_memcpy; ddev->directions = BIT(DMA_MEM_TO_MEM)|BIT(DMA_DEV_TO_MEM)|BIT(DMA_MEM_TO_DEV)`** [SDK, pp. 364-369]. То есть **mem-to-mem в Linux-драйвере есть из коробки**, ширина шины 1/2/4/8 байт, burst 0x3/0xf (M10V_DEFBS/DEFBL).
- **HDMAC (AHB DMA)** — Linux: `mb8ac0300-hdmac.c` (Linaro 2013, FASP HDMAC, чипы до HDMAC_MAX_CHIPS, autostart) [SDK]; RTOS SDK: `dd_hdmac.h` + `dd_hdmac0.h/dd_hdmac1.h` — 4 канала на контроллер, регистры DMACA (tc/bc/bt/is), DMACB (tw, ms, **fd/fs fixed destination/source**, rs/rd/rc reload) [SDK, dd_hdmac.h:270-347]. **Fixed destination = аппаратный memset/fill** (заливка прямоугольников в framebuffer!), fixed source = раскатка паттерна.
- **IDMAC** (image DMA для кодеков/потоков) — в этом Linux-BSP драйвера нет; IRQ IDMAC есть в таблице [CODE]; в RTOS есть `im_rdma.h` (JDSRDMA, Read DMA для IIP) и `im_xch.h` (XH2D — см. §4, это фактический 2D-blit).

### 3.2. Обгонит ли DMA CPU (398 МБ/с)?

- CPU memcpy 398 МБ/с с L1-префетчем [CAM]. XDMAC на AXI с burst 16 x 8 байт теоретически даёт ~сотни МБ/с и главное **не тратит такты CPU** (кроме программирования и IRQ). Для UI это значит: пока DMA копирует/заливает, оба A7 свободны [HYP].
- Но правильная архитектура (§1) вообще убирает копирование: фреймбуфер = Xvfb/Go-память, скан-аут дисплей читает сам. HDMAC/XDMAC остаются для: (а) заливка фона (HDMAC fixed-dst), (б) перемещение окон/прямоугольников (XDMAC memcpy), (в) подкачка банков L-слоя.
- Риск: адреса XDMAC/HDMAC на Z50 и включение их клоков нужно подтвердить пробой (в `firewere/firmware/include/hw/hw_map.h` адресов DMA нет [CODE]); Linux-драйвер `milbeaut-xdmac.c` портируется напрямую (он уже для M10V: DT-узел + IRQ из таблицы 110-125 HDMAC1_x/HDMAC_x [CODE] irq-name-table).

---

## §4. Другие блоки, пригодные как ускорители

### 4.1. XH2D ("XCH") — аппаратный 2D-блиттер (важная находка)

RTOS SDK: `MILB_API\include\im_xch.h` (драйвер "XH2D", заголовок регистров `_jdsxh2d.h`) [SDK]. **Два канала (X0/X1)**, 8/16-бит данные. Режимы (im_xch.h:44-53):
- MD_COPY (6) — прямоугольное копирование 2D (src/dst + глобальные ширины, т.е. с pitch);
- MD_FILL (7) — заливка байтом (XFDT) прямоугольника;
- MD_DOWN / DOWN_HI_SPEED — даунсэмпл 1/1, 1/2, 1/4, 3/4 по X и Y независимо (THIN_SEL, im_xch.h:69-73);
- MD_HORI_1_2_EVEN/ODD — прореживание по горизонтали;
- MD_HISTGRAM / HISTGRAM_DOWN — **аппаратная гистограмма** изображения (256 бинов; Im_Xch_Get_Histogram);
- Запуск Sync/Async, ожидание, прерывание, регистры XSA/XDA/XSHW/XGHW/XDHW/XDVW/XFDT [SDK im_xch.h:306-410].

**Применение у нас:** thumbnails в thunar/WebKit, уменьшение превью Xvfb (720x480 → 360x240 и т.п.), заливка фона, гистограмма для яркости UI — всё без CPU. Это тот же класс, что "2D engine" в SoC-ах, и он упомянут в SDK с полным API. Адреса на Z50 не зафиксированы в наших файлах [HYP: look near IIP/IMP, by probe]; работа — 2-3 дня после нахождения базы.

### 4.2. JPEG кодек (F_JPG7C / "JP7", IRQ 73/74)

- Полный API **кодера и декодера**: Im_JPEG_Ctrl_Enc/Dec, Start_Enc/Dec, Wait_End, **Set_Quality**, **Set_Down_Sampling_Rate** (декодирование с уменьшением — мгновенные превью!), Set_QTbl, Skip_Marker_Dec [SDK im_jpeg.h:618-829; registers `jdsjp7.h` → `_f_jpg7c_wrap1a.h`].
- У вендорского OSD даже есть утилита BF_Osd_General_Conv_YCC420_To_RGBA (JPEG → RGBA прямо в OSD-слой) [SDK osd_general.h:260-268].
- **Применение:** просмотр JPG в нашейgallery/thunar и WebKit-<img> — декод в YCC422/RGBA аппаратно; превью с 1/2,1/4 даунсэмплом. Экономия: JPEG-декод софт-ом на A7@400 без NEON — это секунды на мегапиксель; железом — миллисекунды [HYP].
- Риск: низкий; адрес блока на Z50 уточнить (IRQ 73/74 уже в нашей таблице [CODE]).

### 4.3. H.264 / H.265 ( movie-блоки, ENC_BASE 0x24070000 [CODE] hw_map.h, IRQ H264 78)

- fj/movie/h264 и fj/movie/h265 в SDK — запись/воспроизведение; ENC (энкодер) адреса доказаны в наших сессиях [CODE] hw_map.h:59-64. Декодер (IRQ 78) — для playback видео в UI (видео-превью в WebKit). Для скорости UI — низкий приоритет (декод видео не в критическом пути скролла), но для "виджетов живого видео" в UI — пригодится: декодированный кадр кладётся в L-слой (YYUV) — тот самый формат LIDT=0.

### 4.4. Остальные блоки — идентификация по SDK/IRQ (итог таблицы)

| Блок (IRQ) | Что это (источник) | Полезность нам |
|---|---|---|
| IPU (69) | Image Processing Unit видеотракта; клок 50–400 МГц + TME 62.5–500 МГц [SDK fj/system/src/top.c:362-394] | скейл/CSC видеопотока в память (для video-in-UI); в UI-критике не нужен |
| MPO (86) | в SDK-файлах не найден (проверены im_*.h, MILB_Header, fj/) [SDK] | не идентифицирован; проверить по EG |
| PSPR (88) | не найден в SDK-файлах [SDK] | не идентифицирован |
| DAFI (91) | Detection-AF интерфейс (детекция лиц/глаз IIP-конвейера); рядом DCORE FF-рамки лиц (42 шт, §1) [SDK im_disp.h:85, __jdsdisp_dcore.h:667] | рамки лиц для UI бесплатно, но это дисплей, не DAFI |
| SFLT (92) | не найден в SDK (вероятно sharpen filter IIP) [HYP] | низкая |
| LLI (95) | не найден в SDK [HYP: lens/LLI IIP] | низкая |
| MXIC (96) | **контроллер арбитрации шины/памяти**: E_IM_MXIC_UNIT, Set_Acceptance_Capability по портам (приоритеты QoS блока vs DDR), монитор [SDK im_mxic.h:1056-1175] | **повысить приоритет дисплея/GEVG в MXIC** — меньше джиттера UI при нагрузке DMA от кодеков; полезно! |
| TM (83) | не найден в SDK (вероятно термальный монитор/таймер) [HYP] | низкая |
| ME (JDSME) | Motion Estimation кодека [SDK jdsme.h] | кодирование видео, не UI |
| RDMA (JDSRDMA) | Read DMA IIP для сырых потоков [SDK im_rdma.h, __jdsrdma_*.h] | внутри IIP-конвейера |
| ELA (JDSELA2D) | 2D-обработка (ELA=interpolation класс) [SDK _jdsela2d.h] | внутри IIP |
| BMH | block matching (AF) [SDK im_bmh.h] | не UI |
| B2R/R2Y/RAW | Bayer→RGB, RAW→YUV конвертеры [SDK im_b2r.h, im_r2y.h] | live-картинка, не UI |
| LTM (JDSLTM1A) | Local Tone Mapping [SDK im_ltm.h, __jdsltm1a_*.h] | live/фото |
| MFNR/SHDR/WDR (`basefw/ip/`) | шумодав/HDR-IP [SDK] | фото-конвейер |
| SDRAMC | контроллер DDR (refresh/timing) [SDK im_sdramc.h] | см. OC-агент |

### 4.5. Поддержание кэша

- Ядро Cortex-A7 без L2 [CAM]. В SDK есть `cacheops-v7.s` (fj/system/src) и `dd_cache.h` — обычные cp15-операции; в Linux 6.1 всё уже есть (DMA-маппинг, flush/inval по MVA). Ничего дополнительно не нужно; важно только флашить перед kick GEVG/XH2D/HDMAC [HYP].

---

## §5. Ядро: что делают вендоры vs наш r98 — конкретные изменения

Сравнение (все значения из файлов, пути указаны):

| Опция | Наш r98 ([`линукс\out\linux-r98-responsive\release\kernel.config`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/linux-r98-responsive/release/kernel.config)) | Socionext `milbeaut_defconfig` 4.4.15 | GoPro GP2 `milbeaut_m10v_defconfig` 4.19 | Ricoh GR III `milbeaut_ricoh_defconfig` 1.21.2 | Рекомендация |
|---|---|---|---|---|---|
| PREEMPT | **PREEMPT_NONE** | PREEMPT=y | PREEMPT=y | PREEMPT=y | **ВКЛЮЧИТЬ CONFIG_PREEMPT** — все три вендора используют вытесняющее ядро; при NONE планировщик пробуждает UI с задержкой до кванта |
| HZ | **100** | 100 (дефолт 4.4) | (NO_HZ_FULL) | (NO_HZ_FULL) | **250** (или NO_HZ_IDLE + 250); у GoPro/Ricoh NO_HZ_FULL — толстая настройка, нам достаточно 250 |
| Оптимизация | **CC_OPTIMIZE_FOR_SIZE (-Os)** | -Os | -Os | -Os | **-O2 (CC_OPTIMIZE_FOR_PERFORMANCE)**: ядро у нас в горячем пути (memmove в syscalls, драйверы); вендоры на -Os, но у них RTOS-бэкенд берёт на себя UI; у нас UI = Linux-процессы |
| THUMB2 | **нет (ARM)** | THUMB2=y | THUMB2=y | THUMB2=y | **ВКЛЮЧИТЬ THUMB2_KERNEL**: плотнее I-cache (у нас 32K I без L2!), у всех вендоров так; пересборка + проверка нашего лоадера |
| CMA | нет | 64 MiB | есть | 16 MiB | не критично (у нас reserved no-map окно 0xDFC00000 уже есть); CMA пригодится для JPEG/XH2D буферов — опционально 16 MiB |
| CPU_FREQ | нет | ondemand | нет | ondemand | НЕ включать пока OC-агент не решит вопрос клоков (у нас фикс 400 МГц) |
| NEON/VFP | y/y (силикон их не имеет [CAM]) | y | y | y | безвредно; не трогать |
| JUMP_LABEL | нет | (нет в 4.4) | — | — | включить: дешёвая победа на hot-path (ключи сетевых/xmm шлюзов) |
| ARM_CPU_TOPOLOGY | нет | нет | — | — | включить (SMP-балансировка A7-ядер) |
| DEBUG_KERNEL/DEBUG_FS | нет | DEBUG_LL=y и пр. | — | — | держать выключенным (у нас уже так) — ок |
| HIGHMEM | y | y | y | y | ок как есть |

**Итог §5:** пять строк конфига: `CONFIG_PREEMPT=y`, `CONFIG_HZ=250`, `CONFIG_CC_OPTIMIZE_FOR_PERFORMANCE=y`, `CONFIG_THUMB2_KERNEL=y`, `CONFIG_JUMP_LABEL=y` (+опц. `CONFIG_ARM_CPU_TOPOLOGY=y`). Уровень риска: PREEMPT/HZ/-O2 — тривиально; THUMB2 — требует пересборки и ретеста лоадера [CODE]. Ожидаемый эффект на отзывчивость X-десктопа: заметный (latency scheduling + icache), но не кратный; главный кратный эффект даёт §1 [HYP].

---

## §6. Как "родственные" вендоры делают UI плавным на этом же SoC

**Проверенные деревья (локально):**

1. **Ricoh GR III / GR IV (M10V — тот же класс SoC, GPL-выкладка `ricoh-imaging_oss`)**:
   - GR III: ядро "linux-kernel-1.21.2" = **linux 4.4.15** (Makefile: VERSION=4 PATCHLEVEL=4 SUBLEVEL=15, NAME="Blurry Fish Butt") с конфигом `milbeaut_ricoh_defconfig` (PREEMPT, THUMB2, NO_HZ_FULL, CMA 16M, cpufreq ondemand) [SDK].
   - GR IV: linux-5.15.182 [SDK `ricoh-imaging_oss\GRIV_121\linux-5.15.182`].
   - **Дисплейный драйвер — ТОТ ЖЕ `disp8m-fb.c`, что и в Socionext BSP**, с тремя фреймбуферами: MAIN=YVYU (live-картинка), **OSD0/OSD1 = ARGB8888/XRGB8888** [SDK GRIII_221 ...\drivers\video\fbdev\socionext\disp8m-fb.c:92-107]. GPU-драйвера в GPL-части нет (drivers: block clk i2c mailbox mmc pinctrl pwm reset sniipcu spi tty usb video).
   - Вывод: **GR III рисует свой плавный UI прямо в RGBA8888 OSD-слой поверх YVYU-live-слоя** — ровно та схема §1, без X-сервера и без конверсий [CODE/SDK]. Сглаженные шрифты/иконки — либо RTOS-часть с GEVG (закрыта), либо пре-рендер; на скорость скан-аута RGBA это не влияет.
2. **GoPro HERO7/GP2 (linux 4.19.124, M10V)**: `milbeaut_m10v_defconfig` — PREEMPT, THUMB2, NO_HZ_FULL_ALL, CMA [SDK hypoxic_GP2-linux-4.19.124\arch\arm\configs\]. Дерево `hypoxic_gopro-HERO7` — ядро; UI GoPro — закрытый юзерспейс, но конфигурация ядра подтверждает: вытесняющее ядро + THUMB2 + NO_HZ_FULL = низкие задержки [SDK].
3. **M10V-продукт с Qt (m10v_mono\app\m10v_HDMI_UI)**: **Qt Embedded (QWSServer, Qt4/5-embedded) поверх фреймбуфера**, приложение qte-fthdmi, тулчейн Poky 2.2 cortexa7-poky-linux-gnueabi; QWSServer::setBackground(transparent) — UI ложится прозрачным слоем поверх видео-слоя [SDK app\m10v_HDMI_UI\main.cpp:10-13]. То есть у вендорского Linux-продукта UI = **Qt/Embedded прямо на fb, без X11**.
4. **killsmm_m10v_qt_host_controller / m10v_multimedia_server**: Qt5-приложения-контроллеры (widget.cpp/main.cpp, zmq/http) на M10V [SDK]; multimedia server принимает видео-потоки от RTOS и раздаёт RTSP — UI-стек не использует X11 [SDK README].
5. **zhaoo_m10v**: рабочая станция кастомизации прошивок GR III/IIIx/GR IV (веб-генератор film-симуляций) — подтверждает живую экосистему модов на тех же камерах, но UI-стек не раскрывает [SDK README].

**Что копировать (по убыванию пользы):**
- Схему GR III/disp8m: **OSD-слои ARGB8888 + MAIN YVYU + pan_display/vsync-flip** — это уже §1.
- Qt/Embedded (или просто SDL/прямой fb) вместо Xvfb+X11 для нашего "приборного" UI — X11-стек (Xvfb 21% CPU + WebKit 56%) можно оставить для веба, а меню/индикаторы рисовать напрямую в OSD-слой.
- Ядерные опции из §5 (у всех вендоров PREEMPT+THUMB2).
- Разрешение: у GR III экран 1037k px (3" 920k) — сопоставимо с нашими 720x480=345k px; плавность у них не от меньшего числа пикселей, а от отсутствия конверсий и от железного блендинга слоёв.

**Публичные источники (веб):** поисковый запрос про SMAPH/Milbeaut GPU вернулся rate-limit; публично известно [HYP, from general knowledge]: SMAPH — OpenVG 1.1 2D-GPU IP Fujitsu/Socionext, входит в Milbeaut MB86S3xx (авто/камеры); точные URL не получены из-за лимита поиска. Внутренние доказательства (таблицы функций OpenVG в EG, эмулятор, IRQ-имена) — достаточны и первичны.

---

## §7. Сводная таблица ускорителей и план первых шагов

### 7.1. Рейтинг ускорителей

| # | Ускоритель | Где доказательство | Что изменить в нашем Linux (файл/функция) | Ожидаемый выигрыш | Работа | Риск |
|---|---|---|---|---|---|---|
| 1 | **RGBA8888 скан-аут OSD0** (GRIDT.IFMT=0 + GRIPO BGRA + stride) | [SDK] im_disp.h:278, disp8m-fb.c:357-384, Ricoh GRIII disp8m-fb.c:92-107; наши регистры совпадают | `линукс\...\src\lcd_sequence.txt`: poke 0x20146200 = 0x00030000 (было 0x00030001), poke 0x20146210 = 0x03000102 (было 0x02000301), poke 0x20146500 = 0x00000B40 (было 0x5A0); нейтрализовать GRY2R 0x20146840-48 (identity или off); Go: `lcdEncode`/`copyLCDRect` в `lcd_pixels.go`/`xdesktop_linux.go` заменить на копирование строк | **−40–50% CPU** (конверсия+масштабирование исчезают); копирование 1.38 МБ/кадр = ~3.5 мс | 1 день | низкий: несовпадение байтового порядка IPO чинится 4 комбинациями; GRASA/альфа-плоскость оставить валидной |
| 2 | **Xvfb прямо в скан-аут** (fbdir→mmap, копирование только dirty-строк) | [CODE] xdesktop_linux.go: openXFrame/render уже читает Xvfb_screen0 и трекает dirty-области | `xdesktop_linux.go`: render() — вместо lcdEncode писать memcpy строк в mmap 0xDFC00000 (уже открыт в lcd_linux.go:134); формат Xvfb 32bpp BGRA = IPO 0x03000102 | входит в #1; Xvfb-копирование ≤1-2% CPU | 1 день | низкий |
| 3 | **Ядро: PREEMPT+HZ250+O2(+THUMB2)** | [SDK] все 3 вендорских defconfig (§5) | `release\kernel.config` 5 опций, пересборка r99 | плавность планирования; с THUMB2 — доп. I-cache | 0.5 дня (1 день с THUMB2) | низкий/средний (THUMB2 — ретест лоадера) |
| 4 | **Аппаратные спрайты OSD (10 областей) + мигание** (GRISIZE[10]/GRSA[i]/GRDSTA[i]/GRAREN/GRBLINK) | [SDK] __jdsdisp_grch.h:365-402, im_disp.h:85-86, 2326-2337 | menu_render_linux.go: иконки/часы/батарея — отдельные спрайты; обновлять GRSA[i] только изменённых; позиция — GRDSTA[i] | перерисовка вместо полного кадра — единицы мс; мигание курсора бесплатно | 2-4 дня | средний (порядок блендинга областей уточнить) |
| 5 | **OSD1 = второй GR-слой (0x20147000)** | [SDK] im_disp.c:2108-2113 GRCH[0..1], disp8m D8MFB_OSD1 | отдельный слой (напр., полупрозрачный оверлей через GRALP) поверх live-видео | блендинг слоёв железом | 1-2 дня | средний |
| 6 | **Аппаратный билинейный скейлинг GR/L** (GRRSZ0-3/LRSZ0-3, GRSCCTL) | [SDK] im_disp.h:557-559, __jdsdisp_grch.h:269-316 | превью/thumbnails и оконный скейл — писать M/N + GRSCCTL.SCEN | скейл без CPU | 2 дня | средний (качество M/N) |
| 7 | **GEVG GPU (SMAPH-F, OpenVG)** — текст/вектор/блит | [CODE] z50-openvg-egl-entry-table.txt, nikon-z50-gpu.h (полная командная модель) | новый драйвер: командные каналы op2/4/6 + GEVG_GP(97); doorbell MMIO — **не найден**, искать пробой | −30–60% CPU UI-рендера (потенциал) | 2–4 недели | высокий до doorbell, затем низкий |
| 8 | **HDMAC fill / XDMAC memcpy** | [SDK] dd_hdmac.h:270-347 (fd/fs), milbeaut-xdmac.c:364-369 | /dev/dmaengine или свой char-dev; заливка фона, перемещение прямоугольников | небольшие; CPU освобождается | 2-3 дня | средний (адреса/клоки не зафиксированы) |
| 9 | **XH2D: 2D-blit/филл/даунсэмпл/гистограмма** | [SDK] im_xch.h:44-95, 306-410 | thumbnails, заливки, гистограмма яркости | средние | 2-3 дня после поиска базы | средний |
| 10 | **JPEG кодек** (декод с даунсэмплом) | [SDK] im_jpeg.h:618-829 | просмотр фото/превью в UI | JPEG-декод мс вместо секунд | 3-5 дней | низкий/средний |
| 11 | **MXIC QoS** — приоритет порта дисплея | [SDK] im_mxic.h:1056-1175 | убрать джиттер при DMA-нагрузке | косвенное | 1 день | средний |

### 7.2. Первые три действия (минимальный путь к "летает")

1. **Проба RGBA-скан-аута (день):** в r99-наборе поменять 3 покета в `lcd_sequence.txt` (0x20146200=0x00030000, 0x20146210=0x03000102, 0x20146500=0x00000B40), залить тестовую RGBA-картинку в 0xDFC00000 (уже умеем), посмотреть на экран. Если цвет каналов перепутан — перебрать IPO-перестановки (семантика по SDK: IPO1..IPO4 = номер компонента в байте 0..3; нули полей пишутся в свои позиции IPO2→биты 9:8, IPO3→биты 17:16, IPO4→биты 25:24, как в образце disp8m 0x03000102). Если экран пуст — попробовать IFMT=2 (RGBA4444) как чек-пойнт и сравнить с EG-значением 0x30006 (IFMT=6) — составить таблицу реальных кодов IFMT M-10V.
2. **Пропустить конверсию в Go (день):** `lcd_pixels.go`: lcdEncode → прямое копирование; `xdesktop_linux.go`: render() копирует dirty-строки Xvfb (BGRA) в mmap. Замерить top: ожидание — "init" 41% → <5%.
3. **Ядро r99 (0.5-1 день):** 5 опций из §5; пересборка; сравнить отзывчивость JWM/WebKit субъективно + hz-perf замер (PB-агент проб).

### 7.3. Что НЕ найдено (честный список)

- **GEVG в RTOS SDK**: заголовков/библиотек/драйвера нет нигде в `m10v_ca7_rtos` (проверены MILB_API\include\*.h, MILB_Header\include\*.h, fj\**\*, basefw\ip\, списки клоков top.c) и в `m10v_mono` (drivers без gpu/) [SDK]. Годные куски из SDK: дисплей (§1), XH2D, JPEG, DMA — всё выше.
- **MMIO doorbell GPU** — не в эмуляторе, не в evidence; см. §2.3 п.1.
- **Аппаратное вращение** в JDS DISP — не найдено (проверены __jdsdisp_dcore.h, __jdsdisp_grch.h, im_disp.h — нет rot-полей; disp8m тоже) [SDK]; вращение делает GEVG (матрица 3x3) или CPU.
- **Драйверы MPO/PSPR/SFLT/LLI/TM в SDK** — не найдены; идентификация в §4.4 частично по IRQ-именам и общим соображениям [HYP].
- **Декодер H.264 в SDK** — только enc-часть API в наших деревьях подтверждена; декодер, вероятно, в закрытых медиа-библиотеках EG [HYP].

*Конец отчёта HW. Папка с материалами: `<workspace>\isledovania\2026-12-04-perf-overclock\hw-accel\`.*

## Первоисточники

- `<workspace>` — рабочее пространство исследований [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.ru.md) (в репозиторий не входит).
