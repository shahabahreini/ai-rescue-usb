# User guide

## Start from the stick

1. Plug the stick into the broken PC and switch it on. Open the boot menu, usually with F12, F10, F9
   or Esc, and choose the USB stick.
2. If the PC refuses it, turn **Secure Boot** off in the firmware setup. **If the PC uses BitLocker,
   find the recovery key first**: Windows can ask for it at its next start.
3. Choose **AI rescue USB**. With less than 4 GB of memory, choose the "little RAM" entry and leave
   the stick plugged in.

## The menu

Move with the arrow keys and Enter, or press the number of a page. F1 goes back to the menu. The bar
at the top always shows whether the disks are locked.

**1 Diagnose.** Press R. It looks at every installed system on every disk, and changes nothing. The most
serious finding comes first, with what to do about it. **Press S and type what the screen shows when
the PC fails**: the tool then lists the known problems that fit. With one installed system, that one is
selected for you.

**2 Disks.** Press Enter on the partition with the broken system, so its files and logs can be read.
Press U for an encrypted one (LUKS or BitLocker), and V to find LVM volumes and RAID arrays.

**3 Network.** Only needed for online assistants. Ethernet connects by itself.

**4 Assistant.** Choose one, press L to log in, then Enter to start. The login page shows an address and
a code: open it on your phone. Codex needs device login to be allowed in the ChatGPT security settings.
Inside, F1 is the assistant, F2 the repairs and F10 closes it.

**5 Repairs.** Everything an assistant wants to change waits here. Read the command and the disk, not
only the reason: the reason is the assistant's own text. Type the disk ID to run it
(for a command that can erase data, `ERASE` and the disk ID), or press Ctrl+R to
reject it. A command that would wipe a device with data on it is refused before you see it. All disks
are locked again afterwards, and the system is checked once more. "No known problem
is left" is a good sign, but only a restart proves that the PC starts.

**6 Saved keys.** Only in images built with this option. An encrypted partition on the stick for API
keys and backups. **Without it, backups are only in RAM and are gone when you switch off.**

**7 Shell, power.** A root shell. Alt+F2 opens another one at any time: log in as `root`,
without a password.

## If a disk is failing

If Diagnose says that a disk is failing, do not repair it. Each read can make it worse. Connect a
healthy disk of at least the same size and copy the failing one from the root shell:

```sh
lsblk -o NAME,SIZE,MODEL,SERIAL          # be sure which disk is which
blockdev --setrw /dev/HEALTHY
ddrescue -f -n /dev/FAILING /dev/HEALTHY /root/rescue.map
```

This erases the healthy disk. Then repair the copy.

## Undo a repair

Each repair leaves a folder with what it saved: on the encrypted partition under `backups/`, otherwise
in `/run/rescue/backups/`.

| File | Contents | Restore with |
| --- | --- | --- |
| `sda.sfdisk` | Partition table | `sfdisk /dev/sda < sda.sfdisk` |
| `sda.first-1MiB.img` | Boot sector and start of the disk | `dd`, after checking the target twice |
| `sda3.luks-header.img` | LUKS header | `cryptsetup luksHeaderRestore` |
| `sda1.img.gz` | EFI partition | `gzip -dc sda1.img.gz > /dev/sda1` |
| `etc.tar.gz`, `boot.tar.gz` | Settings and boot files of the system | `tar`, into the mounted system |
| `firmware-entries.txt` | The firmware's boot entries | `efibootmgr`, by hand |
| `original-file` | The file that was replaced | Copy it back |

If a folder has `boot.unchanged-since.txt` instead, that file names the earlier folder with the same files.

**These backups do not contain your files.** They cover disk structures, settings and boot files only.

## Windows, macOS, FreeBSD and ChromeOS

The stick recognises them and checks what it can, such as the Windows boot files, boot configuration and
registry. It does not repair them, apart from a lost firmware entry: their own recovery does that
better. The finding gives you the steps.

[Startup problems](startup-problems.md) lists everything the tool knows.
