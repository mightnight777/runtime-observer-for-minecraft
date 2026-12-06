**Minecraft Runtime Observer — by NeverSleep Studio**

*Give your coding agent eyes inside Minecraft.*

An independent NeverSleep Studio project. No affiliation with, endorsement by, or approval from Mojang or Microsoft.

[Русский](README.ru.md)

Collect screenshots, targeted log excerpts, and passive Mineflayer telemetry from authorized Minecraft Java Edition tests. Use the same skill in Codex and Claude Code, or run the collector directly. Compare what the client displayed with what the server recorded at the same stage of a test.

## Install

Download and extract the source archive, then open a terminal in its root. The installers copy the skill into your user profile. Choose `codex`, `claude`, or `both`. Use a new agent session after installing.

**Linux · Bash**

```bash
bash install.sh both
```

**Windows · PowerShell 5.1+**

```powershell
.\install.ps1 both
```

If your PowerShell execution policy blocks the downloaded script, review it and use the manual installation below. See [Microsoft's execution policy documentation](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies?view=powershell-5.1).

For manual installation, the destination is `~/.agents/skills/minecraft-runtime-observer` for Codex or `~/.claude/skills/minecraft-runtime-observer` for Claude Code. Copy `SKILL.md`, `LICENSE`, `requirements-image.txt`, the `agents/` and `references/` directories, and the two runtime scripts from `scripts/`. The installers refuse to replace an existing skill. To upgrade, move the old installation outside the skills directory and run the installer again.

The collector requires Python 3.11+. Log collection uses the standard library. For screenshots, install Pillow in a virtual environment using `requirements-image.txt`. The Node.js 22+ adapter is optional and attaches to an existing Mineflayer bot.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-image.txt
```

In Windows PowerShell, use `py -3 -m venv .venv` and `.\.venv\Scripts\python.exe -m pip install -r requirements-image.txt`. Invoke the collector with that environment's Python when collecting frames. In Codex or Claude Code, give the agent the interpreter path if it differs from its default Python.

## Use it with an agent

- **Codex** · `$minecraft-runtime-observer` Inspect my local UI test. Use the fresh client screenshot and `logs/latest.log` from this run. Check whether the expected menu opened.
- **Claude Code** · `/minecraft-runtime-observer` Inspect my local UI test using the fresh client screenshot and `logs/latest.log`. Compare the frame and log events before giving a verdict.

Give the agent the paths to the actual files and the expected outcome. For headless tests, use [passive Mineflayer telemetry](references/mineflayer.md) and logs. A VM console or standalone bot render gives a different view from the real Minecraft client. See [capture backends](references/backends.md) for image import, libvirt and VirtualBox.

## Use the CLI

From the repository root, capture a baseline, run the test action, then collect a snapshot. Replace the sample paths with those from the test. On Windows, replace `python3` with `py -3` for log-only runs or use the virtual environment's interpreter for image capture.

```bash
python3 scripts/observer.py inspect
python3 scripts/observer.py baseline --run-id menu-demo --out demo-run/baseline.json --log server=logs/latest.log
python3 scripts/observer.py snapshot --run-id menu-demo --stage after --out demo-run/after --baseline demo-run/baseline.json --log server=logs/latest.log
```

Add `--image frames/after.png --image-kind real-client-screen --require-image` to import a fresh client screenshot. Open `screen.png` and read `evidence.json` alongside the excerpts. Exit code `2` means partial evidence or invalid input. A complete copy of the requested evidence leaves the scenario verdict to the reviewer. See the [collector guide](references/collector.md) for limits and status fields.

![Screenshot of a log baseline and a snapshot collected from a synthetic test](docs/screenshots/collector.png)

![Screenshot of passive telemetry recorded from a synthetic bot fixture](docs/screenshots/telemetry.png)

## Privacy and licensing

Use an operator-owned output directory and review evidence before sharing it. Snapshots can contain usernames, paths, chat, or anything visible in the selected window. Text redaction is best effort. Screenshots preserve visible content. The collector reads explicit files, or uses your existing access to an explicitly selected VM. The Mineflayer adapter observes an existing process and writes local JSONL.

The project is licensed under [MIT](LICENSE). See [third-party licenses](THIRD_PARTY.md) for optional tools and runtimes. Minecraft is a trademark of its respective owner.
