#!/bin/sh
# Build from verified, already downloaded dependencies. Never installs system packages.
set -eu
cd -- "$(dirname -- "$0")"
: "${LLVM_MINGW:=$PWD/work/llvm-mingw-20261104-ucrt-ubuntu-22.04-x86_64}"
: "${MINIUPNPC_SOURCE:=$PWD/work/miniupnpc-2.3.3}"
: "${WINDOWS_PYTHON:=$PWD/work/windows-python/python.exe}"
: "${WINEPREFIX:=$PWD/work/wineprefix}"
: "${HELPER_DIST_PATH:=dist}"
export WINEPREFIX
export WINEDEBUG=-all
compiler="$LLVM_MINGW/bin/x86_64-w64-mingw32-gcc"
make -C "$MINIUPNPC_SOURCE" -f Makefile.mingw libminiupnpc.a \
    CC="$compiler" AR="$LLVM_MINGW/bin/llvm-ar" COMMITREF=release -j2
mkdir -p build
"$compiler" -std=c99 -Wall -Wextra -Werror -Os -shared -static \
    -DNH_VENDOR -DMINIUPNP_STATICLIB -I"$MINIUPNPC_SOURCE/include" native.c \
    "$MINIUPNPC_SOURCE/libminiupnpc.a" -lws2_32 -liphlpapi -o build/network_helper.dll
adapter_path=$(winepath -w "$PWD/build/network_helper.dll")
notice_path=$(winepath -w "$PWD/THIRD_PARTY_NOTICES.txt")
assets_path=$(winepath -w "$PWD/assets")
icon_path=$(winepath -w "$PWD/assets/icon.ico")
wine "$WINDOWS_PYTHON" -m PyInstaller --noconfirm --clean --onefile --windowed \
    --hidden-import diagnostics --hidden-import session --hidden-import recovery --icon "$icon_path" \
    --name FalloutTacticsCOOPNetworkHelper --workpath work/pyinstaller \
    --specpath work --distpath "$HELPER_DIST_PATH" --add-binary "$adapter_path:build" \
    --add-data "$notice_path:." --add-data "$assets_path:assets" app.py
