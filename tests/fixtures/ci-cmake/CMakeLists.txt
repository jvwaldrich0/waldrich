# SPDX-License-Identifier: GPL-3.0-or-later
# Tiny Qt-free project that the CI smoke job builds with the real ci/build.sh.
cmake_minimum_required(VERSION 3.16)
project(ci_fixture CXX)
include(CTest)
add_executable(tst_fixture tst_fixture.cpp)
add_test(NAME tst_fixture COMMAND tst_fixture)
