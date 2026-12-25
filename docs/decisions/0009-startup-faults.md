# Startup faults: what is covered, and how it was proven

**Question:** Can the tool recognise the reported startup problems of common systems, repair them, and
still help with a problem it does not know?

**Choice:** A catalogue (`playbooks/`) and checks of the installed systems, not a list of automatic
repairs. Each problem has a support level. **"Tested" is only allowed for a problem that the VM suites
break, find, repair and start again.** A unit test enforces this. The full list is in
[startup problems](../startup-problems.md).

**How it was tested:** The suites `grub` and `systems` install real systems and break each in one way.
Every fault must pass four steps: the system does not start, the report names the cause and the right
playbook, the repair goes through the normal approval, and the system starts by itself without a warning.
A healthy copy of each system must give no warning at all.

| Suite | Systems | UEFI | BIOS |
| --- | --- | --- | --- |
| `grub` | Arch Linux with GRUB | 11 of 11 | 13 of 13 |
| `systems` | Fedora 43; Arch with Btrfs subvolumes, systemd-boot and Limine | 12 of 12 | |
| `systems` | Debian, openSUSE Leap 16, Alpine; Arch with LUKS and LVM | | 10 of 10 |

The numbers are broken systems that started again after the repair, on the `standard` image. The suites need
about 25 GB of free space and one to two hours on a Mac, so they are not part of CI: the runners are
too small. Run them before a release.

**What the tests found that unit tests did not:**

- `grub-install` without the whole disk reports success and writes a GRUB that cannot start.
  `bootctl` stops for the same reason. Both now require `--device` with the disk.
- Repairs on Debian, openSUSE and Alpine failed without a message, because their tools are in
  `/usr/sbin` and systemd searched the folders of the rescue system.
- Healthy Fedora and openSUSE were reported as damaged because README files were missing.
- Encrypted volumes stayed read-only after an approval.
- In one of more than 20 starts, the rescue system got no network address. Eight repeated starts did
  not show it again, and the cause is unknown. The self-test now records the network state.

**Problems that the catalogue does not contain:** the report says so (LX-13), and gives the last start,
the last package changes, damaged packages and the stages to work through. This helps a person or an
assistant to narrow the cause down. It does not guarantee a repair.

**Limits**

- Windows, macOS, FreeBSD and ChromeOS are recognised and explained, not repaired. The Windows checks
  ran on a disk with made-up damaged files, not on a real Windows.
- NixOS, OSTree systems, Gentoo and Pop!_OS have checks and playbooks, but no test on a real system.
- Secure Boot, real firmware and physical disks were not tested. Emulated firmware forgives more than
  real firmware does.
- Some sources refuse automated readers. Those playbooks are marked "not re-read" and rest on the
  research document alone.
