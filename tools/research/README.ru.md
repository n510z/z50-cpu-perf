# tools/research — рабочие сканы серии 2026-12-04 (FPU/NEON и тактовые окна)

[English version](README.md)

Рабочие скрипты серии исследований от 2026-12-04: статические сканы штатных образов прошивки и сборки NKA-щупов, из которых выросли доказательства, собранные в [отсутствии FPU/NEON](../../docs/fpu-neon-absence.ru.md), [фактах о CPU](../../docs/proven-cpu-facts.ru.md), [тактовом дереве](../../docs/clock-tree.ru.md) и [тупиках разгона](../../docs/overclock-dead-ends.ru.md). Два под-исследования: [`f-fpu-neon/`](f-fpu-neon/) — поиск следов VFP/NEON и CP15-доступа в штатных образах и щуп HWPROBE5 со своим Unicorn-стендом; [`g-clock-overclock/`](g-clock-overclock/) — сканер штатного образа EG, поиск владельцев клоковых адресов и сборка щупа CLKPROBE. Итоги серии описаны в перечисленных документах; сами щупы (HWPROBE5, CLKPROBE) на камере не запускались — решение о запуске не принято.

## Файлы

Опись-источник: `FILES.tsv` (путь | байты | дата | первый комментарий | нестандартные импорты | флаги), сгенерирована механически.

| Файл | Байты | Что делает (по первому комментарию) |
|---|---|---|
| [`f-fpu-neon/build_hwprobe5.py`](f-fpu-neon/build_hwprobe5.py) | 1 003 | сборка `HWPROBE5.NKA` проектным сборщиком NKA |
| [`f-fpu-neon/hwprobe5.c`](f-fpu-neon/hwprobe5.c) | 20 430 | исходник HWPROBE5 — щуп присутствия FPU/NEON главного процессора Z50 (NKA-приложение) |
| [`f-fpu-neon/scan_cp15_raw.py`](f-fpu-neon/scan_cp15_raw.py) | 3 066 | сырой скан CP15-доступа по штатным образам в обоих порядках байт (Thumb-32: старший полуслова вперёд) |
| [`f-fpu-neon/scan_vfp_neon_coord.py`](f-fpu-neon/scan_vfp_neon_coord.py) | 3 350 | независимый VFP/NEON-скан штатных образов: линейный проход по функциям, оба режима |
| [`f-fpu-neon/scan_vfp_neon_coord2.py`](f-fpu-neon/scan_vfp_neon_coord2.py) | 3 198 | VFP/NEON-скан, часть 2: каждая функция разбирается в своём режиме |
| [`f-fpu-neon/test_hwprobe5.py`](f-fpu-neon/test_hwprobe5.py) | 23 543 | Unicorn-стенд для [`hwprobe5.c`](f-fpu-neon/hwprobe5.c) |
| [`g-clock-overclock/build_clkprobe.py`](g-clock-overclock/build_clkprobe.py) | 952 | сборка `CLKPROBE.NKA` проектным сборщиком NKA |
| [`g-clock-overclock/find_clk_owners.py`](g-clock-overclock/find_clk_owners.py) | 1 014 | поиск индексированной функции EG, содержащей заданный адрес (literal pools владельца не имеют) |
| [`g-clock-overclock/scan_fw.py`](g-clock-overclock/scan_fw.py) | 4 243 | read-only сканер штатного образа EG (база `0x10020000`) |

## Как запускать

- Зависимости: `capstone` (сканы образов), `unicorn` (стенд HWPROBE5), `build_nka` — зависимость только из рабочей области (не включена): сборщики NKA используют внешний сборщик проекта.
- У 4 из 9 скриптов в тексте зашиты пути рабочей машины (флаг `USERPATH` в `FILES.tsv`): перед запуском поправьте пути в начале скрипта.
- 5 скриптов обращаются к файлам образов/модулей прошивки (флаг `FWREF`): сами образы в репозиторий не входят и не войдут.

## Статус

Исторические исследовательские скрипты серии 2026-12-04, сохранённые как запись того, как были получены результаты; они не сопровождаются. Ничего из этой серии не прошивалось и на камере не запускалось; выводы см. в документах репозитория (ссылки выше).

## Первоисточники

workspace: [`isledovania/2026-12-04-cpu-fpu-clock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/README.ru.md)
workspace: [`isledovania/2026-12-04-perf-overclock`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/README.ru.md)
Даты файлов по `FILES.tsv`: 2026-12-04.
