"""Release V1: in a fresh co-op campaign the Guest's World starts at the same time as the Host's.

A new World is built with time 1 (ms).  The mission start routine then sets it from the campaign (``0x636f2e``: the campaign date
to ``World+0x2fb``, the healing stamp to ``World+0x44d``, then ``0x4f2c10``), but takes no copy when the campaign database is empty
(``0x636f1f``).  In co-op NEW CAMPAIGN the Host has the campaign loaded (the stock New handler) and the Guest has none yet, so the Host
started Mission 1 at time 0 and the Guest stayed at 1.  AI timers have equal deadlines on both games, so one that fell into that
millisecond fired a tick earlier on the Guest and the two random sequences parted.  A Load gives both games the Host's World and
never had this.

One site: the "database is empty" test.  In co-op, when the World still has the time it was built with, the Guest makes the same
copy as the Host, from its empty campaign: date 0 and healing stamp 0, which is what a new campaign holds.  The test in front of it
(a World loaded from a save, ``0x8bd851``) stays, and so do single player, competitive multiplayer and every World with a time.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD = 0x948000, 0x8bc564
DATABASE_EMPTY = 0x6a2270                          # ECX = campaign manager -> AL
SITE, COPY, SKIP = 0x636f1f, 0x636f28, 0x636f7e
OLD = bytes.fromhex('e84cb3060084c07556')          # call DATABASE_EMPTY ; test al,al ; jne SKIP
HOOK_SPANS = ((0x636f1f, 9),)
BUILT_WITH = 1                                     # the World constructor's time (0x505260)
# The tests in front of the site and the copy behind it, as the page relies on them (stock bytes).
CONTEXT = {
    0x636f09: bytes.fromhex('8b0d2cdd8b00' '8a4147' '84c0' '7518' 'a051d88b00' '84c0' '755f'),
    COPY: bytes.fromhex('8b0d2cdd8b00' '8b1564c58b00' '83c148' '8b01' '8982fb020000' '8b4104' '8b0d64c58b00' '8981ff020000'
                        '8b152cdd8b00' '8b0d64c58b00' '83c250' '8b02' '89814d040000' 'a164c58b00' '8b5204' '899051040000'
                        '8b0d64c58b00' 'e892bcebff'),
}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact mission start clock copy required at {address:#x}')     # also refuses a second application


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global start_clock
start_clock:
 call {DATABASE_EMPTY:#x}
 test al,al
 jz {COPY:#x}
 cmp dword ptr ds:[{COOP:#x}],1
 jne {SKIP:#x}
 mov eax,dword ptr ds:[{WORLD:#x}]
 cmp dword ptr [eax+0x2fb],{BUILT_WITH}
 jne {SKIP:#x}
 cmp dword ptr [eax+0x2ff],0
 jne {SKIP:#x}
 jmp {COPY:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'start_clock')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded start clock page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['start_clock']) + b'\x90' * (len(OLD) - 5))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
