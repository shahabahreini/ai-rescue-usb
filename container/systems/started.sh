#!/bin/sh
# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE
# Tells the test over the serial port that the installed system really started.
echo INSTALLED-SYSTEM-STARTED > /dev/ttyS0
sync
poweroff
