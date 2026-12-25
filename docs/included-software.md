# Software in the images

The code in this repository is GPL-3.0-or-later, with the credit terms in [`NOTICE`](../NOTICE). An image also contains software by others, each under
its own licence. The images are based on Arch Linux and are not made or supported by it.

| Part | Where it comes from | Source code |
| --- | --- | --- |
| Packages | Arch Linux, unchanged, from the snapshot date in the file name | [Package recipes](https://gitlab.archlinux.org/archlinux/packaging/packages), which name each source, and [source packages](https://sources.archlinux.org/sources/) |
| Start-up profile | Archiso's `releng`, changed by [`profile/`](../profile) | [Archiso](https://gitlab.archlinux.org/archlinux/archiso) |
| Codex | Arch Linux package `openai-codex`, Apache-2.0 | [openai/codex](https://github.com/openai/codex) |
| OpenCode | Arch Linux package `opencode`, MIT | [anomalyco/opencode](https://github.com/anomalyco/opencode) |

- **Exact versions:** each release has a `.packages.txt` file with every package. On the stick, licence
  texts are in `/usr/share/licenses`.
- **Claude Code** is not in a public image. It downloads from Anthropic on your request, under
  Anthropic's terms.
- **Local models** are only in images you build yourself. [`models.toml`](../models.toml) names each
  file, its licence and its checksum.

Cannot find the source of something in a release?
[Open an issue](https://github.com/shahabahreini/ai-rescue-usb/issues) and name the package. You will get it.
