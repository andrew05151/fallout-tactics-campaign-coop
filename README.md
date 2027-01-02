# Fallout Tactics Co-op

**Version 1.4 — First public release | Windows PC**

## [⬇ Download](https://github.com/andrew05151/fallout-tactics-campaign-coop/releases/latest)

**Installer 1.4.1 is an installer-only update.** The game itself is still version 1.4. If your 1.4 installation works, you do not need to update, and you can play with someone who installed with 1.4.1.

Play the original Fallout Tactics campaign together with a friend.

Fallout Tactics Co-op is a native two-player cooperative campaign mod built on the game's original multiplayer engine. Instead of fighting each other in multiplayer battles, you share a Brotherhood squad and experience the original campaign together, from the first mission to the finale.

The mod is free and designed to preserve the original story, atmosphere and gameplay.

## Features

- **Full story campaign:** all 20 numbered missions, Springfield, all five bunkers and the campaign endings, with World Map travel and random and special encounters.
- **Shared squad:** divide up to six soldiers between two players. Recruit, equip and train your soldiers as you progress.
- **Persistent campaign:** keep your equipment, vehicles, experience, skills, perks and reputation between missions and play sessions.
- **Cooperative gameplay:** fight, heal, trade, gamble, explore and drive vehicles together, with shared conversations, briefings and films.
- **Return to completed missions:** revisit most locations to recover loot, equipment and vehicles, or visit traders.
- **Native multiplayer:** automatic travel between areas, shared campaign saves and recovery after defeat. No dedicated server required.
- **Map pings:** Alt + left-click to mark a location for your partner, with a minimap indicator and sound.
- **Custom loading artwork:** new mission, bunker, encounter and defeat loading screens.
- **Optional Solo Play:** install a separate single-player copy with original-game corrections.

## Requirements

Both players need:

- An unmodified English copy of Fallout Tactics from Steam or GOG (without other mods or patches; the high-resolution patch that comes with the Steam game is allowed). Other language editions have not been tested.
- Windows 10 or 11.
- A local NTFS drive with approximately 1.7 GB of free space (an additional 1.7 GB for optional Solo Play, plus space for saves).
- The same version of Fallout Tactics Co-op. Installer 1.4.1 and the earlier 1.4 installers install the same game, so all of these players can play together, on Steam and GOG.
- DirectPlay, which the installer and launcher can help enable.

## Installation

1. Install Fallout Tactics from Steam or GOG.
2. Download `Fallout-Tactics-Co-op-1.4.1-Setup.exe` from the [release page](https://github.com/andrew05151/fallout-tactics-campaign-coop/releases/latest) and run it. It is the recommended installer for both Steam and GOG copies and replaces the two separate 1.4 installers.
3. Select your original game folder if Setup has not found it automatically. In Steam, right-click the game and choose **Manage > Browse local files** to see where it is.
4. Choose a separate installation folder, outside Program Files, your Steam library and cloud-synchronized folders.
5. Choose any optional features, including Solo Play and a desktop shortcut. If updating from an earlier Co-op version, you can also import your existing saves.
6. Click **Install** and wait for Setup to finish.

Setup creates a separate copy of the game. Your original Fallout Tactics installation is not modified, and the download does not include the original game.

The installer is unsigned, so Windows may display a security warning. Only run the installer obtained from the official release page.

Some security programs, Microsoft Defender among them, have reported earlier 1.4 installers as a threat and blocked them. If that happens, leave your protection on, compare the file's SHA-256 with the one on the release page, and report it to us with the name that your security program shows.

## How to play

1. Both players open **Fallout Tactics Co-op 1.4** from the Start Menu or desktop shortcut. The Play button in Steam still starts the original game.
2. For Internet play, open **Network Helper** on both PCs and follow the connection guide. Leave it running while you play.
3. One player selects **Host**, and the other selects **Guest** in the launcher.
4. Use the game's multiplayer screens to create and join the campaign over TCP/IP, using the Host's address.
5. Start a new campaign or load an existing save.

The Host chooses the main character and difficulty. The Guest starts a new campaign with Stitch and Farsight. Each player independently controls their assigned soldiers, and the Host can change squad assignments at bunkers.

The Guest automatically follows the Host between missions, bunkers and encounters. If the Guest loses all their soldiers, they can watch and receive new recruits at the next bunker.

## Saving and continuing

- The Host saves the campaign. The Guest receives a copy named `From Host - <name>` and can host a later session using that save. Soldiers remain assigned to the Host and Guest roles.
- Use the game menu to save or load in missions and bunkers. To resume a World Map save, use **Load Campaign** from the Main Menu.
- The game also autosaves as you travel between areas.
- After a defeat, the Host can choose to reload the latest save, bringing both players back to the lobby.
- If a connection drops, resume from a save and have your partner join again.

**Helpful tips**

- Use Steal to exchange equipment between your squads without a skill check.
- If a mission trader opens a conversation first, close it and click the trader again to barter.
- Keep a few separate campaign saves as you play.

## Known limitations

- Co-op supports two players in real-time combat. Custom characters, turn-based combat and Tough Guy mode are not available.
- Manual pause and quick-save/load shortcuts are unavailable. Use the game menu instead; opening menus does not pause combat.
- You cannot save inside special encounters. Komodo Man is skipped, and a few other special encounters have been adapted for co-op.
- Cheyenne Mountain and the Calculator cannot be revisited.
- Destroyed vehicles and their trunk contents are lost when leaving a random encounter. Squad hotkey groups need to be reassigned after area changes.
- Dialogue item rewards go to the Host's nearest soldier. Solo Play and co-op use separate saves.
- Mod-added messages are in English. Recommended resolutions are 800×600 and 1024×768.

## Troubleshooting

- **Unable to connect?** Use Network Helper on both PCs, check that both players have the same mod version and allow game traffic through Windows Firewall on the appropriate network.
- **DirectPlay required?** Follow the launcher's instructions to enable DirectPlay under Windows Legacy Components.
- **Loading slowly?** Allow transfers to finish while progress is moving.
- **Lost connection or a failed transition?** Return to the Main Menu and rejoin, or load the last good campaign save.

To report a bug, enable **Debug logging** in both launchers. Use **Open logs folder** to collect the logs, and include the mission, approximate time and what happened on each player's screen. Check logs for personal information before posting them publicly.

## Original campaign fixes

In addition to adding co-op, the mod fixes a number of longstanding problems in the original campaign while preserving its story and balance.

- Corrected broken mission objectives, triggers, debriefings and quest rewards.
- Restored missing dialogue, patrols, faction behavior and escape paths.
- Corrected recruit availability, reputation and merchant inventories.
- Fixed campaign issues in Freeport, Macomb, Peoria, Quincy, Springfield, Buena Vista and other locations.
- Restored the intended behavior of several broken perks and skills.
- Fixed various campaign crashes and save-related problems.

Most of these corrections are also available through the optional Solo Play installation.

## Credits and license

An unofficial fan project, developed with AI-assisted programming and artwork under the project owner's direction. Not affiliated with the game's rights holders.

Thanks to the Fallout Tactics modding community, including the [Fallout Tactics Script Extender (FTSE)](https://github.com/melindil/FTSE) project. The Unofficial Patch was consulted as a reference for known game bugs; its files are not included.

The mod is free for personal, non-commercial use. Its source is available to read, study, compile and modify privately, but it is not open source. **Prior written permission is required** to redistribute the mod, publish modified versions, use its code, campaign modifications or artwork in another project, or make commercial use of it. The full terms are in the [license](LICENSE).

Third-party components keep their own licenses, including the MIT-licensed parts from FTSE. Fallout Tactics and its original assets belong to their respective rights holders; this project claims no ownership of them.

## Source and building

This repository holds the source of version 1.4 and of its installer 1.4.1: the engine and campaign changes, the launcher, the installer and the Network Helper. It contains no original game files. To build the installer you need your own unmodified English Steam or GOG copy of the game.

- [Building the installer](docs/BUILDING.md)
- [How the mod is put together](docs/ARCHITECTURE.md)
- [Changelog](CHANGELOG.md)
- [License](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md)

## Contributing

Bug reports, suggestions and pull requests are welcome. You may fork this repository on GitHub to prepare a contribution. By submitting one, you agree to section 4 of the [license](LICENSE): you keep your copyright, and the project may use and distribute your contribution. To ask for any other permission, open an issue.
