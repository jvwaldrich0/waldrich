# SPDX-License-Identifier: GPL-3.0-or-later
# Tiny Qt-free project that the CI smoke job builds with the real ci/build.sh.
cmake_minimum_required(VERSION 3.16)
project(ci_fixture CXX)
include(CTest)
add_executable(tst_fixture tst_fixture.cpp)
add_test(NAME tst_fixture COMMAND tst_fixture)
# ctest must run under a D-Bus session bus, as an unprivileged user.
add_test(NAME session_bus COMMAND sh -c
    "id -u; echo \"$DBUS_SESSION_BUS_ADDRESS\"; test -n \"$DBUS_SESSION_BUS_ADDRESS\" && test \"$(id -u)\" != 0 && dbus-send --session --print-reply --dest=org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus.ListNames")
