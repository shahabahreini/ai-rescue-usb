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

**Not tested:** a physical stick.
