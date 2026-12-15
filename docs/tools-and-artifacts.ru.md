# Инструменты и артефакты этого репозитория

[English version](tools-and-artifacts.md)

Раздел **z50-cpu-perf**.

Всё скопировано из read-only рабочих папок [`Z:\proshivka`](https://github.com/n510z/z50-open-gate/blob/main/collection/README.ru.md) (оригиналы не тронуты). Оригинальные пути указаны у каждого пункта.

## `tools/hwprobe/` — камерный щуп HWPROBE (проверен на железе 2026-11-14)

Оригинал: [`Z:\proshivka\mv10\apps\hwprobe\hwprobe.c`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/apps/hwprobe/hwprobe.c) (+ `build_hwprobe.py`, `test_hwprobe.py`; старые версии `hwprobe{1,2,3}.c.bak` там же). Журналы: [HWPROBE 1](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-1-2026-11-14.TXT) · [HWPROBE 3](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-3-2026-11-14.TXT) · [HWPROBE 4](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/evidence/camera/HWPROBE-4-2026-11-14.TXT). Описание и методика: [`Z:\proshivka\mv10\docs\08-HWPROBE-AND-LINUX-RU.md`](https://github.com/n510z/z50-firmware-re/blob/main/mv10-workspace/docs/08-HWPROBE-AND-LINUX-RU.md). Именно этот щуп дал доказательную базу фактов о CPU ([proven-cpu-facts](proven-cpu-facts.ru.md)).

## `tools/hwprobe5/` — HWPROBE5, подтверждение отсутствия FPU/NEON одним прогоном

Оригинал: [`Z:\proshivka\isledovania\2026-12-04-cpu-fpu-clock\f-fpu-neon\`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/f-fpu-neon). Состав: `hwprobe5.c` (наследник hwprobe.c, не менялся), `build_hwprobe5.py`, стенд `test_hwprobe5.py` (Unicorn 2.1.4, 3 сценария), готовый `HWPROBE5.NKA` — 5852 Б, sha256 `46df911c9a757bd7f33873d10bdc97afc307769b72d0ad71627ebf382a7159bd`. **На камере не запускался**; для запуска файл переименовывают в `SNAKE.NKA` (решение о запуске не принято). Пишет только CPACR/NSACR/VBAR/FPEXC (с возвратом) + векторную таблицу в куче; ни одного ldrex/strex; устройств не касается. Вердикт-строка `FPU_PRESENT=` — см. [fpu-neon-absence](fpu-neon-absence.ru.md) §6. Питфоллы стенда — [unicorn-bench-appendix](unicorn-bench-appendix.ru.md).

## `tools/clkprobe/` — CLKPROBE, read-only щуп тактовых окон

Оригинал: [`Z:\proshivka\isledovania\2026-12-04-cpu-fpu-clock\g-clock-overclock\`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-cpu-fpu-clock/g-clock-overclock/REPORT-RU.md) (под-исследование G; в итоговый текст внесены поправки сводной проверки — см. [clock-tree](clock-tree.ru.md) и [overclock-dead-ends](overclock-dead-ends.ru.md)). Состав: `clkprobe.c`, `build_clkprobe.py`, `CLKPROBE.NKA` — 2360 Б, sha256 `7bbf81a1a063a47c8b2f9411ff13cbb8cf8e1146ca167f8f60dfbff4c74e5269`. **Не запускался.** Ценность после камерного pgdump — чтение окон **в стоке** и окон `0x04280120/0x04280220`.

## `tools/pgdump/` — скрипты работы с дампом тактовых окон

Оригинал: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\coord-pgdump\`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/coord-pgdump). `extract_pgdump.py` извлекает дамп из журнала камеры (`z50_stages.pgdump=1` печатает ненулевые слова системных страниц в KERNLOG); `oc_check.py` — сверка адресов OC-отчёта. Сам дамп — в `data/pgdump-r89-20261203-clock-pages.txt` (источник: [`линукс\out\camera-runs\r89-fault-20261203-225821.txt`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/linux-r1-r102/out/camera-runs/r89-fault-20261203-225821.txt), строки 620-706; читатель — `z50-stages.c` в `z50-stage-led.patch`, строки 2626-2678).

## `tools/ui-candidates/` — готовые кандидаты C1-C4

Оригинал: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\ui-perf\candidates\`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/candidates). Шесть изменённых файлов Go + два новых теста + `r98-ui-candidates.diff` + `APPLY.txt` (инструкция применения; bootargs-ключи `z50.pokedelay_us`, `z50.loud`). Хост-тесты 10/10, кросс-сборка ARMv7 soft-float — ок. Детали — [ui-speedup-candidates](ui-speedup-candidates.ru.md).

## `data/`

| Файл | Что внутри | Оригинал |
|---|---|---|
| [`pgdump-r89-20261203-clock-pages.txt`](../data/pgdump-r89-20261203-clock-pages.txt) | дамп тактовых окон с камеры (r89, 2026-12-03) | `coord-pgdump\` |
| [`pll-rate-table.csv`](../data/pll-rate-table.csv) | кодировки RATE 400…800 МГц (школа SC2000; на EXPEED 6 не проверены) | `oc-clock\pll-rate-table.csv` |
| [`cp15-raw-scan.txt`](../data/cp15-raw-scan.txt) | сырой скан CPACR/NSACR/ACTLR по обоим образам (обе порядки полуслов) | `f-fpu-neon\out\` |
| [`vfp-scan-own-mode.txt`](../data/vfp-scan-own-mode.txt) | два прохода повторного скана VFP/NEON (все «попадания» ложные) | `f-fpu-neon\out\` |
| [`z50-strict-scan.txt`](../data/z50-strict-scan.txt) | строгий скан (под-исследование F): 0 VMRS/VMSR, 0 NEON, 9 ложных декодов | `f-fpu-neon\agent-f-draft\` |

## Расследование артефакта `C:tmpz50-perfuistdtest/main.go` — НЕ инструмент перфа

Папка `Z:\proshivka\C:tmpz50-perfuistdtest\` (имя — исказившийся при переносе на сетевой диск путь `C:\tmp\z50-perfuistdtest`; на NTFS такое имя невозможно, в сети — возможно) содержит единственный файл `main.go` на 144 байта:

```go
package main
import (
 "crypto/sha1"
 "net/http"
 "fmt"
)
func main(){ h:=sha1.Sum([]byte("x")); _,_=http.Get("http://x/"); fmt.Println(h[0]) }
```

Это **не** измерительный инструмент: никаких таймингов, циклов, вывода статистики нет. Это минимальный smoke-test линковки стандартной библиотеки Go — импортирует `crypto/sha1` и `net/http` и дёргает по одной функции, чтобы заставить тулчейн слинковать оба пакета (типичная проверка сборки/размера бинарника для `GOOS=linux GOARCH=arm GOARM=7 softfloat` — того же профиля, что у Go-UI комплекта; имя читается как «perf ui std[lib] test»). В инструменты не включён (не инструмент), приводится здесь для полноты.
