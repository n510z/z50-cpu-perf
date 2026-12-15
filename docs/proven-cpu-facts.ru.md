# Доказанные факты о CPU Nikon Z50

[English version](proven-cpu-facts.md)

Часть репозитория **z50-cpu-perf** · Дата фактов: замеры 2026-11-14 и 2026-12-04.

Легенда пометок: **[CAM]** — измерено на реальной камере (журналы/щупы, строка указана); **[STATIC]** — статика прошивки/дизасемблирование; **[TRM]** — Cortex-A7 MPCore TRM r0p3 (ARM DDI 0464D); **[HYP]** — гипотеза/оценка; **[PLANNED]** — запланировано, не сделано. Полная таблица — в [README](../README.ru.md).

## 1. Ядро и идентификация

| Факт | Значение | Класс | Доказательство |
|---|---|---|---|
| Ядро | Cortex-A7, revision r0p5 (`MIDR = 410FC075`) | [CAM] | HWPROBE-4 (2026-11-14), журнал `HWPROBE-4-2026-11-14.TXT`; подтверждено камерой ещё раз дампом страницы `0x04230000` (`410fc075` трижды) в [data/pgdump-r89-20261203-clock-pages.txt](../data/pgdump-r89-20261203-clock-pages.txt) |
| Ядер | 2, оба работают (`L2CTLR = 0x01800000`), оба пригодны для NKA-приложения | [CAM] | HWPROBE-4; SMP подтверждён под Linux (камерные комплекты r90–r96) |
| ID-регистры | ID_PFR0=00001131, ID_PFR1=00011011 (Security Extensions есть, Virtualization Extensions нет), ID_ISAR0..4 = 02101110 / 13112111 / 21232041 / 11112131 / 10011142 | [CAM] | HWPROBE-4; те же слова видны в дампе `04230d20..04230d40` (r89) |
| Семейство | тот же кремниевый класс, что Nikon Z30/Z6/Z7 | [STATIC] | общий EG-образ и таблицы IRQ (`evidence/irq-name-table-z50-z6-z30.txt` — файл рабочего окружения, в репозиторий не входит) |

## 2. Частота

- **400 МГц, постоянно.** 8 замеров двумя независимыми способами (счётчик CNTPCT 48 МГц и PMU-циклы): все сэмплы `MHZ_X10=3999` — [CAM] `HWPROBE-4:472-479` (методы: `:248`, `:253`).
- Кто выставляет 400 МГц — **неизвестно до сих пор**: ни DSC BootLoader, ни EG этого не делают (они пишут только pin-mux и стробы останова тактов в окне `0x04280000` — см. [clock-tree](clock-tree.ru.md)). Частота задана до нашего кода (ROM/страпы) [STATIC]+[HYP].
- Generic Timer: CNTFRQ = 48 МГц (`0x02DC6C00`), независимая опора — не врёт при изменениях частоты CPU [CAM] HWPROBE-4.

## 3. Кэши и режим

| Факт | Значение | Класс | Доказательство |
|---|---|---|---|
| Кэши | L1 32 КБ I + 32 КБ D на ядро, **L2 нет** (`CLIDR = 0x09200003`) | [CAM] | HWPROBE-4 |
| SCTLR сток | `0x00C5187D` | [CAM] | HWPROBE-4 |
| Режим | **Secure** (SCR читается без исключения: `SCR=00000000`, `STATE=SECURE`; запись nsACR не ловит исключение на обоих ядрах) | [CAM] | `HWPROBE-4:460-462`; Linux run28 `KERNLOG.TXT:52,58` («write accepted: CPU is Secure») |
| GIC | CBAR = `0x04300000` | [CAM] | HWPROBE-4 |
| ОЗУ | 2 ГиБ в `0x80000000–0xFFFFFFFF`; первые ~7 МБ прошивки исполняются из записываемой RAM-копии `0xCC400000` | [CAM] | проектные логи/дампы (документ [`01-HARDWARE-LIMITS-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/01-HARDWARE-LIMITS-RU.md) рабочего окружения, в репозиторий не входит) |

## 4. Предвыборка L1 (ACTLR) — под Linux уже включена

Ключевой практический факт серии исследований от 2026-12-04:

- TRM: поле L1PCTL (биты 14:13 ACTLR) после сброса = `0b11` (3 запроса предвыборки).
- **Штатная прошивка сама выключает предвыборку**: стартовый код EG `0x1002BCE0–0x1002BCE8` делает `orr #0x40` (бит SMP) и `bic #0x6000` (L1PCTL := 0). Поэтому в стоке читается `ACTLR=00000040` [CAM] `HWPROBE-4:23,292,308` + [STATIC].
- **Под Linux EG не исполняется**, сбросовое значение сохраняется: `ACTLR=0x6040` на обоих ядрах в каждом камерном журнале (run43 `KERNLOG.TXT:53,59,81` и все 100 строк `ACTLR=` в camera-runs) [CAM].
- Замер прироста на камере: сток `0x40` → с предвыборкой `0x6040`: **memcpy 4 МБ 139 → 398 МБ/с, чтение 169 → 562 МБ/с** (×2.9–3.3), запись-чтение подтверждена, `ACTLR_RESTORED_OK=1` [CAM] `HWPROBE-4:711-720`.
- Следствие: **под Linux ничего включать не нужно** — ускорение уже активно. NKA-приложениям внутри стоковой прошивки предвыборку надо включать вручную (как в HWPROBE-4).
- Не сделано [PLANNED]: долгий прогон (живой вид, запись) с включённой предвыборкой — решение о запуске ещё не принято.

## 5. Прочее, что важно не перепутать

- **Эмулятор моделирует CPU как `cortex-a15`** [QEMU] — это модельное решение QEMU-стенда, не утверждение о кремнии (прошивка MIDR не читает). См. [z50-qemu-emulator](https://github.com/n510z/z50-qemu-emulator/blob/main/README.ru.md).
- `CONFIG_NEON=y` в конфиге ядра — **безвреден и вводит в заблуждение**: NEON в кремнии отсутствует (доказано, см. [fpu-neon-absence](fpu-neon-absence.ru.md)). Рекомендация — `=n` в следующей сборке [PLANNED].
- Сканируя образы EG, всегда проверяй **оба порядка полуслов**: скан в Thumb-порядке пропустил писателей ACTLR (`0x1002BCE8`, `0x100126F0`), в ARM-порядке они нашлись (сырой скан — [data/cp15-raw-scan.txt](../data/cp15-raw-scan.txt)). База образа EG `0x10020000`.

## 6. Первоисточники

Документы и журналы рабочего окружения проекта; в репозиторий они не входят, кроме копий в `tools/` и `data/`.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-CPU-VFP-NEON-CLOCK-ITOGI-RU.md) — сводный отчёт серии исследований от 2026-12-04.
- workspace: [HWPROBE 1](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-1-2026-11-14.TXT) · [HWPROBE 3](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-3-2026-11-14.TXT) · [HWPROBE 4](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-4-2026-11-14.TXT) — сырые журналы камеры (строки `HWPROBE-4:N` в таблицах выше).
- workspace: [`mv10/apps/hwprobe/hwprobe.c`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/hwprobe/hwprobe.c), скрипты [`mv10/apps/build_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/build_hwprobe.py) и [`mv10/apps/test_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/test_hwprobe.py) — исходник камерного щупа, его сборка и стенд; копии в [tools/hwprobe/](../tools/README.ru.md).
- workspace: [`Z:\proshivka\mv10\docs\01-HARDWARE-LIMITS-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/01-HARDWARE-LIMITS-RU.md) и [`mv10/evidence/irq-name-table-z50-z6-z30.txt`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/irq-name-table-z50-z6-z30.txt) — карта ОЗУ и таблицы IRQ.
- workspace: [`линукс/out/camera-runs/run28-20261122-150326/KERNLOG.TXT`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/run28-20261122-150326/KERNLOG.TXT) и [`Z:\proshivka\линукс\out\camera-runs\run43-20261123-003209\KERNLOG.TXT`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/run43-20261123-003209/KERNLOG.TXT) — журналы Linux-комплектов.
- workspace: [`Z:\proshivka\mv10\docs\08-HWPROBE-AND-LINUX-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/08-HWPROBE-AND-LINUX-RU.md) — описание щупа и методики.
