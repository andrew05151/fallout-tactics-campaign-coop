# Third-party notices

The project's own code, campaign modifications and artwork are under the [Fallout Tactics Co-op Source-Available License](LICENSE). This page lists what is not. The components below keep their own licenses and copyright notices, which must stay intact; the project's license does not restrict them.

## In the source

### Fallout Tactics Script Extender (FTSE)

MIT License, Copyright (c) 2018 melindil, <https://github.com/melindil/FTSE>. Full text: [packaging/alpha02/LICENSE-FTSE.txt](packaging/alpha02/LICENSE-FTSE.txt).

- `tools/campaign_ftse_fixes.py` contains FTSE's byte changes for combat and perk defects of the original program.
- `tools/campaign_special_exhausted.py` contains FTSE's fix for the crash after all special encounters were used.

These byte changes remain under the MIT License. The rest of the two modules is the project's own. FTSE's descriptions of the game's data structures were used as a reference in several other modules.

### Network Helper

`network-helper/` is the project's own code under the project's license. A built helper also contains MiniUPnPc (BSD 3-Clause), CPython, Tcl/Tk, the PyInstaller boot loader (GPL 2.0 or later with its boot loader exception), and LLVM and MinGW-w64 runtime parts. Their notices are in [network-helper/THIRD_PARTY_NOTICES.txt](network-helper/THIRD_PARTY_NOTICES.txt) and [network-helper/licenses](network-helper/licenses). None of these components is included here as source.

## In the built installer only

- The CPython 3.14.10 embeddable package from python.org (Python Software Foundation License; its license files are installed with it).
- The built Network Helper with the notices above.

## Artwork

The loading pictures (`packaging/alpha02/curtain-*.txt`, `tools/campaign_curtain_art.py`, `tools/campaign_curtain_art_destinations.py`), the pictures and icons in `packaging/windows/art/` and the icons in `network-helper/assets/` were made for this project, mostly with AI image tools. They are not original game artwork, but they show or imitate the Fallout setting, whose names, characters and emblems belong to their rights holders. The project claims no rights in those. For everything else in the artwork, the project's [license](LICENSE) applies: using it in another project needs prior written permission.

## References that are not included

- **Fallout Tactics Unofficial Patch:** consulted to find and check known defects of the original game. Its code and files are not included; the corrections here are this project's own.
- The public project `thennak3/fallout-tactics-coop` was known as a technical reference. It is not included.

## Fallout Tactics

Fallout Tactics and its assets belong to their respective rights holders. The project claims no ownership of them, and its license grants no rights in them. This repository contains no game files and no original or patched game program. The build reads your own copy. The source names original files, script triggers and program addresses, and quotes short byte sequences to recognize the places it changes.

This is an unofficial fan project, not affiliated with or endorsed by the rights holders.
