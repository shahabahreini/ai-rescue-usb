# Architecture

Two programs share this repository.

- `rescuekit` runs on the stick. It is packed as one zipapp.
- `rescuebuild` runs on your computer and makes the stick. It uses `rescuekit` for shared types, the
  theme and the verified agent download.

## Who can do what

```text
agent (user "agent")  --read-->     broker (root)  --reads-->   locked disks
agent                 --propose-->  broker  -->  queue (root only)
person at the keyboard  -->  approval (root)  --writes-->  one disk, then locked again
```

| Layer | What it stops | Where |
| --- | --- | --- |
| Unix user without groups for disks, `no_new_privs`, polkit rule | The agent opening a disk or controlling a service | `agents/launcher.py`, `00-rescue.rules` |
| udev rule and `rescue-lockdown.service` | Any write, also to a disk plugged in later | `10-rescue-lock.rules`, `disks/devices.py` |
| Fixed list of read operations | Shell strings, secrets, paths outside the system | `broker/readers.py` |
| Frozen proposal with a digest | A command that changes after you read it | `repair/proposals.py` |
| Rules that refuse a harmful repair | Wiping a device with data, or a repair for another system | `repair/safeguards.py` |
| Typed disk ID, identity check, backup | The wrong disk | `repair/approval.py` |
| systemd unit with a device allow list | An approved command writing anywhere else | `repair/sandbox.py` |
| Agent policy files | A second layer only | `rescuebuild/image/policies.py` |

A read-only flag does not bind root: root can clear it. That is why approved commands also run under
the kernel's device allow list.

The privileged code uses only the Python standard library. A test fails if it imports the interface.

**What this does not protect against:** a person approving a harmful command for the right disk, someone
who already controls the hardware or firmware, and a `chroot` repair that runs a program from a
compromised system. The review screen warns about the last one.

## How a fault is found

1. `systems/` finds every installed system, and puts its subvolumes, `/boot` and EFI partition together.
2. `diagnostics/` checks each one: firmware entries, loaders, menus, kernels, initramfs contents,
   settings, packages and the last start.
3. `playbooks/` explains each finding, and is searched with what the person sees on the screen.
4. If nothing fits, the report gives what is still useful: the last start, the last package changes, and
   the stages of a startup to work through.
5. `repair/safeguards.py` refuses commands that do not fit the system that was found.

## Where to add things

| To add | Change |
| --- | --- |
| A check in the report | One function in `diagnostics/collectors.py`, listed in `COLLECTORS` |
| A check of installed Linux systems | One function in `diagnostics/linux.py`, called in `check_linux` |
| A known problem | One entry in a TOML file in `playbooks/`, then `python scripts/list_problems.py` |
| A rule that refuses a harmful repair | One check in `repair/safeguards.py` |
| A distribution or boot loader in the tests | `container/boot_fixtures.py` and `vm/boot_faults.py` |
| Something an agent can read | One entry in `READ_OPERATIONS` in `broker/readers.py` |
| A filesystem | One line in `FILESYSTEMS` in `disks/mounts.py`, and a test disk in `container/fixtures.py` |
| An agent | One `AgentSpec` in `agents/registry.py`, its package and its policy file |
| A page in the boot menu | One `View` in `tui/views/`, listed in `tui/app.py` |
| A build option | A field in `config/schema.py`, a rule in `config/rules.py`, a widget in `tui/steps.py` |
| A model | One table in `models.toml` |

## Building

`container/builder.Dockerfile` pins the base image by digest and all packages by an Arch Linux Archive
date. Inside it, `rescuebuild.image.profile` copies Archiso's `releng` profile and applies the
differences in `profile/`. If `releng` drops something that `packages.remove` or `paths.remove` names,
the build stops, so an upstream change is never missed.

A local model is placed next to the compressed system on the ISO, not inside it. Archiso copies the
system to RAM, and the model must not go with it.
