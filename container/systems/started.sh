#!/bin/sh
# Tells the test over the serial port that the installed system really started.
echo INSTALLED-SYSTEM-STARTED > /dev/ttyS0
sync
poweroff
