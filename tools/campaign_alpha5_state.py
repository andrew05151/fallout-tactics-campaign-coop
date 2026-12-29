"""Alpha 5: the reserved state block of the Alpha 5 session-lifecycle tail layers.

``BLOCK`` lies in the zero-filled writable part of the ``0xd20000`` section (the file backs only its first page), between
the accepted interaction scratch at ``0xd28000`` and the campaign delivery buffer at ``0xd30000``.  On the Hotfix 4 image
no 32-bit word refers to ``0xd2b000..0xd2d8e7`` (the nearest is ``0xd2d8e8``).  Each layer owns one sub-block and
``verify_free`` refuses an image in which anything already refers to it, so a second application or a future layer that
took the same memory is refused at build time.  No assembler is used here (the launcher imports layer modules).
"""
import re

from tools import campaign_pe_layout as layout

BLOCK, SIZE = 0xd2c000, 0xe40     # 0x800 until Release V1 needed more claims, 0x8c0 until V1.1, 0xb00 until V1.2, 0xc00 until the vehicle claim, 0xd00 until the traders' offers
# (0xd40..0xe3f: V1.3)
SEAMLESS = BLOCK                 # 0x000..0x2ff: campaign_seamless_load (session control and the Load continuation)
PROVIDER = BLOCK + 0x300         # 0x300..0x31f: campaign_dplay_single_provider
RETURN_SAVE = BLOCK + 0x320      # 0x320..0x33f: campaign_mission_return_autosave (manual map Save refusal counters)
NOTICE = BLOCK + 0x340           # 0x340..0x35f: campaign_refusal_notice (the shown notice kind, its tick and counters)
GAMEOVER = BLOCK + 0x360         # 0x360..0x37f: campaign_coop_end_screen (co-op end screens shown, last kind)
BOLT = BLOCK + 0x380             # 0x380..0x39f: campaign_guest_encounter_bolt (the Guest's display counter mark and counters)
GAMEOVER_TEAM = BLOCK + 0x3a0     # 0x3a0..0x3bf: campaign_coop_end_screen (slot 22's team test on the Host's player record)
BANNER_MODE = BLOCK + 0x3c0       # 0x3c0..0x3df: campaign_banner_play_mode (counters of the Guest banner's interface-mode test; 0x3e0..0x3ff stay spare for tests)
REASONS = BLOCK + 0x420           # 0x420..0x43f: campaign_refusal_reasons (the Host's classified destination refusal, its tick and the Guest notice counters)
DISPLAY_FIT = BLOCK + 0x440       # 0x440..0x467: campaign_display_fit (curtain and banner paints at the live screen size)
DEPART = BLOCK + 0x480            # 0x480..0x57f: campaign_departure_notice (the Host's deferred world-map close, the Guest's committed follow)
PEER_LEFT = BLOCK + 0x580         # 0x580..0x59f: campaign_peer_left_screen (the Host's presentation when the Guest leaves a mission)
DEPART_GATE = BLOCK + 0x5a0       # 0x5a0..0x5bf: campaign_departure_notice (modal windows refused over a committed map +0..+0xc; +0x10..+0x1c reserved: the Seamless Load self-follow of rc2-rc4 used them and was withdrawn in rc5, ALPHA5_NR_A_REPORT.md section 16)
SESSION_GUARDS = BLOCK + 0x5c0    # 0x5c0..0x63f: campaign_alpha5_session_guards (world-map QuickSave / QuickLoad refused, the session reset's clears; Neon final review, stream A; +0x24 / +0x28 count the Host's Load refusals while a shared briefing is PRESENTING / ARMED (rc5 brief_gate); +0x2c..+0x63 reserved: the withdrawn GO's words, unused)
OUTCOME = BLOCK + 0x640           # 0x640..0x65f: campaign_coop_end_screen (Neon remediation B: World-init clears of the Warrior record, Guest-left Warrior losses; 0x660..0x6bf stay spare for stream B)
# Claimed by the accepted content layers, which hold these addresses themselves (listed here so that no later claim overlaps them)
DIRECT_DEPARTURE = BLOCK + 0x700  # 0x700..0x73f: campaign_direct_departure
SILENT_ENDING = BLOCK + 0x740     # 0x740..0x77f: campaign_silent_ending (zeroes all 64 bytes when an ending begins)
FINALE_GATE = BLOCK + 0x780       # 0x780..0x79f: campaign_finale_gate
# Release V1 claims (each word below was unreferenced in the accepted content image c2a14329)
V1_NET = BLOCK + 0x660            # 0x660..0x69f: workstream B (trade completion, film with a lost partner, lobby assigner, transfer without progress)
V1_CRASH = BLOCK + 0x6a0          # 0x6a0..0x6af: the crash note
V1_CURTAIN = BLOCK + 0x6b0        # 0x6b0..0x6df: the randomized curtain pools
V1_ENGINE = BLOCK + 0x6e0         # 0x6e0..0x6ff: workstream E (engine and perk corrections)
V1_DEFEAT = BLOCK + 0x468         # 0x468..0x47f: a Guest's own losing result that waits for the Host's (campaign_defeat_hold_release)
V1_REVISIT = BLOCK + 0x400        # 0x400..0x41f: the return to completed story missions (0x758..0x77f is the tail of the silent ending's record)
V1_PING = BLOCK + 0x7a0           # 0x7a0..0x7df: the map ping
V1_VIEW = BLOCK + 0x7e0           # 0x7e0..0x7ff: Guest views in encounters, version label
V1_GENERAL = BLOCK + 0x800        # 0x800..0x83f: the shared hold of a General's Bunker briefing
V1_LOSS = BLOCK + 0x840           # 0x840..0x84b: when the armed Guest of an in-game Load began to watch the Host (campaign_load_late_loss)
V1_GAMEOVER_SCREENS = BLOCK + 0x84c  # 0x84c..0x85f: after CLOSE on a co-op game over, the screens that open by themselves (campaign_game_over_reload_screens)
V1_PASSWORD = BLOCK + 0x860       # 0x860..0x86f: the Guest's kept room password, one String reference (campaign_rejoin_password)
V1_CONVERSATION = BLOCK + 0x870   # 0x870..0x87f: a conversation whose partner is lost (campaign_conversation_partner_lost)
V1_SAVES = BLOCK + 0x880          # 0x880..0x89f: the save file being written and the old one set aside (campaign_save_set_aside)
V1_START = BLOCK + 0x8a0          # 0x8a0..0x8bf: a mission that could not start under the running game screen (campaign_start_refused_exit)
# V1.1 claims (0x8c0..0xaff was unreferenced in the Release V1 image d73ec976)
V11_LOAD = BLOCK + 0x8c0          # 0x8c0..0x93f: Load from the game menu in Mission 1 and up to Bunker Alpha; the Host's repeated leave notice
V11_DEFEAT = BLOCK + 0x940        # 0x940..0x9bf: after a game over: the chosen latest save, the Guest's own join, the teams kept
V11_WAIT = BLOCK + 0x9c0          # 0x9c0..0xa3f: silent waits and endings (partner lost, READY during the transfer, the Host's window notice)
V11_REST = BLOCK + 0xa40          # 0xa40..0xabf: the smaller V1.1 items (a soldier who died in a Bunker, differing versions)
V11_TICKS = BLOCK + 0xac0         # 0xac0..0xaf7: a message window released with different ticks (campaign_message_tick_release), first think times (campaign_sentry_start)
V11_M1LOAD = BLOCK + 0xaf8         # 0xaf8..0xaff: campaign_load_m1_refusal (the last chosen save was a co-op Mission 1 save; refusals)
V12_FIRST = BLOCK + 0xb00         # 0xb00..0xb7f: Mission 1 as a story mission (V1.2): the New Campaign start, its capture and the first journey
                                    # 0xb00..0xb07 and 0xb2c..0xb2f: campaign_story_mission1_briefing; 0xb08..0xb1f: campaign_v12_revisit_ending;
                                    # 0xb20..0xb2b: campaign_partner_lost_map; 0xb40..0xb7f: campaign_story_mission1_new
                                    # 0xb30..0xb3f: campaign_v12_shield (the World whose squad takes no damage, two diagnostic counts)
V12_SMALL = BLOCK + 0xb80         # 0xb80..0xbef: the small V1.2 items (campaign_return_double_click +0x00..+0x0f, campaign_return_finding_word +0x10..+0x13,
                                    # campaign_mission_trader +0x18..+0x6b)
V12_RETURN = BLOCK + 0xbf0        # 0xbf0..0xbf3: campaign_v12_return_first (the World of an admitted first visit to Mission 2 or 3 from a mission-return map)
V11_VEHICLE = BLOCK + 0xc00        # 0xc00..0xc3f: campaign_vehicle_save_load (the World loader's frame during its slot pass; counters)
V12_PING = BLOCK + 0xc40           # 0xc40..0xc7f: the ping's marks for the attention of the other player (minimap, pulse, sound)
V12_QUESTION = BLOCK + 0xc80       # 0xc80..0xcff: after a defeat: the Host's question, the Guest's wait, the cover over the menus
V12_OFFER = BLOCK + 0xd00          # 0xd00..0xd3f: campaign_mission_trader_offer (traders who talked, whose next click trades)
V13_GAMBLE = BLOCK + 0xd40         # 0xd40..0xd7f: campaign_gamble_session (the gambling session's person, soldier and player; counters)
V13_TALK = BLOCK + 0xd80           # 0xd80..0xdbf: campaign_gamble_talk (the wish of the conversation window's Gamble button; counters)
V13_READY = BLOCK + 0xdc0          # 0xdc0..0xdff: campaign_field_barter_ready (the field sessions' ends already looked at; a count)
V13_MAPWAIT = BLOCK + 0xe00        # 0xe00..0xe3f: campaign_map_save_wait (the screen held until the Host's return save is written)


def references(raw, start, size):
    """File offsets of every (unaligned) 32-bit little-endian word in ``raw`` whose value lies in [start, start+size)."""
    end = start + size
    if size <= 0 or (start >> 16) != ((end - 1) >> 16):
        raise ValueError('One 64 KiB window required')
    low, high = (start >> 8) & 0xff, ((end - 1) >> 8) & 0xff
    pattern = rb'(?=[\x00-\xff][' + re.escape(bytes([low])) + b'-' + re.escape(bytes([high])) + b']' \
        + re.escape(bytes([(start >> 16) & 0xff, start >> 24])) + b')'
    return [m.start() for m in re.finditer(pattern, raw)
            if start <= int.from_bytes(raw[m.start():m.start() + 4], 'little') < end]


def verify_free(raw, start, size):
    """``[start, start+size)`` is loader-zeroed writable memory of one section and nothing in the image refers to it."""
    if not (BLOCK <= start and start + size <= BLOCK + SIZE):
        raise ValueError('Alpha 5 state outside the reserved block')
    for section in layout.inspect(raw)['sections']:
        base = 0x400000 + section['rva']
        if base <= start and start + size <= base + section['virtual_size']:
            if not section['flags'] & 0x80000000:
                raise ValueError('Writable Alpha 5 state required')
            if start < base + section['raw_size']:
                raise ValueError('Loader-zeroed Alpha 5 state required')
            break
    else:
        raise ValueError('Alpha 5 state outside the image')
    if references(raw, start, size):
        raise ValueError(f'Unreferenced Alpha 5 state required at {start:#x}')
