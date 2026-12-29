"""Alpha 3.1 hotfix 1 composition: the accepted Alpha 3.1 image plus eight small tail pages, in a fixed order.

1. ``campaign_barter_unstage_guard``: block the unsynchronised offer-box un-stage move.
2. ``campaign_barter_native_close``: Escape/Return in barter go through the synchronised Done.
3. ``campaign_recruits_stale_state``: clear the natural Recruits capture state at the runtime-episode reset.
4. ``campaign_barter_stale_handles``: the strict barter hash skips stale item handles and mixes the live node count.
5. ``campaign_barter_watchdog``: a stuck merchant transaction arms the shared dialogue's bounded 20 s recovery.
6. ``campaign_encounter_xp``: ordinary random encounters (context 4) pay the original single-player kill XP to the shared party.
7. ``campaign_encounter_check_gate``: the world-map travel check no longer runs every frame on a timer backlog (stock cadence kept).
8. ``campaign_recruits_quiet_target``: the Recruits stillness gate only requires the soldier being changed to be idle.
9. ``campaign_map_sync`` (hotfix 3): the Guest map no longer drops the Host's updates after an encounter return, and its date follows the Host.
10. ``campaign_coop_setup`` (hotfix 3): no Create/Edit Character buttons in co-op, Host Options policy clamp, Bandwidth High/Violence Maximum defaults, PvP config restored.
11. ``campaign_curtain_confirm`` (hotfix 3): Escape opens a Resume / Leave card instead of cancelling a co-op transition.
12. ``campaign_map_prompt`` (hotfix 3): the Host reports its encounter prompt / map menu in the map packet and the Guest banner shows it.
13. ``campaign_curtain_destination`` (hotfix 3): the loading curtain shows the background of its destination (Bunker, Freeport, Rock Falls, encounter).
14. ``campaign_bunker_retire_fresh`` (Alpha 3.2): a Bunker entry completes when the replacement Client reuses the old Client's address (Guest curtain latch).
15. ``campaign_curtain_refusal_release`` (Alpha 3.2): the curtain's refusal latch releases when the world-map modal returns (Host menu/lobby flash after a refused destination).
16. ``campaign_map_marker_click`` (Alpha 3.2): a click on the party's own marker at an empty world-map point is ignored in co-op (no refusal dialog).
17. ``campaign_recruits_open_refuse`` (Alpha 3.2): the Guest refuses a Recruits Prepare it cannot match and an unapplied OPEN no longer swallows the shared Done.
18. ``campaign_coop_options_lock`` (Alpha 3.2): the co-op Host Options dialog hides competitive / campaign-rule controls (only Bandwidth and Violence stay adjustable) and Done keeps the server's values.
19. ``campaign_dead_lobby_leave`` (Alpha 3.2): in the dead post-defeat lobby a swallowed Ready/Start press leaves to the Main Menu instead of doing nothing.
20. ``campaign_revisit_exit_grid`` (Alpha 3.2): an authored encounter revisit starts with its exit grids enabled.
21. ``campaign_authored_click_line`` (Alpha 3.2): the Farmer and other authored-encounter traders answer a click with a floating line instead of staying silent.
22. ``campaign_celsius_barter`` (Alpha 3.2): the Bunker Medical Officer (Celsius, owner 5) can barter through the shared Bunker barter (five owner checks, one transform).
23. ``campaign_authored_xp`` (Alpha 3.2): authored encounters pay the single-player kill XP (re-points layer 6's router hook; layer 6 itself is unchanged).
24a. ``campaign_briefing_suppress`` (Alpha 3.2, briefing sequence step 1): the Host's parked Freeport / Rock Falls World no longer opens the Pip-Boy briefing before the curtain; a token records it (steps 24b/24c present the briefing on both clients).
25. ``campaign_guest_pair_m1`` (Alpha 3.2, New Campaign stage A): the fixed co-op M1 code accepts Stitch owned by the Guest and the handoff swaps him back to Player 1; the New Campaign selects the guest-pair map.
26. ``campaign_premade_select`` (Alpha 3.2): five NEW buttons in the co-op submenu choose the premade before the lobby exists; the lobby Mission chooser is neutralised in New Campaign mode.
27. ``campaign_m1_save`` (Alpha 3.2): the first-mission tactical Save, re-targeted from the retained trial writer onto the accepted tactical Save routes (the New Campaign Host or the Host of a loaded first mission).
28. ``campaign_m1_load`` (Alpha 3.2): the context-5 Co-op Load producer (alias lobby map, Host response and map, carrier, Guest EM01 magic, saved-World substitution).
29. ``campaign_m1_load_continuation`` (Alpha 3.2): a loaded first mission passes the New-episode gates of the lease, intermission, first-Bunker capture and map transition, and rehosts into the first Bunker as the successor of its admitted Load.
30. ``campaign_m1_saved_path`` (Alpha 3.2): the five first-mission path gates also accept the saved World the engine names after a Save or Load.
24b. ``campaign_briefing_present`` (Alpha 3.2, briefing sequence steps 2-3; two pages): the receive stub, the tick hold and drive and the Host-only START MISSION guard present the briefing on both clients after admission, every message bound to that admission.
31. ``campaign_load_receipt`` (Alpha 3.2): the game writes a request-bound receipt when it actually runs a co-op Load (a simulated multiplayer World, or the original map opened); the launcher commits that Load's history only on it.
32. ``campaign_original_map_restore`` (Alpha 3.2): the original Multiplayer button replaces a co-op map left in ``misc.lastMap`` by the remembered original map, else the stock default.
33. ``campaign_briefing_m1_context`` (Alpha 3.2): an armed Mission 1 briefing hold ends when the mission context is no longer Mission 1's, also while the Client role is unknown (re-points one instruction of layer 24b; that page is unchanged).
34. ``campaign_original_map_component`` (Alpha 3.2): layer 32's co-op folder test matches whole path components only, so a player's own folder that merely ends in a co-op folder name keeps its selection (re-points layer 32's test; that page is unchanged).
35. ``campaign_recruits_agreement`` (Alpha 3.2): the Recruits agreement no longer fails when the two games stopped in slightly different states: the generator word is equal at OPEN, a Guest that is some ticks behind a Prepare catches up and answers, and Done waits for a pending OPEN (re-points four instructions of accepted pages, among them layer 17's refusal; those pages are unchanged).
36. ``campaign_dead_lobby_live_exit`` (Alpha 3.2): layer 19's leave-the-dead-lobby rule is attached to the Start / Ready swallow exit that actually runs (the relocated copy at ``0x15befdd``; layer 19 patched the unreachable original).
37. ``campaign_recruits_peer_loss`` (Alpha 3.2): the Host leaves the exact game when its partner is gone while Recruits is open (confirmed departure or an agreement unanswered for 45 s), and no Recruits agreement word survives a New / Join / Load (re-points the Client poll call and the episode reset call).
38. ``campaign_dialogue_tick_agreement`` (Alpha 3.2): both games agree on one World tick for every shared Bunker dialogue before barter may act; pending dialogue state is bound to its dialogue and a prepared Guest's Done waits for the Commit (re-points the chat receive head, the dialogue pause decision, Done, the Guest Prepare branch, barter ``ready`` and the episode reset).
39. ``campaign_revisit_exit_timer`` (Alpha 3.2): an authored encounter revisit runs the engine's exit-grid check (the stock GameMain arms its timer only in campaign modes 2-4), so the players can leave.
40. ``campaign_encounter_script_exit`` (Alpha 3.2): in a co-op encounter a special's own ``All Alive at Exit Grid -> End Mission`` script (Player 1 only) is false, so only the paired party exit ends the map (re-points the condition router head at ``0x6949b0``).
41. ``campaign_encounter_script_outcome`` (Alpha 3.3): the committed paired encounter exit runs the special's own exit triggers once, so their authored campaign variables are recorded (re-points the exit-grid leave call, layer 40's condition head and the ``End Mission`` action).
42. ``campaign_dialogue_wire_admission`` (Alpha 3.3): a shared-dialogue agreement packet carries its dialogue admission count and a packet of another admission is refused (re-points one send and one receive instruction of layer 38's page).
43. ``campaign_reputation_writers`` (Alpha 4): in co-op, ``Add Reputation`` and the kill penalty reach the campaign protagonist (they went to the null entity) and a kill by either squad qualifies.
44. ``campaign_reputation_rank`` (Alpha 4): the protagonist is the main character for the stock rank formula and the certain ``Mission Complete`` promotion step.
45. ``campaign_reputation_recruits`` (Alpha 4): the recruit master compares each recruit with the protagonist's rank, as the original does.
46. ``campaign_reputation_promotion`` (Alpha 4): ``Mission Complete`` promotes the soldiers of both squads on both games (stock walks only the local player's squad).
47. ``campaign_barter_authored_npcs`` (Alpha 4, owner decision D2): every original Bunker barter NPC trades through the shared barter (re-points layer 22's five owner checks).
48. ``campaign_post_story_departure`` (Alpha 4): after Mission 3 the Bunker departure is accepted for the landscape (destination 4) and the Guest follows it; story markers keep the refusal.
49. ``campaign_world_clock`` (Alpha 4): ending a co-op World session no longer copies an older World time over the campaign date (travel time was lost at every encounter after a Bunker departure).
50. ``campaign_world_clock_departure`` (Alpha 4): the departure to the world map adds the time spent inside the co-op World to the campaign date.
51. ``campaign_natural_healing`` (Alpha 4): campaign co-op uses the original single-player natural healing (hourly periods, travel healing).
52. ``campaign_bunker_identity`` (Alpha 4): the co-op pages' Bunker name tests admit Bunker Beta as well as Alpha.
53. ``campaign_bunker_first_entry`` (Alpha 4): after an encounter, a later Bunker never visited yet (its original map, campaign mode 2/3) is admitted by the click, the mode gate and the classifier.
54. ``campaign_bunker_recruit_pool`` (Alpha 4): a saved Bunker that holds the recruit pool (Player 0's Actors) starts in co-op.
55. ``campaign_recruits_world_reset`` (Alpha 4): a new Bunker World forgets the last finished Recruits window (Host hang on the next one).
56. ``campaign_barter_quartermaster`` (Alpha 4): a Quartermaster without ``Can Barter`` (Beta's Caligari) opens the shared barter.
57. ``campaign_direct_bunker`` (Alpha 4): a Bunker is entered straight from a Bunker departure or a cold-loaded world map.
58. ``campaign_curtain_locations`` (Alpha 4): the loading curtain of a Bunker or mission entered from the map shows that location's artwork.
59. ``campaign_bunker_gamma`` (Alpha 4): the Bunker identity and first-entry pages admit Bunker Gamma.
60-68. ``campaign_story_*`` (Alpha 4 story runtime): vehicle tolerance, Guest-team word, team rules, story lobby,
    mission identity, story departure, party-vehicle owner, vehicle World start and the second exit check.
69. ``campaign_return_encounter_guard``: on a mission-return world map an encounter selection is refused with a message
    instead of stranding both players (interim; the fault dates from the first co-op encounters).
70. ``campaign_return_special_deferral``: a named special is left pending there, before it is recorded or consumed.
71. ``campaign_story_pages_reset``: a new session starts with idle Mission 1-3 dialogue pages (second New Campaign).
72. ``campaign_guest_transition_reset``: the Guest's automatic Join clears the interaction state the Host's Load clears.
73. ``campaign_curtain_guest_destination``: the Guest's provisional curtain picture follows the party's location.
74. ``campaign_curtain_backbuffer``: curtain and banner are painted in the back buffer (windowed Windows).
75. ``campaign_barter_unstage_sync``: items can be taken back out of an offer box in shared barter (opcode 2).
76. ``campaign_host_transition_reset``: the Host's automatic entry clears the same interaction state.
77. ``campaign_map_manual_save``: the Host's world-map Save writes a loadable campaign save.
78. ``campaign_new_campaign_screen``: co-op NEW CAMPAIGN opens the original character selection screen.
79. ``campaign_mission_return_encounters``: encounters on a mission-return world map are playable (replaces the two
    interim refusals) and that map can be saved.
80. ``campaign_story_width``: the controller-table width follows the admitted story (39, 49 or 55).
81. ``campaign_story_vehicle_units``: Recruits counts a player's soldiers, not its unit nodes, when it owns a Vehicle.
82. ``campaign_story_vehicle_order``: a soldier joining a list with a Vehicle is placed before it.
83. ``campaign_story_vehicle_passengers``: Recruits closes while a soldier is inside a party vehicle.
84. ``campaign_minimap_player_guard``: the minimap drops a freed Player while an automatic entry retires a World.
85-88. Sol review corrections: ``campaign_barter_offer_membership``, ``campaign_story_vehicle_seats``,
``campaign_new_campaign_scope``, ``campaign_map_save_names``.
``campaign_rehire_order``: a re-hired soldier joins the end of the squad.
``campaign_map_tick_latch``: the Guest world map follows the Host across different mission-end ticks.
``campaign_combat_record_bounds``: a combat record from a larger World cannot crash a smaller one.
89-91. ``campaign_story_set_*``: departure, identity and lobby for Macomb and Peoria (the accepted pages keep their bytes).
92-94. ``campaign_story_quincy_*``: the same three for Macomb, Peoria and Quincy.
95-97. ``campaign_story_mardin_*``: the same three with Mardin.
``campaign_story_stlouis_*``: the same three with St. Louis.
``campaign_story_jefferson_*``: the same three with Jefferson.
``campaign_popup_pause``: a mission message popup pauses the co-op World while the Host has it open.

``campaign_story_force_speech``: the later stories' authored forced speech plays (integrated review finding 2).

``campaign_field_barter_guard``: outside a Bunker a co-op click opens no one-sided barter.

``campaign_guest_ending_popups``: a window after the Guest's debrief no longer strands the Guest.
``campaign_paired_ending``: the Guest's mission ending follows the Host's committed ending (the Guest-first race).

``campaign_bunker_direct_barter``: a direct Bunker click on a merchant trades through the shared barter, and the live Bunker gate opens
nothing without a shared session (comprehensive review of ``bi3``, B1).
``campaign_encounter_merchants``: the T01-T04 encounter merchants hold the original shared conversation and trade (B2).
``campaign_barter_queued_click``: a merchant click that was queued while the shared barter opened does not open it again (review N1).
``campaign_field_barter_phase_bound``: a field barter is refused once the shared session phase banks are used up (it broke the session).
``campaign_m1_load_party_probe``: a small non-soldier entity no longer refuses the Mission 1 saved-party search, which seated the Host's client twice
on a Join (review N3: the Guest's crash and its unqualified World).
``campaign_phase_bank_recycle``: the 25 shared-session phase banks are recycled with a lap count in the native player record, so a World
has no dialogue / barter session capacity (replaces the limit behind ``campaign_field_barter_phase_bound``, whose check can no longer fire).
``campaign_conversation_queued_click``: an NPC click queued while a shared conversation opened does not open it again (N1's marker).
``campaign_barter_teardown_guard``: the barter window destroyed together with its Game (partner lost during a shared barter) skips the
stock trader lookups in the replaced World, an intermittent page fault of the surviving game.
``campaign_story_speech_native_close``: Escape / Return / screen toggles during a blocking mission speech (router contexts 0, 2, 3) go
through the shared speech Done, and Tab / H / Alt+X and the input module's screen openers are refused while a shared speech, Bunker dialogue, barter or briefing holds,
instead of destroying one window while the games stay held.
``campaign_character_modal_stale``: the modal Character screen (its constructor runs the game loop inside ``setMode(3)``) no longer writes its
stale completion over a shared window that opened under it; the completion is dropped.
``campaign_arrival_retirement`` (Alpha 04 hotfix 1): every completed arrival, not only a Bunker, clears the
parked-entry deadline and the spent departure record, so a mission reached from a Bunker ends on both games.
``campaign_coop_script_timer`` (Alpha 04 Track A): the mission script countdown is drawn in co-op as in single player.

``campaign_special_exhausted`` (Alpha 04 Track A): the world-map roll no longer crashes once every special encounter has been used.
``campaign_ftse_fixes`` (Alpha 04 Track A Milestone 3): selected original combat and perk defects corrected in place (FTSE, MIT; see the module).
``campaign_reserve_xp`` (Alpha 04 Track A Milestone 3): passive Reserve Recruit XP in co-op (original mechanism, Host option).
``campaign_reserve_xp_lobby`` (Alpha 04 Track A Milestone 3): the Host's Reserve Recruit XP selector in the New Campaign lobby.

``campaign_map_own_view`` (Alpha 04 Track A Milestone 4): the Guest's world map keeps its own view; only the party follows the Host.
``campaign_banner_repaint`` (Alpha 04 Track A Milestone 4): removing the Guest status banner or the curtain repaints the screen.
``campaign_edge_gate`` (Alpha 04 Track A Milestone 4): no edge scrolling while the mouse pointer is outside the game window.
``campaign_wine_redraw`` (Alpha 04 Track A Milestone 4): under Wine only, a tactical view whose camera moved is repainted whole.

``campaign_story_springfield_*`` (Alpha 04 Track A): the optional Springfield mission joins the later stories - travel,
identity, lobby and its two forced speeches.

``campaign_recruiter_speech`` (Alpha 04 hotfix 2): a co-op Bunker recruit master without a click speech (Gamma) gets the shipped
``Recruits_A00_W`` greeting, so Recruits opens through the shared dialogue instead of the direct read-only view.

``campaign_coop_faction_penalty`` (Alpha 04 hotfix 2): in co-op maps with separate teams, the engine's human/AI attack penalty is also
applied to the partner's team, so a provoked neutral turns on both players, as on the whole squad in single player.
``campaign_conversation_pause_release`` (Alpha 04 Hotfix 4): a shared conversation closes when its screen's pause level is already released.
``campaign_recruits_dismiss_precheck`` (Alpha 04 Hotfix 4): a Guest soldier seated in a vehicle is refused before their owner would be changed.
``campaign_world_map_quit_disarm`` (Alpha 04 Hotfix 4): "Exit to Main" on the world map clears the pending departure, so the next co-op load is not covered by the curtain.
``campaign_join_discovery_interval`` (Alpha 04 Hotfix 4): a joining game asks for the Host's room every second instead of every five.
``campaign_curtain_story_art`` (Alpha 04 Hotfix 4): the loading curtain shows the art of the place actually being entered (later missions, and Beta/Gamma after a mission).
``campaign_guest_rejoin_reset`` (Alpha 04 Hotfix 4): a Guest who dismisses a failed transition can join again from that screen without its next departure dropping it to the menu.

``campaign_no_contact_notice`` (Alpha 04 Hotfix 4): after six seconds without a map update the Guest is told to wait, and the Host card says so after thirty seconds; a departure lost to a network drop completes by itself in about 90 seconds.

``campaign_crt_heap_serialized`` (Alpha 04 Hotfix 4): the C runtime heap is created serialized, so Windows gives it the Low Fragmentation Heap and map teardown no longer slows down in long sessions.

``campaign_vehicle_follows_party`` (Alpha 04 Hotfix 4): leaving a random encounter without the vehicle takes it along, instead of saving the map in a form co-op cannot carry (which left the Host unable to travel).

``campaign_seamless_load`` (Alpha 5): the co-op Host's in-game LOAD GAME continues both players in the chosen save (the Guest follows automatically through the departure re-host and rejoin); the Host's world-map EXIT TO MAIN tells the Guest the session ended.

``campaign_dplay_single_provider`` (Alpha 5): an automatic transition no longer creates and destroys an unused default DirectPlay provider (about 5 s per player per transition).
``campaign_story_m1015_departure``, ``_identity``, ``_lobby``, ``_speech``, ``_disabled``, ``_return``, ``campaign_bunker_delta``, ``campaign_story_m1015_briefing`` and ``_escort`` (Alpha 5 Checkpoint 2): campaign M10-M15 (Kansas City, Osceola, Junction City, Great Bend, Coldwater, Newton) and Bunker Delta in co-op, from the Track B preparation (accepted source 800ba18c); the first four and ``_return`` re-derived on Springfield's pages.
``campaign_curtain_m1015_art`` and ``campaign_curtain_m1015_guest`` (Alpha 5 Checkpoint 2): the loading curtain shows the owner's art for those six missions and Bunker Delta on both games, and the general background (never Rock Falls') for a story destination without art.
``campaign_mission_return_autosave`` (Alpha 5 Checkpoint 2): after a mission ending, once the launcher has published the departure record, the Host's world map makes the automatic recovery save through the existing map autosave (a second scope); a manual world-map Save before that record exists takes the stock refusal.
``campaign_refusal_notice`` (Alpha 5 Checkpoint 3): a refused shared-interaction click shows a short banner on the clicking game ("Host is busy", "Guest is busy", "Wait for the other player.", "The Host controls this.", "A soldier in a vehicle cannot be dismissed") instead of doing nothing; no refusal decision changes.
``campaign_guest_encounter_bolt`` (Alpha 5 Checkpoint 3): the Guest's world map shows the Host's encounter lightning bolt (payload word value 3 of layer 12), display only; the Host keeps every encounter decision.
``campaign_coop_end_screen`` (Alpha 5 Checkpoint 3): a co-op campaign defeat shows the single-player end screen (background and end music, no "YOUR TEAM HAS FAILED!" caption or score lists); the window, its CLOSE and the lobby after it are stock.
``campaign_special_admit`` (Alpha 5 Checkpoint 3): the native authored-encounter recognizer admits the verified optional specials Z19, Z23 and Z24 (patch only, no page); Z13, Z18 and Z22 stay refused.
``campaign_banner_play_mode`` (Alpha 5 Checkpoint 3 PO-01): the Guest's "Saving or Host menu - waiting" banner also shows in a mission entered through its briefing (interface mode 0, which every closed native window leaves), not only in mode 14; the briefing itself and every other native window (modes other than 0 and 14) stay excluded; display only.
``campaign_recruits_assignment_layout`` (Alpha 5 Checkpoint 3 PO-27, patch only): the co-op Owner / Host / Guest assignment controls of the Recruits screen are drawn whole (the Host and Guest bars use the medium button style that fits their rectangle, the caption bar keeps the big style with its full 240 x 40 rectangle); the assignment logic is unchanged.
``campaign_guest_map_arrows`` (Alpha 5 Checkpoint 3 PO-05): the Guest's arrow keys scroll its own world map; every other key stays swallowed by the first-M1 map gate (one re-pointed jump).
``campaign_refusal_reasons`` (Alpha 5 Checkpoint 3 PO-06): a refused special encounter names its reason on the Host and the Guest's banner repeats it; every other refusal (Bunker Epsilon and completed story locations included) keeps the generic text.
``campaign_display_fit`` (Alpha 5 Checkpoint 3 PO-21): the loading curtain is centred on black and the Guest status banner is centred on the live screen width at 1024x768 (read from the display object's client size); at 800x600 every pixel is unchanged; display only.
``campaign_special_z22`` (Alpha 5 Checkpoint 3 PO-22): the authored special Z22 (the cow-tipping brahmin field) starts in co-op: one page in front of the roster validator's Coldwater exemption skips, only while Z22 itself is being started (unified context 4 and the Z22 selector; the selector alone outlives Z22 into a later story start), Z22's kind-0 controller 2 (the 14 tippable brahmin), which the validator refused (World start false, mission_start thrown, MainMenu built under a running game), and the recognizer's pair for Z22 is admitted like Z19, Z23 and Z24; Z13 and Z18 stay refused.
``campaign_peer_left_screen`` (Alpha 5 Checkpoint 3 PO-08): when the Guest leaves a mission the Host's message line and end screen no longer announce "Your team was Victorious!" and the score lists (the end screen says "Has left the game." with CLOSE only); every unit explosion, the "Has left the game." line, the lobby and the teardown are stock.
``campaign_departure_notice`` (Alpha 5 Checkpoint 3 PO-03 / PO-07): a co-op Host's world-map departure is announced (DEPART) and its close deferred until the Guest's ACK or 10 s, and while the map's menu or a dialog is on top; with the map on top the Host sends COMMIT and closes on the Guest's COMMIT ACK (or 2 s) after every recheck.  A committed Guest still on that map, session and generation 13 s after the COMMIT calls the stock connection-lost handler itself, so a lost "player left" no longer costs DirectPlay's 75-82 s timeout; without a COMMIT the stock path is unchanged.

``campaign_alpha5_session_guards`` (Alpha 5 Neon final review, stream A): in a co-op session the world map's Alt+S (QuickSave) and Alt+L (QuickLoad) keys do nothing and say so (they wrote an unreceipted save and dropped the Host into single player, stranding the Guest); the full session reset clears the Guest's follow state, the departure notice's Guest words, the seamless banner and the Game Over and peer-left records.

``campaign_skill_check_crit`` (Alpha 5 Skill-Check Hotfix 1): the stock skill check (First Aid, Doctor, Repair, Lockpick, Science, traps, Pilot) starts its result flags from zero instead of an uninitialized stack byte, so both co-op games get the same success and critical outcome (Springfield desynchronization, 2026-12-15); three 4-byte in-place changes, no page.

M16-M20 preparation (branch prep/missions-16-20; isolated, not an accepted release; appended after ``campaign_skill_check_crit`` so no accepted page address moves).  Bunker Epsilon (``bunker05``) is no longer refused (the sentence above about Epsilon describes the Alpha 5 layer):
``campaign_story_m1620_departure`` (two pages: the story departure and the mission-return rule, rebuilt for nineteen stories because the layer between them re-pointed the earlier departure sites), ``campaign_story_m1620_identity`` and ``campaign_story_m1620_lobby`` (chained pages for the six new stories in front of the M10-M15 pages: nineteen stories overflow one 4 KiB page), ``campaign_story_m1620_speech`` (the authored forced speech of missions 21-26), ``campaign_story_m1620_width`` (controller-table widths 41/76/41 for missions 22-24 and the ten emitted range validators' upper bound 64 -> 96 records), ``campaign_bunker_epsilon`` (identity tables and first-entry admission of digit 5 on Delta's pattern), ``campaign_curtain_m1620_guest`` (the Guest's provisional curtain for the new places; no artwork exists, they show the general background).

Final campaign content preparation (branch prep/final-campaign-content; isolated, not an accepted release; appended after the M16-M20 layers so no earlier page address moves): ``campaign_special_party_count`` (in an authored special encounter ``Quantity - Player`` for Player 1 also counts the Guest's controller 38, so the original single-player squad checks see the whole co-op party) and ``campaign_special_force_speech`` (the specials' forced floating lines play in co-op: Z04-Z06; the forced conversation nodes stay skipped, owner decision) and ``campaign_special_selected_count`` (in an authored special a ``Selected`` unit count, which the stock game answers 0 in multiplayer, is the stock ``Alive`` count of the zone (every unit of the player's list inside it, without a hit-point check): Z08's second Deathclaw group, Neon High review finding 2).
"""
from tools import campaign_barter_authored_npcs as barter_npcs
from tools import campaign_barter_native_close as native_close
from tools import campaign_barter_quartermaster as quartermaster
from tools import campaign_barter_stale_handles as stale_handles
from tools import campaign_barter_unstage_guard as unstage
from tools import campaign_barter_watchdog as watchdog
from tools import campaign_celsius_barter as celsius_barter
from tools import campaign_authored_click_line as click_line
from tools import campaign_authored_xp as authored_xp
from tools import campaign_briefing_present as briefing_present
from tools import campaign_guest_pair_m1 as guest_pair_m1
from tools import campaign_premade_select as premade_select
from tools import campaign_briefing_suppress as briefing_suppress
from tools import campaign_load_receipt as load_receipt
from tools import campaign_original_map_restore as original_map
from tools import campaign_briefing_m1_context as briefing_m1_context
from tools import campaign_original_map_component as original_map_component
from tools import campaign_recruits_agreement as recruits_agreement
from tools import campaign_dialogue_tick_agreement as tick_agreement
from tools import campaign_dialogue_wire_admission as wire_admission
from tools import campaign_recruits_peer_loss as peer_loss
from tools import campaign_reputation_promotion as reputation_promotion
from tools import campaign_reputation_rank as reputation_rank
from tools import campaign_reputation_recruits as reputation_recruits
from tools import campaign_reputation_writers as reputation_writers
from tools import campaign_dead_lobby_live_exit as dead_lobby_live
from tools import campaign_bunker_retire_fresh as retire_fresh
from tools import campaign_encounter_check_gate as check_gate
from tools import campaign_encounter_xp as encounter_xp
from tools import campaign_coop_options_lock as options_lock
from tools import campaign_coop_setup as coop_setup
from tools import campaign_curtain_confirm as curtain_confirm
from tools import campaign_curtain_destination as curtain_destination
from tools import campaign_curtain_locations as curtain_locations
from tools import campaign_direct_bunker as direct_bunker
from tools import campaign_dead_lobby_leave as dead_lobby
from tools import campaign_curtain_refusal_release as refusal_release
from tools import campaign_post_story_departure as post_story
from tools import campaign_world_clock as world_clock
from tools import campaign_world_clock_departure as clock_departure
from tools import campaign_natural_healing as natural_healing
from tools import campaign_bunker_identity as bunker_identity
from tools import campaign_bunker_first_entry as bunker_first_entry
from tools import campaign_bunker_gamma as bunker_gamma
from tools import campaign_bunker_recruit_pool as bunker_recruit_pool
from tools import campaign_recruits_world_reset as recruits_world_reset
from tools import campaign_map_marker_click as marker_click
from tools import campaign_map_prompt as map_prompt
from tools import campaign_map_sync as map_sync
from tools import campaign_story_departure as story_departure
from tools import campaign_story_vehicle_owner as story_vehicle_owner
from tools import campaign_story_vehicle_start as story_vehicle_start
from tools import campaign_story_vehicle_followups as story_vehicle_followups
from tools import campaign_return_encounter_guard as return_encounter_guard
from tools import campaign_return_special_deferral as return_special_deferral
from tools import campaign_story_pages_reset as story_pages_reset
from tools import campaign_guest_transition_reset as guest_transition_reset
from tools import campaign_curtain_guest_destination as curtain_guest_destination
from tools import campaign_curtain_backbuffer as curtain_backbuffer
from tools import campaign_barter_unstage_sync as barter_unstage_sync
from tools import campaign_host_transition_reset as host_transition_reset
from tools import campaign_map_manual_save as map_manual_save
from tools import campaign_new_campaign_screen as new_campaign_screen
from tools import campaign_mission_return_encounters as mission_return_encounters
from tools import campaign_story_width as story_width
from tools import campaign_story_vehicle_units as story_vehicle_units
from tools import campaign_story_vehicle_order as story_vehicle_order
from tools import campaign_story_vehicle_passengers as story_vehicle_passengers
from tools import campaign_minimap_player_guard as minimap_player_guard
from tools import campaign_barter_offer_membership as barter_offer_membership
from tools import campaign_story_vehicle_seats as story_vehicle_seats
from tools import campaign_new_campaign_scope as new_campaign_scope
from tools import campaign_map_save_names as map_save_names
from tools import campaign_combat_record_bounds as combat_record_bounds
from tools import campaign_map_tick_latch as map_tick_latch
from tools import campaign_rehire_order as rehire_order
from tools import campaign_story_set_departure as story_set_departure
from tools import campaign_story_set_identity as story_set_identity
from tools import campaign_story_set_lobby as story_set_lobby
from tools import campaign_story_quincy_departure as story_quincy_departure
from tools import campaign_story_quincy_identity as story_quincy_identity
from tools import campaign_story_quincy_lobby as story_quincy_lobby
from tools import campaign_story_mardin_departure as story_mardin_departure
from tools import campaign_story_mardin_identity as story_mardin_identity
from tools import campaign_story_mardin_lobby as story_mardin_lobby
from tools import campaign_story_stlouis_departure as story_stlouis_departure
from tools import campaign_story_stlouis_identity as story_stlouis_identity
from tools import campaign_story_stlouis_lobby as story_stlouis_lobby
from tools import campaign_story_jefferson_departure as story_jefferson_departure
from tools import campaign_story_jefferson_identity as story_jefferson_identity
from tools import campaign_story_jefferson_lobby as story_jefferson_lobby
from tools import campaign_popup_pause as popup_pause
from tools import campaign_story_force_speech as story_force_speech
from tools import campaign_field_barter_guard as field_barter_guard
from tools import campaign_guest_ending_popups as guest_ending_popups
from tools import campaign_paired_ending as paired_ending
from tools import campaign_field_barter as field_barter
from tools import campaign_guest_popup_hold as guest_popup_hold
from tools import campaign_transition_reset_chain as transition_reset_chain
from tools import campaign_guest_window_pause as guest_window_pause
from tools import campaign_blocking_message_ack as blocking_message_ack
from tools import campaign_field_barter_abort as field_barter_abort
from tools import campaign_bunker_direct_barter as bunker_direct_barter
from tools import campaign_encounter_merchants as encounter_merchants
from tools import campaign_barter_queued_click as barter_queued_click
from tools import campaign_field_barter_phase_bound as field_barter_phase_bound
from tools import campaign_m1_load_party_probe as m1_load_party_probe
from tools import campaign_phase_bank_recycle as phase_bank_recycle
from tools import campaign_conversation_queued_click as conversation_queued_click
from tools import campaign_barter_teardown_guard as barter_teardown_guard
from tools import campaign_story_speech_native_close as story_speech_close
from tools import campaign_character_modal_stale as character_modal_stale
from tools import campaign_arrival_retirement as arrival_retirement
from tools import campaign_recruiter_speech as recruiter_speech
from tools import campaign_coop_faction_penalty as faction_penalty
from tools import campaign_recruits_vehicle_owner as recruits_vehicle_owner
from tools import campaign_recruits_refusal_safety as recruits_refusal_safety
from tools import campaign_recruits_park_sites as park_sites
from tools import campaign_coop_kill_tally as kill_tally
from tools import campaign_coop_script_timer as script_timer
from tools import campaign_story_springfield_departure as story_springfield_departure
from tools import campaign_story_springfield_identity as story_springfield_identity
from tools import campaign_story_springfield_lobby as story_springfield_lobby
from tools import campaign_story_springfield_speech as story_springfield_speech
from tools import campaign_special_exhausted as special_exhausted
from tools import campaign_ftse_fixes as ftse_fixes
from tools import campaign_reserve_xp as reserve_xp
from tools import campaign_reserve_xp_lobby as reserve_xp_lobby
from tools import campaign_map_own_view as map_own_view
from tools import campaign_banner_repaint as banner_repaint
from tools import campaign_edge_gate as edge_gate
from tools import campaign_wine_redraw as wine_redraw
from tools import campaign_transfer_scratch as transfer_scratch
from tools import campaign_transfer_bound as transfer_bound
from tools import campaign_story_identity as story_identity
from tools import campaign_story_lobby as story_lobby
from tools import campaign_story_team as story_team
from tools import campaign_story_team_rules as story_team_rules
from tools import campaign_story_vehicles as story_vehicles
from tools import campaign_m1_load as m1_load
from tools import campaign_m1_load_continuation as m1_continuation
from tools import campaign_m1_save as m1_save
from tools import campaign_m1_saved_path as m1_saved_path
from tools import campaign_recruits_open_refuse as open_refuse
from tools import campaign_revisit_exit_grid as revisit_grid
from tools import campaign_revisit_exit_timer as revisit_timer
from tools import campaign_encounter_script_exit as script_exit
from tools import campaign_encounter_script_outcome as script_outcome
from tools import campaign_recruits_quiet_target as quiet_target
from tools import campaign_recruits_stale_state as stale
from tools import campaign_conversation_pause_release as pause_release
from tools import campaign_recruits_dismiss_precheck as dismiss_precheck
from tools import campaign_world_map_quit_disarm as world_map_quit
from tools import campaign_join_discovery_interval as join_interval
from tools import campaign_curtain_story_art as story_art
from tools import campaign_guest_rejoin_reset as rejoin_reset
from tools import campaign_no_contact_notice as no_contact
from tools import campaign_crt_heap_serialized as crt_heap
from tools import campaign_vehicle_follows_party as vehicle_follows
from tools import campaign_seamless_load as seamless_load
from tools import campaign_dplay_single_provider as single_provider
from tools import campaign_story_m1015_departure as m1015_departure
from tools import campaign_story_m1015_identity as m1015_identity
from tools import campaign_story_m1015_lobby as m1015_lobby
from tools import campaign_story_m1015_speech as m1015_speech
from tools import campaign_story_m1015_disabled as m1015_disabled
from tools import campaign_story_m1015_return as m1015_return
from tools import campaign_bunker_delta as bunker_delta
from tools import campaign_story_m1015_briefing as m1015_briefing
from tools import campaign_story_m1015_escort as m1015_escort
from tools import campaign_curtain_m1015_art as curtain_m1015_art
from tools import campaign_curtain_m1015_guest as curtain_m1015_guest
from tools import campaign_mission_return_autosave as return_autosave
from tools import campaign_refusal_notice as refusal_notice
from tools import campaign_guest_encounter_bolt as guest_bolt
from tools import campaign_coop_end_screen as end_screen
from tools import campaign_special_admit as special_admit
from tools import campaign_banner_play_mode as banner_play_mode
from tools import campaign_recruits_assignment_layout as recruits_assignment_layout
from tools import campaign_display_fit as display_fit
from tools import campaign_special_z22 as special_z22
from tools import campaign_peer_left_screen as peer_left_screen
from tools import campaign_departure_notice as departure_notice
from tools import campaign_alpha5_session_guards as session_guards
from tools import campaign_skill_check_crit as skill_check_crit
from tools import campaign_story_m1620_departure as m1620_departure
from tools import campaign_story_m1620_identity as m1620_identity
from tools import campaign_story_m1620_lobby as m1620_lobby
from tools import campaign_story_m1620_speech as m1620_speech
from tools import campaign_story_m1620_width as m1620_width
from tools import campaign_bunker_epsilon as bunker_epsilon
from tools import campaign_curtain_m1620_guest as curtain_m1620_guest
from tools import campaign_victory_screen as victory_screen
from tools import campaign_film_width as film_width
from tools import campaign_direct_departure as direct_departure
from tools import campaign_silent_ending as silent_ending
from tools import campaign_film_banks as film_banks
from tools import campaign_finale_gate as finale_gate
from tools import campaign_special_party_count as special_party_count
from tools import campaign_special_force_speech as special_force_speech
from tools import campaign_special_selected_count as special_selected_count
from tools import campaign_release_v1 as release_v1

from tools import campaign_guest_map_arrows as guest_map_arrows
from tools import campaign_refusal_reasons as refusal_reasons
LAYERS = (unstage, native_close, stale, stale_handles, watchdog, encounter_xp, check_gate, quiet_target, map_sync, coop_setup, curtain_confirm, map_prompt, curtain_destination, retire_fresh, refusal_release, marker_click, open_refuse, options_lock, dead_lobby, revisit_grid, click_line, celsius_barter, authored_xp, briefing_suppress, briefing_present, guest_pair_m1, premade_select, m1_save, m1_load, m1_continuation, m1_saved_path, load_receipt, original_map, briefing_m1_context, original_map_component, recruits_agreement, dead_lobby_live, peer_loss, tick_agreement, revisit_timer, script_exit, script_outcome, wire_admission, reputation_writers, reputation_rank, reputation_recruits, reputation_promotion, barter_npcs, post_story, world_clock, clock_departure, natural_healing, bunker_identity, bunker_first_entry, bunker_recruit_pool,
          recruits_world_reset, quartermaster, direct_bunker, curtain_locations, bunker_gamma,
          story_vehicles, story_team, story_team_rules, story_lobby, story_identity, story_departure, story_vehicle_owner, story_vehicle_start, story_vehicle_followups, return_encounter_guard, return_special_deferral,
          story_pages_reset, guest_transition_reset, curtain_guest_destination, curtain_backbuffer, barter_unstage_sync, host_transition_reset, map_manual_save, new_campaign_screen, mission_return_encounters, story_width, story_vehicle_units, story_vehicle_order, story_vehicle_passengers, minimap_player_guard, barter_offer_membership, story_vehicle_seats, new_campaign_scope, map_save_names, combat_record_bounds, map_tick_latch, rehire_order, story_set_departure, story_set_identity, story_set_lobby, story_quincy_departure, story_quincy_identity, story_quincy_lobby, story_mardin_departure, story_mardin_identity, story_mardin_lobby, story_stlouis_departure, story_stlouis_identity, story_stlouis_lobby, story_jefferson_departure, story_jefferson_identity, story_jefferson_lobby, popup_pause, story_force_speech, field_barter_guard, guest_ending_popups, paired_ending, field_barter, guest_popup_hold, transition_reset_chain, guest_window_pause, blocking_message_ack, field_barter_abort, bunker_direct_barter, encounter_merchants, barter_queued_click, field_barter_phase_bound, m1_load_party_probe, phase_bank_recycle, conversation_queued_click, barter_teardown_guard, story_speech_close, character_modal_stale, arrival_retirement, recruiter_speech, faction_penalty, recruits_vehicle_owner, recruits_refusal_safety, park_sites, kill_tally, script_timer, story_springfield_departure, story_springfield_identity, story_springfield_lobby, story_springfield_speech, transfer_scratch, transfer_bound, special_exhausted, ftse_fixes, reserve_xp, reserve_xp_lobby, map_own_view, banner_repaint, edge_gate, wine_redraw, pause_release, dismiss_precheck, world_map_quit, join_interval, story_art, rejoin_reset, no_contact, crt_heap, vehicle_follows, seamless_load, single_provider, m1015_departure, m1015_identity, m1015_lobby, m1015_speech, m1015_disabled, m1015_return, bunker_delta, m1015_briefing, m1015_escort, curtain_m1015_art, curtain_m1015_guest, return_autosave, refusal_notice, guest_bolt, end_screen, special_admit, banner_play_mode, recruits_assignment_layout, guest_map_arrows, refusal_reasons, display_fit, special_z22, peer_left_screen, departure_notice, session_guards, skill_check_crit,
          # M16-M20 preparation (missions 21-26 and Bunker Epsilon)
          m1620_departure, m1620_identity, m1620_lobby, m1620_speech, m1620_width, bunker_epsilon, curtain_m1620_guest,
          # M16-M20 stream C: the direct mission changes and the campaign victory
          victory_screen, film_width, direct_departure, silent_ending, film_banks, finale_gate,
          # final campaign content preparation (authored special encounters)
          special_party_count, special_force_speech, special_selected_count) + release_v1.LAYERS      # Release V1: the registry in campaign_release_v1


RELOCS_STRIPPED = 0x0001                         # IMAGE_FILE_RELOCS_STRIPPED in the COFF Characteristics (and a zeroed relocation directory)


def fixed_base(raw):
    """Refuse loader rebasing: several patched main-text sites (the existing re-pointed jump at 0x471ad0 and the travel-check
    jump at 0x6badb3) overlap PE base-relocation entries of the accepted image, so a rebased load would corrupt their operands.
    Marking the image non-relocatable makes the loader fail instead of rebasing (Sol's review of layer 7)."""
    import struct
    pe = struct.unpack_from('<I', raw, 60)[0]
    flags, = struct.unpack_from('<H', raw, pe + 22)
    if flags & RELOCS_STRIPPED:
        raise ValueError('Image already marked non-relocatable')
    out = bytearray(raw)
    struct.pack_into('<H', out, pe + 22, flags | RELOCS_STRIPPED)
    # Some loaders still apply the table with the flag set (Sol, e5160694): clear the base-relocation data directory too.
    directory = pe + 24 + 96 + 5 * 8
    if struct.unpack_from('<II', raw, directory) == (0, 0):
        raise ValueError('Original base-relocation directory required')
    struct.pack_into('<II', out, directory, 0, 0)
    return bytes(out)


def _append(raw):
    for layer in LAYERS:
        raw = layer._append(raw)
    return fixed_base(raw)


def hook_spans():
    """Loaded-image verification spans of the three patched sites (the pages themselves are covered as RX tail)."""
    return ((unstage.SITE, 6), (native_close.SITE, 5), (stale.SITE, 5), (0x1558546, 6), (0x15584d6, 2), (0x1558633, 10),
            (0x160db02, 10), (encounter_xp.SITE, 5), (check_gate.SITE, 6), (quiet_target.GATE_SITE, 7), (quiet_target.HIRE_SITE, 10)) + map_sync.HOOK_SPANS + coop_setup.HOOK_SPANS + curtain_confirm.HOOK_SPANS + map_prompt.HOOK_SPANS + curtain_destination.HOOK_SPANS + retire_fresh.HOOK_SPANS + refusal_release.HOOK_SPANS + marker_click.HOOK_SPANS + open_refuse.HOOK_SPANS + options_lock.HOOK_SPANS + dead_lobby.HOOK_SPANS + revisit_grid.HOOK_SPANS + click_line.HOOK_SPANS + celsius_barter.HOOK_SPANS + authored_xp.HOOK_SPANS + briefing_suppress.HOOK_SPANS + briefing_present.HOOK_SPANS + guest_pair_m1.HOOK_SPANS + premade_select.HOOK_SPANS + m1_save.HOOK_SPANS + m1_load.HOOK_SPANS + m1_continuation.HOOK_SPANS + m1_saved_path.HOOK_SPANS + load_receipt.HOOK_SPANS + original_map.HOOK_SPANS + briefing_m1_context.HOOK_SPANS + original_map_component.HOOK_SPANS + recruits_agreement.HOOK_SPANS + dead_lobby_live.HOOK_SPANS + peer_loss.HOOK_SPANS + tick_agreement.HOOK_SPANS + revisit_timer.HOOK_SPANS + script_exit.HOOK_SPANS + (script_outcome.HOOK_SPANS[0], script_outcome.HOOK_SPANS[2]) + wire_admission.HOOK_SPANS + reputation_writers.HOOK_SPANS + reputation_rank.HOOK_SPANS + reputation_recruits.HOOK_SPANS + reputation_promotion.HOOK_SPANS + post_story.HOOK_SPANS + world_clock.HOOK_SPANS + clock_departure.HOOK_SPANS + natural_healing.HOOK_SPANS + bunker_identity.HOOK_SPANS + bunker_first_entry.HOOK_SPANS + bunker_recruit_pool.HOOK_SPANS + recruits_world_reset.HOOK_SPANS + quartermaster.HOOK_SPANS + direct_bunker.HOOK_SPANS + curtain_locations.HOOK_SPANS + bunker_gamma.HOOK_SPANS + story_vehicles.HOOK_SPANS + story_team.HOOK_SPANS + story_team_rules.HOOK_SPANS + story_lobby.HOOK_SPANS + story_identity.HOOK_SPANS + story_departure.HOOK_SPANS + story_vehicle_owner.HOOK_SPANS + story_vehicle_start.HOOK_SPANS + story_vehicle_followups.HOOK_SPANS + return_encounter_guard.HOOK_SPANS + return_special_deferral.HOOK_SPANS + story_pages_reset.HOOK_SPANS + guest_transition_reset.HOOK_SPANS + curtain_guest_destination.HOOK_SPANS + curtain_backbuffer.HOOK_SPANS + barter_unstage_sync.HOOK_SPANS + host_transition_reset.HOOK_SPANS + map_manual_save.HOOK_SPANS + new_campaign_screen.HOOK_SPANS + mission_return_encounters.HOOK_SPANS + story_width.HOOK_SPANS + story_vehicle_units.HOOK_SPANS + story_vehicle_order.HOOK_SPANS + story_vehicle_passengers.HOOK_SPANS + minimap_player_guard.HOOK_SPANS + barter_offer_membership.HOOK_SPANS + story_vehicle_seats.HOOK_SPANS + new_campaign_scope.HOOK_SPANS + map_save_names.HOOK_SPANS + combat_record_bounds.HOOK_SPANS + map_tick_latch.HOOK_SPANS + rehire_order.HOOK_SPANS + story_set_departure.HOOK_SPANS + story_set_identity.HOOK_SPANS + story_set_lobby.HOOK_SPANS + story_quincy_departure.HOOK_SPANS + story_quincy_identity.HOOK_SPANS + story_quincy_lobby.HOOK_SPANS + story_mardin_departure.HOOK_SPANS + story_mardin_identity.HOOK_SPANS + story_mardin_lobby.HOOK_SPANS + story_stlouis_departure.HOOK_SPANS + story_stlouis_identity.HOOK_SPANS + story_stlouis_lobby.HOOK_SPANS + story_jefferson_departure.HOOK_SPANS + story_jefferson_identity.HOOK_SPANS + story_jefferson_lobby.HOOK_SPANS + popup_pause.HOOK_SPANS + story_force_speech.HOOK_SPANS + field_barter_guard.HOOK_SPANS + guest_ending_popups.HOOK_SPANS + paired_ending.HOOK_SPANS + field_barter.HOOK_SPANS + guest_popup_hold.HOOK_SPANS + transition_reset_chain.HOOK_SPANS + guest_window_pause.HOOK_SPANS + blocking_message_ack.HOOK_SPANS + field_barter_abort.HOOK_SPANS + bunker_direct_barter.HOOK_SPANS + encounter_merchants.HOOK_SPANS + barter_queued_click.HOOK_SPANS + field_barter_phase_bound.HOOK_SPANS + m1_load_party_probe.HOOK_SPANS + phase_bank_recycle.HOOK_SPANS + conversation_queued_click.HOOK_SPANS + barter_teardown_guard.HOOK_SPANS + story_speech_close.HOOK_SPANS + character_modal_stale.HOOK_SPANS + arrival_retirement.HOOK_SPANS + recruiter_speech.HOOK_SPANS + faction_penalty.HOOK_SPANS + recruits_vehicle_owner.HOOK_SPANS + recruits_refusal_safety.HOOK_SPANS + park_sites.HOOK_SPANS + kill_tally.HOOK_SPANS + script_timer.HOOK_SPANS + story_springfield_departure.HOOK_SPANS + story_springfield_identity.HOOK_SPANS + story_springfield_lobby.HOOK_SPANS + story_springfield_speech.HOOK_SPANS + transfer_scratch.HOOK_SPANS + transfer_bound.HOOK_SPANS + special_exhausted.HOOK_SPANS + ftse_fixes.HOOK_SPANS + reserve_xp.HOOK_SPANS + reserve_xp_lobby.HOOK_SPANS + map_own_view.HOOK_SPANS + banner_repaint.HOOK_SPANS + edge_gate.HOOK_SPANS + wine_redraw.HOOK_SPANS + pause_release.HOOK_SPANS + dismiss_precheck.HOOK_SPANS + world_map_quit.HOOK_SPANS + join_interval.HOOK_SPANS + story_art.HOOK_SPANS + rejoin_reset.HOOK_SPANS + no_contact.HOOK_SPANS + crt_heap.HOOK_SPANS + vehicle_follows.HOOK_SPANS + seamless_load.HOOK_SPANS + single_provider.HOOK_SPANS + m1015_departure.HOOK_SPANS + m1015_identity.HOOK_SPANS + m1015_lobby.HOOK_SPANS + m1015_speech.HOOK_SPANS + m1015_disabled.HOOK_SPANS + m1015_return.HOOK_SPANS + bunker_delta.HOOK_SPANS + m1015_briefing.HOOK_SPANS + m1015_escort.HOOK_SPANS + curtain_m1015_art.HOOK_SPANS + curtain_m1015_guest.HOOK_SPANS + return_autosave.HOOK_SPANS + refusal_notice.HOOK_SPANS + guest_bolt.HOOK_SPANS + end_screen.HOOK_SPANS + special_admit.HOOK_SPANS + banner_play_mode.HOOK_SPANS + recruits_assignment_layout.HOOK_SPANS + guest_map_arrows.HOOK_SPANS + refusal_reasons.HOOK_SPANS + display_fit.HOOK_SPANS + special_z22.HOOK_SPANS + peer_left_screen.HOOK_SPANS + departure_notice.HOOK_SPANS + session_guards.HOOK_SPANS + skill_check_crit.HOOK_SPANS + m1620_departure.HOOK_SPANS + m1620_identity.HOOK_SPANS + m1620_lobby.HOOK_SPANS + m1620_speech.HOOK_SPANS + m1620_width.HOOK_SPANS + bunker_epsilon.HOOK_SPANS + curtain_m1620_guest.HOOK_SPANS + victory_screen.HOOK_SPANS + film_width.HOOK_SPANS + direct_departure.HOOK_SPANS + silent_ending.HOOK_SPANS + film_banks.HOOK_SPANS + finale_gate.HOOK_SPANS + special_party_count.HOOK_SPANS + special_force_speech.HOOK_SPANS + special_selected_count.HOOK_SPANS + release_v1.hook_spans()
