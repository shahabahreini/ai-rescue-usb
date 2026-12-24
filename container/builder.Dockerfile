# The image that runs mkarchiso. Both inputs are pinned: the base image by digest
# and every package by the Arch Linux Archive snapshot date in build.toml.
FROM --platform=linux/amd64 archlinux@sha256:ff915a70e9b20e35d4bd0b596df4d5955ad252c3df03b9fcc8f71890ea5ae334

ARG SNAPSHOT
# seccomp filters cannot be installed under x86_64 emulation (Apple Silicon), so
# pacman's download sandbox is disabled here. Package signatures are still checked.
RUN test -n "$SNAPSHOT" \
 && sed -i 's/^#DisableSandboxSyscalls/DisableSandboxSyscalls/' /etc/pacman.conf \
 && printf 'Server=https://archive.archlinux.org/repos/%s/$repo/os/$arch\n' "$SNAPSHOT" > /etc/pacman.d/mirrorlist \
 && pacman -Syyuu --noconfirm --needed archiso python \
 && rm -rf /var/cache/pacman/pkg/*
