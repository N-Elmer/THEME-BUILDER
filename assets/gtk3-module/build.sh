#!/bin/sh
# Rebuild the GTK3 live-CSS module (needs gcc and libgtk-3-dev).
cd "$(dirname "$0")" && gcc -shared -fPIC -O2 -Wall -o libawt-live-css.so awt-live-css.c $(pkg-config --cflags --libs gtk+-3.0 gmodule-2.0)
