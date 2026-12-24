# Read-only disks under LVM, RAID and LUKS

**Question:** Does opening LVM volumes, RAID arrays and encrypted disks write to the locked disks below?

**Tried:** a full diagnosis of seven disks in a virtual machine: ext4 with an unfinished journal, XFS,
Btrfs, hibernated NTFS, LUKS on LVM, and both halves of an mdadm RAID 1. The host compared each disk's
SHA256 before and after.

**Result:** no disk changed, and a known file was readable on every filesystem. In the repair test, an
approved command changed only its target. Attempts to write to another disk, to a neighbouring
partition, and to unlock another disk were blocked.

The first run did report a changed disk. The virtual firmware had saved its settings on that disk's EFI
partition before Linux started. The tests now give the firmware its own storage. **A real PC's firmware
can do the same, and no rescue system can prevent it.**

**Choice:** lock every disk with a udev rule and a service before anything is opened, mount with
options that skip journal replay, and repeat this test on every image.
