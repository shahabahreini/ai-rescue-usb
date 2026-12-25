# AI rescue USB

A bootable USB stick that diagnoses a PC that no longer starts, and repairs it only after you approve
the exact command. An AI assistant can help, but it can never write to a disk itself.

- **Every disk is read-only from the first moment.** The assistant runs as an unprivileged user
  without access to any disk. This is enforced by the kernel, not by a prompt.
- **You approve each repair.** You see the exact command, the disk and the backup plan, and type the
  disk's ID. The command can then open that one disk and nothing else.
- **You choose what is inside.** Codex, OpenCode, Claude Code, an offline model, or no AI at all.

## Build an image

You need [uv](https://docs.astral.sh/uv/), Docker or Podman, and about 10 GB of free disk space. It
works on Linux and macOS, including Apple Silicon.

```sh
uv run rescue-build
```

The builder asks what the image should contain, shows its size as you choose, builds it and can write
it to a USB stick. The same without questions:

```sh
uv run rescue-build build --preset standard        # or minimal, offline
uv run rescue-build build --config configs/my-usb.toml
uv run rescue-build run out/<image>.iso            # try it in a virtual machine
```

| Preset | Contents | Size |
| --- | --- | --- |
| `minimal` | Rescue tools and diagnosis, no AI | about 1.4 GB |
| `standard` | Codex and OpenCode; Claude Code downloads after boot | about 1.6 GB |
| `offline` | OpenCode with a local model, needs no network | about 4.2 GB |

## Use it

Start the broken PC from the stick. The menu opens by itself. The [user guide](docs/user-guide.md)
explains each step.

## What it recognises

114 startup problems of Linux distributions, Windows, macOS, FreeBSD and ChromeOS, from firmware to
login. 20 of them were broken, found and repaired in virtual machines. For the others the tool explains the
repair, or the way to the system's own recovery. [The list](docs/startup-problems.md) says which is
which. No tool repairs every fault: for an unknown one it narrows down the cause.

## Develop

```sh
uv run pytest                       # unit and interface tests, a few seconds
uv run ruff check src tests container && uv run mypy
uv run rescue-build build --config configs/dev.toml
uv run rescue-build test out/rescue-usb-dev-*.iso     # needs QEMU
uv run rescue-build test out/rescue-usb-dev-*.iso --suite systems   # break, repair and start real systems
```

[Architecture](docs/architecture.md) describes the parts and where to add things.
[Decisions](docs/decisions/) records what was tried and why.

## Limits

- 64-bit Intel and AMD PCs only. Secure Boot must be turned off.
- No ZFS, and no graphics acceleration for the local model.
- Diagnostic data goes to the provider of the assistant you choose. The menu says so and asks first.

GPL-3.0-or-later. Not affiliated with OpenAI, Anthropic, OpenCode or Arch Linux.
