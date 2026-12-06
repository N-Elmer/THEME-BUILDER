# One package for the Fedora family (Fedora 40+ and distributions built on it), made from the staged
# tree by packaging/build_installer.sh; install it with the universal installer.
%global debug_package %{nil}
%global __brp_check_rpaths %{nil}

Name:           animated-wallpaper
Version:        @VERSION@
Release:        1
Summary:        Animated wallpapers with matching desktop themes, and a builder for new ones
License:        MIT
URL:            https://github.com/N-Elmer/THEME-BUILDER
Source0:        root.tar
BuildArch:      @ARCH@

Requires:       glibc >= 2.39, python3 >= 3.12, python3-gobject, python3-cairo, python3-pillow, python3-numpy, python3-scipy
Requires:       gtk3, gtk4, libadwaita >= 1.4
Requires:       gstreamer1-plugins-base, gstreamer1-plugins-good, gstreamer1-plugins-bad-free
Requires:       ffmpeg-free, glib2, xprop, xrandr, xdg-utils, gtk-update-icon-cache

%description
Plays a looping video as the desktop background and applies a matching look to the top bar or panel,
menus, dock, app windows, terminal and every app and folder icon, on GNOME, KDE Plasma 6 and XFCE. The
Theme Builder turns a picture and a short description into a new theme with the help of an AI command
line assistant (Claude Code or Codex) that you have installed and signed in to.

%prep

%build

%install
mkdir -p %{buildroot}
tar -xf %{SOURCE0} -C %{buildroot}

%post
python3 -m compileall -q /opt/animated-wallpaper/app.py /opt/animated-wallpaper/src >/dev/null 2>&1 || :

%preun
find /opt/animated-wallpaper -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || :
if [ "$1" = 0 ]; then rm -rf /opt/animated-wallpaper/wheels; fi

%files
/opt/animated-wallpaper
/usr/bin/animated-wallpaper
/usr/share/applications/io.github.animatedwallpaper.ControlPanel.desktop
/usr/share/icons/hicolor/*/apps/io.github.animatedwallpaper.ControlPanel.png
%license /usr/share/licenses/animated-wallpaper/LICENSE
