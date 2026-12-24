# Startup problems

Made from `src/rescuekit/playbooks/` by `scripts/list_problems.py`. Do not edit it here.

| Support | Meaning | Problems |
| --- | --- | --- |
| tested | found and repaired in virtual machines, and the system started afterwards | 0 |
| assisted | found or explained, with a repair that was not tested | 57 |
| diagnose | found or explained; you do the repair | 24 |
| handoff | explained; the system's own recovery repairs it | 33 |

"Not re-read" means that the source could not be opened when the entry was written.

## Alpine

| | Problem | Support | Source |
| --- | --- | --- | --- |
| ALP-01 | The initramfs is missing or wrong | assisted | [link](https://wiki.alpinelinux.org/wiki/Initramfs_init), not re-read |
| ALP-02 | The initramfs cannot open a Btrfs root | assisted | [link](https://wiki.alpinelinux.org/wiki/Btrfs), not re-read |
| ALP-03 | Btrfs volumes are not found later in startup | assisted | [link](https://wiki.alpinelinux.org/wiki/Btrfs), not re-read |
| ALP-04 | Settings or packages vanish after a restart | diagnose | [link](https://wiki.alpinelinux.org/wiki/Diskless_Mode), not re-read |
| ALP-05 | Kernel and boot files of a diskless system do not fit | diagnose | [link](https://wiki.alpinelinux.org/wiki/Diskless_Mode), not re-read |
| ALP-06 | extlinux cannot read the ext4 filesystem | diagnose | [link](https://wiki.alpinelinux.org/wiki/Diskless_Mode), not re-read |
| ALP-07 | The Secure Boot image or its hook is wrong | diagnose | [link](https://wiki.alpinelinux.org/wiki/UEFI_Secure_Boot), not re-read |
| ALP-08 | A kernel built at home fails | diagnose | [link](https://wiki.alpinelinux.org/wiki/Custom_Kernel), not re-read |

## Arch, EndeavourOS, Manjaro

| | Problem | Support | Source |
| --- | --- | --- | --- |
| ARCH-01 | GRUB stops at 'grub rescue>' | assisted | [link](https://wiki.archlinux.org/title/GRUB), not re-read |
| ARCH-02 | grub-mkconfig fails inside the system | assisted | [link](https://wiki.archlinux.org/title/GRUB), not re-read |
| ARCH-03 | The initramfs lacks drivers after a move to other hardware | assisted | [link](https://wiki.archlinux.org/title/Mkinitcpio), not re-read |
| ARCH-04 | No keyboard for the passphrase | assisted | [link](https://wiki.archlinux.org/title/Mkinitcpio), not re-read |
| ARCH-05 | The root= option is wrong | assisted | [link](https://wiki.archlinux.org/title/Mkinitcpio), not re-read |
| ARCH-06 | The boot loader has no entry for the system | assisted | [link](https://wiki.archlinux.org/title/Systemd-boot), not re-read |
| ARCH-07 | The boot loader cannot open the kernel | assisted | [link](https://wiki.archlinux.org/title/Systemd-boot), not re-read |
| ARCH-08 | Limine cannot find the kernel | assisted | [link](https://wiki.archlinux.org/title/Limine), not re-read |
| ARCH-09 | Limine lists old snapshots | diagnose | [link](https://wiki.archlinux.org/title/Limine), not re-read |

## ChromeOS

| | Problem | Support | Source |
| --- | --- | --- | --- |
| CHR-01 | ChromeOS is missing or damaged | handoff | [link](https://support.google.com/chromebook/answer/1080595) |
| CHR-02 | Recovery over the internet | handoff | [link](https://support.google.com/chromebook/answer/1080595) |
| CHR-03 | Recovery with a stick | handoff | [link](https://support.google.com/chromebook/answer/1080595) |
| CHR-04 | Files must be kept | handoff | [link](https://support.google.com/chromebook/answer/1080595) |
| CHR-05 | An old Chromebook cannot be recovered | handoff | [link](https://support.google.com/chromebook/answer/1080595) |

## Debian, Ubuntu, Mint

| | Problem | Support | Source |
| --- | --- | --- | --- |
| DEB-01 | GRUB is damaged after another system was installed | assisted | [link](https://www.debian.org/doc/manuals/debian-reference/ch03.en.html), not re-read |
| DEB-02 | A new kernel does not start | assisted | [link](https://kernel-team.pages.debian.net/kernel-handbook/ch-initramfs.html), not re-read |
| DEB-03 | The initramfs is missing or wrong | assisted | [link](https://kernel-team.pages.debian.net/kernel-handbook/ch-initramfs.html), not re-read |
| DEB-04 | The initramfs cannot find the system disk | assisted | [link](https://kernel-team.pages.debian.net/kernel-handbook/ch-initramfs.html), not re-read |
| DEB-05 | The root filesystem cannot be opened | assisted | [link](https://www.debian.org/doc/manuals/debian-reference/ch03.en.html), not re-read |
| DEB-06 | The kernel was repaired but the menu is still wrong | assisted | [link](https://www.debian.org/doc/manuals/debian-reference/ch03.en.html), not re-read |

## Fedora, RHEL, Rocky, AlmaLinux

| | Problem | Support | Source |
| --- | --- | --- | --- |
| RPM-01 | GRUB's menu is missing or damaged | assisted | [link](https://fedoraproject.org/wiki/GRUB_2) |
| RPM-02 | GRUB's start file on the EFI partition is wrong | assisted | [link](https://fedoraproject.org/wiki/GRUB_2) |
| RPM-03 | shim or GRUB on the EFI partition is damaged | assisted | [link](https://fedoraproject.org/wiki/GRUB_2) |
| RPM-04 | The initramfs waits for a root device that does not exist | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| RPM-05 | The kernel waits for a missing swap or resume device | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| RPM-06 | Startup is stopped on purpose | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| RPM-07 | Kernel, modules and initramfs do not belong together | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| RPM-08 | A new kernel does not work | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| RPM-09 | GRUB and its modules have different versions | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/troubleshoot-vm-boot-error), not re-read |
| RPM-10 | The /boot filesystem is damaged | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/troubleshoot-vm-boot-error), not re-read |

## Firmware and shared startup

| | Problem | Support | Source |
| --- | --- | --- | --- |
| FW-01 | The firmware has no entry for the system, or the entry names a missing file | assisted | [link](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface), not re-read |
| FW-02 | The wrong system starts | assisted | [link](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface), not re-read |
| FW-03 | The rescue stick was started in the other mode | diagnose | [link](https://wiki.archlinux.org/title/Systemd-boot), not re-read |
| FW-04 | The firmware ignores the boot entries | assisted | [link](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface), not re-read |
| FW-05 | The boot loader is for another kind of firmware | assisted | [link](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface), not re-read |
| FW-06 | Secure Boot refuses a file | diagnose | [link](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface/Secure_Boot), not re-read |
| FW-07 | The disk or its entries vanish with the firmware's Fast Boot | diagnose | [link](https://wiki.archlinux.org/title/Systemd-boot), not re-read |
| FW-08 | The EFI partition is missing, damaged, full or mounted in the wrong place | assisted | [link](https://wiki.archlinux.org/title/EFI_system_partition), not re-read |
| FW-09 | The first copy of the partition table is damaged | assisted | [link](https://www.rodsbooks.com/gdisk/repairing.html), not re-read |

## FreeBSD

| | Problem | Support | Source |
| --- | --- | --- | --- |
| BSD-01 | The loader cannot find the kernel | handoff | [link](https://docs.freebsd.org/en/books/handbook/boot/) |
| BSD-02 | A new kernel fails | handoff | [link](https://docs.freebsd.org/en/books/handbook/boot/) |
| BSD-03 | A module or loader setting is wrong | handoff | [link](https://docs.freebsd.org/en/books/handbook/boot/) |
| BSD-04 | The root filesystem cannot be mounted | handoff | [link](https://docs.freebsd.org/en/books/handbook/boot/), not re-read |
| BSD-05 | UFS errors stop in single-user mode | handoff | [link](https://docs.freebsd.org/en/books/handbook/boot/) |
| BSD-06 | A startup setting stops the system | handoff | [link](https://docs.freebsd.org/en/books/handbook/boot/) |
| BSD-07 | The wrong ZFS boot environment is active | handoff | [link](https://wiki.freebsd.org/NewZfsBootEnvMgmtLibAndTool), not re-read |

## Gentoo

| | Problem | Support | Source |
| --- | --- | --- | --- |
| GEN-01 | VFS: Unable to mount root fs | assisted | [link](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |
| GEN-02 | The root option is wrong | assisted | [link](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |
| GEN-03 | The kernel has no matching initramfs | assisted | [link](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |
| GEN-04 | The disk appears too late | diagnose | [link](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |

## Every Linux

| | Problem | Support | Source |
| --- | --- | --- | --- |
| LX-01 | The root filesystem is not found | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| LX-02 | Kernel, modules and initramfs do not match | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| LX-03 | A mount in fstab stops the start | assisted | [link](https://wiki.archlinux.org/title/Fstab), not re-read |
| LX-04 | The encrypted disk does not open | assisted | [link](https://wiki.archlinux.org/title/Dm-crypt/Encrypting_an_entire_system), not re-read |
| LX-05 | /boot, the EFI partition or /usr was not mounted during a repair | assisted | [link](https://wiki.archlinux.org/title/EFI_system_partition), not re-read |
| LX-06 | After a rollback, kernel and root do not fit | assisted | [link](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| LX-07 | A virtual machine or disk was moved | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-hyperv-issue), not re-read |
| LX-08 | The root filesystem is on a network | diagnose | [link](https://wiki.archlinux.org/title/ISCSI/Boot), not re-read |
| LX-09 | A part that every Linux needs is missing | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| LX-10 | A package update was interrupted | assisted | written for this tool |
| LX-11 | System files are missing or empty | assisted | written for this tool |
| LX-12 | The system starts but a service or the desktop fails | diagnose | written for this tool |
| LX-13 | A problem that this catalogue does not contain | diagnose | written for this tool |
| LX-14 | A filesystem is full | diagnose | written for this tool |

## macOS

| | Problem | Support | Source |
| --- | --- | --- | --- |
| MAC-01 | A folder with a question mark | handoff | [link](https://support.apple.com/en-us/102601) |
| MAC-02 | A circle with a line through it | handoff | [link](https://support.apple.com/en-us/102675) |
| MAC-03 | A globe with a warning sign | handoff | [link](https://support.apple.com/en-us/102518) |
| MAC-04 | A blank screen, or startup stops | handoff | [link](https://support.apple.com/guide/mac-help/mchlp2889/mac), not re-read |
| MAC-05 | The startup disk has errors | handoff | [link](https://support.apple.com/en-us/102518) |
| MAC-06 | A lock and a password field | handoff | [link](https://support.apple.com/en-us/102675) |
| MAC-07 | A Mac with T2 does not start from a stick | handoff | [link](https://support.apple.com/en-us/101578) |
| MAC-08 | Apple silicon refuses its boot chain | handoff | [link](https://support.apple.com/guide/security/boot-process-secac71d5623/web), not re-read |
| MAC-09 | Recovery does not start | handoff | [link](https://support.apple.com/en-us/102518) |
| MAC-10 | The firmware must be recovered | handoff | [link](https://support.apple.com/en-us/108900) |
| MAC-11 | Restore instead of Revive | handoff | [link](https://support.apple.com/en-us/108900) |

## NixOS

| | Problem | Support | Source |
| --- | --- | --- | --- |
| NIX-01 | The newest generation fails | diagnose | [link](https://wiki.nixos.org/wiki/Bootloader) |
| NIX-02 | New generations do not appear in the menu | assisted | [link](https://wiki.nixos.org/wiki/Bootloader) |
| NIX-03 | The EFI partition was replaced or its files are lost | diagnose | [link](https://wiki.nixos.org/wiki/Bootloader) |
| NIX-04 | The firmware lost the entry | assisted | [link](https://wiki.nixos.org/wiki/Bootloader) |
| NIX-05 | Too many old generations fill the EFI partition | diagnose | [link](https://wiki.nixos.org/wiki/Bootloader) |

## Fedora Atomic and other OSTree systems

| | Problem | Support | Source |
| --- | --- | --- | --- |
| OST-01 | The current deployment fails after an update | diagnose | [link](https://docs.fedoraproject.org/en-US/iot/applying-updates-UG/), not re-read |
| OST-02 | The next start goes back to the broken deployment | diagnose | [link](https://docs.fedoraproject.org/en-US/iot/applying-updates-UG/), not re-read |
| OST-03 | An older version than the previous one is needed | diagnose | [link](https://docs.fedoraproject.org/en-US/fedora-silverblue/_attachments/silverblue-cheatsheet.pdf), not re-read |
| OST-04 | The rollback also ends in emergency mode | assisted | [link](https://discussion.fedoraproject.org/t/silverblue-rollback-fails-forced-into-emergency-mode/141293), not re-read |

## Pop!_OS

| | Problem | Support | Source |
| --- | --- | --- | --- |
| POP-01 | systemd-boot is missing or damaged | assisted | [link](https://system76.com/support/bootloader/) |
| POP-02 | The kernel is missing on the EFI partition | assisted | [link](https://system76.com/support/kernelstub/) |
| POP-03 | The kernel options are wrong | assisted | [link](https://system76.com/support/kernelstub/) |
| POP-04 | A new kernel does not start | assisted | [link](https://system76.com/support/kernelstub/) |
| POP-05 | A BIOS installation does not start | assisted | [link](https://system76.com/support/bootloader/) |

## openSUSE, SLES

| | Problem | Support | Source |
| --- | --- | --- | --- |
| SUSE-01 | The system broke after an update or a change | diagnose | [link](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| SUSE-02 | Changes vanish, or the system is read-only | diagnose | [link](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| SUSE-03 | Rollback is not possible | diagnose | [link](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| SUSE-04 | Rollback did not restore everything | diagnose | [link](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| SUSE-05 | GRUB's configuration is broken | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/troubleshoot-vm-boot-error), not re-read |
| SUSE-06 | Kernel and initramfs do not belong together | assisted | [link](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |

## Windows

| | Problem | Support | Source |
| --- | --- | --- | --- |
| WIN-01 | The boot configuration (BCD) is missing or damaged | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| WIN-02 | BOOTMGR is missing | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| WIN-03 | The MBR or boot sector is damaged | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| WIN-04 | The Windows files on the EFI partition are missing | handoff | [link](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdboot-command-line-options-techref-di) |
| WIN-05 | The firmware has no entry for Windows | assisted | [link](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdboot-command-line-options-techref-di) |
| WIN-06 | The boot configuration names the wrong partition | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/stop-error-7b-or-inaccessible-boot-device-troubleshooting) |
| WIN-07 | INACCESSIBLE_BOOT_DEVICE (0x7B) | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/stop-error-7b-or-inaccessible-boot-device-troubleshooting) |
| WIN-08 | winload or other system files are missing or damaged | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| WIN-09 | A registry file is damaged | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| WIN-10 | Startup Repair does not help, or Windows is hibernated | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| WIN-11 | The Windows filesystem is damaged | handoff | [link](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/stop-error-7b-or-inaccessible-boot-device-troubleshooting) |
