#!/usr/bin/env bash
# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE
# Runs inside the builder container.
#   /src    this repository, read-only      /job    the build config, read-only
#   /work   build folder                    /cache  package cache
#   /out    result                          /model  model file, only if one is embedded
set -euo pipefail

profile=/work/profile
work=/work/mkarchiso

exec 9> /work/.lock
flock --nonblock 9 || { echo "Another build is running." >&2; exit 1; }

rm -rf "$profile" "$work" /work/result
mkdir -p "$work" /work/result

SOURCE_DATE_EPOCH=$(date --utc --date="$SNAPSHOT" +%s)
export SOURCE_DATE_EPOCH PYTHONPATH=/src/src PYTHONDONTWRITEBYTECODE=1 RESCUE_USB_ROOT=/src

echo "::stage profile"
python3 -m rescuebuild.image.assemble /job/config.toml "$profile"

if [[ -n "${MODEL_FILE:-}" ]]; then
    # Next to the system image, not inside it, so it is not copied to RAM at boot.
    echo "::stage model"
    mkdir -p "$work/iso/rescue/models"
    cp "/model/$MODEL_FILE" "$work/iso/rescue/models/$MODEL_FILE"
fi

echo "::stage system"
mkarchiso -v -r -w "$work" -o /work/result "$profile"

echo "::stage result"
cp "$work"/iso/arch/pkglist.x86_64.txt /work/result/ 2>/dev/null || true
cp /work/result/* /out/
chown "$HOST_OWNER" /out/*
rm -rf "$profile" "$work" /work/result
echo "::stage finished"
