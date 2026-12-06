# Third-party software

This repository ships the observer scripts and documentation. Install optional tools and runtimes separately, under their respective terms.

| Component | Purpose | Upstream license |
| --- | --- | --- |
| Pillow | Optional image decoder and PNG writer | [MIT-CMU](https://github.com/python-pillow/Pillow/blob/13.0.0/LICENSE) |
| Mineflayer | Optional application hosting the telemetry adapter | [MIT](https://github.com/PrismarineJS/mineflayer/blob/master/LICENSE) |
| libvirt / virsh | Optional console screenshot backend | [LGPL-2.1-or-later](https://libvirt.org/governance.html) |
| VirtualBox Base Package | Optional console screenshot backend | [GPL-3.0](https://www.oracle.com/virtualization/technologies/vm/downloads/virtualbox-downloads.html) |
| CPython | Collector runtime | [PSF License and bundled notices](https://docs.python.org/3/license.html) |
| Node.js | Telemetry runtime | [MIT and bundled notices](https://github.com/nodejs/node/blob/main/LICENSE) |
| Bash | Linux installer shell | [GPL-3.0-or-later](https://www.gnu.org/software/bash/) |
| PowerShell | Windows installer shell | [PowerShell 7 source license](https://github.com/PowerShell/PowerShell/blob/master/LICENSE.txt). Windows PowerShell 5.1 is provided with Windows. |

Pillow wheels can include native libraries under separate terms. The upstream wheel supplies their notices. The optional VirtualBox Extension Pack is unnecessary for this project. Codex and Claude Code load the skill as a directory and are distributed by their respective providers.
