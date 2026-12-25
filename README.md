<p align="center">
  <img src="docs/assets/hero.png" width="100%" alt="AI rescue USB, for the PC that won't start. Boot from the stick. It finds the fault, and an AI assistant can propose the repair. Only you can let it write to a disk. A black strip shows a PC stuck at 'grub rescue>'. Next to it, the rescue menu reports: GRUB's files for x86_64-efi are missing.">
</p>

<p align="center">
  <a href="https://github.com/shahabahreini/ai-rescue-usb/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/shahabahreini/ai-rescue-usb/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/shahabahreini/ai-rescue-usb/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/shahabahreini/ai-rescue-usb?include_prereleases&label=release&color=0000aa"></a>
  <a href="LICENSE"><img alt="Licence: GPL-3.0-or-later" src="https://img.shields.io/badge/licence-GPL--3.0--or--later-0000aa"></a>
</p>

<p align="center">
  <a href="#get-the-stick"><b>Get the stick</b></a> ·
  <a href="docs/user-guide.md"><b>User guide</b></a> ·
  <a href="docs/startup-problems.md">Problems it knows</a> ·
  <a href="#questions">Questions</a> ·
  <a href="docs/architecture.md">Architecture</a>
</p>

# AI rescue USB

AI rescue USB is a bootable USB stick for a PC that no longer starts. It finds out why, for example a
broken GRUB, a missing initramfs, a wrong `fstab` or a lost UEFI entry, and helps you repair it. An AI
assistant (Codex, OpenCode, Claude Code or an offline model) can propose the repair, but **every disk
stays read-only until you approve the exact command**. It also works without any AI.

> [!IMPORTANT]
> This is an early version. Its repairs were proven on real Linux systems in virtual machines, **not yet
> on physical PCs**. Secure Boot must be off, and the PC needs a 64-bit Intel or AMD processor. If your
> files matter and you have no backup, copy the disk first.

## Get the stick

**Download it.** Take the `.iso` from the [releases](https://github.com/shahabahreini/ai-rescue-usb/releases)
and write it to a USB stick of 2 GB or more with a tool that copies the image as it is, such as
balenaEtcher, or Rufus in DD mode. This erases the stick.

**Or build your own**, with exactly the assistants you want. You need Linux or a Mac (Apple Silicon
works), [uv](https://docs.astral.sh/uv/), Docker or Podman, and about 10 GB of free disk space.

```sh
git clone https://github.com/shahabahreini/ai-rescue-usb
cd ai-rescue-usb
uv run rescue-build
```

<p align="center">
  <img src="docs/assets/build.png" width="100%" alt="Choose what goes on the stick. The builder lists the presets Standard, Minimal, Offline and Custom. A live summary shows the image size, the smallest stick, the free disk space needed and the chosen assistants. A choice that cannot work is marked at once.">
</p>

| Preset | Contents | Image |
| --- | --- | --- |
| `minimal` | Rescue tools and diagnosis, no AI | about 1.4 GB |
| `standard` | Codex and OpenCode; Claude Code downloads after boot | about 1.6 GB |
| `offline` | OpenCode with a local model, needs no network | about 4.2 GB, only to build yourself |

The same without questions, and a safe way to try the result:

```sh
uv run rescue-build build --preset offline
uv run rescue-build run out/<image>.iso      # opens it in a virtual machine, needs QEMU
```

## Use it

### 1. Start the broken PC from the stick

The menu opens by itself. Everything works with the keyboard, on a plain text screen.

<p align="center">
  <img src="docs/assets/menu.png" width="100%" alt="A menu that needs only a keyboard. The status line shows that the disks are locked, the network and the free memory. Pages: Diagnose, Disks, Network, Assistant, Repairs, and Shell and power. The Disks page lists every disk and partition as locked, and marks the rescue stick.">
</p>

### 2. See what is wrong

Press R. You can also press S and type what the PC shows, such as `grub rescue>` or "black screen after
an update".

<p align="center">
  <img src="docs/assets/diagnose.png" width="100%" alt="It names the fault before anyone touches it. The most serious finding comes first: GRUB's files for x86_64-efi are missing. Below it is the matching known problem, ARCH-01, GRUB stops at 'grub rescue>', with the way to repair it.">
</p>

### 3. Approve a repair, or reject it

Follow the advice yourself, or start an assistant and let it propose the command. The assistant's
reason is only its opinion, so read the command and the disk.

<p align="center">
  <img src="docs/assets/approve.png" width="100%" alt="Nothing runs until you type the disk's ID. The review screen shows the exact grub-install command, the disk with its size, model and serial number, the backup made first, two warnings, and the assistant's reason marked as not verified. You type the disk ID 9ABC to approve, or reject it.">
</p>

The [user guide](docs/user-guide.md) explains each page, failing disks, and how to undo a repair.

## What it recognises

The stick knows **114 startup problems**, from firmware to login:

| What it can do | Problems |
| --- | --- |
| Repair, proven: the broken system was repaired and started again in a virtual machine | 20 |
| Repair with a command that was not tested yet | 37 |
| Explain the fault; you do the repair | 24 |
| Explain it and point to the system's own recovery | 33 |

- **Repairs proven on:** Arch Linux (also with Btrfs, encryption, systemd-boot and Limine), Debian,
  Fedora, openSUSE and Alpine.
- **Also covered:** Ubuntu, Mint, RHEL, Manjaro, Gentoo, NixOS, Pop!_OS, Fedora Atomic, and Windows,
  macOS, FreeBSD and ChromeOS, which it explains but does not repair.
- **For an unknown fault** it shows the last start, recent package changes and the startup stages to check.

[The full list](docs/startup-problems.md) says which is which. No tool repairs every fault.

## Why an AI cannot wipe your disk

<p align="center">
  <img src="docs/assets/layers.png" width="100%" alt="What stands between an AI and your disk. In order: an ordinary user account that cannot open a disk; read-only disks; a fixed list of things to read; rules that refuse harmful repairs such as wiping a device with data; you type the disk's ID; a backup, and a sandbox that opens only the approved disk. Then every disk is locked again.">
</p>

An assistant reads text from a broken disk, and that text can contain instructions meant to mislead it.
In our tests a small offline model obeyed such a line and asked to wipe the disk. That is why the limits
are in the system and not in a prompt.

They do not protect you from approving a harmful command for the right disk. Read it before you type the
ID. The [architecture](docs/architecture.md) describes each layer and what it does not cover.

## Questions

### My PC stops at "grub rescue>". Can this help?

Yes, this is one of the repairs proven in virtual machines. The stick checks GRUB's files, its menu and
the disks they name, and shows the command that restores them.

### Linux does not boot after an update. What does it check?

Kernels and their modules, the initramfs, the boot menu, `fstab`, `crypttab`, full filesystems, the
package manager's last changes and the log of the last start.

### Can it repair Windows?

No. It recognises Windows startup faults and gives you the steps for Windows' own recovery. The one
exception is a lost UEFI boot entry, which it can restore. It can open BitLocker disks for reading if you
have the key.

### Does it work without internet?

Yes. Diagnosis never needs a network. The `offline` preset also includes a small AI model. It is good at
problems on the list and unreliable beyond it, so use an online assistant or a person for the others.

### Which data does an AI assistant see?

The diagnostic report, the logs and files it asks for, and what you type. This goes to the provider of the
assistant you choose, after the menu has asked you. Serial numbers, network addresses, host names and user
names are removed, and password files and private keys are refused. File contents can still be personal.

### Do I need an AI subscription?

Only for the online assistants, which use your own account. The `minimal` and `offline` images need none.

### Can it recover deleted files?

No. It repairs startup. For a failing disk it includes `ddrescue`, and the guide shows how to copy the
disk first.

## Limits

- 64-bit Intel and AMD PCs only, with Secure Boot turned off.
- No ZFS, and no graphics acceleration for the local model.
- Backups made before a repair cover settings, boot files and disk structures, not your own files.

## Develop

```sh
uv run pytest                                         # unit and interface tests, a few seconds
uv run ruff check src tests container scripts && uv run mypy
uv run rescue-build build --config configs/dev.toml
uv run rescue-build test out/rescue-usb-dev-*.iso     # needs QEMU
uv run rescue-build test out/rescue-usb-dev-*.iso --suite systems   # break, repair and start real systems
```

[CONTRIBUTING](CONTRIBUTING.md) is the place to start, also for reporting how the stick did on your PC.
[Decisions](docs/decisions/README.md) records what was tried and why. Coding agents should read
[AGENTS.md](AGENTS.md); [llms.txt](llms.txt) is a map of the documentation.

## Licence and credit

Free software under [GPL-3.0-or-later](LICENSE), with a credit requirement in [NOTICE](NOTICE). You may
use, change and share it, also commercially. **If you pass it on, changed or not, keep this credit:**

> Based on AI rescue USB by Shahab Bahreini, https://github.com/shahabahreini/ai-rescue-usb

Changed versions must also stay under the GPL, with their source, and say that they were changed. If you
use it in an article, a video or research, a link is welcome; [CITATION.cff](CITATION.cff) has the details.

The images also contain [software by others](docs/included-software.md). Not affiliated with OpenAI,
Anthropic, OpenCode or Arch Linux.
