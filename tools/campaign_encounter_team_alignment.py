"""V1.4: a script's change of the BOS alignment reaches a Guest who has a team of his own.

On the maps where the Guest is team 8 (``Co-op BOS``: the random and special encounters, Missions 2 and 3, the Bunkers) the map carries a copy
of team 1's relations, made once.  A script that changes them later (special encounters Z10, Z14 and Z25) left the Guest's side as it was: the
faction that turns on the squad stayed neutral to the Guest's soldiers.

The script action ``Set Team Alignment Matrix`` (``0x6833b0``) writes one value, from one team toward another, in the live table and in the base
table (nine by nine, ``from * 9 + to``; it writes no opposite direction)::

    6833b0  from = [action+0xb], to = [action+0xf], value = [action+0x13]; nothing when from == to
    6833c9  [World + 0x571 + from*9 + to] = value                                     ; live
    6833eb  [World + 0x520 + from*9 + to] = [World + 0x571 + from*9 + to]             ; base
    6833f1  ret

Behind the two writes, in co-op with the Guest on team 8, the same value is written for team 8 when one of the two teams is team 1: toward team 8
where the script set it toward BOS, and from team 8 where it set BOS's own.  Every other case leaves the original's writes alone, and so do the
registers and flags.  Where the Guest shares team 1 (the Guest team word is not 0) team 8 is the map's own.  The action runs in the World tick on
both games.

Both tables, because the game reads both: every 30,000 ms of its clock the World tick moves each live cell one step toward its base cell where
that is not 0 (``0x502320``), and the reputation penalty for a kill is skipped only where the base cell from the victim's team toward the
killer's is below 0 (``0x54cf8a``).  The return from a special encounter compares team 8's base cells with the co-op construction from the
exported team 1 cells (``campaign_authored_cache.normalize_authored``).

The relations that combat itself lowers (``0x5059e0``) are not repeated: that writer is by player, not by script.  One site, one page.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_team as team
from tools.campaign_session_lifecycle import offset

COOP, WORLD = 0x948000, 0x8bc564
ACTION = 0x6833b0                        # Set Team Alignment Matrix, thiscall
SITE = 0x6833e9                          # add eax,ecx ; mov [eax+0x520],dl   (the last write, with eax = World + from*9)
RETURN = 0x6833f1                        # ret (also the target of from == to)
OLD = bytes.fromhex('03c1' '889020050000')
HOOK_SPANS = ((SITE, len(OLD)),)
TEAMS, BOS, GUEST = 9, 1, 8
BASE, LIVE = 0x520, 0x571
# The whole action as the page relies on it: the index order, both writes, the registers at the site.
STOCK = bytes.fromhex(
    '8b410b' '8b510f' '3bc2' '7437' '8d14c2' '56' '8b3564c58b00' '03c2' '8a5113' '88943071050000'
    '8b410b' '8b1564c58b00' '8b490f' '5e' '8d14c2' '03c2' '8a940871050000' '03c1' '889020050000' 'c3')


def verify(raw):
    at = offset(raw, ACTION, len(STOCK))
    if raw[at:at + len(STOCK)] != STOCK:                                        # also refuses a second application
        raise ValueError(f'Exact stock Set Team Alignment Matrix action required at {ACTION:#x}')


def source():
    # At the site: eax = World + from*9, ecx = to, dl = the value.  Behind the add: eax = World + from*9 + to.
    row = GUEST * TEAMS - BOS * TEAMS                # from team 1: the same column of row 8
    column = GUEST - BOS                             # toward team 1: the same row's column 8
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global alignment
alignment:
 add eax,ecx
 mov byte ptr [eax+{BASE:#x}],dl
 pushfd
 cmp dword ptr ds:[{COOP:#x}],1
 jne done
 cmp dword ptr ds:[{team.DELTA:#x}],0
 jne done
 push esi
 mov esi,eax
 sub esi,dword ptr ds:[{WORLD:#x}]
 sub esi,ecx
 cmp esi,{BOS * TEAMS}
 jne toward
 cmp ecx,{GUEST}
 jae restore
 mov byte ptr [eax+{row + LIVE:#x}],dl
 mov byte ptr [eax+{row + BASE:#x}],dl
 jmp restore
toward:
 cmp ecx,{BOS}
 jne restore
 cmp esi,{GUEST * TEAMS}
 jae restore
 mov byte ptr [eax+{column + LIVE:#x}],dl
 mov byte ptr [eax+{column + BASE:#x}],dl
restore:
 pop esi
done:
 popfd
 jmp {RETURN:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'alignment')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded team-alignment page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['alignment']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
