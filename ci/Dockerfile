# SPDX-License-Identifier: GPL-3.0-or-later
FROM archlinux:latest
COPY system/deps-build.txt /tmp/deps-build.txt
RUN pacman -Syu --noconfirm --needed \
      $(sed 's/#.*//' /tmp/deps-build.txt) shellcheck ccache dbus \
    && rm -rf /var/cache/pacman/pkg/* \
    && rm -f /tmp/deps-build.txt
