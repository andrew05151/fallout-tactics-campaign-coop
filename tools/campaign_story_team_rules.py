"""TEST BRANCH layer (story missions).  The rest of the team-dependent instructions, following the same Guest-team
word as ``campaign_story_team`` (team = 8 - word; a zero word changes nothing): the register-form "team 8" loads, the
combat-XP compares, the Host/Guest relation reads (the shared team reads its own self-relation) and the terminal pages'
effective-team argument and defeat-winner tests.  The preparation branch rewrote these image-wide
(``campaign_story_scenery_gate``: ``apply_runtime_roster``, ``apply_team1_relations``, ``apply_terminal_team1``); on the
Beta 5 composition there is one more copy of the XP compare and of its two relation reads (6 and 28 sites).
"""
import struct

from tools import campaign_story_team as team
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

DELTA = team.DELTA
REG = team.REG
REGISTER_SITES = (0x1554119, 0x15c226d, 0x15e026d, 0x161e2b4)                      # mov eax,8
XP_SITES = (0x91e1e3, 0xb412e3, 0xc412e3, 0x15bd2e3, 0x15da2e3, 0x163a2e3)         # cmp word [reg+0x39],8 (imm16)
RELATION_SITES = (0x91e1ff, 0x91e20c, 0x91e93c, 0x91e949, 0xa4028a, 0xa40297, 0xb412ff, 0xb4130c, 0xb427cd, 0xb427da,
                  0xc412ff, 0xc4130c, 0xc427cd, 0xc427da, 0x155528a, 0x1555297, 0x15bb2bd, 0x15bb2ca, 0x15bd2ff,
                  0x15bd30c, 0x15d82bd, 0x15d82ca, 0x15da2ff, 0x15da30c, 0x1602af3, 0x1602b00, 0x163a2ff, 0x163a30c)
RELATION_SELF = {0x531: 0x52a, 0x569: 0x52a, 0x582: 0x57b, 0x5ba: 0x57b}           # (1,8)/(8,1) -> (1,1)
PUSH_SITES = (0x15c20f3, 0x15e00f3, 0x161e0ff)                                     # push 8 ; push 38 ; call
WINNER_SITES = (0x15c2514, 0x15c28f0, 0x15e0514, 0x15e08f0, 0x161e568, 0x161e949)  # cmp edx|eax,8 ; je bad
# the one-team rule (stock 0x4fd3a0, inside the loop over spawned players, reached once one player has been counted;
# EBX = the counted team, ECX = this player's team, EBP = this player's index).
PLAYER_SIZE = 349                                      # one native player record (Host = index 1; +4: spawned)
WIN_SITE, WIN_OLD = 0x4fd3a0, bytes.fromhex('3bd90f85b3000000')                    # cmp ebx,ecx ; jne no end
WIN_TWO_SIDES, WIN_SAME = 0x4fd45b, 0x4fd3a8
HOOK_SPANS = (tuple((a, 5) for a in REGISTER_SITES) + tuple((a, 9) for a in XP_SITES)
              + tuple((a, 7) for a in RELATION_SITES) + tuple((a, 9) for a in PUSH_SITES)
              + tuple((a, 9) for a in WINNER_SITES) + ((WIN_SITE, len(WIN_OLD)),))


def read(raw, site, size):
    at = offset(raw, site, size)
    return raw[at:at + size]


def verify(raw):
    """Decode every site; raises on any other bytes (including a second application)."""
    def need(ok, site):
        if not ok:
            raise ValueError(f'Exact shared-team instruction required at {site:#x}')
    found = {}
    for site in REGISTER_SITES:
        need(read(raw, site, 5) == bytes.fromhex('b808000000') and read(raw, site - 5, 5) == bytes.fromhex('83fb017405')
             and read(raw, site + 5, 2) == b'\x66\x39', site)         # the next instruction sets the flags
    for site in XP_SITES:
        code = read(raw, site, 9)
        base = REG[code[2] & 7]
        need(code[:2] == b'\x66\x81' and code[2] >> 3 == 0x17 and base not in ('esp',)
             and code[3:] == struct.pack('<IH', 0x39, 8), site)
        found[site] = base
    for site in RELATION_SITES:
        code = read(raw, site, 7)
        disp = struct.unpack_from('<I', code, 2)[0]
        need(code[:2] == b'\x80\xbd' and disp in RELATION_SELF and code[6] == 10, site)
        found[site] = disp
    for site in PUSH_SITES:
        code = read(raw, site, 9)
        need(code[:5] == bytes.fromhex('6a086a26e8'), site)
        found[site] = site + 9 + struct.unpack_from('<i', code, 5)[0]                # the call target
    for site in WINNER_SITES:
        code = read(raw, site, 9)
        need(code[:1] == b'\x83' and code[1] in (0xf8, 0xfa) and code[2:5] == b'\x08\x0f\x84', site)
        found[site] = ('eax' if code[1] == 0xf8 else 'edx', site + 9 + struct.unpack_from('<i', code, 5)[0])
    need(read(raw, WIN_SITE, len(WIN_OLD)) == WIN_OLD, WIN_SITE)
    if struct.pack('<I', DELTA) in raw and not team_applied(raw):
        raise ValueError('The Guest team word must be unused by the image')
    return found


def team_applied(raw):
    at = offset(raw, team.STORE_SITE, 1)
    return raw[at] == 0xe8


def source(found):
    text = f'''.intel_syntax noprefix
.section .text,"ax"
.global register_team
# `mov eax,8` ; the following compare sets the flags.
register_team:
 movzx eax,word ptr [{DELTA:#x}]
 neg eax
 add eax,8
 ret
'''
    for base in sorted({found[s] for s in XP_SITES}):
        scratch = 'ecx' if base == 'eax' else 'eax'
        short = {'eax': 'ax', 'ecx': 'cx'}[scratch]
        text += f'''.global xp_{base}
xp_{base}:
 push {scratch}
 mov {short},8
 sub {short},word ptr [{DELTA:#x}]
 cmp word ptr [{base}+0x39],{short}
 pop {scratch}
 ret
'''
    for disp, own in sorted(RELATION_SELF.items()):
        text += f'''.global relation_{disp:x}
relation_{disp:x}:
 cmp word ptr [{DELTA:#x}],0
 jne shared_{disp:x}
 cmp byte ptr [ebp+{disp:#x}],10
 ret
shared_{disp:x}:
 cmp byte ptr [ebp+{own:#x}],10
 ret
'''
    for index, site in enumerate(PUSH_SITES):
        text += f'''.global push_{index}
# `push 8 ; push 38 ; call` (the call clobbers the flags)
push_{index}:
 push eax
 mov eax,8
 sub ax,word ptr [{DELTA:#x}]
 xchg eax,[esp]
 push 38
 call {found[site]:#x}
 jmp {site + 9:#x}
'''
    for index, site in enumerate(WINNER_SITES):
        register, bad = found[site]
        text += f'''.global winner_{index}
winner_{index}:
 push ecx
 mov ecx,8
 sub cx,word ptr [{DELTA:#x}]
 cmp {register},ecx
 pop ecx
 je {bad:#x}
 jmp {site + 9:#x}
'''
    text += f'''# With the Host spawned, the Guest of a shared team counts as another side, as a Guest on team 8 does (EDI = the world);
# everyone else keeps the stock compare.
.global two_sides
two_sides:
 cmp dword ptr [0x948000],1
 jne original
 cmp word ptr [{DELTA:#x}],0
 je original
 cmp ebp,38
 jne original
 push eax
 mov eax,[edi+0x733]
 cmp byte ptr [eax+{PLAYER_SIZE + 4:#x}],0
 pop eax
 jne {WIN_TWO_SIDES:#x}
original:
 cmp ebx,ecx
 jne {WIN_TWO_SIDES:#x}
 jmp {WIN_SAME:#x}
'''
    return text


def build(address, found):
    machine, labels = emitter.assemble(source(found), address, 'register_team')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded shared-team page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    found = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), found)

    def call(site, name, size):
        return site, b'\xe8' + hotfix.rel32(site, labels[name]) + b'\x90' * (size - 5)

    def jump(site, name, size):
        return site, b'\xe9' + hotfix.rel32(site, labels[name]) + b'\x90' * (size - 5)

    patches = [call(site, 'register_team', 5) for site in REGISTER_SITES]
    patches += [call(site, f'xp_{found[site]}', 9) for site in XP_SITES]
    patches += [call(site, f'relation_{found[site]:x}', 7) for site in RELATION_SITES]
    patches += [jump(site, f'push_{i}', 9) for i, site in enumerate(PUSH_SITES)]
    patches += [jump(site, f'winner_{i}', 9) for i, site in enumerate(WINNER_SITES)]
    patches.append(jump(WIN_SITE, 'two_sides', len(WIN_OLD)))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
