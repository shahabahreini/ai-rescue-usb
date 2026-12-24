# Building on a Mac

**Question:** Archiso needs x86-64 Linux and root. Can an Apple Silicon Mac build the image?

**Result:** Yes, in a privileged `linux/amd64` container under Docker Desktop with Rosetta. The
unmodified `releng` profile took 4 min 46 s with fast compression.

Pacman's download sandbox uses system calls that the emulation does not support, so the build
container sets `DisableSandboxSyscalls`. Package signatures are still checked. The work folder is a
Docker volume, because a folder shared with macOS cannot hold Linux file ownership.

**Choice:** one container for Linux, macOS and CI.
