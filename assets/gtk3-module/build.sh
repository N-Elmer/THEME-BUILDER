#!/bin/sh
# Build the GTK3 live-CSS module (needs gcc and the GTK3 development files).
#   assets/gtk3-module/build.sh [<output .so>]
# Compiled for the baseline of the CPU architecture (any x86-64, any ARMv8), never for the build
# machine's own CPU, so the same file runs on every computer of that architecture.  Packages build it
# on the oldest supported system (packaging/build_installer.sh) so it also runs on every newer one.
set -e
cd "$(dirname "$0")"
OUT=${1:-libawt-live-css.so}
case $(uname -m) in
    x86_64) MARCH="-march=x86-64 -mtune=generic" ;;
    aarch64|arm64) MARCH="-march=armv8-a" ;;
    *) MARCH="" ;;
esac
gcc -shared -fPIC -O2 $MARCH -Wall -o "$OUT" awt-live-css.c $(pkg-config --cflags --libs gtk+-3.0 gmodule-2.0)
