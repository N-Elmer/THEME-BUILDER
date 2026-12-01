#!/bin/sh
# Put the app's files into a package's staging root, the same way for every distribution family.
#   packaging/install-tree.sh <root> [<prebuilt GTK3 module .so>]
# <root>/opt/animated-wallpaper      the program (code, assets, the compiled GTK3 module)
# <root>/usr/bin/animated-wallpaper  the command (a link)
# <root>/usr/share/...               launcher, icons, licence
# Without a prebuilt module it is compiled here (gcc and the GTK3 development files).
set -e
ROOT=$1
MODULE=${2:-}
SRC=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
APP=$ROOT/opt/animated-wallpaper

mkdir -p "$APP" "$ROOT/usr/bin" "$ROOT/usr/share/applications" "$ROOT/usr/share/icons" \
         "$ROOT/usr/share/licenses/animated-wallpaper"
cp -r "$SRC/app.py" "$SRC/src" "$SRC/assets" "$SRC/bin" "$SRC/requirements.txt" "$SRC/README.md" \
      "$SRC/NOTICE.md" "$SRC/todo.txt" "$SRC/LICENSE.txt" "$APP/"
find "$APP" -name __pycache__ -type d -prune -exec rm -rf {} +
rm -f "$APP/assets/gtk3-module/build.sh" "$APP/assets/gtk3-module/libawt-live-css.so"
if [ -n "$MODULE" ]; then
    cp "$MODULE" "$APP/assets/gtk3-module/libawt-live-css.so"
else
    sh "$SRC/assets/gtk3-module/build.sh" "$(readlink -f "$APP")/assets/gtk3-module/libawt-live-css.so"
fi
ln -sf /opt/animated-wallpaper/bin/animated-wallpaper "$ROOT/usr/bin/animated-wallpaper"
cp "$SRC"/assets/desktop/*.desktop "$ROOT/usr/share/applications/"
cp -r "$SRC/assets/icons/hicolor" "$ROOT/usr/share/icons/"
cp "$SRC/LICENSE.txt" "$ROOT/usr/share/licenses/animated-wallpaper/LICENSE"
find "$ROOT" -type d -exec chmod 755 {} +
find "$ROOT" -type f -exec chmod 644 {} +
chmod 755 "$APP/app.py" "$APP/bin/animated-wallpaper" "$APP/assets/gtk3-module/libawt-live-css.so"
