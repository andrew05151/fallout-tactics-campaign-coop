#!/usr/bin/env python3
"""Build the installer of Fallout Tactics Co-op 1.4 from this repository and your own copy of the game.  See docs/BUILDING.md.

usage: build_alpha31_package.py --original GAME_FOLDER --stage NEW_FOLDER
           ( --from-installer Fallout-Tactics-Co-op-1.4.1-Setup.exe [--setup SETUP.exe]
           | --python-runtime python-3.14.10-embed-amd64.zip --network-helper HELPER.zip [--own-helper] [--programs FOLDER] )

The package grew out of the Alpha 3 package.  packaging/alpha3-base holds what the build still needs of it: its manifest, the recipe that
makes the Alpha 3 program from the original BOS.exe, a mission recipe, and the modules that the installer carries in their Alpha 3 form
(the build itself uses the current form in tools/).  Output: STAGE/Fallout-Tactics-Co-op-1.4.1-Setup.exe (the one-file Setup),
STAGE/Fallout-Tactics-Co-op-1.4.1-Setup.zip (the same package) and STAGE/receipt.json.  --test adds -TEST to both names.
The game folder is only read.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import campaign_alpha3_composition as composition
from tools import campaign_curtain_art_table as curtain_table
from tools import campaign_release_v1 as release_v1
from tools import campaign_roster_format as fmt
from tools import copy_recipe
from tools import windows_frontend

SOLO_PINS = 'packaging/alpha02/solo-maps.json'
FROZEN_MANIFEST_SHA = '65ec120b84527a9b29df7b55b844a66ff40919520ad940411a43233b2da70891'
ALPHA = Path('packaging/alpha02')
BASE = ROOT / 'packaging/alpha3-base'
MANIFEST, RECIPE = ALPHA / 'package-manifest.json', ALPHA / 'native.recipe.json'
# files this branch changes (relative to the frozen package) and the files it adds
CHANGED = ('tools/mission_preservation.py', 'packaging/coop-alpha/alpha_record.py', 'tools/campaign_roster_format.py', 'tools/campaign_checkpoint.py', 'tools/campaign_alpha3_composition.py',
           'packaging/alpha02/alpha02_profile.py', 'packaging/alpha02/alpha02_install.py',
           'packaging/coop-alpha/alpha_install.py',      # Alpha 5 NR-D (H6): the installer's reparse-point rule
           'packaging/alpha02/alpha02_observe.py', 'packaging/alpha02/alpha02_workers.py',
           'packaging/alpha02/alpha02_launch.py',
           'tools/mission_unified_m1.py',           # V1.2: without its diagnostic mission
           'tools/mission_original_squad.py',       # V1.1: the slot table is read apart from the free-chain check
           'tools/campaign_encounter_capture.py', 'tools/campaign_load_bootstrap.py', 'tools/campaign_export_recovery.py', 'tools/campaign_encounter_admission.py',
           'tools/campaign_entry_load_worker.py', 'tools/campaign_authored_cache.py',
           'tools/mission_random_encounter_continuation.py', 'tools/campaign_load_delivery_worker.py', 'tools/campaign_load_delivery.py', 'tools/campaign_load_payload.py',
           'tools/campaign_map_checkpoint.py', 'tools/mission_freeport_continuation.py',
           'tools/campaign_map_checkpoint_worker.py',
           'tools/mission_bunker_continuation.py',
           'tools/campaign_bunker_load.py', 'tools/campaign_freeport_roster.py', 'tools/campaign_load_host.py',
           'tools/campaign_intermission_ownership.py', 'tools/campaign_freeport_departure.py', 'tools/campaign_encounter_return_map.py',
           'tools/campaign_runtime_observer.py', 'tools/campaign_recruits_workflow.py', 'tools/campaign_warrior.py', 'tools/campaign_m1_auto_worker.py',
           'tools/mission_campaign_failure.py', 'tools/mission_fidelity.py', 'tools/mission_freeport_quests.py', 'tools/mission_rockfalls_quests.py',
           'packaging/alpha02/StartHost.cmd', 'packaging/alpha02/StartGuest.cmd',
           'packaging/alpha02/start-host.sh', 'packaging/alpha02/start-guest.sh')
# files of the frozen package that a player does not get: a diagnostic mission generator, and the module that calls it
DROPPED = ('tools/mission_integrated_endpoint_probe.py',)
DIAGNOSTIC = (b'mission_integrated_endpoint_probe', b'survivor_endpoint')
# Version 1.4: the owner's public readme is the player's document.  It is installed as README.md.
PLAYER_README, PLAYER_README_SOURCE = 'packaging/alpha02/README.md', 'packaging/README_PUBLIC.md'
ADDED = (
         'packaging/alpha02/alpha02_crash.py',     # Release V1: crash report; its game layer is shipped by the Release V1 registry below
         'tools/campaign_guest_save_copy.py',      # the Guest keeps the Host's manual saves
         'tools/campaign_latest_save.py',          # V1.1: the save the Host's return after a game over loads
         'tools/campaign_free_list_repair.py',   # V1.1: a save V1 wrote with a destroyed vehicle is corrected in the loaded copy
         'tools/campaign_save_recovery.py',      # Release V1: the launcher puts back a save an interrupted write set aside
         'tools/campaign_load_cleanup.py',       # V1.1: the launcher removes old area-change saves
         'tools/campaign_checkpoint_cleanup.py', # V1.2: the launcher removes checkpoint copies nothing reads any more
         'tools/campaign_message_tick_log.py',   # V1.1: the launcher logs a message window released with different ticks
         'packaging/alpha02/WindowsInstall.cmd', 'packaging/alpha02/alpha02_gui_session.py',
         'tools/campaign_transient_io.py',      # Alpha 5 NR-D (M6): bounded retry of transient Windows file errors
         'tools/campaign_barter_queued_click.py', 'tools/campaign_field_barter_phase_bound.py', 'tools/campaign_m1_load_party_probe.py', 'tools/campaign_phase_bank_recycle.py', 'tools/campaign_conversation_queued_click.py', 'tools/campaign_barter_teardown_guard.py', 'tools/campaign_story_speech_native_close.py', 'tools/campaign_character_modal_stale.py', 'tools/campaign_arrival_retirement.py', 'tools/campaign_recruiter_speech.py', 'tools/campaign_coop_faction_penalty.py', 'tools/campaign_recruits_vehicle_owner.py', 'tools/campaign_recruits_refusal_safety.py', 'tools/campaign_recruits_park_sites.py', 'tools/campaign_coop_kill_tally.py','tools/campaign_bunker_direct_barter.py', 'tools/campaign_encounter_merchants.py', 'tools/campaign_blocking_message_ack.py', 'tools/campaign_field_barter_abort.py', 'tools/campaign_guest_window_pause.py', 'tools/campaign_transition_reset_chain.py', 'tools/campaign_guest_popup_hold.py', 'tools/campaign_field_barter.py', 'tools/campaign_paired_ending.py', 'tools/campaign_guest_ending_popups.py', 'tools/campaign_field_barter_guard.py', 'tools/campaign_story_force_speech.py', 'tools/campaign_popup_pause.py', 'tools/campaign_rehire_order.py', 'tools/campaign_story_jefferson.py', 'tools/campaign_story_jefferson_departure.py', 'tools/campaign_story_jefferson_identity.py', 'tools/campaign_story_jefferson_lobby.py', 'tools/campaign_map_tick_latch.py', 'tools/campaign_story_stlouis.py', 'tools/campaign_story_stlouis_departure.py', 'tools/campaign_story_stlouis_identity.py', 'tools/campaign_story_stlouis_lobby.py', 'tools/campaign_combat_record_bounds.py', 'tools/campaign_story_mardin.py', 'tools/campaign_story_mardin_departure.py', 'tools/campaign_story_mardin_identity.py', 'tools/campaign_story_mardin_lobby.py', 'tools/campaign_story_quincy.py', 'tools/campaign_story_quincy_departure.py', 'tools/campaign_story_quincy_identity.py', 'tools/campaign_story_quincy_lobby.py', 'tools/campaign_story_set.py', 'tools/campaign_story_set_departure.py', 'tools/campaign_story_set_identity.py', 'tools/campaign_story_set_lobby.py', 'tools/campaign_barter_offer_membership.py', 'tools/campaign_story_vehicle_seats.py', 'tools/campaign_new_campaign_scope.py', 'tools/campaign_map_save_names.py', 'tools/campaign_minimap_player_guard.py', 'tools/campaign_story_vehicle_passengers.py', 'tools/campaign_story_vehicle_order.py', 'tools/campaign_story_vehicle_units.py', 'tools/campaign_story_width.py', 'tools/campaign_mission_return_departure.py', 'tools/campaign_mission_return_encounters.py', 'tools/campaign_new_campaign_screen.py', 'tools/campaign_map_manual_save.py', 'tools/campaign_map_manual_save_worker.py', 'tools/campaign_host_transition_reset.py', 'tools/campaign_barter_unstage_sync.py', 'tools/campaign_story_pages_reset.py', 'tools/campaign_guest_transition_reset.py', 'tools/campaign_curtain_guest_destination.py', 'tools/campaign_curtain_backbuffer.py', 'tools/campaign_return_special_deferral.py', 'tools/campaign_return_encounter_guard.py', 'tools/campaign_story_vehicle_followups.py', 'tools/campaign_story_vehicle_start.py', 'tools/campaign_story_vehicle_owner.py', 'tools/campaign_story_departure.py', 'tools/campaign_story_table.py', 'tools/campaign_story_roster.py', 'tools/campaign_story_identity.py',
         'tools/campaign_story_lobby.py', 'tools/campaign_story_team.py', 'tools/campaign_story_team_rules.py',
         'tools/campaign_story_vehicles.py', 'tools/campaign_story_scenery.py', 'tools/campaign_story_scenery_gate.py',
         'tools/mission_story_roster.py', 'tools/mission_story_continuation.py', 'tools/mission_story_quests.py', 'tools/mission_authoring_fixes.py', 'tools/mission_m1_fixes.py', 'tools/campaign_coop_script_timer.py', 'tools/campaign_special_exhausted.py', 'tools/campaign_ftse_fixes.py', 'tools/campaign_reserve_xp.py', 'tools/campaign_reserve_xp_lobby.py', 'tools/campaign_map_own_view.py', 'tools/campaign_banner_repaint.py', 'tools/campaign_edge_gate.py', 'tools/campaign_wine_redraw.py', 'tools/campaign_recruits_dismiss_precheck.py', 'tools/campaign_world_map_quit_disarm.py', 'tools/campaign_join_discovery_interval.py', 'tools/campaign_curtain_story_art.py', 'tools/campaign_guest_rejoin_reset.py', 'tools/campaign_no_contact_notice.py', 'tools/campaign_crt_heap_serialized.py', 'tools/campaign_vehicle_follows_party.py', 'tools/campaign_alpha5_state.py', 'tools/campaign_seamless_load.py', 'tools/campaign_dplay_single_provider.py', 'tools/campaign_conversation_pause_release.py', 'packaging/alpha02/LICENSE-FTSE.txt', 'packaging/alpha02/LICENSE.txt', 'packaging/alpha02/THIRD_PARTY_NOTICES.txt', 'tools/campaign_story_springfield.py', 'tools/campaign_story_springfield_departure.py', 'tools/campaign_story_springfield_identity.py', 'tools/campaign_story_springfield_lobby.py', 'tools/campaign_story_springfield_speech.py', 'tools/campaign_transfer_scratch.py', 'tools/campaign_transfer_bound.py', 'tools/mission_m1015_fixes.py', 'tools/campaign_story_m1015.py', 'tools/campaign_story_m1015_departure.py', 'tools/campaign_story_m1015_identity.py', 'tools/campaign_story_m1015_lobby.py', 'tools/campaign_story_m1015_speech.py', 'tools/campaign_story_m1015_disabled.py', 'tools/campaign_story_m1015_return.py', 'tools/campaign_bunker_delta.py', 'tools/campaign_story_m1015_briefing.py', 'tools/campaign_story_m1015_escort.py', 'tools/campaign_curtain_m1015_art.py', 'tools/campaign_curtain_m1015_guest.py', 'tools/campaign_mission_return_autosave.py', 'tools/campaign_refusal_notice.py', 'tools/campaign_guest_encounter_bolt.py', 'tools/campaign_coop_end_screen.py', 'tools/campaign_mission_return_checkpoint.py',
         'tools/mission_story_controllers.py', 'tools/mission_story_audit.py',
         # M16-M20 preparation (branch prep/missions-16-20): the six new stories' layers, rows and mission files, Bunker Epsilon
         'tools/campaign_story_m1620.py', 'tools/campaign_story_m1620_chain.py', 'tools/campaign_story_m1620_departure.py',
         'tools/campaign_story_m1620_identity.py', 'tools/campaign_story_m1620_lobby.py', 'tools/campaign_story_m1620_speech.py',
         'tools/campaign_story_m1620_width.py', 'tools/campaign_bunker_epsilon.py', 'tools/campaign_curtain_m1620_guest.py',
         'tools/mission_fix_rows.py', 'tools/mission_m1620_rows.py', 'tools/mission_bunker_epsilon_rows.py', 'tools/mission_m1620_shared_rows.py', 'tools/mission_placements.py',
         'tools/mission_m16_canyon_city.py', 'tools/mission_m17_buena_vista.py', 'tools/mission_m18_scott_city.py',
         'tools/mission_m19_cheyenne_mountain.py', 'tools/mission_m20_vault0.py', 'tools/mission_m20_locale.py', 'tools/mission_calculator_name.py', 'tools/solo_maps.py',
         'packaging/alpha02/install.sh',           # Release V1: the Linux installer (text menu)
         'tools/mission_preset_registry.py', 'tools/mission_preset_m1.py', 'tools/mission_m1_story.py', 'tools/campaign_premade_select.py', 'packaging/alpha02/newcampaign-snake.recipe.json', 'packaging/alpha02/newcampaign-peter.recipe.json',
         'packaging/alpha02/newcampaign-betty.recipe.json', 'packaging/alpha02/newcampaign-wilma.recipe.json', 'tools/campaign_m1_saved_world.py', 'tools/campaign_curtain_art_table.py', 'tools/campaign_curtain_art_destinations.py', 'tools/campaign_loading_curtain.py', 'tools/campaign_curtain_art.py', 'tools/campaign_authored_alpha31.py',
         'tools/campaign_authored_aliases.py', 'tools/campaign_alpha31_hotfix.py', 'tools/campaign_hotfix_layer.py',
         'tools/campaign_barter_unstage_guard.py', 'tools/campaign_barter_native_close.py',
         'tools/campaign_recruits_stale_state.py', 'tools/campaign_barter_stale_handles.py',
         'tools/campaign_barter_watchdog.py', 'tools/campaign_encounter_xp.py', 'tools/campaign_encounter_check_gate.py', 'tools/campaign_recruits_quiet_target.py',
           'tools/campaign_map_sync.py', 'tools/campaign_coop_setup.py', 'tools/campaign_curtain_confirm.py', 'tools/campaign_map_prompt.py', 'tools/campaign_curtain_destination.py', 'tools/campaign_bunker_retire_fresh.py', 'tools/campaign_curtain_refusal_release.py', 'tools/campaign_map_marker_click.py', 'tools/campaign_recruits_open_refuse.py', 'tools/campaign_coop_options_lock.py', 'tools/campaign_dead_lobby_leave.py', 'tools/campaign_revisit_exit_grid.py', 'tools/campaign_authored_click_line.py', 'tools/campaign_celsius_barter.py', 'tools/campaign_authored_xp.py', 'tools/campaign_briefing_suppress.py', 'tools/campaign_briefing_present.py', 'tools/campaign_guest_pair_m1.py', 'tools/mission_guest_pair_m1.py', 'tools/campaign_m1_save.py', 'tools/campaign_m1_load.py', 'tools/campaign_m1_load_continuation.py', 'tools/campaign_m1_saved_path.py', 'tools/campaign_load_receipt.py', 'tools/campaign_original_map_restore.py', 'tools/campaign_briefing_m1_context.py', 'tools/campaign_original_map_component.py', 'tools/campaign_recruits_agreement.py', 'tools/campaign_dead_lobby_live_exit.py', 'tools/campaign_recruits_peer_loss.py', 'tools/campaign_dialogue_tick_agreement.py', 'tools/campaign_revisit_exit_timer.py', 'tools/campaign_encounter_script_exit.py', 'tools/campaign_encounter_script_outcome.py', 'tools/campaign_dialogue_wire_admission.py',
         'tools/campaign_alpha4_progression.py', 'tools/campaign_coop_reputation.py', 'tools/campaign_reputation_writers.py',
         'tools/campaign_reputation_rank.py', 'tools/campaign_reputation_recruits.py', 'tools/campaign_reputation_promotion.py',
         'tools/campaign_barter_authored_npcs.py', 'tools/campaign_post_story_departure.py', 'tools/campaign_world_clock.py', 'tools/campaign_world_clock_departure.py', 'tools/campaign_natural_healing.py', 'tools/campaign_bunker_identity.py', 'tools/campaign_bunker_first_entry.py', 'tools/campaign_bunker_recruit_pool.py', 'tools/campaign_recruits_world_reset.py', 'tools/campaign_barter_quartermaster.py', 'tools/campaign_direct_bunker.py', 'tools/campaign_curtain_locations.py', 'tools/campaign_bunker_gamma.py',
         'tools/campaign_special_admit.py',      # Alpha 5 CP3 SE
         'tools/campaign_banner_play_mode.py',      # Alpha 5 CP3 PO-01
         'tools/campaign_recruits_assignment_layout.py',      # Alpha 5 CP3 PO-27
         'tools/campaign_guest_map_arrows.py',      # Alpha 5 CP3 WM
         'tools/campaign_refusal_reasons.py',      # Alpha 5 CP3 WM
         'tools/campaign_display_fit.py',      # Alpha 5 CP3 PO-21
         'tools/campaign_special_z22.py',      # Alpha 5 CP3 PO-22
         'tools/campaign_peer_left_screen.py',      # Alpha 5 CP3 PO-08
         'tools/campaign_departure_notice.py',                # Alpha 5 CP3 PO-03 / PO-07
         'tools/campaign_alpha5_session_guards.py',           # Alpha 5 Neon remediation A
         'tools/campaign_skill_check_crit.py',                # Alpha 5 Skill-Check Hotfix 1
         # M16-M20 preparation: the mission chain (M19 to Vault 0 to the Calculator) and its script rows
         'tools/campaign_direct_departure.py', 'tools/campaign_silent_ending.py', 'tools/campaign_film_width.py', 'tools/campaign_film_banks.py', 'tools/campaign_finale_gate.py', 'tools/campaign_victory_screen.py',
         'tools/mission_chain_conditions.py', 'tools/mission_chain_rows.py',
         'tools/campaign_special_party_count.py', 'tools/campaign_special_force_speech.py', 'tools/campaign_special_selected_count.py',
         'tools/campaign_release_v1.py', *('tools/%s.py' % name for name in release_v1.NAMES),      # Release V1: the layer registry and its layers
         'tools/campaign_story_revisit_launch.py',      # Release V1: the owners of a completed mission entered again
         'tools/campaign_mission1_roster.py',      # V1.2: Mission 1 prepared as a story mission
         *(curtain_table.member(key) for key in curtain_table.ALPHA4_ART),
         *(curtain_table.v1_member(key) for key in curtain_table.V1_ART))      # Release V1 curtain art


# Generated assets that intentionally differ from the frozen manifest, pinned: the Brahmin Wood script corrections
# (tools/mission_m1_fixes.py) in the one New Campaign map the frozen package already generated.
CORRECTED = {'core/missions/coop/BrahminWood-Alpha02-Unified.mis': '415a92a576c32e1469694087cbedde364292a9ab52d4f5b97ff934eb44fe2571'}


def digest(raw):
    return sha256(raw).hexdigest()


def stamp(raw):
    return dict(bytes=len(raw), sha256=digest(raw))


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')


def alpha3_program(original):
    """The Alpha 3 program, which the later layers are built on, from the original BOS.exe."""
    recipe = json.loads((BASE / RECIPE.name).read_bytes())
    return b''.join(original[op['copy'][0]:sum(op['copy'])] if 'copy' in op else bytes.fromhex(op['insert']) for op in recipe['operations'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--original', required=True, help='your unmodified game folder (Steam or GOG)')
    ap.add_argument('--stage', required=True, help='a new folder for the result')
    ap.add_argument('--from-installer', help='take the Windows programs, the Python runtime and the Network Helper from this released installer')
    ap.add_argument('--setup', help='with --from-installer: use this compiled Setup program in place of the one in that installer')
    ap.add_argument('--python-runtime', help='the pinned Python embeddable ZIP from python.org')
    ap.add_argument('--network-helper', help='the release ZIP of the Network Helper (pinned)')
    ap.add_argument('--own-helper', action='store_true', help='the Network Helper ZIP is your own build')
    ap.add_argument('--programs', help='folder with the two compiled programs and their build.json (packaging\\windows\\build.ps1 makes it; default: packaging/windows/bin)')
    ap.add_argument('--test', action='store_true', help='label the packages TEST')
    a = ap.parse_args()
    if not a.from_installer and not (a.python_runtime and a.network_helper):
        ap.error('--from-installer, or --python-runtime and --network-helper, required')
    if a.setup and not a.from_installer:
        ap.error('--setup needs --from-installer')
    stage, original = Path(a.stage).absolute(), Path(a.original).absolute()
    fixture = stage / 'installer-fixture'
    assert not fixture.exists(), 'fresh stage required'
    base_raw = (BASE / MANIFEST.name).read_bytes()
    assert digest(base_raw) == FROZEN_MANIFEST_SHA
    base = json.loads(base_raw)
    files = {}
    for name, expected in base['files'].items():
        if name in CHANGED or name in DROPPED or name == str(RECIPE):
            continue
        kept = next((path for path in (BASE / name, BASE / Path(name).name) if path.is_file()), ROOT / name)
        data = kept.read_bytes()
        assert stamp(data) == expected, name
        files[name] = data
    assert fmt.ALPHA31_AUTHORED_IMAGE_SHA != '0' * 64
    for name in CHANGED:
        files[name] = (ROOT / name).read_bytes()
    for name in ADDED:
        assert name not in files
        files[name] = (ROOT / name).read_bytes()
    assert PLAYER_README not in files
    files[PLAYER_README] = (ROOT / PLAYER_README_SOURCE).read_bytes()
    assert not [name for name, data in files.items() if any(word in data for word in DIAGNOSTIC)]
    if a.from_installer:
        windows = windows_frontend.released_members(ROOT, a.from_installer, a.setup)
    else:
        windows = windows_frontend.members(ROOT, a.python_runtime, a.network_helper, a.programs, a.own_helper)
    assert not set(windows) & set(files)
    files.update(windows)
    raw = (original / 'BOS.exe').read_bytes()
    assert digest(raw) == 'c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40', 'the unmodified BOS.exe is required'
    frozen_exe = alpha3_program(raw)
    assert digest(frozen_exe) == fmt.ALPHA3_COLD_MAP_IMAGE_SHA
    image = composition.authored_candidate(frozen_exe)
    assert digest(image) == fmt.ALPHA31_AUTHORED_IMAGE_SHA
    image = composition.hotfix_candidate(frozen_exe)
    assert digest(image) == fmt.ALPHA31_HOTFIX1_IMAGE_SHA
    ops = copy_recipe.copy_operations({'original': raw}, image, block=32, max_insert=8192)
    files[str(RECIPE)] = canonical(dict(format='fot-alpha02-native-copy-1', source=stamp(raw), output=stamp(image),
        operations=[{'copy': op['copy'][1:]} if 'copy' in op else op for op in ops]))
    for name, data in files.items():
        path = fixture / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    code = '''
import hashlib,json,sys
from pathlib import Path
root,original = map(Path,sys.argv[1:])
sys.path[:0] = [str(root/'packaging/alpha02'),str(root)]
import alpha02_install as install
assert install.profile.WORLD_MAP and install.profile.CURTAIN
install.input_files(original)
native = install.reconstruct_native((original/'BOS.exe').read_bytes(),install.native_document((root/install.NATIVE_RECIPE).read_bytes()))
assert install.profile.loaded_checks(native)
assets = install.generated_missions(original,install.safe.document((root/install.MISSION_RECIPE).read_bytes()))
assets['BOS.exe'] = native
assert set(assets) == install.OUTPUTS
from tools import solo_maps
solo = solo_maps.pins(solo_maps.build(original, install.safe.regular))
print(json.dumps(dict(solo=solo, generated={name:dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()) for name,data in assets.items()})))
'''
    built = json.loads(subprocess.check_output(
        [sys.executable, '-I', '-B', '-c', code, str(fixture), str(original)], text=True))
    generated = built['generated']
    files[SOLO_PINS] = canonical(built['solo'])
    (fixture / SOLO_PINS).write_bytes(files[SOLO_PINS])
    for name, entry in base['generated'].items():
        if name in CORRECTED:
            assert generated[name]['sha256'] == CORRECTED[name], name
        elif name != 'BOS.exe':
            assert generated[name] == entry, name
    manifest = dict(base, image_sha256=digest(image), generated=generated,
                    files={name: stamp(data) for name, data in files.items()})
    raw_manifest = canonical(manifest)
    (fixture / MANIFEST).write_bytes(raw_manifest)
    name = 'Fallout-Tactics-Co-op-1.4.1-Setup' + ('-TEST' if a.test else '')
    archive = stage / (name + '.zip')
    out = subprocess.check_output([sys.executable, '-B', str(ROOT / 'tools/build_alpha02_package.py'),
        '--package-root', str(fixture), '--package-sha256', digest(raw_manifest), '--output', str(archive)], text=True)
    git = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True) if (ROOT / '.git').exists() else None
    revision = git.stdout.strip() if git else ''
    single = stage / (name + '.exe')
    single.write_bytes(windows_frontend.one_file(windows['Fallout Tactics Co-op Setup.exe'], archive.read_bytes()))
    result = dict(json.loads(out), git_revision=revision, runtime_files=len(files), generated_files=len(generated),
                  image_sha256=digest(image), package_sha256=digest(raw_manifest),
                  setup=dict(path=str(single), **stamp(single.read_bytes())))
    (stage / 'receipt.json').write_bytes(canonical(result))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
