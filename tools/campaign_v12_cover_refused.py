"""V1.2: the loading cover does not stay over a Load the Host could not prepare.

When the launcher refuses a preparation during a World Map departure, the game ends that Load by itself: its Load state becomes 13
(``campaign_coop_load``, both failure branches), it goes back to the menus and raises its own box "Campaign preparation failed. The
original save has not been changed.".  The Host's cover was raised before the answer and knows nothing of it: the reconnect state J
stays at 2, so it stayed over the box for about five minutes.

One condition is added to the Host's J==2 branch of the cover, the one that decides to cover when no Game, or no briefing, is in the
way: with no running Game and a failed Load there is nothing to cover, and the cover takes its ordinary end (the same code as when a
transition is over).  Both conditions are needed:

* Load state 13 is written only by a failure branch, together with the failure count and the box, and stays until the next New,
  Load or Join, or the next preparation, writes 0 or 1.  No preparation turns a 13 into a success.
* A running Game means the Host is still playing (a LOAD GAME from the game menu that failed leaves 13 behind): the cover's own
  rules then stand as before, so no later transition can lose its cover to an old failure.

The Guest is unchanged: it never prepares, so it cannot know.

Live at the hook: the site is ``mov ecx,[Game]`` followed by ``test ecx,ecx``.  The page changes ECX exactly as that instruction
does and nothing else; flags are set anew by the ``test`` it returns to, or by the ``cmp`` that opens the cover's ordinary end.

No state word.  No assembler is imported by the launcher.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

GAME = 0x8bc384
LOAD_STATE, FAILED = 0xd1b000, 13                  # campaign_coop_load.DATA
SITE = 0x1632478                                   # ev_j2_true: mov ecx,[Game]
BACK = SITE + 6                                    # test ecx,ecx ; je ev_j2_go
COVER_OFF = 0x16325c6                              # the cover's ev_off (its ordinary end; EBX is on the stack)
OLD = bytes.fromhex('8b0d84c38b00')
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT = (
    # the Host's J==2 branch in front: cmp byte [World+0x7c9],0 ; je SITE
    (0x1632449, bytes.fromhex('80b9c907000000' '7426')),
    # test ecx,ecx ; je go ; cmp [Game vtable] ; jne go ; cmp [Game+0x156],0 ; jne ev_off ; go: call [GetTickCount]
    (BACK, bytes.fromhex('85c9' '7415' '8139c81a8000' '750d' '83b95601000000' '0f852f010000' 'ff154cc17f00')),
    # ev_off: cmp [cover state],0 ; je ; mov [cover state],0 ; inc [drops] ; xor eax,eax ; pop ebx ; ret
    (COVER_OFF, bytes.fromhex('833d4000540100' '7410' 'c7054000540100000000' 'ff056c005401' '31c0' '5b' 'c3')))


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact loading cover code required at {address:#x}')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global decide

decide:
 mov ecx,dword ptr [{GAME:#x}]
 test ecx,ecx
 jnz back                                 # a Game runs: the cover's own rules
 cmp dword ptr [{LOAD_STATE:#x}],{FAILED}
 je {COVER_OFF:#x}                          # the Load failed and nothing runs: the box must be seen
back:
 jmp {BACK:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'decide')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded cover page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['decide']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
