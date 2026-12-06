#!/bin/sh
# Animated Wallpaper @VERSION@: the universal Linux installer (@ARCH@).
#
#   sh theme-builder-@VERSION@-linux-@ARCH@.run                 detect, recommend, ask, install
#   ... --check                     only show what was detected and whether it is supported
#   ... --yes                       install the recommended setup without asking
#   ... --desktop gnome|kde|xfce    install for this desktop (when none is running, e.g. over SSH)
#   ... --no-drivers                leave the graphics drivers as they are
#   ... --uninstall                 remove the app (your themes in ~/AnimatedWallpaper stay)
#   ... --extract <folder>          only unpack the packages and wheels
#
# It finds the distribution family (Debian, Fedora, Arch, and the distributions built on them), the
# desktop (GNOME, KDE Plasma 6, XFCE), the session, the processor, memory and graphics cards, then
# installs the package for that family through the system's own package manager (so updates and
# removal work as for any package), plus what the desktop and the graphics card need.  Anything it
# cannot support, it says so and stops before changing anything.
set -u

VERSION="@VERSION@"
BUILT_FOR="@ARCH@"
GLIBC_MIN="2.39"                 # what the packaged GTK3 module was built against
ADW_MIN="1.4"                    # libadwaita: the Settings app's widgets

# ---------------------------------------------------------------- output
if [ -t 1 ]; then B=$(printf '\033[1m'); G=$(printf '\033[32m'); Y=$(printf '\033[33m'); R=$(printf '\033[31m'); N=$(printf '\033[0m')
else B=""; G=""; Y=""; R=""; N=""; fi
say()  { printf '%s\n' "$*"; }
good() { printf '  %sok%s    %s\n' "$G" "$N" "$*"; }
note() { printf '  %snote%s  %s\n' "$Y" "$N" "$*"; }
bad()  { printf '  %sno%s    %s\n' "$R" "$N" "$*"; }
stop() { printf '\n%sNot installed:%s %s\n' "$R" "$N" "$*" >&2; exit 1; }
version_ge() { [ "$(printf '%s\n%s\n' "$2" "$1" | sort -V | head -1)" = "$2" ]; }      # $1 >= $2

# ---------------------------------------------------------------- options
YES=0 CHECK=0 UNINSTALL=0 DRIVERS=1 WANT_DESKTOP="" EXTRACT=""
while [ $# -gt 0 ]; do
    case $1 in
        --yes|-y) YES=1 ;;
        --check) CHECK=1 ;;
        --uninstall) UNINSTALL=1 ;;
        --no-drivers) DRIVERS=0 ;;
        --desktop) shift; WANT_DESKTOP=${1:-} ;;
        --extract) shift; EXTRACT=${1:-} ;;
        --help|-h) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) stop "unknown option $1 (see --help)" ;;
    esac
    shift
done

# ---------------------------------------------------------------- the payload
extract() {          # $1: folder
    line=$(awk '/^__PAYLOAD_BELOW__$/ { print NR + 1; exit }' "$0")
    mkdir -p "$1" && tail -n +"$line" "$0" | tar -xzf - -C "$1"
}
if [ -n "$EXTRACT" ]; then
    extract "$EXTRACT" && say "unpacked into $EXTRACT" && exit 0
    stop "could not unpack into $EXTRACT"
fi

# ---------------------------------------------------------------- what this computer is
CPU_ARCH=$(uname -m)
case $CPU_ARCH in arm64) CPU_ARCH=aarch64 ;; amd64) CPU_ARCH=x86_64 ;; esac
CPU_MODEL=$(sed -n 's/^model name[[:space:]]*: //p' /proc/cpuinfo 2>/dev/null | head -1)
[ -z "$CPU_MODEL" ] && CPU_MODEL=$(sed -n 's/^\(Model\|Hardware\)[[:space:]]*: //p' /proc/cpuinfo 2>/dev/null | head -1)
CORES=$(nproc 2>/dev/null || echo 1)
MEM_GB=$(awk '/^MemTotal:/ { printf "%d", ($2 + 524288) / 1048576 }' /proc/meminfo 2>/dev/null)
X86_LEVEL=""
if [ "$CPU_ARCH" = x86_64 ]; then
    flags=$(grep -m1 '^flags' /proc/cpuinfo 2>/dev/null)
    has() { case " $flags " in *" $1 "*) return 0 ;; esac; return 1; }
    X86_LEVEL=1
    has sse4_2 && has popcnt && has ssse3 && X86_LEVEL=2
    [ "$X86_LEVEL" = 2 ] && has avx2 && has bmi2 && has fma && X86_LEVEL=3
    [ "$X86_LEVEL" = 3 ] && has avx512f && X86_LEVEL=4
fi

OS_NAME="unknown" OS_ID="" OS_LIKE="" OS_VERSION=""
if [ -r /etc/os-release ]; then
    OS_NAME=$(. /etc/os-release; printf '%s' "${PRETTY_NAME:-$NAME}")
    OS_ID=$(. /etc/os-release; printf '%s' "${ID:-}")
    OS_LIKE=$(. /etc/os-release; printf '%s' "${ID_LIKE:-}")
    OS_VERSION=$(. /etc/os-release; printf '%s' "${VERSION_ID:-}")
fi
FAMILY=""
for word in $OS_ID $OS_LIKE; do
    case $word in
        debian|ubuntu) FAMILY=debian; break ;;
        fedora|rhel|centos) FAMILY=fedora; break ;;
        arch|archlinux) FAMILY=arch; break ;;
    esac
done
GLIBC=$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{ print $2 }')

# the desktop: the session's own variable, else the processes of the person installing
USER_NAME=${SUDO_USER:-$(id -un)}
DESKTOP="" DESKTOP_RAW="${XDG_CURRENT_DESKTOP:-}"
running() { pgrep -u "$USER_NAME" -x "$1" >/dev/null 2>&1; }
for part in $(printf '%s' "$DESKTOP_RAW" | tr ':' ' ' | tr 'A-Z' 'a-z'); do
    case $part in
        gnome|ubuntu|gnome-classic|pop|zorin) DESKTOP=gnome; break ;;
        kde|plasma) DESKTOP=kde; break ;;
        xfce|x-xfce) DESKTOP=xfce; break ;;
        *) DESKTOP="other:$part" ;;
    esac
done
if [ -z "$DESKTOP" ]; then
    if running gnome-shell; then DESKTOP=gnome
    elif running plasmashell; then DESKTOP=kde
    elif running xfce4-session || running xfwm4; then DESKTOP=xfce
    elif running cinnamon; then DESKTOP=other:cinnamon
    elif running mate-session; then DESKTOP=other:mate
    elif running budgie-wm || running budgie-panel; then DESKTOP=other:budgie
    elif running lxqt-session; then DESKTOP=other:lxqt
    fi
fi
SESSION=${XDG_SESSION_TYPE:-}
if [ -z "$SESSION" ] && command -v loginctl >/dev/null 2>&1; then
    s=$(loginctl show-user "$USER_NAME" -p Display --value 2>/dev/null)
    [ -n "$s" ] && SESSION=$(loginctl show-session "$s" -p Type --value 2>/dev/null)
fi
PLASMA=""
command -v plasmashell >/dev/null 2>&1 && PLASMA=$(plasmashell --version 2>/dev/null | awk '{ print $2 }')

GPUS=""
for v in /sys/class/drm/renderD*/device/vendor; do
    [ -r "$v" ] || continue
    case $(cat "$v") in
        0x8086) GPUS="$GPUS intel" ;; 0x1002) GPUS="$GPUS amd" ;; 0x10de) GPUS="$GPUS nvidia" ;;
        *) GPUS="$GPUS other" ;;
    esac
done
GPUS=$(printf '%s' "$GPUS" | tr ' ' '\n' | sed '/^$/d' | sort -u | tr '\n' ' ')

# ---------------------------------------------------------------- the package manager of each family
case $FAMILY in
    debian) PM=apt-get ;;
    fedora) PM=dnf ;;
    arch) PM=pacman ;;
    *) PM="" ;;
esac
available() {        # is a package in the configured repositories?
    case $FAMILY in
        # (apt-cache show also knows packages from sections that are not enabled, such as non-free)
        debian) c=$(apt-cache policy "$1" 2>/dev/null | awk '/Candidate:/ { print $2 }'); [ -n "$c" ] && [ "$c" != "(none)" ] ;;
        fedora) dnf -q list --available "$1" >/dev/null 2>&1 || rpm -q "$1" >/dev/null 2>&1 ;;
        arch) pacman -Si "$1" >/dev/null 2>&1 || pacman -Q "$1" >/dev/null 2>&1 ;;
    esac
}
repo_version() {     # the newest version of a package the system can install
    case $FAMILY in
        debian) apt-cache policy "$1" 2>/dev/null | awk '/Candidate:/ { print $2 }' | sed 's/^[0-9]*://; s/[-+~].*//' ;;
        fedora) rpm -q --qf '%{VERSION}' "$1" 2>/dev/null || dnf -q repoquery --latest-limit 1 --qf '%{version}' "$1" 2>/dev/null | head -1 ;;
        arch) (pacman -Si "$1" 2>/dev/null || pacman -Qi "$1" 2>/dev/null) | awk -F': ' '/^Version/ { print $2; exit }' | sed 's/-.*//' ;;
    esac
}
case $FAMILY in
    debian) ADW_PKG=libadwaita-1-0 ;;
    *) ADW_PKG=libadwaita ;;
esac

# what each desktop needs besides the app, per family
desktop_extras() {
    case "$FAMILY:$1" in
        debian:gnome) echo "gnome-shell-extensions" ;;
        debian:kde) echo "qml6-module-qtmultimedia libkf6config-bin" ;;
        debian:xfce) echo "xfconf" ;;
        fedora:gnome) echo "gnome-shell-extension-user-theme" ;;
        fedora:kde) echo "qt6-qtmultimedia kf6-kconfig" ;;
        fedora:xfce) echo "xfconf" ;;
        arch:gnome) echo "gnome-shell-extensions" ;;
        arch:kde) echo "qt6-multimedia kconfig" ;;
        arch:xfce) echo "xfconf" ;;
    esac
}
# more video formats in software, and H.264 where the family keeps it apart
codec_extras() {
    case $FAMILY in
        debian) echo "gstreamer1.0-libav" ;;
        fedora) echo "gstreamer1-plugin-openh264" ;;
        arch) echo "gst-libav gst-plugin-va" ;;
    esac
}
# hardware video decoding (VA-API) for each graphics card; NVIDIA decodes through its own driver
driver_extras() {
    for gpu in $GPUS; do
        case "$FAMILY:$gpu" in
            debian:intel) echo "intel-media-va-driver-non-free intel-media-va-driver" ;;
            debian:amd) echo "mesa-va-drivers" ;;
            fedora:intel) echo "intel-media-driver" ;;
            fedora:amd) echo "mesa-va-drivers-freeworld mesa-va-drivers" ;;
            arch:intel) echo "intel-media-driver" ;;
        esac
    done
}
first_available() {  # the first of alternative package names the repositories have
    for p in "$@"; do available "$p" && { echo "$p"; return; }; done
}

# ---------------------------------------------------------------- report and support
say ""
say "${B}Animated Wallpaper $VERSION: universal Linux installer${N} (for $BUILT_FOR)"
say ""
say "${B}This computer${N}"
say "  system      $OS_NAME${FAMILY:+  ($FAMILY family)}"
say "  desktop     ${DESKTOP:-none running}${PLASMA:+ (Plasma $PLASMA)}${SESSION:+, $SESSION session}"
say "  processor   ${CPU_MODEL:-unknown} ($CPU_ARCH${X86_LEVEL:+, x86-64-v$X86_LEVEL}, $CORES threads)"
say "  memory      ${MEM_GB:-?} GB"
say "  graphics    ${GPUS:-none found}"
say ""
say "${B}Can it run here?${N}"
PROBLEMS=""
fail() { bad "$1"; PROBLEMS="${PROBLEMS}- $1
"; }

if [ "$CPU_ARCH" = "$BUILT_FOR" ]; then good "processor: $CPU_ARCH"
else fail "this installer is for $BUILT_FOR processors; this one is $CPU_ARCH (get the $CPU_ARCH installer)"; fi

if [ -n "$FAMILY" ]; then good "distribution: the $FAMILY family"
else fail "distribution: $OS_NAME is not in the Debian, Fedora or Arch family"; fi

if [ -z "$GLIBC" ]; then fail "C library: not glibc (musl systems such as Alpine are not supported)"
elif version_ge "$GLIBC" "$GLIBC_MIN"; then good "C library: glibc $GLIBC"
else fail "C library: glibc $GLIBC is older than $GLIBC_MIN (Debian 13, Ubuntu 24.04, Fedora 40 or newer is needed)"; fi

if [ -n "$PM" ]; then
    if ! command -v "$PM" >/dev/null 2>&1; then fail "package manager: $PM is missing"
    else
        ADW=$(repo_version "$ADW_PKG")
        if [ -z "$ADW" ]; then fail "libadwaita: not in this system's repositories"
        elif version_ge "$ADW" "$ADW_MIN"; then good "libadwaita: $ADW"
        else fail "libadwaita: $ADW is older than $ADW_MIN (this release is too old)"; fi
    fi
fi

if [ -n "$WANT_DESKTOP" ]; then
    case $WANT_DESKTOP in gnome|kde|xfce) ;; *) stop "--desktop must be gnome, kde or xfce" ;; esac
fi
TARGET=${WANT_DESKTOP:-$DESKTOP}
case $TARGET in
    gnome) good "desktop: GNOME${SESSION:+ ($SESSION)}"
           [ "$SESSION" = wayland ] && note "GNOME on Wayland works through Xwayland; after installing, run animated-wallpaper doctor" ;;
    kde) if [ -n "$PLASMA" ] && ! version_ge "$PLASMA" 6; then
             fail "desktop: KDE Plasma $PLASMA; the animated wallpaper needs Plasma 6"
         else good "desktop: KDE Plasma${PLASMA:+ $PLASMA}${SESSION:+ ($SESSION)}"; fi ;;
    xfce) if [ "$SESSION" = wayland ]; then fail "desktop: XFCE on Wayland is not supported; log in to the XFCE (X11) session"
          else good "desktop: XFCE"; fi ;;
    other:*) fail "desktop: ${TARGET#other:} is not supported (GNOME, KDE Plasma 6 and XFCE are)" ;;
    "") note "desktop: no desktop session found here: choose one below (or pass --desktop)" ;;
esac

# what the hardware means for the wallpaper (a report: none of it stops the install)
case " $GPUS " in
    *" intel "*|*" amd "*) good "video decoding: on the graphics card (VA-API), the least power" ;;
    *" nvidia "*) good "video decoding: on the NVIDIA card (NVDEC; needs NVIDIA's own driver)" ;;
    *) note "video decoding: no graphics card found, so videos decode on the processor (about 10-20% of one core)" ;;
esac
[ "${MEM_GB:-0}" -lt 4 ] 2>/dev/null && note "memory: under 4 GB: building new themes renders slowly; playing them is light"
[ "$CORES" -lt 4 ] 2>/dev/null && note "processor: $CORES threads: building a theme's icons and wallpaper takes longer"
[ "$X86_LEVEL" = 1 ] && note "processor: an older x86-64 (no SSE4.2): the app runs; theme renders are slower"

if [ -n "$PROBLEMS" ]; then
    stop "this system is not supported:
$PROBLEMS
Nothing was changed."
fi
[ "$CHECK" = 1 ] && { say ""; say "Supported: run this again without --check to install."; exit 0; }

# ---------------------------------------------------------------- the plan
run_root() {         # a command as root, through sudo when needed, gently on the processor
    if [ "$(id -u)" = 0 ]; then nice -n 10 "$@"
    elif command -v sudo >/dev/null 2>&1; then sudo nice -n 10 "$@"
    elif command -v pkexec >/dev/null 2>&1; then pkexec nice -n 10 "$@"
    else stop "installing needs administrator rights: run it with sudo"; fi
}

if [ "$UNINSTALL" = 1 ]; then
    say ""
    say "Removing Animated Wallpaper (your themes in ~/AnimatedWallpaper stay)"
    case $FAMILY in
        debian) run_root apt-get remove -y animated-wallpaper ;;
        fedora) run_root dnf remove -y animated-wallpaper ;;
        arch) run_root pacman -R --noconfirm animated-wallpaper ;;
    esac
    exit $?
fi

choose_desktop() {
    say ""
    say "Install for which desktop?"
    say "  1) GNOME    2) KDE Plasma 6    3) XFCE    q) quit"
    printf "> "; read -r answer
    case $answer in 1) TARGET=gnome ;; 2) TARGET=kde ;; 3) TARGET=xfce ;; *) say "Nothing was changed."; exit 0 ;; esac
}
plan() {
    EXTRAS=""
    for p in $(desktop_extras "$TARGET") $(codec_extras); do available "$p" && EXTRAS="$EXTRAS $p"; done
    DRIVER_LIST=""
    if [ "$DRIVERS" = 1 ]; then
        for alternatives in "$(driver_extras)"; do
            [ -n "$alternatives" ] || continue
            for line in $(printf '%s\n' "$alternatives" | tr ' ' ','); do
                p=$(first_available $(printf '%s' "$line" | tr ',' ' '))
                [ -n "$p" ] && DRIVER_LIST="$DRIVER_LIST $p"
            done
        done
    fi
}
show_plan() {
    say ""
    say "${B}Recommended setup${N}"
    say "  package     the $FAMILY family package, through $PM"
    say "  desktop     $TARGET${EXTRAS:+ (with:$EXTRAS)}"
    if [ "$DRIVERS" = 1 ]; then
        say "  graphics    ${DRIVER_LIST:+hardware video decoding:$DRIVER_LIST}${DRIVER_LIST:-nothing to add}"
    else
        say "  graphics    left as it is"
    fi
    say "  drawing     libraries for theme builds, installed offline on first start"
}

[ -z "$TARGET" ] && { [ "$YES" = 1 ] && stop "no desktop session found: pass --desktop gnome|kde|xfce"; choose_desktop; }
plan
show_plan
if [ "$YES" != 1 ]; then
    while :; do
        say ""
        say "  1) install this    2) choose the desktop    3) without graphics drivers    q) quit"
        printf "> "; read -r answer
        case $answer in
            1|"") break ;;
            2) choose_desktop; plan; show_plan ;;
            3) DRIVERS=0; plan; show_plan ;;
            *) say "Nothing was changed."; exit 0 ;;
        esac
    done
fi

# ---------------------------------------------------------------- install
WORK=$(mktemp -d "${TMPDIR:-/tmp}/animated-wallpaper-install.XXXXXX")
trap 'rm -rf "$WORK"' EXIT INT TERM
say ""
say "unpacking"
extract "$WORK" || stop "the installer file is damaged (download it again)"
chmod 755 "$WORK" "$WORK/packages"
chmod 644 "$WORK"/packages/*
case $FAMILY in
    debian) PACKAGE=$(ls "$WORK"/packages/*.deb) ;;
    fedora) PACKAGE=$(ls "$WORK"/packages/*.rpm) ;;
    arch) PACKAGE=$(ls "$WORK"/packages/*.pkg.tar.zst) ;;
esac
say "installing the app and what it needs (the package manager may ask for your password)"
case $FAMILY in
    debian) run_root apt-get update -qq && \
            run_root env DEBIAN_FRONTEND=noninteractive apt-get install -y "$PACKAGE" $EXTRAS $DRIVER_LIST ;;
    fedora) run_root dnf install -y "$PACKAGE" $EXTRAS $DRIVER_LIST ;;
    arch) { [ -z "$EXTRAS$DRIVER_LIST" ] || run_root pacman -S --needed --noconfirm $EXTRAS $DRIVER_LIST; } && \
          run_root pacman -U --needed --noconfirm "$PACKAGE" ;;
esac || stop "the package manager could not install it (see its message above)$( [ "$FAMILY" = arch ] && printf '; on Arch, update first with: sudo pacman -Syu')"
# the drawing libraries, as wheels for this processor and Python 3.12-3.15 (the package removes them again)
if [ -d "$WORK/wheels" ]; then
    run_root rm -rf /opt/animated-wallpaper/wheels
    run_root cp -r "$WORK/wheels" /opt/animated-wallpaper/wheels
    run_root chmod -R a+rX /opt/animated-wallpaper/wheels
fi
INSTALLED=$(/usr/bin/animated-wallpaper version 2>/dev/null)
[ "$INSTALLED" = "$VERSION" ] || stop "the package manager finished, but the app does not answer"
# An update while the wallpaper runs: the pause watcher and the player still run the old version.
# Restart them; the new watcher also puts the new shell extensions in place at once, so that GNOME
# Shell loads them at the next log-in (at log-in itself the watcher starts after the shell has loaded).
RESTARTED=""
if [ "$(id -un)" = "$USER_NAME" ] && [ -n "$WAYLAND_DISPLAY$DISPLAY" ] && \
        pgrep -u "$USER_NAME" -f "animated-wallpaper/app.py watcher-service" >/dev/null 2>&1; then
    /usr/bin/animated-wallpaper watcher restart >/dev/null 2>&1 && \
        /usr/bin/animated-wallpaper decoder restart >/dev/null 2>&1 && RESTARTED=1
fi
say ""
say "${G}Animated Wallpaper $VERSION is installed${N} for $TARGET on $OS_NAME."
[ -z "$RESTARTED" ] || say "The wallpaper restarted with the new version.  Log out and in once to load its desktop extensions."
say "Open it from your applications.  It finishes setting up on first start (offline, under a minute),"
say "then build your first theme in the Theme Builder.  After logging in again, run:  animated-wallpaper doctor"
exit 0
__PAYLOAD_BELOW__
