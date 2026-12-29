# How the mod is put together

## The idea

Fallout Tactics has a multiplayer mode in which both PCs run the same simulation in step, over DirectPlay. The mod plays the single-player campaign in that mode. There is no server, and the game traffic uses the original DirectPlay connection. The Host owns the campaign: the Host saves, loads and moves on; the Guest receives the data and rejoins.

## From your game to the co-op game

Nothing in the download is a game program. Setup copies the player's own game into a new folder and builds the new `BOS.exe` there from a recipe: parts of the original plus new bytes. Mission maps are adapted from the player's own maps in the same way. Every input and every result is checked by hash.

## The engine changes: layers

The new program is the original one with x86 machine code added, and with original routines redirected to it.

- Each change is a **layer**: a Python module in `tools/` that holds the assembly source or the machine code, the places it hooks, and the original bytes it expects there. A layer appends its own memory page or changes bytes in place, and refuses a program that does not look as expected.
- `tools/campaign_alpha3_composition.py` puts the program together. `tools/campaign_alpha31_hotfix.py` lists the layers in order; `tools/campaign_release_v1.py` is the registry of the newer ones. There are 309.
- The order is fixed, because addresses follow from it. A correction is a new layer, not an edit of an old one. This is why the names still say "alpha": they are the history of the program.
- `packaging/alpha3-base/` is the starting point of the layers: a recipe that makes the project's Alpha 3 program from the original.

## The parts

| Folder or file | What it is |
|---|---|
| `tools/campaign_*.py` | Engine layers, and the launcher's services for saving, loading and travel |
| `tools/mission_*.py` | Mission preparation: two squads, and corrections of the original scripts |
| `packaging/alpha02/alpha02_install.py` | The installer's work: checks, building the game, Solo Play, importing saves, uninstall |
| `packaging/alpha02/alpha02_launch.py` | Starts the game and runs the co-op services beside it |
| `packaging/alpha02/curtain-*.txt` | Loading pictures, compressed |
| `packaging/windows/src` | Setup and launcher windows (C#), which call the Python scripts |
| `packaging/coop-alpha` | File safety helpers and the debug recorder |
| `network-helper` | A separate program that asks the router for port forwarding and tests the connection |
| `tools/build_alpha31_package.py` | Builds the installer, see [BUILDING.md](BUILDING.md) |

## Notes in the comments

The source is published exactly as it is in the released installer, so that the release can be rebuilt byte for byte. Many comments therefore refer to internal notes and test recordings (`poc/…`, `~/claude/…`) and to the reviewers and AI tools that took part in the development. These notes are not published. The comments state the finding itself; the reference only says where the evidence was kept.
