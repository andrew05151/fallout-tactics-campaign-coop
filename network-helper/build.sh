#!/bin/sh
set -eu
cd -- "$(dirname -- "$0")"
command -v pkg-config >/dev/null || { echo 'Install pkgconf and MiniUPnPc development files.' >&2; exit 1; }
pkg-config --atleast-version=2.3.3 miniupnpc || { echo 'MiniUPnPc 2.3.3+ is required.' >&2; exit 1; }
mkdir -p build
# pkg-config supplies compiler flags, not user input.
${CC:-cc} -std=c99 -Wall -Wextra -Werror -O2 -fPIC -shared native.c \
    $(pkg-config --cflags --libs miniupnpc) -o build/libnetwork_helper.so
