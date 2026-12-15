# FPU/NEON в Z50 отсутствуют — доказательство и что это значит

[English version](fpu-neon-absence.md)

Часть репозитория **z50-cpu-perf** · Доказано 2026-12-04.

**Статус: доказано** — не «нет доступа», а «в кремнии отсутствует». Доказательство стоит на трёх опорах, каждая со своим классом: поведение регистров на камере [CAM], отсутствие разрешающего кода в прошивке [STATIC], правило TRM [TRM]. Классы: **[CAM]** камера, **[STATIC]** статика EG/BootLoader, **[TRM]** Cortex-A7 MPCore TRM r0p3 (DDI 0464D), **[UNI]** стенд на Unicorn, **[HYP]** гипотеза, **[PLANNED]** запланировано, не сделано. Полная таблица — в [README](../README.ru.md).

## 1. Правило TRM, на котором держится доказательство

- **CPACR** (TRM 4.3.32): общий для Secure/Non-secure, доступен с PL1. Поля cp11/cp10: *«If FPU and Advanced SIMD are not implemented, this bit is RAZ/WI»*. Биты [31:30] на Cortex-A7 — это **ASEDIS** и **D32DIS**: «If FPU is implemented and Advanced SIMD is not implemented, this bit is RAO/WI. If FPU and Advanced SIMD are not implemented, this bit is UNK/SBZP».
- **NSACR** (TRM 4.3.34): для cp11/cp10 то же правило RAZ/WI при отсутствии FPU и SIMD; запись — только из Secure PL1.
- Т.е. по поведению CPACR/NSACR различимы ровно три конфигурации кремния.

## 2. Три конфигурации против того, что видит камера

| Конфигурация | Что читалось бы в Secure PL1 | Что видит камера |
|---|---|---|
| FPU + NEON реализованы | cp10/cp11 в CPACR и NSACR держат запись; ASEDIS/D32DIS пишутся | не так: записи не держатся [CAM] |
| FPU без NEON | ASEDIS/D32DIS всегда 1 (RAO); cp10/cp11 записываются | не так: CPACR читается 0 [CAM] |
| **Ни FPU, ни NEON** | cp10/cp11 RAZ/WI в обоих; ASEDIS/D32DIS UNK/SBZP | **ровно это** [CAM] |

## 3. Аппаратные факты [CAM]

1. Ядро в Secure-режиме, значит применимы Secure-правила: `HWPROBE-4:460-462` (`SCR_READ_UNDEFINED=0`, `SCR=00000000`, `STATE=SECURE`); Linux run28 `KERNLOG.TXT:52,58` — запись NSACR не ловит исключение на обоих ядрах.
2. **CPACR cp10/cp11 игнорируют запись**: `HWPROBE-4:41` `CPACR_WITH_FPU=00000000`; `:294`, `:310` `CPU0_CPACR=00000000`, `CPU1_CPACR=00000000`; Linux `KERNLOG.TXT:52,58` «CPACR 0x0 -> 0x0 (cp10/cp11 stay off)»; итог ядра `:64` «VFP support v0.3: not present» — следствие того же (чтение FPSID ловит исключение, т.к. доступ cp10 не включился).
3. **NSACR cp10/cp11 игнорируют запись** (писали 0xC00, прочиталось 0) — те же строки 52/58, оба ядра.
4. **Флаги запрета SIMD не держат единицу**: старт ядра прошивки пишет 1 в биты 31:30 CPACR (§4), а камера читает `00000000` (`HWPROBE-4:24,40,294,310`; HWPROBE-3 — те же строки). Это исключает конфигурацию «FPU без NEON».

## 4. Прошивка сама запрещает VFP [STATIC]

Скан обоих образов (EG 31.4 МБ, база `0x10020000`; дамп DSC BootLoader `0x10000000–0x10020000`) на CPACR/NSACR/ACTLR в **обоих порядках полуслов** ([data/cp15-raw-scan.txt](../data/cp15-raw-scan.txt)):

| Регистр | Мест | Где |
|---|---|---|
| CPACR | 2 чтения + 2 записи — одна процедура, два экземпляра | `0x100356F0/0x100356FC` (копия без вызывающих) и `0x10035718/0x10035724` (старт ядра) |
| NSACR | 2 + 2, там же | `0x100356E4/EC` и `0x1003570C/14` |
| ACTLR | 1+1 в EG (`0x1002BCDC/E8`, crt0), 1+1 в загрузчике (`0x100126E8/F0`) | см. [proven-cpu-facts](proven-cpu-facts.ru.md) §4 |
| VMRS/VMSR | **0 настоящих** | 6 сырых совпадений вне функций, декодируются бессмысленно |

Старт ядра `0x10035708` (вызывается из `0x100200A4`) — на каждом CPU:

```
1003570C  mrc p15, 0, r0, c1, c1, 2     ; NSACR
10035710  bic r0, r0, #0xc00            ; cp10/cp11 для Non-secure: запрет
10035714  mcr p15, 0, r0, c1, c1, 2
10035718  mrc p15, 0, r0, c1, c0, 2     ; CPACR
1003571C  bic r0, r0, #0xf00000         ; cp10/cp11: запрет
10035720  orr r0, r0, #0xc0000000       ; ASEDIS = 1, D32DIS = 1
10035724  mcr p15, 0, r0, c1, c0, 2
10035728  isb sy
```

Единственный CPACR/NSACR-код в EG — **запрет**; кода разрешения в образе нет. VFP/NEON-инструкций нет: строгий скан ([data/z50-strict-scan.txt](../data/z50-strict-scan.txt): 0 VMRS/VMSR, 0 NEON, 9 ложных «VFP»-декодов) и два контрольных прохода повторного скана при сводной проверке ([data/vfp-scan-own-mode.txt](../data/vfp-scan-own-mode.txt)): все «попадания» — хвосты `bx lr` (E12FFF1E), таблицы TBB/TBX (capstone печатает их как vtbl/vtbx) и декод Thumb-кода в ARM-режиме. Оговорка метода: линейный проход не различает режим надёжно, поэтому «нет VFP-кода» опирается ещё и на ноль передач VFP-регистров и на железо: на этом CPU любая VFP-команда — Undefined.

## 5. MVFR прочитать нельзя в принципе — и это не пробел

VMRS сама требует доступа cp10; на ядре без FPU регистры FPSID/MVFR0/MVFR1 нечитаемы архитектурно. Ранний статус «MVFR не читали — пробел» снят. (Для сканов: кодировки VMRS — регистр в битах 19:16, как в `vfp.decode` QEMU v9.2.0: FPSID `0xEEF00A10`, MVFR1 `0xEEF60A10`, MVFR0 `0xEEF70A10`, MVFR2 `0xEEF50A10` — только ARMv8, FPEXC `0xEEF80A10`.)

## 6. HWPROBE5 — необязательное подтверждение одним прогоном

`tools/hwprobe5/` (исходник [hwprobe5.c](../tools/hwprobe5/hwprobe5.c), готовый `HWPROBE5.NKA` — 5852 Б, sha256 `46df911c9a757bd7f33873d10bdc97afc307769b72d0ad71627ebf382a7159bd`; для запуска файл переименовывают в `SNAKE.NKA` — **решение о запуске ещё не принято [PLANNED]; на камере ни разу не запускался**). Один прогон пишет `A:\HWPROBE5.TXT`: ID-регистры, затем на каждом ядре SCR, запись NSACR, три записи CPACR, выполнение VFP- и NEON-команды при стоковом CPACR; только если бы доступ удержался — VMRS/MVFR, FPEXC.EN, вычислительные доказательства. Итог — строка `FPU_PRESENT=`: `0` Secure и RAZ/WI (нет FPU), `1` FPU есть, `2` неизвестно.

Стенд [test_hwprobe5.py](../tools/hwprobe5/test_hwprobe5.py) (Unicorn 2.1.4, cortex-a7 с настоящим VFP/NEON) [UNI]: три сценария — FPU есть 27/27 (`FPU_PRESENT=1`), **без FPU 23/23 (`FPU_PRESENT=0` — ожидаемый ответ камеры)**, Non-secure 23/23 (`=2`). Пишет только CPACR/NSACR/VBAR/FPEXC (с возвратом), ни одного ldrex/strex, устройств не касается. Особенности модели — отдельная страница: [unicorn-bench-appendix](unicorn-bench-appendix.ru.md). **Модель — не доказательство для железа**; ожидание камеры: `FPU_PRESENT=0`.

Исправленные ошибки первой версии HWPROBE5: слово «MVFR2» читало MVFR0 в r1 (правильное слово `0xEEF50A10`); в сценарии 3 VMRS шла при выключенном CPACR (исправлено: cp10/cp11 включаются на время сценария).

## 7. Почему это важно на практике

### 7.1 Для userspace Linux

- Всё, что работает на камере — **soft-float** (ARMv7 EABI, бит hard-float 0x400 сброшен; кросс-сборка `GOARM=7,softfloat`).
- **armhf-бинарники (Debian/Ubuntu hard-float) не запустятся вообще** — CPU не умеет VFP-инструкции, ни в каком режиме. Пакеты брать только **armel**. Это ограничивает выбор браузеров/mpv/библиотек заранее собранными armel-сборками или собственной сборкой.
- Вывод Linux-исследования о браузерах: Chromium/Firefox недоступны (нет soft-float сборок); реально — NetSurf-fb, WebKitGTK armel (медленно), свой Go-UI + yt-dlp/Invidious + mpv 360p [HYP] (не мерилось). См. [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.ru.md).
- В конфиге ядра `CONFIG_NEON=y` при отсутствующем NEON — безвредно, но вводит в заблуждение (драйверы с NEON-путями молча сломаются); в следующей сборке `=n` [PLANNED].

### 7.2 Для математики кодеков

- Любой float в горячем пути — soft-float вызовы (штраф порядка ×10–30 на FP-циклах [HYP]); практически весь код кодеков должен быть **целочисленным** (fixed-point), как в вендорских RTOS-кодеках.
- Памятный ориентир для бюджета энкодера — репозиторий [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.ru.md) (энкодер `0x24070000`); аппаратный **декодер** того же блока существует (IRQ 110 в нумерации прошивки, обработчик `0x102bed12` читает `0x24070c28`, пишет `0x24070c30`; в SDK есть `fj\movie\h264\src\h264_decode.c`) — утверждение «декодер в SDK отсутствует» из отчёта под-исследования HW было опровергнуто при сводной проверке.
- NEON-ускорение (IDCT, motion compensation, YUV-конверсии) невозможно даже теоретически — только целочисленный ARM/Thumb-2 и DMA.

## 8. Исправленные ошибки (чтобы не опираться)

1. «Скан писателей ACTLR ничего не нашёл» — скан был в порядке полуслов Thumb; в ARM-порядке писатели есть (`0x1002BCE8`, `0x100126F0`).
2. Слова `0xEE010F41` как «запись ACTLR» — неверно: ACTLR это `c1,c0,1` → `0xEE01xF30`.
3. Биты 31:30 CPACR называли TTA/TFP — на Cortex-A7 это ASEDIS/D32DIS.
4. Совет «читать MVFR через `MRC p15,0,Rt,c0,c7,0/1`» — на Cortex-A7 не архитектурная форма; только VMRS.
5. «Загрузчик клоки не трогает» — неверно (селекторы pin-mux `0x04280030–0x44`), см. [clock-tree](clock-tree.ru.md).

## 9. Первоисточники

Документы и данные рабочего окружения проекта; в репозиторий они не входят, кроме копий в `tools/` и `data/`.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md) (§1, §2) — сводка серии исследований от 2026-12-04.
- workspace: [`isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon) — щуп, стенд, сканы; копии данных в `data/`, код — в [tools/hwprobe5/](../tools/README.ru.md).
- workspace: `C:\tmp\z50-r3\work\coord\trm-a7\cortex-a7-r0p3_djvu.txt` (только локально) — локальная расшифровка текста TRM (строки 10096–10255 — ACTLR/CPACR); первоисточник — публичный документ ARM DDI 0464D.
