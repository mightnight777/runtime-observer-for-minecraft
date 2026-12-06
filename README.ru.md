**Minecraft Runtime Observer — by NeverSleep Studio**

*Give your coding agent eyes inside Minecraft.*

Независимый проект NeverSleep Studio. Mojang и Microsoft с ним не связаны и не одобряли его.

[English](README.md)

Собирайте скриншоты, фрагменты логов и пассивную телеметрию Mineflayer из разрешённых тестов Minecraft Java Edition. Скилл работает в Codex и Claude Code. Сборщик можно запускать отдельно, чтобы сопоставлять кадры клиента и события сервера по этапам теста.

## Установка

Распакуйте архив исходников и откройте терминал в корне проекта. Установщики копируют скилл в профиль пользователя. Допустимые варианты — `codex`, `claude` и `both`. После установки запустите новую сессию агента.

**Linux · Bash**

```bash
bash install.sh both
```

**Windows · PowerShell 5.1+**

```powershell
.\install.ps1 both
```

Если политика PowerShell блокирует скачанный скрипт, просмотрите его и воспользуйтесь ручной установкой ниже. Подробнее в [документации Microsoft](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies?view=powershell-5.1).

Для ручной установки скопируйте `SKILL.md`, `LICENSE`, `requirements-image.txt`, каталоги `agents/` и `references/` и два исполняемых скрипта из `scripts/` в `~/.agents/skills/minecraft-runtime-observer` для Codex или `~/.claude/skills/minecraft-runtime-observer` для Claude Code. Установщики сохраняют существующую копию. Для обновления переместите старую копию за пределы каталога скиллов и запустите установщик снова.

Сборщику нужен Python 3.11+. Для чтения логов достаточно стандартной библиотеки. Для работы со скриншотами установите Pillow в виртуальное окружение через `requirements-image.txt`. Необязательный адаптер требует Node.js 22+ и подключается к уже созданному боту Mineflayer.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-image.txt
```

В Windows PowerShell используйте `py -3 -m venv .venv` и `.\.venv\Scripts\python.exe -m pip install -r requirements-image.txt`. Для скриншотов запускайте сборщик через Python из этого окружения. Если агент использует другой Python, передайте ему путь к нужному интерпретатору.

## Использование с агентом

- **Codex** · `$minecraft-runtime-observer` Проверь мой локальный тест интерфейса. Возьми свежий кадр клиента и `logs/latest.log` этого прогона. Проверь, открылось ли нужное меню.
- **Claude Code** · `/minecraft-runtime-observer` Проверь мой локальный тест интерфейса по свежему кадру клиента и `logs/latest.log`. Сопоставь кадр и события в логе перед выводом.

Укажите фактические пути и ожидаемый результат. Для тестов без графического клиента используйте [пассивную телеметрию Mineflayer](references/mineflayer.md) и логи. Консоль ВМ и отдельный рендер бота показывают другие источники данных. Смотрите [способы захвата](references/backends.md) для импорта кадров, libvirt и VirtualBox.

## Использование через CLI

Из корня репозитория запишите начальные смещения логов, выполните тестовое действие и соберите снимок. Подставьте пути из своего теста. Для сбора только логов в Windows замените `python3` на `py -3`. Для скриншотов используйте интерпретатор виртуального окружения.

```bash
python3 scripts/observer.py inspect
python3 scripts/observer.py baseline --run-id menu-demo --out demo-run/baseline.json --log server=logs/latest.log
python3 scripts/observer.py snapshot --run-id menu-demo --stage after --out demo-run/after --baseline demo-run/baseline.json --log server=logs/latest.log
```

Для импорта свежего кадра клиента добавьте `--image frames/after.png --image-kind real-client-screen --require-image`. Откройте `screen.png` и просмотрите `evidence.json` вместе с фрагментами логов. Код `2` означает частичный сбор или ошибку параметров. Даже при полном сборе результат теста определяет проверяющий. Ограничения и поля результата описаны в [справке по сборщику](references/collector.md).

![Скриншот начальных смещений логов и снимка синтетического теста](docs/screenshots/collector.png)

![Скриншот пассивной телеметрии синтетического бота](docs/screenshots/telemetry.png)

## Конфиденциальность и лицензия

Выберите каталог результатов, доступ на запись в который есть у оператора. Перед передачей проверьте каждый артефакт. В них могут остаться имена игроков, пути, чат и всё видимое содержимое окна. Текстовая маскировка покрывает распространённые форматы. Скриншоты сохраняют содержимое кадра. Сборщик читает явно заданные файлы или использует существующий доступ к указанной ВМ. Адаптер Mineflayer наблюдает за существующим процессом и записывает локальный JSONL.

Проект распространяется под [MIT](LICENSE). Лицензии дополнительных инструментов и сред выполнения перечислены в [THIRD_PARTY.md](THIRD_PARTY.md). Minecraft является товарным знаком своего правообладателя.
