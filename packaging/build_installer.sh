#!/bin/sh
# Build the universal Linux installer: dist/theme-builder-<version>-linux-<arch>.run
#   packaging/build_installer.sh
#
# One file per processor architecture (the one of this computer: x86_64, or aarch64 on an ARM one).
# Inside it: one package per distribution family, made from the same files,
#     .deb           Debian family (Debian 13+, Ubuntu 24.04+, Mint, Pop!_OS, ...)
#     .rpm           Fedora family (Fedora 40+, ...)
#     .pkg.tar.zst   Arch family (Arch, Manjaro, EndeavourOS, ...)
# and the drawing libraries no distribution packages (skia-python, moderngl) as wheels for Python 3.12
# to 3.15, so that setting up needs no internet.  The installer (packaging/installer/installer.sh)
# picks the package for the computer it runs on.
#
# Built in containers (Docker), so any Linux can build it: the GTK3 module is compiled on Ubuntu
# 24.04, the oldest system supported (glibc 2.39), for the baseline of the architecture, so it runs
# on every supported system and every processor of that architecture.
set -e
cd "$(dirname "$(readlink -f "$0")")/.."
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/__init__.py)
ARCH=$(uname -m)
case $ARCH in
    x86_64) DEB_ARCH=amd64 ; WHEEL_PLATFORMS="manylinux_2_28_x86_64 manylinux2014_x86_64" ;;
    aarch64) DEB_ARCH=arm64 ; WHEEL_PLATFORMS="manylinux_2_28_aarch64 manylinux2014_aarch64" ;;
    *) echo "processors of type $ARCH are not supported"; exit 1 ;;
esac
BUILD=$(pwd)/packaging/build
rm -rf "$BUILD"
mkdir -p "$BUILD/packages" "$BUILD/wheels" dist
UID_GID="$(id -u):$(id -g)"

echo "== 1/4 Debian family package, and the shared files (ubuntu:24.04)"
docker run --rm -v "$(pwd)":/src:ro -v "$BUILD":/out ubuntu:24.04 sh -c "
    set -e
    apt-get update -qq && apt-get install -y -qq --no-install-recommends gcc libgtk-3-dev pkg-config dpkg-dev >/dev/null
    cp -r /src /tmp/src && cd /tmp/src && rm -rf data venv dist packaging/build
    sh assets/gtk3-module/build.sh /out/libawt-live-css.so
    sh packaging/install-tree.sh /out/root /out/libawt-live-css.so
    tar --owner=0 --group=0 -cf /out/root.tar -C /out/root .
    # the .deb: the shared files plus Debian's control files (the licence is its copyright file)
    cp -a /out/root /tmp/deb
    mkdir -p /tmp/deb/DEBIAN /tmp/deb/usr/share/doc/animated-wallpaper
    mv /tmp/deb/usr/share/licenses/animated-wallpaper/LICENSE /tmp/deb/usr/share/doc/animated-wallpaper/copyright
    rm -rf /tmp/deb/usr/share/licenses
    SIZE=\$(du -sk /tmp/deb | cut -f1)
    sed -e 's/@VERSION@/$VERSION/' -e \"s/@SIZE@/\$SIZE/\" -e 's/@ARCH@/$DEB_ARCH/' packaging/debian/control > /tmp/deb/DEBIAN/control
    install -m 755 packaging/debian/postinst packaging/debian/prerm /tmp/deb/DEBIAN/
    dpkg-deb --build --root-owner-group /tmp/deb /out/packages/animated-wallpaper_${VERSION}_${DEB_ARCH}.deb >/dev/null
    chown -R $UID_GID /out"

echo "== 2/4 Fedora family package (fedora:latest)"
docker run --rm -v "$(pwd)/packaging/fedora":/spec:ro -v "$BUILD":/out fedora:latest sh -c "
    set -e
    dnf install -y -q rpm-build >/dev/null
    mkdir -p ~/rpmbuild/SOURCES ~/rpmbuild/SPECS
    cp /out/root.tar ~/rpmbuild/SOURCES/
    sed -e 's/@VERSION@/$VERSION/' -e 's/@ARCH@/$ARCH/' /spec/animated-wallpaper.spec > ~/rpmbuild/SPECS/animated-wallpaper.spec
    rpmbuild -bb --quiet ~/rpmbuild/SPECS/animated-wallpaper.spec
    cp ~/rpmbuild/RPMS/*/animated-wallpaper-*.rpm /out/packages/
    chown -R $UID_GID /out"

echo "== 3/4 Arch family package (archlinux:latest)"
docker run --rm -v "$(pwd)/packaging/arch":/pkgbuild:ro -v "$BUILD":/out archlinux:latest sh -c "
    set -e
    pacman -Sy --noconfirm --needed -q base-devel >/dev/null 2>&1
    useradd -m builder && mkdir /build
    sed -e 's/@VERSION@/$VERSION/' -e 's/@ARCH@/$ARCH/' /pkgbuild/PKGBUILD > /build/PKGBUILD
    cp /pkgbuild/animated-wallpaper.install /out/root.tar /build/ && chown -R builder /build
    su builder -c 'cd /build && makepkg -d --noconfirm >/dev/null 2>&1'
    cp /build/animated-wallpaper-*.pkg.tar.zst /out/packages/
    chown -R $UID_GID /out"

echo "== 4/4 drawing libraries as wheels for Python 3.12 to 3.15 ($ARCH)"
python3 -m venv "$BUILD/pip"
for py in 3.12 3.13 3.14 3.15; do
    for req in $(grep -v -e '^#' -e '# system' requirements.txt | sed '/^$/d') pybind11; do
        got=""
        for attempt in 1 2 3; do                 # a failed download is usually the network: try again
            for platform in $WHEEL_PLATFORMS; do
                if "$BUILD/pip/bin/python" -m pip download -q --disable-pip-version-check --only-binary=:all: \
                        --no-deps --python-version "$py" --platform "$platform" -d "$BUILD/wheels" "$req" \
                        >/dev/null 2>&1; then
                    got=1; break
                fi
            done
            [ -n "$got" ] && break
            sleep 5
        done
        [ -n "$got" ] || echo "   no $ARCH wheel of $req for Python $py: it is downloaded (and built) on first start there"
    done
done
rm -rf "$BUILD/pip"

echo "== putting the installer together"
mkdir -p "$BUILD/payload"
mv "$BUILD/packages" "$BUILD/wheels" "$BUILD/payload/"
OUT=dist/theme-builder-$VERSION-linux-$ARCH.run
sed -e "s/@VERSION@/$VERSION/g" -e "s/@ARCH@/$ARCH/g" packaging/installer/installer.sh > "$OUT"
tar -czf - -C "$BUILD/payload" . >> "$OUT"
chmod 755 "$OUT"
rm -rf "$BUILD"
ls -la "$OUT"
echo "run it with:  sh $OUT        (or ./$(basename "$OUT"))"
