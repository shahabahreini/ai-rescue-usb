#!/usr/bin/env bash
# QEMU with hardware virtualisation on a GitHub runner.
set -euo pipefail
sudo apt-get update -qq
sudo apt-get install -y -qq qemu-system-x86 ovmf
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' |
    sudo tee /etc/udev/rules.d/99-kvm.rules > /dev/null
sudo udevadm control --reload-rules
sudo udevadm trigger --name-match=kvm
