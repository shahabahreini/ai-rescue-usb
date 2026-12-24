FROM fedora:43
RUN dnf install -y --setopt=install_weak_deps=False \
    kernel-core dracut systemd systemd-udev e2fsprogs dosfstools zstd efibootmgr \
    grub2-common grub2-tools grub2-pc grub2-pc-modules grub2-efi-x64 shim-x64 \
 && dnf clean all
RUN printf 'hostonly=no\nadd_drivers+=" virtio_pci virtio_blk ahci sd_mod ext4 "\ndracutmodules+=" base systemd systemd-initrd rootfs-block kernel-modules udev-rules fs-lib shutdown "\n' > /etc/dracut.conf.d/test.conf \
 && printf 'GRUB_TIMEOUT=1\nGRUB_DISTRIBUTOR=Fedora\nGRUB_DEFAULT=saved\nGRUB_DISABLE_SUBMENU=true\nGRUB_TERMINAL_OUTPUT=console\nGRUB_CMDLINE_LINUX="console=ttyS0"\nGRUB_ENABLE_BLSCFG=true\n' > /etc/default/grub \
 && printf 'SELINUX=disabled\n' > /etc/selinux/config || true
COPY started.sh /usr/local/bin/started
COPY started.service /etc/systemd/system/started.service
RUN chmod 755 /usr/local/bin/started && systemctl enable started.service && systemctl set-default multi-user.target
