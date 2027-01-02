# Building

The result is `Fallout-Tactics-Co-op-1.4.1-Setup.exe`, the installer for Steam and GOG copies of the game. The build only reads your game folder.

It replaces the two 1.4 installers: the standard one was built from the tag `v1.4`, the one for Steam copies from commit `6ae4e25`; use those and their own notes to rebuild them. All three install the same game program and play together.

## What you need

- Linux with Python 3.14 and GNU binutils (`as`, `ld`, `objcopy`, `nm`, with 32-bit x86 support). The release was built this way. Python 3.14 matters only if you want the identical file, because other versions may compress differently. Building on Windows itself is not tested.
- About 1 GB of free space. A build takes under a minute on a current PC.
- An **unmodified** English Steam or GOG installation of Fallout Tactics. `BOS.exe` must have the SHA-256 `c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40`; the build checks it.

No Python packages are needed.

## The quick way: rebuild and compare the released installer

If you have the released installer, the build can take the parts from it that were compiled elsewhere: Setup, the launcher, the Python runtime and the Network Helper. Everything else is made from this source.

```sh
python3 -B tools/build_alpha31_package.py \
    --original "/path/to/Fallout Tactics" \
    --from-installer Fallout-Tactics-Co-op-1.4.1-Setup.exe \
    --stage build
sha256sum build/Fallout-Tactics-Co-op-1.4.1-Setup.exe
```

The result is identical to the release:

| File | SHA-256 |
|---|---|
| `Fallout-Tactics-Co-op-1.4.1-Setup.exe` | `43e2bd8146dbbd5d4c0e885617391eb40774f729c61a29e23646fa5017996a2b` |
| `BOS.exe`, the game program that Setup builds on the player's PC | `0bbe1c0fbff313655b5a6087dfce5acab4325acb98367e457ecb21d7277d2a76` |

`--stage` must be a new folder. It also receives `installer-fixture/` (the unpacked package) and `receipt.json`.

## Building every part yourself

1. **Setup and launcher**, on Windows 10 or 11, with the C# compiler that is part of Windows:

   ```
   powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
   ```

   This writes both programs and `build.json` to `packaging/windows/own-build`.
2. **Python runtime:** download [python-3.14.10-embed-amd64.zip](https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip). The build checks its hash.
3. **Network Helper:** in the folder `network-helper`, follow [its build instructions](../network-helper/docs/BUILD.md) and make `helper.zip` as described there.
4. **Installer:**

   ```sh
   python3 -B tools/build_alpha31_package.py --original "/path/to/Fallout Tactics" --stage build \
       --python-runtime python-3.14.10-embed-amd64.zip \
       --network-helper network-helper/helper.zip --own-helper \
       --programs packaging/windows/own-build
   ```

The game program is again exactly `0bbe1c0f…`, and your installer works together with the released one. The installer file itself differs, because the C# compiler and PyInstaller stamp every build. For Setup and the launcher, that is a time stamp and a build ID, 19 bytes per program.

## Changing the code

- The build and the installer check their results against hashes. After a change to the engine layers, the new image hash has to be entered as `ALPHA31_HOTFIX1_IMAGE_SHA` in `tools/campaign_roster_format.py`; the check that fails names the place.
- Two players can only play together with the same version. Give a changed version its own name and join number, so that it does not meet the released one by accident.

## Tests

```sh
python3 tests/run.py                 # everything your setup allows
python3 -B -m unittest tests.test_NAME
cd network-helper && python3 -B -m unittest discover -s tests
```

Tests that need the original game look for it in `game/app` (a folder or a link, ignored by Git) and are left out by `tests/run.py` when it is not there. Some also need `gcc`, binutils and `qemu-i386`: they run the finished machine code in an emulator. This is a selection of the project's tests. Those that depend on saved games and recordings, which are not published, were left out; in the remaining modules, single tests of that kind are skipped.
