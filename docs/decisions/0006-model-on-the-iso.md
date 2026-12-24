# A large model on the ISO

**Question:** Can a model of several GB be a plain file on the ISO, outside the compressed system?

**Tried:** an image of 7.17 GB with a 5.63 GB model.

**Result:** the file's SHA256 was correct when read from the ISO on the build computer, and in a virtual
machine started from it as a USB stick under UEFI, with the system copied to RAM. Reading was equally fast
before and after the 4 GB mark.

The test also found a fault that had nothing to do with the model: without a network, the start never
finished, because `systemd-time-wait-sync` waited for ever. It is now switched off.

**Choice:** one build pass with the model as a file under `/rescue/models/`.
