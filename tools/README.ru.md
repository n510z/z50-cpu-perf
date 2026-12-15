# Инструменты: камерные щупы, стенды и скрипты

[English version](README.md)

Папка `tools/` содержит исходники, сборки и хост-стенды щупов для стоковой прошивки Nikon Z50 (NKA-приложения), скрипты обработки камерных журналов и патч кандидатов ускорения интерфейса. Что каждым инструментом доказано — в документах репозитория: [proven-cpu-facts](../docs/proven-cpu-facts.ru.md), [fpu-neon-absence](../docs/fpu-neon-absence.ru.md), [clock-tree](../docs/clock-tree.ru.md), [overclock-dead-ends](../docs/overclock-dead-ends.ru.md), [ui-speedup-candidates](../docs/ui-speedup-candidates.ru.md).

> ⚠️ **Безопасность.** HWPROBE (версия 4) запускался на камере 2026-11-14. HWPROBE5 и CLKPROBE **на камере не запускались ни разу**: они проверены только на хост-стенде, и решение об их запуске ещё не принято. NKA-приложение работает из ОЗУ и флеш не пишет, но это код, выполняющийся в Secure-режиме живой камеры; чтение незатактованного блока может повесить шину. Правила — в [overclock-dead-ends](../docs/overclock-dead-ends.ru.md) §4; спасение из «кирпича» — репозиторий [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.ru.md).

## Состав

| Папка | Назначение | Файлы |
|---|---|---|
| [`hwprobe/`](hwprobe/) | **HWPROBE 4** — большой щуп главного процессора: ID-регистры, кэши, GIC, таблица трансляции, частота, скорость памяти, state (Secure/Non-secure), предвыборка L1 | [`hwprobe.c`](hwprobe/hwprobe.c), [`build_hwprobe.py`](hwprobe/build_hwprobe.py), [`test_hwprobe.py`](hwprobe/test_hwprobe.py) |
| [`hwprobe5/`](hwprobe5/) | **HWPROBE 5** — вердикт о наличии FPU/NEON одним прогоном (строка `FPU_PRESENT=`) | `hwprobe5.c`, `build_hwprobe5.py`, `test_hwprobe5.py`, `HWPROBE5.NKA` |
| [`clkprobe/`](clkprobe/) | **CLKPROBE** — щуп только на чтение: тактовые окна в стоковой прошивке | [`clkprobe.c`](clkprobe/clkprobe.c), `build_clkprobe.py`, `CLKPROBE.NKA` |
| [`pgdump/`](pgdump/) | скрипты для камерного дампа тактовых страниц (`z50_stages.pgdump=1`) | [`extract_pgdump.py`](pgdump/extract_pgdump.py), [`oc_check.py`](pgdump/oc_check.py) |
| [`ui-candidates/`](ui-candidates/) | патч с кандидатами ускорения UI (C3, C4) для соседнего репозитория z50-linux | [`ui-candidates.patch`](ui-candidates/ui-candidates.patch), [`r98-ui-candidates.diff`](ui-candidates/r98-ui-candidates.diff) — см. [tools/ui-candidates/README](ui-candidates/README.ru.md) |

## Готовые артефакты — наши собственные сборки

| Файл | Размер | sha256 | Происхождение | На камере |
|---|---|---|---|---|
| [`tools/hwprobe5/HWPROBE5.NKA`](hwprobe5/HWPROBE5.NKA) | 5852 Б | `46df911c9a757bd7f33873d10bdc97afc307769b72d0ad71627ebf382a7159bd` | собран из `hwprobe5.c` в этой папке (NKA1: образ 5800 Б, bss 65588 Б, точка входа `0xa3d`, 106 релокаций). Пересборка 2026-12-05 из исходника репозитория дала байт-в-байт тот же файл | **не запускался ни разу** [PLANNED] |
| [`tools/clkprobe/CLKPROBE.NKA`](clkprobe/CLKPROBE.NKA) | 2360 Б | `7bbf81a1a063a47c8b2f9411ff13cbb8cf8e1146ca167f8f60dfbff4c74e5269` | собран из [`clkprobe.c`](clkprobe/clkprobe.c) в этой папке (NKA1: образ 2308 Б, bss 65568 Б, точка входа `0x40d`, 39 релокаций). Пересборка 2026-12-05 дала байт-в-байт тот же файл | **не запускался ни разу** [PLANNED] |

Готового файла HWPROBE 4 в репозитории нет (в коллекции хранится только исходник). Сборка `build_hwprobe.py` даёт 16 352 Б, sha256 `61c6e9bfa6c0b1cd53020642b0e8574a8a5e2fca24ec11027197acd6bfc480d9` — байт-в-байт тот же файл, что хранится в рабочем окружении с 2026-11-14; именно эта версия щупа дала доказательства [CAM] в документах.

Загрузчик камеры ждёт имя `SNAKE.NKA` (файл переименовывают при запуске). Приложение запускается через строку «Apps» в режиме видеосъёмки. Результаты: HWPROBE 4 — `A:\HWPROBE.TXT` и `A:\HWBOOT.BIN`, HWPROBE 5 — `A:\HWPROBE5.TXT`, CLKPROBE — `A:\CLKPROBE.TXT`.

## Использование

### Сборка NKA

```
python -I -B tools/hwprobe5/build_hwprobe5.py --nka-tools <папка с build_nka.py> [выходной файл]
python -I -B tools/clkprobe/build_clkprobe.py --nka-tools <папка с build_nka.py> [выходной файл]
python -I -B tools/hwprobe/build_hwprobe.py   --nka-tools <папка с build_nka.py> [выходной файл]
```

`--nka-tools` — папка со сборщиком NKA проекта (`build_nka.py`); вместо аргумента можно задать переменную окружения `Z50_NKA_TOOLS`. Без того и другого скрипт останавливается с подсказкой. Выходной файл по умолчанию: `HWPROBE5.NKA` и `CLKPROBE.NKA` рядом со скриптом, для HWPROBE 4 — `tools/hwprobe/out/hwprobe/SNAKE.NKA`. Скрипт печатает JSON с размером и sha256.

Зависимости, которые есть только в рабочем окружении проекта (в репозиторий не входят): сборщик `build_nka.py`; кросс-тулчейн `arm-none-eabi-gcc`; заголовки NKA-приложений (`z50_text.h`), которые использует сборщик. Из Python нужны только стандартные модули.

### Хост-стенд на Unicorn

```
python -I -B tools/hwprobe/test_hwprobe.py <z50-eg-stock.bin> <SNAKE.NKA> <out.txt> <out.json> [--ram-mb 1024]
python -I -B -X utf8 tools/hwprobe5/test_hwprobe5.py <z50-eg-stock.bin> <HWPROBE5.NKA> <out.txt> <out.json> [--no-fpu|--non-secure]
```

Стенд выполняет настоящий код щупа в модели Cortex-A7 (Unicorn) на настоящей таблице трансляции стокового образа; сервисы загрузчика, таймер и GIC — модели стенда [UNI]. `<z50-eg-stock.bin>` — стоковый образ прошивки EG камеры: в репозиторий он не входит и никогда не выкладывается. Зависимости: Python 3 и пакет `unicorn` (использовалась версия 2.1.4). Сценарии HWPROBE 5: по умолчанию «FPU есть» (ожидается `FPU_PRESENT=1`), `--no-fpu` — «FPU нет» (ожидается `FPU_PRESENT=0`, ответ камеры по данным [CAM]), `--non-secure` (ожидается `2`).

### Скрипты pgdump

```
python -I -B -X utf8 tools/pgdump/extract_pgdump.py <камерный журнал> <out.txt>
python -I -B -X utf8 tools/pgdump/oc_check.py <HWBOOT.BIN> <EG.bin>
```

`extract_pgdump.py` (только стандартные модули) вытаскивает из журнала камеры дамп ненулевых слов системных страниц — так получен [`data/pgdump-r89-20261203-clock-pages.txt`](../data/pgdump-r89-20261203-clock-pages.txt). `oc_check.py` — выборочная проверка статических утверждений о тактовых окнах по дизасемблированию; нужны пакет `capstone` и два образа прошивки (дамп загрузчика и EG), в репозиторий они не входят.

## Легенда статусов

| Пометка | Значение |
|---|---|
| **[CAM]** | подтверждено на физической камере (журнал, файлы) |
| **[UNI]** | исполнено в Unicorn / на хост-стенде с моделью сервисов |
| **[PLANNED]** | запланировано, не сделано |

Полная легенда репозитория — в [README](../README.ru.md).

## Первоисточники

Копии сделаны из рабочих папок проекта; оригиналы не менялись. `hwprobe.c` и `clkprobe.c` совпадают с оригиналами байт в байт; в `hwprobe5.c` переписана одна строка комментария; в скриптах сборки путь к сборщику заменён на аргумент.

- workspace: [`mv10/apps/hwprobe/hwprobe.c`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/hwprobe/hwprobe.c), [`mv10/apps/build_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/build_hwprobe.py), [`mv10/apps/test_hwprobe.py`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/test_hwprobe.py) — HWPROBE 4, 2026-11-14.
- workspace: [`isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon) — HWPROBE 5: `hwprobe5.c`, `build_hwprobe5.py`, `test_hwprobe5.py`, `HWPROBE5.NKA`, 2026-12-04.
- workspace: [`isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock/REPORT-RU.md) — CLKPROBE: `clkprobe.c`, `build_clkprobe.py`, `CLKPROBE.NKA`, 2026-12-04.
- workspace: [`isledovania/2026-12-04-perf-overclock/coord-pgdump`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/coord-pgdump) — `extract_pgdump.py`, `oc_check.py`, 2026-12-03/04.
- workspace: [`emulator/tools/build_nka.py`](https://github.com/n510z/z50-qemu-emulator/blob/main/workspace-2026-12-16/tools/build_nka.py) — сборщик NKA (в репозитории эмулятора).
- workspace: `Z:\proshivka\mv10\apps\out\hwprobe\SNAKE.NKA` (только локально) — сборка HWPROBE 4 от 2026-11-14, использована для сверки хэша.
