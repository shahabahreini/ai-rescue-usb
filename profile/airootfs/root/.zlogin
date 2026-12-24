# tty1 is the rescue menu. Every other terminal stays a plain root shell.
if [[ $(tty) == /dev/tty1 ]]; then
    /usr/local/bin/rescue init
fi
