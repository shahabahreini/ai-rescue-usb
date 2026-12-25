# Startup problems

<!-- Made by scripts/list_problems.py from src/rescuekit/playbooks/. Do not edit. -->

The 114 problems that the rescue stick knows. **[The website](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/) shows the repair for each one** and can search them. On the stick, press S on the page Diagnose and type what the PC shows.

## What does the screen show?

| Message | Most likely |
| --- | --- |
| `No bootable device found` | [The firmware has no entry for the system, or the entry names a missing file](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-01) |
| `Verification failed: (0x1A) Security Violation` | [Secure Boot refuses a file](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-06) |
| `grub rescue>` | [GRUB stops at 'grub rescue>'](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-01) |
| `error: file '/boot/grub/i386-pc/normal.mod' not found` | [GRUB stops at 'grub rescue>'](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-01) |
| `grub>` | [GRUB's menu is missing or damaged](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-01) |
| `error: you need to load the kernel first` | [The boot loader cannot open the kernel](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-07) |
| `Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)` | [VFS: Unable to mount root fs](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#GEN-01) |
| `ALERT! UUID=... does not exist. Dropping to a shell!` | [The initramfs cannot find the system disk](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#DEB-04) |
| `dracut-initqueue timeout` | [The initramfs waits for a root device that does not exist](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-04) |
| `You are in emergency mode` | [A mount in fstab stops the start](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-03) |
| `A start job is running for /dev/disk/by-uuid/...` | [A mount in fstab stops the start](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-03) |
| `No space left on device` | [A filesystem is full](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-14) |
| `Black screen after an update` | [The system starts but a service or the desktop fails](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-12) |
| `BOOTMGR is missing` | [BOOTMGR is missing](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-02) |
| `INACCESSIBLE_BOOT_DEVICE` | [INACCESSIBLE_BOOT_DEVICE (0x7B)](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-07) |
| `Your PC needs to be repaired, 0xc000000e` | [The boot configuration names the wrong partition](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-06) |
| `Automatic Repair couldn't repair your PC` | [Startup Repair does not help, or Windows is hibernated](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-10) |
| `A folder with a question mark (Mac)` | [A folder with a question mark](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-01) |
| `ChromeOS is missing or damaged` | [ChromeOS is missing or damaged](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#CHR-01) |

## How far the stick can help

| | Meaning | Problems |
| --- | --- | --- |
| **Repair proven** | At least one form was broken, repaired and started again in a virtual machine. | 20 |
| **Repair not tested** | The stick explains it and has a repair to propose. | 37 |
| **You repair it** | The stick explains it and tells you what to do. | 24 |
| **Its own recovery** | The system's own recovery repairs it. You get the way. | 33 |

\* The source could not be opened again when the entry was written.

## Firmware and shared startup

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [FW-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-01) | The firmware has no entry for the system, or the entry names a missing file | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface) \* |
| [FW-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-02) | The wrong system starts | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface) \* |
| [FW-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-03) | The rescue stick was started in the other mode | You repair it | [wiki.archlinux.org](https://wiki.archlinux.org/title/Systemd-boot) \* |
| [FW-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-04) | The firmware ignores the boot entries | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface) \* |
| [FW-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-05) | The boot loader is for another kind of firmware | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface) \* |
| [FW-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-06) | Secure Boot refuses a file | You repair it | [wiki.archlinux.org](https://wiki.archlinux.org/title/Unified_Extensible_Firmware_Interface/Secure_Boot) \* |
| [FW-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-07) | The disk or its entries vanish with the firmware's Fast Boot | You repair it | [wiki.archlinux.org](https://wiki.archlinux.org/title/Systemd-boot) \* |
| [FW-08](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-08) | The EFI partition is missing, damaged, full or mounted in the wrong place | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/EFI_system_partition) \* |
| [FW-09](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#FW-09) | The first copy of the partition table is damaged | Repair proven | [rodsbooks.com](https://www.rodsbooks.com/gdisk/repairing.html) \* |

## Every Linux

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [LX-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-01) | The root filesystem is not found | Repair proven | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| [LX-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-02) | Kernel, modules and initramfs do not match | Repair proven | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| [LX-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-03) | A mount in fstab stops the start | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/Fstab) \* |
| [LX-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-04) | The encrypted disk does not open | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/Dm-crypt/Encrypting_an_entire_system) \* |
| [LX-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-05) | /boot, the EFI partition or /usr was not mounted during a repair | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/EFI_system_partition) \* |
| [LX-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-06) | After a rollback, kernel and root do not fit | Repair not tested | [doc.opensuse.org](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| [LX-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-07) | A virtual machine or disk was moved | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-hyperv-issue) \* |
| [LX-08](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-08) | The root filesystem is on a network | You repair it | [wiki.archlinux.org](https://wiki.archlinux.org/title/ISCSI/Boot) \* |
| [LX-09](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-09) | A part that every Linux needs is missing | Repair proven | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| [LX-10](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-10) | A package update was interrupted | Repair not tested | written for this tool |
| [LX-11](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-11) | System files are missing or empty | Repair proven | written for this tool |
| [LX-12](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-12) | The system starts but a service or the desktop fails | You repair it | written for this tool |
| [LX-13](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-13) | A problem that this catalogue does not contain | You repair it | written for this tool |
| [LX-14](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#LX-14) | A filesystem is full | You repair it | written for this tool |

## Alpine

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [ALP-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-01) | The initramfs is missing or wrong | Repair proven | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Initramfs_init) \* |
| [ALP-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-02) | The initramfs cannot open a Btrfs root | Repair not tested | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Btrfs) \* |
| [ALP-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-03) | Btrfs volumes are not found later in startup | Repair not tested | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Btrfs) \* |
| [ALP-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-04) | Settings or packages vanish after a restart | You repair it | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Diskless_Mode) \* |
| [ALP-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-05) | Kernel and boot files of a diskless system do not fit | You repair it | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Diskless_Mode) \* |
| [ALP-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-06) | extlinux cannot read the ext4 filesystem | You repair it | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Diskless_Mode) \* |
| [ALP-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-07) | The Secure Boot image or its hook is wrong | You repair it | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/UEFI_Secure_Boot) \* |
| [ALP-08](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ALP-08) | A kernel built at home fails | You repair it | [wiki.alpinelinux.org](https://wiki.alpinelinux.org/wiki/Custom_Kernel) \* |

## Arch, EndeavourOS, Manjaro

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [ARCH-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-01) | GRUB stops at 'grub rescue>' | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/GRUB) \* |
| [ARCH-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-02) | grub-mkconfig fails inside the system | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/GRUB) \* |
| [ARCH-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-03) | The initramfs lacks drivers after a move to other hardware | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/Mkinitcpio) \* |
| [ARCH-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-04) | No keyboard for the passphrase | Repair not tested | [wiki.archlinux.org](https://wiki.archlinux.org/title/Mkinitcpio) \* |
| [ARCH-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-05) | The root= option is wrong | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/Mkinitcpio) \* |
| [ARCH-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-06) | The boot loader has no entry for the system | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/Systemd-boot) \* |
| [ARCH-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-07) | The boot loader cannot open the kernel | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/Systemd-boot) \* |
| [ARCH-08](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-08) | Limine cannot find the kernel | Repair proven | [wiki.archlinux.org](https://wiki.archlinux.org/title/Limine) \* |
| [ARCH-09](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#ARCH-09) | Limine lists old snapshots | You repair it | [wiki.archlinux.org](https://wiki.archlinux.org/title/Limine) \* |

## Debian, Ubuntu, Mint

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [DEB-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#DEB-01) | GRUB is damaged after another system was installed | Repair not tested | [debian.org](https://www.debian.org/doc/manuals/debian-reference/ch03.en.html) \* |
| [DEB-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#DEB-02) | A new kernel does not start | Repair not tested | [kernel-team.pages.debian.net](https://kernel-team.pages.debian.net/kernel-handbook/ch-initramfs.html) \* |
| [DEB-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#DEB-03) | The initramfs is missing or wrong | Repair proven | [kernel-team.pages.debian.net](https://kernel-team.pages.debian.net/kernel-handbook/ch-initramfs.html) \* |
| [DEB-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#DEB-04) | The initramfs cannot find the system disk | Repair not tested | [kernel-team.pages.debian.net](https://kernel-team.pages.debian.net/kernel-handbook/ch-initramfs.html) \* |
| [DEB-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#DEB-05) | The root filesystem cannot be opened | Repair not tested | [debian.org](https://www.debian.org/doc/manuals/debian-reference/ch03.en.html) \* |
| [DEB-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#DEB-06) | The kernel was repaired but the menu is still wrong | Repair proven | [debian.org](https://www.debian.org/doc/manuals/debian-reference/ch03.en.html) \* |

## Fedora Atomic and other OSTree systems

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [OST-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#OST-01) | The current deployment fails after an update | You repair it | [docs.fedoraproject.org](https://docs.fedoraproject.org/en-US/iot/applying-updates-UG/) \* |
| [OST-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#OST-02) | The next start goes back to the broken deployment | You repair it | [docs.fedoraproject.org](https://docs.fedoraproject.org/en-US/iot/applying-updates-UG/) \* |
| [OST-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#OST-03) | An older version than the previous one is needed | You repair it | [docs.fedoraproject.org](https://docs.fedoraproject.org/en-US/fedora-silverblue/_attachments/silverblue-cheatsheet.pdf) \* |
| [OST-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#OST-04) | The rollback also ends in emergency mode | Repair not tested | [discussion.fedoraproject.org](https://discussion.fedoraproject.org/t/silverblue-rollback-fails-forced-into-emergency-mode/141293) \* |

## Fedora, RHEL, Rocky, AlmaLinux

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [RPM-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-01) | GRUB's menu is missing or damaged | Repair proven | [fedoraproject.org](https://fedoraproject.org/wiki/GRUB_2) |
| [RPM-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-02) | GRUB's start file on the EFI partition is wrong | Repair proven | [fedoraproject.org](https://fedoraproject.org/wiki/GRUB_2) |
| [RPM-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-03) | shim or GRUB on the EFI partition is damaged | Repair not tested | [fedoraproject.org](https://fedoraproject.org/wiki/GRUB_2) |
| [RPM-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-04) | The initramfs waits for a root device that does not exist | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| [RPM-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-05) | The kernel waits for a missing swap or resume device | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| [RPM-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-06) | Startup is stopped on purpose | Repair proven | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/linux-no-boot-dracut) |
| [RPM-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-07) | Kernel, modules and initramfs do not belong together | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| [RPM-08](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-08) | A new kernel does not work | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |
| [RPM-09](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-09) | GRUB and its modules have different versions | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/troubleshoot-vm-boot-error) \* |
| [RPM-10](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#RPM-10) | The /boot filesystem is damaged | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/troubleshoot-vm-boot-error) \* |

## Gentoo

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [GEN-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#GEN-01) | VFS: Unable to mount root fs | Repair not tested | [wiki.gentoo.org](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |
| [GEN-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#GEN-02) | The root option is wrong | Repair not tested | [wiki.gentoo.org](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |
| [GEN-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#GEN-03) | The kernel has no matching initramfs | Repair not tested | [wiki.gentoo.org](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |
| [GEN-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#GEN-04) | The disk appears too late | You repair it | [wiki.gentoo.org](https://wiki.gentoo.org/wiki/Knowledge_Base:Unable_to_mount_root_fs) |

## NixOS

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [NIX-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#NIX-01) | The newest generation fails | You repair it | [wiki.nixos.org](https://wiki.nixos.org/wiki/Bootloader) |
| [NIX-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#NIX-02) | New generations do not appear in the menu | Repair not tested | [wiki.nixos.org](https://wiki.nixos.org/wiki/Bootloader) |
| [NIX-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#NIX-03) | The EFI partition was replaced or its files are lost | You repair it | [wiki.nixos.org](https://wiki.nixos.org/wiki/Bootloader) |
| [NIX-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#NIX-04) | The firmware lost the entry | Repair not tested | [wiki.nixos.org](https://wiki.nixos.org/wiki/Bootloader) |
| [NIX-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#NIX-05) | Too many old generations fill the EFI partition | You repair it | [wiki.nixos.org](https://wiki.nixos.org/wiki/Bootloader) |

## openSUSE, SLES

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [SUSE-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#SUSE-01) | The system broke after an update or a change | You repair it | [doc.opensuse.org](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| [SUSE-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#SUSE-02) | Changes vanish, or the system is read-only | You repair it | [doc.opensuse.org](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| [SUSE-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#SUSE-03) | Rollback is not possible | You repair it | [doc.opensuse.org](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| [SUSE-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#SUSE-04) | Rollback did not restore everything | You repair it | [doc.opensuse.org](https://doc.opensuse.org/documentation/leap/reference/html/book-reference/cha-snapper.html) |
| [SUSE-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#SUSE-05) | GRUB's configuration is broken | Repair proven | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/troubleshoot-vm-boot-error) \* |
| [SUSE-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#SUSE-06) | Kernel and initramfs do not belong together | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-machines/linux/kernel-related-boot-issues) |

## Pop!_OS

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [POP-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#POP-01) | systemd-boot is missing or damaged | Repair not tested | [system76.com](https://system76.com/support/bootloader/) |
| [POP-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#POP-02) | The kernel is missing on the EFI partition | Repair not tested | [system76.com](https://system76.com/support/kernelstub/) |
| [POP-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#POP-03) | The kernel options are wrong | Repair not tested | [system76.com](https://system76.com/support/kernelstub/) |
| [POP-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#POP-04) | A new kernel does not start | Repair not tested | [system76.com](https://system76.com/support/kernelstub/) |
| [POP-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#POP-05) | A BIOS installation does not start | Repair not tested | [system76.com](https://system76.com/support/bootloader/) |

## Windows

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [WIN-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-01) | The boot configuration (BCD) is missing or damaged | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| [WIN-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-02) | BOOTMGR is missing | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| [WIN-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-03) | The MBR or boot sector is damaged | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| [WIN-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-04) | The Windows files on the EFI partition are missing | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdboot-command-line-options-techref-di) |
| [WIN-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-05) | The firmware has no entry for Windows | Repair not tested | [learn.microsoft.com](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/bcdboot-command-line-options-techref-di) |
| [WIN-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-06) | The boot configuration names the wrong partition | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/stop-error-7b-or-inaccessible-boot-device-troubleshooting) |
| [WIN-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-07) | INACCESSIBLE_BOOT_DEVICE (0x7B) | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/stop-error-7b-or-inaccessible-boot-device-troubleshooting) |
| [WIN-08](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-08) | winload or other system files are missing or damaged | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| [WIN-09](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-09) | A registry file is damaged | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| [WIN-10](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-10) | Startup Repair does not help, or Windows is hibernated | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/windows-boot-issues-troubleshooting) |
| [WIN-11](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#WIN-11) | The Windows filesystem is damaged | Its own recovery | [learn.microsoft.com](https://learn.microsoft.com/en-us/troubleshoot/windows-client/performance/stop-error-7b-or-inaccessible-boot-device-troubleshooting) |

## macOS

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [MAC-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-01) | A folder with a question mark | Its own recovery | [support.apple.com](https://support.apple.com/en-us/102601) |
| [MAC-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-02) | A circle with a line through it | Its own recovery | [support.apple.com](https://support.apple.com/en-us/102675) |
| [MAC-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-03) | A globe with a warning sign | Its own recovery | [support.apple.com](https://support.apple.com/en-us/102518) |
| [MAC-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-04) | A blank screen, or startup stops | Its own recovery | [support.apple.com](https://support.apple.com/guide/mac-help/mchlp2889/mac) \* |
| [MAC-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-05) | The startup disk has errors | Its own recovery | [support.apple.com](https://support.apple.com/en-us/102518) |
| [MAC-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-06) | A lock and a password field | Its own recovery | [support.apple.com](https://support.apple.com/en-us/102675) |
| [MAC-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-07) | A Mac with T2 does not start from a stick | Its own recovery | [support.apple.com](https://support.apple.com/en-us/101578) |
| [MAC-08](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-08) | Apple silicon refuses its boot chain | Its own recovery | [support.apple.com](https://support.apple.com/guide/security/boot-process-secac71d5623/web) \* |
| [MAC-09](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-09) | Recovery does not start | Its own recovery | [support.apple.com](https://support.apple.com/en-us/102518) |
| [MAC-10](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-10) | The firmware must be recovered | Its own recovery | [support.apple.com](https://support.apple.com/en-us/108900) |
| [MAC-11](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#MAC-11) | Restore instead of Revive | Its own recovery | [support.apple.com](https://support.apple.com/en-us/108900) |

## ChromeOS

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [CHR-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#CHR-01) | ChromeOS is missing or damaged | Its own recovery | [support.google.com](https://support.google.com/chromebook/answer/1080595) |
| [CHR-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#CHR-02) | Recovery over the internet | Its own recovery | [support.google.com](https://support.google.com/chromebook/answer/1080595) |
| [CHR-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#CHR-03) | Recovery with a stick | Its own recovery | [support.google.com](https://support.google.com/chromebook/answer/1080595) |
| [CHR-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#CHR-04) | Files must be kept | Its own recovery | [support.google.com](https://support.google.com/chromebook/answer/1080595) |
| [CHR-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#CHR-05) | An old Chromebook cannot be recovered | Its own recovery | [support.google.com](https://support.google.com/chromebook/answer/1080595) |

## FreeBSD

| | Problem | Help | Source |
| --- | --- | --- | --- |
| [BSD-01](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#BSD-01) | The loader cannot find the kernel | Its own recovery | [docs.freebsd.org](https://docs.freebsd.org/en/books/handbook/boot/) |
| [BSD-02](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#BSD-02) | A new kernel fails | Its own recovery | [docs.freebsd.org](https://docs.freebsd.org/en/books/handbook/boot/) |
| [BSD-03](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#BSD-03) | A module or loader setting is wrong | Its own recovery | [docs.freebsd.org](https://docs.freebsd.org/en/books/handbook/boot/) |
| [BSD-04](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#BSD-04) | The root filesystem cannot be mounted | Its own recovery | [docs.freebsd.org](https://docs.freebsd.org/en/books/handbook/boot/) \* |
| [BSD-05](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#BSD-05) | UFS errors stop in single-user mode | Its own recovery | [docs.freebsd.org](https://docs.freebsd.org/en/books/handbook/boot/) |
| [BSD-06](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#BSD-06) | A startup setting stops the system | Its own recovery | [docs.freebsd.org](https://docs.freebsd.org/en/books/handbook/boot/) |
| [BSD-07](https://shahabahreini.github.io/ai-rescue-usb/startup-problems/#BSD-07) | The wrong ZFS boot environment is active | Its own recovery | [wiki.freebsd.org](https://wiki.freebsd.org/NewZfsBootEnvMgmtLibAndTool) \* |
