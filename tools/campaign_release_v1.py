"""Release V1: the ordered registry of the tail layers added after the accepted campaign content (layer 203, ``campaign_special_selected_count``).

``NAMES`` is the one place that orders them; ``campaign_alpha31_hotfix`` appends ``LAYERS`` and ``hook_spans()``, the package list and the tests
read the same registry.  A layer module provides ``_append(raw)`` and ``HOOK_SPANS`` like every other layer, and ``PAGES`` when it adds another
number of 4 KiB pages than one (0 for an in-place change).  An address follows from the order, so accepted layers never move.
Only the integrating lead edits this file; a workstream builds its unregistered layer with ``EXTRA=`` of the test build tool.
"""
import importlib

NAMES = ('campaign_crash_note',                # V1-A: crash note written by the game's own exception filter
         # V1-B: network and shared windows
         'campaign_trade_complete',            # a waiting trade game also finishes on the partner's native ready value
         'campaign_film_partner_lost',         # the Host's film hold ends when the partner is gone
         'campaign_lobby_close_leaves',        # CLOSE on the co-op end screen leaves to the Main Menu
         'campaign_lobby_assigner_retry',      # the co-op slot is assigned again while a player is still on Auto
         'campaign_waiting_refresh',           # 60 pictures a second while the game waits (in place, no page)
         'campaign_transfer_progress',         # a slow campaign transfer ends only without progress (WAN-1)
         'campaign_load_late_loss',            # in-game Load: the Guest waits for a late report of the Host's leaving
         # V1-D: special encounters
         'campaign_special_z18_decline',       # the Komodo Man special is passed over silently in co-op
         'campaign_special_pipboy_pool',       # Pip always goes to the recruit pool in co-op
         'campaign_special_janet_line',        # Janet's forced line floats on both games
         # V1-E: engine, perks, Solo Play rules
         'campaign_sound_stop_order',          # a sound slot is stopped before its data is freed (in place, no page)
         'campaign_squad_perks',               # Host and Guest are one squad for the squad perks; Vat Skin reaches enemies
         'campaign_skill_book_useless',        # a skill book that teaches nothing is kept
         'campaign_brains_reputation',         # destroying the mission 26 brains costs no reputation
         'campaign_encounter_skin_tones',      # random encounters use the four natural skin presets (in place, no page)
         'campaign_solo_reserve_xp',           # the pool grant spends no recruit points; Solo Play keeps the granted experience
         'campaign_solo_vehicle_leave',        # Solo Play may leave a vehicle on a random map, as the original game
         'campaign_ammo_percent',              # ammunition modifiers shown rounded to the nearest percent
         'campaign_solo_recruit_button',      # Solo Play: the Recruits window's add arrow works again
         'campaign_curtain_pools',             # V1-F: loading pictures: Bunker and encounter pools, late missions
         'campaign_story_revisit',             # V1-R: return to a completed story mission
         'campaign_encounter_party_visible',   # V1-U: OB-1, the partner's soldiers are visible in encounters too
         'campaign_empty_view_encounter',      # V1-U: OB-2, a player without soldiers starts with the camera on the party
         'campaign_map_ping',                  # V1-U: Alt + left click marks a place for the partner
         'campaign_version_label',             # V1-U: main menu line "Fallout Tactics: Co-op 1.4 (date)"; the date is set at the freeze
         'campaign_solo_menu',                 # lead: a Solo Play folder shows the original menu, without CO-OP CAMPAIGN
         'campaign_general_briefing_hold',     # V1-E: a General's briefing page holds the World until both players closed it
         'campaign_closed_mission_text',       # lead: Brahmin Wood and Freeport turn the squad away in the game's own voice
         'campaign_shared_window_banner',      # V1-B: no Host-menu banner over a shared film or window
         'campaign_defeat_hold_release',       # V1-F: a Guest that waits for the Host's defeat ends after 20 s
         'campaign_end_screen_loss_quiet',     # V1-B: a lost partner neither covers nor closes a shown end screen
         'campaign_wrong_launcher_role',       # V1-E: a game started with the other launcher button says so at the co-op menu
         'campaign_briefing_wait_clock',       # V1-E: the START MISSION briefing's 90 s run from the admission, not through the transfer
         'campaign_debrief_partner_lost',      # V1-F: a partner lost during a debriefing no longer leaves the Host in the finished mission
         'campaign_m1_host_marker',            # V1-S: a co-op New Campaign marks the first mission's campaign on the Host too
         'campaign_abandoned_new_database',    # V1-S: an abandoned New Campaign no longer blocks the next co-op Load or Join
         'campaign_m1_arrival_map_retirement', # V1-S: after Mission 1 the Guest follows from the next World Map too (never-loaded campaign)
         'campaign_cold_map_record_reset',     # V1-R: a second Co-op Load of a World Map save in one process starts again
         'campaign_guest_start_clock',         # V1-S: in a new co-op campaign the Guest's World starts at the Host's time
         'campaign_map_options_close',         # lead: DONE and CANCEL close Game Options opened from the World Map over a live game
         'campaign_game_over_reload_screens',  # V1-W: after CLOSE on a co-op game over, Load Campaign (Host) and Join Campaign (Guest) open by themselves
         'campaign_rejoin_password',           # V1-S: the Guest types a room's password once; its automatic rejoins use it
         'campaign_observer_messages',         # lead: a co-op player in Observer Mode is heard by the other (in-game Load, shared windows, chat)
         'campaign_conversation_partner_lost',   # lead: a partner lost during a conversation no longer holds the Host's World for good
         'campaign_save_set_aside',            # V1-D: the save that is overwritten is set aside until the new one is complete
         'campaign_first_tick_records',        # lead: soldier records already used on the first tick are not built a second time
         'campaign_deleted_player_view',       # lead: map views do not walk a Player that was deleted with its World
         'campaign_start_refused_exit',        # lead: a mission that cannot start (partner lost while loading) leaves to the menu with a message
         # V1.1
         'campaign_load_server_left',          # V1.1-A: an in-game Load's Guest follows when only the Host's server player was reported gone
         'campaign_v11_net_version',           # V1.1-D: in co-op both players need the same release (11; every later release takes the next number)
         'campaign_game_over_return',          # V1.1-B: after a co-op game over the latest save is loaded and the Guest joins the new room by itself
         # V1.1-C: silent waits and endings
         'campaign_partner_lost_notice',       # a game ended during a trade or in the Recruits window says why at the main menu
         'campaign_partner_lost_loading',      # a partner lost at the very end of loading: the mission does not start, with a message
         'campaign_window_wait_notice',        # "Wait for the other player." on whichever game stands still for the partner's window
         'campaign_ready_lever_back',          # a Ready lever pulled while the save still arrives goes back
         'campaign_lobby_save_banner',         # both lobbies show the save on its way
         'campaign_load_card_progress',        # the Host's Load card shows what the Guest has received
         'campaign_sentry_start',              # a soldier's first sentry think time is the same on both PCs
         'campaign_message_tick_release',      # a window both players closed is released although its ticks differ
         'campaign_m1_dead_guest_records',     # the campaign goes on after Mission 1 when the Guest's Farsight died in it
         'campaign_load_m1_refusal',           # LOAD GAME during the game refuses a co-op Mission 1 save instead of never ending
         # V1.2: Mission 1 is a story mission: New Campaign starts the original Solo Play mission and opens it as a Co-op Load
         'campaign_story_mission1_identity',   # story 1 is admitted like the other stories (digits 01, context 3)
         'campaign_story_mission1_lobby',      # its lobby alias selects context 3, story 1
         'campaign_story_mission1_speech',     # the Raider leader's lines on both games
         'campaign_story_mission1_film',       # the opening film on both games
         'campaign_story_mission1_briefing',   # the opening briefing with the shared START MISSION
         'campaign_story_mission1_new',        # co-op New Campaign: the Host starts the original mission, the launcher loads it
         'campaign_story_mission1_alpha',      # the first entry into Bunker Alpha from the World Map
         'campaign_v12_revisit',               # return visits to Missions 1 and 2
         'campaign_v12_revisit_ending',        # their endings
         'campaign_partner_lost_map',          # a partner lost on the World Map: the Host gets a message
         'campaign_bunker_dead',               # a soldier who died in a Bunker does not end the session at the exit
         'campaign_recruit_pool_lost_companion',  # Stitch or Farsight, dead before the first Bunker entry, is no recruit
         'campaign_v12_return_first',          # a first visit to Mission 2 or 3 straight from a return visit
         'campaign_world_map_picture_release', # the World Map's terrain picture is freed with the campaign
         'campaign_load_map_save_current',     # LOAD GAME during the game knows a World Map save in every language
         'campaign_lobby_card_bound',          # the Host's Leave card after 75 s of an empty room
         'campaign_return_double_click',       # a double click on CLOSE keeps the return after a defeat
         'campaign_return_finding_word',       # the menu says FINDING SAVE... while the latest save is looked for
         'campaign_v12_shield',                # the squads take no damage between a success and the World Map
         'campaign_vehicle_save_load',         # saves with a destroyed vehicle on the map are written and loaded soundly
         'campaign_v12_cover_refused',         # a refused preparation: the loading cover does not stay over the game's message
         # after the human playtest of 2026-12-26
         'campaign_partner_transfer',          # Steal between the two players' soldiers always succeeds
         'campaign_ping_attention',            # the map ping: a minimap mark, a pulsing World marker, a sound
         'campaign_defeat_question',           # after a co-op defeat the Host is asked, the Guest follows the answer
         'campaign_defeat_cover',              # ... and a cover hides the menus until the new lobby is up
         # after the human playtest of 2026-12-27
         'campaign_mission_trader',            # Junction City: Juan trades after his talk; gambling stays closed in co-op
         'campaign_defeat_follow',             # the Guest follows the Host's answer after a defeat without a click
         'campaign_mission_trader_offer',      # a trader whose line changes with every talk trades between his talks
         'campaign_drug_duration',             # drugs last as long as in single player
         # V1.3
         'campaign_field_barter_ready',        # after a click trade the Client is ready again: conversations and the Bunker's last film
         # V1.3: gambling in two-player co-op
         'campaign_gamble_session',            # a click on a gambler opens the shared trade session with GAMBLE
         'campaign_gamble_play',               # GAMBLE is a confirmed action of that session, the original's own play on both games
         'campaign_gamble_talk',               # the conversation window's Gamble button: its DONE, then one order for both games
         'campaign_gamble_trader_talk',        # a trader who gambles talks and trades in turns, so his Gamble button stays reachable
         # V1.3: single player rules in co-op
         'campaign_coop_trade_reputation',     # trade prices take the main character's reputation into account
         'campaign_coop_path_budget',          # a path search may look as far as in single player (factor to 4.5, not to 3.0)
         'campaign_coop_sneak_range',          # a sneaking unit is found out at single player's range, not at twice that
         'campaign_coop_match_rules',          # friendly fire, action point regeneration, real time, time of day: not from the Host's bos.cfg
         'campaign_coop_early_criticals',      # the first three days protect a co-op squad from critical hits as in single player
         # V1.4: bodies
         'campaign_dead_guest_soldiers',       # a dead soldier of a seat not yet claimed is kept, with what he carries
         # V1.4: return visits
         'campaign_visit_conversation',        # a completed mission's people can be talked to again, so trade and gambling work there
         # V1.4: a player without living soldiers
         'campaign_observer_sight',            # sees nobody for the mission scripts (the General's speech in Mission 26); the screen stays free
         # V1.4: a Guest with a team of his own
         'campaign_encounter_team_alignment',  # a script's change of the BOS friends and enemies holds for the Guest's soldiers too
         # V1.3: World Map
         'campaign_map_save_wait')             # the Host's World Map is shown when its return save is written and it takes input

LAYERS = tuple(importlib.import_module('tools.' + name) for name in NAMES)
PAGES = sum(getattr(layer, 'PAGES', 1) for layer in LAYERS)


def hook_spans():
    return tuple(span for layer in LAYERS for span in layer.HOOK_SPANS)
