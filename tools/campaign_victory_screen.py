"""M16-M20 preparation (stream C): the co-op campaign victory ends on the single-player end screen, not the multiplayer score lists.

The Calculator (``mission26``) ends the campaign with ``End Mission(Exit to='Win Screen')`` after its films.  The stock action
(``0x680b60``) sets the win flag ``0x8bddbe`` and closes the game; it exports nothing and writes no campaign.  A co-op session then
reaches the multiplayer presentation (``0x637720``, twin ``0x638030``): ``WMultiEndScreen`` (``0x639bc0``) over ``winscreen.jpg``
with the caption ``misc_victory`` ("Your team was Victorious!"), the Teams / Score / Frags lists and CLOSE, and no end music.
Single player shows ``WEndScreen`` (``0x6bf6a0``): the same picture, ``battle/MX_END_VCT.MP3``, no text.

Change (co-op session ``[0x948000] == 1`` only; PvP, single player, a defeat and a victory caused by the Guest leaving are
unchanged): at the constructor hook (``0x639c67``, which ``campaign_peer_left_screen`` re-pointed), a window built with the win
argument while the win flag is set and no peer-left victory is pending is given what the defeat window of
``campaign_coop_end_screen`` has: the single-player end music (here ``MX_END_VCT``), no caption and no lists, and a background-only
paint.  The code is ``campaign_coop_end_screen``'s own ``screen_defeat`` block (entered with the music and the kind in EAX and
EDX; kind 3 = victory in its diagnostic word), so the window, its CLOSE, the modal run, the flag clearing and the lobby after it
stay stock on both games.  CLOSE ends the modal; the players leave through the same lobby as after a defeat.

What the campaign holds afterwards: nothing is written by the victory.  The newest checkpoint is the automatic map save the
Host made when the party left Vault 0 for the Calculator (``FOTCoopAuto-Return-M20``), so a Load there plays the Calculator
again.  This is the original game's behaviour (it returns to the main menu with its last save).
"""
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_end_screen as go
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_peer_left_screen as peer
from tools.campaign_session_lifecycle import offset

COOP, WIN = go.COOP, go.WIN
SCREEN_SITE, SCREEN_BYTES = go.SCREEN_SITE, 7                    # the peer-left layer's jump (e9 rel32 + two nops)
VICTORY_MUSIC = 0x8af124                                        # battle/MX_END_VCT.MP3 (the string the single-player WEndScreen plays)
VICTORY_KIND = 3
PEER_LEFT = alpha5.PEER_LEFT                                    # +0xc a victory caused by a leave is pending, +0x14 its window
HOOK_SPANS = ((SCREEN_SITE, SCREEN_BYTES),)


def entered(raw):
    """(the peer-left layer's screen entry, GO's ``screen_defeat`` block) of the image, both pages proved byte for byte."""
    prior = hotfix.jump_target(raw, SCREEN_SITE)
    at = offset(raw, SCREEN_SITE, SCREEN_BYTES)
    if raw[at] != 0xe9 or raw[at + 5:at + 7] != b'\x90\x90':
        raise ValueError('Exact peer-left end-screen jump required')
    _, labels = emitter.assemble(go.source(), 0x1000000, 'screen')
    page = hotfix.jump_target(raw, go.ACTOR_SITE) - (labels['warrior_seen'] - labels['screen'])
    machine, built = go.build(page)
    at = offset(raw, page, hotfix.PAGE)
    if raw[at:at + hotfix.PAGE] != machine:
        raise ValueError('Exact GO end-screen page required')
    _, labels = emitter.assemble(peer.source(built['screen'], built['paint']), 0x1000000, 'leave_call')
    base = prior - (labels['screen'] - labels['leave_call'])
    machine, _ = peer.build(base, built['screen'], built['paint'])
    at = offset(raw, base, hotfix.PAGE)
    if raw[at:at + len(machine)] != machine:
        raise ValueError('Exact peer-left end-screen page required')           # also refuses a second application
    return prior, built['screen_defeat']


def source(prior, defeat):
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global victory
# 0x639c67 (EBP = the window, body-level ESP: the win argument at +0x88, EBX = 0): exactly the stack the earlier hooks see.
victory:
 cmp dword ptr [{COOP:#x}],1
 jne stock
 cmp byte ptr [esp+0x88],0
 je stock
 cmp byte ptr [{WIN:#x}],0
 je stock
 cmp dword ptr [{PEER_LEFT + 0xc:#x}],0
 jne stock
 mov dword ptr [{PEER_LEFT + 0x14:#x}],0
 mov eax,{VICTORY_MUSIC:#x}
 mov edx,{VICTORY_KIND}
 jmp {defeat:#x}
stock:
 jmp {prior:#x}
'''


def build(address, prior, defeat):
    machine, labels = emitter.assemble(source(prior, defeat), address, 'victory')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded victory page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    prior, defeat = entered(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior, defeat)
    return machine, [(SCREEN_SITE, b'\xe9' + hotfix.rel32(SCREEN_SITE, labels['victory']) + b'\x90\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
