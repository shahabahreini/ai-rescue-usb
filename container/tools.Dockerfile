# Tools for the VM tests. Uses the same snapshot as the image under test.
ARG BUILDER
FROM ${BUILDER}
RUN pacman -Sy --noconfirm --needed btrfs-progs cryptsetup dosfstools edk2-ovmf e2fsprogs lvm2 ntfsprogs xfsprogs \
 && rm -rf /var/cache/pacman/pkg/*
