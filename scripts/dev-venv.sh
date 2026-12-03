#!/bin/sh
# Make venv: a Python environment for running this checkout while developing.
#   scripts/dev-venv.sh
#   . venv/bin/activate
#   python app.py                 the Settings app, as a development copy beside an installed one
#   python -m unittest discover -v tests
#
# The environment sees Ubuntu's own packages (GTK, libadwaita and GStreamer bindings come from there)
# and adds the drawing libraries from requirements.txt (numpy and scipy too, where Ubuntu's are missing).  Activating it also sets
# ANIMATED_WALLPAPER_INSTANCE=dev, so the copy gets its own D-Bus names and runtime folder: without
# that, "python app.py" would only raise the window of an installed copy that is already running.
# Its data folder is data/ in this checkout (src/paths.py).
set -e
cd "$(dirname "$(readlink -f "$0")")/.."
if [ ! -x venv/bin/python ]; then
    echo "creating venv"
    /usr/bin/python3 -m venv --system-site-packages venv
fi
venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
if ! grep -q ANIMATED_WALLPAPER_INSTANCE venv/bin/activate; then
    # deactivate() is defined at the top of activate: unset the variable there as well
    sed -i 's/^deactivate () {$/deactivate () {\n    unset ANIMATED_WALLPAPER_INSTANCE/' venv/bin/activate
    printf '\n# development copy (scripts/dev-venv.sh): its own D-Bus names and runtime folder\nexport ANIMATED_WALLPAPER_INSTANCE=dev\n' >> venv/bin/activate
fi
venv/bin/python -c "import gi, numpy, scipy, skia, PIL, moderngl" && echo "venv ready:  . venv/bin/activate  then  python app.py"
if [ ! -f data/venv/.ready ]; then
    echo "the app's own drawing environment (data/venv) is not set up yet: run  python app.py setup"
fi
