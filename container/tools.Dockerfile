# Tools for the VM tests. Uses the same snapshot as the image under test.
ARG BUILDER
FROM ${BUILDER}
RUN pacman -Sy --noconfirm --needed arch-install-scripts btrfs-progs cryptsetup dosfstools edk2-ovmf e2fsprogs grub lvm2 ntfsprogs xfsprogs \
 && rm -rf /var/cache/pacman/pkg/*
