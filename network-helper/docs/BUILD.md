# Isolated Windows build

The graphical application uses Python standard-library Tk widgets and a thin native adapter
to **MiniUPnPc 2.3.3**. UPnP discovery, XML parsing, SOAP, and gateway handling are
provided by that established library. The adapter preserves numeric read errors;
the upstream Python binding loses those errors and can confuse failures with an
absent mapping. No custom UPnP/SSDP or NAT traversal is implemented.

PyInstaller packages the Windows interpreter, application and adapter into one
no-console GUI `.exe`. Users need neither Python nor a compiler. Building requires Wine,
make, a portable LLVM-MinGW compiler, and an isolated Windows Python installation.
No system package installation or game prefix is used.

Verified dependency downloads (all beneath ignored `work/`):

| File | SHA-256 |
| --- | --- |
| [miniupnpc-2.3.3.tar.gz](https://miniupnp.tuxfamily.org/files/miniupnpc-2.3.3.tar.gz) | `d52a0afa614ad6c088cc9ddff1ae7d29c8c595ac5fdd321170a05f41e634bd1a` |
| [llvm-mingw-20261104-ucrt-ubuntu-22.04-x86_64.tar.xz](https://github.com/mstorsjo/llvm-mingw/releases/download/20261104/llvm-mingw-20261104-ucrt-ubuntu-22.04-x86_64.tar.xz) | `919380403de87dca3c581c2053230cd298af5e891286628ba0613b7fed370926` |
| [python-3.14.10-amd64.zip](https://www.python.org/ftp/python/3.14.10/python-3.14.10-amd64.zip) | `cc28026a650970cc1570bb127312f1f9634eb67abfe157ae6ca1acbbc627d091` |

Compiler digest comes from its official GitHub release asset metadata; Python's
digest comes from its [official Windows manifest](https://www.python.org/ftp/python/3.14.10/windows-3.14.10.json).
MiniUPnPc's exact source version/license is included in release notices.

After downloading and checking those hashes, extract the archives under `work/`:
MiniUPnPc and LLVM-MinGW retain their archive directory names; extract the Python
ZIP into `work/windows-python/`. Then, in the `network-helper` folder (all commands on this page
are run there):

```sh
export WINEPREFIX="$PWD/work/wineprefix"
export WINEDEBUG=-all
wine "$PWD/work/windows-python/python.exe" -m ensurepip
wine "$PWD/work/windows-python/python.exe" -m pip install -r requirements-build.txt
./build-windows.sh
```

`build-windows.sh` can also use explicitly set `LLVM_MINGW`, `MINIUPNPC_SOURCE`,
`WINDOWS_PYTHON`, `WINEPREFIX`, and `HELPER_DIST_PATH` (default `dist`).
It does not download or install anything itself.
It statically links MiniUPnPc into the adapter, using Winsock/IP Helper imports.
The app runs as an ordinary user. PyInstaller one-file extraction is temporary.

Tests (router operations mocked, real local TCP/UDP sockets):

```sh
python3 -m unittest discover -s tests -v
FT_HELPER_GUI_TESTS=1 WINEPREFIX="$PWD/work/wineprefix" WINEDEBUG=-all \
  wine "$PWD/work/windows-python/python.exe" -m unittest discover -s tests -v
```

Normal launch: open the graphical executable without arguments.
No session, discovery, or mappings begin until the player clicks Start/Connect.
The executable uses the Windows GUI subsystem, so a terminal is not opened.
GUI widget tests under Wine use actual Tk9 widgets with mock router calls.
The regular Linux test run skips GUI widgets unless explicitly enabled.

For developers, the original console entry point is retained as source only:

```sh
WINEPREFIX="$PWD/work/wineprefix" WINEDEBUG=-all \
  wine "$PWD/work/windows-python/python.exe" network_helper.py host --check
```

This is a read-only check. Bounded live GUI tests should first select the
**Diagnostics only** profile in Advanced options, then Start and Stop/close.
Confirm owned-rule readback before attempting the full documented profile.
Do not run live tests concurrently with another helper using those same ports.

Optional native Linux development: `sh build.sh` (installed MiniUPnPc 2.3.3+,
compiler, pkgconf), then `python3 network_helper.py host --check`.
`run` is that development launcher.

Offline Windows native UPnP adapter regression (no router writes):

```sh
./test-native-windows.sh
```

To put your own build into the co-op installer, make a ZIP of it and pass it with `--own-helper` (see
`docs/BUILDING.md` in the main folder):

```sh
cp -r licenses THIRD_PARTY_NOTICES.txt dist/
(cd dist && python3 -m zipfile -c ../helper.zip FalloutTacticsCOOPNetworkHelper.exe THIRD_PARTY_NOTICES.txt licenses/)
```

The adapter regression uses the same verified local MiniUPnPc 2.3.3 archive and LLVM-MinGW as the
Windows build. 21 C scenarios mock the established API boundary and run as a real
Windows binary under Wine. It does not claim to reproduce a router HTTP trace.
