# UI: почему «слайд-шоу/RDP» и что готово для ускорения (C1-C4)

[English version](ui-speedup-candidates.md)

Часть репозитория **z50-cpu-perf** · Серия исследований от 2026-12-04 (под-исследование UI).

Классы: **[CAM]** камера, **[STATIC]** наш код r98, **[QEMU]** эмулятор, **[HYP]** оценка (арифметика в первоисточнике), **[PLANNED]** запланировано, не сделано. Полная таблица — в [README](../README.ru.md).

## 1. Три отдельные проблемы [CAM]

| Проблема | Измерено | Причина |
|---|---|---|
| **Долгая загрузка** — стол через ~2 мин (`desktop.x11-ready elapsed=1m59.4`, r98) | 86 с — чтение/проверка 299 МБ слоёв с карты; ~29 с — холодный старт Xvfb/JWM/XFCE | карта появляется на 25-й секунде, читает 3-5,5 МБ/с (см. [sd-card-bottleneck](sd-card-bottleneck.ru.md)) |
| **Низкий FPS** | в простое ~205 % из 200 %: `init` 40,8 %, `exe` 48,9 %, Xvfb 20,9 % (r98-live-cpu) | каждый кадр — BGRA→YYUV на CPU (35-50 мс одного ядра), 25 Гц сравнение всего кадра, опрос кнопок с паузой 250 мкс |
| **Задержка ввода** — медиана ~320 мс (r83) | клик несёт фиксированные +77 мс (`input.py:73-74`: press 12 мс / release 65 мс) | кадр ищется опросом; PREEMPT_NONE + HZ=100 (до 10 мс на тик; выброс hrtimer 41 мс виден в QEMU [QEMU]) |

### Стоимость полного кадра (в r98) [STATIC]+[HYP]

сравнение 2×1,38 МБ (5,5-9 мс) + перекраска RGBA (≤4-6 мс) + кодирование 345 600 вызовов `color.RGBToYCbCr` soft-float (30-43 мс — самая дорогая часть) + запись 691 КБ в uncached scanout (4,6-6,9 мс) ≈ **35-50 мс одного ядра** при скане 25 Гц.

## 2. Кандидаты C1-C4: что меняют и в каком они состоянии

| Кандидат | Файл | Суть | Эффект (оценка) [HYP] | Состояние на 2026-12-05 |
|---|---|---|---|---|
| **C1** | `xdesktop_linux.go` | скан X-кадра без полной зеркальной копии RGBA: изменённые строки кодируются прямо из BGRA Xvfb (`encodeXRows`); `f.rgba` живёт только под курсором (`syncXCursor`) | −8-15 мс перекраски с полного кадра | **уже в дереве z50-linux** |
| **C2** | `lcd_pixels.go`, `menu_render_linux.go` | парный целочисленный энкодер `lcdYCbCrPair` — **бит-в-бит** равен stdlib (золотой тест `lcd_pixels_pair_test.go`, 200 000 случайных пар); `encodeXRows` — прямой BGRA→YYUV со skip-ом повторов | кодирование 30-43 → 10-15 мс; полный кадр ~40 → ~25-30 мс | **уже в дереве z50-linux** |
| **C3** | `journal_linux.go` | после `init.enter` консоль printk переводится на уровень 4 (`syscall.Klogctl`); bootargs-ключ `z50.loud` возвращает уровень из bootargs | −1,5-3,5 с ядра + снятие contention с чтением слоёв | **не в дереве**: доставляется патчем [`ui-candidates.patch`](../tools/ui-candidates/ui-candidates.patch) [PLANNED] |
| **C4** | `lcd_linux.go` | пауза реплея LCD из bootargs `z50.pokedelay_us=N` (по умолчанию 2000 мкс = прежнее поведение, минимум 100) | до −1,9 с реплея при `z50.pokedelay_us=300` | **не в дереве**: доставляется патчем [`ui-candidates.patch`](../tools/ui-candidates/ui-candidates.patch) [PLANNED] |

**Почему C1 и C2 не входят в патч.** Сверка файлов с деревом z50-linux (2026-12-05): `menu_render_linux.go` и `lcd_pixels_pair_test.go` совпадают с предложенными вариантами байт в байт, `lcd_pixels.go` отличается одним словом в комментарии, а `xdesktop_linux.go` содержит те же изменения, развитые дальше (инкрементальный скан строк с бюджетом времени, `syncXCursor` по `f.previous`, сервер видеоплоскости). Включать старые версии этих файлов в патч значило бы откатить более новые правки.

**Как применить C3 и C4.** Патч лежит в [tools/ui-candidates/](../tools/ui-candidates/README.ru.md) и применяется в корне репозитория z50-linux:

```
cd z50-linux
patch -p1 --dry-run < ../z50-cpu-perf/tools/ui-candidates/ui-candidates.patch
patch -p1 < ../z50-cpu-perf/tools/ui-candidates/ui-candidates.patch
```

Дальше сборка как обычно ([z50-linux, docs/build](https://github.com/n510z/z50-linux/blob/main/docs/build.ru.md)). C3 начинает действовать сразу после пересборки; C4 после той же пересборки настраивается через bootargs (`z50.pokedelay_us=300` — быстрее реплей LCD, смотреть `lcd.scanout-ready`; при сбое вернуть 2000), без новой пересборки. `z50.loud` в bootargs возвращает подробную консоль printk.

**Что проверено.** 2026-12-04, исходники комплекта linux-r98-responsive со всеми четырьмя кандидатами: хост-тесты **10/10 PASS**; кросс-сборка `GOOS=linux GOARCH=arm GOARM=7,softfloat` — ок (ELF ARMv7 soft-float, бит hard-float сброшен). 2026-12-05, текущее дерево z50-linux: патч C3+C4 применяется байт в байт, добавленный код компилируется для linux/arm soft-float, новый юнит-тест проходит (подробности и хэши базы — в README папки). Замер на хосте: полный кадр «swap+encode» 1,92 → 1,14 мс (×1,7) — для отношения, не для абсолютов. **На камере кандидаты не измерялись**: результатов на железе в репозитории не зафиксировано.

При этой работе дерево исходников комплекта не менялось: 2026-12-04 были подготовлены только файлы-кандидаты, 2026-12-05 — патч.

## 3. Остальные рычаги (14, сводка) — не сделаны [PLANNED]

| № | Рычаг | Эффект (оценка) [HYP] | Труд/риск |
|---|---|---|---|
| 1 | Damage-прямоугольник из XDamage (в `/damage` 16 Б: счётчик+rect; скан только затронутых строк; полный проход 1 раз/с) | сравнение 5,5-9 мс → 0,3-1 мс; `init` в простое 40 % → единицы % | средний |
| 2 | Маунт до проверки (SHA фоном; при несовпадении — размонтировать+баннер) | −52 с из критического пути | средний |
| 3 | X до media-слоя (apps.sfs фоном) | −25-28 с | низкий |
| 4 | Приглушить поллеры: `exmcu-rx` sleep 250 мкс → 4 мс / GPIO-флаг | −30-40 % одного ядра (48,9 % → ~10 %) | средний (кнопки +до 4 мс) |
| 5 | Задержки клика XTest 12/65 → 5/15 мс | −60-70 мс на клик | низкий |
| 6 | panel-touch 32 → 50 мс; usb-recovery stat раз в 3 с | −5-8 % ядра | низкий |
| 7 | Двойной буфер + флип по VF (`0x20145214`/RPGEN `0x20145224`) | без tearing | средний |
| 8 | Cached scanout + `__ARM_NR_cacheflush` перед present | −3-5 мс/кадр | средний (нужен flush каждый кадр) |
| 9 | Худой десктоп: без xfsettingsd/xfconfd; Clock без анимации | −4-6 % ядра, −1-2 с старта | низкий |
| 10 | Ядро r99: `-O2`, PREEMPT, HZ=250, PERF_EVENTS, NEON=n; Thumb-2 отдельно | −5-15 % времени ядра/стартов | средний |
| 11 | browser.py из sh вместо python3 (или venv в слой) | −5-10 с на открытие браузера | средний |
| 12 | WebKit/Xvfb 16-бит + `lcd-mode rgb565` | трафик X-кадра вдвое; конверсия может исчезнуть | средне-высокий (глюки 16-бит визуалов) |
| 13 | RGBA-скан-аут напрямую (`lcd-mode rgba`) | −40-50 % CPU пути UI | низкий (см. [missed-accelerations](missed-accelerations.ru.md)) |
| 14 | Скан-аут через DMA/спрайты OSD | см. [missed-accelerations](missed-accelerations.ru.md) | средний |

## 4. План по этапам [PLANNED]

План предложен; решение о выполнении ещё не принято.

- **Этап A** (сразу, без сборок): замер загрузки; идентификация поллеров (`cat /proc/{1,79,81,82,105}/cmdline` + `stat` с интервалом 60 с); скорость карты (`sha256` DESK93); `write /run/lcd-mode rgba bars`; дочитать тактовые окна (порции по 0x10 с журналом); HDMI только-чтение (R5).
- **Этап B** (один комплект r99): bootargs `loglevel=3`; `z50.sdhandover_ms=`; кандидаты C3/C4 (C1/C2 уже в дереве); задержки XTest; X до media; такт карты; поллер кнопок; ядро `-O2`/PREEMPT/HZ=250/PERF_EVENTS/NEON=n; Thumb-2 отдельно.
- **Этап C**: RGBA scan-out в Go (нейтрализовать GRY2R, перестановки IPO).
- **Этап D**: HDMI (регламенты R5→R6 в отчёте [`probes-hdmi\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/probes-hdmi/REPORT-RU.md) рабочего окружения).
- **Этап E**: разгон — только чтение (см. [overclock-dead-ends](overclock-dead-ends.ru.md)).

## 5. Критерии успеха серии [HYP]

Целевые значения (не достигнутые результаты): `x11-ready` ≤ 65 с; полный кадр стола ≤ 25 мс (по `perf max_cursor_us`); `init`/`exe81` в простое < 10 % каждый; `sha256 DESK93` ≥ 10 МБ/с при тихой консоли.

## 6. Первоисточники

Документы и журналы рабочего окружения проекта; в репозиторий они не входят, кроме патча в `tools/ui-candidates/`.

- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\ui-perf\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/REPORT-RU.md) — полный разбор (путь кадра по шагам, проценты, google.com по секундам, план измерений §6).
- workspace: [`isledovania/2026-12-04-perf-overclock/ui-perf/candidates`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/ui-perf/candidates) — первичные файлы кандидатов C1-C4 и дифф от 2026-12-04 (копия диффа — `tools/ui-candidates/r98-ui-candidates.diff`).
- workspace: [`Z:\proshivka\isledovania\2026-12-04-perf-overclock\probes-hdmi\REPORT-RU.md`](https://github.com/n510z/z50-open-gate/blob/main/collection/workspace-archive/isledovania/2026-12-04-perf-overclock/probes-hdmi/REPORT-RU.md) — регламенты HDMI (этап D).
- workspace: [`линукс/out/camera-runs`](https://github.com/n510z/z50-open-gate/tree/main/collection/workspace-archive/linux-r1-r102/out/camera-runs) — камерные журналы r83/r88/r98.
