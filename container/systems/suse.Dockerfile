FROM opensuse/leap:16.0
RUN zypper --non-interactive install --no-recommends \
    kernel-default dracut systemd udev e2fsprogs dosfstools zstd grub2 grub2-i386-pc grub2-x86_64-efi \
    efibootmgr kmod \
 && zypper clean --all
RUN printf 'hostonly="no"\nadd_drivers+=" virtio_pci virtio_blk ahci sd_mod ext4 "\n' > /etc/dracut.conf.d/test.conf \
 && printf 'GRUB_TIMEOUT=1\nGRUB_DISTRIBUTOR=openSUSE\nGRUB_CMDLINE_LINUX="console=ttyS0"\nGRUB_TERMINAL=console\n' > /etc/default/grub
COPY started.sh /usr/local/bin/started
COPY started.service /etc/systemd/system/started.service
RUN chmod 755 /usr/local/bin/started && systemctl enable started.service && systemctl set-default multi-user.target
