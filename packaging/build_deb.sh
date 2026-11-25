#!/bin/sh
# Build dist/animated-wallpaper_<version>_amd64.deb from this checkout.
#   packaging/build_deb.sh
# Needs: dpkg-deb, gcc and libgtk-3-dev (for the small GTK3 module).  Nothing is installed.
set -e
cd "$(dirname "$(readlink -f "$0")")/.."
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/__init__.py)
STAGE=packaging/build/animated-wallpaper_${VERSION}_amd64
APP=$STAGE/opt/animated-wallpaper

echo "building the GTK3 module"
sh assets/gtk3-module/build.sh

echo "staging $STAGE"
rm -rf packaging/build
mkdir -p "$APP" "$STAGE/DEBIAN" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/usr/share/icons"
cp -r app.py src assets bin requirements.txt README.md NOTICE.md todo.txt "$APP/"
cp LICENSE.txt "$APP/"
mkdir -p "$STAGE/usr/share/doc/animated-wallpaper"
cp LICENSE.txt "$STAGE/usr/share/doc/animated-wallpaper/copyright"
find "$APP" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -f "$APP/assets/gtk3-module/build.sh"
ln -s /opt/animated-wallpaper/bin/animated-wallpaper "$STAGE/usr/bin/animated-wallpaper"
cp assets/desktop/*.desktop "$STAGE/usr/share/applications/"
cp -r assets/icons/hicolor "$STAGE/usr/share/icons/"
find "$STAGE" -type d -exec chmod 755 {} +
find "$STAGE" -type f -exec chmod 644 {} +
chmod 755 "$APP/app.py" "$APP/bin/animated-wallpaper" "$APP/assets/gtk3-module/libawt-live-css.so"

SIZE=$(du -sk "$STAGE" | cut -f1)
sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$SIZE/" packaging/control > "$STAGE/DEBIAN/control"
cp packaging/postinst packaging/prerm "$STAGE/DEBIAN/"
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/prerm"

mkdir -p dist
dpkg-deb --build --root-owner-group "$STAGE" "dist/animated-wallpaper_${VERSION}_amd64.deb"
rm -rf packaging/build
echo "built dist/animated-wallpaper_${VERSION}_amd64.deb"
echo "install it with:  sudo apt install ./dist/animated-wallpaper_${VERSION}_amd64.deb"
