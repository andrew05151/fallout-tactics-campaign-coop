"""Final campaign content preparation: the authored special encounters' forced speech plays in co-op.

The stock ``ActionForceSpeech`` returns at once in a multiplayer World (``0x684e6e``).  The co-op pages in front of it play only the listed
(unit, node) pairs of the story missions, in the shared story context (3).  No authored special's pair was listed, so in co-op these lines
were skipped while their triggers' other actions ran:

* Z04 Canadian Invasion: the Moron Captain's warning (``Morons B``) and challenge (``Morons C``).  The challenge line carries the speech
  event ``Moron Challenge``, the condition of ``Morons attack BOS``.  Without the forced line that event comes only when the Captain's
  random speech (set to ``Morons C`` by the same trigger) later happens to play it, after an undetermined delay (the base-image baseline
  saw the attack eventually); with it the challenge and the attack follow at once, as in the original.
* Z05 Invasion Recreationists: Clarisse's ``Clarisse 2`` and ``Clarisse 3``.
* Z06 Bazaar Day: the five merchants' ``EQ Merchant Attacked``.

Every listed node is a floating (kind-0) line, the same presentation as in single player.  Not listed: the two forced conversation (kind-1)
nodes, Z03 Deathclaw Liberation's ``Janet Frees DC's`` and Z18 Komodo Man's (Z18 is refused in co-op).  A conversation blocks the single-player
game, so in co-op it must block the shared game until both players close it (standing owner requirement); turning it into a floating line would
not, and no shared presenter for a forced conversation exists.  Z03's triggers do not wait for that node, so its chain runs as before without it
(Sol High review 1; owner decision recorded in ``poc/final-content/BETA1_INTEGRATION_HANDOFF.md``).

One page in front of the current head of the chain (the M16-M20 story speech page; anything this page does not list continues there with every
register and flag as found).  In co-op (mode word 1), the encounter context (4), the global multiplayer World, no presentation lease, a readable
stock Force Speech action, and the selected authored special (``[0xd0a040]`` = ``'Z' << 8 | nn``) one of the listed ones with a listed pair,
it enters the stock body behind the multiplayer return (``0x684e74``).  The body speaks a floating (kind-0) node through ``0x4fb020`` (line,
sound and the line's speech event through ``0x67a690``).  Both games run the same trigger with the same state, so both speak the line and raise
the event.  Single player, PvP, the story missions and the Bunkers keep their behaviour.

``EVENTS`` is checked against the original special maps by ``tests/test_final_special_force_speech.py``.
"""
from tools import campaign_authored_click_line as click_line
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_force_speech as accepted
from tools import campaign_story_m1015_speech as earlier
from tools import campaign_story_m1620_chain as chain
from tools import campaign_story_m1620_speech as m1620

SITE, BODY, MATCH, READABLE = accepted.SITE, accepted.BODY, accepted.MATCH, accepted.READABLE
CONTEXT, WORLD, LEASE, MULTIPLAYER, ACTION_VTABLE = accepted.CONTEXT, accepted.WORLD, accepted.LEASE, accepted.MULTIPLAYER, accepted.ACTION_VTABLE
COOP, AUTHORED = click_line.COOP, click_line.AUTHORED
ENCOUNTER = 4
HOOK_SPANS = ()                                    # the chain site 0x684e6e is already a registered span of the story speech layers
# authored special number (Z) -> (unit tag, speech node), the floating forced lines of the original special maps
EVENTS = {
    4: (('Moron Captain', 'Morons B'), ('Moron Captain', 'Morons C')),
    5: (('Clarisse', 'Clarisse 2'), ('Clarisse', 'Clarisse 3')),
    6: tuple((f'EQ Merchant {n}', 'EQ Merchant Attacked') for n in range(1, 6)),
}
Z = ord('Z') << 8


def entry(raw):
    """The page the Force Speech site currently enters (the M16-M20 story speech page)."""
    return earlier.entry(raw)


def verify(raw):
    page = entry(raw)
    following = chain.recover(raw, page, lambda values: m1620.build(page, values['following'])[0], ('following',))['following']
    machine, labels = m1620.build(page, following)
    chain.exact(raw, page, machine, 'Exact M16-M20 story Force Speech page required')
    if labels['force'] != page:
        raise ValueError('Exact M16-M20 story Force Speech entry required')
    return page


def tables(events=EVENTS):
    literals, rows = {}, []

    def literal(value):
        if value not in literals:
            literals[value] = (f'text_{len(literals)}', (value + '\0').encode('utf-16-le'))
        label, raw = literals[value]
        return label, len(raw)

    for number, pairs in events.items():
        lines = [f'.balign 4\nspecial_{number}:']
        for unit, node in pairs:
            (first, size), (second, length) = literal(unit), literal(node)
            lines.append(f' .long {first},{size},{second},{length}')
        rows.append('\n'.join(lines))
    rows += [f'{label}: .byte ' + ','.join(map(str, raw)) for label, raw in literals.values()]
    return '\n'.join(rows)


def source(following, events=EVENTS):
    select = ''.join(f''' cmp eax,{Z | number:#x}
 jne skip_{number}
 mov esi,offset special_{number}
 mov ebx,{len(pairs)}
 jmp next_event
skip_{number}:
''' for number, pairs in events.items())
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global force
# Entry: the flags of the stock multiplayer test, ESI = the World, EDI = the action, EBX = 0.
force:
 pushfd
 pushad
 test dword ptr [esp+32],0x40
 jnz following
 cmp dword ptr [{COOP:#x}],1
 jne following
 cmp dword ptr [{CONTEXT:#x}],{ENCOUNTER}
 jne following
 cmp esi,[{WORLD:#x}]
 jne following
 cmp byte ptr [esi+{MULTIPLAYER:#x}],1
 jne following
 cmp dword ptr [{LEASE:#x}],0
 jne following
 mov ebp,esi
 mov eax,edi
 mov edx,0x13
 call {READABLE:#x}
 test eax,eax
 jz following
 cmp dword ptr [edi],{ACTION_VTABLE:#x}
 jne following
 mov eax,[{AUTHORED:#x}]
{select} jmp following
next_event:
 mov eax,[edi+0xb]
 mov edx,[esi]
 mov ecx,[esi+4]
 call {MATCH:#x}
 test eax,eax
 jz other
 mov eax,[edi+0xf]
 mov edx,[esi+8]
 mov ecx,[esi+12]
 call {MATCH:#x}
 test eax,eax
 jnz matched
other:
 add esi,16
 dec ebx
 jnz next_event
following:
 popad
 popfd
 jmp {following:#x}
matched:
 popad
 popfd
 jmp {BODY:#x}
{tables(events)}
'''


def build(address, following, events=EVENTS):
    machine, labels = emitter.assemble(source(following, events), address, 'force')
    return chain.padded(machine), labels


def plan(raw):
    following = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), following)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['force']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
