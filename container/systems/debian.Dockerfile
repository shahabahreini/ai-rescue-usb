FROM debian:trixie
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    linux-image-amd64 initramfs-tools zstd systemd-sysv udev kmod dbus e2fsprogs dosfstools \
    grub-common grub2-common grub-pc-bin grub-efi-amd64-bin efibootmgr ca-certificates \
 && apt-get clean
RUN printf 'virtio_pci\nvirtio_blk\nahci\nsd_mod\next4\n' >> /etc/initramfs-tools/modules \
 && printf 'GRUB_TIMEOUT=1\nGRUB_DISTRIBUTOR=Debian\nGRUB_CMDLINE_LINUX="console=ttyS0"\n' > /etc/default/grub
COPY started.sh /usr/local/bin/started
COPY started.service /etc/systemd/system/started.service
RUN chmod 755 /usr/local/bin/started && systemctl enable started.service
