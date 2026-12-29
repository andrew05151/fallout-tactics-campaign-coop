"""Co-op Load of an admitted story mission after Mission 3: the shared context-3 descriptor chosen by the campaign's
active cache (test branch: Macomb).  Pure bytes; the only state is the original maps the launcher installs.

Mirrors Mission 3 (``campaign_rockfalls_roster``) with the preparation branch's adapters: the World keeps its own cache
name ``missionNN.sav``; its base path is the original ``.mis`` (the stock game's, as for Missions 2-3) or the co-op lobby
alias; ownerless map units are accepted; the lobby alias is as long as Rock Falls' name.
"""
from functools import lru_cache

from tools import campaign_story_table as stories

# Facts of the stock start World (``mission_story_roster.native_census``; checked by the tests against the fixtures).
FACTS = {
    'mission04': dict(
        zones=27,
        controllers=('Scenery', 'BOS', 'Raid_attack_1', 'Bowling_guys', 'Dogs on corpse', 'SECT_G roof attack',
                     'SECT_I Bunker boys', 'SECT_J Snipers', 'SECT_J Suckers', 'SECT_M Snipers', 'SECT_M SMG ground',
                     'SECT_K & Q Junkies', 'SECT_N Grenade', 'SECT_N SMG roof', 'SECT_N Dog pack', 'SECT_P snipers',
                     'SECT_T Junkies', 'SECT_U attackers', 'SECT_V Rocket boy', 'Mines and traps', 'The Library Person',
                     'Bos car giver', 'Vehicle', 'Mystery Bandit', 'Exploding hippie', 'SECT_G Key_guards', 'Last Ambush',
                     'Glasses Guard'),
        kinds=(0, 2) + (1,) * 20 + (0,) + (1,) * 5),
    'mission05': dict(
        zones=4,
        controllers=('Scenery', '(B) BOS', '(E) Tribal Elder', '(T) Tribal Villagers', '(S) Radscorp Cliff 1',
                     '(S) Radscorp Cliff 2', '(U) LDC_alpha_1', '(U) Roaches_alpha_gym', '(U) BDC_alpha_Cell',
                     '(U) Radscorp_beta_1', '(U) LDC_beta_2', '(U) BDC_beta_1', '(U) Radscorp_beta_2', '(U) LDC_alpha_6',
                     '(U) Radscorp_delta_1', '(U) Roaches_delta_1', 'radscorp_areav', 'bdc_areav', '(U) LDC_delta_3',
                     '4thcell_mines', 'Tribal Animals', 'ldc_areaT_1', 'critters_areaT_2', 'radscorp_areaT_3', 'ldc_areaT_3',
                     'Tribal Shaman (T)', 'Turrets Underground (G)', 'Turrets Delta (G)', '(U) LDC_alpha_7', '(U) LDC_delta_1',
                     'Cliff Turret', 'Tribals stationary', '(U) LDC_alpha_2', '(U) LDC_alpha_3', '(U) LDC_alpha_4',
                     '(U) LDC_alpha_5', '(U) Radscorp_beta_Cell', '(U) Critters_beta_Power', '(U) LDC_delta_2',
                     '(U) Roaches_delta_2', '(U) LDC_delta_4', '(U) Roaches_delta_3', '(U) LDC_alpha_6', '(S) Radscorp Cliff 3',
                     '(S) Radscorp Cliff 4', '(S) Radscorp Ground 1', '(S) Radscorp Ground 2', 'Uber-Roach'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission06': dict(
        zones=21,
        controllers=('Scenery', 'BOS', 'Mayor Guards', 'Train Patrol 1', 'Train Patrol 2', 'Train Critters', 'Train Sentries', 'Hillary', 'Hillary Sentries', 'Square Patrol', 'Scavengers', 'Evita Sentries', 'Evita Roof Patrol', 'Evita Top Roof Patrol', 'Arlene', 'East Patrol', 'Evita', 'Evita Ladder Patrol', 'Evita DCs', 'Tunnel Sentries', 'Felix', 'Generator Captives', 'Ghouls', 'Hillary Commander', 'Assault Force1', 'Assault Force2', 'Elliot', 'Hillary Captors', 'Evita_Captors', 'Evita_Inside', 'Evita_Sleepers', 'Felix_Captors', 'Felix_GFloor', 'Felix_Gnd_Patrol', 'Felix_DC01', 'Felix_DC02', 'Felix_Comm', 'Felix_Top_Patrol', 'Gen_BadDudes', 'Gen_Commander', 'Gorgi_Captors', 'Gorgi', 'Church_DCs', 'Brothel Guards', 'Brothel Guards2', 'Whores', 'Whore Captors', 'Evita SideDoor Guard'),
        kinds=(1, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission07': dict(
        zones=22,
        controllers=('Player 0', 'BOS', '(C) Wasps (B)', '(T) BeastLord (B)', '(C) Crypt Roaches (C)', '(T) Beastlord (C)', '(T) Patrol (D)', '(C) PatrolBugs (D)', '(D) DC Baby ADD (E)', '(T) Guards (E)', '(T) Barracks Patrol (F)', '(T) Barracks Soldiers (F)', '(C) CaveCritters (G)', '(T) PrisonStationary (I)', '(T) PrisonPatrol (I)', '(T) Personal Guard (J)', '(D) DC Guard (J)', '(T) BeastLordMaster (K)', '(C) BLMaster Critters (K)', '(D) BLMaster DC (K)', '(D) DC Pit Insane (L)', '(M) Deathclaw Matriarch (M)', '(T) Slaughter Guards (N)', '(D) DC Caged (O)', '(T) Patrol 1 (P)', '(T) Patrol 2 (P)', '(T) Patrol 3 (P)', '(T) Patrol 4 (P)', '(C) Patrol1_1 (P)', '(C) Patrol1_2 (P)', '(C) Patrol2_1 (P)', '(C) Patrol2_2 (P)', '(C) Patrol2_3 (P)', '(C) Patrol3_1 (P)', '(C) Patrol3_2 (P)', '(C) Patrol3_3 (P)', '(C) Patrol4_1 (P)', '(C) Patrol4_2 (P)', '(P) Fodder C1 (I)', '(T) Matriarch Patrolling Guard (M)', '(T) DCbaby Guards (O)', '(T) MinedHall Guards (H)', '(T) BeastlordMaster Guards (K)', '(P) Fodder C2 (I)', '(P) Fodder C3 (I)', '(P) Fodder C4 (I)', '(P) Fodder C5 (I)', '(P) Fodder C6 (I)', '(T) Matriarch Stationary Guards (M)', '(T) Sleeping Guard (M)', 'Dogbowl', '(T) Beastlord (D)', 'Beastlord (C2)', 'Beastlord C3'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission08': dict(
        zones=19,
        controllers=('Scenery', 'BOS', 'Raider_Buggy_Guards', 'Joes_Bar_Civilians', 'QuickeMart_Guards', 'Carino_Town_Guard', 'QuickeMart_Civilians', 'Hotel_Guards', 'Hotel_Civilians_Hum', 'Hotel_Civilians_Ghl', 'Church_Civilians', 'PlanetDonut_Civilians', 'WhoreHouse_Civilians', 'WhoreHouse_Guards', 'BoxFactory_Lvl_1', 'BoxFactory_Lvl_3', 'BoxFactory_Lvl_2', 'Park_Trench_Guards', 'Target_Ghouls', 'DirtRoad_Guards', 'Market_ShopOwners', 'Market_Shoppers', 'Joe_Barman', 'Ruins_Ambush', 'BellTower_Snipers', 'Withers', 'Avellone_Mayor', 'Town_Hall_Guards', 'Human_Crowd', 'Ghoul_Crowd', 'Storage_Ghouls', 'XPAT 01', 'XPAT 02', 'XPAT 03'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission09': dict(
        zones=9,
        controllers=('Scenery', 'BOS', 'SM_B_Ambush', 'SM_C_Guard', 'SM_D_Guard', 'SM_F_Skirmish', 'SM_G_Patrol', 'SM_G_Guard', 'SM_G_Mortar', 'SM_H_Guard', 'SM_I_Ambush', 'SM_K_Guard', 'SM_L_Guard', 'SM_L_Xtra', 'SM_L_Patrol', 'SM_Pillbox', '----', 'SM_D_Protect', 'Player 18', 'Player 19', 'test', 'Player 21', 'Player 22', 'Player 23', 'Player 24', 'NPC_Burke', 'Dummy_BOS', 'Dummy_SM', 'Dummy_SM_Int', 'Dummy_Barnaky', 'Injured BOS', 'Paladin_Solo', 'SM_Lieutenant'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 0, 0, 1, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission10': dict(
        zones=22,
        controllers=('Player 0', 'BOS', 'SMRoofSniper', 'SMGroundTroops', 'TrainStationSnipers', 'TrainStationPatrol', 'Gen1Patrol_Inner', 'Gen1Patrol_Outer', 'SMRoadBlock', 'SMBunker', 'Gen2Guard', 'StorageSniper', 'StoragePatrol', 'SMRoadBlock2', 'FactoryGuardsW', 'FactoryGuardsS1', 'GarageGuards', 'MutantRun1', 'MutantRun6', 'SMFreaksGuard', 'RadEntranceGuard', 'FactoryGuardsS2', 'SMScientist', 'Freaks', 'SMBaracadeSniper', 'Turrets', 'SleepingSM', 'MutantRun2', 'MutantRun3', 'MutantRun4', 'MutantRun5', 'SMCommander', 'SM RocketSniper', 'SM LongPatrol1', 'SM Ambushers'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    # Campaign M10-M15 (preparation; stock start Worlds in poc/missions10-15/fixtures)
    'mission11': dict(
        zones=6,
        controllers=('Scenery', 'BOS', 'Ghoul_FR_Snipe', 'Ghoul_FR_Inf', 'Ghoul_FR_Snipe2', 'Civi_Ghoul_Group1', 'Civi_Ghoul_Group1a', 'Civi_Ghoul_Group2', 'Civi_Ghoul_Group3', 'Ghoul_FR_NorthGate', 'Ghoul_FR_WestGate', 'Ghoul_FR_SouthGate', 'Initial_Enemy', 'First wave south', 'First wave north', 'First wave west', 'Second wave west', 'Commander lead goon', 'Commander', 'Commander last goon', 'Super Muties in sect D', 'Super Muties in Sect E', 'Super Mutie Sect F', 'Third wave South', 'Civi_Ghoul_Stat', 'SM_Supressors', 'Reinforcements', 'First Wave West', 'First Wave West', 'Attack_01', 'SM_Patrol'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission12': dict(
        zones=17,
        controllers=('Scenery', 'BOS', 'smleader_areaC', 'smsleep_areaC', 'smalarm_areaC', 'smguard_areaC', 'smguardA_areaD', 'smguardB_areaD', 'smpatrolA_areaD', 'smpatrolB_areaD', 'smguards_areaE', 'smguard_areaF', 'smguardA_areaG', 'smguardB_areaG', 'smguard_areaH', 'smguard_areaI', 'smguard_areaJ', 'smguard_areaL', 'smguard_areaM', 'smeliteguard_areaM', 'smGammorin_areaM', 'smguard_coverHQ', 'smpatrolA_compound', 'smpatrolB_compound', 'smpatrolC_compound', 'sminterrogator', 'smguardalarm_areaj', 'smguardasleep_areaJ', 'crazy_naked_whiteguy', 'smbodyguardElite_bossroom', 'smOilTankWalkway', 'Player 31'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0)),
    'mission15': dict(
        zones=15,
        controllers=('Scenery', 'BOS Squad (B)', '(S) Casey', '(S) Stephen', '(C) Mayor John', '(S) Anna', '(S) Martha', '(C) Juan', '(C) Angry Rick', '(R) Reaver Head', '(R) Reaver Rush', '(C) Enforcers North Gate', '(C) Fodder 1', '(C) Mayor Bodyguards', '(R) Downstairs Reavers', '(R) Upstairs Reavers', '(R) Verandah Reavers', '(U) Underground Critters', '(R) Reaver Leader', '(G) Charlatan Chuck', '(C) Fodder 2', '(C) City Enforcers 1', '(C) Enforcers South Gate', '(C) Enforcers West Gate', '(C) Enforcers East Gate', '(C) Enforcers Patrol Walls', '(C) City Enforcers 2', '(R) Outside Reavers', '(R) Entrenched Reavers', '(R) Southern Flank', '(R) Reaver Roof Guards', '(R) Flank Rush 1', '(R) Ambushers', '(R) Southern Scouts', '(M) Acid Mines'),
        kinds=(1, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission16': dict(
        zones=10,
        controllers=('Scenery', 'Human', '(R) 1 Crushed Pacification (B)', '(C) Jake (H)', '(C) Noelene (J)', '(C) Mike (F)', '(C) Gloria', '(C) Panicky Civs', '(R) Humanoid Patrol', '(R) Junk Humanoids 1', '(R) Junk Humanoids 2', '(R) Junk Humanoids 3', '(R) Junk Humanoids 4', '(R) Behind Steelworks', '(X) Highly Flammable Goods', '(R) Lifter Steelworks (Main)', '(R) Lifter Steelworks (Outside)', '(R) Start Humanoids', '(R) Electro Humanoids', '(R) Terminator', '(R) Humanoids LastSec 1', '(R) Humanoids LastSec 2', '(R) First Factory', '(R) Second Factory', '(R) Humanoids Last Road', '(R) Humanoid Stationary Patrol', 'Ripley', 'Suicide Robot'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission17': dict(
        zones=24,
        controllers=('Scenery', 'BOS', 'Tier1_Civ_C', 'Tier1_Shop_C', 'Tier1_Bar_C', 'Tier1_Bookie_B', 'Tier1_Roaches_B', 'Tier1_Drunks_C', 'Thief_Drunk_B', 'Thief_Sniper_T2', 'Thief_Rapist_T2', 'Tier2_Civ_D', 'Tier2_Simon_D', 'Tier2_Bar_D', 'Tier2_Casino_D', 'Tier3_Civ_E', 'Thief_Sniper_T3', 'Tier4_Civ_F', 'Thief_Patrol_T4', 'Thief_Follow_T4', 'Thief_Guard_T4', 'BOS_Auditor', 'Tier2_Adele', 'Thief_Skirmish_T2', 'Thief_BBQ_T3', 'Thief_Patrol_T3', 'Thief_GenRoom_T4', 'Thief_Leader_T4', 'Thief_T1', 'Player 29', 'Player 30', 'Player 31'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0, 0)),
    'mission19': dict(
        zones=26,
        controllers=('Scenery', 'BOS', 'ReaverElderC', 'ROBElderGuardC', 'ROBIndEdPatrol1', 'DEADReavers', 'ROBIndEdPatrol2', 'ROBIndEdSnipers', 'ROBIndEdPatrol3', 'StorageAmbush', 'HoverIndEd', 'ReaverSniper', 'ROBLivQuarPatrol', 'LivingQReavers', 'IndEdGuards', 'Patrol1', 'Patrol2', 'Patrol3', 'Patrol4', 'Patrol5', 'HiddenReavers', 'LabReavers', 'ReaverElderA', 'ReaverElderB', 'ReaverElderD', 'Labguard', 'ReaverAmbassador', 'Patrol1Guard', 'StorageGuns', 'DeadRobots', 'LabSniper', 'ColaScurryAttack', 'ReaverD Guard', 'ReaverElder End'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    # Campaign M16-M20 + the Calculator (preparation branch prep/missions-16-20): derived from the original maps
    # (``poc/missions16-20/tools/facts.py``); for M11-M19 the original equals the stock start World, checked
    'mission21': dict(
        zones=15,
        controllers=('Scenery', 'BOS', 'Node_1_Guards', 'Node_2_Guards', 'Node_3_Guards', 'Node_4_Guards', 'Node_5_Guards', 'Node_6_Guards', 'RoadBlock_Defence', 'Barrels_Defence', 'Trench1_Defenders', 'Trench2_Defenders', 'Trench3_Defenders', 'RoadBlock2_Defence', 'BaseOuter_Defence', 'Passage_Guards', 'Passage_Patrol', 'RB_Entrance_Guard', 'RB_Room1_Guards', 'RB_Corridor_Patrol', 'RB_Room2_Guards', 'RB_Room3_Guards', 'Nodes', 'BaseOuter_DefenceGuns', 'Node_2_SG', 'Terminals', 'Suicide Squad Commander', 'HoverPatrol1'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission22': dict(
        zones=23,
        controllers=('Scenery', 'BOS', 'Brahmin', 'Ex_Grave_Scurry', 'Ex_Trench1_Guards', 'Ex_Bridge_Guards', 'Ex_Trench2_Guards', 'Ex_Trench3_Guards', 'Ex_Trench4_Guards', 'Ex_EntrancePen_Guard', 'Grail_Squad', 'Grail_Squad_Lancelot', 'Int_Entrance_SG', 'Int_Entrance_Guards', 'Int_Corridor_Patrol', 'IndCorridor_R5', 'Ind_Storage_Patrol', 'Int_Storage_SG', 'Rf_Vent1_Critters', 'Ind_Percy', 'Rf_Vent5_Guard', 'Rf_GasVent_Ambush', 'Rf_Tower_SG', 'Rf_Enclosure_Guards', 'Rf_Enclosure_Ambush', 'Int_Factory1_Guards', 'Int_Factory2_Guard', 'Ind_Factory3_SG', 'Int_Factory4_Ambush', 'Int_Reactor_Guards', 'Ind_Storage_Guards', 'Rf_Vent2_Critters', 'Start Pen Robots', 'Extra Tank Tracks', 'Extra Scrurry Bots', 'Extra General Bots', 'XTRA 01', 'XTRA 02', 'XTRA 03', 'XTRA TT'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission23': dict(
        zones=20,
        controllers=('Scenery', 'BOS', 'Indoor Behemoth', 'Tower1 Guards', 'Tower 2 Guards', '(R) Pac (C)', '(R) Scu (C)', '(R) Sentry (D)', '(R) Turret (O)', 'Tower 3 Guards', '(C) Dog (F)', '(R) Humanoid (F)', 'Tower 4 Guards', '(P) Prisoners (E)', '(P) Slaves (E)', 'Sentry Humanoids', '(P) Fodder (E)', '(R) Tracked (P)', '(R) Turrets (P)', '(R) Hibernating (P)', 'Humanoid Front Patrol', '(R) Burrowed (F)', '(R) Humanoid (P)', 'NthPatrol', '(R) Lifters (I)', '(R) Humanoid (I)', '(R) Security (J)', '(R) Security (H)', '(R) Pacification (H)', '(R) Hover (J)', '(R) Humanoid (J)', '(R) Hovers (O)', '(R) Sec-01 (O)', '(R) Sec-02 (O)', '(R) Hum-01 (O)', '(R) Hum-02 (O)', 'Kerr (O)', '(R) Sec-03 (O)', '(R) Hum-03 (O)', '(R) Hum-04 (O)', '(R) Hum-05 (O)', '(R) Hov-01 (K)', '(R) Scr-01 (O)', '(R) Hum-06 (O)', '(R) Sec-01 (L)', '(R) Sec-01 (K)', '(R) Sec-02 (K)', '(R) Hum-01 (N)', 'SW_Sentries', 'Sleeping Humanoids', '(R) Scu-01 (K)', '(R) Scu-01 (N)', '(R) Scu-02 (N)', '(R) Scu-03 (N)', '(R) Scu-04 (N)', '(R) Sec-01 (N)', '(R) Sec-N (O)', '(R) Sec-N2 (O)', '(R) Sec-N3 (O)', '(R) Scu-05 (N)', '(R) Scu-01 (X)', 'Sebastion', 'Derry', 'Elaine', '(R) Hovers (N)', '(C) BDC (F)', 'Sec', 'Scurry Ambush', 'Front Turrets', 'Security Fodder 1', 'Front Sentries', 'Beh_FrontSentry', 'Kerr Guards', 'BehRearPatrol', 'General Scurries'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission24': dict(
        zones=21,
        controllers=('Scenery', 'BOS', 'R_Bunker_B', 'R_Ambush_C', 'R_Behemoth_E', 'R_Turret_F', 'R_Guards_F', 'R_Guards_N', 'R_Hover_J', 'R_Clifftop_O', 'R_Showdown_P', 'R_Tank_L', 'R_Reinf_B', 'R_Turret_G', 'R_Scurry_C', 'R_Turret_G', 'R_Scurry_P', 'R_Turret_P', 'R_Reinf_C', 'R_Ambush_K', 'R_Guard_Mezz', 'R_Scurry_F', 'R_Scurry_N', '(R) Scurries (A)', '(R) Hum (B)', '(R) Scu_trap (C)', '(R) Beh (O)', '(R) Hum_amb (B)', '(R) Hum_amb (upper)', '(R) Hum_amb (D)', 'B_Paladin', 'R_Scu_gen-H_trap', 'R_Hum_gen-H_ambusher', 'Terminals', 'PowerNodes', 'Ambushers', 'Suicide Squads', 'Solo Scurries', 'Hover_Patrol1', 'Fleeing Humanoid'),
        kinds=(0, 2, 1, 1, 0, 1, 1, 1, 1, 1, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission25': dict(
        zones=9,
        controllers=('Scenery', 'Human', 'Turret_A', 'Robot_A', 'Robot_B', 'Robot_C', 'Robot_D', 'Robot_E', 'Robot_F', 'Robot_G', 'Robot_H', 'Robot_I', 'Robot_J', 'Robot_K', 'Citizens_A', 'Citizens_B', 'Robot_L', 'Prisoner_Tribal', 'Prisoner_Mutant', 'Robot_M', 'Robot_N', 'Robot_O', 'Robot_P', 'Robot_Q', 'Robot_R', 'Robot_S', 'Robot_T', 'Robot_U', 'Robot_V', 'Robot_W', 'Robot_X', 'DAGGER_SQUAD', 'Securitity Robots', 'XTRA Initial', 'XTRA Run In', 'XTRA Tactical', 'XTRA Scurry'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
    'mission26': dict(
        zones=7,
        controllers=('Scenery', 'Human', 'Humanoids', 'General', 'Turrets', 'Robots - A', 'Robots - B', 'Robots - C', 'BRAIN A', 'BRAIN B', 'BRAIN C', 'Robots - C (Wander)', 'BRAINS - Minor', 'CACLULATOR'),
        kinds=(0, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1)),
}
_ORIGINALS = {}


def admitted():
    """The admitted stories after Mission 3 (this branch: those with start-World facts)."""
    return tuple(s for s in stories.STORIES if s.admitted and s.number > 3)


def of_cache(name):
    """The admitted later story whose cache ``name`` is, else None."""
    return next((s for s in admitted() if s.cache == name), None)


def references():
    """``{original map name: sha256}`` the launcher must read for the admitted later stories."""
    return {s.stem + '.mis': s.sha256 for s in admitted()}


def install_originals(references_bytes):
    """Keep the original maps of the admitted stories from the launcher's verified references.  A story without its
    reference stays unusable (``original`` refuses it) while everything else works."""
    import hashlib
    for story in admitted():
        raw = references_bytes.get(story.stem + '.mis')
        if raw is None:
            continue
        if hashlib.sha256(raw).hexdigest() != story.sha256:
            raise ValueError('Original story map differs: ' + story.stem)
        _ORIGINALS[story.stem] = raw


def original(stem):
    if stem not in _ORIGINALS:
        raise ValueError('Original story map required: ' + stem)
    return _ORIGINALS[stem]


@lru_cache(maxsize=None)
def mission(stem):
    from tools import campaign_freeport_roster as shared
    from tools import mission_campaign_failure as failure
    from tools import mission_story_continuation as continuation
    from tools import mission_story_roster as prepared
    row = stories.BY_STEM.get(stem)
    if row is None or row not in admitted():
        raise ValueError('Admitted story mission required')
    story, facts = continuation.STORY[stem], FACTS[stem]
    adapter = prepared.Adapter(story, base_name=row.lobby, source_path=story.source_path)
    # the shared squad-lost rule: the first enabled enemy team of the original script wins when both squads fall
    failure.register_context(stem, row.lobby, prepared.ENEMY_TEAM[stem], host=story.host_team, shared=story.shared_team)
    if stem in ('mission24', 'mission26'):      # M16-M20 stream C: Main Actor Alive and the Calculator's reputation read
        from tools import mission_chain_conditions
        mission_chain_conditions.register()
    return shared.Mission(3, stem, row.cache, row.cache_path, row.source_path, facts['zones'], facts['controllers'],
                          facts['kinds'], adapter, prepared.quest_adapter(story), lobby_rename=False,
                          ownerless_units=True, number=row.number)
