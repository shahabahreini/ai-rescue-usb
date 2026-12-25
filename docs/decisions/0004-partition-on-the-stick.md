# An encrypted partition on the stick

**Question:** The image is written to the stick as it is. Can an encrypted partition be added in the free
space behind it, without breaking the start under UEFI or BIOS?

**Tried:** a stick image in a virtual machine, attached over USB. The first start (UEFI) created the
partition and saved a key. The stick was then started twice more, under BIOS and under UEFI.

**Result:** all three starts passed. The saved key was read back, a wrong passphrase was refused, an
agent received only its own key, the agent user could not open the partition, and the stick was
write-protected again afterwards.

**Choice:** the boot menu creates the partition on first use, so it also works for sticks written on
macOS, which cannot create it. Ventoy is not needed.

**Found later, on GitHub's faster computers:** on some starts the partition could not be opened, because it
was "in use". The whole stick and its first partition have the same filesystem ID, so Archiso mounts one or
the other. With less than about 3.5 GB of free memory it stays mounted, and nothing can claim a partition
of a stick that is mounted as a whole. The partition is now always opened through a loop device, and a test
mounts the whole stick on purpose. The partition's label is read from the partition, because udev does not
know it for a moment after each failed try.

**Not tested:** a physical stick.
