# A Debian 13 KDE Plasma desktop for testing the app (scripts/containers/desktop-test.sh).
FROM debian:trixie
ARG UID=1000
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
      plasma-workspace plasma-desktop kwin-x11 konsole dolphin breeze breeze-icon-theme breeze-gtk-theme \
      kde-config-gtk-style plasma-integration qml6-module-qtmultimedia libqt6multimedia6 \
      libkf6config-bin qdbus-qt6 \
      dbus-x11 at-spi2-core adwaita-icon-theme fonts-dejavu-core \
      python3 python3-venv python3-gi python3-gi-cairo python3-pil \
      gir1.2-gtk-3.0 gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-gdkpixbuf-2.0 gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 \
      gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-gl gstreamer1.0-libav \
      ffmpeg x11-utils x11-xserver-utils xdg-utils libglib2.0-bin dconf-cli gtk-update-icon-cache libgl1 libegl1 \
      ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u $UID -s /bin/bash tester
USER tester
WORKDIR /home/tester
