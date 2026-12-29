#!/bin/sh
# Offline Windows adapter regression; reuses verified local build dependencies.
set -eu
cd -- "$(dirname -- "$0")"
: "${LLVM_MINGW:=$PWD/work/llvm-mingw-20261104-ucrt-ubuntu-22.04-x86_64}"
: "${MINIUPNPC_SOURCE:=$PWD/work/miniupnpc-2.3.3}"
: "${WINEPREFIX:=$PWD/work/gui-test-prefix}"
export WINEPREFIX
export WINEDEBUG=-all
mkdir -p work
"$LLVM_MINGW/bin/x86_64-w64-mingw32-gcc" -std=c99 -Wall -Wextra -Werror -O2 -static \
    -DNH_VENDOR -DMINIUPNP_STATICLIB -I"$MINIUPNPC_SOURCE/include" tests/test_native_fallback.c \
    "$MINIUPNPC_SOURCE/libminiupnpc.a" -lws2_32 -liphlpapi -o work/test-native-fallback.exe
wine "$PWD/work/test-native-fallback.exe"
