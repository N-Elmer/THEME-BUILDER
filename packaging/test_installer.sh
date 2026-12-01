#!/bin/sh
# Test the universal installer in fresh containers of each distribution family (Docker).
#   packaging/test_installer.sh [<installer .run>]
# Supported systems: it must install (through the system's own package manager), the app must answer,
# set up its drawing libraries from the bundled wheels, and pass the unit tests.  Unsupported systems
# and desktops: it must refuse before changing anything.
set -u
cd "$(dirname "$(readlink -f "$0")")/.."
RUN=${1:-$(ls dist/animated-wallpaper-*-linux-"$(uname -m)".run | tail -1)}
NAME=$(basename "$RUN")
PASS=0 FAIL=0
result() { if [ "$1" = 0 ]; then PASS=$((PASS + 1)); echo "   PASS  $2"; else FAIL=$((FAIL + 1)); echo "   FAIL  $2"; fi; }

# a fresh container with the installer at /i and this checkout (for the tests) at /src
in_container() {     # image, command
    docker run --rm -v "$(readlink -f "$RUN")":/i/"$NAME":ro -v "$(pwd)":/src:ro "$1" sh -c "$2"
}
# what each image needs before an installer can run at all: a shell's basic tools, and fresh lists
PREP_DEBIAN="apt-get update -qq >/dev/null; apt-get install -y -qq procps >/dev/null"
PREP_FEDORA="dnf install -y -q procps-ng findutils >/dev/null"
PREP_ARCH="pacman -Syu --noconfirm -q >/dev/null 2>&1"

AFTER='set -e
animated-wallpaper version
animated-wallpaper setup 2>&1 | grep -E "from the package|downloading|ready|could not" | tr "\n" " "; echo
cp -r /src /tmp/src && cd /tmp/src && rm -rf data venv dist packaging/build
python3 -m unittest discover tests 2>&1 | grep -E "^(Ran|OK|FAILED)" | tr "\n" " "; echo'

echo "== installing on supported systems"
for case in "ubuntu:24.04 gnome $PREP_DEBIAN" "debian:trixie kde $PREP_DEBIAN" \
            "fedora:latest xfce $PREP_FEDORA" "archlinux:latest gnome $PREP_ARCH"; do
    image=${case%% *}; rest=${case#* }; desktop=${rest%% *}; prep=${rest#* }
    echo "-- $image, for $desktop"
    out=$(in_container "$image" "$prep; sh /i/$NAME --yes --desktop $desktop 2>&1 | tail -4 && $AFTER" 2>&1)
    echo "$out" | sed 's/^/   | /' | tail -8
    echo "$out" | grep -q "is installed" && echo "$out" | grep -q "Ran [0-9]* tests.* OK" && \
        echo "$out" | grep -q "from the package" && ! echo "$out" | grep -q "downloading and installing"
    result $? "$image: installed, set up offline, tests pass"
done

echo "== refusing what is not supported"
for case in "ubuntu:22.04|$PREP_DEBIAN|glibc" "opensuse/tumbleweed|true|not in the Debian, Fedora or Arch family" \
            "alpine:latest|true|not glibc" "ubuntu:24.04|$PREP_DEBIAN; export XDG_CURRENT_DESKTOP=X-Cinnamon|not supported (GNOME"; do
    image=${case%%|*}; rest=${case#*|}; prep=${rest%%|*}; expect=${rest#*|}
    out=$(in_container "$image" "$prep; sh /i/$NAME --yes 2>&1; echo exit=\$?; command -v animated-wallpaper || echo not-installed" 2>&1)
    echo "-- $image: $(echo "$out" | grep -E '  no  ' | head -2 | sed 's/^ *//' | tr '\n' ' ')"
    echo "$out" | grep -q "$expect" && echo "$out" | grep -q "exit=1" && echo "$out" | grep -q "not-installed"
    result $? "$image: refused ($expect), nothing installed"
done

echo "== choosing by hand: GNOME first, then \"choose the desktop\" -> XFCE, then install"
out=$(in_container debian:trixie "$PREP_DEBIAN; printf '1\n2\n3\n1\n' | sh /i/$NAME 2>&1 | grep -E 'desktop |installed'" 2>&1)
echo "$out" | sed 's/^/   | /'
echo "$out" | grep -q "desktop     xfce" && echo "$out" | grep -q "is installed"
result $? "menu: picked XFCE by hand, installed"

echo ""
echo "$PASS passed, $FAIL failed"
[ "$FAIL" = 0 ]
