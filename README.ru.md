# z50-cpu-perf — исследование CPU и производительности Nikon Z50

[English version](README.md)

<!-- quick-start -->
**RU**  Как работают процессор и тактирование Nikon Z50? Здесь собраны измерения и исходные журналы. Начните с извлечения страниц регистров из записи реального запуска Linux.

**EN**  Explore CPU and clock measurements on the Nikon Z50. Start by extracting register pages from a recorded Linux session on the camera.

## Проверка на ПК · Check on your PC

| Русский | English |
|---|---|
| Python 3.12. [Журнал r89](data/r89-fault-20261203-225821.txt) и [контрольная выборка](data/pgdump-r89-20261203-clock-pages.txt) входят в проект. | Use Python 3.12. The [r89 transcript](data/r89-fault-20261203-225821.txt) and [reference](data/pgdump-r89-20261203-clock-pages.txt) are included. |
| `R89-PASS` подтверждает совпадение 20 страниц. Тест не меняет частоту процессора. | `R89-PASS` confirms that 20 pages match. The test never changes the CPU clock. |

**Code → Download ZIP** · Распакуйте проект и откройте PowerShell в папке с [reproduce.py](reproduce.py). / Extract the project and open PowerShell in the folder containing [reproduce.py](reproduce.py).

```powershell
py -3.12 -B reproduce.py
```

**RU**  Чтобы сохранить результат, выполните команду ниже в папке без `pages.txt`.

**EN**  To keep the results, run this in a folder without an existing `pages.txt`.

```powershell
py -3.12 -I -B -X utf8 tools/pgdump/extract_pgdump.py data/r89-fault-20261203-225821.txt pages.txt
```

**RU** · [Результаты](docs/proven-cpu-facts.ru.md) · [Данные и скрипты](docs/tools-and-artifacts.ru.md)

**EN** · [Findings](docs/proven-cpu-facts.md) · [Data and scripts](docs/tools-and-artifacts.md)

[Опыты по теме / Related tests (reports in Russian)](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/README.ru.md) · [Все 12 серий / All 12 series](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/README.ru.md)

<!-- /quick-start -->

> **[Поддержать проект](https://donatr.ee/zondst/)** · Разработка заняла почти два месяца. Ваша поддержка поможет продолжить исследования Nikon Z50, тестировать новые функции на камере и выпускать обновления.

Выжимка исследования CPU/производительности Nikon Z50 (EXPEED 6 = Socionext Milbeaut M-10V) из проекта по изучению прошивки: доказанные факты о Cortex-A7, доказательство отсутствия FPU/NEON в кремнии, тактовое дерево, почему разгон CPU — пока тупик, предел скорости SD-карты, список упущенных аппаратных ускорений, готовые кандидаты ускорения UI и приложение о подводных камнях бенчей на Unicorn ARM.

**Доказанное отделено от гипотез везде.** Пометки в документах:

| Пометка | Значение |
|---|---|
| **[CAM]** | измерено на реальной камере (журнал/щуп, указана строка) |
| **[STATIC]** | статика прошивки / дизасемблирование / наш код |
| **[TRM]** | Cortex-A7 MPCore TRM r0p3 (ARM DDI 0464D) |
| **[SDK]** | вендорские исходники (путь + строка) |
| **[HYP]** | гипотеза или оценка (где можно — показана арифметика) |
| **[QEMU]** | исполнено настоящим кодом прошивки в QEMU |
| **[UNI]** | исполнено в Unicorn или на хост-стенде с заглушками сервисов |
| **[PLANNED]** | запланировано, не сделано |
| **[CODE]** | прочитано в коде или файлах внешнего проекта |
| **[WEB]** | открытый веб-источник (URL) |

## Короткие ответы

| Вопрос | Ответ | Статус |
|---|---|---|
| [Какой CPU?](docs/proven-cpu-facts.ru.md) | 2 x Cortex-A7 r0p5 (`MIDR=410FC075`) на 400 МГц в тестах, Secure-режим, L1 32K+32K, **L2 нет** | [CAM] доказано |
| [Может, VFP/NEON есть, но заблокированы?](docs/fpu-neon-absence.ru.md) | **Нет — их нет в кремнии.** Поля cp10/cp11 регистров CPACR/NSACR ведут себя RAZ/WI ровно по правилу TRM «FPU и Advanced SIMD не реализованы»; штатная прошивка сама запрещает VFP, и кода разрешения в образе нет | [CAM]+[STATIC]+[TRM] доказано |
| [Можно ли разогнать CPU?](docs/overclock-dead-ends.ru.md) | **Проверенного пути нет.** Регистра частоты нет ни в прошивке, ни в вендорских исходниках; окна-кандидаты уже прочитаны на камере — слов CLKSEL/PLLCNT/CLKSTOP в них нет. Опытов с повышением частоты Z50 здесь нет. | пока только чтение |
| [Что уже ускоряет?](docs/proven-cpu-facts.ru.md) | Предвыборка L1 (`ACTLR=0x6040`) **уже действует под Linux** (штатная прошивка выключает её у себя): замер ×2.9-3.3 на операциях с памятью | [CAM] |
| [Чтение SD](docs/sd-card-bottleneck.ru.md) | На камере в [позднем тесте](https://github.com/n510z/z50-linux/blob/main/research-2026-12/linux3/docs/25-RETRO-SNES-EARLY4-RU.md) получили около 10,5 МиБ/с при прямом чтении, 48 МиБ за 4,49 и 4,56 с. Оценка 3–5,5 МБ/с относится к ранней загрузке. Предел 12,5 МГц для этой сборки не установлен. | [CAM] |
| [Самые большие выигрыши?](docs/missed-accelerations.ru.md) | Скан-аут RGBA8888 (одна готовая команда), кандидаты C1-C4 (уже реализованы, хост-тесты пройдены), правки bootargs, конфиг ядра как у всех трёх вендоров | [Ускорение интерфейса](docs/ui-speedup-candidates.ru.md) |
| Что нового по этим темам (2026-12-07)? | Такт SD-карты: патч готов, но прогон камеры 02:41 оспаривает его предпосылки; полный кадр стола по уточнённой оценке 20–31 мс, а не 35–50; пять причин медленной работы, карта ускорителей SoC и порядок работ — в z50-linux | [sd-card-speed](https://github.com/n510z/z50-linux/blob/main/docs/sd-card-speed.ru.md), [theories](https://github.com/n510z/z50-linux/blob/main/docs/theories.ru.md) |

## Карта репозитория

| Путь | Содержимое |
|---|---|
| [`docs/proven-cpu-facts.ru.md`](docs/proven-cpu-facts.ru.md) · [EN](docs/proven-cpu-facts.md) | идентификация CPU, кэши, Secure-режим, 400 МГц, предвыборка L1 — с доказательной цепочкой |
| [`docs/fpu-neon-absence.ru.md`](docs/fpu-neon-absence.ru.md) · [EN](docs/fpu-neon-absence.md) | полное доказательство отсутствия FPU/NEON; значение для userspace Linux и математики кодеков |
| [`docs/clock-tree.ru.md`](docs/clock-tree.ru.md) · [EN](docs/clock-tree.md) | тактовые окна, что на самом деле пишут BootLoader/EG, камерный pgdump, сопоставление с M10V |
| [`docs/overclock-dead-ends.ru.md`](docs/overclock-dead-ends.ru.md) · [EN](docs/overclock-dead-ends.md) | что проверено и закрыто, что осталось гипотезами, правила безопасности |
| [`docs/sd-card-bottleneck.ru.md`](docs/sd-card-bottleneck.ru.md) · [EN](docs/sd-card-bottleneck.md) | проверка гипотезы о пределе 12,5 МГц, хронология загрузки и оценка рисков |
| [`docs/missed-accelerations.ru.md`](docs/missed-accelerations.ru.md) · [EN](docs/missed-accelerations.md) | рейтинг ускорителей: RGBA scan-out, спрайты, скейлинг, GPU, XH2D, JPEG, H.264-декодер, DMA, QoS |
| [`docs/ui-speedup-candidates.ru.md`](docs/ui-speedup-candidates.ru.md) · [EN](docs/ui-speedup-candidates.md) | почему «слайд-шоу/RDP», готовые кандидаты C1-C4, 14 рычагов, план по этапам |
| [`docs/unicorn-bench-appendix.ru.md`](docs/unicorn-bench-appendix.ru.md) · [EN](docs/unicorn-bench-appendix.md) | особенности Unicorn 2.1.4 ARM (трюк UDEF→svc, банковый VBAR, layout CP_REG и др.) |
| [`docs/tools-and-artifacts.ru.md`](docs/tools-and-artifacts.ru.md) · [EN](docs/tools-and-artifacts.md) | что такое каждый инструмент/файл данных, откуда взят, sha256 |
| [`docs/archive/`](docs/archive/) | дословные копии исходных отчётов исследований (русский оригинал + полный английский перевод): HWPROBE и Linux, аппаратные ускорители, тактовые окна и разгон, HDMI-щупы — [указатель](docs/archive/README.ru.md) |
| [`tools/hwprobe/`](tools/hwprobe/) | камерный щуп HWPROBE, проверенный на железе (исходник + сборка + стенд) |
| [`tools/hwprobe5/`](tools/hwprobe5/) | HWPROBE5 — вердикт о FPU/NEON одним прогоном (на камере не запускался; решение о запуске не принято) |
| [`tools/clkprobe/`](tools/clkprobe/) | CLKPROBE — read-only щуп тактовых окон (не запускался) |
| [`tools/pgdump/`](tools/pgdump/) | скрипты для камерного дампа тактовых окон |
| [`tools/ui-candidates/`](tools/ui-candidates/) | [Инструкция](tools/ui-candidates/README.ru.md), [патч C3 и C4](tools/ui-candidates/ui-candidates.patch) и [исходный diff C1–C4](tools/ui-candidates/r98-ui-candidates.diff) |
| [`tools/research/`](tools/research/) | рабочие сканы серии 2026-12-04, из которых выросли доказательства FPU/NEON и тактовых окон ([README](tools/research/README.ru.md)) |
| [`data/`](data/) | камерный pgdump тактовых страниц, скан-журналы «нет VFP-кода», [pll-rate-table.csv](data/pll-rate-table.csv) |

Каждый документ существует парой: английский `.md` и полный русский `.ru.md`, перекрёстные ссылки в шапке.

## Связанные репозитории

- [z50-linux](https://github.com/n510z/z50-linux/blob/main/README.ru.md) — сторона Linux-комплекта: сборки ядра, DTB, правки конфигов (все упоминаемые здесь изменения ядра живут там).
- [z50-h264-codec](https://github.com/n510z/z50-h264-codec/blob/main/README.ru.md) — бюджет H.264-энкодера на `0x24070000`; аппаратный декодер того же блока отмечен здесь.
- [z50-firmware-re](https://github.com/n510z/z50-firmware-re/blob/main/README.ru.md) — статический анализ прошивки EG (писатели CPACR/ACTLR и клоковых окон, цитируемые здесь).
- [z50-ghidra](https://github.com/n510z/z50-firmware-re/blob/main/z50-ghidra/README.ru.md) — декомпиляция прошивки в Ghidra, индекс функций и карты символов (как найдены цитируемые здесь адреса).
- [z50-qemu-emulator](https://github.com/n510z/z50-qemu-emulator/blob/main/README.ru.md) — QEMU-стенд (его модель CPU `cortex-a15` — модельное решение, см. [proven-cpu-facts, §5](docs/proven-cpu-facts.ru.md#5-прочее-что-важно-не-перепутать)).
- [z50-sapp](https://github.com/n510z/z50-sapp/blob/main/README.ru.md) — загрузчик SAPP (повторяет клок-доменные записи загрузчика; «скрытого разгона» нет).
- [z50-open-gate](https://github.com/n510z/z50-open-gate/blob/main/README.ru.md), [z50-apps-menu](https://github.com/n510z/z50-apps-menu/blob/main/README.ru.md), [nikon-research-landscape](https://github.com/n510z/z50-open-gate/blob/main/collection/nikon-research-landscape/README.ru.md) — другие направления того же проекта.
- [z50-firmware-reconstruction](https://github.com/n510z/z50-firmware-reconstruction/blob/main/README.ru.md) — реконструкция модуля EG на читаемом C по проверенным контрактам, карта символов с классами доказательности, образ EG-RECON с самотестами

## Благодарности

- Документация: ARM Cortex-A7 Technical Reference Manual и ARM Architecture Reference Manual
  (ARMv7-A) — правила, по которым доказано отсутствие FPU/NEON (`[TRM]`).
- Инструменты: [Unicorn Engine](https://www.unicorn-engine.org/) и [QEMU](https://www.qemu.org/)
  — среды исполнения стендов (в дерево репозитория не входят).

## Лицензия и права

Репозиторий публикуется под свободной лицензией **GNU GPL v3.0 или новее**
(`GPL-3.0-or-later`); текст лицензии — файл [LICENSE](LICENSE) в корне репозитория.
Лицензия покрывает собственные материалы: документацию, Go-код, сценарии Python и
shell, данные измерений и тексты. Файлы без собственного SPDX-заголовка покрыты
лицензией репозитория.

- Четыре собственных файла несут SPDX-заголовок `GPL-3.0-or-later` (заголовки сохранены без
  изменений): [`tools/hwprobe/hwprobe.c`](tools/hwprobe/hwprobe.c), [`tools/hwprobe5/hwprobe5.c`](tools/hwprobe5/hwprobe5.c), [`tools/clkprobe/clkprobe.c`](tools/clkprobe/clkprobe.c)
  и рабочая копия [`tools/research/f-fpu-neon/hwprobe5.c`](tools/research/f-fpu-neon/hwprobe5.c); заголовок совпадает с лицензией
  репозитория.
- Стороннего кода в репозитории нет. Внешние инструменты (Unicorn Engine, QEMU, компилятор Go)
  распространяются под своими лицензиями и в дерево не входят.
- Прошивки Nikon в репозиторий не попадают никогда.

При повторном использовании материалов необходимо указывать этот репозиторий,
а также оригинальные репозитории и проекты, перечисленные в разделе «Благодарности».

## Первоисточники и статус

Всё здесь — выжимка из серии исследований от 2026-12-04 (исходные папки [`Z:\proshivka\isledovania\2026-12-04-cpu-fpu-clock\`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/README.ru.md) и [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/README.ru.md) и их сводные отчёты `*-ITOGI-RU.md`) и из камерных доказательств 2026-11-14 / 2026-11-22 / 2026-11-23 / 2026-12-03. В этой серии ничего не прошивалось и на камере не запускалось; инструменты в [`tools/`](tools/) даны как подготовленные артефакты, запуск HWPROBE5/CLKPROBE на камере пока не проводился — решение о нём не принято.
