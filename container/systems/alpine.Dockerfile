FROM alpine:3.23
RUN mkdir -p /etc/mkinitfs /etc/default && apk add --no-cache alpine-base linux-virt mkinitfs grub grub-bios grub-efi efibootmgr e2fsprogs dosfstools openrc; \
    # Its GRUB trigger fails in a container, after everything was installed.
    apk info --installed linux-virt grub-bios \
 && printf 'features="base ext4 ata scsi virtio nvme usb keymap"\n' > /etc/mkinitfs/mkinitfs.conf \
 && printf 'GRUB_TIMEOUT=1\nGRUB_DISTRIBUTOR=Alpine\nGRUB_CMDLINE_LINUX_DEFAULT="console=ttyS0 modules=ahci,sd-mod,virtio_blk,ext4 rootfstype=ext4"\n' > /etc/default/grub
COPY started.sh /etc/local.d/started.start
RUN chmod 755 /etc/local.d/started.start && rc-update add local default && rc-update add devfs sysinit && rc-update add mdev sysinit
